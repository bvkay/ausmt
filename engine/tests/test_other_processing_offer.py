"""A set of other processing with no served station is not offered, and that is not a fault.

Pins, each over a real build written to disk and read back, in an open survey whose
access.coordinate_overrides withholds one of its two stations and serves the other:
  * a set whose every row maps to a withheld station is not offered: no bundle, no manifest row, a
    build_report row with bundle and refused both null, stations 0 and every row in left_out, and
    one counted survey warning that says the set is not offered and why;
  * verify passes it from the build_report row, and from the package alone (--surveys) when none of
    the stations its map names has a served file row, and its PASS line counts the sets published
    and the sets not offered;
  * a second set in the same survey with one withheld and one served station is published with the
    served one, as before, and a set with a served station and no manifest row still fails verify;
  * a set with no served station is still refused when its map names an id the survey does not
    publish, or when the reader cannot read one of its files, and verify fails it.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(HERE))

import _other_processing as op  # noqa: E402
import _otherproc_fixtures as fx  # noqa: E402

SLUG = "op-fixture"
VERIFY = ENGINE / "scripts" / "verify.py"
ACCESS = "{ level: open, coordinate_overrides: { A1: withheld } }"
LONE = "lone-2018"
LONE_ZIP = f"bundles/{SLUG}-processing-{LONE}-edi.zip"
LONE_KEY = f"{SLUG}/transfer_functions/other_processing/{LONE}/edi"
NOT_SERVED = "the published station is not served in this build"
_json = fx.read_json


def _package(root: Path, lone_rows: dict) -> Path:
    """The fixture package with its set contractor-2018 and a second set `lone-2018` holding one
    file per row of `lone_rows` ({file name in the set: station id}), each a copy of the sample
    Vulcan_A1.edi."""
    pkg = fx.make_package(root, access=ACCESS)
    stations = "\n".join(f'      "{name}": {sid}' for name, sid in lone_rows.items())
    second = (fx.SIDE_YAML.format(set_id=LONE).split("other_processing:\n", 1)[1]
              .split("    stations:\n", 1)[0] + "    stations:\n" + stations + "\n")
    side = pkg / op.SIDE_FILE
    side.write_text(side.read_text(encoding="utf-8") + second, encoding="utf-8")
    edi = op.set_root(pkg) / LONE / "edi"
    edi.mkdir(parents=True)
    for name in lone_rows:
        shutil.copyfile(fx.SAMPLE / "transfer_functions" / "edi" / "Vulcan_A1.edi", edi / name)
    return pkg


def _verify(out: Path, *extra) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(VERIFY), "--data-dir", str(out), *extra],
                          capture_output=True, text=True)


def _op_line(r: subprocess.CompletedProcess) -> str:
    return "\n".join(ln for ln in r.stdout.splitlines() if "other_processing" in ln
                     or ln.startswith("      "))


def _row(out: Path, set_id: str) -> dict:
    rows = _json(out / "build_report.json")["surveys"][SLUG]["other_processing"]
    (row,) = [r for r in rows if r["id"] == set_id]
    return row


@pytest.fixture(scope="module")
def withheld(tmp_path_factory):
    base = tmp_path_factory.mktemp("op-not-offered")
    _package(base / "s", {"Vulcan_A2.edi": "A1"})
    fx.build(base / "s", base / "out")
    return base


def test_a_set_whose_every_station_is_withheld_is_not_offered(withheld):
    out = withheld / "out"
    assert not (out / LONE_ZIP).exists()
    man = _json(out / "manifest.json")
    assert [r["id"] for r in man["other_processing"]] == ["contractor-2018"]
    assert _row(out, LONE) == {
        "id": LONE, "bundle": None, "refused": None, "stations": 0, "failures": [],
        "left_out": [{"file": f"{LONE_KEY}/Vulcan_A2.edi", "station": "A1", "reason": NOT_SERVED}]}
    warnings = [w for w in _json(out / "build_report.json")["surveys"][SLUG]["warnings"]
                if LONE in w]
    assert len(warnings) == 1, warnings
    assert "not offered" in warnings[0] and "A1" in warnings[0], warnings


def test_a_second_set_with_one_station_served_is_still_published(withheld):
    out = withheld / "out"
    (row,) = _json(out / "manifest.json")["other_processing"]
    assert row["id"] == "contractor-2018" and row["stations"] == 1
    assert _row(out, "contractor-2018")["refused"] is None


def test_verify_passes_a_set_not_offered_and_counts_it(withheld):
    out = withheld / "out"
    for extra in ((), ("--surveys", str(withheld / "s"))):
        r = _verify(out, *extra)
        assert "other_processing: PASS (1 set(s) published" in r.stdout, _op_line(r)
        assert "1 not offered" in r.stdout, _op_line(r)


def test_verify_passes_a_set_not_offered_from_the_package_alone(withheld, tmp_path):
    bad = tmp_path / "unreported"
    shutil.copytree(withheld / "out", bad)
    rep = _json(bad / "build_report.json")
    rep["surveys"][SLUG]["other_processing"] = [
        r for r in rep["surveys"][SLUG]["other_processing"] if r["id"] != LONE]
    (bad / "build_report.json").write_text(json.dumps(rep), encoding="utf-8")
    r = _verify(bad, "--surveys", str(withheld / "s"))
    assert "other_processing: PASS (1 set(s) published" in r.stdout, _op_line(r)
    assert "1 not offered" in r.stdout, _op_line(r)
    # A set with a station served and no manifest row is still a failure.
    man = _json(bad / "manifest.json")
    man["other_processing"] = []
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    rep["surveys"][SLUG].pop("other_processing")
    (bad / "build_report.json").write_text(json.dumps(rep), encoding="utf-8")
    r = _verify(bad, "--surveys", str(withheld / "s"))
    assert r.returncode == 1
    assert (f"{SLUG} set contractor-2018 has no manifest row: the build recorded no row for it"
            in r.stdout), _op_line(r)
    assert f"set {LONE} has no manifest row" not in r.stdout, _op_line(r)


@pytest.mark.parametrize("rows, unreadable, reason", [
    ({"Vulcan_A2.edi": "A1", "Vulcan_A1.edi": "A2x"}, False,
     "the stations map names 1 station(s) the survey does not publish: A2x (from Vulcan_A1.edi)"),
    ({"Vulcan_A2.edi": "A1"}, True, "the engine reader could not read 1 file(s) of the set"),
])
def test_a_set_with_no_station_served_is_still_refused_for_a_fault(tmp_path, rows, unreadable,
                                                                    reason):
    pkg = _package(tmp_path / "s", rows)
    if unreadable:
        (op.set_root(pkg) / LONE / "edi" / "Vulcan_A2.edi").write_bytes(b"not an edi\n")
    out = tmp_path / "out"
    fx.build(tmp_path / "s", out)
    assert not (out / LONE_ZIP).exists()
    row = _row(out, LONE)
    assert row["bundle"] is None and row["refused"] == reason, row
    assert [r["id"] for r in _json(out / "manifest.json")["other_processing"]] == ["contractor-2018"]
    for extra in ((), ("--surveys", str(tmp_path / "s"))):
        r = _verify(out, *extra)
        assert r.returncode == 1
        assert f"{SLUG} set {LONE} has no manifest row: {reason}" in r.stdout, _op_line(r)
