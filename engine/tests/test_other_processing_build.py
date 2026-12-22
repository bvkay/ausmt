"""Sets of other processing through the corpus build.

Pins, each over a real build written to disk and read back:
  * A SET IS NEVER A SURVEY OR A STATION. The same package built with and without a set publishes
    the same bytes in every output, file for file, apart from the set's own bundle, its manifest
    other_processing row, its build_report row and the survey page that offers it. The set's files reuse the published file names
    for the other station, so a walker that picked a set file up, or joined it by name, would show.
  * The bundle is written only beside the survey's own EDI zip: a survey whose EDIs are not
    served builds no set, and a set row whose station the coordinate gate withholds is left out.
  * A set the engine reader cannot read is not built, the build still exits 0, and the failure is
    reported under the file's full path inside the package, apart from the published-file ledgers.
  * Two zips never share a name: a survey whose slug holds the set infix is dropped and recorded.
  * The >INFO pre-flight over a package does not report a set's files.
"""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(HERE))

import _other_processing as op  # noqa: E402
import _otherproc_fixtures as fx  # noqa: E402

SLUG = "op-fixture"
ZIP = f"bundles/{SLUG}-processing-contractor-2018-edi.zip"
SET_KEY = f"{SLUG}/transfer_functions/other_processing/contractor-2018/edi"
# Keys whose values are the build clock or the build host, different between any two builds.
VOLATILE = {"generated", "generated_at", "build_id", "peak_rss_mib", "peak_rss_child_max_mib",
            "duration_seconds"}


_build = fx.build
_json = fx.read_json


def _strip(node):
    if isinstance(node, dict):
        return {k: _strip(v) for k, v in node.items() if k not in VOLATILE}
    if isinstance(node, list):
        return [_strip(v) for v in node]
    return node


def _comparable(out: Path, rel: str):
    """A file's content with the build clock removed, and the set's own rows removed from the two
    documents that list them."""
    path = out / rel
    if not rel.endswith(".json"):
        return path.read_bytes()
    doc = _strip(_json(path))
    if rel.endswith("manifest.json"):
        doc.pop("other_processing", None)
    if rel == "build_report.json":
        for entry in doc.get("surveys", {}).values():
            entry.pop("other_processing", None)
    return doc


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    """The same package built without and with the set."""
    base = tmp_path_factory.mktemp("op-pair")
    fx.make_package(base / "plain", with_set=False)
    fx.make_package(base / "with")
    _build(base / "plain", base / "out-plain")
    log = _build(base / "with", base / "out-with")
    return base / "out-plain", base / "out-with", log.stderr


def _files(out: Path) -> set:
    return {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}


def test_a_set_changes_no_published_output(pair):
    plain, with_set, _log = pair
    a, b = _files(plain), _files(with_set)
    assert b - a == {ZIP}, sorted(b - a)
    assert a - b == set()
    differ = [rel for rel in sorted(a) if _comparable(plain, rel) != _comparable(with_set, rel)]
    # The survey page offers the set in its own section; tests/test_other_processing_page.py pins
    # what that section says and that nothing else on the page moves.
    assert differ == [f"pages/surveys/{SLUG}.html"], differ


def test_the_manifest_lists_the_set_outside_files_and_bundles(pair):
    plain, with_set, _log = pair
    man, man0 = _json(with_set / "manifest.json"), _json(plain / "manifest.json")
    assert man0["other_processing"] == []
    (row,) = man["other_processing"]
    data = (with_set / ZIP).read_bytes()
    (survey_zip,) = [r for r in man["bundles"] if r["format"] == "edi-zip"]
    assert survey_zip["survey"] == "Other Processing Fixture" and survey_zip["slug"] == SLUG
    assert row == {**survey_zip, "url": ZIP, "size": len(data),
                   "sha256": hashlib.sha256(data).hexdigest(), "n_stations": 2,
                   "id": "contractor-2018", "label": "Contractor processing, fixture"}
    assert man["generated_count"] == len(man["files"]) + len(man["bundles"]) == man0["generated_count"]
    assert ZIP not in {r["url"] for r in man["files"] + man["bundles"]}
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(man, _json(ENGINE / "schema" / "manifest.schema.json"))


def test_the_bundle_carries_the_licence_file_of_the_survey_zip(pair):
    _plain, with_set, _log = pair
    (survey_zip,) = [r for r in _json(with_set / "manifest.json")["bundles"]
                     if r["format"] == "edi-zip"]
    with zipfile.ZipFile(with_set / survey_zip["url"]) as z:
        licence = z.read("LICENSE.txt")
    with zipfile.ZipFile(with_set / ZIP) as z:
        assert z.namelist()[0] == f"{SLUG}-processing-contractor-2018/LICENSE.txt"
        assert z.read(z.namelist()[0]) == licence
    assert b"CC-BY-4.0" in licence


def test_the_readme_cites_the_survey_as_its_page_does(pair):
    import html
    import re
    _plain, with_set, _log = pair
    page = (with_set / "pages" / "surveys" / f"{SLUG}.html").read_text(encoding="utf-8")
    line = re.search(r'<p class="citeline"><span[^>]*>Cite as:</span> (.*?)</p>', page, re.S).group(1)
    cited = html.unescape(re.sub(r"<[^>]+>", "", line))
    assert cited.endswith(f"https://example.org/surveys/{SLUG}"), cited
    with zipfile.ZipFile(with_set / ZIP) as z:
        readme = z.read(f"{SLUG}-processing-contractor-2018/README.txt").decode("utf-8")
    assert f"Cite the survey as: {cited}\n" in readme, readme[-400:]


def test_the_bundle_carries_the_published_station_facts(pair):
    _plain, with_set, _log = pair
    import csv
    import io
    with zipfile.ZipFile(with_set / ZIP) as z:
        rows = list(csv.DictReader(io.StringIO(
            z.read(f"{SLUG}-processing-contractor-2018/FILES.csv").decode("utf-8"))))
    cat = {r[0]: r for r in _json(with_set / "catalogue.json")}
    st = _json(with_set / "products" / SLUG / "A1" / "station.json")
    assert [r["station_id"] for r in rows] == ["A1", "A2"]
    assert rows[0]["latitude"] == repr(cat["A1"][2]) and rows[0]["longitude"] == repr(cat["A1"][3])
    (run,) = st["runs"]
    assert (rows[0]["start"], rows[0]["end"]) == (run["time_period"]["start"],
                                                  run["time_period"]["end"])
    assert rows[1]["start"] == "" and rows[1]["end"] == ""


def test_the_build_report_records_the_set(pair):
    _plain, with_set, _log = pair
    rep = _json(with_set / "build_report.json")
    entry = rep["surveys"][SLUG]
    assert entry["other_processing"] == [{"id": "contractor-2018", "bundle": ZIP, "stations": 2,
                                          "left_out": [], "failures": [], "refused": None}]
    assert entry["stations_dropped"] == [] and entry["source_parse_failures"] == []
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.validate(rep, _json(ENGINE / "schema" / "build_report.schema.json"))


def test_the_page_records_hold_what_a_page_needs(pair):
    """The in-build page records, through the function the build calls, over the same package."""
    import build_portal as bp
    plain, with_set, _log = pair
    pkg = with_set.parent / "with" / SLUG
    out = with_set.parent / "records"
    manifest_rows, sets, warnings = [], {}, []
    records = [{"id": "A1", "ausmt_id": f"au.{SLUG}.A1", "lat": -30.1, "lon": 136.9, "elev_m": None},
               {"id": "A2", "ausmt_id": f"au.{SLUG}.A2", "lat": -30.2, "lon": 137.0, "elev_m": None}]
    rows = bp._emit_other_processing(
        pkgdir=pkg, slug=SLUG, label="Other Processing Fixture", out=out, meta={}, org="AusMT CI",
        lic="CC-BY-4.0", custodian="AusMT CI", base_url="", served_records=records,
        published_ids={"A1", "A2"}, runs_by_id={}, manifest_rows=manifest_rows, sets_by_slug=sets,
        warnings=warnings, licence_text="the licence\n",
        page_url=f"https://example.org/surveys/{SLUG}")
    assert rows[0]["bundle"] == ZIP and warnings == []
    (rec,) = sets[SLUG]
    assert rec["stations"] == ["A1", "A2"] and rec["row"] == manifest_rows[0]
    for key in ("label", "processed_by", "attribution", "files_written", "software", "source", "note"):
        assert rec[key], key


def test_a_survey_whose_edis_are_not_served_builds_no_set(tmp_path):
    cases = (("embargo", {"access": "{ level: embargoed, embargo_until: 2999-01-01 }"}, True),
             ("licence", {"licence": "All rights reserved"}, True),
             ("no-bundle-flag", {}, False))
    for name, kw, bundle in cases:
        root, out = tmp_path / name, tmp_path / f"out-{name}"
        fx.make_package(root, **kw)
        r = subprocess.run([sys.executable, "-m", "extract.build_portal", "--surveys", str(root),
                            "--out", str(out), "--no-validate", *(["--bundle-edi"] if bundle else [])],
                           cwd=str(ENGINE), capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert not (out / ZIP).exists(), name
        assert _json(out / "manifest.json")["other_processing"] == [], name
        assert "other_processing" not in _json(out / "build_report.json")["surveys"][SLUG], name


def test_a_station_the_coordinate_gate_withholds_is_left_out(tmp_path):
    root, out = tmp_path / "s", tmp_path / "out"
    fx.make_package(root, access="{ level: open, coordinate_overrides: { A1: withheld } }")
    _build(root, out)
    (row,) = _json(out / "manifest.json")["other_processing"]
    assert row["n_stations"] == 1
    with zipfile.ZipFile(out / ZIP) as z:
        assert [n.rsplit("/", 1)[1] for n in z.namelist()] == ["LICENSE.txt", "README.txt",
                                                               "FILES.csv", "A2.edi"]
    rep = _json(out / "build_report.json")["surveys"][SLUG]
    (op_row,) = rep["other_processing"]
    assert op_row["left_out"] == [{"file": f"{SET_KEY}/Vulcan_A2.edi", "station": "A1",
                                   "reason": "the published station is not served in this build"}]
    assert any("left out" in w and "A1" in w for w in rep["warnings"])


@pytest.fixture(scope="module")
def refused(tmp_path_factory):
    base = tmp_path_factory.mktemp("op-refused")
    pkg = fx.make_package(base / "s")
    (op.set_root(pkg) / "contractor-2018" / "edi" / "Vulcan_A1.edi").write_bytes(b"not an edi\n")
    _build(base / "s", base / "out")
    return base


def test_an_unreadable_set_file_fails_the_set_and_not_the_build(refused):
    out = refused / "out"
    assert not (out / ZIP).exists()
    assert _json(out / "manifest.json")["other_processing"] == []
    rep = _json(out / "build_report.json")["surveys"][SLUG]
    (row,) = rep["other_processing"]
    assert row["bundle"] is None and "could not read 1 file" in row["refused"]
    assert [f["file"] for f in row["failures"]] == [f"{SET_KEY}/Vulcan_A1.edi"]
    assert rep["source_parse_failures"] == [] and rep["stations_dropped"] == []
    assert rep["stations_built"] == 2
    assert any("other processing contractor-2018 NOT built" in w for w in rep["warnings"])


def test_a_survey_whose_zip_would_take_a_sets_name_is_dropped(tmp_path):
    """The survey EDI zip of `alpha-processing-x` and the set `x` of `alpha` are one file name."""
    root, out = tmp_path / "s", tmp_path / "out"
    fx.make_package(root, slug="alpha", set_id="x")
    other = fx.make_package(root, slug="alpha-processing-x", with_set=False) / "survey.yaml"
    other.write_text(other.read_text(encoding="utf-8").replace(
        "Other Processing Fixture", "Other Survey"), encoding="utf-8")
    _build(root, out)
    man = _json(out / "manifest.json")
    (row,) = man["other_processing"]
    assert row["url"] == "bundles/alpha-processing-x-edi.zip"
    assert hashlib.sha256((out / row["url"]).read_bytes()).hexdigest() == row["sha256"]
    assert row["url"] not in {b["url"] for b in man["bundles"]}
    (dropped,) = _json(out / "build_report.json")["surveys_dropped"]
    assert dropped["survey"] == "alpha-processing-x"
    assert "'processing' as one of its hyphen-separated words" in dropped["reason"]


def test_the_preflight_does_not_report_a_set_file(tmp_path):
    import edi_preflight
    pkg = fx.make_package(tmp_path)
    report = edi_preflight.preflight_tree(pkg)
    paths = sorted(f["path"] for f in report["findings"])
    assert paths == ["transfer_functions/edi/Vulcan_A1.edi", "transfer_functions/edi/Vulcan_A2.edi"]
    assert report["summary"]["files"] == 2
    root_report = edi_preflight.preflight_tree(tmp_path)
    assert sorted(f["path"] for f in root_report["findings"]) == [f"{SLUG}/{p}" for p in paths]
    assert edi_preflight.SET_DIR == op.SET_DIR
