"""The record of the last good sync of the survey repository that deploy/scripts/reconcile.sh keeps.

A pass that cannot fetch exits 0, so a lapsed access token fails no unit. The only signal is the
moment of the last good fetch getting older, which holds only while every pass that does not sync
keeps that moment as it was. Nothing here reaches a network.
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
import test_reconcile_sh as rec  # noqa: E402  (shared harness helpers)

from gateway import curatorpage, serve_state  # noqa: E402

pytestmark = pytest.mark.skipif(rec._SH is None or not rec._HAS_GIT, reason="needs a POSIX sh and git")

_STATUS = "reconcile-status.json"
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


@pytest.mark.parametrize("before", [None, "", "{", "[]", '{"action": "noop", "last_run": "%s"}' % _OLD])
def test_a_failed_fetch_with_no_earlier_record_claims_none(tmp_path, before):
    """FAILS IF a pass that never fetched presents a time, or a damaged file stops the status write."""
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
        for record in ({}, {"last_sync_ok": _OLD}, {"last_sync_ok": None}):
            (tmp_path / _STATUS).write_text(json.dumps(doc | record), encoding="utf-8")
            pages.append(curatorpage._reconcile_status_block(serve_state.read_reconcile_status(tmp_path)))
        assert action in pages[0] and pages[0] == pages[1] == pages[2]
