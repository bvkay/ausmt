"""The side-file rules both gates apply, as the engine applies them (engine/extract/_other_processing.py).

Pins, each over a real package on disk read by load():
  * neither a set id nor a survey slug may have `processing` as one of its hyphen-separated words,
    so `<slug>-processing-<id>` splits one way only; a word that merely contains it is legal. A set
    with such an id is refused, and a survey with such a slug is dropped and recorded;
  * a one-line field (label, processed_by, software, files_written, source.record, source.item,
    source.folder) carrying any character of Unicode category Cc, Zl or Zp is refused, wherever in
    the value it sits; attribution and note may carry a line feed and nothing else of those;
  * a YAML merge key (<<) refuses the side file with a reason that says merge keys are not
    accepted;
  * a `stations` key (a set file's name) carrying a character of category Cc, Zl or Zp is refused,
    because FILES.csv prints the name on one line.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(HERE))

import _other_processing as op  # noqa: E402
import _otherproc_fixtures as fx  # noqa: E402

pytest.importorskip("yaml")

SET_ID = "contractor-2018"


def _side(old: str, new: str, set_id: str = SET_ID) -> str:
    text = fx.SIDE_YAML.format(set_id=set_id)
    assert text.count(old) == 1, old
    return text.replace(old, new)


def _load(tmp_path: Path, side: str | None = None, set_id: str = SET_ID):
    return op.load(fx.make_package(tmp_path / "surveys", set_id=set_id, side=side))


# One table for both gates: the surveys validator's tests hold the same rows against its own rule.
# Each name is tried as a set id and as a survey slug; the flag is True where both are refused.
RESERVED_WORD_CASES = [
    ("processing", True),
    ("processing-x", True),
    ("x-processing", True),
    ("a-processing-b", True),
    ("north-processing-2019", True),
    ("processing-processing", True),
    ("reprocessing-2019", False),
    ("preprocessing", False),
    ("processing2-x", False),
    ("x-processings", False),
    ("contractor-2018", False),
]


@pytest.mark.parametrize("set_id, refused", RESERVED_WORD_CASES)
def test_a_set_id_with_processing_as_a_word_is_refused(tmp_path, set_id, refused):
    entries, refusals = _load(tmp_path, set_id=set_id)
    if not refused:
        assert refusals == [] and [e.id for e in entries] == [set_id]
        return
    assert entries == []
    (refusal,) = refusals
    assert refusal["id"] == set_id
    assert "'processing' as one of its hyphen-separated words" in refusal["reason"], refusal


def _discover(root: Path) -> tuple[list, list]:
    """(slugs the build takes up, [(package folder, reason)] it drops) for the packages in `root`."""
    import build_portal as bp  # noqa: PLC0415
    args = SimpleNamespace(surveys=str(root), raw=None, input_format="auto")
    found = bp.discover_work(args, None, None)
    return [entry[6] for entry in found[0]], found[-1]


@pytest.mark.parametrize("slug, refused", RESERVED_WORD_CASES)
def test_a_survey_slug_with_processing_as_a_word_is_dropped(tmp_path, slug, refused):
    fx.make_package(tmp_path, slug=slug, with_set=False)
    slugs, dropped = _discover(tmp_path)
    if not refused:
        assert slugs == [slug] and dropped == []
        return
    assert slugs == [], "the build takes up a survey whose zips can carry another survey's set name"
    ((folder, reason),) = dropped
    assert folder == slug and "'processing' as one of its hyphen-separated words" in reason


def test_the_slug_rule_reads_the_slug_the_build_publishes(tmp_path):
    pkg = fx.make_package(tmp_path, slug="alpha", with_set=False)
    text = (pkg / "survey.yaml").read_text(encoding="utf-8")
    (pkg / "survey.yaml").write_text(text.replace("slug: alpha", "slug: alpha processing x"),
                                     encoding="utf-8")
    slugs, dropped = _discover(tmp_path)
    assert slugs == [] and [d[0] for d in dropped] == ["alpha"]


ONE_LINE = {
    "label": ("label: Contractor processing, fixture", 'label: "Contractor{c}processing"'),
    "processed_by": ("processed_by: Example Contractor", 'processed_by: "Example{c}Contractor"'),
    "software": ("software: not stated", 'software: "{c}not stated"'),
    "files_written": ('files_written: "2018-03"', 'files_written: "{c}2018-03"'),
    "record": ("record: EXAMPLE record 1", 'record: "EXAMPLE{c}record 1"'),
    "item": ("item: example download item", 'item: "example download item{c}"'),
    "folder": ("folder: Example-Final_EDI_Files", 'folder: "Example{c}Final_EDI_Files"'),
}
# YAML double-quoted escapes: a tab, a line feed, NEL and CSI (Cc), the line separator (Zl) and
# the paragraph separator (Zp).
CHARS = {"tab": "\\t", "lf": "\\n", "nel": "\\x85", "csi": "\\x9b", "ls": "\\u2028",
         "ps": "\\u2029"}


@pytest.mark.parametrize("char", sorted(CHARS))
@pytest.mark.parametrize("field", sorted(ONE_LINE))
def test_a_one_line_field_with_a_control_character_is_refused(tmp_path, field, char):
    old, new = ONE_LINE[field]
    entries, refusals = _load(tmp_path, _side(old, new.format(c=CHARS[char])))
    assert entries == [], field
    (refusal,) = refusals
    assert f"`{field}` carries a control character" in refusal["reason"], refusal


@pytest.mark.parametrize("field", ["attribution", "note"])
def test_attribution_and_note_may_carry_a_line_feed_and_nothing_else(tmp_path, field):
    body = {"attribution": "Named by the folder in the custodian's release.",
            "note": "A synthetic set."}[field]
    # The fixture writes the field as a folded block on the line after its key; write it instead as
    # one double-quoted value, so each case states exactly the characters it carries.
    lines = fx.SIDE_YAML.format(set_id=SET_ID).split("\n")
    i = lines.index(f"    {field}: >-")
    lines[i:i + 2] = [f'    {field}: "{body}\\nSecond line."']
    entries, refusals = _load(tmp_path / "ok", "\n".join(lines))
    assert refusals == [], refusals
    assert getattr(entries[0], field) == f"{body}\nSecond line."
    for name, esc in (("tab", "\\t"), ("nel", "\\x85"), ("ls", "\\u2028"), ("cr", "\\r")):
        lines[i] = f'    {field}: "{body}{esc}Second line."'
        entries, refusals = _load(tmp_path / name, "\n".join(lines))
        assert entries == [], name
        assert f"`{field}` carries a control character" in refusals[0]["reason"], (name, refusals)


def test_a_merge_key_refuses_the_side_file_and_says_why(tmp_path):
    entries, refusals = _load(tmp_path, _side("    source:\n",
                                              "    source:\n      <<: {item: merged}\n"))
    assert entries == []
    (refusal,) = [r for r in refusals if r["id"] is None]
    assert "merge key" in refusal["reason"] and "not accepted" in refusal["reason"], refusal
    assert "ConstructorError" not in refusal["reason"], refusal


@pytest.mark.parametrize("char", sorted(CHARS))
def test_a_stations_key_with_a_control_character_is_refused(tmp_path, char):
    entries, refusals = _load(tmp_path, _side('"Vulcan_A1.edi": A2',
                                              f'"Vulcan{CHARS[char]}A1.edi": A2'))
    assert entries == []
    (refusal,) = refusals
    assert "`stations` key" in refusal["reason"], refusal
    assert "carries a control character" in refusal["reason"], refusal
