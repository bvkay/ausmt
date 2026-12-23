"""The stations a survey publishes, as a set's `stations` map is checked against them.

Pins, each over a real build written to disk and read back:
  * a published file the engine reader cannot read, with no station_ids entry, publishes under the
    HEAD DATAID it carries, as a file the reader can read would: a set row mapped to that DATAID is
    left out and reported, the set is built with its other rows, and verify passes once the dropped
    file is allow-listed;
  * the same file's name is no id the survey publishes: a set row mapped to the file stem is a
    file-name join and refuses the set.
"""
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(HERE))

import _otherproc_fixtures as fx  # noqa: E402

SLUG = "op-fixture"
ZIP = f"bundles/{SLUG}-processing-contractor-2018-edi.zip"
SET_KEY = f"{SLUG}/transfer_functions/other_processing/contractor-2018/edi"
VERIFY = ENGINE / "scripts" / "verify.py"
_json = fx.read_json


def _unreadable_published_a2(pkg: Path) -> None:
    """Replace the published Vulcan_A2.edi by its >HEAD block alone: the engine reader refuses it,
    and its DATAID ("A2") is still there to read."""
    path = pkg / "transfer_functions" / "edi" / "Vulcan_A2.edi"
    text = path.read_text(encoding="latin-1")
    path.write_text(text.split(">INFO", 1)[0] + ">END\n", encoding="latin-1")


def _verify(out: Path, allow: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(VERIFY), "--data-dir", str(out),
                           "--allow-parse-failures", str(allow),
                           "--allow-stations-dropped", str(allow)],
                          capture_output=True, text=True)


def _allow(tmp_path: Path) -> Path:
    allow = tmp_path / "allow.txt"
    allow.write_text(f"{SLUG}/Vulcan_A2.edi\n", encoding="utf-8")
    return allow


def test_a_row_mapped_to_an_unreadable_files_dataid_is_left_out(tmp_path):
    root, out = tmp_path / "s", tmp_path / "out"
    pkg = fx.make_package(root)
    _unreadable_published_a2(pkg)
    fx.build(root, out)
    rep = _json(out / "build_report.json")["surveys"][SLUG]
    assert [d["file"] for d in rep["stations_dropped"]] == ["Vulcan_A2.edi"]
    (row,) = rep["other_processing"]
    assert row["refused"] is None, row
    assert row["bundle"] == ZIP and row["stations"] == 1
    assert row["left_out"] == [{"file": f"{SET_KEY}/Vulcan_A1.edi", "station": "A2",
                                "reason": "the published station is not served in this build"}]
    with zipfile.ZipFile(out / ZIP) as z:
        assert [n.rsplit("/", 1)[1] for n in z.namelist()] == ["LICENSE.txt", "README.txt",
                                                               "FILES.csv", "A1.edi"]
    (man_row,) = _json(out / "manifest.json")["other_processing"]
    assert man_row["n_stations"] == 1
    r = _verify(out, _allow(tmp_path))
    assert "other_processing: PASS" in r.stdout, r.stdout


def test_a_row_mapped_to_an_unreadable_files_stem_refuses_the_set(tmp_path):
    root, out = tmp_path / "s", tmp_path / "out"
    side = fx.SIDE_YAML.format(set_id="contractor-2018").replace('"Vulcan_A1.edi": A2',
                                                                  '"Vulcan_A1.edi": Vulcan_A2')
    pkg = fx.make_package(root, side=side)
    _unreadable_published_a2(pkg)
    fx.build(root, out)
    assert not (out / ZIP).exists()
    assert _json(out / "manifest.json")["other_processing"] == []
    (row,) = _json(out / "build_report.json")["surveys"][SLUG]["other_processing"]
    assert row["bundle"] is None
    assert row["refused"] == ("the stations map names 1 station(s) the survey does not publish: "
                              "Vulcan_A2 (from Vulcan_A1.edi)")
    r = _verify(out, _allow(tmp_path))
    assert r.returncode == 1
    assert "other_processing: FAIL" in r.stdout, r.stdout
