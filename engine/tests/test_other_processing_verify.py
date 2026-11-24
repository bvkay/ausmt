"""verify.py passes a set of other processing that is not offered only from a true report row.

A set is NOT OFFERED when none of its stations is served in the build: a build_report row with
bundle and refused both null. verify passes such a set only when no station that row leaves out has
a served EDI file row in the manifest, and with --surveys only when no station the package's own map
names has one either. With --surveys, a set a served survey declares that has no build_report row
fails, whatever its stations: the report row is the only record of why the build did not build it.

Pins, each over a real build written to disk and read back, in an open survey whose
access.coordinate_overrides withholds one of its two stations and serves the other:
  * a not-offered report row whose left-out station is in fact served fails without --surveys, and
    the message names the set and the station;
  * a not-offered report row that leaves out no station, for a set whose map names a served
    station, passes without --surveys and fails with it;
  * a set refused for an id the survey does not publish, whose other station is withheld, fails
    with --surveys once its report row is removed; so does a set refused for a file the reader
    cannot read;
  * a true not-offered set still passes, with and without --surveys;
  * an embargoed survey with a side file writes no row and passes, with and without --surveys.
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
NO_ROW = "has no manifest row"
_json = fx.read_json


def _package(root: Path, lone_rows: dict, access: str = ACCESS) -> Path:
    """The fixture package with its set contractor-2018 and a second set `lone-2018` holding one
    file per row of `lone_rows` ({file name in the set: station id}), each a copy of the sample
    Vulcan_A1.edi."""
    pkg = fx.make_package(root, access=access)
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


def _op_lines(r: subprocess.CompletedProcess) -> str:
    return "\n".join(ln for ln in r.stdout.splitlines() if "other_processing" in ln
                     or ln.startswith("      "))


def _op_passes(r: subprocess.CompletedProcess) -> bool:
    return "other_processing: PASS" in r.stdout


def _rows(out: Path) -> list:
    return _json(out / "build_report.json")["surveys"][SLUG]["other_processing"]


def _edit_report(src: Path, dst: Path, edit) -> Path:
    """A copy of the build `src` at `dst` whose build_report other_processing rows are `edit(rows)`."""
    shutil.copytree(src, dst)
    rep = _json(dst / "build_report.json")
    rep["surveys"][SLUG]["other_processing"] = edit(rep["surveys"][SLUG]["other_processing"])
    (dst / "build_report.json").write_text(json.dumps(rep), encoding="utf-8")
    return dst


def _without(set_id: str):
    return lambda rows: [r for r in rows if r["id"] != set_id]


@pytest.fixture(scope="module")
def withheld(tmp_path_factory):
    base = tmp_path_factory.mktemp("op-verify-withheld")
    _package(base / "s", {"Vulcan_A2.edi": "A1"})
    fx.build(base / "s", base / "out")
    return base


def test_a_not_offered_row_whose_left_out_station_is_served_fails(withheld, tmp_path):
    def served_station(rows):
        for r in rows:
            if r["id"] == LONE:
                r["left_out"] = [dict(r["left_out"][0], station="A2")]
        return rows

    bad = _edit_report(withheld / "out", tmp_path / "bad", served_station)
    r = _verify(bad)
    assert r.returncode == 1
    assert not _op_passes(r), _op_lines(r)
    (line,) = [ln for ln in r.stdout.splitlines() if f"set {LONE} {NO_ROW}" in ln]
    assert "A2" in line and "served" in line, line


def test_a_not_offered_row_for_a_set_whose_map_names_a_served_station_fails_with_surveys(
        withheld, tmp_path):
    def nothing_left_out(rows):
        for r in rows:
            if r["id"] == "contractor-2018":
                r.update(bundle=None, refused=None, stations=0, left_out=[])
        return rows

    bad = _edit_report(withheld / "out", tmp_path / "bad", nothing_left_out)
    man = _json(bad / "manifest.json")
    man["other_processing"] = []
    (bad / "manifest.json").write_text(json.dumps(man), encoding="utf-8")
    assert _op_passes(_verify(bad))
    r = _verify(bad, "--surveys", str(withheld / "s"))
    assert r.returncode == 1
    (line,) = [ln for ln in r.stdout.splitlines() if f"set contractor-2018 {NO_ROW}" in ln]
    assert "A2" in line and "served" in line, line


@pytest.mark.parametrize("rows, unreadable", [
    ({"Vulcan_A2.edi": "A1", "Vulcan_A1.edi": "A2x"}, False),
    ({"Vulcan_A2.edi": "A1"}, True),
])
def test_a_refused_set_with_no_report_row_fails_with_surveys(tmp_path, rows, unreadable):
    pkg = _package(tmp_path / "s", rows)
    if unreadable:
        (op.set_root(pkg) / LONE / "edi" / "Vulcan_A2.edi").write_bytes(b"not an edi\n")
    out = tmp_path / "out"
    fx.build(tmp_path / "s", out)
    assert [r["refused"] is not None for r in _rows(out) if r["id"] == LONE] == [True]
    bad = _edit_report(out, tmp_path / "unreported", _without(LONE))
    r = _verify(bad, "--surveys", str(tmp_path / "s"))
    assert r.returncode == 1
    assert (f"{SLUG} set {LONE} {NO_ROW}: the build recorded no row for it"
            in r.stdout), _op_lines(r)


def test_a_true_not_offered_set_passes_both_ways(withheld):
    (row,) = [r for r in _rows(withheld / "out") if r["id"] == LONE]
    assert row["bundle"] is None and row["refused"] is None
    for extra in ((), ("--surveys", str(withheld / "s"))):
        r = _verify(withheld / "out", *extra)
        assert "other_processing: PASS (1 set(s) published" in r.stdout, _op_lines(r)
        assert "1 not offered" in r.stdout, _op_lines(r)


def test_an_embargoed_survey_with_a_side_file_passes(tmp_path):
    _package(tmp_path / "s", {"Vulcan_A2.edi": "A1"},
             access="{ level: embargoed, embargo_until: 2999-01-01 }")
    out = tmp_path / "out"
    fx.build(tmp_path / "s", out)
    assert _json(out / "manifest.json")["other_processing"] == []
    assert "other_processing" not in _json(out / "build_report.json")["surveys"][SLUG]
    for extra in ((), ("--surveys", str(tmp_path / "s"))):
        r = _verify(out, *extra)
        assert "other_processing: PASS (0 set(s) published" in r.stdout, _op_lines(r)
