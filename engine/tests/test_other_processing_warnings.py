"""The counted survey warnings a build writes for its sets of other processing.

One counted survey warning per set that is refused, has rows left out, or is not offered, however
many of its rows are left out: the build_report row lists the rows.

Pins, each over a real build written to disk and read back, in an open survey whose
access.coordinate_overrides withholds one of its two stations and serves the other:
  * a set refused because the reader cannot read one of its files, while another of its rows is
    left out, writes one warning, and it says the set was not built;
  * a built set with a row left out writes one warning, and it says the row was left out;
  * a set not offered writes one warning, and it says the set is not offered.
"""
import shutil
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
ACCESS = "{ level: open, coordinate_overrides: { A1: withheld } }"
_json = fx.read_json


def _add_set(pkg: Path, set_id: str, rows: dict, unreadable: tuple = ()) -> None:
    """A further set `set_id` in `pkg` holding one copy of the sample Vulcan_A1.edi per row of
    `rows` ({file name in the set: station id}); the files named in `unreadable` hold no EDI."""
    stations = "\n".join(f'      "{name}": {sid}' for name, sid in rows.items())
    entry = (fx.SIDE_YAML.format(set_id=set_id).split("other_processing:\n", 1)[1]
             .split("    stations:\n", 1)[0] + "    stations:\n" + stations + "\n")
    side = pkg / op.SIDE_FILE
    side.write_text(side.read_text(encoding="utf-8") + entry, encoding="utf-8")
    edi = op.set_root(pkg) / set_id / "edi"
    edi.mkdir(parents=True)
    for name in rows:
        if name in unreadable:
            (edi / name).write_bytes(b"not an edi\n")
        else:
            shutil.copyfile(fx.SAMPLE / "transfer_functions" / "edi" / "Vulcan_A1.edi", edi / name)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    base = tmp_path_factory.mktemp("op-warnings")
    pkg = fx.make_package(base / "s", access=ACCESS)
    _add_set(pkg, "broken-2018", {"Vulcan_A2.edi": "A1", "Vulcan_A1.edi": "A2"},
             unreadable=("Vulcan_A1.edi",))
    _add_set(pkg, "lone-2018", {"Vulcan_A2.edi": "A1"})
    fx.build(base / "s", base / "out")
    return _json(base / "out" / "build_report.json")["surveys"][SLUG]


def _warnings(rep: dict, set_id: str) -> list:
    return [w for w in rep["warnings"] if f"other processing {set_id}" in w]


def test_a_refused_set_with_a_row_left_out_writes_one_warning(built):
    (row,) = [r for r in built["other_processing"] if r["id"] == "broken-2018"]
    assert row["refused"] and [x["station"] for x in row["left_out"]] == ["A1"], row
    warnings = _warnings(built, "broken-2018")
    assert len(warnings) == 1, warnings
    warning = warnings[0]
    assert "NOT built" in warning, warning


def test_a_built_set_with_a_row_left_out_writes_one_warning(built):
    warnings = _warnings(built, "contractor-2018")
    assert len(warnings) == 1, warnings
    warning = warnings[0]
    assert "left out" in warning, warning


def test_a_set_not_offered_writes_one_warning(built):
    warnings = _warnings(built, "lone-2018")
    assert len(warnings) == 1, warnings
    warning = warnings[0]
    assert "not offered" in warning, warning
