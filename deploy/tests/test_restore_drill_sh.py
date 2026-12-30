"""Tested-restore half (deploy/scripts/restore-drill.sh) — the Invariant-10 check that an untested
backup is not a backup.

restore-drill.sh takes a snapshot dir (defaults to backups/latest), copies its gateway.sqlite to a
scratch temp, opens it with sqlite3(1) and verifies: PRAGMA integrity_check == ok, the uploader_keys
table EXISTS (schema v2), and prints the table list + uploader_keys row count + newest submission
created_utc for the operator to eyeball. It EXITS NON-ZERO with a loud message if any check fails.

The drill's whole point is a real integrity_check + a schema probe, so a plain `cp` shim cannot stand
in for sqlite3 — but requiring the sqlite3(1) BINARY would make these tests skip on a runner without
it, and the gateway-ci skip tripwire (engine/tests/ci_check_skips.py) fails the workflow on ANY skip not on
its one-entry allow-list. So instead of gating on the binary, the tests drive restore-drill.sh through
a tiny PYTHON-BACKED sqlite3-CLI shim (AUSMT_BACKUP_SQLITE): it implements exactly the CLI surface the
script uses — `sqlite3 <db> "<sql>"` (rows printed one per line, `|`-joined, the CLI default) and
`sqlite3 <db> ".tables"` — using python's stdlib sqlite3, and it exits NON-ZERO on a DatabaseError just
as the real CLI does on a corrupt DB. python is guaranteed present (it is running these tests), so the
module NEVER skips on the CI runner. This tests the script's ORCHESTRATION + decision logic (does it
run integrity_check, does it reject a corrupt DB / a missing uploader_keys table, does it print the
eyeball figures) against a real sqlite engine — just not the packaged CLI binary.

Every assertion is an INDEPENDENT OBSERVABLE — the process exit code and the printed report — never the
script's self-report. Each test names its failure criterion (Invariant 10)."""
from __future__ import annotations

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO / "deploy" / "scripts" / "restore-drill.sh"

_SH = shutil.which("sh") or shutil.which("bash")
pytestmark = pytest.mark.skipif(_SH is None, reason="no POSIX sh/bash to run restore-drill.sh")


# A python-backed sqlite3-CLI shim. restore-drill.sh calls it as `<cmd> <db> <arg>` where <arg> is
# either a SQL statement or the dot-command `.tables`. It mirrors the real sqlite3 CLI's observable
# behaviour for those: SQL rows one-per-line with `|` between columns; `.tables` prints the table names;
# a DatabaseError (corrupt DB) exits non-zero. Written to a .py file the sh shim invokes so the script
# sees a normal `sqlite3`-style command.
_SHIM_PY = r'''
import sqlite3, sys
db, arg = sys.argv[1], sys.argv[2]
try:
    con = sqlite3.connect(db)
    if arg.strip() == ".tables":
        rows = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
        print(" ".join(r[0] for r in rows))
    else:
        for row in con.execute(arg).fetchall():
            print("|".join("" if c is None else str(c) for c in row))
    con.close()
except sqlite3.DatabaseError as e:
    sys.stderr.write("Error: %s\n" % e)
    sys.exit(1)
'''


def _sqlite_shim(tmp_path: Path) -> str:
    py = tmp_path / "sqlite_shim.py"
    py.write_text(_SHIM_PY, encoding="utf-8")
    sh = tmp_path / "sqlite_shim.sh"
    sh.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{py.as_posix()}" "$@"\n',
                  encoding="utf-8")
    sh.chmod(0o755)
    return f"sh {sh.as_posix()}"


def _good_db(path: Path, *, uploader_rows=4, submissions=None) -> None:
    """A schema-v2 DB: uploader_keys present, a submissions table with created_utc rows. user_version
    stamped 2 to mirror the gateway's migration marker."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(
            """
            CREATE TABLE submissions (
                id TEXT PRIMARY KEY, slug TEXT, state TEXT NOT NULL,
                created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL,
                zip_sha256 TEXT NOT NULL, submitter_name TEXT NOT NULL,
                submitter_email TEXT NOT NULL, token_hash TEXT NOT NULL);
            CREATE TABLE uploader_keys (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, email TEXT,
                key_sha256 TEXT NOT NULL UNIQUE, created_utc TEXT NOT NULL,
                created_by TEXT NOT NULL, revoked_utc TEXT, revoked_by TEXT, last_used_utc TEXT);
            """)
        for i in range(uploader_rows):
            con.execute("INSERT INTO uploader_keys (name, key_sha256, created_utc, created_by) "
                        "VALUES (?,?,?,?)", (f"k{i}", f"h{i}", "2026-01-01T00:00:00Z", "curator"))
        for ts in (submissions if submissions is not None else
                   ["2026-07-01T00:00:00Z", "2026-07-08T09:10:11Z", "2026-07-05T00:00:00Z"]):
            con.execute("INSERT INTO submissions (id, state, created_utc, updated_utc, zip_sha256, "
                        "submitter_name, submitter_email, token_hash) VALUES (?,?,?,?,?,?,?,?)",
                        (ts, "RECEIVED", ts, ts, "sha", "n", "e", "t"))
        con.execute("PRAGMA user_version=2")
        con.commit()
    finally:
        con.close()


def _v1_db_no_uploader_keys(path: Path) -> None:
    """A pre-v2 DB: valid + integrity-clean, but WITHOUT the uploader_keys table (the drill must reject
    it — restoring a v1 DB into a v2 gateway loses managed keys)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE submissions (id TEXT PRIMARY KEY, created_utc TEXT NOT NULL)")
        con.execute("INSERT INTO submissions VALUES ('s1','2026-07-08T00:00:00Z')")
        con.execute("PRAGMA user_version=1")
        con.commit()
    finally:
        con.close()


def _corrupt_db(path: Path) -> None:
    """Bytes that are NOT a valid sqlite database (a truncated/garbage file) — integrity_check must
    fail (or the open must fail), and the drill must reject it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Start from a real DB then clobber the middle so the header may survive but pages are corrupt.
    _good_db(path)
    data = bytearray(path.read_bytes())
    for i in range(100, min(len(data), 4000)):
        data[i] = 0xFF
    path.write_bytes(bytes(data))


def _snapshot(tmp_path: Path, maker, name: str = "20260708T032000Z") -> Path:
    snap = tmp_path / "backups" / name
    snap.mkdir(parents=True, exist_ok=True)
    maker(snap / "gateway.sqlite")
    return snap


def _run(tmp_path: Path, snapshot: Path | None, *, env_extra=None, args=()
         ) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["AUSMT_BACKUP_SQLITE"] = _sqlite_shim(tmp_path)
    if env_extra:
        env.update(env_extra)
    argv = [_SH, str(_SCRIPT), *args]
    if snapshot is not None and not args:
        argv.append(str(snapshot))
    return subprocess.run(argv, capture_output=True, text=True, env=env)


# --------------------------------------------------------------------------------------------------

def test_passes_on_a_good_snapshot(tmp_path):
    """A healthy schema-v2 snapshot => rc 0, and the report prints the table list, the uploader_keys
    row count, and the NEWEST submission created_utc. FAILS IF: the drill errors on a valid DB, or the
    exit code is non-zero, or the eyeball figures are absent."""
    snap = _snapshot(tmp_path, lambda p: _good_db(p, uploader_rows=4))
    r = _run(tmp_path, snap)
    assert r.returncode == 0, f"a good snapshot must pass; stderr={r.stderr}"
    out = r.stdout + r.stderr
    assert "uploader_keys" in out, "must list/mention the uploader_keys table"
    assert "4" in out, "must print the uploader_keys row count (4)"
    # Newest submission created_utc must be the max, not just any row.
    assert "2026-07-08T09:10:11Z" in out, "must print the NEWEST submission timestamp"


def test_fails_loud_on_corrupt_db(tmp_path):
    """A corrupted DB => integrity_check fails => rc!=0 with a loud message. FAILS IF: the drill passes
    a corrupt DB (the exact false-confidence an untested backup gives)."""
    snap = _snapshot(tmp_path, _corrupt_db)
    r = _run(tmp_path, snap)
    assert r.returncode != 0, "a corrupt DB must fail the drill"
    out = (r.stdout + r.stderr).lower()
    assert "integrity" in out or "corrupt" in out or "malformed" in out, \
        f"must say WHY it failed; got: {out!r}"


def test_fails_when_uploader_keys_table_missing(tmp_path):
    """A v1 DB (integrity-clean but no uploader_keys table) => rc!=0 with a schema message. FAILS IF: a
    pre-v2 DB is accepted (a restore would silently lose curator-managed keys)."""
    snap = _snapshot(tmp_path, _v1_db_no_uploader_keys)
    r = _run(tmp_path, snap)
    assert r.returncode != 0, "a DB missing uploader_keys must fail the drill"
    assert "uploader_keys" in (r.stdout + r.stderr), "must name the missing table"


def test_missing_snapshot_db_fails_loud(tmp_path):
    """A snapshot dir with no gateway.sqlite => rc!=0 with a clear message. FAILS IF: the drill reports
    success against an empty snapshot."""
    snap = tmp_path / "backups" / "20260708T032000Z"
    snap.mkdir(parents=True, exist_ok=True)  # no DB inside
    r = _run(tmp_path, snap)
    assert r.returncode != 0
    assert "gateway.sqlite" in (r.stdout + r.stderr) or "not found" in (r.stdout + r.stderr).lower()


@pytest.mark.skipif(os.name == "nt", reason="symlinks not reliably creatable on this Windows filesystem")
def test_defaults_to_latest_symlink(tmp_path):
    """With no snapshot argument, the drill resolves backups/latest (via AUSMT_BACKUP_DIR). FAILS IF:
    the default path is not honoured and a healthy latest snapshot is not drilled."""
    backups = tmp_path / "backups"
    snap = _snapshot(tmp_path, lambda p: _good_db(p, uploader_rows=2))
    (backups / "latest").symlink_to(snap.name)
    r = _run(tmp_path, None, env_extra={"AUSMT_BACKUP_DIR": str(backups)})
    assert r.returncode == 0, f"default-to-latest must drill the healthy snapshot; stderr={r.stderr}"
    assert "2" in (r.stdout + r.stderr), "must print the uploader_keys row count from latest"


# ---- section-5 review: the drill must LEAVE A RECORD, or nothing can alert on it -----------------

def test_pass_writes_a_machine_readable_verdict_beside_the_snapshots(tmp_path):
    """alert.sh already reads backups/latest-drill.json and publishes it as the ops dashboard's
    'drill' field, but nothing ever wrote that file, so restorability read as permanently unproven
    while 'backup present and fresh' showed green. A PASS must record {verdict, at, snapshot}.

    FAILS IF the drill only prints to stdout (earlier behaviour)."""
    snap = _snapshot(tmp_path, lambda p: _good_db(p, uploader_rows=4))
    _latest(snap)
    r = _run(tmp_path, snap)
    assert r.returncode == 0, r.stderr
    verdict = snap.parent / "latest-drill.json"
    assert verdict.is_file(), "a passing drill must write latest-drill.json beside the snapshots"
    doc = json.loads(verdict.read_text(encoding="utf-8"))
    assert doc.get("verdict") == "pass", doc
    assert doc.get("snapshot") == snap.name, doc
    assert doc.get("at"), "the record must carry WHEN it was taken, or staleness cannot be judged"


def test_failure_records_the_failed_verdict_rather_than_staying_silent(tmp_path):
    """A FAILED drill is the one an operator most needs surfaced: it must overwrite the record with
    verdict 'fail', never leave a stale 'pass' standing as the last word.

    FAILS IF a failing drill leaves the previous pass record in place."""
    snap = _snapshot(tmp_path, lambda p: _good_db(p, uploader_rows=1))
    _latest(snap)
    assert _run(tmp_path, snap).returncode == 0
    verdict = snap.parent / "latest-drill.json"
    assert json.loads(verdict.read_text(encoding="utf-8"))["verdict"] == "pass"
    bad = _snapshot(tmp_path, _corrupt_db, name="20260709T032000Z")
    _latest(bad)
    r = _run(tmp_path, bad)
    assert r.returncode != 0, "the corrupt snapshot must still fail the drill"
    doc = json.loads(verdict.read_text(encoding="utf-8"))
    assert doc.get("verdict") == "fail", f"a failed drill must record the failure, got {doc}"
    assert doc.get("snapshot") == bad.name, doc


# ---- an interrupted drill is not a verdict -------------------------------------------------------

def _latest(snapshot: Path) -> None:
    """Point `latest` at the snapshot, in the form backup.sh leaves where symlinks do not work."""
    (snapshot.parent / "latest.txt").write_text(snapshot.name + "\n", encoding="utf-8")


# dash and bash differ in when a trap runs and what it inherits, and either may be the box's sh.
_SHELLS = [_SH, *filter(None, [shutil.which("dash")])]

# Each stage stands in for one command of the run that a signal can interrupt. The last one runs with
# its error output sent to /dev/null by the shell itself.
_STAGES = {"copy": None, "integrity-check": "integrity_check", "table-list": ".tables"}


@pytest.mark.parametrize("shell", _SHELLS, ids=["sh", "dash"][:len(_SHELLS)])
@pytest.mark.parametrize("stage", list(_STAGES))
@pytest.mark.parametrize("whole_group", [True, False], ids=["group", "shell-only"])
@pytest.mark.parametrize("signum", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT],
                         ids=lambda s: s.name)
def test_a_signal_ends_the_drill_and_records_nothing(tmp_path, signum, whole_group, stage, shell):
    """A terminal and systemd signal every process of the run; a plain kill reaches the shell alone.

    FAILS IF the run carries on after the signal, exits by another status, does not say that it was
    interrupted, leaves its copy of the database behind, or records a verdict for a snapshot it did not
    finish checking."""
    snap = _snapshot(tmp_path, _good_db)
    _latest(snap)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    started = tmp_path / "started"
    pause = f': > "{started.as_posix()}"; sleep 1'
    slow = tmp_path / "slow_sqlite.sh"
    slow.write_text(f'#!/bin/sh\ncase "$2" in *"{_STAGES[stage] or "no such query"}"*) {pause} ;; esac\n'
                    f'exec {_sqlite_shim(tmp_path)} "$@"\n', encoding="utf-8")
    env = dict(os.environ, AUSMT_BACKUP_SQLITE=f"sh {slow.as_posix()}", TMPDIR=str(scratch))
    if stage == "copy":
        bindir = tmp_path / "bin"
        bindir.mkdir()
        (bindir / "cp").write_text(f'#!/bin/sh\n"{shutil.which("cp")}" "$@"\n{pause}\n', encoding="utf-8")
        (bindir / "cp").chmod(0o755)
        env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    proc = subprocess.Popen([shell, str(_SCRIPT), str(snap)], env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        deadline = time.monotonic() + 20
        while not started.exists():
            assert time.monotonic() < deadline, f"the drill never reached the {stage} stage"
            time.sleep(0.02)
        assert list(scratch.iterdir()), "the drill must be holding its copy when the signal lands"
        if whole_group:
            os.killpg(proc.pid, signum)
        else:
            proc.send_signal(signum)
        out, err = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
    assert not (snap.parent / "latest-drill.json").exists(), "an interrupted drill recorded a verdict"
    assert proc.returncode == 128 + signum, f"rc={proc.returncode}\n{out}\n{err}"
    assert "PASS" not in out and "FAIL" not in err, f"{out}\n{err}"
    assert "interrupted by a signal" in err, f"{out}\n{err}"
    assert list(scratch.iterdir()) == [], "the copy of the database was left behind"


@pytest.mark.parametrize("shell", _SHELLS, ids=["sh", "dash"][:len(_SHELLS)])
@pytest.mark.parametrize("maker,verdict", [(_good_db, "pass"), (_corrupt_db, "fail")], ids=["good", "corrupt"])
def test_a_run_with_its_error_output_closed_still_reaches_a_verdict(tmp_path, maker, verdict, shell):
    """FAILS IF a caller that closes the error output changes the exit status or loses the record."""
    snap = _snapshot(tmp_path, maker)
    _latest(snap)
    env = dict(os.environ, AUSMT_BACKUP_SQLITE=_sqlite_shim(tmp_path))
    r = subprocess.run([shell, "-c", '"$0" "$1" "$2" 2>&-', shell, str(_SCRIPT), str(snap)],
                       check=False, capture_output=True, text=True, env=env)
    assert (r.returncode == 0) is (verdict == "pass"), r.stdout
    doc = json.loads((snap.parent / "latest-drill.json").read_text(encoding="utf-8"))
    assert doc["verdict"] == verdict, doc


# ---- a verdict that cannot reach the record --------------------------------------------------------

@pytest.mark.parametrize("given", [False, True], ids=["no-argument", "given-the-latest"])
@pytest.mark.parametrize("maker,sound", [(_good_db, True), (_corrupt_db, False)], ids=["good", "corrupt"])
@pytest.mark.parametrize("obstacle", ["read-only-folder", "failing-mv"])
def test_a_record_that_cannot_be_written_fails_only_the_drill_of_the_box(tmp_path, maker, sound,
                                                                         obstacle, given):
    """With no argument the drill answers for the box, through a record the alert reads. Given a
    snapshot it answers for that snapshot, to a caller that reads the exit status.

    FAILS IF the drill of the box exits 0 or prints PASS, a drill given a snapshot exits by anything
    but the verdict of the checks, or either one does not name the record it could not write, changes
    the standing record, or leaves a partial one beside it."""
    snap = _snapshot(tmp_path, maker)
    _latest(snap)
    backups = snap.parent
    record = backups / "latest-drill.json"
    record.write_text("standing", encoding="utf-8")
    env = {"AUSMT_BACKUP_DIR": str(backups)}
    if obstacle == "failing-mv":
        bindir = tmp_path / "bin"
        bindir.mkdir()
        (bindir / "mv").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (bindir / "mv").chmod(0o755)
        env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    else:
        backups.chmod(0o555)
    try:
        r = _run(tmp_path, snap if given else None, env_extra=env)
    finally:
        backups.chmod(0o755)
    success = given and sound
    assert (r.returncode == 0) is success, f"rc={r.returncode}\n{r.stdout}\n{r.stderr}"
    assert ("PASS" in r.stdout) is success, r.stdout
    assert str(record) in r.stderr and "could not" in r.stderr, r.stderr
    assert record.read_text(encoding="utf-8") == "standing"
    assert sorted(p.name for p in backups.iterdir()) == [snap.name, "latest-drill.json", "latest.txt"]


# ---- the record is about the snapshot that `latest` names ----------------------------------------

_OLD, _NEW = "20260707T032000Z", "20260708T032000Z"


def _point(backups: Path, name: str, form: str) -> None:
    """Make `latest` name a snapshot in one of the forms the drill reads."""
    if form == "latest.txt":
        (backups / "latest.txt").write_text(name + "\n", encoding="utf-8")
    else:
        (backups / "latest").symlink_to(name if form == "link" else backups / name)


@pytest.mark.parametrize("form", ["link", "absolute-link", "latest.txt"])
@pytest.mark.parametrize("maker,verdict", [(_good_db, "pass"), (_corrupt_db, "fail")],
                         ids=["good", "corrupt"])
def test_a_drill_of_an_older_snapshot_leaves_the_record_alone(tmp_path, maker, verdict, form):
    """The alert reads the record as being about the newest snapshot.

    FAILS IF a drill of any other snapshot changes the record, hides its own verdict, or does not say
    that it left the record alone."""
    old = _snapshot(tmp_path, maker, name=_OLD)
    backups = _snapshot(tmp_path, _good_db, name=_NEW).parent
    _point(backups, _NEW, form)
    record = backups / "latest-drill.json"
    record.write_text("standing", encoding="utf-8")
    r = _run(tmp_path, old)
    assert (r.returncode == 0) is (verdict == "pass"), f"{r.stdout}\n{r.stderr}"
    assert verdict.upper() in r.stdout + r.stderr
    assert "left alone" in r.stdout + r.stderr, f"{r.stdout}\n{r.stderr}"
    assert record.read_text(encoding="utf-8") == "standing"


@pytest.mark.parametrize("form", ["link", "absolute-link", "latest.txt"])
@pytest.mark.parametrize("spelling", ["default", "path", "trailing-slash", "relative", "through-link",
                                      "link-to-it"])
def test_the_latest_snapshot_is_recorded_however_it_is_named(tmp_path, form, spelling):
    """FAILS IF a drill of the newest snapshot writes no record, or records a name that is not the
    snapshot's own."""
    _snapshot(tmp_path, _good_db, name=_OLD)
    new = _snapshot(tmp_path, _good_db, name=_NEW)
    backups = new.parent
    _point(backups, _NEW, form)
    if spelling == "through-link":
        (tmp_path / "alias").symlink_to(backups)
    if spelling == "link-to-it":
        (tmp_path / "newest").symlink_to(new)
    args = {"default": (), "path": (str(new),), "trailing-slash": (f"{new}/",),
            "relative": (os.path.relpath(new),),
            "through-link": (str(tmp_path / "alias" / _NEW),),
            "link-to-it": (str(tmp_path / "newest"),)}[spelling]
    r = _run(tmp_path, None, args=args, env_extra={"AUSMT_BACKUP_DIR": str(backups)})
    assert r.returncode == 0, r.stderr
    doc = json.loads((backups / "latest-drill.json").read_text(encoding="utf-8"))
    assert (doc["verdict"], doc["snapshot"]) == ("pass", _NEW), doc


@pytest.mark.parametrize("form", ["link", "absolute-link", "latest.txt"])
@pytest.mark.parametrize("spelling", ["default", "path", "trailing-slash", "relative", "latest"])
def test_a_snapshot_folder_that_is_a_link_is_judged_by_where_it_leads(tmp_path, form, spelling):
    """A snapshot may live on another disk, with a link to it in the backups folder.

    FAILS IF the newest one is recorded by the run with no argument and not by a run that names it, or
    a run that names an older one changes the record."""
    backups, disk = tmp_path / "backups", tmp_path / "disk"
    backups.mkdir()
    for name in (_OLD, _NEW):
        _good_db(disk / name / "gateway.sqlite")
        (backups / name).symlink_to(disk / name)
    _point(backups, _NEW, form)
    record = backups / "latest-drill.json"
    if spelling == "latest" and form == "latest.txt":
        (backups / "latest").symlink_to(_NEW)
    args = {"default": (), "path": (str(backups / _NEW),), "trailing-slash": (f"{backups / _NEW}/",),
            "relative": (os.path.relpath(backups / _NEW),),
            "latest": (str(backups / "latest"),)}[spelling]
    env = {"AUSMT_BACKUP_DIR": str(backups)}
    r = _run(tmp_path, None, args=args, env_extra=env)
    assert r.returncode == 0, r.stderr
    doc = json.loads(record.read_text(encoding="utf-8"))
    assert (doc["verdict"], doc["snapshot"]) == ("pass", _NEW), doc
    record.write_text("standing", encoding="utf-8")
    assert _run(tmp_path, backups / _OLD, env_extra=env).returncode == 0
    assert record.read_text(encoding="utf-8") == "standing"


@pytest.mark.parametrize("configured", [True, False], ids=["folder-configured", "folder-not-configured"])
@pytest.mark.parametrize("elsewhere", [False, True], ids=["in-the-folder", "on-another-disk"])
@pytest.mark.parametrize("name,verdict", [(_NEW, "fail"), (_OLD, "standing")], ids=["newest", "older"])
def test_a_link_called_latest_in_another_folder_does_not_make_it_the_backups_folder(
        tmp_path, name, verdict, elsewhere, configured):
    """Anybody may keep a link called `latest` in a folder of their own.

    FAILS IF the drill leaves a record beside that link, a corrupt newest snapshot leaves a standing
    pass in the backups folder, or an older snapshot changes the record there."""
    backups, home = tmp_path / "backups", tmp_path / "home"
    backups.mkdir()
    home.mkdir()
    store = tmp_path / "disk" if elsewhere else backups
    for each in (_OLD, _NEW):
        _corrupt_db(store / each / "gateway.sqlite")
        if elsewhere:
            (backups / each).symlink_to(store / each)
    _point(backups, _NEW, "link")
    (home / "latest").symlink_to(store / name)
    record = backups / "latest-drill.json"
    record.write_text('{"verdict":"standing"}', encoding="utf-8")
    r = _run(tmp_path, home / "latest", env_extra={"AUSMT_BACKUP_DIR": str(backups) if configured else "",
                                                   "AUSMT_DATA_DIR": ""})
    assert r.returncode != 0 and "FAIL" in r.stderr, r.stderr
    assert [p.name for p in home.iterdir()] == ["latest"], "a record was left beside the link"
    if elsewhere and not configured:
        verdict = "standing"  # Nothing leads from the other disk back to the backups folder.
    assert json.loads(record.read_text(encoding="utf-8"))["verdict"] == verdict
    assert ("left alone" in r.stdout) is (verdict == "standing"), r.stdout


def test_a_latest_that_names_a_missing_snapshot_is_recorded_as_a_failure(tmp_path):
    """FAILS IF a link to a snapshot that is gone leaves a standing pass as the last word."""
    backups = _snapshot(tmp_path, _good_db, name=_OLD).parent
    _point(backups, _NEW, "link")
    r = _run(tmp_path, None, env_extra={"AUSMT_BACKUP_DIR": str(backups)})
    assert r.returncode != 0
    doc = json.loads((backups / "latest-drill.json").read_text(encoding="utf-8"))
    assert (doc["verdict"], doc["snapshot"]) == ("fail", _NEW), doc


def test_an_older_snapshot_passes_where_the_record_cannot_be_written(tmp_path):
    """A drill that owes no record must not fail for want of one: the workbench restore reads the exit
    status alone, and may be handed any snapshot.

    FAILS IF the run exits non-zero."""
    old = _snapshot(tmp_path, _good_db, name=_OLD)
    backups = _snapshot(tmp_path, _good_db, name=_NEW).parent
    _point(backups, _NEW, "link")
    backups.chmod(0o555)
    try:
        r = _run(tmp_path, old)
    finally:
        backups.chmod(0o755)
    assert r.returncode == 0, r.stderr


# ---- a snapshot that cannot be read, against a copy that could not be made ------------------------

@pytest.mark.parametrize("given", [False, True], ids=["no-argument", "given-the-latest"])
@pytest.mark.parametrize("fault", ["no-permission", "read-error"])
def test_a_snapshot_that_cannot_be_read_is_a_failed_drill(tmp_path, fault, given):
    """A database nobody can read does not restore.

    FAILS IF the run exits 0, prints no FAIL line naming the database, or leaves a standing pass as the
    last word."""
    snap = _snapshot(tmp_path, _good_db)
    _latest(snap)
    record = snap.parent / "latest-drill.json"
    record.write_text('{"verdict":"pass"}', encoding="utf-8")
    db = snap / "gateway.sqlite"
    env = {"AUSMT_BACKUP_DIR": str(snap.parent)}
    if fault == "no-permission":
        db.chmod(0)
    else:
        # The mode allows the read and the disk refuses it: both readers fail on that file alone.
        bindir = tmp_path / "bin"
        bindir.mkdir()
        for tool in ("cp", "cat"):
            (bindir / tool).write_text(
                f'#!/bin/sh\ncase "$1" in *gateway.sqlite) exit 1 ;; esac\nexec "{shutil.which(tool)}" "$@"\n',
                encoding="utf-8")
            (bindir / tool).chmod(0o755)
        env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    try:
        r = _run(tmp_path, snap if given else None, env_extra=env)
    finally:
        db.chmod(0o644)
    assert r.returncode != 0
    assert "FAIL" in r.stderr and str(db) in r.stderr and "read" in r.stderr, r.stderr
    doc = json.loads(record.read_text(encoding="utf-8"))
    assert (doc["verdict"], doc.get("snapshot")) == ("fail", snap.name), doc


@pytest.mark.parametrize("fault", ["read-only", "missing", "full"])
def test_a_copy_that_cannot_be_made_is_no_verdict(tmp_path, fault):
    """The scratch folder says nothing about the snapshot.

    FAILS IF the run exits 0, changes the standing record, calls the snapshot failed, says anything but
    one line that names the scratch folder, or leaves part of a copy behind."""
    snap = _snapshot(tmp_path, _good_db)
    _latest(snap)
    record = snap.parent / "latest-drill.json"
    record.write_text("standing", encoding="utf-8")
    scratch = tmp_path / "scratch"
    env = {"AUSMT_BACKUP_DIR": str(snap.parent), "TMPDIR": str(scratch)}
    if fault != "missing":
        scratch.mkdir()
    if fault == "read-only":
        scratch.chmod(0o555)
    elif fault == "full":
        bindir = tmp_path / "bin"
        bindir.mkdir()
        (bindir / "cp").write_text('#!/bin/sh\nprintf part > "$2"\necho "cp: no space left" >&2\nexit 1\n',
                                   encoding="utf-8")
        (bindir / "cp").chmod(0o755)
        env["PATH"] = f"{bindir}{os.pathsep}{os.environ['PATH']}"
    try:
        r = _run(tmp_path, None, env_extra=env)
    finally:
        if scratch.exists():
            scratch.chmod(0o755)
    assert r.returncode != 0
    assert record.read_text(encoding="utf-8") == "standing"
    assert len(r.stderr.splitlines()) == 1 and str(scratch) in r.stderr, r.stderr
    assert "FAIL" not in r.stderr and "PASS" not in r.stdout, f"{r.stdout}\n{r.stderr}"
    assert not scratch.exists() or list(scratch.iterdir()) == []
