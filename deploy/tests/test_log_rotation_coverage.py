"""Rolled access logs must still reach the fold (the rotation blind spot).

ONE invariant, three config surfaces, so it gets one home rather than a third of a pin in each of
three files: a log line that has ROLLED must still be readable by the daily fold.

Caddy compresses a rolled log file by default, producing `access-<stamp>.json.gz`. Both consumers key
on the plain `.json` name: the aggregator's fold glob (deploy/scripts/aggregate_stats.py) and the
front-door ship filter (deploy/frontdoor/ship-frontdoor-logs.sh). A compressed roll is therefore
neither shipped nor folded, and because the fold advances its watermark past a day whether or not it
saw any lines for it, those requests are lost permanently rather than late.

The fix has two halves and this file pins both:
  * PREVENTION: both shipped Caddyfiles set `roll_uncompressed` inside their log output block, so a
    new roll stays plain JSON and both globs see it;
  * SALVAGE: the ship filter also carries the `.json.gz` family and the aggregator also reads
    `access*.json.gz` (pinned in test_aggregate_stats.py), which covers the transition window and any
    archive an operator places by hand.

Pure text assertions over the committed files plus a black-box shim run of the ship script: no caddy
binary, no network, no engine stack.

The two config pins run everywhere. The shim run needs a POSIX shell to execute the shipped script,
so it carries the same `_SH is None` skip its four sibling shell pins carry (test_alert_sh,
test_actions_sh, test_backup_sh, test_frontdoor_doctor_sh), and DELIBERATELY without an entry in the
CI skip allow-list: `sh` is present on the runner, so the skip cannot fire there, and if it ever did
the tripwire should red the workflow rather than pass it through. That is the same convention the workflow
already applies to its flock(1) case.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_BOX_CADDY = _REPO / "deploy" / "docker" / "caddy" / "Caddyfile"
_FD_CADDY = _REPO / "deploy" / "frontdoor" / "Caddyfile"
_SHIP = _REPO / "deploy" / "frontdoor" / "ship-frontdoor-logs.sh"
_AGG = _REPO / "deploy" / "scripts" / "aggregate_stats.py"
_SH = shutil.which("sh") or shutil.which("bash")


def _log_output_block(path: Path) -> str:
    """The text of the `output file ... { ... }` block inside the top-level `log` block, brace-matched.
    Fails the test if the file has no such block (a restructure must not silently blank this pin)."""
    text = path.read_text(encoding="utf-8")
    m = re.search(r"output file \S+ \{", text)
    assert m is not None, f"{path.name} must declare an `output file <path> {{ ... }}` roll block"
    i = m.end() - 1
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[m.start():j + 1]
    raise AssertionError(f"unbalanced braces in {path.name}'s log output block")


@pytest.mark.parametrize("path", [_BOX_CADDY, _FD_CADDY], ids=["box", "frontdoor"])
def test_rolled_logs_stay_plain_json_in_both_caddyfiles(path):
    """ROLL-FORMAT PIN. Both shipped Caddyfiles must set `roll_uncompressed` INSIDE their log output
    block, so a rolled access log keeps the `.json` name the fold glob and the ship filter match on.
    Without it Caddy gzips the roll and every line that rolled before the daily ship is folded by
    nobody and then aged past by the watermark. FAILS IF either Caddyfile drops the directive, or
    carries it outside the roll block where Caddy would reject it."""
    block = _log_output_block(path)
    assert re.search(r"^\s*roll_uncompressed\s*$", block, re.MULTILINE), (
        f"{path.name}: the log output block must set `roll_uncompressed` so rolled files stay plain "
        f"JSON; block was:\n{block}")
    # The roll block is still the 7-day debugging tail it always was (this pin adds a format, not a
    # retention change).
    assert re.search(r"roll_keep_for\s+168h", block), f"{path.name}: the 7-day roll retention must stand"


def test_the_aggregator_glob_covers_both_the_plain_and_compressed_roll_families():
    """FOLD-GLOB PIN. The aggregator's log reader must glob the compressed family as well as the plain
    one, so a roll written before `roll_uncompressed` shipped is still salvageable. Behavioural proof
    lives in test_aggregate_stats.py; this is the source-level statement that the pattern exists at
    all. FAILS IF the .gz arm is dropped from the reader."""
    src = _AGG.read_text(encoding="utf-8")
    assert "access*.json.gz" in src, "read_log_lines must glob the compressed rolled family"
    assert "import gzip" in src, "the compressed arm must use the stdlib gzip reader"


@pytest.mark.skipif(_SH is None, reason="no POSIX sh/bash to run ship-frontdoor-logs.sh")
def test_ship_filter_carries_the_compressed_frontdoor_family(tmp_path):
    """SHIP-FILTER PIN. The front-door pull must include `access-frontdoor*.json.gz` as well as the
    plain family: a VPS roll written before `roll_uncompressed` shipped never leaves the VPS otherwise,
    and its 7-day retention then deletes it. Driven black-box with an rsync SHIM that records its argv.
    FAILS IF the compressed include is missing, or if the catch-all exclude is ordered before it (rsync
    filters are first-match-wins, so an exclude ahead of the include would silence it)."""
    import os
    marker = tmp_path / "rsync.argv"
    shim = tmp_path / "rsync.sh"
    shim.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"" + marker.as_posix() + "\"\n"
                    "echo '-rw-r--r-- 10 2026/07/11 03:00:00 access-frontdoor.json'\n",
                    encoding="utf-8")
    shim.chmod(0o755)
    dest = tmp_path / "logs"
    env = {"PATH": os.environ["PATH"],
           "AUSMT_FRONTDOOR_LOG_REMOTE": "caddylog@ausmt-vps:/var/log/caddy",
           "AUSMT_FRONTDOOR_LOG_DEST": str(dest),
           "AUSMT_SHIP_RSYNC": f"sh {shim.as_posix()}",
           "AUSMT_SHIP_SSH": "ssh"}
    r = subprocess.run([_SH, str(_SHIP)], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    argv = marker.read_text(encoding="utf-8").splitlines()[0]      # the copy; the listing follows it
    # WHOLE ARGUMENTS, not substrings. `access-frontdoor*.json` is a proper prefix of
    # `access-frontdoor*.json.gz`, so a substring test for the plain family passes on the .gz include
    # alone and cannot fail independently: delete the plain --include from the script and a substring
    # assertion still goes green. Splitting into arguments is what makes each include its own pin.
    args = argv.split()
    gz = "--include=access-frontdoor*.json.gz"
    plain = "--include=access-frontdoor*.json"
    assert gz in args, f"rsync must also pull the compressed rolled front-door family; argv={argv!r}"
    assert plain in args, f"the plain family must still be pulled; argv={argv!r}"
    excl_at = next((i for i, a in enumerate(args) if a.startswith("--exclude")), -1)
    assert excl_at >= 0, f"the catch-all exclude must still be there; argv={argv!r}"
    assert max(args.index(gz), args.index(plain)) < excl_at, (
        f"rsync filters are first-match-wins: BOTH includes must precede the catch-all exclude; "
        f"argv={argv!r}")


# The daily roll rate roll_keep is sized for: a bound, not a measured peak, since the busiest day's
# count is unknown and at least 5 (deploy/frontdoor/README.md, "Log retention and the pull cadence").
# roll_keep_for caps a roll's age at 7 days, so a roll_keep of 7 x 7 makes the age cap the binding
# limit at or below this rate: a pull outage of up to a week loses no roll.
_BOUND_ROLLS_PER_DAY = 7


def _directive(block: str, name: str) -> str:
    m = re.search(rf"^\s*{name}\s+(\S+)\s*$", block, re.MULTILINE)
    assert m, f"the front-door log output block must set {name}; block was:\n{block}"
    return m.group(1)


def test_the_frontdoor_keeps_every_roll_its_age_cap_allows_at_the_bounding_rate():
    """RETENTION-DEPTH PIN. Rolls the box has not pulled yet are deleted by roll_keep before the age
    cap when the count runs out first, and those requests never reach the fold. FAILS IF roll_keep
    holds fewer rolls than the bounding daily rate produces over the roll_keep_for window, or if the
    window or the roll size changes without the depth being recomputed."""
    block = _log_output_block(_FD_CADDY)
    assert _directive(block, "roll_size") == "10mb"
    hours = _directive(block, "roll_keep_for")
    assert hours.endswith("h"), hours
    days = int(hours[:-1]) / 24
    assert int(_directive(block, "roll_keep")) >= _BOUND_ROLLS_PER_DAY * days, (
        f"roll_keep must hold {_BOUND_ROLLS_PER_DAY} rolls a day for {days:g} days")


def _rendered_log_block(tmp_path: Path, env_lines: list[str]) -> str:
    """Run the real install-frontdoor.sh over the real Caddyfile with docker and sudo stubbed, and
    return the log output block of the Caddyfile.rendered it writes."""
    import os
    work = tmp_path / "frontdoor"
    work.mkdir()
    shutil.copy(_REPO / "deploy" / "frontdoor" / "install-frontdoor.sh", work)
    shutil.copy(_FD_CADDY, work / "Caddyfile")
    (work / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    (work / ".env").write_text("\n".join(["AUSMT_PUBLIC_NAME=ausmt.auscope.org.au",
                                          "AUSMT_BOX_READER_UPSTREAM=http://127.0.0.1:8445",
                                          "AUSMT_ACME_EMAIL=x@y.org", *env_lines]) + "\n",
                               encoding="utf-8")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for tool in ("docker", "sudo"):
        (bindir / tool).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (bindir / tool).chmod(0o755)
    env = dict(os.environ, PATH=f"{bindir}{os.pathsep}{os.environ['PATH']}")
    r = subprocess.run([_SH, "install-frontdoor.sh"], cwd=str(work), env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return _log_output_block(work / "Caddyfile.rendered")


@pytest.mark.skipif(_SH is None, reason="no POSIX sh/bash to run install-frontdoor.sh")
@pytest.mark.parametrize("env_lines", [
    [],
    ["AUSMT_LEGACY_REDIRECT_NAME=ausmt.au"],
    ["AUSMT_GATEWAY_UPSTREAM=http://ausmt-box:8445"],
    ["AUSMT_LEGACY_REDIRECT_NAME=ausmt.au", "AUSMT_GATEWAY_UPSTREAM=http://ausmt-box:8445"],
], ids=["plain", "legacy", "gateway", "both"])
def test_the_installer_carries_the_roll_block_unchanged(tmp_path, env_lines):
    """CARRIAGE PIN. ausmt-test runs install-frontdoor.sh by hand and ausmt-serve through
    provision-serve.sh; both serve the file it renders. FAILS IF any .env shape the two hosts use
    changes the log output block between the tracked Caddyfile and the rendered one."""
    assert _rendered_log_block(tmp_path, env_lines) == _log_output_block(_FD_CADDY)


def test_provisioning_starts_the_front_door_through_the_installer_and_leaves_the_caddyfile_alone():
    """FAILS IF provision-serve.sh stops running install-frontdoor.sh from the checkout, or edits the
    Caddyfile itself, so the serving host could run a roll block other than the tracked one."""
    src = (_REPO / "deploy" / "nectar" / "provision-serve.sh").read_text(encoding="utf-8")
    code = [ln for ln in src.splitlines() if not ln.lstrip().startswith("#")]
    assert any('cd "$DEPLOY/frontdoor" && sh ./install-frontdoor.sh' in ln for ln in code), \
        "provisioning must start the front door through its installer"
    assert not any("Caddyfile" in ln for ln in code), \
        "provisioning must not write the Caddyfile; the installer renders it"
