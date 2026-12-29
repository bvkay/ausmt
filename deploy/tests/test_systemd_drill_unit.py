"""The restore-drill units (deploy/systemd/ausmt-drill.{service,timer}) and the text that installs them.

Text pins over the shipped files: the paths the install step resolves, the one threshold name shared
with alert.sh, and an install step that leaves no placeholder behind and enables the timer alone.
"""
from __future__ import annotations

import re
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_DEPLOY = _REPO / "deploy"
_SERVICE = _DEPLOY / "systemd" / "ausmt-drill.service"
_TIMER = _DEPLOY / "systemd" / "ausmt-drill.timer"
_README = _DEPLOY / "README.md"
_DRILL = _DEPLOY / "scripts" / "restore-drill.sh"


def _drill_section() -> str:
    """The README text from the restore-drill heading to the next heading of the same level."""
    text = _README.read_text(encoding="utf-8")
    start = text.index("#### Restore drill")
    return text[start:text.index("\n#### ", start)]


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


def test_both_units_document_the_runbook_through_the_placeholder():
    """FAILS IF either unit names a fixed path, or a file that does not exist once the install step has
    filled in the deploy folder."""
    for unit in (_SERVICE, _TIMER):
        uris = re.findall(r"^Documentation=(.*)$", unit.read_text(encoding="utf-8"), flags=re.M)
        assert uris == ["file://__DEPLOY_DIR__/README.md"], f"{unit.name}: {uris}"
    assert _README.is_file()


def test_the_install_step_fills_the_placeholders_in_both_files():
    """FAILS IF a unit carries a placeholder that the README's sed does not replace in that file."""
    commands = _drill_section().replace("\\\n", " ").splitlines()
    seds = [c for c in commands if c.startswith("sudo sed -i ")]
    for unit in (_SERVICE, _TIMER):
        settings = "\n".join(ln for ln in unit.read_text(encoding="utf-8").splitlines()
                             if not ln.startswith("#"))
        used = set(re.findall(r"__[A-Z_]+__", settings))
        assert used, f"{unit.name} carries no placeholder"
        filled = {name for c in seds if f"/etc/systemd/system/{unit.name}" in c
                  for name in re.findall(r"s#(__[A-Z_]+__)#", c)}
        assert used <= filled, f"{unit.name}: {sorted(used - filled)} not replaced by {seds}"


def test_the_install_step_proves_one_drill_then_enables_the_timer_alone():
    """FAILS IF the steps are missing or out of order, or if any command enables the service, which
    would run a drill at every boot."""
    section = _drill_section()
    steps = ["sudo cp deploy/systemd/ausmt-drill.{service,timer} /etc/systemd/system/",
             "sudo sed -i", "sudo systemctl daemon-reload", "sudo systemctl start ausmt-drill.service",
             "journalctl -u ausmt-drill.service", "sudo systemctl enable --now ausmt-drill.timer"]
    at = [section.find(step) for step in steps]
    assert -1 not in at and at == sorted(at), dict(zip(steps, at))
    for path in (_README, _SERVICE, _TIMER):
        assert not re.search(r"systemctl enable[^\n]*ausmt-drill\.service",
                             path.read_text(encoding="utf-8")), path.name


def test_the_stated_cadence_is_the_one_the_alert_accepts():
    """FAILS IF the runbook or the script suggests a drill less often than the alert wants one, or the
    runbook does not say how long one manual drill lasts."""
    section = _drill_section()
    assert int(_alert_default()) == 8 * 24
    assert "8 days" in section and "weekly" in section
    for text in (section, _DRILL.read_text(encoding="utf-8")):
        assert "quarterly" not in text.lower()
