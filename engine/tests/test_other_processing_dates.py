"""`files_written`, and a value YAML cannot construct, as the engine reads them.

The reader is engine/extract/_other_processing.py.

Pins, each over a real package on disk read by load():
  * a year and month written in full-width digits refuse the set, because the field takes ASCII
    digits only and is printed as written on the page and in README.txt;
  * an ordinary year and month written in ASCII digits stays accepted;
  * an unquoted date no calendar holds refuses the whole side file, because YAML cannot make a value
    of it, and the build goes on: the survey that carries the file and every other survey publish;
  * a value under an explicit tag it does not fit, or nested too deep to read, refuses the whole
    side file the same way, whatever exception PyYAML raises for it.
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
SLUG = "op-fixture"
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


UNQUOTED = [
    ("2018-02-30", WRITTEN, "files_written: 2018-02-30"),
    ("2018-13-01", WRITTEN, "files_written: 2018-13-01"),
    ("source-record", "record: EXAMPLE record 1", "record: 2019-02-29"),
]


@pytest.mark.parametrize("old, new", [c[1:] for c in UNQUOTED], ids=[c[0] for c in UNQUOTED])
def test_an_unquoted_date_no_calendar_holds_refuses_the_side_file(tmp_path, old, new):
    side = fx.SIDE_YAML.format(set_id=SET_ID).replace(old, new)
    pkg = fx.make_package(tmp_path / "surveys", side=side)
    try:
        entries, refusals = op.load(pkg)
    except ValueError as e:
        pytest.fail(f"load() let the date stop the build: {e}")
    assert entries == []
    (refusal,) = refusals
    assert refusal["id"] is None
    assert refusal["reason"].startswith(f"{op.SIDE_FILE} could not be read as YAML"), refusal


UNCONSTRUCTABLE = [
    ("timestamp", WRITTEN, 'files_written: !!timestamp "x"'),
    ("bool", WRITTEN, 'files_written: !!bool "x"'),
    ("int", WRITTEN, 'files_written: !!int ""'),
    ("nesting", "record: EXAMPLE record 1", "record: " + "[" * 3000),
]


@pytest.mark.parametrize("old, new", [c[1:] for c in UNCONSTRUCTABLE],
                         ids=[c[0] for c in UNCONSTRUCTABLE])
def test_a_value_yaml_cannot_construct_refuses_the_side_file(tmp_path, old, new):
    side = fx.SIDE_YAML.format(set_id=SET_ID)
    assert old in side
    pkg = fx.make_package(tmp_path / "surveys", side=side.replace(old, new))
    try:
        entries, refusals = op.load(pkg)
    except Exception as e:  # noqa: BLE001
        pytest.fail(f"load() let the value stop the build: {type(e).__name__}: {e}")
    assert entries == []
    (refusal,) = refusals
    assert refusal["id"] is None
    assert refusal["reason"].startswith(f"{op.SIDE_FILE} could not be read as YAML"), refusal


def test_an_unquoted_impossible_date_leaves_the_rest_of_the_build_standing(tmp_path):
    root, out = tmp_path / "surveys", tmp_path / "out"
    fx.make_package(root, side=fx.SIDE_YAML.format(set_id=SET_ID).replace(
        WRITTEN, "files_written: 2018-02-30"))
    later = fx.make_package(root, slug="op-later", with_set=False) / "survey.yaml"
    later.write_text(later.read_text(encoding="utf-8").replace(
        "Other Processing Fixture", "Later Fixture"), encoding="utf-8")
    fx.build(root, out)
    man = fx.read_json(out / "manifest.json")
    assert man["other_processing"] == []
    urls = {b["url"] for b in man["bundles"]}
    assert {f"bundles/{SLUG}-edi.zip", "bundles/op-later-edi.zip"} <= urls
    report = fx.read_json(out / "build_report.json")["surveys"][SLUG]
    (row,) = report["other_processing"]
    assert row["id"] is None and row["bundle"] is None
    assert row["refused"].startswith(f"{op.SIDE_FILE} could not be read as YAML"), row
    assert [w for w in report["warnings"] if "NOT built" in w and op.SIDE_FILE in w], report
