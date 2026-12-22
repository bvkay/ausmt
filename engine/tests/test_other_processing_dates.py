"""The side file as the engine reads it: dates, and text it cannot print or build.

The reader is engine/extract/_other_processing.py. A value it cannot accept refuses the set, or
the whole side file where YAML cannot read it, and the build goes on: the survey that carries
the file and every other survey publish. No value in the file may raise, and every refusal can
be written to build_report.json.
"""
import json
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


ATTRIBUTION = ("    attribution: >-\n      Named by the folder in the custodian's release. "
               "The files name no processor.\n")
SURROGATE = [
    ("label", "label: Contractor processing, fixture", 'label: "Contractor\\uD800 processing"'),
    ("processed_by", "processed_by: Example Contractor", 'processed_by: "Example\\uD800"'),
    ("software", "software: not stated", 'software: "x\\uD800"'),
    ("attribution", ATTRIBUTION, '    attribution: "Named\\uD800 by the folder"\n'),
    ("source record", "record: EXAMPLE record 1", 'record: "EXAMPLE\\uD800 record"'),
    ("source folder", "folder: Example-Final_EDI_Files", 'folder: "Example\\uD800"'),
    ("stations key", '"Vulcan_A2.edi": A1', '"Vulcan\\uD800_A2.edi": A1'),
    ("unknown key", "    software: not stated", '    software: not stated\n    "odd\\uD800": 1'),
]


def _refused(tmp_path, old, new):
    """The refusals for the fixture side file with `old` replaced by `new`.

    Fails the test where load() raises or accepts a set."""
    side = fx.SIDE_YAML.format(set_id=SET_ID)
    assert old in side, old
    pkg = fx.make_package(tmp_path / "surveys", side=side.replace(old, new, 1))
    try:
        entries, refusals = op.load(pkg)
    except Exception as e:  # noqa: BLE001
        pytest.fail(f"load() let the value stop the build: {type(e).__name__}")
    assert entries == []
    return refusals


@pytest.mark.parametrize("old, new", [c[1:] for c in SURROGATE], ids=[c[0] for c in SURROGATE])
def test_a_lone_surrogate_refuses_the_set_with_a_reason_that_can_be_written(tmp_path, old, new):
    (refusal,) = _refused(tmp_path, old, new)
    assert refusal["id"] == SET_ID
    json.dumps(refusal, ensure_ascii=False).encode("utf-8")


def test_a_lone_surrogate_leaves_the_rest_of_the_build_standing(tmp_path):
    root, out = tmp_path / "surveys", tmp_path / "out"
    fx.make_package(root, side=fx.SIDE_YAML.format(set_id=SET_ID).replace(*SURROGATE[0][1:]))
    fx.make_package(root, slug="op-odd", side=fx.SIDE_YAML.format(set_id=SET_ID).replace(
        *SURROGATE[-1][1:]))
    fx.build(root, out)
    man = fx.read_json(out / "manifest.json")
    assert man["other_processing"] == []
    assert {f"bundles/{SLUG}-edi.zip", "bundles/op-odd-edi.zip"} <= {b["url"] for b in man["bundles"]}
    for slug in (SLUG, "op-odd"):
        (row,) = fx.read_json(out / "build_report.json")["surveys"][slug]["other_processing"]
        assert row["bundle"] is None and row["refused"], row


# Written as an explicit key (?) where it is one: YAML reads a plain key of 1,024 characters at most.
LONG = "0x" + "f" * 5000
UNPRINTABLE = [
    ("entry key", "    software: not stated", f"    software: not stated\n    ? {LONG}\n    : 1"),
    ("formats item", "formats: [edi]", f"formats: [{LONG}]"),
    ("stations key", '      "Vulcan_A2.edi": A1', f"      ? {LONG}\n      : A1"),
]


@pytest.mark.parametrize("old, new", [c[1:] for c in UNPRINTABLE],
                         ids=[c[0] for c in UNPRINTABLE])
def test_a_number_too_long_to_print_refuses_the_set(tmp_path, old, new):
    (refusal,) = _refused(tmp_path, old, new)
    assert refusal["id"] == SET_ID


@pytest.mark.parametrize("key, shown", [("123", "123"), ("true", "True"), ("1.5", "1.5"),
                                        ("~", "None")])
def test_an_unknown_key_that_is_a_short_scalar_is_named(tmp_path, key, shown):
    (refusal,) = _refused(tmp_path, "    software: not stated",
                          f"    software: not stated\n    {key}: 1")
    assert "unknown key(s)" in refusal["reason"] and f"({shown})" in refusal["reason"], refusal


def test_a_refusal_reason_is_bounded_whatever_the_value_prints_as(tmp_path):
    nested = ("formats: [&a [x, x, x, x, x, x], &b [*a, *a, *a, *a, *a, *a], "
              "&c [*b, *b, *b, *b, *b, *b], [*c, *c, *c, *c, *c, *c]]")
    (refusal,) = _refused(tmp_path, "formats: [edi]", nested)
    assert refusal["id"] == SET_ID
    assert len(refusal["reason"]) <= op.REASON_MAX_LEN, len(refusal["reason"])


def test_a_linked_side_file_is_refused(tmp_path):
    pkg = fx.make_package(tmp_path / "surveys")
    side, elsewhere = pkg / op.SIDE_FILE, tmp_path / "elsewhere.yaml"
    elsewhere.write_bytes(side.read_bytes())
    side.unlink()
    side.symlink_to(elsewhere)
    for state in ("resolves", "dangles"):
        entries, refusals = op.load(pkg)
        assert entries == [], state
        assert [r for r in refusals if r["id"] is None and "link" in r["reason"]], (state, refusals)
        elsewhere.unlink(missing_ok=True)
