"""The vendored validator judges a package that offers one set of other processing.

Two runs of the validator the gateway resolves to, over one made-up package: the set as the rules ask
for it, and the same set with one file mapped to a station the package does not publish.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from gateway.tests.conftest import VENDORED_VALIDATOR_DIR, require_validator_dir

_SLUG = "example-sets-2026"

_SURVEY_YAML = f"""\
slug: {_SLUG}
project_name: Example Sets Survey
name: Example Sets Survey
version: 1.0.0
country: Australia
region: Example Region
organisation:
  name: Example Organisation
license: CC-BY-4.0
access:
  level: open
  embargo_until: null
"""

_OTHER_PROCESSING_YAML = """\
other_processing:
  - id: robust-2
    label: Second robust processing
    processed_by: Example Processor
    attribution: Example Organisation, example record 1
    files_written: not stated
    software: not stated
    note: A made-up set for this test.
    source:
      record: Example record 1
      folder: sets/robust-2
    formats: [edi]
    stations:
      E01.edi: E01
      E02.edi: {second_station}
"""

# Round numbers in the open ocean, about 11 km apart, so the package places no station on land.
_LATITUDES = {"E01": "-40.0", "E02": "-40.1"}


def _edi(station: str) -> str:
    """An EDI with a label, a position and one frequency."""
    return (f">HEAD\n  DATAID={station}\n  LAT={_LATITUDES[station]}\n  LONG=110.0\n"
            ">FREQ ORDER=INC //1\n  1.0\n>END\n")


def _package(root: Path, *, second_station: str) -> Path:
    """Write a package of two stations with one set that covers both."""
    pkg = root / _SLUG
    published = pkg / "transfer_functions" / "edi"
    offered = pkg / "transfer_functions" / "other_processing" / "robust-2" / "edi"
    for folder in (published, offered):
        folder.mkdir(parents=True)
        for station in _LATITUDES:
            (folder / f"{station}.edi").write_text(_edi(station), encoding="utf-8")
    (pkg / "survey.yaml").write_text(_SURVEY_YAML, encoding="utf-8")
    (pkg / "README.md").write_text("# Example Sets Survey\n", encoding="utf-8")
    (pkg / "LICENSE.md").write_text("CC-BY-4.0\n", encoding="utf-8")
    (pkg / "other-processing.yaml").write_text(
        _OTHER_PROCESSING_YAML.format(second_station=second_station), encoding="utf-8")
    return pkg


def _judge(pkg: Path) -> tuple[int, list[dict]]:
    """Run the validator over a package.

    Returns:
        The exit status, and the findings that are not passes together with every other_processing one."""
    report = pkg.parent / "report.json"
    run = subprocess.run([sys.executable, str(require_validator_dir() / "validate_survey.py"), str(pkg),
                          "--json", str(report)], capture_output=True, text=True, check=False)
    items = json.loads(report.read_text(encoding="utf-8"))["items"]
    return run.returncode, [i for i in items if i["check"] == "other_processing" or i["level"] == "FAIL"]


def test_a_sound_set_of_other_processing_passes(tmp_path, monkeypatch):
    """FAILS IF the vendored validator refuses the package, or does not say that it judged the set."""
    monkeypatch.setenv("AUSMT_FORCE_VENDORED_VALIDATOR", "1")
    assert require_validator_dir() == VENDORED_VALIDATOR_DIR
    status, findings = _judge(_package(tmp_path, second_station="E02"))
    assert [(i["check"], i["level"]) for i in findings] == [("other_processing", "PASS")], findings
    assert "set 'robust-2': 2 file(s)" in findings[0]["message"], findings
    assert status == 0


def test_a_set_that_names_an_unpublished_station_is_refused(tmp_path, monkeypatch):
    """The only difference from the sound package is the station one row names.

    FAILS IF the vendored validator lets the package through, or refuses it for any other reason."""
    monkeypatch.setenv("AUSMT_FORCE_VENDORED_VALIDATOR", "1")
    status, findings = _judge(_package(tmp_path, second_station="E99"))
    assert [(i["check"], i["level"]) for i in findings] == [("other_processing", "FAIL")], findings
    assert "does not publish (E99)" in findings[0]["message"], findings
    assert status != 0
