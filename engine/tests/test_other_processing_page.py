"""The survey page's "Other processing" section, over real corpus builds written to disk.

Pins, each read back from the page the build wrote:
  * A survey with a built set carries <h2 id="other-processing">Other processing</h2> as the next
    section after "Data and downloads", with one block per set stating its label, who processed it
    and on what evidence, when the files were written, the software, the station count from the
    manifest row, the download link with its size, the station ids, the note and the source, under
    a lead sentence saying the map, the curves and the station pages show the published processing.
  * A survey with no built set carries no such section.
  * Every station id in a block links to that station's page, and the page exists.
  * Side-file text is escaped: a label, a note and the other fields carrying markup never reach the
    page as markup.
  * The page's JSON-LD distribution list is the same with and without a set, and the section is
    the only part of the page a set changes.
"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
sys.path.insert(0, str(ENGINE / "extract"))
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(HERE))

import _otherproc_fixtures as fx  # noqa: E402
import _pages as pages  # noqa: E402

SLUG = "op-fixture"
PAGE = f"pages/surveys/{SLUG}.html"
ZIP = f"bundles/{SLUG}-processing-contractor-2018-edi.zip"

HOSTILE_SIDE = """other_processing:
  - id: contractor-2018
    label: "<b>Bold</b> label & <script>alert('label')</script>"
    processed_by: "<img src=x onerror=alert('by')>"
    attribution: "<a href='javascript:alert(1)'>evidence</a>"
    files_written: not stated
    software: "<i>soft</i>"
    source:
      record: "<em>record</em>"
      item: "<u>item</u>"
      folder: "<s>folder</s>"
    note: "</p><script>alert('note')</script><p>"
    formats: [edi]
    stations:
      "Vulcan_A2.edi": A1
      "Vulcan_A1.edi": A2
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The same package built without a set, with the fixture set, and with a hostile side file."""
    base = tmp_path_factory.mktemp("op-page")
    fx.make_package(base / "plain", with_set=False)
    fx.make_package(base / "with")
    fx.make_package(base / "hostile", side=HOSTILE_SIDE)
    for name in ("plain", "with", "hostile"):
        fx.build(base / name, base / f"out-{name}")
    return {name: base / f"out-{name}" for name in ("plain", "with", "hostile")}


def _page(out: Path) -> str:
    return (out / PAGE).read_text(encoding="utf-8")


def _section(page: str) -> str:
    """The Other processing section: from its heading to the next h2."""
    start = page.index('<h2 id="other-processing">')
    nxt = page.find("<h2 ", start + 1)
    return page[start:nxt if nxt >= 0 else len(page)]


def _h2_ids(page: str) -> list:
    return re.findall(r'<h2 id="([^"]+)">', page)


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._href, self._text = dict(attrs).get("href"), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._href, "".join(self._text)))
            self._href = None


def _links(fragment: str) -> list:
    p = _Links()
    p.feed(fragment)
    return p.links


def _dataset(page: str) -> dict:
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        doc = json.loads(block.replace("<\\/", "</"))
        for node in doc if isinstance(doc, list) else [doc]:
            if node.get("@type") == "Dataset":
                return node
    raise AssertionError("no Dataset JSON-LD on the page")


def test_the_section_follows_data_and_downloads(built):
    page = _page(built["with"])
    assert '<h2 id="other-processing">Other processing</h2>' in page
    ids = _h2_ids(page)
    assert ids[ids.index("data") + 1] == "other-processing", ids


def test_the_section_states_every_fact_of_the_set(built):
    out = built["with"]
    (row,) = fx.read_json(out / "manifest.json")["other_processing"]
    sec = _section(_page(out))
    lead = sec.split("</p>", 1)[0]
    for words in ("map", "curves", "station pages", "published processing",
                  "as the custodian supplied them"):
        assert words in lead, words
    for text in ("Contractor processing, fixture", "Example Contractor",
                 "Named by the folder in the custodian&#x27;s release. The files name no processor.",
                 "2018-03", "not stated",
                 "A synthetic set: the impedance is the published one, with points marked removed.",
                 "EXAMPLE record 1", "example download item", "Example-Final_EDI_Files"):
        assert text in sec, text
    assert f"{row['n_stations']} stations" in sec
    hrefs = dict(_links(sec))
    assert f"/data/{ZIP}" in hrefs, hrefs
    assert pages._fmt_bytes(row["size"]) in sec
    order = [sec.index(t) for t in ("Contractor processing, fixture", "Example Contractor",
                                    "2018-03", "not stated", f"{row['n_stations']} stations",
                                    f"/data/{ZIP}", 'href="/stations/', "A synthetic set",
                                    "EXAMPLE record 1")]
    assert order == sorted(order), order


def test_a_survey_without_a_set_has_no_section(built):
    page = _page(built["plain"])
    assert 'id="other-processing"' not in page
    assert "Other processing" not in page


def test_each_station_id_links_to_its_station_page(built):
    out = built["with"]
    links = [(h, t) for h, t in _links(_section(_page(out))) if h.startswith("/stations/")]
    assert sorted(t for _h, t in links) == ["A1", "A2"], links
    for href, text in links:
        aid = href[len("/stations/"):]
        assert aid == f"au.{SLUG}.{text}", href
        assert (out / "pages" / "stations" / f"{aid}.html").is_file(), href
        assert (out / "products" / SLUG / text / "station.json").is_file(), href


def test_side_file_markup_is_escaped(built):
    page = _page(built["hostile"])
    sec = _section(page)
    for raw in ("<b>Bold</b>", "<script>alert(", "<img src=x", "<a href='javascript",
                "<i>soft</i>", "<em>record</em>", "<u>item</u>", "<s>folder</s>", "</p><script>"):
        assert raw not in page, raw
    for escaped in ("&lt;b&gt;Bold&lt;/b&gt; label &amp; &lt;script&gt;",
                    "&lt;img src=x onerror=alert(&#x27;by&#x27;)&gt;",
                    "&lt;/p&gt;&lt;script&gt;alert(&#x27;note&#x27;)&lt;/script&gt;&lt;p&gt;",
                    "&lt;i&gt;soft&lt;/i&gt;", "&lt;em&gt;record&lt;/em&gt;",
                    "&lt;u&gt;item&lt;/u&gt;", "&lt;s&gt;folder&lt;/s&gt;"):
        assert escaped in sec, escaped
    assert not any(h.startswith("javascript") for h, _t in _links(sec))


def test_the_section_is_the_only_change_to_the_page(built):
    plain, with_set = _page(built["plain"]), _page(built["with"])
    assert with_set.replace(_section(with_set), "", 1) == plain


def test_the_jsonld_distribution_is_the_same_with_and_without_a_set(built):
    plain, with_set = _dataset(_page(built["plain"])), _dataset(_page(built["with"]))
    assert with_set["distribution"] == plain["distribution"]
    assert ZIP not in json.dumps(with_set)


def test_the_page_renders_no_section_for_an_empty_record_list():
    kw = dict(slug="s", label="S", sm_doc=None, smeta={}, station_docs=[], bundle_rows=[],
              ts_access=None, base="https://example.org")
    assert pages.survey_page(**kw, other_processing=[]) == pages.survey_page(**kw)


CITED = {"cite": {"au": "Example, Ada Bea; Sample Survey Office", "yr": "2018",
                  "ti": "Example Regional MT", "ve": "1.0.1", "pb": "Sample Survey Office"}}
PAGE_URL = "https://example.org/surveys/example"


@pytest.mark.parametrize("smeta, expected", [
    (CITED, "Example, A. B.; Sample Survey Office (2018): Example Regional MT. Version 1.0.1. "
            f"Sample Survey Office. {PAGE_URL}"),
    (dict(CITED, doi="10.1234/example"),
     "Example, A. B.; Sample Survey Office (2018): Example Regional MT. Version 1.0.1. "
     "Sample Survey Office. https://doi.org/10.1234/example"),
    (dict(CITED, pid="https://pid.example.org/record/1"),
     "Example, A. B.; Sample Survey Office (2018): Example Regional MT. Version 1.0.1. "
     "Sample Survey Office. https://pid.example.org/record/1"),
    ({"cite": {"ti": "Example Regional MT"}}, f"The Organisation Example Regional MT. {PAGE_URL}"),
    ({"cite": {"au": "Sample Survey Office"}}, f"Sample Survey Office The Display Name. {PAGE_URL}"),
    ({"cite": {}}, ""),
    ({}, ""),
    (None, ""),
])
def test_the_plain_citation_prints_each_slot_the_record_carries(smeta, expected):
    assert pages.citation_text(smeta, "The Organisation", "The Display Name", PAGE_URL) == expected


def test_the_plain_citation_drops_an_empty_locator():
    assert pages.citation_text({"cite": {"ti": "Example Regional MT"}}, "The Organisation",
                               "The Display Name", "") == "The Organisation Example Regional MT."


def test_the_page_address_helper_is_the_address_the_page_declares(built):
    page = _page(built["with"])
    assert f'<link rel="canonical" href="{pages.survey_url("https://example.org/", SLUG)}"' in page
