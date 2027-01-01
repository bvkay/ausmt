"""External alerting agent (deploy/scripts/alert.sh) — dead-man ping / check-logic tests.

alert.sh is POSIX sh, tested as a BLACK BOX through `sh` over a fabricated data tree under tmp_path:
a gateway state dir with a reconcile-status.json, a backups dir with a snapshot, and a fake code dir
holding a compose.yaml. The two external commands the script shells out to — `docker compose` and
`curl` — are replaced by SH SHIMS via the script's own override hooks (AUSMT_ALERT_COMPOSE /
AUSMT_ALERT_CURL), the same shim pattern backup.sh's AUSMT_BACKUP_SQLITE uses. The curl shim RECORDS
every invocation (argv + the --data-raw body) to a file, so every assertion is an INDEPENDENT
OBSERVABLE: whether curl was called at all, the exact URL it was called with ($URL vs $URL/fail), the
failure text in the body, and the process exit code — never the script's own self-report.

The `docker compose ps` output is fabricated by the compose shim (it ignores its args and prints the
JSONL we want the script to see), so each service-health case is driven deterministically without a
docker daemon. The disk case shims `df` via PATH.

Each test names its failure criterion in the docstring (Invariant 10). No test skips on this stack —
sh, python (this interpreter), and coreutils are all present on the CI runner and the dev box, so the
whole file runs on the gateway-ci workflow with no skip-tripwire allow-list entry needed.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO / "deploy" / "scripts" / "alert.sh"
_FIXTURES = Path(__file__).resolve().parent / "fixtures"

_SH = shutil.which("sh") or shutil.which("bash")
pytestmark = pytest.mark.skipif(_SH is None, reason="no POSIX sh/bash to run alert.sh")

_URL = "https://hc.example/check-uuid"


def _now_iso() -> str:
    """The exact ISO-8601 UTC format reconcile.sh writes into last_run (%Y-%m-%dT%H:%M:%SZ)."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compose_shim(tmp_path: Path, jsonl: str) -> Path:
    """A stand-in for `docker compose`: it ignores every argument and prints the given compose-ps JSONL
    on stdout. The script invokes it as `<shim> --profile gateway ps --format json --all`; the shim
    does not parse args, it just emits the fabricated ps output the test wants the script to read."""
    shim = tmp_path / "compose_shim.sh"
    # The JSONL is embedded via a quoted heredoc so no shell expansion mangles the JSON.
    shim.write_text(
        "#!/bin/sh\n"
        "cat <<'COMPOSE_JSON'\n"
        f"{jsonl}\n"
        "COMPOSE_JSON\n",
        encoding="utf-8")
    shim.chmod(0o755)
    return shim


_END_OF_CALL = "\x1e\n"     # the curl shim writes it as \036


def _curl_shim(tmp_path: Path, *, fail: bool = False) -> tuple[Path, Path]:
    """A stand-in for `curl`. It APPENDS one record per invocation to a record file: the full argv joined
    by spaces (so a test can see the URL, the /fail suffix, and the --data-raw body), closed by
    _END_OF_CALL because a body with several failures holds line breaks. When fail=True it also exits
    non-zero (rc=7) to simulate an unreachable monitor. Returns (shim_path, record_path)."""
    record = tmp_path / "curl_calls.log"
    shim = tmp_path / "curl_shim.sh"
    body = (
        "#!/bin/sh\n"
        f'printf "%s\\036\\n" "$*" >> "{record.as_posix()}"\n'
    )
    if fail:
        body += "exit 7\n"
    shim.write_text(body, encoding="utf-8")
    shim.chmod(0o755)
    return shim, record


# A compose ps JSONL where every monitored service is running + healthy (gw-runner has no healthcheck,
# so its Health is legitimately empty). This is the ALL-OK baseline; individual tests mutate one line.
_ALL_OK_JSONL = "\n".join([
    '{"Service":"portal","State":"running","Health":"healthy"}',
    '{"Service":"gateway","State":"running","Health":"healthy"}',
    '{"Service":"clamd","State":"running","Health":"healthy"}',
    '{"Service":"gw-runner","State":"running","Health":""}',
])


def _make_tree(tmp_path: Path, *, compose_jsonl: str = _ALL_OK_JSONL,
               reconcile_action: str = "noop", reconcile_last_run: str | None = None,
               backup_age_days: float = 0.0, curl_fail: bool = False,
               drill: str | None = '{"verdict":"pass","at":"2026-07-10T04:10:00Z",'
                                    '"snapshot":"20260710T032000Z"}') -> dict:
    """Build the data tree + shims and return the env alert.sh runs under.

    - a gateway state dir with a reconcile-status.json (fresh + action=noop by default),
    - a backups dir with ONE snapshot dir (mtime = now by default; older when backup_age_days > 0),
    - a code dir holding deploy/compose.yaml (so the AUSMT_CODE_DIR service check proceeds),
    - a compose shim emitting compose_jsonl and a recording curl shim.
    """
    data = tmp_path / "data"
    state = data / "gateway" / "state"
    state.mkdir(parents=True, exist_ok=True)
    if reconcile_last_run is None:
        reconcile_last_run = _now_iso()
    (state / "reconcile-status.json").write_text(
        '{"last_run":"%s","action":"%s","last_sync_ok":"%s"}'
        % (reconcile_last_run, reconcile_action, _now_iso()),
        encoding="utf-8")

    backups = data / "backups"
    snap = backups / "20260710T032000Z"
    snap.mkdir(parents=True, exist_ok=True)
    if backup_age_days > 0:
        old = datetime.datetime.now().timestamp() - backup_age_days * 86400
        os.utime(snap, (old, old))
    # A healthy box now also carries a recent PASSING restore-drill verdict: "backup fresh" is not
    # "backup restorable", so alert.sh fails on a missing, failed or stale drill record. Tests about
    # the drill itself override this file; every other test wants the healthy-box default.
    if drill is not None:
        (backups / "latest-drill.json").write_text(drill, encoding="utf-8")

    code = tmp_path / "code"
    (code / "deploy").mkdir(parents=True, exist_ok=True)
    (code / "deploy" / "compose.yaml").write_text("services: {}\n", encoding="utf-8")

    compose = _compose_shim(tmp_path, compose_jsonl)
    curl, record = _curl_shim(tmp_path, fail=curl_fail)

    env = dict(os.environ)
    env["AUSMT_ALERT_URL"] = _URL
    env["AUSMT_DATA_DIR"] = str(data)
    env["AUSMT_CODE_DIR"] = str(code)
    env["AUSMT_ALERT_COMPOSE"] = f"sh {compose.as_posix()}"
    env["AUSMT_ALERT_CURL"] = f"sh {curl.as_posix()}"
    # A working python on PATH for the JSON parses (this interpreter's dir).
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    return {"data": data, "state": state, "backups": backups, "code": code,
            "curl_record": record, "env": env}


def _run(tree: dict, env_extra: dict | None = None,
         path_prepend: str | None = None) -> subprocess.CompletedProcess:
    env = dict(tree["env"])
    if env_extra:
        env.update(env_extra)
    if path_prepend:
        env["PATH"] = path_prepend + os.pathsep + env["PATH"]
    return subprocess.run([_SH, str(_SCRIPT)], capture_output=True, text=True, env=env)


def _curl_calls(tree: dict) -> list[str]:
    """Return one string per curl invocation, line breaks in the body included."""
    rec = tree["curl_record"]
    if not rec.exists():
        return []
    return rec.read_text(encoding="utf-8").split(_END_OF_CALL)[:-1]


# --------------------------------------------------------------------------------------------------
# (a) unset AUSMT_ALERT_URL -> exit 0 + loud "not configured" note + NO curl invocation.
# --------------------------------------------------------------------------------------------------

def test_unconfigured_url_exits_zero_with_note_and_no_ping(tmp_path):
    """With AUSMT_ALERT_URL unset/empty, the script prints ONE loud 'not configured' note and exits 0
    WITHOUT ever invoking curl (it must never fake a ping or break the timer). FAILS IF: the exit code
    is nonzero, the note is absent, OR curl was called at all (the shim recorded any invocation)."""
    tree = _make_tree(tmp_path)
    r = _run(tree, env_extra={"AUSMT_ALERT_URL": ""})
    assert r.returncode == 0, r.stderr
    assert "not configured" in r.stderr.lower(), "must print the loud not-configured note"
    assert _curl_calls(tree) == [], "must NOT ping when unconfigured (no fake beat)"


# --------------------------------------------------------------------------------------------------
# (b) all-OK -> exactly ONE curl to $URL (not /fail), exit 0.
# --------------------------------------------------------------------------------------------------

def test_all_ok_sends_exactly_one_success_ping(tmp_path):
    """When every check passes, the script sends EXACTLY ONE curl to the bare $URL (the success beat)
    and exits 0. FAILS IF: zero or >1 curl calls, the call goes to $URL/fail instead of $URL, or the
    exit code is nonzero."""
    tree = _make_tree(tmp_path)
    r = _run(tree)
    assert r.returncode == 0, r.stderr
    calls = _curl_calls(tree)
    assert len(calls) == 1, f"expected exactly one ping, got {calls}"
    assert _URL in calls[0], "the success ping must go to the ping URL"
    assert "/fail" not in calls[0], "an all-OK run must NOT hit the /fail endpoint"


# --------------------------------------------------------------------------------------------------
# (c) each failure class -> curl to $URL/fail with the failure text in the body + nonzero exit.
# --------------------------------------------------------------------------------------------------

def _assert_fail_ping(tree: dict, r: subprocess.CompletedProcess, *needles: str) -> None:
    """Shared failure-criterion: rc!=0, exactly one curl call, it targets $URL/fail, and its body holds
    one line per failure, in the order of `needles`, each naming its needle, and no other line."""
    assert r.returncode != 0, f"a failed check must exit nonzero; stderr={r.stderr}"
    calls = _curl_calls(tree)
    assert len(calls) == 1, f"expected exactly one fail ping, got {calls}"
    assert f"{_URL}/fail" in calls[0], f"a failed check must ping $URL/fail; got {calls[0]}"
    lines = calls[0].splitlines()
    assert len(lines) == len(needles), f"expected {len(needles)} failure line(s), got {lines}"
    for needle, line in zip(needles, lines):
        assert needle in line, f"the fail body must name the failure ({needle!r}); got {line}"


def test_unhealthy_service_pings_fail(tmp_path):
    """A healthchecked service reporting Health=unhealthy => a fail ping naming that service, nonzero
    exit. FAILS IF: the unhealthy service is not detected, the ping does not hit /fail, or the body
    does not name the service."""
    jsonl = _ALL_OK_JSONL.replace(
        '{"Service":"portal","State":"running","Health":"healthy"}',
        '{"Service":"portal","State":"running","Health":"unhealthy"}')
    tree = _make_tree(tmp_path, compose_jsonl=jsonl)
    r = _run(tree)
    _assert_fail_ping(tree, r, "portal")


def test_crashlooping_gw_runner_pings_fail(tmp_path):
    """The healthcheck-LESS gw-runner in State=restarting (the 'stuck at SCANNED' crash-loop)
    => a fail ping naming gw-runner, nonzero exit. This is the headline silent-stall mode; gw-runner has
    no Health, so it must be caught by STATE. FAILS IF: a restarting gw-runner is treated as healthy
    (no fail ping) or the body does not name it."""
    jsonl = _ALL_OK_JSONL.replace(
        '{"Service":"gw-runner","State":"running","Health":""}',
        '{"Service":"gw-runner","State":"restarting","Health":""}')
    tree = _make_tree(tmp_path, compose_jsonl=jsonl)
    r = _run(tree)
    _assert_fail_ping(tree, r, "gw-runner")


def test_disk_over_threshold_pings_fail(tmp_path):
    """Disk usage over AUSMT_ALERT_DISK_PCT => a fail ping with the number, nonzero exit. Forced by
    shimming `df` on PATH to report 99%. FAILS IF: an over-threshold disk is not flagged, or the body
    lacks the percentage."""
    tree = _make_tree(tmp_path)
    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    (fakebin / "df").write_text(
        "#!/bin/sh\n"
        'echo "Filesystem 1024-blocks Used Available Capacity Mounted on"\n'
        'echo "/dev/fake 100 99 1 99% /"\n',
        encoding="utf-8")
    (fakebin / "df").chmod(0o755)
    r = _run(tree, path_prepend=str(fakebin))
    _assert_fail_ping(tree, r, "99%")


def test_reconcile_action_failed_pings_fail(tmp_path):
    """reconcile-status.json with action=failed (a build/verify failure) => a fail ping quoting it,
    nonzero exit. FAILS IF: an action=failed status is not flagged, or the body does not say failed."""
    tree = _make_tree(tmp_path, reconcile_action="failed")
    r = _run(tree)
    _assert_fail_ping(tree, r, "action=failed")


def test_reconcile_action_failed_oom_kill_pings_fail_naming_the_kernel(tmp_path):
    """reconcile-status.json with action=failed AND oom_kill=true (reconcile.sh sets oom_kill from a
    kernel out-of-memory kill inside the failed build's own window, which is visible only in
    `journalctl -k`) => the fail ping SAYS the build was KILLED BY THE KERNEL FOR RUNNING OUT OF
    MEMORY, so the operator's first read names the cause. FAILS IF: the
    ping is the generic 'action=failed' (the incident's silence), or an oom_kill=false status is dressed
    up as an OOM (a false alarm sends an operator shopping for RAM)."""
    tree = _make_tree(tmp_path, reconcile_action="failed")
    (tree["state"] / "reconcile-status.json").write_text(
        '{"last_run":"%s","action":"failed","oom_kill":true,'
        '"log_tail":"KILLED BY THE KERNEL FOR RUNNING OUT OF MEMORY. ..."}' % _now_iso(), encoding="utf-8")
    r = _run(tree)
    _assert_fail_ping(tree, r, "KILLED BY THE KERNEL FOR RUNNING OUT OF MEMORY")
    # and the negative: an ordinary failure stays an ordinary failure
    tree2 = _make_tree(tmp_path / "plain", reconcile_action="failed")
    (tree2["state"] / "reconcile-status.json").write_text(
        '{"last_run":"%s","action":"failed","oom_kill":false,"log_tail":"boom"}' % _now_iso(),
        encoding="utf-8")
    r2 = _run(tree2)
    _assert_fail_ping(tree2, r2, "action=failed")
    assert "KILLED BY THE KERNEL" not in _curl_calls(tree2)[0]


def test_reconcile_action_untracked_blocked_pings_fail_naming_dir(tmp_path):
    """reconcile-status.json with action=untracked_blocked => a fail ping quoting the
    refusal AND naming the offending dir from log_tail, nonzero exit. This is the deploy-side loud
    surface for the guard - the curator's dead-man monitor emails on it, like action=failed.
    FAILS IF: the refusal is treated as a healthy panel state (no fail ping), or the offending dir does
    not reach the alert body."""
    tree = _make_tree(tmp_path, reconcile_action="untracked_blocked")
    # Enrich the status with the dir-naming log_tail the reconcile agent writes.
    (tree["state"] / "reconcile-status.json").write_text(
        '{"last_run":"%s","action":"untracked_blocked",'
        '"log_tail":"REFUSED: untracked entr(y/ies) under surveys/: surveys/test-2026/"}'
        % _now_iso(), encoding="utf-8")
    r = _run(tree)
    _assert_fail_ping(tree, r, "untracked_blocked")
    assert "test-2026" in _curl_calls(tree)[0], "the fail body must name the offending dir from log_tail"


def test_reconcile_stale_pings_fail(tmp_path):
    """reconcile-status.json whose last_run is older than AUSMT_ALERT_RECONCILE_MAX_MIN (the timer
    stalled) => a fail ping saying stale, nonzero exit. Forced with a 2020 last_run. FAILS IF: a stale
    reconcile is treated as fresh (no fail ping) or the body does not flag staleness."""
    tree = _make_tree(tmp_path, reconcile_last_run="2020-01-01T00:00:00Z")
    r = _run(tree)
    _assert_fail_ping(tree, r, "stale")


def test_stale_backup_pings_fail(tmp_path):
    """The newest backup snapshot older than AUSMT_ALERT_BACKUP_MAX_H (default 26h) => a fail ping,
    nonzero exit. Forced by ageing the snapshot dir's mtime 5 days back. FAILS IF: a stale backup is not
    flagged, or the body does not name the snapshot/age."""
    tree = _make_tree(tmp_path, backup_age_days=5)
    r = _run(tree)
    _assert_fail_ping(tree, r, "older than")


# --------------------------------------------------------------------------------------------------
# (d) curl itself failing -> nonzero exit, no crash-hide.
# --------------------------------------------------------------------------------------------------

def test_curl_failure_on_success_path_exits_nonzero(tmp_path):
    """When all checks pass but the success ping cannot be delivered (curl exits non-zero — the box
    could not reach the monitor), the script exits NONZERO with a loud message rather than swallowing
    the error. FAILS IF: the script exits 0 despite the failed ping, or crashes without a message.
    (The monitor's own absent-ping timeout is the ultimate backstop — asserted only via the message.)"""
    tree = _make_tree(tmp_path, curl_fail=True)
    r = _run(tree)
    assert r.returncode != 0, "a failed success-ping must surface as a nonzero exit, not be hidden"
    assert _curl_calls(tree), "curl must have been attempted"
    assert "ping" in r.stderr.lower(), "a failed ping must produce a loud message"


# ==================================================================================================
# (e) alert.sh ALSO writes ops-status.json for the curator ops floor.
# The producer half of the serve-state operations floor. Same shim/black-box posture — every
# assertion reads the emitted ops-status.json (an independent on-disk observable), never the script's
# self-report. All run on the gateway-ci workflow (sh + python + git present); no skip-tripwire entry.
# ==================================================================================================
_OPS_TOP_KEYS = ("generated_at", "timer_period_min", "reconcile", "backups", "alerts", "box",
                 "freshness", "builds", "logs", "kernel")


def _ops_doc(tree: dict) -> dict:
    return json.loads((tree["state"] / "ops-status.json").read_text(encoding="utf-8"))


def _add_retained_build(tree: dict, dir_name: str = "20260710T032000Z", *,
                        provenance_cache: dict | None = None, serving: bool = True) -> Path:
    """Materialise a site-data/builds/<dir_name>/ retained build the ops writer inventories:
    build.json (identity) + build_report.json (stations) + build_provenance.json (the cache
    block) + a build log; optionally the `current` symlink (best-effort — no-op where symlinks are
    unprivileged, e.g. Windows, so the serving marker just does not match)."""
    site = tree["data"] / "site-data"
    bdir = site / "builds" / dir_name
    bdir.mkdir(parents=True, exist_ok=True)
    (site / "logs").mkdir(parents=True, exist_ok=True)
    (bdir / "build.json").write_text(json.dumps(
        {"build_id": "abc1234-def5678-2026-07-10T03:20:00Z", "engine_commit": "abc1234",
         "source_commit": "def5678"}), encoding="utf-8")
    (bdir / "build_report.json").write_text(json.dumps(
        {"surveys": {"s1": {"stations_built": 3}, "s2": {"stations_built": 5}}}), encoding="utf-8")
    if provenance_cache is None:
        provenance_cache = {"enabled": True, "mode": "rw", "salt_fp": "deadbeef0000",
                            "write_errors": 0, "read_errors": 0, "hits": 6, "misses": 0}
    (bdir / "build_provenance.json").write_text(json.dumps({"cache": provenance_cache}),
                                                encoding="utf-8")
    (site / "logs" / f"{dir_name}.build.log").write_text("line1\nBUILD OK\n", encoding="utf-8")
    if serving:
        cur = site / "current"
        try:
            if cur.is_symlink() or cur.exists():
                cur.unlink()
            cur.symlink_to(Path("builds") / dir_name)
        except OSError:
            pass
    return bdir


def test_ops_status_emitted_schema_valid_atomic_ping_unchanged(tmp_path):
    """EMISSION PIN. One alert.sh pass writes a schema-valid ops-status.json into the state dir
    ATOMICALLY (no surviving .tmp), AND the dead-man ping behaviour is UNCHANGED - an all-OK run still
    sends EXACTLY ONE success beat to $URL (never /fail). FAILS IF: ops-status.json is absent, is not
    valid JSON, is missing any required top-level block, a .tmp orphan survives, OR the ping call
    count/target changed (the ping and the ops-write must stay independent)."""
    tree = _make_tree(tmp_path)
    _add_retained_build(tree)
    r = _run(tree)
    # dead-man ping UNCHANGED: exactly one success beat, to $URL, not /fail.
    assert r.returncode == 0, r.stderr
    calls = _curl_calls(tree)
    assert len(calls) == 1 and _URL in calls[0] and "/fail" not in calls[0], calls
    # ops-status.json: present, valid, complete.
    ops = tree["state"] / "ops-status.json"
    assert ops.exists(), "ops-status.json must be written each run"
    doc = json.loads(ops.read_text(encoding="utf-8"))
    for key in _OPS_TOP_KEYS:
        assert key in doc, f"ops-status.json missing top-level {key!r}: {sorted(doc)}"
    assert doc["generated_at"].endswith("Z") and "T" in doc["generated_at"], doc["generated_at"]
    assert set(doc["freshness"]) == {"code", "surveys_live"}, "freshness must cover BOTH repos"
    assert isinstance(doc["builds"], list) and doc["builds"], "retained-build inventory must be listed"
    # atomic: no orphan tmp left behind.
    assert list(tree["state"].glob("ops-status.json.tmp*")) == [], "atomic write left a tmp orphan"


def test_ops_status_builds_carry_a4_cache_forensics_producer_truth(tmp_path):
    """PRODUCER-TRUTH PIN. The cache forensics (salt_fp / write_errors / read_errors) are
    produced by engine.extract.cache.BuildCache.counters() and land in build_provenance.json's
    TOP-LEVEL `cache` block - NOT in build.json or build_report.json (verified against
    build_portal.py). alert.sh must lift them from that exact file into ops-status.json builds[].cache.
    Driven by the REAL cache producer (constructed here, not a hand-typed block), so a field rename in
    the engine reds this pin. FAILS IF: alert.sh reads the counters from the wrong file, drops one, or
    the producer's field names drift out from under the reader.

    Uses the real producer's counters() rather than a full engine sample-survey build (which would
    need mt_metadata + the allow-listed skip): the direct construction exercises the SAME producer
    that writes build_provenance.json and runs on every workflow, so the field contract is pinned without
    a stack dependency."""
    import sys as _sys
    eng = str(Path(__file__).resolve().parents[2] / "engine" / "extract")
    _sys.path.insert(0, eng)
    try:
        import cache as cache_mod
    finally:
        if eng in _sys.path:
            _sys.path.remove(eng)
    bc = cache_mod.BuildCache(tmp_path / "cachedir", engine_commit="testpin", lib_versions={},
                              contract_digest="contract-x", disabled_reason="producer-truth pin")
    real_cache = bc.counters()
    for k in ("salt_fp", "write_errors", "read_errors"):
        assert k in real_cache, f"engine cache.counters() no longer exposes {k!r}: {real_cache}"
    tree = _make_tree(tmp_path)
    _add_retained_build(tree, provenance_cache=real_cache)
    r = _run(tree)
    assert r.returncode == 0, r.stderr
    doc = _ops_doc(tree)
    assert doc["builds"], "the retained-build inventory must list the build"
    got = doc["builds"][0]["cache"]
    assert got["salt_fp"] == real_cache["salt_fp"], (got, real_cache)
    assert got["write_errors"] == real_cache["write_errors"], (got, real_cache)
    assert got["read_errors"] == real_cache["read_errors"], (got, real_cache)


def test_ops_status_builds_carry_peak_rss_from_build_report(tmp_path):
    """The ops floor's build inventory carries each retained build's memory high-water mark, lifted
    from build_report.json's `peak_rss_mib`. A pre-fix report without
    the field yields null, never a crash or a fabricated number. FAILS IF: the value is dropped, read
    from the wrong file, or a missing field breaks the inventory."""
    tree = _make_tree(tmp_path)
    bdir = _add_retained_build(tree)
    rep = json.loads((bdir / "build_report.json").read_text(encoding="utf-8"))
    rep["peak_rss_mib"] = 913.4
    (bdir / "build_report.json").write_text(json.dumps(rep), encoding="utf-8")
    old = _add_retained_build(tree, dir_name="20260701T000000Z", serving=False)   # a pre-fix report
    assert "peak_rss_mib" not in json.loads((old / "build_report.json").read_text(encoding="utf-8"))
    r = _run(tree)
    assert r.returncode == 0, r.stderr
    by_dir = {b["dir"]: b for b in _ops_doc(tree)["builds"]}
    assert by_dir["20260710T032000Z"]["peak_rss_mib"] == 913.4, by_dir
    assert by_dir["20260701T000000Z"]["peak_rss_mib"] is None, by_dir


def test_ops_status_written_when_alerting_unconfigured(tmp_path):
    """The ops floor is INDEPENDENT of the external monitor: ops-status.json is written even when
    AUSMT_ALERT_URL is unset (and NO ping is sent — the dead-man behaviour is untouched, matching the
    (a) test). FAILS IF: an unconfigured box writes no ops-status.json, a ping was sent, or
    alerts.installed does not reflect the missing URL."""
    tree = _make_tree(tmp_path)
    r = _run(tree, env_extra={"AUSMT_ALERT_URL": ""})
    assert r.returncode == 0, r.stderr
    assert _curl_calls(tree) == [], "no ping when unconfigured (dead-man behaviour untouched)"
    ops = tree["state"] / "ops-status.json"
    assert ops.exists(), "ops-status.json must be written even on an unconfigured box"
    assert _ops_doc(tree)["alerts"]["installed"] is False, "alerts.installed must reflect no URL"


def test_ops_status_sync_failed_streak_increments_across_runs(tmp_path):
    """INCIDENT-AS-TEST, producer side. A reconcile action=sync_failed that persists must be visible
    as a GROWING streak (count + a stable `since`), not a silent single line - the incident where a
    sync_failed hid for 4 h. FAILS IF: the streak does not accumulate across passes, or `since` is
    not carried forward from the first failing pass."""
    tree = _make_tree(tmp_path, reconcile_action="sync_failed")   # fresh last_run
    _run(tree)
    d1 = _ops_doc(tree)
    assert d1["reconcile"]["sync_failed"] is True, d1["reconcile"]
    assert d1["reconcile"]["sync_failed_streak"] == 1, d1["reconcile"]
    since1 = d1["reconcile"]["sync_failed_since"]
    assert since1, "the first failing pass must record a sync_failed_since"
    _run(tree)   # still failing -> streak grows, since preserved
    d2 = _ops_doc(tree)
    assert d2["reconcile"]["sync_failed_streak"] == 2, d2["reconcile"]
    assert d2["reconcile"]["sync_failed_since"] == since1, d2["reconcile"]


# --------------------------------------------------------------------------------------------------
# (f) Stage 2b-ii: PERSISTENT-PAUSE alarm + pending-intent facts. A single
# fresh pause is fine; a pause active or SLOW-RE-ARMED past the cumulative threshold (24 h) must fail a
# check AND surface as an ops-floor fact — an authenticated attacker cannot silently keep serving
# frozen. The pending privileged intents + the actions audit tail are surfaced read-only for the serve
# screen. Assertions read the emitted ops-status.json + the curl record (independent observables).
# --------------------------------------------------------------------------------------------------

def _iso_ago(hours: float) -> str:
    return (datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_fresh_pause_is_active_not_persistent(tmp_path):
    """Non-vacuous control. A pause.flag present with NO prior continuous span is active but NOT
    persistent: ops-status.pause.active is true, persistent is false, and the box still sends a SUCCESS
    beat (no /fail). FAILS IF a brand-new pause trips the persistent alarm."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "pause.flag").write_text(
        json.dumps({"paused_at": _now_iso(), "requested_by": "curator1"}), encoding="utf-8")
    r = _run(tree)
    ops = _ops_doc(tree)
    assert ops["pause"]["active"] is True, ops["pause"]
    assert ops["pause"]["persistent"] is False, ops["pause"]
    calls = tree["curl_record"].read_text(encoding="utf-8") if tree["curl_record"].exists() else ""
    assert "/fail" not in calls, f"a fresh pause must not fire the fail ping: {calls}"
    assert r.returncode == 0


def test_persistent_pause_alarms_and_fails(tmp_path):
    """PERSISTENT-PAUSE PIN. A pause whose CONTINUOUS span (carried first_seen from the
    previous ops-status.json) exceeds the cumulative threshold flips ops-status.pause.persistent true
    AND fires the fail ping with a pause message — even though the CURRENT flag is freshly re-armed.
    FAILS IF a slow-drip re-armed pause stays invisible (the single-flag age check it defeats)."""
    tree = _make_tree(tmp_path)
    # A freshly RE-ARMED flag (its own paused_at is recent — a single-flag check would see it fresh).
    (tree["state"] / "pause.flag").write_text(
        json.dumps({"paused_at": _now_iso(), "requested_by": "curator1"}), encoding="utf-8")
    # ...but the previous ops-status.json shows the pause has been continuously active for 30 h.
    (tree["state"] / "ops-status.json").write_text(json.dumps({
        "generated_at": _iso_ago(0.25),
        "pause": {"active": True, "first_seen": _iso_ago(30), "persistent": False}}), encoding="utf-8")
    r = _run(tree)
    ops = _ops_doc(tree)
    assert ops["pause"]["active"] is True and ops["pause"]["persistent"] is True, ops["pause"]
    assert ops["pause"]["cumulative_hours"] is not None and ops["pause"]["cumulative_hours"] >= 24, ops["pause"]
    calls = tree["curl_record"].read_text(encoding="utf-8")
    assert "/fail" in calls, "a persistent pause must fire the fail ping"
    assert "PAUSED" in calls or "pause" in calls.lower(), f"the fail body must name the pause: {calls}"
    assert r.returncode == 1, "a persistent-pause failure must exit nonzero (journal-visible)"


def test_pending_intents_and_audit_tail_surfaced(tmp_path):
    """PENDING-INTENT FACTS. ops-status.json surfaces the pending privileged intents and
    the recent actions-audit.log tail so the serve screen can show what is queued/in-flight and the
    recent action outcomes. FAILS IF a pending intent or the audit tail is not surfaced."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "update.request").write_text('{"requested_by":"c1"}', encoding="utf-8")
    (tree["state"] / "actions-audit.log").write_text(
        "2026-07-12T00:00:00Z intent=backup by=curator1 id=- outcome=ok: snapshot taken\n",
        encoding="utf-8")
    _run(tree)
    ops = _ops_doc(tree)
    assert "actions" in ops, f"ops-status must carry an actions block: {sorted(ops)}"
    assert "update" in ops["actions"]["pending"], ops["actions"]
    assert any("intent=backup" in ln for ln in ops["actions"]["audit_tail"]), ops["actions"]["audit_tail"]


def test_expired_pause_flag_does_not_alarm(tmp_path):
    """PAUSE-EXPIRY PIN. An EXPIRED pause.flag (mtime older than the expiry reconcile honours) is IGNORED by
    reconcile — so it is NOT freezing serving and must NOT alarm, even if a stale ops-status shows a
    long prior span. FAILS IF an expired flag still trips the persistent-pause alarm (alarming on a
    non-freeze). Non-vacuous vs test_persistent_pause_alarms_and_fails (a FRESH re-armed flag DOES)."""
    tree = _make_tree(tmp_path)
    flag = tree["state"] / "pause.flag"
    flag.write_text(json.dumps({"paused_at": _iso_ago(30)}), encoding="utf-8")
    old = datetime.datetime.now().timestamp() - 7 * 3600      # 7 h old; expiry default 360 min (6 h)
    os.utime(flag, (old, old))
    (tree["state"] / "ops-status.json").write_text(json.dumps({
        "generated_at": _iso_ago(0.25),
        "pause": {"active": True, "first_seen": _iso_ago(30), "persistent": False}}), encoding="utf-8")
    r = _run(tree, env_extra={"AUSMT_RECONCILE_PAUSE_EXPIRY_MIN": "360"})
    ops = _ops_doc(tree)
    assert ops["pause"]["active"] is False, "an expired flag is not freezing => not active"
    assert ops["pause"]["persistent"] is False, ops["pause"]
    calls = tree["curl_record"].read_text(encoding="utf-8") if tree["curl_record"].exists() else ""
    assert "/fail" not in calls, f"an expired pause must not fire the fail ping: {calls}"
    assert r.returncode == 0


def test_persistent_rollback_pin_alarms_and_fails(tmp_path):
    """ROLLBACK-FLOOR PIN. A rollback.pin held continuously past the threshold (carried first_seen) raises an
    ops-floor fact AND fires the fail ping — a pin freezes auto-rebuild with no expiry, so it needs the
    same visibility as a persistent pause. FAILS IF a long-standing pin stays silent."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "rollback.pin").write_text(
        json.dumps({"pinned_build": "20260101T000000Z", "pinned_at": _iso_ago(30)}), encoding="utf-8")
    (tree["state"] / "ops-status.json").write_text(json.dumps({
        "generated_at": _iso_ago(0.25),
        "pin": {"active": True, "first_seen": _iso_ago(30), "persistent": False}}), encoding="utf-8")
    r = _run(tree)
    ops = _ops_doc(tree)
    assert ops["pin"]["active"] is True and ops["pin"]["persistent"] is True, ops["pin"]
    assert ops["pin"]["cumulative_hours"] is not None and ops["pin"]["cumulative_hours"] >= 24, ops["pin"]
    calls = tree["curl_record"].read_text(encoding="utf-8")
    assert "/fail" in calls and ("pin" in calls.lower()), f"a persistent pin must fire the fail ping: {calls}"
    assert r.returncode == 1


def test_fresh_pin_active_not_persistent(tmp_path):
    """Non-vacuous control for the rollback-floor pin: a freshly-set pin is active but NOT
    persistent (no fail ping)."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "rollback.pin").write_text(
        json.dumps({"pinned_build": "20260101T000000Z", "pinned_at": _now_iso()}), encoding="utf-8")
    r = _run(tree)
    ops = _ops_doc(tree)
    assert ops["pin"]["active"] is True and ops["pin"]["persistent"] is False, ops["pin"]
    calls = tree["curl_record"].read_text(encoding="utf-8") if tree["curl_record"].exists() else ""
    assert "/fail" not in calls
    assert r.returncode == 0


# ---- section-5 review: presence is not restorability --------------------------------------------

def test_missing_restore_drill_verdict_fails_the_ping(tmp_path):
    """'backup present + fresh' is exactly the pair that reads green while the bytes are
    unrestorable. With no drill verdict ever recorded, the run must FAIL and name the fix.

    FAILS IF a box that has never proved a restore still pings success."""
    tree = _make_tree(tmp_path, drill=None)
    r = _run(tree)
    assert r.returncode != 0, "a box with no restore-drill verdict must not ping success"
    body = "\n".join(_curl_calls(tree))
    assert "/fail" in body, body
    assert "restore drill" in body and "ausmt-drill" in body, \
        f"the failure must name the drill and how to install it: {body}"


def test_failed_restore_drill_verdict_fails_the_ping(tmp_path):
    """A drill that ran and FAILED is the loudest possible signal: the newest snapshot did not
    restore. It must fail even though the snapshot is present and fresh."""
    tree = _make_tree(tmp_path, drill='{"verdict":"fail","at":"2026-07-10T04:10:00Z",'
                                      '"snapshot":"20260710T032000Z"}')
    r = _run(tree)
    assert r.returncode != 0, "a FAILED restore drill must fail the ping"
    body = "\n".join(_curl_calls(tree))
    assert "restore drill FAILED" in body, body


def test_stale_restore_drill_verdict_fails_the_ping(tmp_path):
    """A verdict that was written once and then stopped being refreshed means the drill timer has
    died: restorability is not proven, so it must fail rather than rest on an old pass."""
    tree = _make_tree(tmp_path)
    verdict = tree["backups"] / "latest-drill.json"
    old = datetime.datetime.now().timestamp() - 20 * 86400        # 20 days, past the 8-day default
    os.utime(verdict, (old, old))
    r = _run(tree)
    assert r.returncode != 0, "a stale restore-drill verdict must fail the ping"
    body = "\n".join(_curl_calls(tree))
    assert "older than" in body, body


def test_a_recent_passing_drill_does_not_fail(tmp_path):
    """Non-vacuity: the healthy-box default (a recent pass) must NOT fail, or the three pins above
    would be satisfied by a check that always fires."""
    r = _run(_make_tree(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr


# --------------------------------------------------------------------------------------------------
# (g) KERNEL-SIDE resource exhaustion: the half of the box no user-space check can see.
# `docker compose ps`, `df` and every RSS figure in the build report can all read green while the
# KERNEL is the thing running out: unreclaimable slab (SUnreclaim) grows without any process owning
# it, and a firmware ACPI event storm burns a whole core without a container ever noticing. Both are
# read from procfs, both are overridable to a fixture file so the pins run off-box, and both must
# stay silent on a host that has no procfs at all (the dead-man ping already covers a dead box).
# --------------------------------------------------------------------------------------------------

def _body(tree: dict) -> str:
    return "\n".join(_curl_calls(tree))


def _epoch_now() -> int:
    return int(datetime.datetime.now(datetime.timezone.utc).timestamp())


_ACPI_TOTAL = 3145573        # the fixture's per-CPU acpi columns, summed (2103455 + 1042118)


def test_kernel_slab_under_threshold_records_the_value_and_does_not_fail(tmp_path):
    """NON-VACUITY + the ops fact. A healthy box's SUnreclaim (270 MB in the fixture) is RECORDED in
    ops-status.json every pass, so an operator can watch the trend before it is an outage, and it
    does NOT fail the ping. FAILS IF: an idle-level slab trips the alarm, or the value is not carried
    into the ops document (a threshold with no visible series is a cliff, not a gauge)."""
    tree = _make_tree(tmp_path)
    _run(tree, env_extra={"AUSMT_ALERT_MEMINFO": str(_FIXTURES / "proc-meminfo.healthy")})
    kernel = _ops_doc(tree)["kernel"]
    assert kernel["sunreclaim_mb"] == 270, kernel
    assert kernel["sunreclaim_max_mb"] == 2048, kernel
    assert "SUnreclaim" not in _body(tree), _body(tree)


def test_kernel_slab_over_threshold_pings_fail_naming_the_size_and_the_fix(tmp_path):
    """KERNEL-MEMORY PIN. Unreclaimable slab past AUSMT_ALERT_SUNRECLAIM_MB means the kernel is
    leaking memory no process holds, and the box wedges once it exhausts RAM. The fail ping must name
    the SIZE and the operator's move (capture /proc/meminfo + /proc/slabinfo, reboot before the wedge)
    rather than leave a number to be interpreted. FAILS IF: a multi-gigabyte slab pings success, or
    the body does not carry the size."""
    tree = _make_tree(tmp_path)
    _run(tree, env_extra={"AUSMT_ALERT_MEMINFO": str(_FIXTURES / "proc-meminfo.leaking")})
    kernel = _ops_doc(tree)["kernel"]
    assert kernel["sunreclaim_mb"] == 11980, kernel
    body = _body(tree)
    assert f"{_URL}/fail" in body, body
    assert "SUnreclaim" in body and "11980" in body, body
    assert "slabinfo" in body and "reboot" in body.lower(), body


def test_kernel_slab_unknown_when_meminfo_is_absent_or_silent(tmp_path):
    """UNKNOWN IS NOT A FAILURE. A host with no procfs (a Mac or a container without /proc/meminfo)
    and a kernel whose meminfo omits SUnreclaim both record UNKNOWN and ping success: the check has
    no reading, and a check with no reading must not manufacture an outage. FAILS IF: a missing file
    or a missing line fails the ping, or is recorded as a number."""
    tree = _make_tree(tmp_path)
    _run(tree, env_extra={"AUSMT_ALERT_MEMINFO": str(tmp_path / "no-such-meminfo")})
    assert _ops_doc(tree)["kernel"]["sunreclaim_mb"] is None, _ops_doc(tree)["kernel"]
    assert "SUnreclaim" not in _body(tree), _body(tree)
    tree2 = _make_tree(tmp_path / "silent")
    _run(tree2, env_extra={"AUSMT_ALERT_MEMINFO": str(_FIXTURES / "proc-meminfo.no-sunreclaim")})
    assert _ops_doc(tree2)["kernel"]["sunreclaim_mb"] is None, _ops_doc(tree2)["kernel"]
    assert "SUnreclaim" not in _body(tree2), _body(tree2)


def test_acpi_first_run_records_the_sample_and_does_not_fail(tmp_path):
    """FIRST-RUN PIN. An interrupt COUNT is meaningless alone; only the RATE between two samples says
    a storm. The first pass therefore records the sample (count + timestamp, in the state dir beside
    ops-status.json) and passes, with no rate to report. FAILS IF: the first pass invents a rate,
    fails the ping, or records nothing (leaving every later pass a first pass)."""
    tree = _make_tree(tmp_path)
    _run(tree, env_extra={"AUSMT_ALERT_INTERRUPTS": str(_FIXTURES / "proc-interrupts.acpi")})
    kernel = _ops_doc(tree)["kernel"]
    assert kernel["acpi_interrupts"] == _ACPI_TOTAL, kernel
    assert kernel["acpi_per_min"] is None, kernel
    sample = json.loads((tree["state"] / "acpi-sample.json").read_text(encoding="utf-8"))
    assert sample["count"] == _ACPI_TOTAL, sample
    assert sample["at"].endswith("Z"), sample
    assert "storming" not in _body(tree), _body(tree)


def test_acpi_storm_rate_over_threshold_pings_fail_naming_the_gpe_fix(tmp_path):
    """ACPI-STORM PIN. A GPE that will not clear re-fires the System Control Interrupt thousands of
    times a second and burns a core, while every service check stays green. Against a sample one
    minute old the rate must be computed and, past AUSMT_ALERT_SCI_PER_MIN, fail the ping naming the
    operator's move (read /sys/firmware/acpi/interrupts/gpe*, mask the storming GPE).

    FAILS IF: a storm pings success, the rate is not carried into the ops document, or (the
    non-vacuous half below) an ordinary interrupt rate is dressed up as a storm."""
    tree = _make_tree(tmp_path)
    interrupts = str(_FIXTURES / "proc-interrupts.acpi")
    (tree["state"] / "acpi-sample.json").write_text(json.dumps(
        {"count": _ACPI_TOTAL - 100000, "at": _iso_ago(1 / 60.0), "epoch": _epoch_now() - 60}),
        encoding="utf-8")
    _run(tree, env_extra={"AUSMT_ALERT_INTERRUPTS": interrupts})
    kernel = _ops_doc(tree)["kernel"]
    # The pass takes a moment to reach the check, so the elapsed second count is not exactly 60: the
    # assertion is on the ORDER of the rate, which is what separates a storm from a quiet box.
    assert 90000 <= kernel["acpi_per_min"] <= 100000, kernel
    assert kernel["acpi_max_per_min"] == 600, kernel
    body = _body(tree)
    assert f"{_URL}/fail" in body, body
    assert "storming" in body and "gpe" in body.lower(), body
    # ...and the non-vacuous half: a normal box ticks a few interrupts a minute and must stay quiet.
    calm = _make_tree(tmp_path / "calm")
    (calm["state"] / "acpi-sample.json").write_text(json.dumps(
        {"count": _ACPI_TOTAL - 100, "at": _iso_ago(1 / 60.0), "epoch": _epoch_now() - 60}),
        encoding="utf-8")
    _run(calm, env_extra={"AUSMT_ALERT_INTERRUPTS": interrupts})
    assert 80 <= _ops_doc(calm)["kernel"]["acpi_per_min"] <= 100, _ops_doc(calm)["kernel"]
    assert "storming" not in _body(calm), _body(calm)


def test_acpi_row_is_found_when_the_sci_line_is_shared(tmp_path):
    """SHARED-SCI PIN. Linux prints every driver bound to a line in the action column, so a box whose
    System Control Interrupt shares its IRQ reads "acpi, pcieport" rather than "acpi". The row must
    still be found: a matcher anchored to the LAST field stops watching the moment a second driver
    binds, and stops silently, which is the failure this alert exists to prevent.

    FAILS IF: the shared row is not counted (rate absent or zero against a one-minute-old sample)."""
    tree = _make_tree(tmp_path)
    shared = str(_FIXTURES / "proc-interrupts.acpi-shared")
    (tree["state"] / "acpi-sample.json").write_text(json.dumps(
        {"count": _ACPI_TOTAL - 100000, "at": _iso_ago(1 / 60.0), "epoch": _epoch_now() - 60}),
        encoding="utf-8")
    _run(tree, env_extra={"AUSMT_ALERT_INTERRUPTS": shared})
    kernel = _ops_doc(tree)["kernel"]
    assert kernel.get("acpi_interrupts") == _ACPI_TOTAL, kernel
    assert 90000 <= (kernel.get("acpi_per_min") or 0) <= 100000, kernel


def test_acpi_unknown_when_the_interrupts_file_is_absent(tmp_path):
    """The procfs twin of the meminfo case: no /proc/interrupts means no reading, which is UNKNOWN
    and never a failure. FAILS IF: an absent file fails the ping or fabricates a count."""
    tree = _make_tree(tmp_path)
    _run(tree, env_extra={"AUSMT_ALERT_INTERRUPTS": str(tmp_path / "no-such-interrupts")})
    kernel = _ops_doc(tree)["kernel"]
    assert kernel["acpi_interrupts"] is None and kernel["acpi_per_min"] is None, kernel
    assert not (tree["state"] / "acpi-sample.json").exists(), "no reading must write no sample"
    assert "storming" not in _body(tree), _body(tree)


def test_a_failed_publish_to_the_serving_replica_pings_fail(tmp_path):
    """reconcile-status.json with publish=failed: the box serves the right build and the public
    replica does not. The dead-man ping must say so with the sender's own words, whatever the
    action was. FAILS IF a noop pass that failed to publish reads as healthy."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "reconcile-status.json").write_text(
        '{"last_run":"%s","action":"noop","publish":"failed",'
        '"publish_detail":"publish: FAILED at step rsync-build: connection refused"}'
        % _now_iso(), encoding="utf-8")
    r = _run(tree)
    _assert_fail_ping(tree, r, "publish=failed")
    assert "rsync-build" in _curl_calls(tree)[0]


def test_a_skipped_or_ok_publish_does_not_ping_fail(tmp_path):
    for state in ("ok", "skipped"):
        tree = _make_tree(tmp_path / state)
        (tree["state"] / "reconcile-status.json").write_text(
            '{"last_run":"%s","action":"noop","publish":"%s"}' % (_now_iso(), state),
            encoding="utf-8")
        _run(tree)
        assert "publish=" not in " ".join(_curl_calls(tree)), (state, _curl_calls(tree))


# --------------------------------------------------------------------------------------------------
# (h) THE ALERT ITSELF. A check that stopped part way, printed nothing or had no usable threshold has
# not passed. Each case below must fail-ping, name the check or the setting, and never print the
# all-OK line.
# --------------------------------------------------------------------------------------------------

def _assert_alert_at_fault(tree: dict, r: subprocess.CompletedProcess, *needles: str) -> None:
    """Require a fail ping, a nonzero exit, a named fault and no all-OK line."""
    body = _body(tree)
    assert "all checks OK" not in r.stdout, f"stdout={r.stdout} stderr={r.stderr}"
    assert r.returncode != 0, r.stdout + r.stderr
    assert body.count(_URL) == 1 and f"{_URL}/fail" in body, f"expected one fail ping, got {body!r}"
    for needle in needles:
        assert needle in body, f"the fail body must carry {needle!r}; got {body!r}"
    assert "checks FAILED (the alert itself could not judge: " in r.stdout, r.stdout


def _silent_python(tmp_path: Path) -> str:
    """Return a PATH entry whose python exits 0 without printing anything."""
    fakebin = tmp_path / "silentbin"
    fakebin.mkdir()
    for name in ("python3", "python"):
        (fakebin / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (fakebin / name).chmod(0o755)
    return str(fakebin)


def _roomy_disk(tmp_path: Path) -> str:
    """Return a PATH entry whose df reports 10% used, whatever this host holds."""
    fakebin = tmp_path / "roomybin"
    fakebin.mkdir()
    (fakebin / "df").write_text(
        "#!/bin/sh\n"
        'echo "Filesystem 1024-blocks Used Available Capacity Mounted on"\n'
        'echo "/dev/fake 100 10 90 10% /"\n',
        encoding="utf-8")
    (fakebin / "df").chmod(0o755)
    return str(fakebin)


def test_every_check_passing_prints_the_all_ok_line(tmp_path):
    """NON-VACUITY: a healthy box still reads as healthy.

    FAILS IF the all-OK line or the one success ping is missing."""
    tree = _make_tree(tmp_path)
    r = _run(tree, path_prepend=_roomy_disk(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "all checks OK" in r.stdout, r.stdout
    assert _curl_calls(tree) == [f"-fsS -m 10 --retry 3 {_URL}"], _curl_calls(tree)
    assert _ops_doc(tree)["alerts"]["checks_ok"] is True


def test_a_reconcile_check_that_crashes_is_not_ok(tmp_path):
    """A status file holding a JSON list stops the reader with an exception.

    FAILS IF the empty output of the stopped reader reads as healthy."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "reconcile-status.json").write_text("[]", encoding="utf-8")
    r = _run(tree)
    _assert_alert_at_fault(tree, r, "alert: the reconcile check could not run")


def test_a_services_check_that_crashes_is_not_ok(tmp_path):
    """A ps record whose State is a number stops the reader.

    FAILS IF the services count as healthy."""
    jsonl = _ALL_OK_JSONL.replace('"State":"running"', '"State":1', 1)
    tree = _make_tree(tmp_path, compose_jsonl=jsonl)
    r = _run(tree)
    _assert_alert_at_fault(tree, r, "alert: the services check could not run")


def test_a_check_that_prints_nothing_is_not_ok(tmp_path):
    """A reader that exits 0 with no output has given no verdict.

    FAILS IF silence reads as healthy."""
    tree = _make_tree(tmp_path)
    r = _run(tree, path_prepend=_silent_python(tmp_path))
    _assert_alert_at_fault(tree, r, "alert: the services check could not run",
                           "alert: the reconcile check could not run")


def test_a_check_that_stops_the_shell_is_named(tmp_path):
    """A leading zero in the stored sample is a shell arithmetic error.

    It ends the script in some shells and only the check in others. FAILS IF either outcome is an
    all-OK run, or a run that ends without a fail ping naming the check."""
    tree = _make_tree(tmp_path)
    (tree["state"] / "acpi-sample.json").write_text('{"count": 08, "epoch": 08}', encoding="utf-8")
    r = _run(tree, env_extra={"AUSMT_ALERT_INTERRUPTS": str(_FIXTURES / "proc-interrupts.acpi")})
    _assert_alert_at_fault(tree, r, "alert: the acpi check could not run")


_NUMERIC_SETTINGS = {
    "AUSMT_ALERT_DISK_PCT": "disk",
    "AUSMT_ALERT_RECONCILE_MAX_MIN": "reconcile",
    "AUSMT_ALERT_SYNC_MAX_H": "survey-sync",
    "AUSMT_ALERT_BACKUP_MAX_H": "backup",
    "AUSMT_ALERT_DRILL_MAX_H": "backup",
    "AUSMT_ALERT_PAUSE_MAX_H": "pause",
    "AUSMT_ALERT_PIN_MAX_H": "pin",
    "AUSMT_RECONCILE_PAUSE_EXPIRY_MIN": "pause",
    "AUSMT_ALERT_SUNRECLAIM_MB": "kernel-memory",
    "AUSMT_ALERT_SCI_PER_MIN": "acpi",
    "AUSMT_ALERT_PERIOD_MIN": "ops-status",
}


@pytest.mark.parametrize("setting", sorted(_NUMERIC_SETTINGS))
def test_a_threshold_that_is_not_a_number_is_named(tmp_path, setting):
    """A mistyped setting is named, and so is the check that needs it.

    FAILS IF the setting is dropped in silence or the check counts as OK."""
    tree = _make_tree(tmp_path)
    r = _run(tree, env_extra={setting: "45m"})
    _assert_alert_at_fault(tree, r, f"alert: {setting} is not a plain whole number")
    assert _NUMERIC_SETTINGS[setting] in r.stdout, r.stdout


@pytest.mark.parametrize("setting", sorted(_NUMERIC_SETTINGS))
def test_a_threshold_with_a_trailing_comment_is_named(tmp_path, setting):
    """systemd keeps a comment on the same line as part of the value.

    FAILS IF such a value reads as healthy or stops the run before the fail ping."""
    tree = _make_tree(tmp_path)
    r = _run(tree, env_extra={setting: "85            # percent used (default 85)"})
    _assert_alert_at_fault(tree, r, f"alert: {setting} is not a plain whole number")
    assert _NUMERIC_SETTINGS[setting] in r.stdout, r.stdout


@pytest.mark.parametrize("value", ["-5", "1.5", "08", "99999999999999999999", " 85"])
def test_a_number_the_shell_would_misread_is_named(tmp_path, value):
    """Only digits the shell reads as the same whole number are accepted.

    A leading zero is octal in shell arithmetic, and a long number overflows. FAILS IF any of these
    values is used or dropped in silence."""
    tree = _make_tree(tmp_path)
    r = _run(tree, env_extra={"AUSMT_ALERT_DISK_PCT": value})
    _assert_alert_at_fault(tree, r, "alert: AUSMT_ALERT_DISK_PCT is not a plain whole number")


def test_a_bad_threshold_still_checks_against_the_default(tmp_path):
    """A stale reconcile must surface beside the bad setting.

    FAILS IF the typing slip hides the fault, or the ops document is not written with checks_ok
    false."""
    tree = _make_tree(tmp_path, reconcile_last_run="2020-01-01T00:00:00Z")
    r = _run(tree, env_extra={"AUSMT_ALERT_RECONCILE_MAX_MIN": "45m"})
    _assert_alert_at_fault(tree, r, "AUSMT_ALERT_RECONCILE_MAX_MIN", "stale: last_run")
    assert _ops_doc(tree)["alerts"]["checks_ok"] is False


@pytest.mark.parametrize("record", ["", "{", '{"verdict":"unknown"}'])
def test_a_drill_record_without_a_verdict_is_not_ok(tmp_path, record):
    """An empty or damaged drill record proves nothing.

    FAILS IF only an explicit fail is refused."""
    tree = _make_tree(tmp_path, drill=record)
    r = _run(tree)
    _assert_alert_at_fault(tree, r, "alert: the backup check could not run")


@pytest.mark.parametrize("flag,stamp,check", [("pause.flag", "paused_at", "pause"),
                                              ("rollback.pin", "pinned_at", "pin")])
def test_a_freeze_whose_age_cannot_be_read_is_not_ok(tmp_path, flag, stamp, check):
    """A freeze with an unreadable start time has no length to compare.

    FAILS IF it reads as short."""
    tree = _make_tree(tmp_path)
    (tree["state"] / flag).write_text(json.dumps({stamp: "yesterday"}), encoding="utf-8")
    r = _run(tree)
    _assert_alert_at_fault(tree, r, f"alert: the {check} check could not run")


def test_a_kernel_reading_that_is_not_a_number_is_not_ok(tmp_path):
    """A present SUnreclaim row with no number is a broken reading.

    FAILS IF it reads as healthy, as an absent row does."""
    tree = _make_tree(tmp_path)
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal: 1 kB\nSUnreclaim: unknown kB\n", encoding="utf-8")
    r = _run(tree, env_extra={"AUSMT_ALERT_MEMINFO": str(meminfo)})
    _assert_alert_at_fault(tree, r, "alert: the kernel-memory check could not run")


@pytest.mark.parametrize("ending", ["exit 1", "kill -9 $$"])
def test_a_compose_listing_that_failed_is_not_ok(tmp_path, ending):
    """A listing that ends in an error may be incomplete, however healthy its rows.

    FAILS IF the healthy rows alone make the services check count as OK."""
    tree = _make_tree(tmp_path)
    with (tmp_path / "compose_shim.sh").open("a", encoding="utf-8") as shim:
        shim.write(ending + "\n")
    r = _run(tree, path_prepend=_roomy_disk(tmp_path))
    _assert_alert_at_fault(tree, r, "alert: the services check could not run")


def test_a_systemctl_that_cannot_answer_is_not_ok(tmp_path):
    """No answer about the backup unit is not an answer of healthy.

    FAILS IF an empty reply from systemctl leaves the backup check counted as OK."""
    tree = _make_tree(tmp_path)
    bin_dir = _roomy_disk(tmp_path)
    systemctl = Path(bin_dir) / "systemctl"
    systemctl.write_text("#!/bin/sh\necho 'Failed to connect to bus' >&2\nexit 1\n", encoding="utf-8")
    systemctl.chmod(0o755)
    r = _run(tree, path_prepend=bin_dir)
    _assert_alert_at_fault(tree, r, "alert: the backup check could not run")


def test_an_alert_at_fault_shows_without_a_ping_url(tmp_path):
    """With no ping URL the journal and the exit status are the only channels.

    FAILS IF the run exits 0, leaves out the summary or the failure line, or sends a ping."""
    tree = _make_tree(tmp_path)
    r = _run(tree, env_extra={"AUSMT_ALERT_URL": "", "AUSMT_ALERT_DISK_PCT": "x"})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "checks FAILED (the alert itself could not judge: disk)" in r.stdout, r.stdout
    assert "alert: AUSMT_ALERT_DISK_PCT is not a plain whole number" in r.stderr, r.stderr
    assert "not configured" in r.stderr.lower(), r.stderr
    assert _curl_calls(tree) == []


def test_every_example_value_is_one_shell_word():
    """The README loads .env with the shell, which runs the rest of an unquoted value.

    FAILS IF a value in the example file splits into more than one shell word."""
    text = (_REPO / "deploy" / ".env.example").read_text(encoding="utf-8")
    examples = re.findall(r"^#? ?([A-Z][A-Z0-9_]*)=(.*)$", text, flags=re.M)
    assert len(examples) > 40, "the scan no longer sees the example lines"
    bad = [f"{name}={value}" for name, value in examples if len(shlex.split(value)) > 1]
    assert bad == [], "\n".join(bad)


def test_every_commented_setting_in_the_example_file_is_a_valid_value():
    """Every example line is a valid setting once uncommented.

    FAILS IF a value carries a comment, edge whitespace or an ellipsis, or an alert threshold is not
    a plain whole number."""
    text = (_REPO / "deploy" / ".env.example").read_text(encoding="utf-8")
    examples = re.findall(r"^#? ?([A-Z][A-Z0-9_]*)=(.*)$", text, flags=re.M)
    assert len(examples) > 40, "the scan no longer sees the example lines"
    bad = [f"{name}={value}" for name, value in examples
           if "#" in value or value != value.strip() or "..." in value
           or (name in _NUMERIC_SETTINGS and not re.fullmatch(r"[1-9][0-9]*", value))]
    assert bad == [], "\n".join(bad)


# --------------------------------------------------------------------------------------------------
# The usage statistics job and the front-door log pull: the age of the last good run of each.
# --------------------------------------------------------------------------------------------------
def _ago(**delta) -> str:
    then = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(**delta)
    return then.strftime("%Y-%m-%dT%H:%M:%SZ")


def _stats_doc(written: str, *, days_behind: int = 1, **extra) -> str:
    closed = datetime.date.fromisoformat(written[:10]) - datetime.timedelta(days=days_behind)
    return json.dumps({"generated_at": written, "last_folded_date": closed.isoformat(), **extra})


def _usage_tree(tmp_path: Path, *, stats: str | None, pull: str | None = None,
                remote: bool = False) -> dict:
    tree = _make_tree(tmp_path)
    for name in [k for k in tree["env"] if k.startswith(("AUSMT_STATS_", "AUSMT_FRONTDOOR_"))]:
        del tree["env"][name]
    if stats is not None:
        (tree["state"] / "stats.json").write_text(stats, encoding="utf-8")
    logs = tree["data"] / "logs" / "caddy"
    logs.mkdir(parents=True)
    tree["pull_record"] = logs / "frontdoor-pull.json"
    if pull is not None:
        tree["pull_record"].write_text(pull, encoding="utf-8")
    if remote:
        tree["env"]["AUSMT_FRONTDOOR_LOG_REMOTE"] = "caddylog@front-door:"
    return tree


def _pull_doc(at: str) -> str:
    return json.dumps({"last_good_pull": at})


def _assert_all_ok(tree: dict, r: subprocess.CompletedProcess) -> None:
    assert r.returncode == 0, r.stderr + r.stdout
    assert "/fail" not in _curl_calls(tree)[-1]


def test_a_recent_statistics_write_and_pull_are_ok(tmp_path):
    """FAILS IF a healthy host at the oldest ages the timers allow (24 h 35 min and 70 min) alarms."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_ago(hours=24, minutes=35)),
                       pull=_pull_doc(_ago(minutes=70)), remote=True)
    _assert_all_ok(tree, _run(tree))
    assert not list(tree["state"].glob("*watch.json")), "no watch starts while records are there"


def test_an_old_statistics_write_pings_fail(tmp_path):
    """FAILS IF a statistics job that has stopped writing stays quiet."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_ago(hours=27)))
    _assert_fail_ping(tree, _run(tree), "usage-stats: the last good run was at")
    tree["curl_record"].unlink()
    _assert_all_ok(tree, _run(tree, {"AUSMT_ALERT_STATS_MAX_H": "30"}))


def test_a_new_write_that_left_days_open_or_closed_one_short_pings_fail(tmp_path):
    """FAILS IF a file written tonight reads as good although a day in it is open or incomplete."""
    now = _now_iso()
    tree = _usage_tree(tmp_path / "open", stats=_stats_doc(now, days_behind=6))
    _assert_fail_ping(tree, _run(tree), "the days after it are open")
    tree = _usage_tree(tmp_path / "ahead", stats=_stats_doc(now, days_behind=-30))
    _assert_fail_ping(tree, _run(tree), "a day that had not ended")
    closed = json.loads(_stats_doc(now))["last_folded_date"]
    tree = _usage_tree(tmp_path / "short", stats=_stats_doc(now, incomplete_days=[closed]))
    _assert_fail_ping(tree, _run(tree), "without all of its logs")
    tree = _usage_tree(tmp_path / "past", stats=_stats_doc(now, incomplete_days=["2026-07-10"]))
    _assert_all_ok(tree, _run(tree))


def test_an_old_pull_pings_fail(tmp_path):
    """FAILS IF a front-door pull that has stopped stays quiet."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_now_iso()), pull=_pull_doc(_ago(minutes=185)),
                       remote=True)
    _assert_fail_ping(tree, _run(tree), "log-pull: the last good run was at")
    tree["curl_record"].unlink()
    _assert_all_ok(tree, _run(tree, {"AUSMT_ALERT_PULL_MAX_MIN": "240"}))


@pytest.mark.parametrize("bad", ["", "{", "[]", "{}", '{"generated_at": 5, "last_good_pull": 5}',
                                 '{"generated_at": "soon", "last_good_pull": "soon"}',
                                 '{"generated_at": "2999-01-01T00:00:00Z", '
                                 '"last_good_pull": "2999-01-01T00:00:00Z"}'])
def test_a_usage_record_that_cannot_be_judged_pings_fail(tmp_path, bad):
    """FAILS IF an unreadable record, or one stamped in the future, reads as healthy."""
    tree = _usage_tree(tmp_path, stats=bad, pull=bad, remote=True)
    r = _run(tree)
    assert r.returncode != 0
    sent = tree["curl_record"].read_text(encoding="utf-8")
    assert f"{_URL}/fail" in sent
    assert "usage-stats:" in sent and "log-pull:" in sent, sent


@pytest.mark.parametrize("broken", ["usage-stats", "log-pull"])
def test_a_usage_check_whose_reader_crashes_is_not_ok(tmp_path, broken):
    """FAILS IF a crash inside the reader of either record reads as healthy."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_now_iso()), pull=_pull_doc(_now_iso()), remote=True)
    shim = tmp_path / "bin"
    shim.mkdir()
    kind = {"usage-stats": "stats", "log-pull": "pull"}[broken]
    (shim / "python3").write_text(
        f'#!/bin/sh\n[ "${{2:-}}" = {kind} ] && exit 3\nexec {shlex.quote(sys.executable)} "$@"\n',
        encoding="utf-8")
    (shim / "python3").chmod(0o755)
    r = _run(tree, path_prepend=str(shim))
    _assert_fail_ping(tree, r, f"alert: the {broken} check could not run")


@pytest.mark.parametrize("setting, check", [("AUSMT_ALERT_STATS_MAX_H", "usage-stats"),
                                            ("AUSMT_ALERT_PULL_MAX_MIN", "log-pull")])
@pytest.mark.parametrize("value", ["26h", "-1", "1.5", "026"])
def test_a_mistyped_usage_threshold_is_named(tmp_path, setting, check, value):
    """FAILS IF a threshold that is not a plain whole number passes, or its check is not named."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_now_iso()), pull=_pull_doc(_now_iso()), remote=True)
    r = _run(tree, {setting: value})
    _assert_fail_ping(tree, r, f"{setting} is not a plain whole number")
    assert check in r.stdout


def test_the_first_passes_after_an_update_are_quiet_and_a_working_job_stays_green(tmp_path):
    """No record exists until the updated scripts have run once. FAILS IF that alone alarms, or the
    records arriving inside the grace do not end it."""
    tree = _usage_tree(tmp_path, stats=None, remote=True)
    _assert_all_ok(tree, _run(tree))
    (tree["state"] / "stats.json").write_text(_stats_doc(_now_iso()), encoding="utf-8")
    tree["pull_record"].write_text(_pull_doc(_now_iso()), encoding="utf-8")
    for watch in ("stats-watch.json", "frontdoor-pull-watch.json"):
        (tree["state"] / watch).write_text(json.dumps({"first_missing": _ago(days=90)}), encoding="utf-8")
    _assert_all_ok(tree, _run(tree))


@pytest.mark.parametrize("watch, record, late, early", [
    ("stats-watch.json", "stats.json", {"hours": 27}, {"hours": 25}),
    ("frontdoor-pull-watch.json", "frontdoor-pull.json", {"minutes": 185}, {"minutes": 170})])
def test_a_job_that_never_succeeds_goes_red_and_stays_red(tmp_path, watch, record, late, early):
    """FAILS IF the grace is renewed by later passes, runs past the threshold, or never ends."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_now_iso()), pull=_pull_doc(_now_iso()), remote=True)
    for path in (tree["state"] / record, tree["pull_record"].parent / record):
        path.unlink(missing_ok=True)
    marker = tree["state"] / watch
    marker.write_text(json.dumps({"first_missing": _ago(**early)}), encoding="utf-8")
    _assert_all_ok(tree, _run(tree))
    started = json.dumps({"first_missing": _ago(**late)})
    marker.write_text(started, encoding="utf-8")
    for _ in range(2):
        tree["curl_record"].unlink()
        _assert_fail_ping(tree, _run(tree), "no good run has ever left a record")
        assert marker.read_text(encoding="utf-8") == started


def test_a_grace_that_cannot_be_measured_is_not_ok(tmp_path):
    """A read-only state directory also stops the acpi check where the host has an acpi line, so both
    kinds of host are staged. FAILS IF a damaged watch file, or one that cannot be written, reads as a
    fresh grace, or a check that could not store its state is missing from the one fail ping."""
    tree = _usage_tree(tmp_path / "damaged", stats=None)
    (tree["state"] / "stats-watch.json").write_text("{", encoding="utf-8")
    _assert_fail_ping(tree, _run(tree), "stats-watch.json cannot be read")
    if os.geteuid() == 0:
        pytest.skip("root can write to a read-only directory, so the second fault cannot be staged")
    acpi, usage = (f"alert: the {name} check could not run" for name in ("acpi", "usage-stats"))
    for interrupts, faults in ((_FIXTURES / "proc-interrupts.acpi", (acpi, usage)),
                               (tmp_path / "no-such-interrupts", (usage,))):
        tree = _usage_tree(tmp_path / f"locked-{len(faults)}", stats=None)
        tree["state"].chmod(0o555)
        try:
            r = _run(tree, {"AUSMT_ALERT_INTERRUPTS": str(interrupts)})
        finally:
            tree["state"].chmod(0o755)
        _assert_fail_ping(tree, r, *faults)


def test_a_host_that_pulls_nothing_has_no_pull_to_watch(tmp_path):
    """FAILS IF a host with no pull configured alarms, or one that has pulled and lost its setting
    does not."""
    tree = _usage_tree(tmp_path / "none", stats=_stats_doc(_now_iso()))
    _assert_all_ok(tree, _run(tree))
    tree = _usage_tree(tmp_path / "lost", stats=_stats_doc(_now_iso()), pull=_pull_doc(_now_iso()))
    _assert_fail_ping(tree, _run(tree), "AUSMT_FRONTDOOR_LOG_REMOTE is not set")


def test_a_failed_statistics_unit_pings_fail(tmp_path):
    """FAILS IF systemd reports the statistics unit failed and the alert, seeing a file that is still
    young, says nothing."""
    tree = _usage_tree(tmp_path, stats=_stats_doc(_now_iso()))
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "systemctl").write_text(
        '#!/bin/sh\n[ "$2" = ausmt-stats.service ] && echo failed || echo inactive\n', encoding="utf-8")
    (shim / "systemctl").chmod(0o755)
    _assert_fail_ping(tree, _run(tree, path_prepend=str(shim)), "ausmt-stats.service FAILED")
