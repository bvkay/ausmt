"""Sets of other processing: the side file, the set folder and the bundle one set publishes
(engine/extract/_other_processing.py).

Pins, each over real files on disk:
  * the engine refuses every shape the package contract forbids, per set where the fault is one
    set's and for the whole side file where it is the file's, with a message that names the fault;
    a set declaring any format but edi is refused with a message that says only EDI is built;
    a side file that repeats a key in one mapping is refused whole, since the last value would win
    unseen;
  * the raw-text facts FILES.csv states (DATAID as written, the declared ZROT, the removed points
    per mode) are what the file carries;
  * the bundle: every member under `<slug>-processing-<id>/`, LICENSE.txt, README.txt and
    FILES.csv first, then
    one `<published id>.edi` per station holding the set file's bytes unchanged, the members written
    with the survey EDI zip's convention, and an unchanged input giving an unchanged sha256;
  * a file the engine reader cannot read fails that set only, keyed by its full path inside the
    package; a published station not served is left out and reported, and a map value that names
    no published station of the survey refuses the whole set.
"""
import csv
import hashlib
import io
import os
import sys
import zipfile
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
SERVED = {"A1": {"latitude": -30.1, "longitude": 136.9, "elevation_m": 100.0,
                 "start": "2018-01-02T03:04:05+00:00", "end": "2018-01-04T05:06:07+00:00"},
          "A2": {"latitude": -30.2, "longitude": 137.0, "elevation_m": None,
                 "start": None, "end": None}}
TEXT = dict(survey="Other Processing Fixture", licence="CC-BY-4.0",
            licence_deed="https://creativecommons.org/licenses/by/4.0/", licensor="AusMT CI",
            citation="AusMT CI (n.d.). Other Processing Fixture.",
            licence_text="Licence: CC-BY-4.0\nLicensor: AusMT CI\n")


def _pkg(tmp_path, **kw):
    return fx.make_package(tmp_path / "surveys", **kw)


def _side(**over):
    """The fixture side file with one field of the entry replaced (a raw YAML line)."""
    text = fx.SIDE_YAML.format(set_id="contractor-2018")
    for key, line in over.items():
        lines = text.split("\n")
        idx = next(i for i, ln in enumerate(lines) if ln.strip().startswith(f"{key}:")
                   or ln.strip().startswith(f"- {key}:"))
        indent = lines[idx][:len(lines[idx]) - len(lines[idx].lstrip())]
        lead = "- " if lines[idx].strip().startswith("- ") else ""
        lines[idx] = f"{indent}{lead}{line}"
        text = "\n".join(lines)
    return text


def test_a_package_without_sets_declares_nothing(tmp_path):
    pkg = _pkg(tmp_path, with_set=False)
    assert op.load(pkg) == ([], [])


def test_a_valid_side_file_loads_one_entry(tmp_path):
    pkg = _pkg(tmp_path)
    entries, refusals = op.load(pkg)
    assert refusals == []
    (e,) = entries
    assert e.id == "contractor-2018"
    assert e.label == "Contractor processing, fixture"
    assert e.files_written == "2018-03" and e.software == "not stated"
    assert e.source == {"record": "EXAMPLE record 1", "item": "example download item",
                        "folder": "Example-Final_EDI_Files"}
    assert e.formats == ("edi",)
    assert e.stations == {"Vulcan_A2.edi": "A1", "Vulcan_A1.edi": "A2"}


@pytest.mark.parametrize("over, words", [
    ({"formats": "formats: [edi, emtfxml]"}, "only EDI is built"),
    ({"formats": "formats: [mth5]"}, "only EDI is built"),
    ({"id": "id: Contractor-2018"}, "`id` must match"),
    ({"id": "id: a-processing-b"}, "'-processing-'"),
    ({"id": "id: " + "a" * 41}, "at most 40"),
    ({"label": "label: " + "L" * 81}, "at most 80"),
    ({"files_written": "files_written: March 2018"}, "is not YYYY"),
    ({"files_written": "files_written: \"2018-02-30\""}, "not a calendar date"),
    ({"software": "software: \"\""}, "`software` must be non-empty"),
    ({"note": "notes: >-"}, "unknown key(s) notes"),
    ({"folder": "folder: Example\\\\Final"}, "POSIX separators"),
    ({"record": "registry: EXAMPLE"}, "unknown key(s) registry"),
])
def test_an_entry_that_breaks_the_contract_is_refused_by_name(tmp_path, over, words):
    pkg = _pkg(tmp_path, side=_side(**over))
    entries, refusals = op.load(pkg)
    assert entries == []
    # A refused id also leaves the fixture's set folder undeclared, which is reported on its own.
    assert [r for r in refusals if words in r["reason"]], refusals
    assert all(words in r["reason"] or r["reason"].startswith("set folder with no entry")
               for r in refusals), refusals


def test_a_station_map_that_breaks_the_contract_is_refused(tmp_path):
    for bad, words in ((' "Vulcan_A1.edi": A1', "mapped from both"),
                       (' "Vulcan_A1.edi": "A2 bad"', "not a published station id")):
        root = tmp_path / bad.strip().replace('"', "").replace(" ", "_").replace(":", "")
        text = fx.SIDE_YAML.format(set_id="contractor-2018").replace(
            '      "Vulcan_A1.edi": A2', "     " + bad)
        pkg = fx.make_package(root, side=text)
        entries, refusals = op.load(pkg)
        assert entries == [] and words in refusals[0]["reason"], refusals


def test_the_set_folder_must_hold_exactly_the_mapped_files(tmp_path):
    pkg = _pkg(tmp_path)
    sdir = op.set_root(pkg) / "contractor-2018" / "edi"
    (sdir / "extra.edi").write_bytes(b">HEAD\n")
    assert "does not name: extra.edi" in op.load(pkg)[1][0]["reason"]
    (sdir / "extra.edi").unlink()
    (sdir / "Vulcan_A1.edi").unlink()
    assert "does not hold: Vulcan_A1.edi" in op.load(pkg)[1][0]["reason"]


def test_a_set_folder_carrying_another_format_is_refused_as_edi_only(tmp_path):
    pkg = _pkg(tmp_path)
    (op.set_root(pkg) / "contractor-2018" / "emtfxml").mkdir()
    (reason,) = [r["reason"] for r in op.load(pkg)[1]]
    assert "emtfxml" in reason and "only EDI is built" in reason


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symlinks on this platform")
def test_a_symlinked_set_file_is_refused(tmp_path):
    pkg = _pkg(tmp_path)
    sdir = op.set_root(pkg) / "contractor-2018" / "edi"
    target = tmp_path / "outside.edi"
    target.write_bytes((sdir / "Vulcan_A1.edi").read_bytes())
    (sdir / "Vulcan_A1.edi").unlink()
    (sdir / "Vulcan_A1.edi").symlink_to(target)
    assert "not a regular file" in op.load(pkg)[1][0]["reason"]


def test_whole_file_faults_refuse_every_set(tmp_path):
    pkg = _pkg(tmp_path)
    side = pkg / op.SIDE_FILE
    for text, words in (("other_processing: [\n", "could not be read as YAML"),
                        ("other_processing: []\n", "non-empty list"),
                        (side.read_text() + "extra: 1\n", "single key `other_processing`")):
        side.write_text(text, encoding="utf-8")
        entries, refusals = op.load(pkg)
        assert entries == []
        assert any(r["id"] is None and words in r["reason"] for r in refusals), refusals


def test_a_side_file_that_repeats_a_key_is_refused_whole(tmp_path):
    base = fx.SIDE_YAML.format(set_id="contractor-2018")
    cases = (
        ("stations", base.replace('      "Vulcan_A1.edi": A2',
                                  '      "Vulcan_A1.edi": A1\n      "Vulcan_A1.edi": A2'),
         "'Vulcan_A1.edi'"),
        ("label", base.replace("    label: Contractor processing, fixture",
                               "    label: Contractor processing, fixture\n    label: Other label"),
         "'label'"),
    )
    for name, text, key in cases:
        pkg = fx.make_package(tmp_path / name, side=text)
        entries, refusals = op.load(pkg)
        assert entries == [], name
        whole = [r for r in refusals if r["id"] is None]
        assert len(whole) == 1 and key in whole[0]["reason"] and "more than once" in whole[0]["reason"], \
            refusals


def test_a_set_id_declared_twice_refuses_both(tmp_path):
    pkg = _pkg(tmp_path)
    body = fx.SIDE_YAML.format(set_id="contractor-2018").split("\n", 1)[1]
    (pkg / op.SIDE_FILE).write_text("other_processing:\n" + body + body, encoding="utf-8")
    entries, refusals = op.load(pkg)
    assert entries == [] and len(refusals) == 2
    assert all("declared 2 times" in r["reason"] for r in refusals)


def test_a_set_folder_no_entry_declares_is_reported(tmp_path):
    pkg = _pkg(tmp_path)
    (op.set_root(pkg) / "stray-set" / "edi").mkdir(parents=True)
    entries, refusals = op.load(pkg)
    assert [e.id for e in entries] == ["contractor-2018"]
    assert refusals == [{"id": "stray-set", "reason": f"set folder with no entry in {op.SIDE_FILE}"}]
    (pkg / op.SIDE_FILE).unlink()
    entries, refusals = op.load(pkg)
    assert entries == [] and {r["id"] for r in refusals} == {"contractor-2018", "stray-set"}


def test_is_set_path_names_the_set_folder_only():
    assert op.is_set_path("transfer_functions/other_processing/x/edi/1.edi")
    assert op.is_set_path("slug/transfer_functions/other_processing/x/edi/1.edi")
    assert not op.is_set_path("slug/transfer_functions/edi/1.edi")
    assert not op.is_set_path("other_processing/x/edi/1.edi")


# The sample EDI already marks its last 8 periods EMPTY in every resistivity and phase block while
# its impedance there is a number; the synthetic edits mark the first periods on top of those.
SAMPLE_REMOVED = 8


def test_edi_facts_are_what_the_file_carries():
    a1 = next(p for p in fx.SAMPLE_EDIS if p.name == "Vulcan_A1.edi")
    plain = op.edi_facts(a1.read_bytes())
    assert plain == {"label_in_file": "A1", "declared_rotation_deg": 0.0,
                     "removed_xy": SAMPLE_REMOVED, "removed_yx": SAMPLE_REMOVED}
    facts = op.edi_facts(fx.set_edi(a1, dataid="1 ", removed_xy=3, removed_yx=2))
    assert facts == {"label_in_file": "1 ", "declared_rotation_deg": 7.0,
                     "removed_xy": SAMPLE_REMOVED + 3, "removed_yx": SAMPLE_REMOVED + 2}
    varying = fx.edit_block(a1.read_text(encoding="latin-1"), "ZROT", 1, "7.000000E+00")
    assert op.edi_facts(varying.encode("latin-1"))["declared_rotation_deg"] is None
    none = op.edi_facts(fx.set_edi(a1, dataid="1", declare_empty=False))
    assert none["removed_xy"] is None and none["removed_yx"] is None


def test_a_removed_point_needs_a_numeric_impedance_in_that_mode():
    a1 = next(p for p in fx.SAMPLE_EDIS if p.name == "Vulcan_A1.edi")
    text = fx.set_edi(a1, dataid="1", removed_xy=3, removed_yx=0).decode("latin-1")
    text = fx.edit_block(text, "ZXYR", 1, fx.EMPTY)
    assert op.edi_facts(text.encode("latin-1"))["removed_xy"] == SAMPLE_REMOVED + 2


def _build(tmp_path, pkg, served=SERVED, read=None, published=frozenset(SERVED)):
    (entry,) = op.load(pkg)[0]
    kw = {} if read is None else {"read": read}
    return entry, op.build_set(entry, pkg, SLUG, tmp_path / "out", served, published=published,
                               **TEXT, **kw)


def test_the_bundle_layout_is_the_contract(tmp_path):
    pkg = _pkg(tmp_path)
    entry, res = _build(tmp_path, pkg)
    assert res.refused is None and res.rel == "bundles/op-fixture-processing-contractor-2018-edi.zip"
    assert res.path == tmp_path / "out" / res.rel
    folder = "op-fixture-processing-contractor-2018/"
    with zipfile.ZipFile(res.path) as z:
        names = z.namelist()
        assert names == [folder + "LICENSE.txt", folder + "README.txt", folder + "FILES.csv",
                         folder + "A1.edi", folder + "A2.edi"]
        assert z.read(folder + "LICENSE.txt").decode("utf-8") == TEXT["licence_text"]
        sdir = op.set_root(pkg) / entry.id / "edi"
        assert z.read(folder + "A1.edi") == (sdir / "Vulcan_A2.edi").read_bytes()
        assert z.read(folder + "A2.edi") == (sdir / "Vulcan_A1.edi").read_bytes()
        rows = list(csv.DictReader(io.StringIO(z.read(folder + "FILES.csv").decode("utf-8"))))
        readme = z.read(folder + "README.txt").decode("utf-8")
    assert list(rows[0]) == list(op.FILES_COLUMNS)
    a1 = (sdir / "Vulcan_A2.edi").read_bytes()
    assert rows[0] == {
        "station_id": "A1", "file": "A1.edi", "source_path": "Example-Final_EDI_Files/Vulcan_A2.edi",
        "sha256": hashlib.sha256(a1).hexdigest(), "bytes": str(len(a1)), "label_in_file": "1 ",
        "declared_rotation_deg": "7.0", "periods": "62",
        "removed_xy": str(SAMPLE_REMOVED + 3), "removed_yx": str(SAMPLE_REMOVED + 2),
        "latitude": "-30.1", "longitude": "136.9", "elevation_m": "100.0",
        "start": "2018-01-02T03:04:05+00:00", "end": "2018-01-04T05:06:07+00:00"}
    assert rows[1]["station_id"] == "A2" and rows[1]["removed_yx"] == str(SAMPLE_REMOVED + 4)
    assert rows[1]["elevation_m"] == "" and rows[1]["start"] == "" and rows[1]["end"] == ""
    for words in ("Contractor processing, fixture", "Processed by:  Example Contractor",
                  "Named by the folder in the custodian's release", "Files written: 2018-03",
                  "Software:      not stated", "Source record: EXAMPLE record 1",
                  "Source item:   example download item", "Source folder: Example-Final_EDI_Files",
                  "A synthetic set", "byte for byte", "is not a join key", "may be",
                  "placeholders", "come from the published station", "removed_xy and removed_yx",
                  "The map, the curves and the station pages show the published processing",
                  "Licence:     CC-BY-4.0", "Cite the survey as: AusMT CI (n.d.)"):
        assert words in readme, words
    assert "\u2014" not in readme and "\u2013" not in readme


def test_the_bundle_is_reproducible_and_follows_the_survey_zip_convention(tmp_path):
    import build_portal as bp
    pkg = _pkg(tmp_path)
    _e, first = _build(tmp_path, pkg)
    one = first.path.read_bytes()
    _e, second = _build(tmp_path, pkg)
    assert second.path.read_bytes() == one
    _rel, survey_zip = bp._emit_survey_edi_zip(fx.SAMPLE_EDIS, SLUG, tmp_path / "survey",
                                               license_txt="LICENCE")

    def convention(path):
        with zipfile.ZipFile(path) as z:
            return {(i.date_time, i.compress_type, i.external_attr, i.create_system)
                    for i in z.infolist()}
    assert convention(first.path) == convention(survey_zip)


def test_an_unreadable_file_fails_its_set_only_keyed_by_its_full_path(tmp_path):
    pkg = _pkg(tmp_path)
    (op.set_root(pkg) / "contractor-2018" / "edi" / "Vulcan_A1.edi").write_bytes(b"not an edi\n")
    _e, res = _build(tmp_path, pkg)
    assert res.path is None and res.rel is None
    assert "could not read 1 file" in res.refused
    (fail,) = res.failures
    assert fail["file"] == "op-fixture/transfer_functions/other_processing/contractor-2018/edi/Vulcan_A1.edi"
    assert fail["error"]
    assert not (tmp_path / "out" / "bundles" / "op-fixture-processing-contractor-2018-edi.zip").exists()


def test_a_station_not_served_is_left_out_and_reported(tmp_path):
    pkg = _pkg(tmp_path)
    _e, res = _build(tmp_path, pkg, served={"A2": SERVED["A2"]})
    assert res.stations == ["A2"]
    assert res.left_out == [{
        "file": "op-fixture/transfer_functions/other_processing/contractor-2018/edi/Vulcan_A2.edi",
        "station": "A1", "reason": "the published station is not served in this build"}]
    with zipfile.ZipFile(res.path) as z:
        assert [n.rsplit("/", 1)[1] for n in z.namelist()] == ["LICENSE.txt", "README.txt",
                                                               "FILES.csv", "A2.edi"]
    _e, none = _build(tmp_path, pkg, served={})
    assert none.path is None and none.refused is None and none.not_offered
    assert [x["station"] for x in none.left_out] == ["A1", "A2"]
    assert not (tmp_path / "out" / "bundles" / "op-fixture-processing-contractor-2018-edi.zip").exists()


def test_a_map_value_the_survey_does_not_publish_refuses_the_set(tmp_path):
    side = fx.SIDE_YAML.format(set_id="contractor-2018").replace('"Vulcan_A2.edi": A1',
                                                                  '"Vulcan_A2.edi": ZZ9')
    pkg = _pkg(tmp_path, side=side)
    zpath = tmp_path / "out" / "bundles" / "op-fixture-processing-contractor-2018-edi.zip"
    zpath.parent.mkdir(parents=True)
    zpath.write_bytes(b"left from an earlier build")
    _e, res = _build(tmp_path, pkg, published=set(SERVED))
    assert res.path is None and res.rel is None and res.stations == [] and res.left_out == []
    assert res.refused == ("the stations map names 1 station(s) the survey does not publish: ZZ9 "
                           "(from Vulcan_A2.edi)")
    assert not zpath.exists()
    # A published station that this build does not serve is still left out, not refused.
    _e, res = _build(tmp_path, pkg, served={}, published={"A1", "A2", "ZZ9"})
    assert res.refused is None and res.not_offered
    assert {x["station"] for x in res.left_out} == {"A2", "ZZ9"}


def test_a_set_file_that_cannot_be_read_for_its_bytes_fails_the_set(tmp_path):
    """The reader is stubbed to succeed, so only the read of the file's bytes can fail."""
    pkg = _pkg(tmp_path)
    (entry,) = op.load(pkg)[0]
    lost = op.set_root(pkg) / "contractor-2018" / "edi" / "Vulcan_A1.edi"
    lost.unlink()
    lost.symlink_to(tmp_path / "nowhere.edi")

    class _Read:
        period = None

    try:
        res = op.build_set(entry, pkg, SLUG, tmp_path / "out", SERVED, published=frozenset(SERVED),
                           read=lambda _path: _Read(), **TEXT)
    except OSError as e:
        pytest.fail(f"a set file's bytes that cannot be read stopped the build: {e!r}")
    assert res.path is None and "could not read 1 file" in res.refused
    (fail,) = res.failures
    assert fail["file"].endswith("/contractor-2018/edi/Vulcan_A1.edi") and fail["error"]


def test_a_readme_without_a_citation_prints_no_citation_section(tmp_path):
    pkg = _pkg(tmp_path)
    (entry,) = op.load(pkg)[0]
    kw = dict(TEXT, citation="")
    kw.pop("licence_text")
    readme = op.readme_text(entry, slug=SLUG, n_stations=2, **kw)
    assert "Citation" not in readme and "Cite the survey" not in readme
    assert readme.rstrip("\n").endswith("Licensor:    AusMT CI")
