"""The restore-drill units (deploy/systemd/ausmt-drill.{service,timer}).

Text pins over the shipped files: the one threshold name shared with alert.sh.
"""
from __future__ import annotations

import re
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_DEPLOY = _REPO / "deploy"
_TIMER = _DEPLOY / "systemd" / "ausmt-drill.timer"


def _alert_default() -> str:
    alert = (_DEPLOY / "scripts" / "alert.sh").read_text(encoding="utf-8")
    found = re.search(r'^number_setting AUSMT_ALERT_DRILL_MAX_H "\S+" (\d+) ', alert, flags=re.M)
    assert found, "alert.sh no longer reads AUSMT_ALERT_DRILL_MAX_H"
    return found.group(1)


def test_the_timer_names_the_threshold_the_alert_reads():
    """FAILS IF the timer names a setting that alert.sh does not read, or none."""
    names = set(re.findall(r"AUSMT_\w*DRILL_MAX_H", _TIMER.read_text(encoding="utf-8")))
    assert names == {"AUSMT_ALERT_DRILL_MAX_H"}


def test_the_example_file_offers_the_threshold_with_its_default():
    """FAILS IF the setting is missing from the example file, is active there, or shows a value that is
    not the default in alert.sh."""
    lines = (_DEPLOY / ".env.example").read_text(encoding="utf-8").splitlines()
    assert [ln for ln in lines if re.match(r"\W*AUSMT_ALERT_DRILL_MAX_H=", ln)] == [
        f"# AUSMT_ALERT_DRILL_MAX_H={_alert_default()}"]
