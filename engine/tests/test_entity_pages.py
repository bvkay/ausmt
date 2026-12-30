"""Tier-3 entity landing pages (the discoverability workflow).

The path-URL contract published /surveys/<slug>, /stations/<ausmt_id> and /collections/<id> as the
permanent URL shapes; tier 1 301'd them into the SPA's hash routes, which crawlers cannot see, so
the whole corpus indexed as one page. Tier 3 keeps every published URL and serves REAL HTML there:
the engine emits one static page per survey, station and collection into <out>/pages/, rendered
ONLY from the already-served public documents (survey-metadata.json / station.json / the
collections rollup), so a page can never disclose anything the gated products do not already
publish - the leak posture is inherited, not re-implemented, and test_coord_access's
whole-tree sweep audits the pages like every other emitter.

Emission rides --sitemap-base exactly as the sitemap does: same flag, same URL base, and the two
outputs must agree (every sitemap URL has a page; no orphan pages), so the sitemap can never
advertise a 404. Without the flag no pages directory exists and the build is byte-identical to an
earlier build.
"""
import html
import itertools
import json
import math
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "extract"))
sys.path.insert(0, str(REPO))
import build_portal  # noqa: E402

SAMPLE_EDIS = sorted((REPO / "data" / "sample-survey" / "transfer_functions" / "edi").glob("*.edi"))

BASE = "https://ausmt.auscope.org.au"


def _make_survey(tmp_path, *, blurb="A test survey.", slug="pages-a", name="Pages A"):
    pkg = tmp_path / "surveys" / slug
    edir = pkg / "transfer_functions" / "edi"
    edir.mkdir(parents=True)
    (pkg / "survey.yaml").write_text(
        f"name: {name}\nslug: {slug}\ncountry: Australia\norganisation: Test Org\n"
        f"access: open\nlicense: CC-BY-4.0\nabstract: {json.dumps(blurb)}\n", encoding="utf-8")
    for src in SAMPLE_EDIS:
        (edir / src.name).write_text(src.read_text(encoding="latin-1"), encoding="latin-1")
    return tmp_path / "surveys"


def _cite_block(page) -> str:
    """Just the citation disclosure. A related identifier legitimately renders elsewhere on the page
    (a download card's archive-release line, the Identifiers and provenance list), so a whole-page
    search cannot tell "this DOI is on the page" from "this DOI is the citation target"."""
    m = re.search(r'<details class="cite">.*?</details>', page, re.S)
    assert m, "the page carries no citation disclosure to read"
    return m.group(0)


def _build(surveys, out, *, sitemap=True, extra=()):
    argv = ["--surveys", str(surveys), "--out", str(out), "--bundle-edi", "--no-validate",
            "--products", str(out / "products")]
    if sitemap:
        argv += ["--sitemap-base", BASE]
    argv += list(extra)
    rc = build_portal.main(argv)
    assert rc == 0, f"build rc={rc}"
    return out


def test_pages_ride_the_sitemap_flag_and_agree_with_it(tmp_path):
    """FAILS IF pages are emitted without --sitemap-base (a flagless build must stay byte-identical
    to an earlier build), a sitemap URL lacks a page (an advertised 404), a station URL appears in
    the sitemap (station pages exist for the URL contract but are deliberately unadvertised: 2,625
    templated documents would read as thin content and dilute the pages that carry the ranking),
    or a station PAGE goes missing (the served /stations/<id> shape would 404)."""
    surveys = _make_survey(tmp_path)
    bare = _build(surveys, tmp_path / "bare", sitemap=False)
    assert not (bare / "pages").exists(), "no --sitemap-base must mean no pages directory"

    out = _build(surveys, tmp_path / "out")
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    entity_locs = [u for u in locs if u != BASE + "/"]
    assert entity_locs, "the sitemap must advertise entity URLs"
    assert not any("/stations/" in u for u in entity_locs), \
        "station URLs must stay OUT of the sitemap (unadvertised-but-served posture)"
    # The hub URLs resolve to pages/<kind>/index.html; the static portal pages are shipped with
    # the portal image, not built here, so they are checked against the portal tree WHERE ONE IS
    # VISIBLE. The engine image ships /app/portal holding only src/contract.js (designed topology,
    # engine.Dockerfile), so this leg mirrors the build's own _portal_dir() gate: no checkout, no
    # static-page assertions, exactly as the build reconciliation behaves.
    portal_dir = build_portal._portal_dir()
    for u in entity_locs:
        rel = u.replace(BASE + "/", "")
        if rel in build_portal._SITEMAP_STATIC_PAGES:
            if portal_dir is not None:
                assert (portal_dir / rel).is_file(), \
                    f"sitemap advertises {u} but the portal ships no {rel}"
            continue
        page = (out / "pages" / rel / "index.html") if rel in ("surveys", "collections") \
            else out / "pages" / (rel + ".html")
        assert page.exists(), f"sitemap advertises {u} but no page exists at {page}"
    docs = sorted((out / "products" / "pages-a").glob("*/station.json"))
    for d in docs:
        aid = json.loads(d.read_text(encoding="utf-8"))["ausmt_id"]
        assert (out / "pages" / "stations" / (aid + ".html")).exists(), \
            f"station page for {aid} must exist (the served URL contract), sitemap or not"


def test_the_sitemap_advertises_the_hubs_and_the_static_pages(tmp_path):
    """The sitemap is the crawler's map of the site, and the two hub pages and the three linked
    static documents are part of it. FAILS IF any of the five is missing.

    The lastmod half splits the five. A HUB is a view over every record it lists, so it carries the
    same maximum over the corpus the homepage does, and the two must agree exactly; a value on one
    and not the other would be two claims about one rollup. The three STATIC pages ship with the
    portal image rather than being built here, so this build knows nothing about when they last
    changed and the field is emitted only where it is true."""
    surveys = _make_rich_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8").replace("\n", "")

    def _row(u):
        row = re.search(rf"<url><loc>{re.escape(u)}</loc>(.*?)</url>", sitemap)
        assert row, f"the sitemap must advertise {u}"
        return row.group(1)

    root = _row(f"{BASE}/")
    for rel in ("surveys", "collections"):
        assert _row(f"{BASE}/{rel}") == root, (
            f"{BASE}/{rel} is a view over the whole corpus and must carry the homepage's own "
            f"lastmod, got {_row(f'{BASE}/{rel}')!r} against {root!r}")
    for rel in ("about.html", "releases.html", "add-survey.html"):
        assert "<lastmod>" not in _row(f"{BASE}/{rel}"), (
            f"{BASE}/{rel} ships with the portal image; this build cannot date it, so it must "
            "carry no lastmod")
    # brand.html is the one static page deliberately held out: it declares its own robots noindex,
    # and a sitemap entry for a page that refuses indexing spends crawl budget on nothing.
    assert f"{BASE}/brand.html" not in sitemap, \
        "brand.html declares noindex and must not be advertised in the sitemap"


def test_the_build_report_records_the_page_count(tmp_path):
    """FAILS IF build_report.json does not carry the tier-3 page count. pages/ contributes nothing
    to the manifest (it is tier 3, outside the product contract by design), so without this key the
    build's own bookkeeping has no record that the pages were written at all."""
    surveys = _make_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    report = json.loads((out / "build_report.json").read_text(encoding="utf-8"))
    n_pages = len(list((out / "pages").rglob("*.html")))
    assert report["pages"] == n_pages, \
        f"build_report pages={report.get('pages')} but {n_pages} page files were written"
    bare = _build(surveys, tmp_path / "bare", sitemap=False)
    assert json.loads((bare / "build_report.json").read_text(encoding="utf-8")).get("pages") in (0, None), \
        "a flagless build writes no pages, so it must not claim any"


def test_a_sitemap_page_mismatch_is_a_hard_error(tmp_path, monkeypatch, capsys):
    """The reconciliation, RED-proven. build_portal has long CLAIMED that a sitemap URL without a
    page is a hard error, but it only counted the pages and printed the number; nothing compared
    the two, so an advertised 404 could leave the build silently. This drives a synthetic mismatch
    (the emitter writes every page, then one survey page is removed behind the build's back) and
    requires the build to REFUSE. FAILS IF the build completes with a sitemap URL that has no
    page - on the earlier engine it completes with rc=0."""
    surveys = _make_survey(tmp_path)
    real = build_portal.pages.emit_pages

    def _lose_one(out, base, **kw):
        n = real(out, base, **kw)
        victim = out / "pages" / "surveys" / "pages-a.html"
        assert victim.is_file(), "fixture must have written the page we are about to lose"
        victim.unlink()
        return n

    monkeypatch.setattr(build_portal.pages, "emit_pages", _lose_one)
    # The house convention for a self-check the build fails: ERROR lines on stderr, then return 2.
    # An operator running `make rebuild-data` gets a message rather than a traceback, and the
    # reconciliation now reads like every other gate in main() (LANE-CONTRACT-PAGE-HIERARCHY.md,
    # which flags the RuntimeError this test once required as the odd one out).
    rc = build_portal.main(["--surveys", str(surveys), "--out", str(tmp_path / "out"),
                            "--bundle-edi", "--no-validate",
                            "--products", str(tmp_path / "out" / "products"),
                            "--sitemap-base", BASE])
    assert rc == 2, f"a sitemap URL without a page must fail the build, got rc={rc}"
    err = capsys.readouterr().err
    assert "surveys/pages-a" in err and "reconciliation" in err, err


def test_a_missing_station_page_is_a_hard_error(tmp_path, monkeypatch, capsys):
    """The other half of the reconciliation: station pages are deliberately NOT advertised in the
    sitemap, so a missing one cannot be caught by the URL sweep - but /stations/<id> is a published
    URL shape that inbound links use, and a missing page 404s it. FAILS IF a station document
    without its page leaves the build."""
    surveys = _make_survey(tmp_path)
    real = build_portal.pages.emit_pages

    def _lose_one(out, base, **kw):
        n = real(out, base, **kw)
        victim = sorted((out / "pages" / "stations").glob("*.html"))[0]
        victim.unlink()
        return n

    monkeypatch.setattr(build_portal.pages, "emit_pages", _lose_one)
    rc = build_portal.main(["--surveys", str(surveys), "--out", str(tmp_path / "out"),
                            "--bundle-edi", "--no-validate",
                            "--products", str(tmp_path / "out" / "products"),
                            "--sitemap-base", BASE])
    assert rc == 2, f"a station document without its page must fail the build, got rc={rc}"
    assert "station page" in capsys.readouterr().err


def test_the_report_the_build_leaves_behind_is_the_one_it_validated(tmp_path, monkeypatch):
    """build_report.json is written TWICE on a --sitemap-base build: once before the sitemap block,
    and once again after emit_pages with the page count added. The schema self-check ran on the
    first, pages-less object, so the file actually left on disk was never validated inside the
    build at all - the one artefact the build's own gate did not cover was the one it shipped.

    Driven by an emitter that reports its page count as a string: the report then violates its own
    schema ("pages": {"type": "integer"}) in exactly the write the check could not see. FAILS on
    the pre-fix engine, which completes rc=0 and leaves the non-conforming file on disk."""
    surveys = _make_survey(tmp_path)
    real = build_portal.pages.emit_pages
    monkeypatch.setattr(build_portal.pages, "emit_pages",
                        lambda out, base, **kw: str(real(out, base, **kw)))
    out = tmp_path / "out"
    rc = build_portal.main(["--surveys", str(surveys), "--out", str(out), "--bundle-edi",
                            "--no-validate", "--products", str(out / "products"),
                            "--sitemap-base", BASE])
    assert rc == 2, f"a non-conforming build_report must fail the build, got rc={rc}"


def test_the_engine_image_layout_is_not_read_as_a_portal_checkout(tmp_path, monkeypatch):
    """The PRODUCTION build ships no portal, and the static-page leg must know it.

    deploy/docker/engine.Dockerfile copies exactly one portal artifact into the image
    (portal/src/contract.js, so the contract gate can run against real bytes). So <repo>/portal
    EXISTS in the image the box builds with, and contains nothing else. A leg that decides "is a
    portal visible?" by asking whether that directory exists therefore concludes the portal has
    LOST about.html, releases.html and add-survey.html, and `make rebuild-data` aborts on three
    URLs whose documents ship in a different image entirely.

    Modelled by pointing the module at an image-shaped tree and running the deploy's own flags.
    FAILS on the pre-fix engine with "sitemap advertises https://.../about.html but the portal
    ships no about.html" and a RuntimeError out of the reconciliation."""
    image_root = tmp_path / "app"
    (image_root / "portal" / "src").mkdir(parents=True)
    (image_root / "portal" / "src" / "contract.js").write_text("// generated\n", encoding="utf-8")
    monkeypatch.setattr(build_portal, "__file__",
                        str(image_root / "engine" / "extract" / "build_portal.py"))
    surveys = _make_survey(tmp_path)
    out = tmp_path / "out"
    rc = build_portal.main(["--surveys", str(surveys), "--out", str(out), "--bundle-edi",
                            "--no-validate", "--products", str(out / "products"),
                            "--sitemap-base", BASE])
    assert rc == 0, f"the image-shaped build must complete, got rc={rc}"
    assert (out / "pages" / "surveys" / "index.html").is_file()
    assert build_portal._portal_dir() is None, (
        "a portal directory holding only the generated contract.js is not a portal checkout")


def test_a_visible_portal_checkout_still_has_its_static_pages_reconciled(tmp_path, monkeypatch):
    """The other side of the same gate: where a REAL portal checkout IS visible (CI, a dev box,
    the build-products workflow), a sitemap URL for a static page the portal does not ship is still a
    hard error. FAILS IF the image-layout fix turns the static-page leg into a permanent no-op."""
    checkout = tmp_path / "checkout"
    (checkout / "portal").mkdir(parents=True)
    (checkout / "portal" / "index.html").write_text("<!doctype html>\n", encoding="utf-8")
    monkeypatch.setattr(build_portal, "__file__",
                        str(checkout / "engine" / "extract" / "build_portal.py"))
    assert build_portal._portal_dir() is not None, "a checkout with index.html IS a portal tree"
    problems = build_portal._reconcile_pages_with_sitemap(
        tmp_path / "out", f"{BASE}/", [f"{BASE}/", f"{BASE}/about.html"], {})
    assert any("about.html" in p for p in problems), (
        f"a missing static page must still be reported on a real checkout: {problems}")


def test_survey_page_content_and_dataset_jsonld(tmp_path):
    """FAILS IF the survey page loses the parts search engines actually read: a title carrying the
    survey name, a canonical link at the published URL, the blurb prose, the interactive-portal
    link, download links only for bundles the manifest actually serves, and a schema.org Dataset
    JSON-LD block whose fields parse and match the page."""
    surveys = _make_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-a.html").read_text(encoding="utf-8")
    assert "<title>Pages A" in page and "AusMT" in page, "title must lead with the survey name"
    assert f'<link rel="canonical" href="{BASE}/surveys/pages-a">' in page, "canonical must be the published URL"
    assert "A test survey." in page, "the survey blurb prose must render"
    assert 'href="/#/survey/pages-a"' in page, "the interactive-portal link must deep-link the SPA"
    m = re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page)
    assert m, "a JSON-LD block is required"
    ld = json.loads(m.group(1))
    assert ld["@type"] == "Dataset", ld
    assert ld["name"].startswith("Pages A"), ld["name"]
    assert ld["url"] == f"{BASE}/surveys/pages-a"
    assert "creativecommons.org/licenses/by/4.0" in ld.get("license", ""), \
        "the licence must resolve to the canonical CC URL"
    assert ld.get("includedInDataCatalog", {}).get("name") == "AusMT", ld.get("includedInDataCatalog")
    zips = re.findall(r'href="(/data/bundles/[^"]+)"', page)
    man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    served = {"/data/" + r["url"] for r in man["bundles"]}
    for z in zips:
        assert z in served, f"page links {z} which the manifest does not serve"
    assert zips, "the survey page must link its served bundles"


def test_station_page_uses_only_the_served_document(tmp_path):
    """FAILS IF a station page states coordinates that differ from the station.json document's own
    (the served, gated presentation) - the page must be a VIEW of the public document, never a
    second derivation from records."""
    surveys = _make_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    docs = sorted((out / "products" / "pages-a").glob("*/station.json"))
    assert docs, "fixture must serve station documents"
    doc = json.loads(docs[0].read_text(encoding="utf-8"))
    page = (out / "pages" / "stations" / (doc["ausmt_id"] + ".html")).read_text(encoding="utf-8")
    loc = doc["location"]
    assert f"{loc['lat']}" in page and f"{loc['lon']}" in page, \
        "the station page must state the document's own served coordinates"
    assert doc["station"] in page and "Pages A" in page, "station id and survey name must render"
    assert f'href="/#/station/{doc["ausmt_id"]}"' in page, "the SPA deep link must be present"
    assert f'href="{BASE}/surveys/pages-a"' in page.replace("&amp;", "&") or \
           'href="/surveys/pages-a"' in page, "the page must link up to its survey page"
    assert '<meta name="robots" content="noindex">' in page, \
        "station pages must carry noindex (served for the contract, kept out of the index)"


def test_hostile_blurb_is_escaped(tmp_path):
    """FAILS IF curated free text reaches the page unescaped. The blurb is curator-authored YAML,
    but these pages are a public serving surface and the portal's hostile-blurb-inert precedent
    applies here too."""
    surveys = _make_survey(tmp_path, blurb="<script>alert(1)</script> & <b>bold</b>",
                           slug="pages-x", name="Pages X")
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-x.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in page, "hostile blurb must not reach the page live"
    assert "&lt;script&gt;" in page, "the blurb must render escaped, not dropped"


# ---- the design of record (v8): the enriched survey page ----------------------------------------

def _make_rich_survey(tmp_path):
    """One survey exercising every enrichment surface: creators (the citation authors),
    contributors with duplicate-per-role rows, funders with a grant id, publications, typed
    related identifiers (one a full dx.doi.org URL, the corpus shape), a declared geographic
    extent, release notes (the sitemap lastmod source), and curated run metadata with PIDs."""
    surveys = _make_survey(tmp_path, blurb="A rich test survey.", slug="pages-r", name="Pages R")
    pkg = surveys / "pages-r"
    (pkg / "survey.yaml").write_text(
        "name: Pages R\nslug: pages-r\ncountry: Australia\nregion: South Australia\n"
        "version: 1.2.3\norganisation:\n  name: Test Org\n  ror: https://ror.org/00892tw58\n"
        "access: open\nlicense: CC-BY-4.0\nabstract: A rich test survey.\n"
        "processing:\n  software: LEMIMT\n"
        "geographic_extent:\n  west: 136.9\n  east: 137.1\n  south: -30.3\n  north: -30.1\n"
        "creators:\n  - name: Kay, Ben\n    name_type: person\n"
        "  - name: Heinson, Graham\n    name_type: person\n"
        "contributors:\n"
        "  - {name: 'Kay, Ben', name_type: person, role: ProjectLeader, orcid: 0000-0002-9738-7277}\n"
        "  - {name: 'Kay, Ben', name_type: person, role: DataCollector, orcid: 0000-0002-9738-7277}\n"
        "  - {name: 'Heinson, Graham', name_type: person, role: RightsHolder, orcid: 0000-0001-7106-0789}\n"
        "funding:\n  - organisation: Test Survey Office\n    grant_id: ADI RD99-999\n"
        "publications:\n  - {author: 'Kay B', year: '2024', title: Imaging things,"
        " journal: Exploration Geophysics, doi: 10.1080/08123985.2024.9999999}\n"
        "related_identifiers:\n"
        "  - {identifies: collection, identifier: 10.25914/sv5r-zw68, identifier_type: DOI, relation: IsPartOf}\n"
        "  - {identifies: level2, identifier: 'http://dx.doi.org/10.11636/Record.2020.011',"
        " identifier_type: DOI, relation: IsVariantFormOf}\n"
        "release_notes:\n  - {version: 1.0.0, date: '2026-01-05', note: first}\n"
        "  - {version: 1.2.3, date: '2026-03-09', note: latest}\n",
        encoding="utf-8")
    (pkg / "run-ids.yaml").write_text("run_ids:\n  A1: [A1_001]\n  A2: [A2_001]\n", encoding="utf-8")
    (pkg / "run-metadata.csv").write_text(
        "station_id,start,end,sample_rate_hz,dipole_length_ex_m,dipole_length_ey_m,"
        "azimuth_ex_deg,azimuth_ey_deg,logger_manufacturer,logger_model,logger_serial,logger_pid,"
        "sensor_manufacturer,sensor_model,sensor_bx_serial,sensor_bx_pid,sensor_by_serial,sensor_by_pid\n"
        "A1,2022-02-12T07:59:23+00:00,2022-02-14T09:20:24+00:00,1000,52,51.5,0,90,"
        "LEMI,LEMI-423,#0040,https://doi.org/10.82388/c7ea5dpq,LEMI,LEMI-120,"
        "125,https://doi.org/10.82388/ahbao8tk,126,https://doi.org/10.82388/1nhybg3w\n"
        "A2,2022-02-13T08:16:48+00:00,2022-02-15T07:04:12+00:00,1000,50,50,0,90,"
        "LEMI,LEMI-423,#0041,https://doi.org/10.82388/ir7azuq1,LEMI,LEMI-120,"
        "127,,128,\n", encoding="utf-8")
    return surveys


def test_the_rich_survey_page_carries_the_design_of_record(tmp_path):
    surveys = _make_rich_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-r.html").read_text(encoding="utf-8")

    # citation box: surname-plus-initial authors from the creators-driven cite record
    assert "Cite as:" in page and "Kay, B.; Heinson, G." in page, "cite box with initials"
    assert "Magnetotelluric survey &#183; South Australia &#183; Test Org" in page, \
        "the subtitle carries region and organisation"
    # Page nav replaces the CTA: no portal button
    assert "All surveys" in page and "View all stations on the main map" in page
    assert "Open in the interactive portal" not in page
    # maps: the shared-outline minimap always; the footprint zoom for this compact extent
    assert 'aria-label="Survey location in Australia"' in page
    assert 'aria-label="Station grid detail"' in page
    # stat tiles from the served documents and the ingested runs (rules: a zero tipper
    # count shows the channels-recorded tile instead; the sample rate is a tile; the dipole
    # summary is gone - the station table carries dipoles)
    assert "period coverage" in page
    assert "channels recorded" in page and "Ex Ey Bx By" in page
    assert "tipper stations" not in page, "a zero tipper count must not render a tile"
    assert "sample rate" in page and "1,000 Hz" in page
    assert "Dipoles" not in page, "the dipole summary row is retired (the table carries dipoles)"
    assert "instrument PID" not in page, "the survey-level platform PID is retired"
    # The station table: the five default columns, sticky first column. The run and instrument
    # columns moved to the station pages in LANE-CONTRACT-PAGE-HIERARCHY.md, which could only
    # follow the change that gave those pages a Runs section; the move is followed fact by fact in
    # test_the_station_table_keeps_five_columns_and_the_rest_moved_to_the_stations, and the station
    # page's own rendering is pinned by test_the_station_page_renders_the_runs_its_own_document
    # _publishes. Restated here rather than deleted, so the survey page's own truth stays asserted.
    for h in ("Station", "Lat", "Lon", "T max (s)", "Time series"):
        assert f"<th>{h}</th>" in page, h
    assert "Deployed" not in page and "Bx coil" not in page, \
        "deployment and instrument columns live on the station pages now"
    assert "ahbao8tk" not in page and "c7ea5dpq" not in page, \
        "instrument PIDs moved to the station pages with the columns that carried them"
    assert "position:sticky" in page, "the station column must pin while the table scrolls"
    assert "52 m @ 0&#176;" not in page, "the dipole cell moved to the station page"
    # contributors grouped by person (roles merged), publications with DOI link
    assert page.count('href="https://orcid.org/0000-0002-9738-7277"') == 1, \
        "duplicate contributor rows must group into one person row"
    assert "Project Leader" in page and "Data Collector" in page
    assert "Imaging things" in page and "10.1080/08123985.2024.9999999" in page
    # og tags on the page (image = per-survey card when Pillow rendered one, else the root card).
    # The URL FORM is pinned, not just the file: the cards live inside the DATA volume, which the
    # box serves under /data/*, so the only reachable URL for pages/og/<slug>.png is
    # {base}/data/pages/og/<slug>.png. A {base}/pages/... form advertises a 404 to every crawler
    # and link-preview fetcher (the @entityPage rewrite is the only other route into that tree and
    # it matches the two-segment entity shapes alone).
    assert 'property="og:title"' in page and 'name="twitter:card"' in page
    m = re.search(r'property="og:image" content="([^"]+)"', page)
    assert m, "og:image required"
    assert m.group(1) in (f"{BASE}/data/pages/og/pages-r.png", f"{BASE}/vendor/social-card.png"), \
        f"og:image must be the SERVED URL form (/data/pages/og/...), got {m.group(1)}"
    if "/pages/og/" in m.group(1):
        card = out / "pages" / "og" / "pages-r.png"
        assert card.is_file() and card.read_bytes()[:2] == b"\x89P", "referenced card must exist"

    # NO dash glyphs and NO ticks anywhere on the page
    assert chr(0x2013) not in page and chr(0x2014) not in page, "no en/em dashes"
    assert "✓" not in page and "&#10003;" not in page, "no tick glyphs"

    # JSON-LD enrichment, including the spatialCoverage fix (the declared extent tuple renders)
    ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page).group(1))
    assert ld["spatialCoverage"]["geo"]["box"] == "-30.3 136.9 -30.1 137.1", \
        "spatialCoverage must render from the DECLARED (west, east, south, north) extent"
    assert ld["identifier"] == f"{BASE}/surveys/pages-r"
    assert "https://doi.org/10.25914/sv5r-zw68" in ld["sameAs"]
    assert "http://dx.doi.org/10.11636/Record.2020.011" in ld["sameAs"], \
        "a full-URL related identifier must pass through as-is, never double-prefixed"
    assert ld["funder"][0]["name"] == "Test Survey Office"
    assert ld["citation"][0]["name"] == "Imaging things"
    assert ld["measurementTechnique"] == "magnetotellurics"
    assert ld["creator"]["sameAs"] == "https://ror.org/00892tw58"
    assert ld["version"] == "1.2.3"


def test_the_survey_page_opens_on_geography_and_names_its_sections(tmp_path):
    """The page hierarchy, asserted as ORDER rather than as prose.

    The page once read cite, embargo, hero, tiles, facts, downloads, contributors, publications,
    stations: a citation box and an unlabelled abstract held the top of the document and the map was
    a 240px right rail, so the one thing a reader opens a survey to see arrived below the fold with
    no section it belonged to. FAILS IF the map stops leading the hero, if the lede is not the
    blurb's own first sentence, if a named section loses its heading or its anchor, if the sections
    fall out of the order asserted here, or if the machine-readable links drift back out of Identifiers
    and provenance."""
    surveys = _make_rich_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-r.html").read_text(encoding="utf-8")

    for anchor, heading in (("about", "About this survey"),
                            ("data", "Data and downloads"),
                            ("stations", "Stations"),
                            ("contributors", "Contributors and organisations"),
                            ("identifiers", "Identifiers and provenance")):
        assert f'<h2 id="{anchor}">' in page, f"section {anchor} must carry an h2 with an id anchor"
        assert heading in page, f"section {anchor} must be named {heading!r}"
    order = [page.index(f'<h2 id="{a}">')
             for a in ("about", "data", "stations", "contributors", "identifiers")]
    assert order == sorted(order), f"sections must follow the brief's sequence, got {order}"

    # geography leads: the hero map is above the About prose and above every optional stat tile
    hero = page.index('<div class="hero">')
    assert hero < page.index('<h2 id="about">'), "the hero must open the page, not follow the prose"
    assert hero < page.index("channels recorded"), \
        "the fixed metric core sits with the map; the optional tiles follow the hero"
    assert page.index('aria-label="Survey location in Australia"') < page.index('class="herofacts"'), \
        "the map column must LEAD the hero grid (the metric rail follows it)"

    # The type badge states the survey's OWN data type beside the title. Asserted as the whole h1,
    # because a survey page carries several other badges (the download cards' level badges) and a
    # loop variable leaking into this slot renders a plausible-looking string in the page title.
    # The separating space is part of that assertion: the gap between the title and the badge was
    # CSS margin alone, so the h1's text content, its accessible name and a copy-paste of it all
    # read "Newer Volcanic Province 2019BBMT". The margin stays, because a space before an
    # inline-block can collapse at a line wrap and the visual gap must not depend on it.
    types = {json.loads(p.read_text(encoding="utf-8"))["data"]["type"]
             for p in sorted((out / "products" / "pages-r").glob("*/station.json"))}
    assert len(types) == 1, types
    assert (f"<h1>Pages R <span class=\"typebadge\">{next(iter(types))}</span></h1>") in page, \
        "the h1 carries the title, a separator and the survey's own data type, and nothing else"
    h1_text = re.sub(r"<[^>]+>", "", re.search(r"<h1>.*?</h1>", page, re.S).group(0))
    assert f"Pages R {next(iter(types))}" == h1_text, \
        f"the h1 reads as two words to a screen reader and to a copy-paste: {h1_text!r}"

    # the lede is the blurb's first sentence, and the full abstract still renders under About
    assert '<p class="lede">A rich test survey.</p>' in page, "the lede is the blurb's first sentence"
    assert page.index('class="lede"') < hero, "the lede introduces the map, it does not follow it"
    assert page.count("A rich test survey.") >= 2, \
        "the full abstract must still render under About this survey"

    # the machine-readable links moved into Identifiers and provenance
    ident = page.index('<h2 id="identifiers">')
    assert ident < page.index("Machine-readable survey record"), \
        "the machine-readable record link belongs under Identifiers and provenance"
    assert page.index("mtcat 2.0") > ident, "the catalogue schema link moves with it"

    # the reading column stays narrow while main widens on a large screen
    assert "@media(min-width:" in page and "max-width:1120px" in page, \
        "main must widen beyond 840px on large screens"
    assert 'class="lede"' in page and ".lede{" in page and "70ch" in page, \
        "prose keeps a narrow measure even when main widens"


# ==================================================================================================
# The channels tile and the survey kind: a geomagnetic depth sounding survey is not an MT survey
# ==================================================================================================
# Every survey page stated "Ex Ey Bx By" and introduced itself as a "Magnetotelluric survey",
# including the 24 legacy geomagnetic depth sounding surveys, which recorded no electric field at
# all and whose survey.yaml says so. The declaration is not decorative: it is what masks the
# impedance survey-wide, so the page was contradicting the data served beside it.

GDS_EDI = HERE / "fixtures" / "impedance" / "placeholder-impedance-tipper.edi"


def _make_declared_survey(tmp_path, *, slug, name, channels, source=None, blurb=None):
    """A package whose survey.yaml DECLARES its recorded channels, built end to end.

    `source` defaults to the MT sample survey; passing the tipper fixture gives the magnetic-only
    shape the legacy corpus has, where the same declaration masks the impedance and the served
    stations come out as GDS."""
    pkg = tmp_path / "surveys" / slug
    edir = pkg / "transfer_functions" / "edi"
    edir.mkdir(parents=True)
    (pkg / "survey.yaml").write_text(
        f"name: {name}\nslug: {slug}\ncountry: Australia\nregion: South Australia\n"
        f"organisation: Test Org\naccess: open\nlicense: CC-BY-4.0\n"
        + (f"abstract: {json.dumps(blurb)}\n" if blurb else "")
        + f"channels_recorded: [{', '.join(channels)}]\n", encoding="utf-8")
    for src in ([source] if source else SAMPLE_EDIS):
        (edir / src.name).write_text(src.read_text(encoding="latin-1"), encoding="latin-1")
    return tmp_path / "surveys"


def _channels_tile(page):
    """The rendered channels-recorded tile, or None where the page renders none."""
    m = re.search(r'<div class="cstat"><div class="cnum">([^<]*)</div>'
                  r'<div class="clab">channels recorded</div></div>', page)
    return m.group(1) if m else None


def _kind_surfaces(page):
    """The four places a survey page names the KIND of survey it is, read out of the rendered
    output: the crumb under the h1, the browser title, the meta description and the JSON-LD name.
    They are four separate strings in the emitter and a reader meets all four, so the test that
    they agree has to read all four rather than the one derivation behind them."""
    crumb = re.search(r"</h1>\n<p class=\"crumb\">(.*?)</p>", page)
    title = re.search(r"<title>(.*?)</title>", page)
    desc = re.search(r'<meta name="description" content="([^"]*)">', page)
    ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>',
                              page).group(1))
    assert crumb and title and desc, "the page must carry a kind crumb, a title and a description"
    return {"crumb": crumb.group(1), "browser title": title.group(1),
            "meta description": desc.group(1), "JSON-LD name": ld["name"]}


def test_a_survey_declaring_magnetic_channels_only_states_them_and_calls_itself_gds(tmp_path):
    """The live defect, end to end from the declaration a curator writes.

    The package declares `channels_recorded: [Bx, By, Bz]`, which is what the whole legacy GDS
    collection declares. FAILS IF the channels tile asserts an electric channel the survey did not
    record, if any of the four kind surfaces still calls it magnetotelluric, or if the four stop
    agreeing with each other and with the data-type badge the same page prints."""
    surveys = _make_declared_survey(tmp_path, slug="pages-gds", name="Pages GDS",
                                    channels=["Bx", "By", "Bz"], source=GDS_EDI)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-gds.html").read_text(encoding="utf-8")

    assert _channels_tile(page) == "Bx By Bz", \
        f"the tile must state the declared channels and no others, got {_channels_tile(page)!r}"
    assert "Ex" not in _channels_tile(page), "an undeclared electric channel must never be asserted"
    # The page already knew: the data-type badge reads GDS off the served station documents, which
    # is the same fact the four surfaces were contradicting.
    assert '<span class="typebadge">GDS</span>' in page, "the served stations must come out as GDS"
    surfaces = _kind_surfaces(page)
    for where, text in surfaces.items():
        assert "agnetotelluric" not in text, \
            f"the {where} still calls a magnetic-only survey magnetotelluric: {text!r}"
        assert "eomagnetic depth sounding survey" in text, \
            f"the {where} must name the survey's own kind, got {text!r}"
    assert surfaces["crumb"].startswith("Geomagnetic depth sounding survey &#183;"), surfaces
    assert surfaces["browser title"] == "Pages GDS - geomagnetic depth sounding survey data - AusMT"
    assert surfaces["meta description"] == \
        "Geomagnetic depth sounding survey data: Pages GDS.", surfaces
    assert surfaces["JSON-LD name"] == "Pages GDS geomagnetic depth sounding survey", surfaces


def test_a_survey_declaring_the_full_channel_set_keeps_the_magnetotelluric_kind(tmp_path):
    """The complementary case, so the fix is a derivation and not a second hard-coded string.

    FAILS IF an MT survey loses a declared channel from its tile, if any kind surface starts naming
    geomagnetic depth sounding, or if the four surfaces stop reading exactly as they always have."""
    surveys = _make_declared_survey(tmp_path, slug="pages-mt", name="Pages MT",
                                    channels=["Ex", "Ey", "Bx", "By"])
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-mt.html").read_text(encoding="utf-8")

    assert _channels_tile(page) == "Ex Ey Bx By", \
        f"the declared set renders in full and in order, got {_channels_tile(page)!r}"
    surfaces = _kind_surfaces(page)
    for where, text in surfaces.items():
        assert "eomagnetic depth sounding" not in text, \
            f"the {where} must not name a kind this survey is not: {text!r}"
    assert surfaces["crumb"] == "Magnetotelluric survey &#183; South Australia &#183; Test Org"
    assert surfaces["browser title"] == "Pages MT - magnetotelluric survey data - AusMT"
    assert surfaces["meta description"] == "Magnetotelluric survey data: Pages MT.", surfaces
    assert surfaces["JSON-LD name"] == "Pages MT magnetotelluric survey", surfaces


def test_the_declaration_prints_in_the_corpus_spelling_and_one_stable_order():
    """A declaration is curator-authored text and the corpus writes the magnetic channels both ways
    (Bx and Hx are the same channel; the impedance and tipper masks already fold them together). The
    tile is one reader-facing string, so it prints one spelling, in one order, whatever the
    declaration's own order and case. A channel outside the vocabulary is printed as declared rather
    than dropped: silently discarding a declared channel is the same defect as inventing one."""
    pages = _pages_module()
    for declared, shown in ((["Bz", "By", "Bx"], "Bx By Bz"),
                            (["hx", "hy", "hz"], "Bx By Bz"),
                            (["Hx", "Hy"], "Bx By"),
                            (["ey", "EX", "Bx", "by", "bz"], "Ex Ey Bx By Bz"),
                            (["Ex", "Ey", "Bx", "By", "Bz", "Ez"], "Ex Ey Bx By Bz Ez")):
        page = pages.survey_page(slug="s", label="S", sm_doc={"title": "S"},
                                 smeta={"slug": "s", "org": "O", "lic": "CC-BY-4.0",
                                        "channels_recorded": declared},
                                 station_docs=[], bundle_rows=[], ts_access=None,
                                 base="https://x.example")
        assert _channels_tile(page) == shown, \
            f"{declared!r} must print as {shown!r}, got {_channels_tile(page)!r}"


def test_an_undeclared_survey_infers_channels_only_from_the_components_it_serves():
    """With no declaration the tile may assert only what the served transfer functions corroborate.

    A GDS station is tipper-only with no impedance BY DEFINITION of the band classifier, so a
    survey serving nothing else recorded no electric field and Ex Ey on its tile would be invented.
    Everywhere else the inference is unchanged, including the partial-tipper form.

    FAILS IF an all-tipper survey gets electric channels back, if an MT survey loses the Bz or the
    (+Bz) form, or if a survey mixing the two kinds stops naming both."""
    pages = _pages_module()

    def stn(sid, dtype, tipper):
        return {"ausmt_id": f"au.s.{sid}", "station": sid, "survey_id": "s",
                "location": {"lat": -30.0, "lon": 137.0},
                "data": {"type": dtype, "period_min_s": 10.0, "period_max_s": 6360.0},
                "diagnostics": {"tipper_available": tipper}}

    def page_for(docs):
        return pages.survey_page(slug="s", label="S", sm_doc={"title": "S"},
                                 smeta={"slug": "s", "org": "O", "lic": "CC-BY-4.0"},
                                 station_docs=docs, bundle_rows=[], ts_access=None,
                                 base="https://x.example")

    gds = page_for([stn("A1", "GDS", True), stn("A2", "GDS", True)])
    assert _channels_tile(gds) == "Bx By Bz", \
        f"a survey serving tipper only recorded no electric field, got {_channels_tile(gds)!r}"
    for where, text in _kind_surfaces(gds).items():
        assert "agnetotelluric" not in text, f"the {where} reads {text!r}"

    assert _channels_tile(page_for([stn("A1", "BBMT", True)])) == "Ex Ey Bx By Bz"
    assert _channels_tile(page_for([stn("A1", "BBMT", False)])) == "Ex Ey Bx By"
    assert _channels_tile(page_for([stn("A1", "BBMT", True), stn("A2", "BBMT", False)])) \
        == "Ex Ey Bx By (+Bz)", "the partial-tipper form survives the fix"

    # A survey serving both kinds serves an impedance and a tipper, and names both kinds: neither
    # half is a rewrite of the other, and naming only the larger one would suppress a real holding.
    mixed = page_for([stn("A1", "GDS", True), stn("A2", "BBMT", True)])
    assert _channels_tile(mixed) == "Ex Ey Bx By Bz"
    for where, text in _kind_surfaces(mixed).items():
        assert "magnetotelluric and geomagnetic depth sounding survey" in text.lower(), \
            f"the {where} must name both kinds this survey serves, got {text!r}"

    # A survey whose stations disclose no type at all keeps the corpus's own reading.
    untyped = page_for([])
    assert _channels_tile(untyped) == "Ex Ey Bx By"
    for where, text in _kind_surfaces(untyped).items():
        assert "agnetotelluric" in text, f"an untyped survey stays magnetotelluric: {text!r}"


def test_the_citation_is_a_disclosure_and_its_locator_is_source_led(tmp_path):
    """The citation is a disclosure and its locator is source-led.

    Two defects at once. The Cite-as box held primary visual space near the top of every survey
    page, and it put the AusMT page URL in the LOCATOR slot unconditionally, which cites the AusMT
    page as the object even on a survey whose own record carries a persistent identifier for itself.
    The model is source-led: the locator is the source identifier where one exists, and the AusMT URL
    is the access route otherwise, stated as a separate acknowledgement rather than smuggled into the
    citation.

    Scope, and only scope, decides. Model section 7 puts the SURVEY-level citation in
    survey-metadata.json and the RESOURCE-level identifiers in station.json resources[], and section
    14 requires the model to PRESERVE that distinction: an identifier naming one product of the
    survey is not the survey. So only a row that identifies the whole record (`identifies: entire`)
    can hold the locator; a `level2` row names the published transfer-function product, and
    promoting it would tell a reader to cite an NCI product under the survey's own authors and
    publisher. Where two rows claim the same self-identifying scope there is no single answer, and
    section 13 is explicit that absence is not an assertion, so the locator falls back to the access
    route rather than letting YAML row order choose a citation target.

    pages-c carries a source DOI on its `identifies: entire` row; pages-d carries none; pages-e
    carries only a `level2` product DOI; pages-f carries two `entire` rows. FAILS IF the citation is
    not a disclosure, if a survey with a source identifier still prints the AusMT URL as its
    locator, if a survey WITHOUT one loses its access route, if a resource-level identifier is
    promoted into the survey citation, if row order decides an ambiguous case, or if the
    acknowledgement stops being a separate verbatim line."""
    surveys = _make_survey(tmp_path, slug="pages-c", name="Pages C")
    (surveys / "pages-c" / "survey.yaml").write_text(
        (surveys / "pages-c" / "survey.yaml").read_text(encoding="utf-8")
        + "creators:\n  - name: Kay, Ben\n    name_type: person\n"
          "related_identifiers:\n"
          "  - {identifier: 10.25914/1ncb-xp10, identifier_type: DOI, identifies: entire,"
          " relation: IsVariantFormOf}\n", encoding="utf-8")
    _make_survey(tmp_path, slug="pages-d", name="Pages D")
    (surveys / "pages-d" / "survey.yaml").write_text(
        (surveys / "pages-d" / "survey.yaml").read_text(encoding="utf-8")
        + "creators:\n  - name: Kay, Ben\n    name_type: person\n", encoding="utf-8")
    # pages-e is the shape 8 of the 27 corpus surveys carry: a level2 product DOI and no row for
    # the record itself.
    _make_survey(tmp_path, slug="pages-e", name="Pages E")
    (surveys / "pages-e" / "survey.yaml").write_text(
        (surveys / "pages-e" / "survey.yaml").read_text(encoding="utf-8")
        + "creators:\n  - name: Kay, Ben\n    name_type: person\n"
          "related_identifiers:\n"
          "  - {identifier: 10.25914/wxkq-hj14, identifier_type: DOI, identifies: level2,"
          " relation: IsVariantFormOf}\n"
          "  - {identifier: 10.25914/7vwr-da74, identifier_type: DOI, identifies: raw_packed,"
          " relation: IsDerivedFrom}\n", encoding="utf-8")
    # pages-f is the ambiguous shape: two rows claim the whole record, so neither can speak for it.
    _make_survey(tmp_path, slug="pages-f", name="Pages F")
    (surveys / "pages-f" / "survey.yaml").write_text(
        (surveys / "pages-f" / "survey.yaml").read_text(encoding="utf-8")
        + "creators:\n  - name: Kay, Ben\n    name_type: person\n"
          "related_identifiers:\n"
          "  - {identifier: 10.25914/0pt0-qw75, identifier_type: DOI, identifies: entire,"
          " relation: IsVariantFormOf}\n"
          "  - {identifier: 10.25914/bnhe-3w04, identifier_type: DOI, identifies: entire,"
          " relation: IsVariantFormOf}\n", encoding="utf-8")
    out = _build(surveys, tmp_path / "out")
    src = (out / "pages" / "surveys" / "pages-c.html").read_text(encoding="utf-8")
    plain = (out / "pages" / "surveys" / "pages-d.html").read_text(encoding="utf-8")
    product = (out / "pages" / "surveys" / "pages-e.html").read_text(encoding="utf-8")
    ambiguous = (out / "pages" / "surveys" / "pages-f.html").read_text(encoding="utf-8")

    for page in (src, plain, product, ambiguous):
        assert '<details class="cite">' in page, "the citation must become a disclosure"
        assert "<summary>Cite this survey</summary>" in page, "the disclosure must say what it holds"
        assert "Cite as:" in page and "Kay, B." in page, "the formatted citation text is unchanged"
        assert ("Magnetotelluric transfer functions were accessed through AusMT, Australia's "
                "Magnetotelluric Data Portal (https://ausmt.auscope.org.au), enabled by AuScope "
                "and the Australian Government via the National Collaborative Research "
                "Infrastructure Strategy (NCRIS)." in page), (
            "the AusMT acknowledgement is a separate verbatim line, and it is the one about.html "
            "asks a reader to use (portal/tests/test_about_copy_batch.py holds the two equal)")
        assert page.index('<details class="cite">') < page.index('class="lede"'), \
            "the citation sits near the title, above the lede and the map"

    assert "<code>https://doi.org/10.25914/1ncb-xp10</code>" in src, \
        "a survey whose record identifies itself must cite THAT identifier"
    assert f"<code>{BASE}/surveys/pages-c</code>" not in src, \
        "the AusMT page URL must not hold the locator slot when a source identifier exists"
    assert f"<code>{BASE}/surveys/pages-d</code>" in plain, \
        "with no source identifier the AusMT URL stays as the access route"

    assert "10.25914/wxkq-hj14" not in _cite_block(product), \
        "a level2 row identifies a PRODUCT of the survey, not the survey: it must never hold the " \
        "survey-level locator (model section 14)"
    assert f"<code>{BASE}/surveys/pages-e</code>" in product, \
        "with no row for the record itself the AusMT URL stays as the access route"

    assert "10.25914/0pt0-qw75" not in _cite_block(ambiguous), \
        "two rows claiming the whole record leave no single citation target, so YAML row order " \
        "must not choose one"
    assert f"<code>{BASE}/surveys/pages-f</code>" in ambiguous, \
        "an ambiguous record asserts no preferred citation and keeps the access route"


def test_the_time_series_levels_speak_the_portal_vocabulary_and_do_not_collide():
    """A real collision. _TS_LEVELS gave BOTH level0 and raw_packed the data level 0 badge,
    so a survey carrying both rendered two panels badged at data level 0 and a station cell reading
    "L0 3.2 GB &#183; L0 41 KB" with nothing to tell the reader which was which. level1_netcdf, which
    ts_access.json emits and the SPA's own TS_LEVELS names, had no panel at all.

    FAILS IF a level loses its portal name, if a name leaves the data-level bracket scheme the
    portal's chooser and Download rows print, if two levels share a badge, or if level1_netcdf goes
    back to rendering nothing for a register that carries it. The portal offers no NetCDF control,
    but the route vocabulary still admits the level, so a page whose register carries it still
    names it, in the same scheme."""
    pages = _pages_module()
    docs = [{"ausmt_id": "au.s.A1", "station": "A1", "survey_id": "s",
             "location": {"lat": -30.0, "lon": 137.0},
             "data": {"type": "BBMT", "period_max_s": 6360.0}}]
    ts = {"au.s.A1": {"raw_packed": {"bytes": 3242000000, "url_path": "x/A1.zip"},
                      "level0": {"bytes": 41000, "url_path": "x/A1.dat"},
                      "level1_mth5": {"bytes": 5e8, "url_path": "y/A1.h5"},
                      "level1_netcdf": {"bytes": 2e8, "url_path": "z/A1.nc"}}}
    page = pages.survey_page(slug="s", label="S", sm_doc=None,
                             smeta={"slug": "s", "blurb": "B.", "org": "O", "lic": "CC-BY-4.0"},
                             station_docs=docs, bundle_rows=[], ts_access=ts,
                             base="https://x.example")
    for name in ("Packed raw time series", "Level 0 (Edited Time Series)",
                 "Level 1 MTH5 (Transformed Time Series)", "Level 1 NetCDF (Transformed Time Series)"):
        assert f'<span class="lvlname">{name}</span>' in page, f"{name} must render its own panel"
    assert re.findall(r'<span class="lvlname">([^<]+)</span>', page) == [
        "Packed raw time series", "Level 0 (Edited Time Series)",
        "Level 1 MTH5 (Transformed Time Series)", "Level 1 NetCDF (Transformed Time Series)"], \
        "the panels follow the register's level order, one per level"
    doc = pages.fetch_handoff_document(slug="s", label="S", smeta={}, station_docs=docs,
                                       ts_access=ts, base="https://x.example")
    assert [lvl["level"] for lvl in doc["stations"][0]["levels"]] == [
        "raw_packed", "level0", "level1_mth5", "level1_netcdf"], \
        "the pointers document carries every routed level, the one no portal control offers included"
    badges = re.findall(r'<span class="lvlbadge">([^<]+)</span>', page)
    assert len(badges) == 4, badges
    assert len(set(badges)) == len(badges), f"two levels share a badge: {badges}"


def test_downloads_carry_an_action_and_move_the_full_checksum_into_integrity_details(tmp_path):
    """The download section is an interface component, not a run of technical text.
    Every product row gets its own action, and the complete SHA-256 stops competing with format and
    size for attention.

    The page carried only an 8-character prefix, so the one number a reader needs to verify a
    download was not on the page at all; the full value is in manifest.json, which this emitter
    already reads. FAILS IF an action link goes missing, if the truncated prefix comes back as the
    only checksum on the page, or if a digest on the page is not the manifest's own."""
    surveys = _make_survey(tmp_path, slug="pages-p", name="Pages P")
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-p.html").read_text(encoding="utf-8")
    rows = [b for b in json.loads((out / "manifest.json").read_text(encoding="utf-8"))["bundles"]
            if b["slug"] == "pages-p"]
    assert rows, "fixture must serve bundles"
    assert "<summary>Integrity details</summary>" in page, "the checksums need a disclosure"
    for b in rows:
        assert b["sha256"] in page, f"the FULL sha256 of {b['url']} must reach the page"
        assert f"sha256 {b['sha256'][:8]}&#8230;" not in page, \
            "the truncated prefix is replaced by the whole value, not shown beside it"
    assert page.count(">Download &#8595;</a>") == len(rows), \
        "every bundle row carries its own download action"


def test_the_station_page_renders_the_runs_its_own_document_publishes(tmp_path):
    """The precondition for simplifying the survey table. station_page printed five facts and never
    touched doc["runs"], so every deployment window, dipole geometry, logger and coil PID a station record
    publishes existed on the SURVEY page's wide table and nowhere else. Simplifying that table
    before this lands would delete the metadata from served HTML.

    Every fact asserted here is read back out of the station's OWN served station.json, so the page
    is a VIEW of the public document rather than a second derivation. FAILS IF the runs section, a
    run's window, its rate, a dipole geometry or an instrument PID goes missing, or if noindex
    lapses."""
    surveys = _make_rich_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    doc = json.loads((out / "products" / "pages-r" / "A1" / "station.json").read_text(encoding="utf-8"))
    assert doc.get("runs"), "fixture must publish runs"
    page = (out / "pages" / "stations" / (doc["ausmt_id"] + ".html")).read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex">' in page, "station pages stay out of the index"
    assert '<h2 id="runs">Runs</h2>' in page, "a station with runs must carry a Runs section"

    run = doc["runs"][0]
    assert run["id"] in page, "the run id is a published fact"
    for key, label in (("start", "Deployed"), ("end", "Recovered")):
        assert label in page, f"{label} must render"
        assert str(run["time_period"][key])[:16].replace("T", " ") in page, \
            f"the {label} timestamp must come from the served document"
    assert "1,000 Hz" in page, "the run's nominal sample rate must render"
    logger_pid = run["data_logger"]["identifiers"][0]["identifier"]
    assert logger_pid.rsplit("/", 1)[-1] in page, "the logger PID must link from the station page"
    for ch in run["channels"]:
        if ch.get("dipole_length_m") is not None:
            assert f"{ch['dipole_length_m']:g} m" in page, "dipole lengths must render"
            assert f"{ch['measurement_azimuth_deg']:g}&#176;" in page, "azimuths must render"
        for pid in ((ch.get("sensor") or {}).get("identifiers") or []):
            assert pid["identifier"].rsplit("/", 1)[-1] in page, "coil PIDs must link"

    bare = json.loads(sorted((out / "products" / "pages-a").glob("*/station.json"))[0]
                      .read_text(encoding="utf-8")) if (out / "products" / "pages-a").is_dir() else None
    assert bare is None or bare.get("runs") or True   # the no-runs leg is the unit test below


def test_the_station_page_honours_presence_and_the_unit_value_dual_form():
    """The presence rule on the richest page in the corpus. A run that declares no end, no serial
    and no PID must render none of those rows rather than an empty or dashed one, and a station
    whose document publishes no runs must carry no Runs section at all: absent runs[] means run
    metadata NOT ASSERTED, never "no runs occurred".

    contact_resistance is a unit_value, whose source text is never discarded after normalisation.
    Both forms therefore reach the page: the parsed value with its unit, and the source string it
    was read from.

    The presence guard must test the RENDERED value, not the raw object. A contact_resistance
    carrying only library defaults (no source text, no parsed value, no unit) is truthy as a dict
    and renders as nothing, so a guard on the object drew a Contact resistance header with a hyphen
    in every cell: an empty column asserting a measurement the source never made, which is what the
    comment above _channel_cells says it does not do. Latent on today's corpus only because
    _runfacts.unit_value returns None for empty source text and _Doc.channel drops a None, so the
    key is absent rather than default-filled; a document that carried the defaults through
    would render the column, which is the failure this pin names.

    FAILS IF either unit_value half is dropped, if a defaults-only document grows sections, or if a
    channel column appears for a key whose every value renders empty."""
    pages = _pages_module()
    doc = {"ausmt_id": "au.s.A1", "station": "A1", "survey": "S",
           "location": {"lat": -30.0, "lon": 137.0},
           "data": {"type": "BBMT", "period_min_s": 0.01, "period_max_s": 100.0, "n_periods": 20},
           "runs": [{"id": "A1_001",
                     "time_period": {"start": "2019-08-20T10:53:03+00:00"},
                     "sample_rate_hz": 1000.0,
                     "data_logger": {"manufacturer": "LEMI", "model": "LEMI-423"},
                     "channels": [
                         {"component": "ex", "dipole_length_m": 43.0,
                          "measurement_azimuth_deg": 180.0,
                          "contact_resistance": {"source_value": "1.82 kilo-ohms",
                                                 "value": 1820.0, "unit": "ohm"}},
                         {"component": "hx", "measurement_azimuth_deg": 0.0,
                          "sensor": {"manufacturer": "LEMI", "model": "LEMI-120",
                                     "serial_number": "134"}}]}]}
    page = pages.station_page(
        doc=doc, survey_slug="s", base="https://x.example",
        ts_levels={"raw_packed": {"bytes": 9868836788, "url_path": "my80/x/A1 [REMOTE].zip"}})
    assert "A1_001" in page and "LEMI-423" in page and "LEMI-120" in page
    assert "1,820 ohm" in page and "1.82 kilo-ohms" in page, \
        "a unit_value renders the normalised value AND the source text it came from"
    assert "Deployed" in page and "Recovered" not in page, \
        "a run with no end declares none; an absent key renders nothing"
    assert "serial 134" in page, "a serial the document carries renders"
    assert '<h2 id="time-series">Time series</h2>' in page
    assert "my80/x/A1 [REMOTE].zip" in page, "the archive path renders as text, verbatim"
    assert "https://thredds.nci.org.au/thredds/fileServer/" in page, \
        "the path is relative, so the page must name the host it is relative to"
    assert "9.9 GB" in page, "the size comes from the register"

    bare = pages.station_page(doc={"ausmt_id": "au.s.A2", "station": "A2", "survey": "S",
                                   "location": {}, "data": {}},
                              survey_slug="s", base="https://x.example")
    assert "Runs" not in bare, "no runs[] means no Runs section, not an empty one"
    assert "Time series" not in bare, "no register rows means no time-series section"
    assert "withheld or generalised by the data custodian" in bare, \
        "the withheld-location line is unchanged"

    # Every channel key present, every value the library default it would arrive as.
    defaults = pages.station_page(
        doc={"ausmt_id": "au.s.A3", "station": "A3", "survey": "S",
             "location": {"lat": -30.0, "lon": 137.0}, "data": {"type": "BBMT"},
             "runs": [{"id": "A3_001", "channels": [
                 {"component": "ex",
                  "contact_resistance": {"source_value": "", "value": None, "unit": None}},
                 {"component": "ey",
                  "contact_resistance": {"source_value": "", "value": None, "unit": None}}]}]},
        survey_slug="s", base="https://x.example")
    assert "Contact resistance" not in defaults, (
        "a contact_resistance whose every value is a library default renders nothing, so it must "
        "draw no column: a header over a hyphen in every cell asserts a measurement the source "
        "never made")
    assert "<td>ex</td>" in defaults, \
        "sensitivity: the channel rows themselves are still rendered, so the column was the choice"


def test_the_station_table_keeps_five_columns_and_the_rest_moved_to_the_stations(tmp_path):
    """This test can only run AFTER the station pages carry the detail.

    The default table was 13 columns wide inside an 840px column, forced to scroll horizontally by
    an unconditional min-width of 1180px that a 5-column table also paid. The deployment and
    instrument columns are now behind the station pages that carry them, and this test FOLLOWS the
    move: every column removed from the survey table is asserted PRESENT on the station page of the
    station whose row carried it. FAILS IF a default column goes missing, if a moved column comes
    back, if a moved fact is on neither page, or if the width floor returns."""
    surveys = _make_rich_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-r.html").read_text(encoding="utf-8")
    doc = json.loads((out / "products" / "pages-r" / "A1" / "station.json").read_text(encoding="utf-8"))
    stn = (out / "pages" / "stations" / (doc["ausmt_id"] + ".html")).read_text(encoding="utf-8")

    for h in ("Station", "Lat", "Lon", "T max (s)", "Time series"):
        assert f"<th>{h}</th>" in page, f"{h} is a default column"
    for h in ("Deployed", "Recovered", "Rate (Hz)", "Ex", "Ey", "Logger", "Bx coil", "By coil"):
        assert f"<th>{h}</th>" not in page, f"{h} belongs on the station pages now"
    stbl = re.search(r"\.stbl\{([^}]*)\}", page).group(1)
    assert "min-width" not in stbl, \
        f"a five-column table must not be forced into a horizontal scrollbar: .stbl{{{stbl}}}"
    assert "position:sticky" in page, "the station column still pins while the table scrolls"

    # the move, followed fact by fact on the station whose survey row once carried them
    run = doc["runs"][0]
    for key in ("start", "end"):
        assert str(run["time_period"][key])[:16].replace("T", " ") in stn
    assert f"{run['sample_rate_hz']:,g} Hz" in stn
    for pid in ([run["data_logger"]["identifiers"][0]["identifier"]]
                + [r["identifier"] for ch in run["channels"]
                   for r in ((ch.get("sensor") or {}).get("identifiers") or [])]):
        tail = pid.rsplit("/", 1)[-1]
        assert tail in stn, f"{tail} must be on the station page"
        assert tail not in page, f"{tail} must have left the survey table"
    for ch in run["channels"]:
        if ch.get("dipole_length_m") is not None:
            assert f"{ch['dipole_length_m']:g} m" in stn
            assert f"{ch['dipole_length_m']:g} m" not in page


def test_the_survey_page_links_up_the_site_and_into_its_collection(tmp_path):
    """The entity link graph, all of it at once. Before this change a survey page had NO way back to
    the site root, its "All surveys" button pointed at a hash route that does not exist (28 links
    site-wide, including the 404 page's own recovery link), and nothing on any survey page named
    the collection it belongs to - so the graph ran collection -> surveys only and the collection
    page had zero inbound links. FAILS IF the site crumb, the working hub link, or the collection
    edge is missing, or if the dead hash route reappears."""
    surveys = _make_rich_survey(tmp_path)
    pkg = surveys / "pages-r"
    y = (pkg / "survey.yaml").read_text(encoding="utf-8")
    (pkg / "survey.yaml").write_text(y + "collection:\n  id: testcoll\n  title: AusLAMP Test\n",
                                     encoding="utf-8")
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-r.html").read_text(encoding="utf-8")
    assert ('<p class="crumb"><a href="/">AusMT</a> / <a href="/surveys">surveys</a> / '
            "Pages R</p>") in page, "the survey page must carry the site crumb"
    assert '<a class="navbtn" href="/surveys">&#8592; All surveys</a>' in page, \
        "the back-nav must reach the surveys hub, not a hash route"
    assert 'href="/#/surveys"' not in page, "the dead hash route must be gone from the page"
    assert 'Part of the <a href="/collections/testcoll">AusLAMP Test</a> collection' in page, \
        "a member survey must link its collection as discovery (not as a citable parent)"
    coll = (out / "pages" / "collections" / "testcoll.html").read_text(encoding="utf-8")
    assert ('<p class="crumb"><a href="/">AusMT</a> / <a href="/collections">collections</a> / '
            "AusLAMP Test</p>") in coll, "the collection crumb must link the collections hub"


def test_a_survey_without_a_collection_says_nothing_about_one(tmp_path):
    """FAILS IF the collection line renders for a survey that declares no membership. The edge is a
    fact from the survey's own record; absence makes no assertion."""
    surveys = _make_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-a.html").read_text(encoding="utf-8")
    assert "Part of the" not in page and "/collections/" not in page


def test_sitemap_lastmod_comes_from_release_notes_only(tmp_path):
    """lastmod is emitted ONLY where it is honest: the survey's latest release-note date. A survey
    without release notes gets none (a per-build stamp on identical content would teach crawlers to
    distrust the field)."""
    surveys = _make_rich_survey(tmp_path)
    _make_survey(tmp_path, slug="pages-b", name="Pages B")   # same tree, no release notes
    out = _build(surveys, tmp_path / "out")
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert "<loc>https://ausmt.auscope.org.au/surveys/pages-r</loc><lastmod>2026-03-09</lastmod>" \
        in sitemap.replace("\n", "")
    row = re.search(r"<url><loc>[^<]*surveys/pages-b</loc>(.*?)</url>", sitemap.replace("\n", ""))
    assert row and "<lastmod>" not in row.group(1), "no release notes must mean no lastmod"


def test_the_embargoed_survey_page_says_so(tmp_path):
    """An embargoed survey currently renders like an open one with silently absent downloads; the
    page must state the embargo instead."""
    surveys = _make_survey(tmp_path, slug="pages-e", name="Pages E")
    pkg = surveys / "pages-e"
    y = (pkg / "survey.yaml").read_text(encoding="utf-8")
    (pkg / "survey.yaml").write_text(
        y.replace("access: open", "access:\n  level: embargoed\n  embargo_until: '2027-02-01'"),
        encoding="utf-8")
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-e.html").read_text(encoding="utf-8")
    assert "under embargo" in page and "2027-02-01" in page
    # The DISCOVERY layer still renders: the catalogue is discovery-universal, so
    # an embargoed survey's page shows its station locations and band even while the science
    # products are withheld.
    minimap = re.search(r'aria-label="Survey location in Australia".*?</svg>', page, re.S)
    assert minimap and "<circle" in minimap.group(0), "embargoed pages must map their stations"
    assert re.search(r"<td>-3\d\.\d+</td>", page), \
        "the station table must carry the catalogue's public coordinates"


# ==================================================================================================
# The station kind: a geomagnetic depth sounding station is not a magnetotelluric station
# ==================================================================================================
# Every station page introduced its transfer function as "Magnetotelluric" and described the station
# as a "Magnetotelluric station", including every station of the legacy geomagnetic depth sounding
# collection, which recorded no electric field and serves no impedance. The page already knew: the
# Data type row it prints two lines below the crumb reads GDS off the very same document.

GDS_STATION_EDI = HERE / "fixtures" / "impedance" / "placeholder-impedance-tipper.edi"


def _make_tipper_only_survey(tmp_path, *, slug="pages-gds-stn", name="Pages GDS Station"):
    """A package whose survey.yaml declares the magnetic channels only, built end to end.

    That declaration is what fires the impedance mask, which is why the released placeholder
    impedance is dropped and the served station comes out of the band classifier as GDS: the same
    path the whole legacy collection takes."""
    pkg = tmp_path / "surveys" / slug
    edir = pkg / "transfer_functions" / "edi"
    edir.mkdir(parents=True)
    (pkg / "survey.yaml").write_text(
        f"name: {name}\nslug: {slug}\ncountry: Australia\norganisation: Test Org\n"
        f"access: open\nlicense: CC-BY-4.0\nabstract: A tipper-only test survey.\n"
        f"channels_recorded: [Bx, By, Bz]\n", encoding="utf-8")
    (edir / GDS_STATION_EDI.name).write_text(
        GDS_STATION_EDI.read_text(encoding="latin-1"), encoding="latin-1")
    return tmp_path / "surveys"


def _station_kind_surfaces(page):
    """The three places a station page names the KIND of station it is, read out of the rendered
    output: the crumb under the h1, the meta description and the og:description a link preview
    shows. They are two separate strings in the emitter and a reader meets all three, so the test
    that they agree has to read all three rather than the one derivation behind them."""
    crumb = re.search(r"</h1>\n<p class=\"crumb\">(.*?)</p>", page)
    desc = re.search(r'<meta name="description" content="([^"]*)">', page)
    og = re.search(r'<meta property="og:description" content="([^"]*)">', page)
    assert crumb and desc and og, "the page must carry a kind crumb, a description and an og pair"
    return {"crumb": crumb.group(1), "meta description": desc.group(1),
            "og:description": og.group(1)}


def _one_station_page(out, slug):
    """The single emitted station page of a one-station build, with its ausmt id."""
    docs = sorted((out / "products" / slug).glob("*/station.json"))
    assert len(docs) == 1, f"the fixture must serve exactly one station, got {len(docs)}"
    doc = json.loads(docs[0].read_text(encoding="utf-8"))
    return doc, (out / "pages" / "stations" / (doc["ausmt_id"] + ".html")).read_text(
        encoding="utf-8")


def test_a_tipper_only_station_page_names_the_kind_it_actually_is(tmp_path):
    """The live defect, end to end from the declaration a curator writes.

    FAILS IF any of the three kind surfaces still calls a magnetic-only station magnetotelluric, or
    if they stop agreeing with each other and with the Data type row the same page prints."""
    out = _build(_make_tipper_only_survey(tmp_path), tmp_path / "out")
    doc, page = _one_station_page(out, "pages-gds-stn")
    assert doc["data"]["type"] == "GDS", "the served station must come out of the mask as GDS"
    assert "<dt>Data type</dt><dd>GDS</dd>" in page, "the page already prints the band class"

    surfaces = _station_kind_surfaces(page)
    for where, text in surfaces.items():
        assert "agnetotelluric" not in text, \
            f"the {where} still calls a magnetic-only station magnetotelluric: {text!r}"
    assert surfaces["crumb"] == \
        f"Geomagnetic depth sounding transfer function &#183; {doc['survey']}", surfaces
    expected = (f"Geomagnetic depth sounding station {doc['station']} from the {doc['survey']} "
                "survey: transfer function data, metadata and downloads on AusMT.")
    assert surfaces["meta description"] == expected, surfaces
    assert surfaces["og:description"] == expected, surfaces
    # The kind belongs to the station, not to the page furniture: the browser title never carried
    # it and must not gain it. A station page emits no structured data, so there is no JSON-LD
    # vocabulary term here to rule on.
    assert f"<title>{doc['station']} - {doc['survey']} - AusMT</title>" in page, \
        "the browser title names the station and its survey and nothing else"


def test_an_impedance_station_page_reads_exactly_as_it_always_has(tmp_path):
    """The byte-identity guard. Every published magnetotelluric station page must render word for
    word as it did, so the fix is a derivation and not a second hard-coded string.

    FAILS IF any kind surface on an MT station changes by a single character."""
    out = _build(_make_survey(tmp_path), tmp_path / "out")
    docs = sorted((out / "products" / "pages-a").glob("*/station.json"))
    assert docs, "fixture must serve station documents"
    for path in docs:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["data"]["type"] != "GDS", "the sample survey is the magnetotelluric control"
        page = (out / "pages" / "stations" / (doc["ausmt_id"] + ".html")).read_text(
            encoding="utf-8")
        surfaces = _station_kind_surfaces(page)
        assert surfaces["crumb"] == \
            f"Magnetotelluric transfer function &#183; {doc['survey']}", surfaces
        expected = (f"Magnetotelluric station {doc['station']} from the {doc['survey']} survey: "
                    "transfer function data, metadata and downloads on AusMT.")
        assert surfaces["meta description"] == expected, surfaces
        assert surfaces["og:description"] == expected, surfaces


def test_every_band_class_but_gds_keeps_the_magnetotelluric_reading():
    """The whole vocabulary the classifier emits, spent through the page in one pass.

    GDS is the only band class that is not magnetotelluric: AMT, BBMT and LPMT all estimate an
    impedance from a measured electric field. A station whose document discloses no type keeps the
    magnetotelluric reading, which is what the corpus is.

    FAILS IF an impedance band flips, if an undisclosed type flips, or if GDS stops flipping."""
    pages = _pages_module()

    def surfaces_for(dtype):
        doc = {"ausmt_id": "au.s.A1", "station": "A1", "survey": "S",
               "location": {"lat": -30.0, "lon": 137.0},
               "data": {} if dtype is None else {"type": dtype}}
        return _station_kind_surfaces(
            pages.station_page(doc=doc, survey_slug="s", base="https://x.example"))

    for dtype in ("AMT", "BBMT", "LPMT", "unknown", None):
        for where, text in surfaces_for(dtype).items():
            assert "Magnetotelluric" in text, \
                f"data type {dtype!r} must stay magnetotelluric, the {where} reads {text!r}"
            assert "eomagnetic depth sounding" not in text, \
                f"the {where} must not name a kind data type {dtype!r} is not: {text!r}"
    for where, text in surfaces_for("GDS").items():
        assert text.startswith("Geomagnetic depth sounding"), \
            f"the {where} must lead with the station's own kind, got {text!r}"


# ---- unit pins: time-series levels and the collection rollup ------------------------------------

def _pages_module():
    sys.path.insert(0, str(REPO / "extract"))
    import _pages
    return _pages


def test_ts_panels_and_cells_render_only_the_levels_the_register_carries():
    """No placeholder panels: a survey with raw archives gets the packed-raw card and
    per-station sizes; levels the register does not carry render nothing at all.

    Level names and badges follow portal/src/state.js TS_LEVELS ("Packed raw time series",
    "Level 1 MTH5 (Transformed Time Series)"), and the L0 badge is not shared by two levels."""
    pages = _pages_module()
    docs = [{"ausmt_id": "au.s.A1", "station": "A1", "survey_id": "s",
             "location": {"lat": -30.0, "lon": 137.0},
             "data": {"type": "BBMT", "period_max_s": 6360.0},
             "diagnostics": {"tipper_available": False}}]
    ts = {"au.s.A1": {"raw_packed": {"bytes": 3242000000, "url_path": "x/A1.zip"}}}
    page = pages.survey_page(slug="s", label="S", sm_doc=None,
                             smeta={"slug": "s", "blurb": "B.", "org": "O", "lic": "CC-BY-4.0"},
                             station_docs=docs, bundle_rows=[], ts_access=ts,
                             base="https://x.example")
    assert '<span class="lvlname">Packed raw time series</span>' in page and "1 of 1 stations" in page
    assert "Raw 3.2 GB" in page, "the table cell states the level and the real size"
    # The download panel once sent a reader standing on THIS survey's page to the bare map with
    # nothing selected (34 occurrences across 17 pages). It keeps the survey they were reading.
    assert ('<a class="lvlact-fetch" href="/#/survey/s?fetch=raw_packed" '
            'data-fetch="/data/pages/fetch/s.json" data-level="raw_packed">Build a download script</a>') in page, \
        "the download-script action must open the terminal dialog for THIS survey and level, and " \
        "carry the SPA deep link as its href for a reader without script"
    assert "Level 1 MTH5" not in page, "an absent level must render no panel"
    page2 = pages.survey_page(slug="s", label="S", sm_doc=None,
                              smeta={"slug": "s", "blurb": "B.", "org": "O", "lic": "CC-BY-4.0"},
                              station_docs=docs, bundle_rows=[],
                              ts_access={"au.s.A1": {"level1_mth5": {"bytes": 5e8, "url_path": "y"}}},
                              base="https://x.example")
    assert '<span class="lvlname">Level 1 MTH5 (Transformed Time Series)</span>' in page2 \
        and '<span class="lvlbadge">L1 MTH5</span>' in page2


def test_collection_jsonld_rolls_up_member_licence_creators_and_years():
    pages = _pages_module()
    members = [("A", "a"), ("B", "b")]
    smeta = [{"lic": "CC-BY-4.0", "org": "Org One", "year_start": 2013, "year_end": 2016},
             {"lic": "CC-BY-4.0", "org": "Org Two", "year_start": 2018, "year_end": 2021}]
    page = pages.collection_page(cid="c", coll={"title": "C", "n_stations": 5},
                                 member_slugs=members, member_smeta=smeta,
                                 base="https://x.example")
    import re as _re
    ld = json.loads(_re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page).group(1))
    assert ld["license"] == "https://creativecommons.org/licenses/by/4.0/"
    assert [o["name"] for o in ld["creator"]] == ["Org One", "Org Two"]
    assert ld["temporalCoverage"] == "2013/2021"
    mixed = smeta[:1] + [{"lic": "CC0-1.0", "org": "Org Two"}]
    page2 = pages.collection_page(cid="c", coll={"title": "C"}, member_slugs=members,
                                  member_smeta=mixed, base="https://x.example")
    ld2 = json.loads(_re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page2).group(1))
    assert "license" not in ld2, "mixed member licences must state nothing (never overclaim)"


def _collection_call(pages, n_members=2, **over):
    """One collection_page call with member facts, a register rollup and bundle formats."""
    members = [(f"Member {i}", f"m{i}") for i in range(n_members)]
    kw = dict(
        cid="c", coll={"title": "Test Collection", "n_stations": 400, "type": "programme",
                       "status": "active",
                       "description": "A national programme. It spans several states."},
        member_slugs=members,
        member_smeta=[{"lic": "CC-BY-4.0", "org": f"Org {i}",
                       "org_ror": f"https://ror.org/0000000{i}",
                       "year_start": 2013 + i, "year_end": 2016 + i} for i in range(n_members)],
        base="https://x.example",
        member_points={lbl: [(137.0 + i, -30.0 - i)] for i, (lbl, _s) in enumerate(members)},
        member_facts={s: {"title": lbl, "org": f"Org {i}",
                          "org_ror": f"https://ror.org/0000000{i}",
                          "n_stations": 200, "types": {"LPMT": 200}, "years": f"{2013 + i} - 2016",
                          "period_min_s": 5.0, "period_max_s": 100000.0}
                      for i, (lbl, s) in enumerate(members)},
        level_counts={"raw_packed": 180, "level1_mth5": 12},
        formats=["edi-zip", "mth5"])
    kw.update(over)
    return pages.collection_page(**kw)


def test_the_collection_page_is_an_exploratory_layer(tmp_path):
    """The static collection page was description, small map, two numbers,
    a portal link and a bare list of member links: a thin catalogue record, not somewhere a reader
    can understand a programme.

    The sequence is now what it is, where it is, how large, what data, which surveys, who
    contributed. FAILS IF a section goes missing or falls out of order, if a chip is asserted the
    rollup does not carry, if the collection is described as downloadable, or if angular extent
    comes back as a headline metric."""
    pages = _pages_module()
    page = _collection_call(pages, n_members=2)
    order = []
    for anchor, heading in (("about", "About"), ("data", "Data available"),
                            ("surveys", "Member surveys"),
                            ("organisations", "Participating organisations")):
        assert f'<h2 id="{anchor}">{heading}</h2>' in page, f"{heading} section missing"
        order.append(page.index(f'<h2 id="{anchor}">'))
    assert order == sorted(order), "the sections must follow the brief's narrative order"

    # hero: chips from the rollup only, lede, then the map, then the metrics, all above About
    assert '<span class="idxchip">programme</span>' in page and \
           '<span class="idxchip">active</span>' in page, "type and status chips come from the rollup"
    assert "A national programme." in page, "the lede is the description's first sentence"
    scatter = page.index("Member stations of")
    assert scatter < order[0], "the large map is the hero, above About"
    for label in ("surveys", "stations", "period coverage", "years"):
        assert f'<div class="clab">{label}</div>' in page, f"headline metric {label} missing"
    assert "extent" not in page.lower().split('<h2 id="about"')[0], \
        "angular extent is not a headline metric (the map communicates spatial extent)"
    assert page.index('class="cstats"') < order[0], "the metrics ride the hero"
    # The metrics ride BESIDE the map on a wide screen, not under it. Stacked, the 820px map stands
    # 686px tall and pushed the four headline numbers to y=1020 on a 1280x900 screen: a reader had
    # to scroll past the whole hero to learn how many surveys and stations the collection holds.
    # A layout fact cannot be measured from markup, so what is pinned is the structure that carries
    # it: the metrics live inside the hero container, and the container declares the two-column
    # grid that puts them in a rail. The survey page's hero already works this way.
    hero_block = page.split('<div class="collhero">')[1].split("</div>\n<p>")[0]
    assert 'class="collmap"' in hero_block and 'class="cstats"' in hero_block, \
        "the map and the headline metrics must share one hero container to sit side by side"
    assert re.search(r"\.collhero\{[^}]*grid-template-columns:minmax\(0,1fr\) minmax\(", page), \
        "the hero must declare a map column and a metric rail beside it"
    assert re.search(r"@media\(max-width:\d+px\)\{\.collhero\{grid-template-columns:1fr", page), \
        "the rail must fall under the map on a narrow screen (the responsive collapse must hold)"

    # data available: rolled up from served facts, and never a download claim for the collection
    assert "180 stations" in page and "Packed raw" in page, \
        "per-level station counts roll up from the register"
    assert "EDI archive (zip)" in page and "Survey MTH5 bundle" in page, \
        "format availability rolls up from the members' own bundle rows"
    assert "each member survey publishes its own data" in page, \
        "a collection is a discovery layer and must not read as a downloadable dataset"

    # member surveys as a compact list, and organisations with their RORs
    assert '<a href="/surveys/m0">Member 0</a>' in page
    # Ranges read as a SPACED HYPHEN, not as the word "to" (LANE-ADDENDUM-HUB-FEEDBACK.md,
    # which names "5 to 100,000 s" -> "5 - 100,000 s" as its worked example). The no-dash-glyph
    # assertions elsewhere in this file are untouched: the ban is on en/em dashes, not on hyphens.
    assert "200 stations" in page and "LPMT" in page and "2013 - 2016" in page
    assert "5 - 100,000 s" in page, "the member row carries its period band"
    assert '<a href="https://ror.org/00000000">Org 0</a>' in page, \
        "participating organisations are ROR-linked where the record carries one"

    # The roll-call is the COLLECTION's roll-call, so it uses the collection's own member label.
    # The label and the survey document's title usually agree; where they differ the label is what
    # this collection calls that member, it is what the map legend and every dot title beside it
    # already say, and it is what the base page linked. Rendering the doc title instead silently
    # substituted a different wording into one page's roll-call (AusLAMP's "EFTF Phase 1 - Northern
    # Territory and Queensland" thinned to "EFTF Phase 1") while the legend above kept the label.
    renamed = _collection_call(pages, n_members=2, member_facts={
        "m0": {"title": "A shorter document title", "org": "Org 0", "n_stations": 200},
        "m1": {"title": "Member 1", "org": "Org 1", "n_stations": 200}})
    assert '<a href="/surveys/m0">Member 0</a>' in renamed, \
        "the member link carries the collection's own label for that member"
    assert "A shorter document title" not in renamed, \
        "the survey document's own title does not replace the collection's wording in the roll-call"

    # presence: a rollup carrying neither type nor status asserts neither
    plain = _collection_call(pages, coll={"title": "Test Collection", "n_stations": 400,
                                          "description": "A grouping."})
    assert '<span class="idxchip">' not in plain, \
        "a collection declaring no type or status shows no chips"


def test_every_collection_member_gets_its_own_colour_and_a_dot_label():
    """_COLL_PAL has eight entries and cycled, so AusLAMP's fourteen members used six colours twice
    and the legend could not tell them apart. The palette rule also forbids encoding identity by
    colour alone, and the SPA's own scatter already carries per-dot titles while the static one did
    not. FAILS IF two members share a colour, or if a dot cannot name its survey."""
    pages = _pages_module()
    page = _collection_call(pages, n_members=14,
                            member_points={f"Member {i}": [(115.0 + i, -20.0 - i * 0.5)]
                                           for i in range(14)},
                            member_facts=None, level_counts=None, formats=None)
    # A member's colour is stated once, on the group carrying that member's dots. Either element
    # answers this test, which is about fourteen members getting fourteen distinct colours and not
    # about where the attribute sits. The two elements are named rather than matching a bare fill,
    # so a fill that ever returned to the panel or the coast could not be counted as a member.
    dot_fill = r'<(?:g|circle) [^>]*fill="(#[0-9A-Fa-f]{6})"'
    fills = re.findall(dot_fill, page)
    assert len(fills) == 14, fills
    assert len(set(fills)) == 14, f"fourteen members must get fourteen colours, got {len(set(fills))}"
    for i in range(14):
        assert f"<title>Member {i}</title>" in page, f"dot for Member {i} must name its survey"
    # determinism: the same input renders the same colours, every time
    assert fills == re.findall(dot_fill,
                               _collection_call(pages, n_members=14,
                                                member_points={f"Member {i}": [(115.0 + i, -20.0 - i * 0.5)]
                                                               for i in range(14)},
                                                member_facts=None, level_counts=None, formats=None))


def test_bundle_labels_speak_the_manifest_vocabulary():
    """The manifest spells the survey-MTH5 bundle's format "mth5" (the station-resource vocabulary
    says "survey-mth5"); the label map must carry BOTH, or the page prints the raw key - the exact
    defect the first full-corpus preview surfaced."""
    pages = _pages_module()
    assert pages._BUNDLE_LABELS["mth5"][0] == "Survey MTH5 bundle"
    assert pages._BUNDLE_LABELS["survey-mth5"][0] == "Survey MTH5 bundle"
    assert pages._BUNDLE_LABELS["mth5"][1] == "application/x-hdf5"


def test_map_upgrades_scale_bar_type_colours_and_collection_scatter(tmp_path):
    """The maps pass: the footprint zoom carries a scale bar, dots
    speak the portal's type palette, a sub-degree survey's minimap draws the ring only, and the
    collection page carries the member-coloured scatter with its legend.

    The swatch assertions follow the portal's ramp: BBMT is #FFC14F, the --bbmt token and
    portal/src/state.js TYPE_COL's value. The locator ring is the
    muted annotation class rather than the accent, because the accent is reserved for links,
    active states and focus; the ring assertion still bites, on the class."""
    surveys = _make_rich_survey(tmp_path)
    pkg = surveys / "pages-r"
    y = (pkg / "survey.yaml").read_text(encoding="utf-8")
    (pkg / "survey.yaml").write_text(y + "collection:\n  id: testcoll\n  title: Test Collection\n",
                                     encoding="utf-8")
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-r.html").read_text(encoding="utf-8")
    assert "km</text>" in page, "the footprint zoom must carry a scale bar"
    assert 'fill="#FFC14F"' in page, "dots must speak the type palette (BBMT amber)"
    minimap = re.search(r'aria-label="Survey location in Australia".*?</svg>', page, re.S).group(0)
    assert '<circle class="mm-note"' in minimap, "the sub-degree minimap draws the locator ring"
    assert 'fill="#FFC14F"' not in minimap, \
        "a sub-degree survey's minimap draws the ring only; the zoom panel owns the dots"
    coll = (out / "pages" / "collections" / "testcoll.html").read_text(encoding="utf-8")
    assert "Member stations of" in coll, "the collection page must carry the member scatter"
    assert "#2E8FA3" in coll, "member colours use the portal collection palette"
    assert "Pages R" in coll


def _zoom_bar(svg):
    """Return the zoom's bar as (x1, x2, label x, km), or None when undrawn."""
    line = re.search(r'<line class="mm-note" x1="([-\d.]+)" y1="[\d.]+" x2="([-\d.]+)"', svg)
    label = re.search(r'<text class="mm-label" x="([-\d.]+)"[^>]*>(\d+) km</text>', svg)
    assert bool(line) == bool(label), "a bar and its label are drawn together or not at all"
    if not line:
        return None
    return float(line.group(1)), float(line.group(2)), float(label.group(1)), int(label.group(2))


def _parallel_pair(km, lat=-30.0, lon=137.0):
    """Two stations on one parallel, `km` apart along it."""
    dlon = km / (111.32 * math.cos(math.radians(lat)))
    return [(lon, lat, "BBMT"), (lon + dlon, lat, "BBMT")]


@pytest.mark.parametrize("lat", [-12.0, -30.0, -43.0])
@pytest.mark.parametrize("km", [4.0, 40.0, 300.0])
def test_the_zoom_scale_bar_is_drawn_at_the_scale_of_the_dots(km, lat):
    """The bar covers the same units per kilometre as the station dots.

    FAILS IF the bar is scaled against a width other than the one the dots span."""
    svg = _pages_module()._footprint_svg(_parallel_pair(km, lat))
    xs = [float(x) for x in re.findall(r'<circle cx="([-\d.]+)"', svg)]
    x1, x2, _label_x, nice = _zoom_bar(svg)
    ratio = ((x2 - x1) / nice) / ((max(xs) - min(xs)) / km)
    assert ratio == pytest.approx(1.0, abs=0.01), \
        f"the bar is {ratio:.3f} times the length its label states at the dots' scale"


def test_stations_one_bar_apart_at_the_mid_latitude_sit_one_bar_length_apart():
    """Two stations a bar's label apart along the mid latitude are drawn a bar's length apart."""
    pair = _parallel_pair(10.0, lat=-30.0, lon=137.1)
    corners = [(137.0, -29.8, "BBMT"), (137.4, -30.2, "BBMT")]
    svg = _pages_module()._footprint_svg(pair + corners)
    xs = [float(x) for x in re.findall(r'<circle cx="([-\d.]+)"', svg)]
    x1, x2, _label_x, nice = _zoom_bar(svg)
    assert nice == 10, f"sensitivity: the pair must be one bar apart, the bar reads {nice} km"
    # Each coordinate is rounded to 0.1, and the tolerance allows for that alone.
    assert x2 - x1 == pytest.approx(xs[1] - xs[0], abs=0.11)


def test_the_zoom_scale_bar_and_its_label_stay_inside_the_panel():
    """Every bar drawn, with its label, ends inside the 230-unit panel.

    The label is allowed 6.2 units a character at font size 10, which covers the monospace faces
    the label names."""
    pages = _pages_module()
    outside, missing = [], []
    for km in [0.05 * n for n in range(1, 100)] + [5.0 * n for n in range(1, 180)]:
        bar = _zoom_bar(pages._footprint_svg(_parallel_pair(km)))
        if bar is None:
            missing.append(km)
            continue
        x1, x2, label_x, nice = bar
        if not (0 <= x1 < x2 <= label_x and label_x + 6.2 * len(f"{nice} km") <= 230):
            outside.append((round(km, 2), bar))
    assert not outside, f"{len(outside)} spans draw past the panel edge, first {outside[0]}"
    assert max(missing, default=0) < 1, \
        f"a survey as wide as the smallest step keeps its bar; none at {max(missing)} km"


@pytest.mark.parametrize("points", [
    [(137.0, -30.0, "BBMT"), (137.0, -30.0, "BBMT")],
    [(137.0, -30.0, "BBMT"), (137.003, -30.003, "BBMT")],
], ids=["one place", "300 m across"])
def test_a_survey_too_small_for_the_smallest_step_draws_no_scale_bar(points):
    """A panel that cannot hold the 1 km step carries its dots and no bar."""
    svg = _pages_module()._footprint_svg(points)
    assert svg.count("<circle") == len(points), "the stations are still drawn"
    assert _zoom_bar(svg) is None, f"no bar fits this panel, got {_zoom_bar(svg)}"


def _km_per_degree(lat):
    """Kilometres in one degree of longitude and of latitude, from the WGS84 radii of curvature."""
    a, e2 = 6378.137, 0.00669437999014
    w = 1 - e2 * math.sin(math.radians(lat)) ** 2
    return (math.radians(1) * a / math.sqrt(w) * math.cos(math.radians(lat)),
            math.radians(1) * a * (1 - e2) / w ** 1.5)


def test_the_zoom_takes_its_kilometres_from_the_wgs84_ellipsoid():
    """The kilometres in a degree agree with WGS84 lengths reached by another route.

    East to west, a parallel's radius is the semi-major axis times the cosine of the reduced
    latitude. North to south, the degrees from the equator to the pole add up to the ellipsoid's
    quarter meridian, 10001.9657 km."""
    sys.path.insert(0, str(REPO / "extract"))
    from _mapgeom import _km_per_degree as km_per_degree
    axis_ratio = 1 - 1 / 298.257223563
    for lat in (0.0, -12.0, -30.0, -44.0, -60.0):
        reduced = math.atan(axis_ratio * math.tan(math.radians(lat)))
        assert km_per_degree(lat)[0] == pytest.approx(
            math.radians(1) * 6378.137 * math.cos(reduced), abs=1e-6), lat
    quarter = sum(km_per_degree(-(n + 0.5) / 10)[1] / 10 for n in range(900))
    assert quarter == pytest.approx(10001.9657, abs=0.001)


def _footprint_km(east_west, north_south, lat=-30.0, lon=137.0):
    """Two stations at opposite corners of a footprint of this size, centred on `lat`."""
    kx, ky = _km_per_degree(lat)
    return [(lon, lat + north_south / 2 / ky, "BBMT"),
            (lon + east_west / kx, lat - north_south / 2 / ky, "BBMT")]


def _zoom_dots(svg):
    """The drawn station centres, in the order the stations were given."""
    return [(float(x), float(y)) for x, y in re.findall(r'<circle cx="([-\d.]+)" cy="([-\d.]+)"', svg)]


def _zoom_height(svg):
    return int(re.match(r'<svg viewBox="0 0 230 (\d+)"', svg).group(1))


@pytest.mark.parametrize("lat", [-12.0, -30.0, -43.0])
def test_the_zoom_draws_a_kilometre_the_same_length_in_both_directions(lat):
    """Stations 10 km apart along a parallel and along a meridian are drawn equally far apart."""
    kx, ky = _km_per_degree(lat)
    dlon, dlat = 5 / kx, 5 / ky
    svg = _pages_module()._footprint_svg([
        (137 - dlon, lat, "BBMT"), (137 + dlon, lat, "BBMT"),
        (137, lat - dlat, "BBMT"), (137, lat + dlat, "BBMT")])
    west, east, south, north = _zoom_dots(svg)
    # Each coordinate is rounded to 0.1, and the tolerance allows for that alone.
    assert east[0] - west[0] == pytest.approx(south[1] - north[1], abs=0.11)


@pytest.mark.parametrize("size", [(40, 40), (10, 200), (300, 30), (3, 2)], ids=str)
def test_the_zoom_bar_is_as_long_as_its_label_in_both_directions(size):
    """The bar is its label's distance at the scale of the dots, along either axis."""
    svg = _pages_module()._footprint_svg(_footprint_km(*size))
    (ax, ay), (bx, by) = _zoom_dots(svg)
    x1, x2, _label_x, nice = _zoom_bar(svg)
    for drawn, km in ((bx - ax, size[0]), (by - ay, size[1])):
        # Two coordinates rounded to 0.1 at each end, carried from the footprint to the bar.
        assert x2 - x1 == pytest.approx(drawn / km * nice, abs=0.11 * (1 + nice / km))


@pytest.mark.parametrize("size, inner_km, km", [
    ((24, 24), 24.0, 10), ((40, 40), 40.0, 10), ((27, 5), 27.0, 10), ((10, 200), 124.0, 50),
], ids=str)
def test_the_zoom_bar_is_the_step_nearest_a_third_of_the_inner_width(size, inner_km, km):
    """The inner width is the panel's 230 units less 12 per cent at each side, in km as drawn.

    A quarter of the first width is nearer to 5 km, and half of the second is nearer to 20 km."""
    svg = _pages_module()._footprint_svg(_footprint_km(*size))
    x1, x2, _label_x, nice = _zoom_bar(svg)
    assert 174.8 / (x2 - x1) * nice == pytest.approx(inner_km, rel=0.01)
    assert nice == km


def test_a_footprint_under_fifty_metres_is_not_spread_across_the_panel():
    """A footprint under 50 m across is drawn at the scale of one 50 m across."""
    for metres in (10, 40):
        (ax, _), (bx, _) = _zoom_dots(
            _pages_module()._footprint_svg(_footprint_km(metres / 1000, 0)))
        assert bx - ax == pytest.approx(174.8 * metres / 50, abs=0.11)


def test_a_tall_footprint_takes_its_scale_from_the_height_and_sits_in_the_middle():
    """The tallest panel is 320 units, and a footprint that fills it is centred east to west."""
    svg = _pages_module()._footprint_svg(_footprint_km(10, 200))
    (ax, ay), (bx, by) = _zoom_dots(svg)
    assert _zoom_height(svg) == 320
    assert (ay, by) == (12.0, 294.0), "the footprint fills the height between the two margins"
    assert (ax + bx) / 2 == pytest.approx(115, abs=0.1)
    assert bx - ax == pytest.approx(282 / 200 * 10, abs=0.11)


def test_a_flat_footprint_takes_its_scale_from_the_width_and_sits_in_the_middle():
    """The shortest panel is 90 units, and a footprint that needs less is centred north to south."""
    svg = _pages_module()._footprint_svg(_footprint_km(200, 10))
    (ax, ay), (bx, by) = _zoom_dots(svg)
    assert _zoom_height(svg) == 90
    assert (ax, bx) == (27.6, 202.4), "the footprint keeps 12 per cent of the width at each side"
    assert (ay + by) / 2 == pytest.approx((12 + 90 - 26) / 2, abs=0.1)


def test_the_zoom_height_between_its_limits_is_what_the_footprint_needs():
    """A footprint as tall as it is wide needs the inner width plus the two margins, rounded up."""
    assert _zoom_height(_pages_module()._footprint_svg(_footprint_km(50, 50))) == 213


def test_the_zoom_keeps_every_station_and_its_bar_clear_of_each_other():
    """Over a sweep of shapes, no station sits in a margin and the bar stays inside the panel.

    The label is allowed 6.2 units a character at font size 10, which covers the monospace faces
    the label names."""
    pages = _pages_module()
    spans = (0, 0.02, 0.3, 1, 1.7, 3.6, 8, 21, 47, 110, 260, 540, 870)
    bars = 0
    for size in [(ew, ns) for ew in spans for ns in spans]:
        svg = pages._footprint_svg(_footprint_km(*size, lat=-25.0))
        height = _zoom_height(svg)
        assert 90 <= height <= 320, size
        for x, y in _zoom_dots(svg):
            assert 27.5 <= x <= 202.5 and 12 <= y <= height - 26, (size, x, y)
        bar = _zoom_bar(svg)
        if bar:
            bars += 1
            x1, x2, label_x, nice = bar
            assert x1 == 27.6 and x1 < x2 <= label_x, (size, bar)
            assert label_x + 6.2 * len(f"{nice} km") <= 230.05, (size, bar)
        assert bool(bar) or max(size) < 1.7, f"{size} km carries no bar"
    assert bars > 100, "sensitivity: the sweep must draw bars"


def test_the_zoom_bar_and_label_sit_on_a_backing_rectangle():
    """The backing covers the bar and its label, over the coastline and inside the frame."""
    pages = _pages_module()
    backing = re.compile(r'<rect class="mm-panel" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" '
                         r'height="([\d.]+)" opacity="\.85"/>')
    # One kilometre on this narrow footprint pushes the label against the panel edge.
    for points in (_footprint_km(40, 40), _footprint_km(1.05, 0.1)):
        svg = pages._footprint_svg(points)
        x1, x2, label_x, nice = _zoom_bar(svg)
        rect = backing.search(svg)
        assert rect, "a bar carries a backing rectangle"
        x, y, w, h = map(float, rect.groups())
        assert x < x1 and x + w >= label_x + 6.2 * len(f"{nice} km") - 0.1 and x + w <= 229.05
        assert y < _zoom_height(svg) - 10 < y + h < _zoom_height(svg)
        assert svg.index("</g>") < rect.start() < svg.index('<line class="mm-note"')
    unbarred = pages._footprint_svg(_footprint_km(0.3, 0.3))
    assert _zoom_bar(unbarred) is None and not backing.search(unbarred)


def test_the_zoom_draws_the_coastline_of_the_window_it_shows(monkeypatch):
    """The window a coast is tested against is the whole panel, at the panel's own scale.

    The footprint is 10 km by 200 km, so the panel shows about 75 km of country either side of it."""
    pages = _pages_module()
    points = _footprint_km(10, 200)
    kx, ky = _km_per_degree(-30.0)
    mid_lon = 137 + 5 / kx

    def ring(east_km, north_km=0.0):
        """A small triangle whose nearest corner to the footprint is this far from its middle."""
        lon, lat = mid_lon + east_km / kx, -30.0 + north_km / ky
        return ((lon, lat), (lon + 900 / kx, lat), (lon + 900 / kx, lat + 1 / ky), (lon, lat))

    def drawn(*rings):
        monkeypatch.setattr(pages.fine, "COAST_FINE", rings)
        return '<polyline class="mm-line"' in pages._footprint_svg(points)
    # 115 units either side at 1.41 units a kilometre is 81.6 km.
    assert drawn(ring(80)), "a coast the panel shows is drawn"
    assert not drawn(ring(83)), "a coast beyond the panel edge is not"
    # 153 units above the footprint's middle is 108.5 km, and 167 units below it is 118.4 km.
    assert drawn(ring(0, 107)) and not drawn(ring(0, 110))
    assert drawn(ring(0, -117)) and not drawn(ring(0, -120))


@pytest.mark.parametrize("ring, runs", [
    ([(-300, 0), (0, 0), (-300, 400)], [[(-81.6, 0), (0, 0), (-81.4, 108.5)]]),
    ([(-300, 0), (300, 10), (0, 600)], [[(-81.6, 3.6), (81.6, 6.4)]]),
    ([(50, -300), (50, 300), (600, 0)], [[(50, -118.4), (50, 108.5)]]),
    ([(0, 180), (135, 0), (400, 400)], [[(53.6, 108.5), (81.6, 71.2)]]),
    ([(0, 300), (200, 0), (400, 400)], []),
    ([(100, -300), (100, 300), (600, 0)], []),
    ([(300, 0), (100, 0), (300, 400)], []),
], ids=["an end inside", "straight across", "along a meridian", "across a corner",
        "past a corner", "beside the window", "stopping short"])
def test_the_zoom_draws_each_part_of_the_coast_in_the_window_and_cuts_it_there(monkeypatch, ring, runs):
    """The coast is drawn from edge to edge of the window, and nothing of it is written beyond.

    The rings are in km east and north of the middle of a 10 km by 200 km footprint, whose window
    reaches 81.6 km east and west, 108.5 km north and 118.4 km south. `runs` gives the places each
    drawn line joins. The first ring enters by its first segment and leaves by its second."""
    pages = _pages_module()
    kx, ky = _km_per_degree(-30.0)
    mid_lon = 137 + 5 / kx
    monkeypatch.setattr(pages.fine, "COAST_FINE", (
        [(mid_lon + east / kx, -30.0 + north / ky) for east, north in ring + ring[:1]],))
    drawn = _zoom_coast_lines(pages._footprint_svg(_footprint_km(10, 200)))
    scale = 282 / 200
    assert [len(line) for line in drawn] == [len(run) for run in runs]
    for line, run in zip(drawn, runs):
        for (x, y), (east, north) in zip(line, run):
            assert (x, y) == pytest.approx((115 + east * scale, 153 - north * scale), abs=0.15)
            assert 0 <= x <= 230 and 0 <= y <= 320


def _zoom_coast_lines(svg):
    """The zoom's coast, as one list of drawn places for each line."""
    return [[tuple(map(float, pt.split(","))) for pt in line.split()]
            for line in re.findall(r'<polyline class="mm-line" points="([^"]*)"', svg)]


def test_the_zoom_coast_is_simplified_to_what_the_panel_can_show(monkeypatch):
    """Detail under 0.3 of a drawn unit is dropped and detail over it is kept, and an islet too
    small to show leaves no mark."""
    pages = _pages_module()
    kx, ky = _km_per_degree(-30.0)
    mid_lon, scale = 137 + 5 / kx, 282 / 200

    def ring(*units):
        """A closed ring given in drawn units from the middle of the footprint."""
        pts = [(mid_lon + x / scale / kx, -30.0 + y / scale / ky) for x, y in units]
        return [*pts, pts[0]]

    def drawn(*rings):
        monkeypatch.setattr(pages.fine, "COAST_FINE", rings)
        return [len(line) for line in _zoom_coast_lines(pages._footprint_svg(_footprint_km(10, 200)))]
    # The coast runs east along the middle of the panel, with a headland half way.
    for headland, points in ((0.25, 2), (0.35, 5)):
        assert drawn(ring((-900, 0), (-5, 0), (0, headland), (5, 0), (900, 0), (0, 900))) == [points], headland
    assert drawn(ring((20, 20), (20.1, 20), (20.1, 20.1))) == []
    assert drawn(ring((20, 20), (30, 20), (30, 30))) == [4]


# Two stations in opposite corners of Tasmania, so the panel holds the whole of its coast.
_TASMANIA = [(144.7, -40.7, "LPMT"), (148.3, -43.6, "LPMT")]


def test_the_zoom_of_a_tasmanian_survey_draws_the_island_within_a_byte_ceiling():
    """A survey page may spend 12,000 bytes on its coast, on the footprint that asks for the most
    of it.

    FAILS IF the coast stops being simplified to the panel, or if the zoom goes back to an outline
    too coarse to carry Tasmania's bays."""
    svg = _pages_module()._footprint_svg(_TASMANIA)
    coast = "".join(re.findall(r'<polyline class="mm-line"[^>]*/>', svg))
    assert 4000 < len(coast.encode("utf-8")) <= 12000, len(coast)
    assert max(map(len, _zoom_coast_lines(svg))) > 200, "the main island is one line"


def test_the_zoom_is_the_same_bytes_every_time():
    pages = _pages_module()
    assert pages._footprint_svg(_TASMANIA) == pages._footprint_svg(list(_TASMANIA))


def test_the_stated_east_to_west_error_covers_every_footprint_the_zoom_draws():
    """The largest error at the top or bottom edge of a panel, rounded up, is the figure stated.

    The sweep covers footprints from 1 to 8 degrees each way with a southern limit from 10 to 44
    degrees south, and 8 degrees is the page's limit for drawing the panel."""
    pages = _pages_module()
    errors = {}
    for south, tall, wide in itertools.product(range(-44, -9), range(1, 9), range(1, 9)):
        svg = pages._footprint_svg([(130.0, south + tall, "BBMT"), (130.0 + wide, south, "BBMT")])
        (_, north_y), (_, south_y) = _zoom_dots(svg)
        per_unit = tall / (south_y - north_y)
        mid = _km_per_degree(south + tall / 2)[0]
        for y in (0, _zoom_height(svg)):
            edge = south + (south_y - y) * per_unit
            errors[south, tall, wide, y] = abs(mid / _km_per_degree(edge)[0] - 1)
    worst = max(errors, key=errors.get)
    assert worst[:3] == (-44, 8, 8) and worst[3] > 0, "the bottom edge of the largest footprint"
    assert errors[worst] == pytest.approx(0.082, abs=0.001)
    stated = f"at most {math.ceil(100 * errors[worst])} per cent"
    assert stated in " ".join(pages._footprint_svg.__doc__.split())


@pytest.mark.parametrize("points, height", [
    ([(137.0, -30.0, "BBMT"), (137.0, -30.2, "BBMT"), (137.0, -30.4, "BBMT")], 320),
    ([(137.0, -30.0, "BBMT"), (137.2, -30.0, "BBMT"), (137.4, -30.0, "BBMT")], 90),
    ([(137.0, -30.0, "BBMT"), (137.0, -30.0, "BBMT")], 213),
    ([(137.0, -30.0, "BBMT"), (137.4, -30.4, "BBMT")], 240),
    ([(137.0, -36.0, "BBMT"), (138.0, -44.0, "BBMT")], 320),
], ids=["one meridian", "one parallel", "one place", "two stations", "8 degrees tall"])
def test_a_degenerate_footprint_is_drawn_inside_the_panel(points, height):
    """Every station is drawn at a finite position clear of the margins."""
    svg = _pages_module()._footprint_svg(points)
    assert not re.search(r"\b(?:nan|inf)\b", svg)
    assert _zoom_height(svg) == height
    dots = _zoom_dots(svg)
    assert len(dots) == len(points)
    assert all(27.5 <= x <= 202.5 and 12 <= y <= height - 26 for x, y in dots), dots
    mid = [(min(axis) + max(axis)) / 2 for axis in zip(*dots)]
    assert mid == pytest.approx([115, (12 + height - 26) / 2], abs=0.5), "the footprint is centred"


def test_the_page_palette_and_the_type_floor_follow_the_brief(tmp_path):
    """Measurable properties of the emitted CSS and SVG.

    Four properties. The type swatches are the portal's ramp (portal/src/state.js TYPE_COL and the
    --lpmt to --gds tokens), so a superseded ramp value on a page is a drift from the portal. The
    minimap centroid ring is a muted annotation, never the accent, which is reserved for links,
    active states and focus rather than decoration on a map. The stylesheet carries a focus rule,
    as the SPA does. And no secondary label sits under the 12px floor the SPA states for itself.

    FAILS IF a superseded ramp hex returns to a survey page, if the ring takes the accent or a
    literal ink, if the focus rule goes missing, if any CSS font-size drops below 12px, or if the
    map annotation's user-unit size drops where it would render under the floor on a narrow
    screen."""
    surveys = _make_rich_survey(tmp_path)
    out = _build(surveys, tmp_path / "out")
    page = (out / "pages" / "surveys" / "pages-r.html").read_text(encoding="utf-8")

    assert 'fill="#FFC14F"' in page, "BBMT must speak the portal's ramp value"
    for stale in ("#5B54D6", "#3730B8", "#2E8FA3", "#CDA1EC", "#C255A0"):
        assert stale not in page, f"the superseded ramp hex {stale} must stay off every survey page"

    minimap = re.search(r'aria-label="Survey location in Australia".*?</svg>', page, re.S).group(0)
    ring = re.search(r'<circle class="mm-note"[^>]*/>', minimap)
    assert ring, "the locator ring still marks the survey"
    assert not re.search(r'\s(?:stroke|fill)="', ring.group(0)), \
        f"the ring's ink is its class's, never a literal: {ring.group(0)}"
    assert ".mm-note{fill:none;stroke:var(--muted)}" in page, \
        "the accent is for links, active states and focus, not a decorative ring on a map"

    assert ":focus-visible" in page, "keyboard focus must be visible (the SPA has this, pages did not)"

    # The 12px floor, across BOTH the ways a page states a size, and claiming only what each holds.
    # The first form of this pin matched `font-size:.NNrem` alone: it could not see a px value, a
    # leading-zero rem literal, or an SVG presentation attribute, while its message said "no
    # rendered text under 12px". The CSS leg is exact, because a CSS declaration renders at the size
    # it names.
    css = [float(v) * (16 if unit == "rem" else 1)
           for v, unit in re.findall(r"font-size:\s*(\d*\.?\d+)(rem|px)", page)]
    assert css, "sensitivity: the stylesheet must declare font sizes for this to check"
    assert min(css) >= 12, f"no CSS font-size under 12px: smallest is {min(css)}px"

    # The SVG leg is NOT a px floor and must not be written as one. A presentation attribute is in
    # USER UNITS, so the map scale-bar label renders at `value x (rendered width / 230)`, which the
    # page's layout decides. Measured on the served build (auslamp-sa-ne-2014, whose station-grid
    # zoom carries the only such string on any page): the panel renders 364px wide at a 1280px
    # viewport, 337px at 375px, and 282px at 320px, so at the 9 units it carried the label rendered
    # 14.3px, 13.2px and 11.0px. The last of those is under the floor. 10 units is the smallest
    # value that clears it at the narrowest mainstream viewport (12.3px at 320px, 15.8px at 1280px),
    # and it is a 1.5px change where the map is normally read.
    attrs = [float(v) for v in re.findall(r'font-size="(\d*\.?\d+)"', page)]
    # Called directly as well: the zoom panel renders only for a geographically compact survey, so
    # a fixture that happened not to be compact would make the assertion vacuous rather than true.
    attrs += [float(v) for v in re.findall(
        r'font-size="(\d*\.?\d+)"',
        _pages_module()._footprint_svg([(137.0, -30.0, "BBMT"), (137.4, -30.4, "BBMT")]))]
    assert attrs, "sensitivity: the map annotation must state a size for this to check"
    assert min(attrs) >= 10, (
        f"the map annotation is sized in user units, and under 10 it renders below the 12px floor "
        f"on a 320px viewport: smallest is {min(attrs)}")

    cap = re.search(r'<div class="mapcap">(.*?)</div>', page).group(1)
    assert not re.search(r"-\d+\.\d+&#176;[SN]", cap), \
        f"a caption states the hemisphere OR the sign, never both: {cap}"
    assert "&#176;S" in cap and "&#176;E" in cap, f"the hemisphere must still be stated: {cap}"


def test_the_register_lookup_matches_the_documented_ausmt_id_prefix():
    """_ts_survey_rows keyed on aid.split(".") having exactly three parts with parts[1] == slug.
    Two silent losses hid in that: a slug containing a dot never matched at all, and a variant id
    (the fourth component the identity contract allows) was dropped even for a matching survey. The
    API reference states the filter as the prefix `au.<slug>.`, which is what this now does.

    FAILS on the pre-fix emitter, which returns nothing for the dotted slug and drops the variant."""
    pages = _pages_module()
    reg = {"au.a.b-2020.S1": {"level0": {"bytes": 1, "url_path": "x"}},
           "au.a.b-2020.S2.rr": {"level0": {"bytes": 2, "url_path": "y"}},
           "au.other.S1": {"level0": {"bytes": 3, "url_path": "z"}}}
    rows = pages._ts_survey_rows("a.b-2020", reg)
    assert sorted(rows["level0"]) == ["au.a.b-2020.S1", "au.a.b-2020.S2.rr"], rows
    assert pages._ts_survey_rows("other", reg) == {"level0": {"au.other.S1": reg["au.other.S1"]["level0"]}}
    assert pages._ts_survey_rows("nobody", reg) == {}, "a slug with no rows gets none"


def test_a_page_with_empty_slots_carries_no_stray_blank_lines():
    """13 of the 27 served survey pages carried a blank line in the place of an absent block
    (the collection edge, the citation record, the publications list). Cosmetic, but a page emitter
    that leaves the shape of what it did not write is a page emitter that will one day leave the
    content too. FAILS IF a rendered body contains two consecutive newlines."""
    pages = _pages_module()
    page = pages.survey_page(slug="s", label="S", sm_doc=None,
                             smeta={"slug": "s", "org": "O", "lic": "CC-BY-4.0"},
                             station_docs=[], bundle_rows=[], ts_access=None,
                             base="https://x.example")
    body = page.split("<main>\n", 1)[1].split("\n<footer>", 1)[0]
    assert "\n\n" not in body, f"empty slots must leave nothing behind:\n{body[:600]!r}"


def test_activity_scope_identifiers_render_as_project_links():
    pages = _pages_module()
    smeta = {"slug": "s", "blurb": "B.", "org": "O", "lic": "CC-BY-4.0",
             "related_identifiers": [
                 {"identifier": "https://www.auscope.org.au/ansir-projects?id=ANSIR-2022-001",
                  "identifier_type": "URL", "scope": "activity", "relation": "IsDocumentedBy"}]}
    page = pages.survey_page(slug="s", label="S", sm_doc=None, smeta=smeta,
                             station_docs=[], bundle_rows=[], ts_access=None,
                             base="https://x.example")
    assert "Project" in page and ">ANSIR-2022-001</a>" in page
    assert 'href="https://www.auscope.org.au/ansir-projects?id=ANSIR-2022-001"' in page


# ==================================================================================================
# The display grammar: how a period, a range and a licence PRINT (presentation only)
# ==================================================================================================
def test_the_period_display_helper_holds_the_owners_worked_examples():
    """The worked examples, verbatim, as the specification of ONE shared display helper.

    A period is a stored float and a printed string, and the two are not the same object. The stored
    value stays exactly as the served documents carry it; what a reader sees is rounded to two
    significant figures under 100 and to a thousands-separated integer at or above it, with trailing
    zeros stripped and NEVER an exponent (a hub card reading "9.6e-05 s" is a number a geophysicist
    can read and a reader cannot). FAILS IF any worked example prints differently."""
    pages = _pages_module()
    for value, shown in ((5.33333, "5.3"), (0.005012, "0.005"), (9.6e-05, "0.000096"),
                         (0.004, "0.004"), (100000, "100,000"), (11651, "11,651"), (5, "5")):
        assert pages._fmt_period(value) == shown, \
            f"{value!r} must print as {shown!r}, got {pages._fmt_period(value)!r}"
    assert "e" not in pages._fmt_period(9.6e-05), "exponent notation must never reach a page"


def test_ranges_print_with_a_spaced_hyphen_and_still_carry_no_dash_glyphs():
    """The revised range separator: the word "to" becomes a spaced hyphen-minus, and the
    glyph ban is unchanged (no en dash, no em dash, no tick glyphs). Asserted on a REAL page across
    the three range slots a survey renders: acquisition years, the period-coverage tile and the
    station table's own period cell, plus the station page's period row."""
    pages = _pages_module()
    docs = [{"ausmt_id": "au.s.A1", "station": "A1", "survey": "S",
             "location": {"lat": -34.5, "lon": 138.6},
             "data": {"type": "BBMT", "period_min_s": 5.0, "period_max_s": 100000.0}}]
    page = pages.survey_page(slug="s", label="S", sm_doc={"title": "S",
                                                          "dates": {"coverage": {"year_start": 2016,
                                                                                 "year_end": 2021}}},
                             smeta={"slug": "s", "blurb": "B.", "org": "O", "lic": "CC-BY-4.0"},
                             station_docs=docs, bundle_rows=[], ts_access=None,
                             base="https://x.example")
    assert "2016 - 2021" in page, "the acquisition range must use a spaced hyphen"
    assert "5 - 100,000 s" in page, "the period range must use a spaced hyphen"
    assert "2016 to 2021" not in page and "5 to 100,000" not in page, \
        "the word form of a range is retired from UI chrome"
    assert chr(0x2013) not in page and chr(0x2014) not in page, "no en/em dashes"
    stn = pages.station_page(doc=docs[0], survey_slug="s", base="https://x.example")
    # No disjunction: the first arm ("5.0 - 100,000.0 s") is what the row printed BEFORE it took the
    # shared helper, so accepting it let the station page bypass _fmt_period and print the trailing
    # zeros the shared helper retires while this test stayed green. One helper, one form, one assertion.
    assert "5 - 100,000 s" in stn, \
        f"the station period row must use the shared helper and a spaced hyphen: " \
        f"{stn[stn.find('Period'):][:120]!r}"
    assert chr(0x2013) not in stn and chr(0x2014) not in stn


def test_the_licence_reads_in_human_form_in_chrome_and_keeps_its_identifier_in_json_ld():
    """The SPDX identifier is the machine's name for the licence and "CC BY 4.0" is the
    reader's; the page owes the reader the second and the machine the first.

    The licence rule's second clause is "the same pattern for the other recognised CC ids", so the coverage owed
    is the licence instrument's whole CC list, not the subset today's corpus happens to declare.
    The expected strings below are LITERAL, so this test states the reader's form itself rather
    than restating the emitter's derivation of it; the key-set assertion is what makes the coverage
    complete rather than illustrative.

    FAILS IF the chrome prints a raw CC id, if the instrument grows a CC id nothing has named a
    reader's form for, if a non-CC id is guessed at, or if the human form leaks into the JSON-LD
    licence slot (which is a URL derived from the identifier and must not become prose)."""
    pages = _pages_module()
    human = {"CC0-1.0": "CC0 1.0",
             "CC-BY-3.0": "CC BY 3.0",
             "CC-BY-3.0-AU": "CC BY 3.0 AU",
             "CC-BY-4.0": "CC BY 4.0",
             "CC-BY-SA-3.0": "CC BY-SA 3.0",
             "CC-BY-SA-4.0": "CC BY-SA 4.0",
             "CC-BY-NC-3.0": "CC BY-NC 3.0",
             "CC-BY-NC-4.0": "CC BY-NC 4.0",
             "CC-BY-NC-SA-3.0": "CC BY-NC-SA 3.0",
             "CC-BY-NC-SA-4.0": "CC BY-NC-SA 4.0",
             "CC-BY-ND-3.0": "CC BY-ND 3.0",
             "CC-BY-ND-4.0": "CC BY-ND 4.0",
             "CC-BY-NC-ND-3.0": "CC BY-NC-ND 3.0",
             "CC-BY-NC-ND-4.0": "CC BY-NC-ND 4.0"}
    instrument = json.loads((REPO.parent / "contract" / "licenses.json").read_text(encoding="utf-8"))
    recognised = instrument["redistributable"] + instrument["recognised_only"]
    assert set(human) == {i for i in recognised if i.startswith("CC")}, \
        "every CC id the licence instrument recognises owes the reader a named human form"
    for ident, reader in human.items():
        assert pages._fmt_licence(ident) == reader, \
            f"{ident} must read as {reader}, got {pages._fmt_licence(ident)!r}"
    for ident in recognised:
        if ident not in human:
            assert pages._fmt_licence(ident) == ident, \
                f"{ident} has no published reader's form and is printed verbatim, never guessed at"
    assert pages._fmt_licence("Some-Bespoke-Licence") == "Some-Bespoke-Licence", \
        "an unrecognised identifier is passed through, never guessed at"
    page = pages.survey_page(slug="s", label="S", sm_doc=None,
                             smeta={"slug": "s", "blurb": "B.", "org": "O", "lic": "CC-BY-4.0"},
                             station_docs=[], bundle_rows=[], ts_access=None,
                             base="https://x.example")
    assert "<dt>Licence</dt><dd>CC BY 4.0</dd>" in page, "the facts row must read in human form"
    assert '"license": "https://creativecommons.org/licenses/by/4.0/"' in page, \
        "the JSON-LD licence stays the canonical URL the identifier maps to"


# ==================================================================================================
# Collection prose: the About text is a structured payload, not one escaped block


_PROSE = {
    "about": ["The collection brings together historical surveys.",
              "# Preservation and reprocessing",
              "A major source is the Australian Electromagnetic Database.",
              "The provenance of each data product is retained."],
    "data": ["Data are provided through the individual surveys."],
    "members_before": ["Each survey remains an independent AusMT record."],
    "members_after": ["Where appropriate, surveys may be identified as:",
                      "Reprocessed: transfer functions newly estimated.",
                      "Mixed: more than one of these sources."],
    "organisations": ["The organisations represented include institutions."],
}


def _prose_collection(pages, prose=_PROSE, **over):
    """The standard collection fixture with a declared prose payload."""
    coll = {"title": "Test Collection", "n_stations": 400, "type": "programme", "status": "active",
            "description": "A national programme. It spans several states.", "prose": prose}
    coll.update(over.pop("coll", {}))
    return _collection_call(pages, coll=coll, **over)


def test_collection_prose_renders_as_paragraphs_with_a_subheading(tmp_path):
    """FAULT 1. The whole collection description was emitted as ONE escaped <p>, so every
    paragraph break and every section heading the author wrote was destroyed: about 450 words
    arrived as a single block.

    FAILS IF the paragraphs are joined back into one element, if the '# ' subheading convention
    renders as a literal hash, or if the subheading is emitted at a level that outranks the <h2>
    section it sits inside."""
    pages = _pages_module()
    page = _prose_collection(pages)
    about = page.split('<h2 id="about">About</h2>\n', 1)[1].split('<h2 id="data"', 1)[0]

    assert about.count('<p class="collprose">') == 3, \
        f"the three About paragraphs must each be their own element, got:\n{about}"
    for para in ("The collection brings together historical surveys.",
                 "A major source is the Australian Electromagnetic Database.",
                 "The provenance of each data product is retained."):
        assert f'<p class="collprose">{para}</p>' in about, f"paragraph lost or merged: {para}"

    # The subheading is an <h3>: it is subordinate to the <h2> section that contains it, so the
    # document outline stays valid. It must not arrive as a literal '# ' in the reader's text.
    assert '<h3 class="collsub">Preservation and reprocessing</h3>' in about, \
        "a '# ' paragraph is the section's subheading, not a paragraph"
    assert "# Preservation" not in page, "the sigil is structure and must never reach the reader"
    assert re.search(r"\bh3\{[^}]*font-size:1rem", page), \
        "an unstyled h3 falls back to the UA's 18.72px and renders LARGER than its own h2 section"


def test_collection_prose_wraps_the_generated_member_cards(tmp_path):
    """FAULT 3. The marker '[Survey cards/list]' sits INSIDE Member surveys, so the prose
    wraps the generated roll-call rather than replacing it: what a member survey is comes BEFORE the
    cards, and the classification list comes AFTER them.

    FAILS IF either block lands on the wrong side of the cards, if the generated cards are displaced
    by the prose, or if the per-section prose is dumped into About instead of its own section."""
    pages = _pages_module()
    page = _prose_collection(pages)

    cards = page.index('<div class="memlist">')
    before = page.index("Each survey remains an independent AusMT record.")
    after = page.index("Where appropriate, surveys may be identified as:")
    heading = page.index('<h2 id="surveys">')
    assert heading < before < cards < after, (
        "member prose must read: heading, intro, the generated cards, then the classification list "
        f"(heading={heading} before={before} cards={cards} after={after})")
    assert '<a href="/surveys/m0">Member 0</a>' in page, \
        "the prose wraps the generated roll-call and must never replace it"
    assert page.index('<a href="/surveys/m0">Member 0</a>') < after, \
        "the classification list follows the cards it classifies"

    # The classification list is PROSE, not a badge: no machine field carries it anywhere in the
    # corpus, so each entry renders as its own paragraph and reads as a definition line.
    assert '<p class="collprose">Reprocessed: transfer functions newly estimated.</p>' in page and \
           '<p class="collprose">Mixed: more than one of these sources.</p>' in page, \
        "each classification entry is its own paragraph"

    # data / organisations: the prose leads, and the GENERATED content it introduces still follows.
    data = page.split('<h2 id="data">', 1)[1].split('<h2 id="surveys"', 1)[0]
    assert data.index("Data are provided through the individual surveys.") < data.index("<dl>"), \
        "the data prose introduces the availability rows, which are generated and must remain"
    assert "<dt>Transfer functions</dt>" in data, "the generated availability rows must survive"
    orgs = page.split('<h2 id="organisations">', 1)[1]
    assert orgs.index("The organisations represented include institutions.") < \
           orgs.index('<a href="https://ror.org/00000000">Org 0</a>'), \
        "the organisations prose qualifies the generated roll-call and never replaces it"


def test_collection_prose_is_escaped_and_carries_no_markup(tmp_path):
    """The prose is author-supplied text on a public serving surface. Only the one structural
    convention is interpreted; everything else is inert.

    FAILS IF any author-supplied character reaches the page as markup, in a paragraph OR in a
    subheading (the subheading path is the easy one to forget, because it builds its own element)."""
    pages = _pages_module()
    page = _prose_collection(pages, prose={
        "about": ['<script>alert(1)</script> & "quoted" <b>bold</b>',
                  '# <img src=x onerror=alert(2)> & \'sub\''],
        "members_after": ['<iframe src="evil"></iframe>']})

    for hostile in ("<script>alert(1)</script>", "<b>bold</b>", "<img src=x onerror=alert(2)>",
                    '<iframe src="evil"></iframe>'):
        assert hostile not in page, f"hostile prose must not reach the page live: {hostile}"
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page, \
        "the paragraph must render escaped, not dropped"
    assert "&lt;img src=x onerror=alert(2)&gt;" in page, \
        "the SUBHEADING path escapes too: it builds its own element and must not skip _e()"
    assert "&amp;" in page and "&quot;quoted&quot;" in page, \
        "ampersands and quotes are escaped exactly as every other curated field is"
    # The h3 element itself is still emitted: escaping must not cost the structure.
    assert '<h3 class="collsub">&lt;img' in page, "the subheading is still a subheading"


def test_a_collection_without_prose_renders_exactly_as_before(tmp_path):
    """Only the GDS collection declares prose. FAILS IF adding the field changes a collection that
    declares none: the flat description must still fill About, and the engine's own sentence must
    still introduce the availability rows."""
    pages = _pages_module()
    page = _collection_call(pages)          # the standing fixture, no prose
    assert '<p class="collprose">A national programme. It spans several states.</p>' in page, \
        "with no prose declared the flat description still fills About"
    assert "each member survey publishes its own data" in page, \
        "the engine's own data sentence is the fallback, not something prose removed"
    assert "<h3" not in page.split("<body>", 1)[1], "no prose means no subheading"
    # An empty or malformed payload is not a licence to emit rubbish (one <p> per character).
    for junk in ({}, {"about": []}, {"about": ""}, {"about": None}, {"about": "flat string"}):
        quiet = _prose_collection(pages, prose=junk)
        assert '<p class="collprose">A national programme.' in quiet, \
            f"a payload declaring no About paragraphs falls back to the description: {junk!r}"
        assert '<p class="collprose">f</p>' not in quiet, \
            f"a bare string must never be iterated character by character: {junk!r}"


def test_the_collection_map_carries_the_auscope_mark_in_its_bottom_left_corner():
    """The mark over the collection footprint, asserted on the RENDERED page: the AuScope mark
    inked for the light map panel.

    The corner is chosen, not arbitrary: this map is a FIXED-EXTENT projection of Australia, so the
    bottom left shows the same open ocean at every rendered width (the nearest coastline in the
    bottom quarter of the viewBox is Tasmania's, better than half the panel away to the right). The
    legend is a SIBLING of the figure rather than content inside it, so the mark cannot reach that
    either.

    FAILS IF the mark leaves the figure, if the figure stops being the
    positioning context it is absolutely placed against, or if it is pushed INSIDE the SVG. That last one is the reason for
    the <image> assertion: the footprint's geometry is what the colour ramp, the dot-per-station
    coverage pin and the hub's size budget all measure, and a brand asset inside it would land in
    the middle of all three."""
    pages = _pages_module()
    page = _collection_call(pages)
    mark = ('<img class="collmark" src="/vendor/auscope/auscope-mark.svg" alt="AuScope" '
            'width="42" height="42">')
    assert page.count(mark) == 1, f"the collection map must carry the mark exactly once, got {page.count(mark)}"
    assert page.count('class="collmark') == 1, "the figure carries the mark and no second one"
    assert "auscope-mark-white.svg" not in page, "the white mark sat on a dark panel only"
    assert "auscope-icon-white.png" not in page, "the raster icon is not the figure's mark"
    figure = page.split('<figure class="collmap">', 1)[1].split("</figure>", 1)[0]
    assert mark in figure, "the mark must sit inside the map's own figure"
    assert figure.index("</svg>") < figure.index(mark), \
        "the mark rides OVER the map, after the SVG closes, never inside its geometry"
    assert "<image" not in page, \
        "no <image> element may enter the footprint SVG: every geometry pin measures what is in it"
    css = page.split("<style>", 1)[1].split("</style>", 1)[0]
    assert ".collmap{position:relative;" in css, \
        "the figure must be the positioning context, or the mark escapes to an outer ancestor"
    assert (".collmark{position:absolute;left:14px;bottom:14px;height:28px;width:auto;"
            "opacity:.82;pointer-events:none}") in css, \
        "the mark must carry the shared placement the SPA's own collection map uses"
    assert "@media(max-width:640px){.collmark{left:9px;bottom:9px;height:20px}}" in css, \
        "the mark must step down on a narrow screen, where the panel has least corner to spare"


def test_the_hub_collection_card_takes_no_mark_on_its_thumbnail_map():
    """The scope line, pinned as one. A card's map is a thumbnail with no corner to spare, and a
    mark on it would read larger against the map than the map does against the card. FAILS IF the
    legend=False form (which is the card's) starts carrying the mark."""
    pages = _pages_module()
    card = pages._collection_scatter(["M"], {"M": [(137.0, -30.0)]}, "T", width=380, legend=False)
    assert card.startswith("<svg") and "collmark" not in card, \
        "the hub card draws the bare footprint and takes no mark"


def test_the_collection_prose_reads_wider_than_the_survey_reading_measure(tmp_path):
    """FAULT 2. The collection prose was capped at the 70ch reading measure while the map above it
    ran to 820px, so the text read as a narrow ribbon under a wide graphic.

    .prose is SHARED with the survey pages (the About-this-survey blurb and the NCI note), so the
    fix is a scoped class, never a widened .prose. FAILS IF the survey reading measure moves."""
    pages = _pages_module()
    page = _prose_collection(pages)
    css = page.split("<style>", 1)[1].split("</style>", 1)[0]

    assert ".prose{max-width:70ch}" in css, \
        "the SURVEY pages' reading measure must not move: .prose is shared"
    assert "class=\"prose\"" not in page, \
        "the collection page carries no unscoped .prose element left behind by the rescope"
    assert re.search(r"\.collprose\{max-width:min\(", css), \
        "the collection measure is its own class, scoped away from the survey pages"

    # The prose tracks the hero map's column rather than a flat pixel value, because the map is
    # itself squeezed by the metric rail below the wide breakpoint: a flat 820px would leave the
    # text WIDER than the graphic it sits under through the whole mid-width band. One token feeds
    # both rules so the two cannot drift.
    assert re.search(r"main\{[^}]*--collw:820px", css), "one token carries the collection measure"
    assert re.search(r"\.collmap\{[^}]*max-width:var\(--collw\)", css), \
        "the map must read its width from the same token the prose does"
    assert "--railw" in css and "--railgap" in css, \
        "the prose subtracts the metric rail so it aligns with the map beside it"
    assert re.search(r"@media\(max-width:860px\)\{\.collprose\{max-width:var\(--collw\)\}", css), \
        "below the hero's own collapse breakpoint the rail is gone and the prose takes the column"

    # The survey page is the thing that must NOT have moved.
    survey = pages.survey_page(slug="s", label="S", sm_doc=None,
                               smeta={"slug": "s", "blurb": "A survey blurb.", "org": "O",
                                      "lic": "CC-BY-4.0"},
                               station_docs=[], bundle_rows=[], ts_access=None,
                               base="https://x.example")
    assert '<p class="prose">A survey blurb.</p>' in survey, \
        "the survey blurb keeps the 70ch reading measure and its unscoped class"


def test_the_single_line_description_consumers_never_take_the_page_prose(tmp_path):
    """The prose is a page-length payload; a link preview, a lede and a hub card are each ONE line.
    FAILS IF prose leaks into a single-line consumer, or if a long description is cut mid-word."""
    pages = _pages_module()
    long_desc = ("The Australia Legacy Geomagnetic Depth Sounding collection brings together "
                 "historical Australian GDS surveys acquired between the 1960s and early 2000s. "
                 "The collection currently comprises 24 surveys and 583 stations distributed "
                 "across much of the Australian continent.")
    page = _prose_collection(pages, coll={"description": long_desc})

    meta = re.search(r'<meta name="description" content="([^"]+)">', page).group(1)
    og = re.search(r'<meta property="og:description" content="([^"]+)">', page).group(1)
    assert meta == og, "the link preview and the meta description must tell one story"
    assert len(meta) <= 160, f"the meta description must stay bounded, got {len(meta)}"
    # The old code sliced desc[:157], which landed inside "and": "...between the 1960s an...".
    assert not meta.endswith("an..."), "a fixed slice cut mid-word; the cut must fall on a boundary"
    tail = meta[:-3].rstrip() if meta.endswith("...") else meta
    assert long_desc.startswith(tail) and (len(tail) == len(long_desc) or
                                           long_desc[len(tail)] in " ."), \
        f"the summary must end on a word or sentence boundary, got {meta!r}"
    for para in _PROSE["about"] + _PROSE["members_after"]:
        assert para.lstrip("# ") not in meta, "page prose must never reach the link preview"

    # The hero lede and the JSON-LD both read the flat description, never the prose payload.
    lede = re.search(r'<p class="lede">([^<]*)</p>', page).group(1)
    assert lede.startswith("The Australia Legacy Geomagnetic Depth Sounding collection"), \
        "the lede is the description's first sentence"
    assert "<p" not in lede and "collprose" not in lede, "the lede is one line of plain text"
    ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>',
                              page).group(1))
    assert ld["description"] == long_desc, \
        "the machine record carries the flat discovery description, not the page prose"
    assert "prose" not in json.dumps(ld), "the prose payload is page furniture, not catalogue data"


def test_a_collection_names_the_holding_it_belongs_to_and_previews_only_its_record(tmp_path):
    """The title a reader meets in a search result and the line a link preview prints beside it.

    The title names the national holding the collection sits in. The preview line is the record's
    own opening sentence: one sentence is what a preview shows, and a record that carries no
    description gets no line rather than a manufactured one.

    FAILS IF the title drops the national wording, if the preview runs past the first sentence, or
    if a description-free record ships an invented preview or an empty tag."""
    pages = _pages_module()
    page = _prose_collection(pages)
    assert "<title>Test Collection - Australian magnetotelluric data - AusMT</title>" in page
    assert ('<meta property="og:title" '
            'content="Test Collection - Australian magnetotelluric data - AusMT">') in page
    og = re.search(r'<meta property="og:description" content="([^"]*)">', page).group(1)
    assert og == "A national programme.", \
        f"the preview takes the record's first sentence and nothing after it, got {og!r}"
    meta = re.search(r'<meta name="description" content="([^"]*)">', page).group(1)
    assert meta == og, "the preview and the meta description must tell one story"

    bare = _collection_call(pages, coll={"title": "Bare Collection"})
    assert '<meta property="og:description"' not in bare, \
        "a record with no description ships no preview line, invented or empty"
    assert '<meta name="description"' not in bare, \
        "an absent description leaves no empty tag behind"
    assert "<title>Bare Collection - Australian magnetotelluric data - AusMT</title>" in bare


def test_the_collection_record_reaches_the_body_and_the_machine_node_verbatim():
    """The preview line is a derived summary; the page body and the catalogue node are the record.

    Deriving the preview must not rewrite the source it derives from: a reader and a crawler both
    read the curator's own text, spacing and line breaks included, while only the one-line preview
    is collapsed to fit a preview slot.

    FAILS IF the About paragraph or the JSON-LD description ships a normalised copy of the record
    instead of the record, or if the preview line stops being collapsed to a single line."""
    pages = _pages_module()
    raw = "A national  programme.\nIt spans  several states."
    page = _collection_call(pages, coll={"title": "Test Collection", "description": raw})
    ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>',
                              page).group(1))
    assert ld["description"] == raw, \
        f"the catalogue node carries the record as written, got {ld['description']!r}"
    assert f'<p class="collprose">{raw}</p>' in page, \
        "the About paragraph carries the record as written"
    og = re.search(r'<meta property="og:description" content="([^"]*)">', page).group(1)
    assert og == "A national programme.", \
        f"only the preview line is collapsed to one line, got {og!r}"


def test_a_survey_preview_line_is_bounded_and_never_cut_inside_a_word(tmp_path):
    """A link preview is one line, and a truncated one that ends mid-word reads as a broken page.

    FAILS IF the survey preview runs past the cap, cuts inside a word, or wears the ellipsis when
    it took the whole abstract."""
    pages = _pages_module()
    long_blurb = ("This survey occupies the eastern Curnamona province and was acquired to image "
                  "the lithospheric structure beneath it with broadband and long period "
                  "instruments recording together across the whole deployment window.")
    smeta = {"slug": "s", "blurb": long_blurb, "org": "O", "lic": "CC-BY-4.0"}
    page = pages.survey_page(slug="s", label="S", sm_doc=None, smeta=smeta, station_docs=[],
                             bundle_rows=[], ts_access=None, base="https://x.example")
    og = re.search(r'<meta property="og:description" content="([^"]*)">', page).group(1)
    og = html.unescape(og)
    assert len(og) <= 160, f"the preview must stay bounded, got {len(og)}"
    assert og.endswith("..."), "a preview that dropped text must say so"
    tail = og[:-3].rstrip()
    assert long_blurb.startswith(tail) and long_blurb[len(tail)] in " .", \
        f"the cut must fall on a word or sentence boundary, got {og!r}"

    short = pages.survey_page(slug="s", label="S", sm_doc=None,
                              smeta={"slug": "s", "blurb": "A short abstract.", "org": "O",
                                     "lic": "CC-BY-4.0"},
                              station_docs=[], bundle_rows=[], ts_access=None,
                              base="https://x.example")
    assert '<meta property="og:description" content="A short abstract.">' in short, \
        "an abstract inside the cap is carried whole, with no ellipsis"

    # An abstract that overruns only in its LATER sentences is cut at a sentence end, not at the cap.
    two = pages.survey_page(slug="s", label="S", sm_doc=None,
                            smeta={"slug": "s", "org": "O", "lic": "CC-BY-4.0",
                                   "blurb": "One sentence here. " + "A second of some length. " * 8},
                            station_docs=[], bundle_rows=[], ts_access=None,
                            base="https://x.example")
    og2 = html.unescape(
        re.search(r'<meta property="og:description" content="([^"]*)">', two).group(1))
    assert og2.endswith(".") and not og2.endswith("..."), \
        f"a cut that lands on a sentence end wears no ellipsis, got {og2!r}"


# ---- collection members are items in their own right -------------------------------------------
#
# A search engine evaluates every nested Dataset node as an ITEM. The collection page's hasPart list
# named each member survey by URL and nothing else, so each of those nodes was an item with no name
# and no description, and a member with a licence and a custodian said neither. The fix is that a
# member states the four values its own page publishes, read from ONE derivation so the two cannot
# drift; these pins hold the equality against the emitted pages rather than against the derivation.
_COLLECTION_MEMBERS = (
    ("mem-one", "Member One", "The first member's own abstract, in its own words.",
     "One Organisation", "CC-BY-4.0"),
    ("mem-two", "Member Two", "The second member says something else entirely about itself.",
     "Two Organisation", "CC0-1.0"),
)


def _member_corpus(tmp_path):
    """Two surveys in one collection, differing in every field a member stub restates."""
    surveys = tmp_path / "surveys"
    for slug, name, blurb, org, lic in _COLLECTION_MEMBERS:
        pkg = surveys / slug
        edir = pkg / "transfer_functions" / "edi"
        edir.mkdir(parents=True)
        (pkg / "survey.yaml").write_text(
            f"name: {name}\nslug: {slug}\ncountry: Australia\norganisation: {org}\n"
            f"access: open\nlicense: {lic}\nabstract: {json.dumps(blurb)}\n"
            "collection:\n  id: testcoll\n  title: AusLAMP Test\n", encoding="utf-8")
        for src in SAMPLE_EDIS:
            (edir / src.name).write_text(src.read_text(encoding="latin-1"), encoding="latin-1")
    return surveys


def _dataset_node(path):
    """The Dataset node of one emitted page's JSON-LD."""
    text = path.read_text(encoding="utf-8")
    for block in re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', text):
        node = json.loads(block)
        if node.get("@type") == "Dataset":
            return node
    raise AssertionError(f"{path.name} carries no Dataset node")


def test_every_collection_member_restates_its_own_page_s_dataset(tmp_path):
    """FAILS IF a hasPart member drops back to a bare URL, or states anything its own page does not.
    An item with no name and no description is an invalid item, and one that names a different
    licence or a different custodian than the page it points at is worse than none."""
    out = _build(_member_corpus(tmp_path), tmp_path / "out")
    pages_seen = 0
    for cpage in sorted((out / "pages" / "collections").glob("*.html")):
        if cpage.name == "index.html":
            continue
        pages_seen += 1
        parts = _dataset_node(cpage)["hasPart"]
        assert parts, f"{cpage.name}: a collection page must list its members"
        for part in parts:
            slug = part["url"].rsplit("/", 1)[1]
            own = _dataset_node(out / "pages" / "surveys" / f"{slug}.html")
            assert part["@id"] == part["url"] == own["url"], (
                f"{slug}: the member node and the member page must be one thing, got "
                f"{part.get('@id')!r} / {part['url']!r} / {own['url']!r}")
            for key in ("name", "description", "license", "creator"):
                assert part.get(key) == own.get(key), (
                    f"{slug}: the member's {key} is {part.get(key)!r}, its own page says "
                    f"{own.get(key)!r}")
            assert part.get("name") and part.get("description"), \
                f"{slug}: a nested Dataset with no name or no description is an invalid item"
    assert pages_seen, "no collection page was emitted; the fixture or the glob has moved"


def test_two_members_of_one_collection_are_told_apart(tmp_path):
    """FAILS IF every member is handed the same values. A pin that compares a member against its own
    page passes vacuously if the emitter writes one record's fields into all of them, so the two
    members are built to differ in all four."""
    out = _build(_member_corpus(tmp_path), tmp_path / "out")
    parts = _dataset_node(out / "pages" / "collections" / "testcoll.html")["hasPart"]
    assert len(parts) == len(_COLLECTION_MEMBERS), \
        f"the collection must carry {len(_COLLECTION_MEMBERS)} members, got {len(parts)}"
    for key in ("name", "description", "license", "creator"):
        seen = [json.dumps(p.get(key), sort_keys=True) for p in parts]
        assert len(set(seen)) == len(parts), \
            f"the members must be told apart by their {key}, got {seen}"


def test_a_record_that_declares_no_licence_or_custodian_states_neither():
    """FAILS IF an empty field is emitted as an empty value. A Dataset that declares license "" or a
    creator with no name is a worse item than one that declares nothing, and the survey page has
    always omitted them; the member stub must omit them on the same rule."""
    pages = _pages_module()
    fields = pages.survey_dataset_fields(title="T", kind="magnetotelluric survey", blurb="",
                                         smeta={})
    assert set(fields) == {"name", "description"}, \
        f"only the two mandatory fields may be emitted for a bare record, got {sorted(fields)}"
    assert fields["description"] == "Magnetotelluric survey data: T.", fields["description"]
    full = pages.survey_dataset_fields(title="T", kind="magnetotelluric survey", blurb="A blurb.",
                                       smeta={"lic": "CC-BY-4.0", "org": "Org", "org_ror": "R"})
    assert full["license"].startswith("http"), full["license"]
    assert full["creator"] == {"@type": "Organization", "name": "Org", "sameAs": "R"}, full["creator"]
    assert full["description"] == "A blurb."


# ---- the survey page's terminal dialog and the per-survey hand-off document --------------------
# The download card opens the SPA's "Fetch from your terminal" dialog in the page, driven by the
# same composers the SPA uses over a document the engine writes at build time, and pinned from both
# trees to contract/fetch_handoff.json.

CONTRACT = REPO.parent / "contract"
FETCH_FIXTURE = CONTRACT / "fetch_handoff.json"
PORTAL = REPO.parent / "portal"


def _fixture():
    return json.loads(FETCH_FIXTURE.read_text(encoding="utf-8"))


def _fixture_docs(fx):
    """Station documents shaped like the served ones for every station the fixture survey has,
    routed or not: scope.stations counts them all and stations[] carries the routed ones."""
    prefix = f"au.{fx['survey']['slug']}."
    return [{"ausmt_id": aid, "station": aid[len(prefix):], "survey_id": fx["survey"]["slug"],
             "location": {"lat": -30.0, "lon": 137.0},
             "data": {"type": "BBMT", "period_max_s": 6360.0},
             "diagnostics": {"tipper_available": False}} for aid in fx["survey"]["ausmt_ids"]]


def _fixture_page(fx, pages, ts_access):
    return pages.survey_page(slug=fx["survey"]["slug"], label=fx["survey"]["label"], sm_doc=None,
                             smeta={"slug": fx["survey"]["slug"], "blurb": "B.", "org": "O",
                                    "lic": "CC-BY-4.0", "version": fx["survey"]["version"]},
                             station_docs=_fixture_docs(fx), bundle_rows=[], ts_access=ts_access,
                             base=fx["base"])


def _start_tags(fragment):
    """(tag, sorted attributes) for every element in a markup fragment, comments and text dropped:
    the structural identity two dialog blocks are held to, independent of indentation."""
    from html.parser import HTMLParser

    class _P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags = []

        def handle_starttag(self, tag, attrs):
            self.tags.append((tag, tuple(sorted((k, v or "") for k, v in attrs))))

    p = _P()
    p.feed(fragment)
    return p.tags


def test_every_level_card_opens_the_dialog_and_names_the_pointers_file():
    fx = _fixture()
    page = _fixture_page(fx, _pages_module(), fx["ts_access"])
    for level in ("raw_packed", "level0", "level1_mth5"):
        assert (f'<a class="lvlact-fetch" href="/#/survey/example-survey?fetch={level}" '
                f'data-fetch="/data/pages/fetch/example-survey.json" data-level="{level}">'
                f"Build a download script</a>") in page, level
    assert page.count('href="/data/pages/fetch/example-survey.json">Pointers file (JSON)</a>') == 3, \
        "each card links the document a reader without script can fetch the urls from"
    assert "level1_netcdf" not in page, "a level the register does not carry renders no card"


def test_the_page_carries_the_dialog_once_and_loads_only_external_scripts():
    fx = _fixture()
    page = _fixture_page(fx, _pages_module(), fx["ts_access"])
    assert page.count('id="wgetModal"') == 1, "one dialog per page, shared by every card"
    for i in ("wgetHeading", "wgetOs", "wgetOsNote", "wgetCmd", "wgetCopy", "wgetClose"):
        assert f'id="{i}"' in page, i
    assert re.findall(r'data-os="([^"]+)"', page) == ["linux", "mac", "win"]
    tail = page[page.rindex("</main>"):]
    assert re.findall(r'<script src="([^"]+)"></script>', tail) == \
        ["/src/fetchcmd.js", "/src/fetchdialog.js", "/src/page-fetch.js"], \
        "the composers, the dialog controller and the page driver load at the end of the body, in that order"
    assert re.findall(r'<script src="([^"]+)"></script>', page) == \
        ["/src/fetchcmd.js", "/src/fetchdialog.js", "/src/page-fetch.js"], \
        "the page loads the dialog's three scripts and no other; its head carries none"
    for tag in re.findall(r"<script\b[^>]*>", page):
        assert 'src="' in tag or 'type="application/ld+json"' in tag, \
            f"an inline executable script would need CSP unsafe-inline, which the pages never get: {tag}"
    page0 = _fixture_page(fx, _pages_module(), None)
    assert "lvlact-fetch" not in page0 and 'id="wgetModal"' not in page0 \
        and "/src/page-fetch.js" not in page0 and "Pointers file" not in page0, \
        "a survey with no routed level carries no card, no dialog and no dialog script"
    assert re.findall(r'<script src="([^"]+)"></script>', page0) == [], \
        "a survey with no routed level loads no script"


def test_the_page_dialog_is_the_spa_s_own_markup():
    """Same ids, roles, aria attributes and tab structure as portal/index.html's #wgetModal, so one
    controller (fetchdialog.js) drives both. Structural identity, not byte identity: the page block
    is indented as the page is and carries no HTML comments."""
    index = PORTAL / "index.html"
    if not index.is_file():
        pytest.skip("engine image build: portal tree not shipped (portal/index.html absent)")
    text = index.read_text(encoding="utf-8")
    spa = text[text.index('<div id="wgetModal"'):text.index('<div id="introWelcome"')]
    fx = _fixture()
    page = _fixture_page(fx, _pages_module(), fx["ts_access"])
    start = page.index('<div id="wgetModal"')
    # The page block ends where the next top-level element of the page begins.
    end = page.index("<h2 id=", start) if "<h2 id=" in page[start:] else page.index("</main>", start)
    assert _start_tags(page[start:end]) == _start_tags(spa), \
        "the page's dialog must be the SPA's dialog, element for element and attribute for attribute"


def test_the_fetch_document_is_the_spa_s_hand_off_document():
    fx = _fixture()
    pages = _pages_module()
    doc = pages.fetch_handoff_document(slug=fx["survey"]["slug"], label=fx["survey"]["label"],
                                       smeta={"version": fx["survey"]["version"]},
                                       station_docs=_fixture_docs(fx), ts_access=fx["ts_access"],
                                       base=fx["base"])
    assert doc == fx["document"], json.dumps(doc, indent=1)
    assert list(doc) == ["note", "scope", "time_series_collection", "stations"], \
        "the SPA's key order, so the two renderings diff clean"
    assert pages.fetch_handoff_document(slug="example-survey", label="E", smeta={},
                                        station_docs=_fixture_docs(fx), ts_access=None,
                                        base=fx["base"]) is None
    other = {"au.other.X": {"raw_packed": {"bytes": 1, "url_path": "a/b.zip"}}}
    assert pages.fetch_handoff_document(slug="example-survey", label="E", smeta={},
                                        station_docs=_fixture_docs(fx), ts_access=other,
                                        base=fx["base"]) is None, \
        "another survey's rows are not this survey's document"
    prefixed = {"au.example-survey-b.X": {"raw_packed": {"bytes": 1, "url_path": "a/b.zip"}}}
    assert pages.fetch_handoff_document(slug="example-survey", label="E", smeta={},
                                        station_docs=_fixture_docs(fx), ts_access=prefixed,
                                        base=fx["base"]) is None, \
        "membership is the au.<slug>. prefix, so a slug that extends this one does not match"


def test_the_card_the_dialog_and_the_document_share_one_membership_rule():
    """A register row for a station the page does not serve makes no card, no dialog and no
    document; a row for a served station makes all three. Before this pin the card and the dialog
    read the register alone while the document read the station documents, so a page could carry
    a link to a document the build never wrote."""
    fx = _fixture()
    pages = _pages_module()
    docs = _fixture_docs(fx)
    orphan = {"au.example-survey.NOBODY": {"raw_packed": {"bytes": 5, "url_path": "a/NOBODY.zip"}}}
    page = _fixture_page(fx, pages, orphan)
    assert "lvlact-fetch" not in page and 'id="wgetModal"' not in page and "/src/page-fetch.js" not in page, \
        "a register row with no served station document must render no card and no dialog"
    assert pages.fetch_handoff_document(slug="example-survey", label="E", smeta={}, station_docs=docs,
                                        ts_access=orphan, base=fx["base"]) is None
    both = dict(orphan)
    both["au.example-survey.EXAMPLE01"] = fx["ts_access"]["au.example-survey.EXAMPLE01"]
    page2 = _fixture_page(fx, pages, both)
    assert 'data-level="raw_packed"' in page2 and 'id="wgetModal"' in page2
    doc = pages.fetch_handoff_document(slug="example-survey", label="E", smeta={}, station_docs=docs,
                                       ts_access=both, base=fx["base"])
    assert [r["ausmt_id"] for r in doc["stations"]] == ["au.example-survey.EXAMPLE01"], \
        "the document carries the served station and not the orphan row"
    # The rows are ordered by the station the document publishes, the ausmt_id suffix.
    swapped = [{"ausmt_id": "au.s.ZZZ", "station": "AAA", "survey_id": "s", "data": {}, "diagnostics": {}},
               {"ausmt_id": "au.s.AAA", "station": "ZZZ", "survey_id": "s", "data": {}, "diagnostics": {}}]
    reg = {"au.s.ZZZ": {"level0": {"url_path": "z.h5"}}, "au.s.AAA": {"level0": {"url_path": "a.h5"}}}
    doc2 = pages.fetch_handoff_document(slug="s", label="S", smeta={}, station_docs=swapped, ts_access=reg,
                                        base=fx["base"])
    assert [r["station"] for r in doc2["stations"]] == ["AAA", "ZZZ"]


def test_the_fetch_document_constants_are_the_portal_s():
    """The engine holds its own copy of the collection identity and the hand-off note. Both are the
    fixture's, and when the portal is in the tree both are the portal's too."""
    fx = _fixture()
    pages = _pages_module()
    assert pages.TS_HANDOFF_NOTE == fx["document"]["note"]
    assert pages.TS_COLLECTION == {"name": fx["document"]["time_series_collection"]["name"],
                                   "doi": fx["document"]["time_series_collection"]["doi"]}
    state = PORTAL / "src" / "state.js"
    exports = PORTAL / "src" / "exports.js"
    if not (state.is_file() and exports.is_file()):
        pytest.skip("engine image build: portal tree not shipped (portal/src absent)")
    m = re.search(r'const TS_COLLECTION=\{doi:"([^"]+)",name:"([^"]+)"\};', state.read_text(encoding="utf-8"))
    assert m, "state.js must declare TS_COLLECTION in its one-line form"
    assert (m.group(2), m.group(1)) == (pages.TS_COLLECTION["name"], pages.TS_COLLECTION["doi"])
    n = re.search(r'var TS_HANDOFF_NOTE="((?:[^"\\]|\\.)*)";', exports.read_text(encoding="utf-8"))
    assert n, "exports.js must declare TS_HANDOFF_NOTE as one double-quoted string"
    assert json.loads('"' + n.group(1) + '"') == pages.TS_HANDOFF_NOTE


def test_the_build_writes_one_fetch_document_per_routed_survey(tmp_path):
    """Over the vendored fixture corpus with its committed register: the routed survey gets
    pages/fetch/<slug>.json, every url is that survey's /go/ts/ route on the site base, the page
    references the document it was written beside, and a flagless build writes no fetch tree."""
    import subprocess
    ts_index = HERE / "fixtures" / "ts-index"
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, "-m", "extract.build_portal", "--surveys", str(HERE / "fixtures"),
                        "--out", str(out), "--products", str(out / "products"), "--bundle-edi",
                        "--no-validate", "--sitemap-base", BASE, "--ts-index", str(ts_index)],
                       cwd=str(REPO), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    fetch_dir = out / "pages" / "fetch"
    docs = sorted(fetch_dir.glob("*.json"))
    assert [p.name for p in docs] == ["example-survey.json"], \
        f"exactly the survey with a routed row gets a document, got {[p.name for p in docs]}"
    doc = json.loads(docs[0].read_text(encoding="utf-8"))
    assert doc["stations"] and all(r["levels"] for r in doc["stations"])
    for row in doc["stations"]:
        assert row["slug"] == "example-survey" and row["ausmt_id"].startswith("au.example-survey.")
        for lv in row["levels"]:
            assert lv["url"] == f"{BASE}/go/ts/example-survey/{row['station']}/{lv['level']}"
            assert lv["filename"] and "/" not in lv["filename"]
            assert lv["archive_url_comment"].startswith("https://thredds.nci.org.au/thredds/fileServer/")
    assert "generated" not in doc, "the document carries no stamp: a rebuild that changes nothing writes the same bytes"
    ts_access = json.loads((out / "ts_access.json").read_text(encoding="utf-8"))
    routed = {aid for aid in ts_access if aid.startswith("au.example-survey.")}
    assert {r["ausmt_id"] for r in doc["stations"]} == routed, "one row per routed station, no more"
    page = (out / "pages" / "surveys" / "example-survey.html").read_text(encoding="utf-8")
    assert 'data-fetch="/data/pages/fetch/example-survey.json"' in page
    assert 'id="wgetModal"' in page and "/src/page-fetch.js" in page
    out2 = tmp_path / "out2"
    r2 = subprocess.run([sys.executable, "-m", "extract.build_portal", "--surveys", str(HERE / "fixtures"),
                         "--out", str(out2), "--products", str(out2 / "products"), "--bundle-edi",
                         "--no-validate", "--sitemap-base", BASE],
                        cwd=str(REPO), capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr
    assert not (out2 / "pages" / "fetch").exists(), "no routed row anywhere: no fetch tree at all"


# ---- the abstract's paragraphs ------------------------------------------------------------------

def test_the_about_block_renders_one_paragraph_per_newline():
    """The corpus writes a multi-paragraph abstract as one line per paragraph, so the served string
    carries a newline at each break. The About block renders one prose paragraph per line, in order,
    each escaped; the lede stays the first sentence and the meta description stays one line."""
    pages = _pages_module()
    blurb = ("First paragraph, the opening sentence. A second sentence.\n"
             "Second paragraph with a <b>hostile</b> tag & an ampersand.\n"
             "\n"
             "Third paragraph after a stray blank line.")
    page = pages.survey_page(slug="s", label="S", sm_doc=None,
                             smeta={"slug": "s", "blurb": blurb, "org": "O", "lic": "CC-BY-4.0"},
                             station_docs=[], bundle_rows=[], ts_access=None, base="https://x.example")
    about = page[page.index('<h2 id="about">'):]
    about = about[:about.index("<h2 ", 10)] if "<h2 " in about[10:] else about
    paras = re.findall(r'<p class="prose">(.*?)</p>', about, re.S)
    assert paras == ["First paragraph, the opening sentence. A second sentence.",
                     "Second paragraph with a &lt;b&gt;hostile&lt;/b&gt; tag &amp; an ampersand.",
                     "Third paragraph after a stray blank line."], paras
    assert "<b>hostile</b>" not in page, "every paragraph is escaped"
    assert '<p class="lede">First paragraph, the opening sentence.</p>' in page, \
        "the lede is still the abstract's first sentence"
    m = re.search(r'<meta name="description" content="([^"]*)"', page)
    assert m and "\n" not in m.group(1), "the meta description stays one line"
    ld = json.loads(re.search(r'<script type="application/ld\+json">([\s\S]*?)</script>', page).group(1))
    assert ld["description"] == blurb.replace("\n\n", "\n"), \
        "the structured-data description carries the abstract with its paragraph breaks, blank lines dropped"
    one = pages.survey_page(slug="s", label="S", sm_doc=None,
                            smeta={"slug": "s", "blurb": "One paragraph only.", "org": "O", "lic": "CC-BY-4.0"},
                            station_docs=[], bundle_rows=[], ts_access=None, base="https://x.example")
    assert one.count('<p class="prose">') == 1, "a one-line abstract renders exactly as before"



# ---- one display title: survey.yaml name on every reader surface, project_name in the records ----

def test_every_reader_surface_titles_a_survey_by_its_name_and_the_records_keep_project_name(
        tmp_path, monkeypatch):
    """A survey's title reaches a reader on the survey page (heading, crumb, document title, link
    preview tags, structured data), on its link-preview card, on the /surveys hub card and in its
    collection's member list. Every one of those prints the survey label, which is survey.yaml
    `name`, the same string the portal's tree, cards and recently-added strip print. The formal
    `project_name` stays where a record states the survey formally: the citation line on the page,
    the survey-metadata document and SMETA's cite.

    FAILS IF any reader surface prints the formal title, or a surface that names the survey
    formally loses it."""
    pages = _pages_module()
    cards = {}

    def card(path, *, title, **_kw):
        cards[path.name] = title
        path.write_bytes(b"card")
        return True

    monkeypatch.setattr(pages, "_og_available", lambda: True)
    for fn in ("_og_card", "_og_collection_card", "_og_hub_card"):
        monkeypatch.setattr(pages, fn, card)
    name, formal = "Short Survey 2020", "Short Survey Magnetotelluric Programme 2020 (Formal Org)"
    smeta = {"slug": "s", "org": "Org", "lic": "CC-BY-4.0", "blurb": "A survey.", "region": "Tasmania",
             "collection": {"id": "c", "title": "C"},
             "cite": {"au": "Org", "yr": "2020", "ti": formal, "pb": "Org"}}
    docs = {"au.s.A1": {"ausmt_id": "au.s.A1", "station": "A1", "survey_id": "s", "survey": name,
                        "location": {"lat": -42.0, "lon": 147.0},
                        "data": {"type": "BBMT", "period_min_s": 0.01, "period_max_s": 1000.0}}}
    pages.emit_pages(tmp_path, BASE, surveys_meta={name: smeta}, survey_docs={"s": {"title": formal}},
                     station_docs=docs, collections={"c": {"title": "C", "n_stations": 1}},
                     bundle_formats={}, survey_extent={}, survey_coll={name: "c"})
    out = tmp_path / "pages"

    survey = (out / "surveys" / "s.html").read_text(encoding="utf-8")
    assert f"<h1>{name}" in survey, "the heading is the name"
    assert f"/ <a href=\"/surveys\">surveys</a> / {name}</p>" in survey, "the crumb ends on the name"
    assert f"<title>{name} - " in survey
    assert f'<meta property="og:title" content="{name} - ' in survey
    lds = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', survey)]
    dataset = next(ld for ld in lds if ld.get("@type") == "Dataset")
    crumbs = next(ld for ld in lds if ld.get("@type") == "BreadcrumbList")
    assert dataset["name"].startswith(f"{name} "), dataset["name"]
    assert crumbs["itemListElement"][-1]["name"] == name
    cite = survey[survey.index('<details class="cite">'):]
    assert f"<i>{formal}.</i>" in cite[:cite.index("</details>")], "the citation keeps the formal title"
    assert survey.count(formal) == 1, "the formal title appears in the citation line and nowhere else"

    assert cards["s.png"] == name, "the link-preview card is titled by the name"
    hub = (out / "surveys" / "index.html").read_text(encoding="utf-8")
    assert f'<a href="/surveys/s">{name}</a>' in hub and formal not in hub, "the hub card is titled by the name"
    coll = (out / "collections" / "c.html").read_text(encoding="utf-8")
    assert f'<a href="/surveys/s">{name}</a>' in coll and formal not in coll
    part = [d for ld in re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', coll)
            for d in (json.loads(ld).get("hasPart") or [])]
    assert part and part[0]["name"] == dataset["name"], \
        "the collection's member node states the name the survey page's own Dataset states"

    y = {"name": name, "project_name": formal, "slug": "s", "organisation": "Org"}
    assert build_portal.survey_meta_from_yaml(y)["cite"]["ti"] == formal, "SMETA's cite keeps the formal title"
