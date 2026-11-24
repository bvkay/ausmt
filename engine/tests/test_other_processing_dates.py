"""`files_written` as the engine reads it (engine/extract/_other_processing.py).

Pins, each over a real package on disk read by load():
  * a year and month written in full-width digits refuse the set, because the field takes ASCII
    digits only and is printed as written on the page and in README.txt;
  * an ordinary year and month written in ASCII digits stays accepted.
"""
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(HERE))

import _other_processing as op  # noqa: E402
import _otherproc_fixtures as fx  # noqa: E402

pytest.importorskip("yaml")

SET_ID = "contractor-2018"
WRITTEN = 'files_written: "2018-03"'


def _load(tmp_path: Path, written: str):
    side = fx.SIDE_YAML.format(set_id=SET_ID).replace(WRITTEN, f'files_written: "{written}"')
    return op.load(fx.make_package(tmp_path / "surveys", side=side))


def test_full_width_digits_refuse_the_set(tmp_path):
    written = "２０１９-０３"
    entries, refusals = _load(tmp_path, written)
    assert entries == []
    (refusal,) = refusals
    assert refusal["id"] == SET_ID
    assert "`files_written`" in refusal["reason"] and "YYYY" in refusal["reason"], refusal


def test_ascii_digits_stay_accepted(tmp_path):
    entries, refusals = _load(tmp_path, "2019-03")
    assert refusals == []
    assert [e.files_written for e in entries] == ["2019-03"]
