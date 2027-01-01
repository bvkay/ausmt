"""The age of the last good sync of the survey repository: how deploy/scripts/reconcile.sh records it
and how deploy/scripts/alert.sh judges it.

A pass that cannot fetch exits 0, so a lapsed access token fails no unit. The only signal is the
moment of the last good fetch getting older, which holds only while every pass that does not sync
keeps that moment as it was. Both scripts run as black boxes over the trees that their own test files
build, and nothing here reaches a network.
"""
from __future__ import annotations

import datetime
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
for _entry in (str(_HERE), str(_HERE.parents[1])):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)
import test_alert_sh as alert  # noqa: E402  (shared harness helpers)
import test_reconcile_sh as rec  # noqa: E402  (shared harness helpers)

from gateway import curatorpage, serve_state  # noqa: E402

pytestmark = pytest.mark.skipif(rec._SH is None or not rec._HAS_GIT, reason="needs a POSIX sh and git")

_STATUS = "reconcile-status.json"
_WATCH = "sync-watch.json"
_OLD = "2026-07-10T03:20:00Z"
# Every key a status file held before the sync record, which its readers rely on.
_EXISTING_KEYS = {"last_run", "action", "head", "built", "build_id", "log_file", "log_tail", "paused",
                  "pause_expired", "pause_since", "pinned", "pinned_build", "oom_kill", "publish",
                  "publish_detail"}


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------------------------------
# reconcile.sh: the record.
# --------------------------------------------------------------------------------------------------

def _break_remote(tree: dict) -> None:
    """Make every fetch fail, as it does when the access token has lapsed."""
    rec._git(tree["surveys"], "remote", "set-url", "origin", str(tree["origin"]) + ".gone")


def _previous(tree: dict, text: str) -> None:
    (tree["state"] / _STATUS).write_text(text, encoding="utf-8")


@pytest.mark.parametrize("action, code", [("noop", 0), ("rebuilt", 0), ("failed", 1), ("paused", 0),
                                          ("pinned", 0), ("untracked_blocked", 1)])
def test_a_pass_that_fetched_records_the_moment(tmp_path, action, code):
    """FAILS IF any outcome that follows a good fetch leaves out its time, or loses or renames a key."""
    tree = rec._make_tree(tmp_path, source_commit="deadbeef")
    _previous(tree, json.dumps({"action": "noop", "last_sync_ok": _OLD}))
    if action == "noop":
        rec._at_head(tree)
    elif action == "paused":
        (tree["state"] / "pause.flag").write_text("{}", encoding="utf-8")
    elif action == "pinned":
        (tree["state"] / "rollback.pin").write_text("{}", encoding="utf-8")
    elif action == "untracked_blocked":
        rec._leave_untracked_survey(tree)
    before = _now()
    r = rec._run(tree, env_extra={"SHIM_FAIL": "1"} if action == "failed" else {"SHIM_REBUILD": "1"})
    assert r.returncode == code, r.stderr
    st = rec._status(tree)
    assert st["action"] == action, st
    assert before <= st["last_sync_ok"] <= _now(), st
    assert set(st) == _EXISTING_KEYS | {"last_sync_ok"}


def test_a_failed_fetch_keeps_the_last_good_moment_and_exits_0(tmp_path):
    """FAILS IF a failed fetch moves or drops the record, or fails the unit. A second failed pass
    must keep it too, because it reads what the first one wrote."""
    tree = rec._make_tree(tmp_path, source_commit="deadbeef")
    _previous(tree, json.dumps({"action": "noop", "last_sync_ok": _OLD}))
    _break_remote(tree)
    for _ in range(2):
        r = rec._run(tree)
        assert r.returncode == 0, r.stderr
        st = rec._status(tree)
        assert (st["action"], st["last_sync_ok"]) == ("sync_failed", _OLD), st
        assert set(st) == _EXISTING_KEYS | {"last_sync_ok"}
    assert not tree["marker"].exists()


@pytest.mark.parametrize("before", [None, '{"action": "noop", "last_run": "%s"}' % _OLD])
def test_a_failed_fetch_with_no_earlier_record_claims_none(tmp_path, before):
    """FAILS IF a pass that never fetched presents a time."""
    tree = rec._make_tree(tmp_path, source_commit="deadbeef")
    if before is not None:
        _previous(tree, before)
    _break_remote(tree)
    assert rec._run(tree).returncode == 0
    st = rec._status(tree)
    assert st["action"] == "sync_failed" and "last_sync_ok" in st and st["last_sync_ok"] is None, st


@pytest.mark.parametrize("damaged", ["soon", 5, ["x"]])
def test_a_damaged_record_is_not_turned_into_no_record(tmp_path, damaged):
    """No record earns a grace in the alert and a damaged one does not. FAILS IF a failed fetch turns
    the second into the first."""
    tree = rec._make_tree(tmp_path, source_commit="deadbeef")
    _previous(tree, json.dumps({"last_sync_ok": damaged}))
    _break_remote(tree)
    rec._run(tree)
    assert rec._status(tree)["last_sync_ok"] == damaged


@pytest.mark.parametrize("damaged", [b"", b"{", b"[]", b"null", b"\xff"])
def test_a_damaged_status_file_is_not_turned_into_no_record(tmp_path, damaged):
    """Both scripts over one damaged file. FAILS IF a failed fetch stops the status write, or turns the
    red alert into a grace; a second failed pass must keep it red and a good sync must clear it."""
    (tmp_path / "repo").mkdir()
    repo = rec._make_tree(tmp_path / "repo", source_commit="deadbeef")
    rec._at_head(repo)
    (repo["state"] / _STATUS).write_bytes(damaged)
    _break_remote(repo)
    tree = _alert_tree(tmp_path / "host")

    def judged() -> subprocess.CompletedProcess:
        assert rec._run(repo).returncode == 0
        _judge(tree, **rec._status(repo))
        return alert._run(tree)

    for _ in range(2):
        r = judged()
        assert rec._status(repo)["action"] == "sync_failed"
        alert._assert_fail_ping(tree, r, f"{_STATUS} cannot be read")
        assert not (tree["state"] / _WATCH).exists()
    rec._git(repo["surveys"], "remote", "set-url", "origin", str(repo["origin"]))
    alert._assert_all_ok(tree, judged())


def test_a_pass_killed_while_fetching_keeps_the_last_good_moment(tmp_path):
    """FAILS IF a pass that is stopped before its fetch ends records a sync, or loses the last one."""
    tree = rec._make_tree(tmp_path, source_commit="deadbeef")
    _previous(tree, json.dumps({"last_sync_ok": _OLD}))
    shim = tmp_path / "gitbin"
    shim.mkdir()
    started = tmp_path / "fetching"
    (shim / "git").write_text(f'#!/bin/sh\n: > {shlex.quote(str(started))}\nsleep 2\n', encoding="utf-8")
    (shim / "git").chmod(0o755)
    killer = (f'sh {shlex.quote(str(rec._SCRIPT))} & p=$!\n'
              f'i=0; while [ $i -lt 100 ] && [ ! -e {shlex.quote(str(started))} ]; do i=$((i+1)); sleep 0.1; done\n'
              'kill -TERM $p; wait $p\n')
    env = {**tree["env"], "PATH": f"{shim}{os.pathsep}{tree['env']['PATH']}"}
    subprocess.run([rec._SH, "-c", killer], env=env, capture_output=True, text=True, timeout=60)
    st = rec._status(tree)
    assert "TERMINATED" in (st.get("log_tail") or ""), st
    assert st["last_sync_ok"] == _OLD, st


def test_the_curator_page_reads_a_status_with_the_record_as_before(tmp_path):
    """FAILS IF the added key changes what the serve-state panel shows for any outcome."""
    for action in ("noop", "rebuilt", "failed", "sync_failed", "untracked_blocked", "paused", "pinned"):
        doc = {key: None for key in _EXISTING_KEYS} | {"action": action, "last_run": _OLD, "log_tail": "x"}
        pages = []
        for record in ({}, {"last_sync_ok": _OLD}, {"last_sync_ok": None}, {"last_sync_ok": "unknown"}):
            (tmp_path / _STATUS).write_text(json.dumps(doc | record), encoding="utf-8")
            pages.append(curatorpage._reconcile_status_block(serve_state.read_reconcile_status(tmp_path)))
        assert action in pages[0] and len(set(pages)) == 1


# --------------------------------------------------------------------------------------------------
# alert.sh: the verdict.
# --------------------------------------------------------------------------------------------------

def _alert_tree(tmp_path: Path, **record) -> dict:
    """A healthy host whose newest pass, a moment ago, was a failed fetch; `record` is its sync record."""
    tree = alert._make_tree(tmp_path)
    _judge(tree, **record)
    return tree


def _judge(tree: dict, **record) -> None:
    _previous(tree, json.dumps({"last_run": _now(), "action": "sync_failed", **record}))
    tree["curl_record"].unlink(missing_ok=True)


def _assert_red(tree: dict, r: subprocess.CompletedProcess, needle: str) -> None:
    """One fail ping that carries `needle`, among the lines of any other check the same fault trips."""
    body = alert._body(tree)
    assert r.returncode != 0, r.stdout + r.stderr
    assert body.count(alert._URL) == 1 and f"{alert._URL}/fail" in body, body
    assert needle in body, body


def test_a_failed_fetch_alone_does_not_alarm(tmp_path):
    """FAILS IF a fetch that failed inside the threshold alarms, or starts a watch."""
    tree = _alert_tree(tmp_path, last_sync_ok=alert._ago(hours=5, minutes=50))
    alert._assert_all_ok(tree, alert._run(tree))
    assert not (tree["state"] / _WATCH).exists()


@pytest.mark.parametrize("action", ["sync_failed", "noop"])
def test_an_old_sync_pings_fail(tmp_path, action):
    """FAILS IF a sync older than 6 hours stays quiet, or the setting does not move the limit."""
    old = alert._ago(hours=6, minutes=10)
    tree = _alert_tree(tmp_path, last_sync_ok=old, action=action)
    alert._assert_fail_ping(tree, alert._run(tree), f"survey-sync: the last good sync was at {old}")
    tree["curl_record"].unlink()
    alert._assert_all_ok(tree, alert._run(tree, {"AUSMT_ALERT_SYNC_MAX_H": "7"}))


@pytest.mark.parametrize("bad", ["", "{", "[]", "null", '{"last_sync_ok": 5}', '{"last_sync_ok": ""}',
                                 '{"last_sync_ok": false}', '{"last_sync_ok": "soon"}',
                                 '{"last_sync_ok": "2999-01-01T00:00:00Z"}'])
def test_a_sync_record_that_cannot_be_judged_pings_fail(tmp_path, bad):
    """FAILS IF a damaged file, or a time that cannot be read or lies ahead, passes or earns a grace."""
    tree = _alert_tree(tmp_path)
    _previous(tree, bad)
    _assert_red(tree, alert._run(tree), "survey-sync: ")
    assert not (tree["state"] / _WATCH).exists()


def test_a_missing_status_file_pings_fail(tmp_path):
    """FAILS IF no status file at all reads as a sync that is merely not recorded yet."""
    tree = _alert_tree(tmp_path)
    (tree["state"] / _STATUS).unlink()
    _assert_red(tree, alert._run(tree), "survey-sync: ")


@pytest.mark.parametrize("value", ["6h", "-1", "1.5", "06", "6  # hours"])
def test_a_mistyped_sync_threshold_is_named(tmp_path, value):
    """FAILS IF a threshold that is not a plain whole number passes, or its check is not named."""
    tree = _alert_tree(tmp_path, last_sync_ok=_now())
    r = alert._run(tree, {"AUSMT_ALERT_SYNC_MAX_H": value})
    alert._assert_fail_ping(tree, r, "AUSMT_ALERT_SYNC_MAX_H is not a plain whole number")
    assert "survey-sync" in r.stdout


def test_a_sync_check_whose_reader_crashes_is_not_ok(tmp_path):
    """FAILS IF a crash inside the reader reads as healthy."""
    tree = _alert_tree(tmp_path, last_sync_ok=_now())
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "python3").write_text(
        f'#!/bin/sh\n[ "${{2:-}}" = sync ] && exit 3\nexec {shlex.quote(sys.executable)} "$@"\n',
        encoding="utf-8")
    (shim / "python3").chmod(0o755)
    alert._assert_fail_ping(tree, alert._run(tree, path_prepend=str(shim)),
                            "alert: the survey-sync check could not run")


# --------------------------------------------------------------------------------------------------
# A status file with no record: one written before the record existed, or by passes that never synced.
# --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("record", [{}, {"last_sync_ok": None}])
def test_an_update_is_quiet_until_the_next_pass(tmp_path, record):
    """FAILS IF a status file from before the update alarms, or the first good sync does not end the
    grace however old its start is."""
    tree = _alert_tree(tmp_path, **record)
    alert._assert_all_ok(tree, alert._run(tree))
    (tree["state"] / _WATCH).write_text(json.dumps({"first_missing": alert._ago(days=90)}), encoding="utf-8")
    _judge(tree, last_sync_ok=_now(), action="noop")
    alert._assert_all_ok(tree, alert._run(tree))


@pytest.mark.parametrize("record", [{}, {"last_sync_ok": None}])
def test_a_host_that_never_syncs_goes_red_and_stays_red(tmp_path, record):
    """FAILS IF later passes renew the grace, or it runs past the threshold."""
    tree = _alert_tree(tmp_path, **record)
    watch = tree["state"] / _WATCH
    watch.write_text(json.dumps({"first_missing": alert._ago(hours=5, minutes=50)}), encoding="utf-8")
    alert._assert_all_ok(tree, alert._run(tree))
    started = json.dumps({"first_missing": alert._ago(hours=6, minutes=10)})
    watch.write_text(started, encoding="utf-8")
    for _ in range(2):
        _judge(tree, **record)
        alert._assert_fail_ping(tree, alert._run(tree), "survey-sync: no good sync has ever been recorded")
        assert watch.read_text(encoding="utf-8") == started


@pytest.mark.parametrize("old_watch", [False, True])
def test_a_lost_status_file_gets_one_grace_after_a_failed_pass(tmp_path, old_watch):
    """Both scripts, from a missing file to a failed pass, as the runbook tells it. FAILS IF the grace
    that the new file earns has no end, or is given again where an old watch file is there."""
    (tmp_path / "repo").mkdir()
    repo = rec._make_tree(tmp_path / "repo", source_commit="deadbeef")
    _break_remote(repo)
    tree = _alert_tree(tmp_path / "host")
    (tree["state"] / _STATUS).unlink()
    watch = tree["state"] / _WATCH
    started = json.dumps({"first_missing": alert._ago(hours=6, minutes=10)})
    if old_watch:
        watch.write_text(started, encoding="utf-8")
    _assert_red(tree, alert._run(tree), f"{_STATUS} cannot be read (FileNotFoundError)")
    assert watch.exists() == old_watch, "a missing file starts no grace"

    def after_a_failed_pass() -> subprocess.CompletedProcess:
        assert rec._run(repo).returncode == 0
        assert rec._status(repo)["action"] == "sync_failed"
        _judge(tree, **rec._status(repo))
        return alert._run(tree)

    if not old_watch:
        alert._assert_all_ok(tree, after_a_failed_pass())
        watch.write_text(started, encoding="utf-8")
    alert._assert_fail_ping(tree, after_a_failed_pass(), "survey-sync: no good sync has ever been recorded")


def test_a_grace_that_cannot_be_kept_is_not_ok(tmp_path):
    """FAILS IF a damaged watch file, or one that cannot be written, reads as a fresh grace."""
    tree = _alert_tree(tmp_path / "damaged")
    (tree["state"] / _WATCH).write_text("{", encoding="utf-8")
    alert._assert_fail_ping(tree, alert._run(tree), f"{_WATCH} cannot be read")
    if os.geteuid() == 0:
        pytest.skip("root can write to a read-only directory, so the second fault cannot be staged")
    tree = _alert_tree(tmp_path / "locked")
    tree["state"].chmod(0o555)
    try:
        r = alert._run(tree)
    finally:
        tree["state"].chmod(0o755)
    _assert_red(tree, r, "alert: the survey-sync check could not run")


def test_a_lapsed_token_from_the_update_to_the_repair(tmp_path):
    """Both scripts over one state dir. FAILS IF the record one writes is not the record the other
    judges: green after a good pass, red once fetches have failed for too long, green after a repair."""
    (tmp_path / "repo").mkdir()
    repo = rec._make_tree(tmp_path / "repo", source_commit="deadbeef")
    rec._at_head(repo)
    tree = _alert_tree(tmp_path / "host")

    def both(**aged) -> subprocess.CompletedProcess:
        assert rec._run(repo).returncode == 0
        doc = {**rec._status(repo), **aged}
        _previous(repo, json.dumps(doc))
        _judge(tree, **doc)
        return alert._run(tree)

    alert._assert_all_ok(tree, both())
    _break_remote(repo)
    alert._assert_all_ok(tree, both())
    both(last_sync_ok=alert._ago(hours=7))
    alert._assert_fail_ping(tree, both(), "survey-sync: the last good sync was at")
    rec._git(repo["surveys"], "remote", "set-url", "origin", str(repo["origin"]))
    alert._assert_all_ok(tree, both())
