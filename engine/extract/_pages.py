#!/usr/bin/env python3
"""Tier-3 entity landing pages: one static HTML document per survey, station and collection,
served at the path-URL contract's own shapes (/surveys/<slug>, /stations/<ausmt_id>,
/collections/<id>).

Every page is rendered ONLY from the already-served public documents (surveys.json entries,
survey-metadata.json, station.json, the collections rollup, the manifest's bundle rows and the
time-series register), so a page can never disclose anything the gated products do not already
publish, and the coord-access whole-tree sweep audits pages/ like every other emitter. All free
text is HTML-escaped (curator-authored YAML is still a public serving surface), and the JSON-LD
block escapes "</" so document text can never close the script element.

Survey pages carry the full design of record: a "Cite this survey" disclosure (surname-plus-initial
authors, source-led locator), location minimap on the shared schematic outline (_au_outline, the
same geometry the portal's collections view draws), footprint zoom for compact surveys, stat tiles,
per-level download panels with manifest sizes and checksums, grouped contributors, publications,
and the five-column station table (station, lat, lon, T max, time series) whose rows link to the
station pages that carry the deployment and instrument metadata. Time-series panels and cells
render ONLY the levels the served register carries. NO em/en dashes and NO tick glyphs anywhere:
numeric ranges take a spaced hyphen, absent cells are plain hyphens, and availability is stated as
data (sizes).

Per-survey AND per-collection link-preview cards (og:image) are rendered with Pillow, which a
corpus with surveys REQUIRES: the emitter refuses to build one without it rather than shipping
pages whose previews all fall back to the portal's root card. A corpus with no surveys draws no
card and builds without it. A page advertises a card only where the emitter has written that file.

Structured data is emitted per page kind: the entity node (Dataset) first where a page has one,
then a BreadcrumbList matching the visible crumb. Station pages carry neither, because they are
noindex and a trail on one describes a result that can never be shown.

Stdlib only (Pillow soft-gated), deliberately: this is a leaf like _license_text, importable by
the spawn workers' build_portal without extra weight.
"""
from __future__ import annotations

import colorsys
import functools
import html
import json
import math
import re
from pathlib import Path
from urllib.parse import quote

import _au_outline as au
import _stationcheck as stcheck
from _contract import LICENSES  # sibling-import house pattern; the licence instrument is single-sourced

_LICENSE_URLS = {
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC-BY-SA-4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}

# Keys as the MANIFEST bundle rows spell them ("mth5", not the station-resource id
# "survey-mth5"; the two vocabularies differ and the manifest is what this emitter reads).
_BUNDLE_LABELS = {
    "edi-zip": ("EDI archive (zip)", "application/zip"),
    "xml-zip": ("EMTF XML archive (zip)", "application/zip"),
    "mth5": ("Survey MTH5 bundle", "application/x-hdf5"),
    "survey-mth5": ("Survey MTH5 bundle", "application/x-hdf5"),
}

# The register's level keys, in the order the portal renders them, with the badge and the name the
# portal uses (portal/src/state.js TS_LEVELS): one vocabulary across the SPA, the survey page and
# the station page. The portal offers no NetCDF control, but a register row at level1_netcdf still
# routes, so its name follows the same bracket scheme here. Every badge is distinct, so a station
# cell listing two levels can be read.
_TS_LEVELS = (("raw_packed", "Raw", "Packed raw time series"),
              ("level0", "L0", "Level 0 (Edited Time Series)"),
              ("level1_mth5", "L1 MTH5", "Level 1 MTH5 (Transformed Time Series)"),
              ("level1_netcdf", "L1 NetCDF", "Level 1 NetCDF (Transformed Time Series)"))

# The time-series collection every hand-off document names, and the note it opens with: the SPA's
# own values (portal/src/state.js TS_COLLECTION, portal/src/exports.js TS_HANDOFF_NOTE), held equal
# from both trees through contract/fetch_handoff.json.
TS_COLLECTION = {"name": "NCI-AuScope Magnetotelluric Collection", "doi": "10.25914/mtjg-jp22"}
TS_HANDOFF_NOTE = (
    "AusMT hosts none of these files and fetches none of them. Each `url` is an AusMT route that "
    "answers 302 with the address of the archive holding the file; `archive_url_comment` records "
    "where that route currently points and is for reference only. Fetch the urls from your own "
    "terminal - the portal's hand-off dialog shows ready-made commands: wget -c (Linux) or "
    "curl -L -C - (macOS/Windows) resumes on a re-run.")

# The "Fetch from your terminal" dialog, element for element the SPA's #wgetModal (portal/index.html):
# one controller, portal/src/fetchdialog.js, drives both, so the ids, roles and tab structure are the
# same and the engine test holds them so. The page carries it once, after the download cards, and the
# three scripts at the end of the body: the composers, the controller and the page driver. All three
# are external files under /src, because the pages are served under a CSP whose script-src is
# 'self' alone.
_FETCH_DIALOG_HTML = (
    '<div id="wgetModal" class="introwelcome hidden" role="dialog" aria-modal="true" '
    'aria-labelledby="wgetHeading">\n'
    '  <div class="introwelcome-box wgetbox" tabindex="-1">\n'
    '    <h2 class="introwelcome-heading" id="wgetHeading">Fetch from your terminal</h2>\n'
    '    <p class="wget-instructions">Run this in your own terminal. It fetches the files one at a '
    'time into per-survey and per-level subfolders of the current directory, and re-running it '
    'resumes: completed files are skipped, partial ones continue.</p>\n'
    '    <div class="seg" id="wgetOs" role="tablist" aria-label="Choose your operating system">\n'
    '      <button type="button" role="tab" aria-selected="false" aria-controls="wgetCmd" '
    'data-os="linux">Linux</button>\n'
    '      <button type="button" role="tab" aria-selected="false" aria-controls="wgetCmd" '
    'data-os="mac">macOS</button>\n'
    '      <button type="button" role="tab" aria-selected="false" aria-controls="wgetCmd" '
    'data-os="win">Windows</button>\n'
    '    </div>\n'
    '    <p class="wget-instructions" id="wgetOsNote"></p>\n'
    '    <pre class="wgetcmd" id="wgetCmd" tabindex="0" role="tabpanel"></pre>\n'
    '    <div class="introwelcome-actions">\n'
    '      <button type="button" class="primary" id="wgetCopy">Copy command</button>\n'
    '      <button type="button" id="wgetClose">Close</button>\n'
    '    </div>\n'
    '  </div>\n'
    '</div>\n')
_FETCH_CSS = """
  .introwelcome{position:fixed;inset:0;z-index:950;display:flex;align-items:center;justify-content:center;background:rgba(11,15,18,.55);backdrop-filter:blur(1px);padding:24px}
  .introwelcome.hidden{display:none!important}
  .introwelcome-box{position:relative;max-width:400px;width:100%;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:24px 26px;box-shadow:0 12px 40px rgba(0,0,0,.45);text-align:center}
  .introwelcome-box:focus{outline:none}
  .introwelcome-box.wgetbox{max-width:560px;text-align:left}
  .introwelcome-heading{font-size:19px;font-weight:600;color:var(--heading);margin:0 0 8px}
  .wget-instructions{font-size:13px;color:var(--muted);line-height:1.55;margin:0 0 10px}
  .wget-instructions code{font-family:ui-monospace,Menlo,Consolas,monospace;color:var(--text)}
  .wgetbox .seg{margin:0 0 8px}
  .seg{display:flex;flex:none;border:1px solid var(--line);border-radius:4px;overflow:hidden}
  .seg button{flex:1;font-family:inherit;background:var(--surface-2);border:0;color:var(--muted);font-size:12px;padding:6px;cursor:pointer}
  .seg button.on{background:var(--accent);color:var(--accent-ink);font-weight:600}
  .wgetcmd{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;line-height:1.5;color:var(--text);background:var(--surface-2);border:1px solid var(--line);border-radius:6px;padding:10px 12px;max-height:240px;overflow:auto;white-space:pre;margin:0 0 12px}
  .introwelcome-actions{display:flex;flex-direction:column;gap:10px;margin-bottom:14px}
  .introwelcome-actions button{font-family:inherit;font-size:13.5px;padding:10px 14px;border-radius:6px;border:1px solid var(--line);background:var(--surface);color:var(--text);cursor:pointer}
  .introwelcome-actions button.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink);font-weight:600}
  .lvlact-fetch{font-weight:600}
"""
_FETCH_SCRIPTS = ("/src/fetchcmd.js", "/src/fetchdialog.js", "/src/page-fetch.js")

# The portal's own data-type ramp (portal/src/state.js TYPE_COL and the --lpmt, --bbmt, --amt and
# --gds tokens), byte for byte, so the page maps and the SPA map speak one colour language. It is a
# data encoding, not chrome. Every mark drawn in it takes a var(--dot-edge) stroke (.mm-dots), which
# is what keeps the lighter hues legible on the light map panel.
_TYPE_COL = {"LPMT": "#3F88C8", "BBMT": "#FFC14F", "AMT": "#9FCB5A", "GDS": "#CE348A"}
_TYPE_FALLBACK = "#4FC3D9"

# The portal collections view's member palette (portal/src/drawer.js COLL_PAL), same order. It has
# eight entries and must NOT cycle: a collection with more members than that would give two surveys the
# same colour and its legend could not disambiguate them (AusLAMP: 14 members, 8 colours, 6 reused).
_COLL_PAL = ("#2E8FA3", "#EF7256", "#8A5FC0", "#5BAE6A", "#3F6FC4", "#C255A0", "#D9A23B", "#A85454")

# The raster collection card's map colours. The SVG panels take the tokens through their classes
# (.mm-panel, .mm-rule, .mm-coast, .mm-line); a PNG reads no stylesheet, so the card states its own
# navy ground here, the ground its white wordmark and tagline inks are chosen for.
_MAP_PANEL = "#18213D"
_MAP_PANEL_LINE = "#222C4E"
_COAST_FILL = "#1D3140"
_COAST_LINE = "#3A5266"

# The site's own name, as the structured data and every og:site_name state it. Google labelled the
# site by its publisher because nothing on it ever named the site itself.
_SITE_NAME = "AusMT"


_ROLE_LABELS = {"ProjectLeader": "Project Leader", "ProjectMember": "Project Member",
                "DataCollector": "Data Collector", "DataCurator": "Data Curator",
                "ContactPerson": "Contact", "RightsHolder": "Rights Holder",
                "Distributor": "Distributor"}


def _e(v) -> str:
    return html.escape(str(v), quote=True)


def _jsonld(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1).replace("</", "<\\/")


# The JSON-LD keyword vocabulary, in ONE place. Four surfaces state it (the homepage catalogue, the
# two hubs and every survey Dataset) and four copies drift, so they are built here instead;
# portal/tests/test_jsonld_keywords.py holds the portal's own copy equal to this list. A keyword
# describes a document to something reading its markup and is not a ranking signal: web search does
# not use it, and nothing here is written expecting one to.
#
# British spelling, and lower case except for a proper noun. The last five are the terms the markup
# already carried, kept so no surface loses a word it had.
_KEYWORDS_BASE = (
    "magnetotelluric", "magnetotelluric survey", "magnetotelluric surveys",
    "Australian magnetotelluric data", "Australia MT", "MT data", "MT transfer functions",
    "AusMT", "electromagnetic geophysics", "AusLAMP", "geomagnetic depth sounding", "GDS",
    "magnetotellurics", "MT", "transfer functions", "geophysics", "Australia",
)

# A band class, spelt the way a reader would search for it. The keys are the served station types.
_KEYWORD_FOR_TYPE = {
    "LPMT": "long-period magnetotelluric",
    "BBMT": "broadband magnetotelluric",
    "AMT": "audio-magnetotelluric",
    "GDS": "geomagnetic depth sounding",
}


def _keywords(*extra) -> list:
    """The base vocabulary, then whatever THIS page's own record supports, deduped in first-seen
    order. Every extra term must be read from the record: a survey may not be described by a word
    its record does not carry."""
    out = []
    for term in list(_KEYWORDS_BASE) + [str(t).strip() for t in extra if t and str(t).strip()]:
        if term not in out:
            out.append(term)
    return out


def _survey_keywords(served_types, region, org, collection) -> list:
    """A survey Dataset's keywords: the base vocabulary plus its own band classes, its region, its
    organisation and its collection, each read from the survey's record."""
    bands = [_KEYWORD_FOR_TYPE[t] for t in ("LPMT", "BBMT", "AMT", "GDS")
             if t in (served_types or set())]
    coll = (collection or {}).get("title") or (collection or {}).get("id") or ""
    return _keywords(*bands, region, org, coll)


def _breadcrumb(base, trail):
    """A BreadcrumbList for `trail`: [(name, path)] from the site root down to this page.

    The names are the VISIBLE crumb's own words, because the markup has to describe the trail the
    reader is actually shown; a hub whose crumb reads "surveys" may not claim "Surveys" here.
    Station pages take no breadcrumb at all: they are noindex, so a trail on one describes a rich
    result that can never be rendered, and this tier's thousands of station documents are the one
    place where a block per page is worth counting."""
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": name,
                                 "item": f"{base}{path}"}
                                for i, (name, path) in enumerate(trail, start=1)]}


def _initials(authors) -> str:
    """"Kay, Ben; Heinson, Graham" -> "Kay, B.; Heinson, G." An entry without a comma (an
    organisation) passes through verbatim."""
    out = []
    for raw_entry in str(authors or "").split(";"):
        entry = raw_entry.strip()
        if not entry:
            continue
        if "," in entry:
            last, _, given = entry.partition(",")
            initials = " ".join(f"{g[0]}." for g in given.split() if g)
            out.append(f"{last.strip()}, {initials}" if initials else last.strip())
        else:
            out.append(entry)
    return "; ".join(out)


def _fmt_bytes(n) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return ""
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.1f} MB"
    return f"{n / 1e3:.0f} KB"


def _fmt_period(v) -> str:
    """A period in seconds as a READER sees it. The stored value never changes; this is the one
    display helper the hubs and the entity pages share, so one period prints one way everywhere.

    Under 100: two significant figures, trailing zeros stripped. At or above 100: a
    thousands-separated integer. Never exponent notation, whatever the magnitude: `%g` printed a
    2.6e-05 s period as "2.6e-05", which is a number a processing log can carry and a survey page
    cannot. The unit is always seconds and belongs to the caller's slot, not to this string."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "-"
    if v == 0:
        return "0"
    if abs(v) >= 100:
        return f"{round(v):,}"
    # Two significant figures without ever reaching for an exponent: the decimal place count is
    # derived from the magnitude, so 0.005012 rounds at the fourth place and 9.6e-05 at the sixth.
    decimals = max(0, 1 - math.floor(math.log10(abs(v))))
    out = f"{v:.{decimals}f}"
    return out.rstrip("0").rstrip(".") if "." in out else out


# The range separator, one place: a numeric range in UI chrome reads as a SPACED HYPHEN-MINUS, and
# no en dash, em dash or tick glyph may appear anywhere in engine chrome. Curator prose is not chrome
# and is not touched.
def _range(lo, hi) -> str:
    return f"{lo} - {hi}"


# The human form of a Creative Commons identifier, DERIVED from the licence instrument itself so the
# display map cannot fall behind it. The SPDX identifier is the machine's name for a licence and
# stays untouched in every served document and every machine-readable slot; what a reader sees in
# page chrome is the form the licence is published under ("CC BY 4.0", not "CC-BY-4.0").
#
# Derived rather than listed because a hand-kept map covering only the ids today's corpus declares
# goes wrong silently: the instrument recognises fourteen CC ids, so the first third-party release
# under a 3.0, -AU, NC or ND id would print "CC-BY-3.0-AU" on one card beside "CC BY 4.0" on the
# next, which is the inconsistency this rule exists to remove. The grammar is the deed's own:
# the prefix, the clause letters (which keep their internal hyphens: BY-NC-SA), the version, and a
# jurisdiction port where one exists.
#
# Non-CC ids (PUBLIC DOMAIN, ODBL-1.0, ODC-BY-1.0, ALL RIGHTS RESERVED, COPYRIGHT) have no such
# published reader's form, and neither does an identifier the instrument does not recognise at all;
# both are printed verbatim, because guessing a human form would be inventing metadata.
_CC_ID = re.compile(r"^(CC0|CC)(?:-([A-Z]+(?:-[A-Z]+)*))?-(\d+\.\d+)(?:-([A-Z]{2,3}))?$")


def _cc_human(identifier):
    m = _CC_ID.match(identifier)
    return " ".join(part for part in m.groups() if part) if m else None


_LICENCE_DISPLAY = {i: _cc_human(i)
                    for i in LICENSES["redistributable"] + LICENSES["recognised_only"]
                    if _cc_human(i)}


def _fmt_licence(lic) -> str:
    v = str(lic or "").strip()
    return _LICENCE_DISPLAY.get(v, v)


def _doi_url(identifier) -> str | None:
    """A related identifier as a resolvable URL. Bare DOIs resolve via doi.org; a value already
    carrying a scheme is used as-is (one corpus row is a full dx.doi.org URL)."""
    v = str(identifier or "").strip()
    if not v:
        return None
    if v.startswith(("http://", "https://")):
        return v
    return f"https://doi.org/{v}"


def _bare_doi(identifier) -> str | None:
    v = str(identifier or "").strip()
    v = re.sub(r"^(?:https?://)?(?:dx\.)?doi\.org/", "", v, flags=re.IGNORECASE)
    return v or None


# --------------------------------------------------------------------------- SVG map panels

def _proj(extent):
    w, e, s, n = extent["w"], extent["e"], extent["s"], extent["n"]

    def to(width, height, pad):
        def p(lon, lat):
            x = pad + (lon - w) / (e - w) * (width - 2 * pad)
            y = pad + (n - lat) / (n - s) * (height - 2 * pad)
            return round(x, 1), round(y, 1)
        return p
    return to


def _hemisphere(v, neg, pos) -> str:
    """A coordinate as a magnitude plus its hemisphere letter, never both a sign and a letter.

    The footprint caption printed the raw signed latitude and then appended the letter, so a
    Tasmanian survey read "-43.44 degrees S": south stated twice, once as a minus and once as an S,
    which reads as a typo rather than as a coordinate."""
    return f"{abs(float(v)):.2f}&#176;{neg if float(v) < 0 else pos}"


def _extent_deg(points):
    lons = [pt[0] for pt in points]
    lats = [pt[1] for pt in points]
    return max(max(lons) - min(lons), max(lats) - min(lats)) if points else 0.0


def _minimap_height(width) -> int:
    ext = au.EXTENT
    return round(width * (ext["n"] - ext["s"]) / (ext["e"] - ext["w"]))


def _outline_paths(p) -> str:
    """The schematic coast rings and state borders, projected by `p`. Colours come from the page's
    tokens through the classes, so the geometry carries no colour of its own."""
    def path(ring, close=True):
        d = "M" + "L".join(f"{x},{y}" for x, y in (p(lo, la) for lo, la in ring))
        return d + ("Z" if close else "")
    coast = "".join(f'<path class="mm-coast" d="{path(r)}" stroke-width="1"/>' for r in au.COAST)
    borders = "".join(f'<path class="mm-line" d="{path(r, False)}" stroke-width=".8" '
                      f'stroke-dasharray="3 3"/>' for r in au.BORDERS)
    return coast + borders


def _map_panel(width, height) -> str:
    """The panel a map is drawn on: its ground and its frame, as the first element of the SVG so
    everything after it paints over it. The frame keeps a 1px stroke at any rendered size."""
    return (f'<rect class="mm-panel mm-rule" x=".5" y=".5" width="{width - 1}" '
            f'height="{height - 1}" rx="8" vector-effect="non-scaling-stroke"/>')


def au_outline_defs(width):
    """(hidden defs block, symbol id) for the outline at `width`, so a document carrying MANY
    minimaps pays for the geometry ONCE and every card references it. An entity page draws a single
    map and keeps the inline form; an index page draws one per survey, where the repeated path data
    would dominate the document. The symbol's viewBox matches the referencing minimap's exactly, so
    the projected station dots register against it without scaling."""
    height = _minimap_height(width)
    ref = f"au-outline-{width}"
    geom = _outline_paths(_proj(au.EXTENT)(width, height, 8))
    return (f'<svg width="0" height="0" aria-hidden="true" focusable="false" '
            f'style="position:absolute">'
            f'<defs><symbol id="{ref}" viewBox="0 0 {width} {height}">{geom}</symbol></defs>'
            f"</svg>"), ref


def _minimap_svg(points, *, width=230, compact=False, colours=None, labelled=False,
                 label="Survey location in Australia", outline_ref=None, locator=True) -> str:
    """The location minimap: the shared schematic outline with this survey's stations, dots
    coloured by data type in the portal's own palette (or by `colours`, the collection page's
    member-colour map). The projection is the portal collections view's own fixed-extent
    equirectangular fit, so the two surfaces draw one map. Under one degree of extent the dots
    are sub-pixel here, so only the ring renders and the footprint panel owns the dots.
    `outline_ref`: a symbol id from au_outline_defs, referenced instead of inlining the geometry.
    `locator`: whether this map is allowed to mark a single location at all. A footprint that
    gathers many surveys has no one location to mark, so the collection surfaces pass False."""
    extent = au.EXTENT
    height = _minimap_height(width)
    p = _proj(extent)(width, height, 8)
    # Both reference forms: `href` on <use> is SVG2, `xlink:href` is the SVG 1.1 spelling older
    # engines read. They cost a few hundred bytes across a whole hub page, and without the second
    # one an engine that predates SVG2 draws the dots with no coastline behind them.
    outline = (f'<use href="#{_e(outline_ref)}" xlink:href="#{_e(outline_ref)}"/>' if outline_ref
               else _outline_paths(p))
    xlink_ns = ' xmlns:xlink="http://www.w3.org/1999/xlink"' if outline_ref else ""
    # Dot size: on a compact survey the separate footprint panel carries the structure, so the
    # minimap dots are a location hint and stay small regardless of count; a state-wide survey has
    # no zoom panel, so its dots ARE the content and scale by density.
    r = 1.2 if compact else (2 if len(points) <= 60 else (1.4 if len(points) <= 200 else 1.1))
    # Below one degree the whole footprint projects to under a pixel on this continental viewBox,
    # so the dots would be an invisible smudge and the separate footprint panel owns them instead.
    dots_drawn = _extent_deg(points) >= 1
    dots = ""
    if dots_drawn:
        def col(pt):
            if colours is not None:
                return colours.get(pt[2], _TYPE_FALLBACK)
            return _TYPE_COL.get(pt[2], _TYPE_FALLBACK)

        def dot(pt):
            x, y = p(pt[0], pt[1])
            head = f'<circle cx="{x}" cy="{y}" r="{r}"'
            # A dot whose colour encodes WHICH member survey it belongs to must also say so in
            # text: colour alone is not an identifier, and the SPA's own scatter
            # has carried these titles all along. Type-coloured dots need none; the type is a
            # category the legend and the tiles already name.
            if labelled:
                return f"{head}><title>{_e(pt[2])}</title></circle>"
            return f"{head}/>"

        # `fill` and `fill-opacity` repeat identically across every dot of a run, so they ride on a
        # wrapping <g> rather than on each circle: a map carrying a thousand-station footprint pays
        # for its colour once per run instead of once per station, which is what lets a hub card
        # draw every member station inside the page's size budget. Runs rather than one group per
        # colour, because collapsing a colour globally would reorder the paint and these dots are
        # translucent. `r` stays on the circle: geometry properties do not inherit, so an r hoisted
        # onto the group would leave every circle at the default radius of zero and draw nothing.
        runs, group, fill = [], [], None
        for pt in points:
            colour = col(pt)
            if colour != fill:
                if group:
                    runs.append(f'<g fill="{fill}">{"".join(group)}</g>')
                group, fill = [], colour
            group.append(dot(pt))
        if group:
            runs.append(f'<g fill="{fill}">{"".join(group)}</g>')
        dots = f'<g class="mm-dots" fill-opacity=".9">{"".join(runs)}</g>'
    marker = ""
    # The ring is the exact complement of the dot gate: its whole job is to stand in for dots too
    # small to draw, so it is meaningful when and only when they are suppressed. Keyed off a point
    # COUNT, a ring would land on every short map, including one drawn from a sampled footprint,
    # where it marks the centroid of a continent.
    if locator and points and not dots_drawn:
        clon = sum(pt[0] for pt in points) / len(points)
        clat = sum(pt[1] for pt in points) / len(points)
        mx, my = p(clon, clat)
        # Muted ink, never the accent: the ring is a locator hint on a map, and the accent is
        # reserved for links, active states and focus. The footprint panel's scale bar takes the
        # same class, so the two map annotations read as one layer over the geography.
        marker = (f'<circle class="mm-note" cx="{mx}" cy="{my}" r="9" '
                  f'stroke-width="1.4" opacity=".75"/>')
    return (f'<svg viewBox="0 0 {width} {height}"{xlink_ns} role="img" '
            f'aria-label="{_e(label)}">'
            f'{_map_panel(width, height)}{outline}{dots}{marker}</svg>')


# The station-grid zoom, in SVG user units. The margins hold station centres clear of the frame, and
# the bottom one is the band the scale bar and its label sit in.
_ZOOM_PAD = 0.12                  # share of the width kept clear at each side
_ZOOM_TOP, _ZOOM_BOTTOM = 12, 26
_ZOOM_MIN_HEIGHT, _ZOOM_MAX_HEIGHT = 90, 320
# The least span the scale is computed for, in km, so stations on one line or in one place still
# have a finite scale.
_ZOOM_MIN_SPAN_KM = 0.05
_ZOOM_BAR_STEPS_KM = (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000)

# The WGS84 ellipsoid: its semi-major axis in km and its first eccentricity squared.
_WGS84_A_KM = 6378.137
_WGS84_E2 = 0.00669437999014


def _km_per_degree(lat) -> tuple[float, float]:
    """Kilometres in one degree of longitude and in one of latitude at `lat`, on WGS84."""
    p = math.radians(lat)
    w = 1 - _WGS84_E2 * math.sin(p) ** 2
    return (math.radians(1) * _WGS84_A_KM * math.cos(p) / math.sqrt(w),
            math.radians(1) * _WGS84_A_KM * (1 - _WGS84_E2) / w ** 1.5)


def _zoom_fit(points, width):
    """Fit the stations to the zoom panel at one scale in both directions.

    Returns:
        The panel height, the drawn units per kilometre, a (lon, lat) -> (x, y) projection, and the
        (west, east, south, north) window of degrees the whole panel shows."""
    lons = [pt[0] for pt in points]
    lats = [pt[1] for pt in points]
    mid_lon, mid_lat = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    kx, ky = _km_per_degree(mid_lat)
    span_x = max((max(lons) - min(lons)) * kx, _ZOOM_MIN_SPAN_KM)
    span_y = max((max(lats) - min(lats)) * ky, _ZOOM_MIN_SPAN_KM)
    margins = _ZOOM_TOP + _ZOOM_BOTTOM
    units_per_km = min((1 - 2 * _ZOOM_PAD) * width / span_x, (_ZOOM_MAX_HEIGHT - margins) / span_y)
    # The outer min holds the ceiling where rounding puts a height-decided fit just above it.
    height = min(_ZOOM_MAX_HEIGHT,
                 max(_ZOOM_MIN_HEIGHT, math.ceil(span_y * units_per_km + margins)))
    sx, sy = kx * units_per_km, ky * units_per_km
    cx, cy = width / 2, (_ZOOM_TOP + height - _ZOOM_BOTTOM) / 2

    def project(lon, lat):
        return round(cx + (lon - mid_lon) * sx, 1), round(cy + (mid_lat - lat) * sy, 1)
    window = (mid_lon - cx / sx, mid_lon + (width - cx) / sx,
              mid_lat - (height - cy) / sy, mid_lat + cy / sy)
    return height, units_per_km, project, window


def _segment_meets_window(a, b, window) -> bool:
    """Whether any part of the straight segment from `a` to `b` lies in the window, edges included.

    The Liang-Barsky test: each edge of the window narrows the share of the segment that can be
    inside, and the segment misses when nothing is left.

    Args:
        a, b: The ends, as (lon, lat).
        window: (west, east, south, north)."""
    west, east, south, north = window
    start, end = 0.0, 1.0
    for at, step, low, high in ((a[0], b[0] - a[0], west, east), (a[1], b[1] - a[1], south, north)):
        if step == 0:
            if not low <= at <= high:
                return False
            continue
        enter, leave = sorted(((low - at) / step, (high - at) / step))
        start, end = max(start, enter), min(end, leave)
    return start <= end


def _zoom_coast(project, window) -> str:
    """The shared outline where it crosses the zoom panel, so a coastal survey's stations sit
    against land. A segment with any part inside the window is drawn whole and the viewBox clips
    it; a panel whose window holds no coast draws nothing."""
    parts = []
    for ring in au.COAST:
        closed = list(ring) + [ring[0]]
        run = []
        for a, b in zip(closed, closed[1:]):
            if _segment_meets_window(a, b, window):
                if not run:
                    run.append(a)
                run.append(b)
            elif run:
                parts.append(run)
                run = []
        if run:
            parts.append(run)
    return "".join(
        '<polyline class="mm-line" points="'
        + " ".join(f"{x},{y}" for x, y in (project(lo, la) for lo, la in part))
        + '" stroke-width="1.2"/>' for part in parts)


def _zoom_bar(units_per_km, width, height) -> str:
    """The zoom panel's scale bar and label on their backing, or nothing where they do not fit."""
    # A round number of km close to a third of the width the stations may use.
    target = (1 - 2 * _ZOOM_PAD) * width / units_per_km / 3
    nice = min(_ZOOM_BAR_STEPS_KM, key=lambda n: abs(n - target))
    start = _ZOOM_PAD * width
    end = start + nice * units_per_km
    label = f"{nice} km"
    # 6.2 units a character covers the advance of the monospace faces at font size 10. The label
    # sits 5 units after the bar, or closer where the panel edge leaves less room.
    label_width = 6.2 * len(label)
    label_x = min(end + 5, width - label_width)
    if end > label_x:
        return ""
    y = height - 10
    # The backing keeps a coastline from running through the bar, and stops at the panel's frame.
    left, right = start - 3, min(label_x + label_width + 3, width - 1)
    return (f'<rect class="mm-panel" x="{left:.1f}" y="{y - 8}" width="{right - left:.1f}" '
            f'height="15" opacity=".85"/>'
            f'<line class="mm-note" x1="{start:.1f}" y1="{y}" '
            f'x2="{end:.1f}" y2="{y}" stroke-width="1.2"/>'
            f'<text class="mm-label" x="{label_x:.1f}" y="{y + 3.5}" '
            f'font-size="10" font-family="ui-monospace,Menlo,monospace">{label}</text>')


def _footprint_svg(points, *, width=230) -> str:
    """Draw the station-grid zoom of a compact survey, with a scale bar.

    One scale holds in both directions, so a kilometre is the same length east to west and north to
    south. The bar is exact at the footprint's mid latitude. The largest error on a panel of the
    greatest height is 7.8 per cent: east to west lengths are drawn that much too long at the bottom
    edge when the stations span 8 degrees of latitude down to 44 degrees south.

    A panel where the smallest step and its label do not fit carries no bar. The label is sized in
    user units: 10 renders at 12px or more on a 320px screen, and 9 does not."""
    height, units_per_km, project, window = _zoom_fit(points, width)
    dots = "".join(
        f'<circle cx="{x}" cy="{y}" r="2.1" fill="{_TYPE_COL.get(kind, _TYPE_FALLBACK)}"/>'
        for (x, y), kind in ((project(pt[0], pt[1]), pt[2]) for pt in points))
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Station grid detail">'
            f'{_map_panel(width, height)}{_zoom_coast(project, window)}'
            f'<g class="mm-dots">{dots}</g>{_zoom_bar(units_per_km, width, height)}</svg>')


# --------------------------------------------------------------------------- page shell

_CSS = """
  :root{
    --bg:#F2F2F1; --surface:#FFFFFF; --surface-2:#F2F3F2; --line:#CED4DA;
    --text:#333333; --muted:#6C757D; --heading:#282572; --accent:#282572; --accent-ink:#FFFFFF;
    --lpmt:#3F88C8; --bbmt:#FFC14F; --amt:#9FCB5A; --gds:#CE348A; --dot-edge:#231F20;
    --ok:#598F39; --part:#9A6B00; --no:#EA1E31; --unk:#6C757D;
    --map-bg:#DFE6E9; --map-panel:#F4F5F4; --map-line:#CED4DA; --coast-fill:#FFFFFF; --coast-line:#9AA0A6;
    --shadow:0 1px 3px rgba(35,31,32,.12);
    --mono:ui-monospace,'SF Mono','Cascadia Mono','Consolas',monospace;
    --sans:'Libre Franklin',Inter,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
    color-scheme:light;
  }
  body{margin:0;min-height:100vh;display:flex;flex-direction:column;background:var(--bg);color:var(--text);font:16px/1.55 var(--sans)}
  main{max-width:840px;width:min(100% - 2.5rem,840px);margin:0 auto;padding:1.6rem 1.25rem 2.2rem;flex:1 0 auto}
  @media(min-width:1180px){main{max-width:1120px;width:min(100% - 2.5rem,1120px)}}
  a{color:var(--accent)}
  code{overflow-wrap:anywhere}
  a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:2px}
  h1{color:var(--heading);font-size:1.7rem;margin:.5rem 0 .3rem}
  h2{color:var(--heading);font-size:1.12rem;margin:1.7rem 0 .5rem}
  h3{color:var(--heading);font-size:1rem;margin:1.2rem 0 .4rem}
  .crumb{font-size:.85rem;opacity:.8}
  .crumb a{opacity:1}
  .pagenav{display:flex;gap:.6rem;margin:.2rem 0 .6rem}
  .navbtn{background:var(--surface);border:1px solid var(--line);border-radius:6px;color:var(--text);font-size:.85rem;padding:.35rem .9rem;text-decoration:none}
  .navbtn.map{color:var(--accent)}
  .cite{background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:.7rem .9rem;font-size:.88rem;margin:1rem 0}
  .cite summary{cursor:pointer;color:var(--heading);font-weight:600}
  .cite p{margin:.6rem 0 0}
  .cite code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.78rem;color:var(--text)}
  .citeack{color:var(--muted);font-size:.82rem}
  .embargo{background:var(--surface-2);border:1px solid var(--part);border-radius:6px;padding:.6rem .9rem;margin:.8rem 0;color:var(--text);font-size:.9rem}
  .idxchip{font-size:.75rem;text-transform:uppercase;letter-spacing:.07em;background:var(--surface-2);border:1px solid var(--line);border-radius:3px;padding:.05rem .4rem;color:var(--muted)}
  .typebadge{display:inline-block;font-size:.75rem;font-weight:600;letter-spacing:.07em;background:var(--surface-2);border:1px solid var(--line);border-radius:4px;padding:.12rem .5rem;color:var(--text);vertical-align:middle;margin-left:.55rem}
  .lede{font-size:1.05rem;max-width:70ch;margin:.7rem 0 1rem}
  .prose{max-width:70ch}
  /* The collection page reads at the width of its own hero map, not the 70ch measure the survey pages
     keep: a narrower column under a wider graphic reads as a mistake. One token carries the map
     width so the two cannot drift; .prose is shared with the survey pages and is NOT widened. */
  main{--collw:820px;--railw:230px;--railgap:1.2rem}
  .collprose{max-width:min(var(--collw), 100% - var(--railgap) - var(--railw))}
  @media(max-width:860px){.collprose{max-width:var(--collw)}}
  .hero{display:grid;grid-template-columns:minmax(0,2fr) minmax(180px,1fr);gap:1.2rem;align-items:start;margin:.8rem 0}
  .hero-maps{display:grid;grid-template-columns:1fr;gap:.6rem;max-width:520px}
  .hero-maps.two{max-width:none;grid-template-columns:1fr 1fr;align-items:start}
  .hero-maps svg{width:100%;height:auto;display:block}
  .hero-maps .mapcap{grid-column:1/-1}
  .herofacts{display:flex;flex-direction:column;gap:.55rem}
  .mapcap{font-size:.75rem;color:var(--muted);font-family:ui-monospace,Menlo,monospace}
  @media(max-width:760px){.hero-maps.two{grid-template-columns:1fr}}
  @media(max-width:640px){.hero{grid-template-columns:1fr}}
  .mm-panel{fill:var(--map-panel)}
  .mm-rule{stroke:var(--map-line)}
  .mm-coast{fill:var(--coast-fill);stroke:var(--coast-line)}
  .mm-line{fill:none;stroke:var(--coast-line)}
  .mm-dots{stroke:var(--dot-edge);stroke-width:.3}
  .mm-note{fill:none;stroke:var(--muted)}
  .mm-label{fill:var(--muted)}
  .cstats{display:flex;flex-wrap:wrap;gap:.6rem;margin:1rem 0}
  .cstat{background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:.55rem .9rem;min-width:96px}
  .cnum{color:var(--heading);font-size:1.15rem;font-weight:650;font-variant-numeric:tabular-nums}
  .clab{color:var(--muted);font-size:.75rem;text-transform:uppercase;letter-spacing:.07em}
  dl{display:grid;grid-template-columns:max-content 1fr;gap:.25rem 1rem;margin:1rem 0}
  dt{color:var(--muted)}
  dd{margin:0}
  .lvl{background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:.7rem .9rem;margin:.6rem 0}
  .lvlhead{display:flex;align-items:center;gap:.6rem;margin-bottom:.35rem}
  .lvlbadge{font-family:ui-monospace,Menlo,monospace;font-size:.75rem;font-weight:600;background:var(--surface-2);border:1px solid var(--line);border-radius:4px;padding:.1rem .45rem;color:var(--accent)}
  .lvlname{color:var(--heading);font-weight:600;font-size:.95rem}
  .dtbl{border-collapse:collapse;font-size:.88rem;font-variant-numeric:tabular-nums;width:100%}
  .dtbl th{text-align:left;color:var(--muted);font-weight:600;padding:.24rem .8rem .24rem 0;border-bottom:1px solid var(--line)}
  .dtbl td{padding:.24rem .8rem .24rem 0;border-bottom:1px solid var(--line)}
  .dtbl tr:last-child td{border-bottom:none}
  .dtbl td:nth-child(2){font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.78rem;color:var(--muted)}
  .lvlcover{margin:.2rem 0;font-size:.9rem}
  .lvlhost{margin:.15rem 0;font-size:.82rem;color:var(--muted)}
  .lvlact{margin:.45rem 0 .1rem;font-size:.9rem}
  .opset dl{margin:.4rem 0}
  .opattr{color:var(--muted);font-size:.85rem}
  .opstations{font-size:.85rem;font-variant-numeric:tabular-nums}
  .tscroll{overflow-x:auto}
  .integrity{margin:.5rem 0 .1rem;font-size:.82rem}
  .integrity summary{cursor:pointer;color:var(--muted)}
  .shacell{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.75rem;color:var(--muted);word-break:break-all}
  .tspath{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.75rem;color:var(--muted);word-break:break-all}
  .collmap{position:relative;margin:1rem 0 .4rem;max-width:var(--collw)}
  .collmap svg{width:100%;height:auto;display:block}
  .collmark{position:absolute;left:14px;bottom:14px;height:28px;width:auto;opacity:.82;pointer-events:none}
  @media(max-width:640px){.collmark{left:9px;bottom:9px;height:20px}}
  .colllegend{font-size:.78rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:.4rem .9rem;margin:.2rem 0 1rem}
  .collhero{display:grid;grid-template-columns:minmax(0,1fr) minmax(190px,230px);gap:1.2rem;align-items:start}
  .collhero .cstats{flex-direction:column;margin:1rem 0 0}
  @media(max-width:860px){.collhero{grid-template-columns:1fr;gap:0}.collhero .cstats{flex-direction:row}}
  .memlist{display:flex;flex-direction:column;gap:.5rem;margin:.6rem 0 1rem}
  .mem{border-bottom:1px solid var(--line);padding-bottom:.5rem}
  .mem:last-child{border-bottom:none}
  .memt{margin:0 0 .1rem;font-size:.98rem;font-weight:650}
  .memfacts{margin:0;font-size:.84rem;color:var(--muted);font-variant-numeric:tabular-nums}
  .run{background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:.7rem .9rem;margin:.6rem 0}
  .run dl{margin:.3rem 0 .6rem}
  .runid{color:var(--heading);font-size:.95rem;margin:0}
  .doi{font-size:.8rem;color:var(--muted);margin-top:.35rem}
  .doi a{color:var(--accent)}
  .people{display:flex;flex-direction:column;gap:.35rem;margin:.6rem 0;font-size:.88rem}
  .person{display:flex;flex-wrap:wrap;align-items:baseline;gap:.5rem}
  .orcid{font-family:ui-monospace,Menlo,monospace;font-size:.75rem;color:var(--accent)}
  .rolechip{font-size:.75rem;background:var(--surface-2);border:1px solid var(--line);border-radius:3px;padding:.05rem .4rem;color:var(--muted)}
  .pub{font-size:.88rem;margin:.4rem 0}
  .pub i{color:var(--muted)}
  .stbl{border-collapse:collapse;width:100%;font-size:.82rem;font-variant-numeric:tabular-nums}
  .stbl th{text-align:left;color:var(--muted);font-weight:600;padding:.3rem .5rem .3rem 0;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--surface)}
  .stbl td{padding:.2rem .5rem .2rem 0;border-bottom:1px solid var(--line)}
  .stbl th:first-child,.stbl td:first-child{position:sticky;left:0;background:var(--surface);z-index:2;padding-left:.2rem}
  .stbl th:first-child{z-index:3}
  .stbl td:nth-child(2),.stbl td:nth-child(3),.stbl td:nth-child(4),.stbl td:nth-child(5){font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.76rem}
  .pidcell,.pidcell a{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.75rem;color:var(--accent)}
  .ts-y{color:var(--ok);font-family:ui-monospace,Menlo,monospace;font-size:.76rem}
  .ts-n{color:var(--muted)}
  .scroll{max-height:360px;overflow:auto;background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:0 .8rem}
  ul{padding-left:1.2rem}
  header.site{display:flex;align-items:center;line-height:normal;gap:12px 16px;padding:8px 18px;background:var(--surface);border-bottom:1px solid var(--line);flex-wrap:wrap;font-family:var(--sans)}
  header.site,header.site *{box-sizing:border-box}
  .hzone{display:flex;align-items:center;gap:12px;min-width:0;flex-wrap:wrap}
  .hleft{flex:1 1 0;min-width:0}
  .hcenter{flex:0 1 auto;justify-content:center;gap:6px}
  .hright{flex:1 1 0;min-width:0;justify-content:flex-end;gap:0}
  .brandmark{height:36px;width:36px;display:block;flex:none}
  .wordmark{font-family:'Calibre',var(--sans);font-weight:300;font-size:24.5px;letter-spacing:.02em;line-height:1;color:var(--heading);text-decoration:none}
  .wordmark b{font-weight:900}
  .tagline{color:var(--muted);font-size:14px;white-space:nowrap;min-width:0;overflow:hidden;text-overflow:ellipsis}
  header.site nav{display:flex;gap:6px;flex-wrap:wrap}
  header.site nav a{flex:1;min-width:112px;min-height:40px;display:flex;align-items:center;justify-content:center;background:var(--surface-2);border:1px solid var(--line);color:var(--text);font-size:14px;font-weight:600;padding:0 16px;border-radius:5px;text-decoration:none}
  header.site nav a:hover{border-color:var(--accent)}
  header.site nav a.active{color:var(--accent-ink);background:var(--accent);border-color:var(--accent)}
  .about{color:var(--accent);font-size:13px;text-decoration:none;border:1px solid var(--line);padding:6px 11px;border-radius:4px;white-space:nowrap}
  .about:hover{border-color:var(--accent)}
  .counts{font-family:ui-monospace,Menlo,monospace;font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums}
  .counts b{color:var(--text)}
  @media (max-width:900px){:root header{flex-wrap:nowrap;gap:8px;height:calc(52px + env(safe-area-inset-top,0px));padding:env(safe-area-inset-top,0px) 8px 0 16px}.hleft{flex:0 0 auto}.hcenter{flex:1 1 auto;justify-content:flex-end;flex-wrap:nowrap}.hright,.hcenter .about,:root header nav button#navMap.active{display:none}:root header nav{flex-wrap:nowrap;gap:4px;min-width:0;overflow-x:auto;scrollbar-width:none}:root header nav a,:root header nav button{flex:0 0 auto;min-width:44px;min-height:44px;padding:0 8px;font-size:12px}}
  /* One rule set with portal/index.html's footer, held by portal/tests/test_footer_regions.py, so
     nothing here is tuned for this tier alone. The equal zero-basis side zones and the queries on
     the footer's own width are load-bearing. It is sticky rather than fixed, so it keeps its place
     in flow; its z-index clears a station table's frozen first column, and below 560px it returns
     to flow. */
  footer{display:flex;flex-wrap:wrap;align-items:center;gap:4px 18px;padding:7px 18px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted);line-height:1.5;container-type:inline-size;position:sticky;bottom:0;background:var(--surface);z-index:3}
  footer a{color:var(--accent);text-decoration:none}
  .fleft{flex:1 1 0;min-width:0}
  .fcenter{flex:0 1 auto;min-width:0;text-align:center;font-weight:700}
  .fright{flex:1 1 0;min-width:0;display:flex;justify-content:flex-end;align-items:center;gap:14px}
  .orglockup{display:inline-block;line-height:0;margin:-5.625px 0}
  .orglockup img{height:30px;width:auto;max-width:100%;object-fit:contain}
  .fabout{display:none}
  @media (max-width:900px){.fabout{display:inline;margin-left:18px}}
  @container (max-width:1421px){.fcenter{order:1;flex:1 1 100%}}
  @container (max-width:520px){.fzone{order:0;flex:1 1 100%;text-align:left}}
  @media (max-width:560px){footer{position:static}}
  @media (pointer:coarse){body{padding-left:env(safe-area-inset-left,0px);padding-right:env(safe-area-inset-right,0px)}footer{padding-bottom:max(7px,env(safe-area-inset-bottom,0px))}}
"""


# The index pages' own rules, appended to _CSS for those two documents only (the entity pages stay
# byte-identical). One card grammar for both hubs: a small map, a linked title, one facts line.
#
# The hub column is WIDER than the entity pages' reading measure and narrower than their wide-screen
# one: a hub is scanned, not read, so 840px is tight, and a card stretched the full 1120px stops
# being a card. Both the base rule and the wide-screen media query are restated here, because
# _INDEX_CSS is appended AFTER _CSS and a media query only loses to another media query.
#
# The stretched link: the whole card is one destination, so the whole card is the target, but the
# TITLE stays the single real anchor and an inset ::after does the covering. That keeps the
# accessibility tree honest (one link, one accessible name) where a card wrapped in an anchor would
# read its map, its facts line and its licence as part of the link text, and it keeps buttons out of
# rows entirely (the hierarchy is catalogue -> survey -> data, and a row is not an action).
_INDEX_CSS = """
  main{max-width:920px;width:min(100% - 2.5rem,920px)}
  @media(min-width:1180px){main{max-width:920px;width:min(100% - 2.5rem,920px)}}
  .idxlede{max-width:62ch;margin:.2rem 0 .1rem}
  .idxsum{color:var(--muted);font-size:.92rem;font-variant-numeric:tabular-nums;margin:.2rem 0 .2rem}
  .idxact{font-size:.9rem;margin:.2rem 0 1.1rem}
  .idxctl{display:flex;flex-wrap:wrap;gap:.5rem .8rem;align-items:end;margin:.9rem 0 .2rem}
  .idxctl label{display:flex;flex-direction:column;gap:.15rem;font-size:.78rem;color:var(--muted)}
  .idxctl .idxq{flex:1 1 16rem}
  .idxctl input,.idxctl select{font:inherit;font-size:.9rem;color:var(--text);background:var(--surface-2);border:1px solid var(--line);border-radius:6px;padding:.35rem .55rem;min-width:0}
  .idxctl input:focus-visible,.idxctl select:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
  @media (pointer:coarse){.idxctl input,.idxctl select{font-size:16px}}
  @media (max-width:760px){.idxctl label{min-width:0;max-width:100%}.idxctl select{max-width:100%}}
  .idxctl .idxshown{flex:1 0 100%;margin:.2rem 0 .4rem;font-size:.85rem;color:var(--muted);font-variant-numeric:tabular-nums}
  .idxctl .idxshown a{margin-left:.6rem}
  .idxlist{display:flex;flex-direction:column;gap:.7rem;margin:0 0 1rem}
  .idxcard{position:relative;display:grid;grid-template-columns:115px 1fr;gap:.9rem;align-items:start;background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:.7rem .9rem}
  .idxcard svg{width:100%;height:auto;display:block}
  .idxcard:hover,.idxccard:hover{background:var(--surface-2);border-color:var(--accent)}
  .idxt{color:var(--heading);font-size:1rem;font-weight:650;margin:0 0 .15rem}
  .idxt a{text-decoration:none}
  .idxt a::after{content:"";position:absolute;inset:0;border-radius:4px}
  .idxgo{position:absolute;right:.9rem;bottom:.7rem;color:var(--accent);opacity:0}
  .idxcard:hover .idxgo{opacity:1}
  .idxorg{font-size:.82rem;margin:0 0 .3rem}
  .idxorgn{color:var(--text)}
  .idxloc{color:var(--muted)}
  .idxfacts{font-size:.82rem;margin:0;font-variant-numeric:tabular-nums}
  .sep{padding:0 .4em}
  .idxdoi{font-family:ui-monospace,Menlo,monospace;font-size:.75rem;background:var(--surface-2);border:1px solid var(--line);border-radius:3px;padding:.05rem .4rem;color:var(--accent)}
  .idxgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:1rem;margin:0 0 1rem}
  .idxccard{position:relative;background:var(--surface);border:1px solid var(--line);border-radius:4px;box-shadow:var(--shadow);padding:.9rem 1rem}
  .idxccard svg{width:100%;height:auto;display:block;margin:.5rem 0}
  .idxccard .idxact{margin:.2rem 0 0}
  .idxccard .idxact a{position:relative;z-index:1}
  .idxdesc{font-size:.85rem;margin:.4rem 0 .5rem}
  @media(max-width:640px){.idxcard{grid-template-columns:1fr}}
"""


# The three application tabs, in the order the SPA states them: (element id, label, destination).
# The ids are the SPA's own, so the two headers stay comparable element for element the way the
# portal's static-page chrome already is.
_NAV_TABS = (("navMap", "Map", "/"),
             ("navSurveys", "Surveys", "/surveys"),
             ("navCollections", "Collections", "/collections"))


def _site_header(active="") -> str:
    """The ONE header, everywhere: portal/index.html's header with the tabs rendered as links.

    Left is the AuScope mark, then the AusMT wordmark linking the root, set at the AuScope logo's
    own proportions scaled to a 36px mark: the zone's 12px gap from mark to name, a cap height 0.48
    of the mark, and "Aus" heavy against a light "MT" as "Au" is heavy against "Scope". The centre
    carries the three filled application tabs with the CURRENT page's tab in the active state, and
    About beside them as the smaller outlined supporting control. The right zone is the tagline,
    the same on every page; a page's contextual status rides the footer instead.

    THE FETCHED ASSET IS NAMED. The mark is one same-origin file, the AuScope brand kit's vector
    icon in the kit's colours, drawn 36px square. It is served by the portal image beside these
    pages: not a build-time read and not an external fetch. engine/tests/test_index_pages.py holds
    the header's src allow-list to that file.

    THE WORDMARK'S FAMILY. 'Calibre' leads the wordmark's stack because AuScope's licence covers
    this site. No sheet declares an @font-face for it, so a reader without the face installed sees
    the --sans stack the rest of the header is set in.

    VERSION SKEW. /vendor/* and /src/* are served from the portal image and the pages tree from the
    data volume, so the two can be a deploy apart. A pages tree that names a file the running image
    does not serve renders alt text in place of an image, so the portal image goes out first, and
    /vendor/auscope/auscope-mark.svg (every header's mark and the collection figure's corner mark)
    and /vendor/auscope-ncris-colour.png (every footer's lock-up) each answering 200 is the check
    before the pages tree is swapped.

    The identity block sits inside the zero-basis .hleft zone, so it cannot move the centre tab
    group: a zero-basis side hands its leftover space out evenly whatever it holds
    (portal/tests/test_header_geometry_parity.py). The mark, the tagline and the About control
    are each one unbroken literal, because that pin reads this emitter against portal/index.html's
    header, element for element."""
    tabs = "".join(
        f'      <a id="{i}" href="{h}"' + (' class="active"' if i == active else "") + f">{lbl}</a>\n"
        for i, lbl, h in _NAV_TABS)
    return ('<header class="site">\n'
            '  <div class="hzone hleft">\n'
            '    <img class="brandmark" src="/vendor/auscope/auscope-mark.svg" alt="AuScope" width="36" height="36">\n'
            '    <a class="wordmark" href="/"><b>Aus</b>MT</a>\n'
            '  </div>\n'
            '  <div class="hzone hcenter">\n'
            '    <nav>\n'
            f'{tabs}'
            '    </nav>\n'
            '    <a class="about" href="/about.html">About</a>\n'
            '  </div>\n'
            '  <div class="hzone hright"><div class="tagline">Magnetotelluric Data Discovery &amp; Access</div></div>\n'
            "</header>\n")


# The catalogue document the footer hands over, on every page and on both surfaces. MTCAT is the
# machine-readable form of the whole corpus, so it is the one target a site-wide footer can promise.
_MTCAT_HREF = "/data/mtcat.json"


def _site_footer(status="") -> str:
    """The site's ONE footer, three regions, the same on every page in this tier and on the SPA.

    The left link is the catalogue itself, not the machine-readable document for the page a reader
    is standing on: a per-page document belongs in the body, and a survey and a station page each
    carry their own record under "Identifiers and provenance". The arrow is the leaves-this-page one,
    because the link hands over a JSON document rather than another page of the site. It takes no
    target, so a new tab means one thing in this footer: the link leaves AusMT.

    The centre states who enables AusMT and carries the licence note. The organisation's name is the
    only link in the line, to https://www.auscope.org.au, and the address is never printed as text.
    The build identity is not printed here; build_provenance.json and /about.html carry it.

    The right region is the page's contextual `status`, then the AuScope and NCRIS lock-up, so the
    lock-up sits at the bottom right of every page in this tier. The status is what the page can
    actually state (the surveys hub's catalogue counts) and is empty elsewhere, because a counter
    that cannot count the page it is on is decoration pretending to be data. The lock-up is the
    brand kit's colour PNG, linking the same address as the centre's name, so the footer carries two
    anchors to it. engine/tests/test_index_pages.py holds the footer's src allow-list to that file.
    Its rules draw it 30px tall, and a negative block margin makes its margin box one footer text
    line (12.5px at line-height 1.5), so the lock-up never sets a row's height and the sticky footer
    is as tall as its text makes it. The footer carries no control.

    Both anchors to the parent organisation open in a new tab and hand the opened page no handle
    on this one: target="_blank" grants window.opener, from which the opened document could
    navigate the tab it came from, and noreferrer keeps a reader's path through the catalogue out
    of a third party's logs.

    IT IS WRITTEN AFTER </main>, as the page's own bottom edge rather than the reading column's: a
    footer inside main is not a contentinfo landmark, and set in the 840px measure it could not hold
    the bold acknowledgement on one line at any viewport. The rules that keep it on screen are in
    _CSS beside the ones that lay its regions out.

    The left zone ends with an About link to the header's own address, drawn only at 900px and
    narrower, where the phone header hides the header's About; the rule pair is the static pages'."""
    return ("\n<footer>\n"
            f'<div class="fzone fleft"><a href="{_MTCAT_HREF}">MTCAT JSON {_ARROW_OUT}</a>'
            '<a class="fabout" href="/about.html">About</a></div>\n'
            '<div class="fzone fcenter">AusMT is enabled by '
            '<a href="https://www.auscope.org.au" target="_blank" '
            'rel="noopener noreferrer">AuScope</a> &#183; '
            "Data licences vary by survey</div>\n"
            f'<div class="fzone fright">{status}'
            '<a class="orglockup" href="https://www.auscope.org.au" target="_blank" rel="noopener noreferrer"><img src="/vendor/auscope-ncris-colour.png" alt="AuScope and NCRIS" width="1919" height="325"></a></div>\n'
            "</footer>\n")


def _shell(*, title, description, canonical, body, jsonld=None, noindex=False,
           og_image=None, base="", extra_css="", nav="",
           status="", scripts=()) -> str:
    # `jsonld` is ONE node or a list of nodes, emitted in order as one script element each. Order is
    # load-bearing: the entity node stays first on every page that carries one, so anything reading
    # "the page's structured data" gets the record the page is about and not its breadcrumb. A
    # @graph wrapper collapses the two into a node no first-block reader can follow.
    nodes = [n for n in (jsonld if isinstance(jsonld, list) else [jsonld]) if n]
    ld = "".join(f'<script type="application/ld+json">{_jsonld(n)}</script>\n' for n in nodes)
    # noindex: the page exists for the URL contract and for humans following published links, but
    # is deliberately kept out of the search index (station pages: thousands of templated
    # documents would read as thin content at scale and dilute the survey/collection pages that
    # carry the ranking).
    robots = '<meta name="robots" content="noindex">\n' if noindex else ""
    # An empty description is stated as absence, not as an empty string: a crawler reading
    # content="" is told the page has no summary, where a missing tag lets it build one from the
    # document. Every og description below rides the same value, so the two can never disagree.
    desc_meta = f'<meta name="description" content="{_e(description)}">\n' if description else ""
    og_desc = f'<meta property="og:description" content="{_e(description)}">\n' if description else ""
    tw_desc = f'<meta name="twitter:description" content="{_e(description)}">\n' if description else ""
    # Scripts are external files by URL, at the end of the body: the pages are served under a CSP
    # whose script-src is 'self' alone, so an inline block here would never run.
    scripts_html = "".join(f'<script src="{_e(s)}"></script>\n' for s in (scripts or ()))
    # Link previews: crawlers resolve nothing relative, so og:url/og:image are absolute.
    image = og_image or (f"{base}/vendor/social-card.png" if base else None)
    og = ""
    if image:
        og = (f'<meta property="og:type" content="website">\n'
              # The SITE's name, not the publisher's. Every page states it, station pages included:
              # a preview card that names the wrong site is wrong wherever it is shared, and the
              # station pages are exactly the ones an inbound link is most likely to land on.
              f'<meta property="og:site_name" content="{_SITE_NAME}">\n'
              f'<meta property="og:title" content="{_e(title)}">\n'
              f"{og_desc}"
              f'<meta property="og:url" content="{_e(canonical)}">\n'
              f'<meta property="og:image" content="{_e(image)}">\n'
              # X, Slack and Teams read the twitter namespace before falling back to og:*, so a
              # consumer reading only that namespace found an image with no title. The mirrors are
              # spent from the SAME strings the og tags take, so neither surface can go stale alone.
              f'<meta name="twitter:card" content="summary_large_image">\n'
              f'<meta name="twitter:title" content="{_e(title)}">\n'
              f"{tw_desc}"
              f'<meta name="twitter:image" content="{_e(image)}">\n')
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">\n'
        f"{robots}"
        f"<title>{_e(title)}</title>\n"
        f"{desc_meta}"
        f'<link rel="canonical" href="{_e(canonical)}">\n'
        # ICON LINKS. Three same-origin portal paths, absolute because a page served at
        # /surveys/<slug> cannot resolve a relative vendor path, and root-anchored on /favicon.ico
        # because a browser that reads no SVG icon link asks the site root for that name. The block
        # is the one every portal document carries, href for href.
        '<link rel="icon" href="/favicon.ico" sizes="any">\n'
        '<link rel="icon" href="/vendor/favicon.svg" type="image/svg+xml">\n'
        '<link rel="apple-touch-icon" href="/vendor/auscope/icon-180.png">\n'
        f"{og}"
        f"{ld}"
        f"<style>{_CSS}{extra_css}</style>\n</head>\n<body>\n"
        f"{_site_header(nav)}"
        "<main>\n"
        f"{body}"
        "</main>\n"
        f"{_site_footer(status)}"
        f"{scripts_html}"
        "</body>\n</html>\n"
    )


def _survey_year_bounds(sm_doc, smeta):
    """(year_start, year_end) as the survey record states them, the coverage block first and the
    catalogue row second; None where neither states a year."""
    cov = ((sm_doc or {}).get("dates") or {}).get("coverage") or {}
    y0 = cov.get("year_start") or (smeta or {}).get("year_start")
    y1 = cov.get("year_end") or (smeta or {}).get("year_end")
    return (y0 or None, y1 or None)


def _survey_years(sm_doc, smeta):
    y0, y1 = _survey_year_bounds(sm_doc, smeta)
    if y0 and y1:
        return f"{y0}" if y0 == y1 else _range(y0, y1)
    return str(y0 or y1 or "")


def _collection_coverage(coll) -> str:
    """A collection's temporal coverage, from the collection record's OWN fields.

    A collection still taking members has no end year to give, so its coverage is open-ended; one
    that makes no such claim states its start alone, because a closed range needs an end year the
    record does not hold and the date it was last maintained is not one. No start year, no line."""
    start = (coll or {}).get("start_year")
    if not start:
        return ""
    return _range(start, "present") if (coll or {}).get("status") == "active" else f"from {start}"


def _station_points(docs):
    """[(lon, lat, type)] for every station whose served document discloses a position."""
    pts = []
    for doc in docs:
        loc = doc.get("location") or {}
        if loc.get("lat") is not None and loc.get("lon") is not None:
            pts.append((float(loc["lon"]), float(loc["lat"]),
                        ((doc.get("data") or {}).get("type"))))
    return pts


def _run_summary(docs):
    """(sample rates set, dipole lengths list) across the survey's published runs."""
    rates, dipoles = set(), []
    for doc in docs:
        for run in doc.get("runs") or []:
            if run.get("sample_rate_hz"):
                rates.add(run["sample_rate_hz"])
            for ch in run.get("channels") or []:
                if ch.get("component", "").startswith("e") and ch.get("dipole_length_m"):
                    dipoles.append(float(ch["dipole_length_m"]))
    return rates, dipoles


def _person_rows(contributors):
    """Contributors grouped by (name, orcid), roles in first-seen order, names as initials."""
    order, roles, orcids = [], {}, {}
    for c in contributors or []:
        name = (c or {}).get("name") or ""
        if not name:
            continue
        key = name
        if key not in roles:
            order.append(key)
            roles[key] = []
            orcids[key] = (c or {}).get("orcid")
        role = _ROLE_LABELS.get((c or {}).get("role") or "", (c or {}).get("role"))
        if role and role not in roles[key]:
            roles[key].append(role)
    rows = []
    for name in order:
        chips = "".join(f'<span class="rolechip">{_e(r)}</span>' for r in roles[name])
        orcid = (f'<a class="orcid" href="https://orcid.org/{_e(orcids[name])}">{_e(orcids[name])}</a>'
                 if orcids[name] else "")
        rows.append(f'<div class="person"><span>{_e(_initials(name))}</span>{orcid}{chips}</div>')
    return rows


def _ts_survey_rows(slug, ts_access, station_docs=None):
    """{level key: {aid: row}} for one survey, from the served register.

    Membership is the documented ausmt_id prefix test, `au.<slug>.` (the API reference states it as
    the way to filter by slug), not a split on dots with a component count. The count form dropped
    every row of a survey whose slug contains a dot, and dropped the variant ids that carry a fourth
    component, both silently. Given the survey's station documents, a row whose station the page
    does not serve is dropped too: the card, the dialog and the hand-off document then rest on one
    predicate, so a page never advertises a document the build did not write."""
    prefix = f"au.{slug}."
    served = ({str((d or {}).get("ausmt_id")) for d in station_docs}
              if station_docs is not None else None)
    out: dict = {}
    for aid, levels in (ts_access or {}).items():
        if not str(aid).startswith(prefix):
            continue
        if served is not None and str(aid) not in served:
            continue
        for level, row in (levels or {}).items():
            out.setdefault(level, {})[aid] = row
    return out


def fetch_handoff_document(*, slug, label, smeta, station_docs, ts_access, base):
    """The survey's hand-off document, or None when no station of the survey has a routed row.

    EXACTLY the document the SPA's exports.js tsHandoffDocument writes for the same survey over the
    same register (its `generated` stamp left out, so an unchanged rebuild writes the same bytes):
    the note, the scope, the collection, then one row per routed station with its levels in the
    vocabulary's order. Each url is the AusMT /go/ts/ route on the site base, which the front door
    answers with a 302 to the archive; archive_url_comment is that archive address, for reference.
    Pinned to contract/fetch_handoff.json from both trees. Membership is the au.<slug>. prefix,
    as _ts_survey_rows uses it."""
    prefix = f"au.{slug}."
    base = str(base or "").rstrip("/")
    rows = []
    asked = 0
    version = (smeta or {}).get("version") or None
    for doc in sorted(station_docs or [], key=lambda d: str((d or {}).get("ausmt_id") or "")):
        aid = str((doc or {}).get("ausmt_id") or "")
        if not aid.startswith(prefix):
            continue
        asked += 1
        station = aid[len(prefix):]
        levels = (ts_access or {}).get(aid) or {}
        out = []
        for level_key, _badge, _name in _TS_LEVELS:
            row = levels.get(level_key)
            if not row:
                continue
            url_path = str(row.get("url_path") or "")
            out.append({
                "level": level_key,
                "url": f"{base}/go/ts/{quote(slug, safe='')}/{quote(station, safe='')}/{quote(level_key, safe='')}",
                "bytes": row.get("bytes") or None,
                "filename": url_path.rsplit("/", 1)[-1],
                "archive_url_comment": stcheck.ts_access_url(url_path),
            })
        if not out:
            continue
        rows.append({"ausmt_id": aid, "station": station, "survey": label, "slug": slug,
                     "survey_version": version, "levels": out})
    if not rows:
        return None
    return {
        "note": TS_HANDOFF_NOTE,
        "scope": {"stations": asked, "levels": "all"},
        "time_series_collection": {"name": TS_COLLECTION["name"], "doi": TS_COLLECTION["doi"],
                                   "landing": "https://doi.org/" + TS_COLLECTION["doi"]},
        "stations": rows,
    }


def _related_by_identifies(smeta):
    out = {}
    for row in (smeta or {}).get("related_identifiers") or []:
        key = (row or {}).get("identifies")
        if key and key not in out:
            out[key] = row
    return out


# The AusMT access acknowledgement. It is a SEPARATE statement from the citation and is never
# folded into it: providing access does not make AusMT the cited object.
#
# ONE WORDING, not one per surface. about.html carries the same sentence as the block a reader is
# asked to copy, and portal/tests/test_about_copy_batch.py holds the two equal by reading this
# constant, so a change here that the page does not follow fails the portal workflow rather than
# shipping two versions of one statement.
_ACKNOWLEDGEMENT = (
    "Magnetotelluric transfer functions were accessed through AusMT, Australia's Magnetotelluric "
    "Data Portal (https://ausmt.auscope.org.au), enabled by AuScope and the Australian Government "
    "via the National Collaborative Research Infrastructure Strategy (NCRIS).")

# The related-identifier scopes that name THIS SURVEY RECORD rather than something near it. Only
# `entire` qualifies. A collection row names the parent, a raw_packed row names the time-series
# archive, a level3 row names a derived model and a level2 row names the published transfer-function
# PRODUCT: each is a resource of the survey, not the survey, and survey-level and resource-level
# citation stay separate. Promoting a product identifier would print it
# under the survey's own authors and publisher, which asserts a citation neither layer states.
_SELF_IDENTIFIES = ("entire",)


def _citation_locator(smeta, access_url):
    """The locator slot of the formatted citation, SOURCE-LED and SCOPE-BOUND.

    A citation identifies the dataset as persistently and specifically as the source allows. Where
    the survey's own record carries a persistent identifier FOR ITSELF, that identifier is the
    locator. The AusMT page URL is used only where the record carries none, and then as the access
    route rather than as a claim that the AusMT page is the object being cited.

    Two rows claiming the same self-identifying scope are not a tie to break. Row order in a curated
    YAML file is not a curation decision, so an ambiguous record promotes nothing and keeps the
    access route: an absent preferred citation means AusMT asserts none, which is true and useful,
    where an arbitrary pick is neither. Naming one target among several is a curation act belonging
    in a curator-declared preferred identifier."""
    doi = _doi_url((smeta or {}).get("doi"))
    if doi:
        return doi
    pid = str((smeta or {}).get("pid") or "").strip()
    if pid.startswith(("http://", "https://")):
        return pid
    for key in _SELF_IDENTIFIES:
        rows = [row for row in (smeta or {}).get("related_identifiers") or []
                if (row or {}).get("identifies") == key]
        if not rows:
            continue
        url = _doi_url(rows[0].get("identifier")) if len(rows) == 1 else None
        return url or access_url
    return access_url


# The two citation slots a page marks up; every other slot prints as plain text.
_CITATION_MARKUP = {"title": "<i>{}</i>", "locator": "<code>{}</code>"}


def _citation_slots(smeta, org, title, url) -> list:
    """The formatted citation as (slot, text) pairs in print order, the locator last.

    Empty where the record names neither an author nor a title: no citation is then asserted."""
    c = (smeta or {}).get("cite") or {}
    if not (c.get("au") or c.get("ti")):
        return []
    slots = [("author", _initials(c["au"]) if c.get("au") else org)]
    if c.get("yr"):
        slots.append(("year", f"({c['yr']}):"))
    slots.append(("title", f"{c.get('ti') or title}."))
    if c.get("ve"):
        slots.append(("version", f"Version {c['ve']}."))
    if c.get("pb"):
        slots.append(("publisher", f"{c['pb']}."))
    slots.append(("locator", _citation_locator(smeta, url)))
    return slots


def citation_text(smeta, org, title, url) -> str:
    """The survey's citation as one plain line, word for word what its page prints.

    Args:
        smeta: The survey's served metadata, as the page reads it.
        org: The organisation printed where the record names no author.
        title: The survey's display name, printed where the record names no title.
        url: The survey page's address, the locator where the record carries no identifier.

    Returns:
        The line, or "" where the page prints no citation.
    """
    return " ".join(str(text) for _slot, text in _citation_slots(smeta, org, title, url) if text)


def survey_url(base, slug) -> str:
    """The address of a survey's page under the site base."""
    return f"{str(base or '').rstrip('/')}/surveys/{slug}"


# The corpus's own spelling for each recorded channel, in the order a page prints them: electric
# first, then the horizontal magnetic pair, then the vertical coil. The keys are the normalised
# form (lowercase, B-for-H folded) that build_portal's channels_recorded masks read, so a survey
# declaring Hz and a survey declaring Bz are the same declaration to both.
_CHANNEL_LABELS = {"ex": "Ex", "ey": "Ey", "hx": "Bx", "hy": "By", "hz": "Bz"}


def _channel_key(name) -> str:
    """One declared channel name in the normalised form the impedance and tipper masks use."""
    key = str(name).strip().lower()
    return "h" + key[1:] if key.startswith("b") else key


def _channels_declared(declared) -> str:
    """The channels tile from the survey's OWN channels_recorded declaration.

    The declaration is the authority on what a survey measured: it is what masks the
    impedance and the tipper survey-wide, so it is also what the page may state. Known channels
    print in the corpus's spelling and in one fixed order, and a channel outside that vocabulary
    prints as the declaration spells it rather than being dropped, because a tile that silently
    discards a declared channel is the same defect as one that invents an undeclared one."""
    seen = {}
    for raw in declared or []:
        name = str(raw).strip()
        if name:
            seen.setdefault(_channel_key(name), name)
    known = [label for key, label in _CHANNEL_LABELS.items() if key in seen]
    other = sorted(name for key, name in seen.items() if key not in _CHANNEL_LABELS)
    return " ".join(known + other)


def _survey_kind(served_types) -> str:
    """What KIND of survey this is, in lower case, from the same served station types the data-type
    badge prints. A geomagnetic depth sounding survey records no electric field and estimates no
    impedance, so calling it magnetotelluric is wrong in the crumb, the page title, the meta
    description and the structured data alike. A survey serving both kinds names both: neither half
    is a rewrite of the other, and naming only the larger one would suppress a real holding. A
    survey whose stations disclose no type keeps the magnetotelluric reading, which is what the
    corpus is."""
    gds = "GDS" in served_types
    if gds and served_types - {"GDS"}:
        return "magnetotelluric and geomagnetic depth sounding survey"
    return "geomagnetic depth sounding survey" if gds else "magnetotelluric survey"


def survey_served_types(station_docs, discovery=None):
    """The band classes a survey actually serves, as a set.

    The served station documents are the source; a survey whose documents withhold every position is
    embargoed, and the public discovery rollup is what names its types instead. A discovery row that
    discloses no position contributes nothing, exactly as it contributes no point. Shared with the
    collection emitter, which needs the same answer to restate a member's own Dataset name."""
    types = {((doc.get("data") or {}).get("type")) for doc in station_docs or []}
    if not _station_points(station_docs or []) and discovery:
        types |= {row.get("data_type") for row in (discovery.get("stations") or [])
                  if row.get("latitude") is not None and row.get("longitude") is not None}
    return {t for t in types if t}


def survey_dataset_fields(*, title, kind, blurb, smeta):
    """The name, description, licence and creator a survey's Dataset node states about itself.

    ONE definition for two emitters. The survey page writes these into its own Dataset and the
    collection page restates them in the hasPart member that names that survey, so a search engine
    reading the collection's nested nodes sees the same four values the member page publishes; two
    copies of the derivation would let the two drift, which is what a nested node with a missing
    name looks like from the outside."""
    kind_lead = kind[0].upper() + kind[1:]
    out = {"name": f"{title} {kind}",
           "description": ("\n".join(_paragraphs(blurb)) or f"{kind_lead} data: {title}.").strip()}
    lic = (smeta or {}).get("lic") or ""
    if lic:
        out["license"] = _LICENSE_URLS.get(lic, lic)
    org = (smeta or {}).get("org") or ""
    if org:
        creator = {"@type": "Organization", "name": org}
        if (smeta or {}).get("org_ror"):
            creator["sameAs"] = smeta["org_ror"]
        out["creator"] = creator
    return out


def survey_dataset_stub(*, slug, base, title, kind, blurb, smeta):
    """One collection member, as a Dataset node a crawler can evaluate on its own.

    A bare {"@type": "Dataset", "url": ...} is still an item to a search engine, and an item with no
    name and no description is an invalid one; the stub carries an @id so the node and the member
    page's own Dataset are one thing rather than two."""
    url = survey_url(base, slug)
    return dict({"@type": "Dataset", "@id": url, "url": url},
                **survey_dataset_fields(title=title, kind=kind, blurb=blurb, smeta=smeta))


def _other_processing_section(records, docs) -> str:
    """The survey page's "Other processing" section: one block per built set, from the page records
    extract/_other_processing.page_record() wrote, or "" for a survey with none.

    The text fields of a record come from the side file; the station count (`n_stations`), the size
    and the link are the manifest row's and the station ids are the stations the build bundled, so
    the page states what the manifest offers. Everything is escaped. A station id links to its station page
    through the served documents' own ausmt_id, never a re-derived one."""
    if not records:
        return ""
    aid_of = {str(d.get("station")): d["ausmt_id"] for d in docs if d.get("ausmt_id")}
    blocks = []
    for rec in records:
        row = rec.get("row") or {}
        src = rec.get("source") or {}
        size = _fmt_bytes(row.get("size"))
        n = row.get("n_stations")
        stations = ", ".join(
            f'<a href="/stations/{_e(aid_of[sid])}">{_e(sid)}</a>' if sid in aid_of else _e(sid)
            for sid in rec.get("stations") or [])
        source = " &#183; ".join(_e(src[k]) for k in ("record", "item", "folder") if src.get(k))
        facts = (f"<dt>Processed by</dt><dd>{_e(rec.get('processed_by') or '')}"
                 f'<br><span class="opattr">{_e(rec.get("attribution") or "")}</span></dd>'
                 f"<dt>Files written</dt><dd>{_e(rec.get('files_written') or '')}</dd>"
                 f"<dt>Software</dt><dd>{_e(rec.get('software') or '')}</dd>"
                 f"<dt>Stations</dt><dd>{_plural(int(n), 'station') if n is not None else ''}</dd>")
        blocks.append(
            f'<div class="lvl opset"><div class="lvlhead">'
            f'<span class="lvlname">{_e(rec.get("label") or rec.get("id") or "")}</span></div>'
            f"<dl>{facts}</dl>"
            f'<p class="lvlact"><a href="/data/{_e(row.get("url") or "")}">'
            f"Download EDI bundle (.zip) &#8595;</a>{f' &#183; {size}' if size else ''}</p>"
            f'<p class="opstations">{stations}</p>'
            f'<p class="prose">{_e(rec.get("note") or "")}</p>'
            f'<p class="lvlhost">Source: {source}</p></div>')
    return ('<h2 id="other-processing">Other processing</h2>\n'
            '<p class="prose">The map, the curves and the station pages show the published '
            "processing of this survey. The sets below are other processing of some of its "
            "stations, offered as the custodian supplied them, one EDI bundle per set.</p>\n"
            + "\n".join(blocks) + "\n")


def survey_page(*, slug, label, sm_doc, smeta, station_docs, bundle_rows, ts_access,
                base, extent=None, discovery=None, og_image=None, other_processing=None) -> str:
    """`og_image` is the absolute URL of the card the EMITTER has already written for this survey,
    or None for the portal's root card. It must never be derived from "is Pillow importable", which is
    a claim about the environment rather than about the file: a card whose write failed would leave the
    page advertising it, and a link preview would then fetch a 404.

    `other_processing` is this survey's page records of built sets of other processing. They render
    their own section and never join the JSON-LD distribution, which lists the published processing."""
    smeta = smeta or {}
    # The DISPLAY title is the survey label (survey.yaml `name`), the string the portal's tree, cards
    # and recently-added strip print. The formal title (`project_name`) stays in the machine record
    # (survey-metadata.json) and in the citation line below, which reads smeta's cite.
    title = label
    blurb = smeta.get("blurb") or ""
    org = smeta.get("org") or ""
    lic = smeta.get("lic") or ""
    region = smeta.get("region") or "Australia"
    version = smeta.get("version") or ""
    years = _survey_years(sm_doc, smeta)
    url = survey_url(base, slug)
    docs = sorted(station_docs, key=lambda d: str(d.get("station") or d.get("ausmt_id")))
    n_stations = len(docs)

    # ---- aggregates from the served station documents ----
    type_counts: dict = {}
    pmin = pmax = None
    tipper = 0
    for doc in docs:
        data = doc.get("data") or {}
        t = data.get("type")
        if t:
            type_counts[t] = type_counts.get(t, 0) + 1
        for key, cmp_ in (("period_min_s", min), ("period_max_s", max)):
            v = data.get(key)
            if v is not None:
                if key == "period_min_s":
                    pmin = v if pmin is None else min(pmin, v)
                else:
                    pmax = v if pmax is None else max(pmax, v)
        if ((doc.get("diagnostics") or {}).get("tipper_available")):
            tipper += 1
    rates, dipoles = _run_summary(docs)
    points = _station_points(docs)
    # DISCOVERY FALLBACK (embargoed and metadata-only surveys): the withheld station documents
    # deliberately carry no position or science, but the survey IS in the public catalogue with
    # coordinates, types and period rollups (discovery-universal posture). The page shows exactly
    # that discovery layer - locations, types, the period band - and nothing the gate withholds.
    disc_by_station = {}
    if not points and discovery:
        for row in discovery.get("stations") or []:
            # mtcat's station_id IS the ausmt id (the rollup publishes the full form).
            disc_by_station[row.get("station_id")] = row
            if row.get("latitude") is not None and row.get("longitude") is not None:
                points.append((float(row["longitude"]), float(row["latitude"]),
                               row.get("data_type")))
                type_counts[row.get("data_type")] = type_counts.get(row.get("data_type"), 0) + 1
        srow = (discovery or {}).get("survey") or {}
        if pmin is None:
            pmin, pmax = srow.get("period_min_s"), srow.get("period_max_s")
        if not tipper:
            tipper = int(srow.get("n_stations_tipper") or 0)

    # The band classes this survey actually serves, read once and spent on both the survey's kind
    # and the channels tile's fallback, so the two can never disagree about the same stations. Read
    # from the shared derivation, which the collection emitter reads too when it restates this
    # survey's own Dataset name in a member node.
    served_types = survey_served_types(docs, discovery)
    # The kind is derived once and spent on every surface that names it: the crumb, the page title,
    # the meta-description fallback and the JSON-LD name must tell one story.
    kind = _survey_kind(served_types)
    kind_lead = kind[0].upper() + kind[1:]
    # The four fields the collection page restates about this survey come from the shared derivation,
    # so the member stub over there and this Dataset cannot say different things about one record.
    fields = survey_dataset_fields(title=title, kind=kind, blurb=blurb, smeta=smeta)
    desc = fields["description"]
    desc_meta = _meta_summary(desc)

    # ---- JSON-LD ----
    ld = {"@context": "https://schema.org", "@type": "Dataset",
          "name": fields["name"],
          "description": desc, "url": url,
          "identifier": url,
          "isAccessibleForFree": True,
          "includedInDataCatalog": {"@type": "DataCatalog", "name": "AusMT", "url": base + "/"},
          "measurementTechnique": "magnetotellurics",
          "variableMeasured": "magnetotelluric transfer function",
          "keywords": _survey_keywords(served_types, region, org, smeta.get("collection"))}
    if "creator" in fields:
        ld["creator"] = fields["creator"]
    if "license" in fields:
        ld["license"] = fields["license"]
    if version:
        ld["version"] = str(version)
    if years:
        ld["temporalCoverage"] = years.replace(" - ", "/")
    same_as = [u for u in (_doi_url((row or {}).get("identifier"))
                           for row in (smeta.get("related_identifiers") or [])) if u]
    if same_as:
        ld["sameAs"] = same_as
    pubs = smeta.get("pubs") or []
    if pubs:
        ld["citation"] = [{"@type": "ScholarlyArticle", "name": p.get("t"),
                           **({"sameAs": _doi_url(p["doi"])} if p.get("doi") else {})}
                          for p in pubs if p.get("t")]
    funders = smeta.get("funders") or []
    if funders:
        ld["funder"] = [{"@type": "Organization", "name": f.get("name"),
                         **({"sameAs": f["pid"]} if f.get("pid") else {})}
                        for f in funders if f.get("name")]
    # spatialCoverage: the DECLARED extent tuple (west, east, south, north) from _extent_of when
    # the survey declares one, else the bbox of the served (posture-filtered) station positions.
    box = None
    if extent and len(extent) == 4:
        w, e_, s, n = extent
        box = (s, w, n, e_)
    elif points:
        lons = [pt[0] for pt in points]
        lats = [pt[1] for pt in points]
        box = (min(lats), min(lons), max(lats), max(lons))
    if box:
        ld["spatialCoverage"] = {"@type": "Place", "geo": {
            "@type": "GeoShape", "box": f"{box[0]} {box[1]} {box[2]} {box[3]}"}}

    # ---- downloads: one product card per level, and one for the transfer functions ----
    # Each card states what a reader chooses on (coverage, size, host) and carries exactly one
    # action. Every number comes from the register or the manifest; a level with no register rows
    # renders no card at all, so absence is never dressed as a pending download.
    dist = []
    ts_rows = _ts_survey_rows(slug, ts_access, docs)
    panels = []
    related = _related_by_identifies(smeta)
    archive_doi_placed = False
    for level_key, badge, name in _TS_LEVELS:
        rows = ts_rows.get(level_key)
        if not rows:
            continue
        total = sum((r or {}).get("bytes") or 0 for r in rows.values())
        per = (f", about {_fmt_bytes(total / len(rows))} per station" if total else "")
        doi_bits = []
        # The archive-release DOI names the packed raw archive, so it rides the first raw-family
        # card this survey renders and never repeats on a second one.
        if related.get("raw_packed") and level_key in ("raw_packed", "level0") \
                and not archive_doi_placed:
            u = _doi_url(related["raw_packed"].get("identifier"))
            if u:
                archive_doi_placed = True
                doi_bits.append(f'Archive release: <a href="{_e(u)}">{_e(_bare_doi(related["raw_packed"].get("identifier")) or u)}</a>')
        if related.get("collection"):
            u = _doi_url(related["collection"].get("identifier"))
            if u:
                doi_bits.append(f'part of <a href="{_e(u)}">{_e(_bare_doi(related["collection"].get("identifier")) or u)}</a>')
        doi_line = f'<div class="doi">{" &#183; ".join(doi_bits)}</div>' if doi_bits else ""
        panels.append(
            f'<div class="lvl"><div class="lvlhead"><span class="lvlbadge">{badge}</span>'
            f'<span class="lvlname">{_e(name)}</span></div>'
            f'<p class="lvlcover"><b style="color:var(--heading)">{len(rows)} of {n_stations} stations'
            f"</b>{per}</p>"
            f'<p class="lvlhost">Hosted at NCI</p>'
            f'<p class="lvlact"><a class="lvlact-fetch" href="/#/survey/{_e(slug)}?fetch={_e(level_key)}" '
            f'data-fetch="/data/pages/fetch/{_e(slug)}.json" data-level="{_e(level_key)}">'
            f'Build a download script</a> &#183; '
            f'<a href="/data/pages/fetch/{_e(slug)}.json">Pointers file (JSON)</a></p>'
            f"{doi_line}</div>")
    bundle_items, integrity_items = [], []
    for row in sorted(bundle_rows or [], key=lambda r: (r or {}).get("format") or ""):
        fmt = (row or {}).get("format")
        lbl, mime = _BUNDLE_LABELS.get(fmt, (fmt, "application/octet-stream"))
        rel = (row or {}).get("url") or ""
        size = _fmt_bytes(row.get("size"))
        sha = str(row.get("sha256") or "")
        nst = row.get("n_stations")
        meta_bits = " &#183; ".join(b for b in
                                    ([f"{int(nst)} stations"] if nst else [])
                                    + ([size] if size else []))
        bundle_items.append(f"<tr><td>{_e(lbl)}</td><td>{meta_bits}</td>"
                            f'<td><a href="/data/{_e(rel)}">Download &#8595;</a></td></tr>')
        # The COMPLETE digest, from the manifest row the page already reads. An 8-character prefix
        # is not enough to verify anything; the whole value belongs on the page but not in
        # competition with format and size, so it sits behind a disclosure.
        if sha:
            integrity_items.append(f"<tr><td>{_e(lbl)}</td>"
                                   f'<td class="shacell">sha256 {_e(sha)}</td></tr>')
        dist.append({"@type": "DataDownload", "encodingFormat": mime,
                     "contentUrl": f"{base}/data/{rel}"})
    integrity = ""
    if integrity_items:
        integrity = ('<details class="integrity"><summary>Integrity details</summary>'
                     '<table class="dtbl">' + "".join(integrity_items) + "</table></details>")
    if bundle_items:
        doi_line = ""
        if related.get("level2"):
            u = _doi_url(related["level2"].get("identifier"))
            if u:
                doi_line = (f'<div class="doi">Published release: <a href="{_e(u)}">'
                            f'{_e(_bare_doi(related["level2"].get("identifier")) or u)}</a></div>')
        # Host attribution from the manifest's own tier, and only where every row agrees: a mixed
        # card has to name a host per row, and the tier is the manifest's word, not ours.
        tiers = {(r or {}).get("tier") for r in (bundle_rows or [])}
        host = {"repo": "Hosted by AusMT", "nci": "Hosted at NCI"}.get(
            next(iter(tiers)) if len(tiers) == 1 else None, "")
        host_line = f'<p class="lvlhost">{host}</p>' if host else ""
        panels.append(
            '<div class="lvl"><div class="lvlhead"><span class="lvlbadge">L2</span>'
            '<span class="lvlname">Transfer functions</span></div>'
            f"{host_line}"
            '<table class="dtbl">' + "".join(bundle_items)
            + f"</table>{integrity}{doi_line}</div>")
    if dist:
        ld["distribution"] = dist

    # ---- head-of-page blocks ----
    # The site crumb the station and collection pages already carry: a survey page is the most
    # likely landing page from search and social, and it had no route back to the root at all.
    crumb = (f'<p class="crumb"><a href="/">AusMT</a> / <a href="/surveys">surveys</a> / '
             f"{_e(title)}</p>")
    nav = ('<div class="pagenav"><a class="navbtn" href="/surveys">&#8592; All surveys</a>'
           f'<a class="navbtn map" href="/#/survey/{_e(slug)}">View all stations on the main map</a></div>')
    # The discovery edge into the collection this survey belongs to. A NAVIGATION link, never a
    # citable-parent claim: collections are a discovery layer and hold no transfer functions of
    # their own. Rendered only where the survey's own record declares membership.
    coll_line = ""
    _coll = smeta.get("collection") or {}
    if _coll.get("id"):
        coll_line = (f'<p class="crumb">Part of the <a href="/collections/{_e(_coll["id"])}">'
                     f'{_e(_coll.get("title") or _coll["id"])}</a> collection</p>')
    cite = ""
    slots = _citation_slots(smeta, org, title, url)
    if slots:
        cite = ('<details class="cite"><summary>Cite this survey</summary>'
                '<p class="citeline"><span style="color:var(--muted)">Cite as:</span> '
                + " ".join(_CITATION_MARKUP.get(slot, "{}").format(_e(text))
                           for slot, text in slots)
                + f'</p><p class="citeack">{_ACKNOWLEDGEMENT}</p></details>')
    embargo = ""
    if (smeta.get("access") or "").lower() == "embargoed":
        until = smeta.get("embargo_until")
        embargo = (f'<div class="embargo">This survey is under embargo'
                   f'{f" until {_e(until)}" if until else ""}: its transfer functions are not '
                   f"yet distributed. Discovery metadata is published now; the data follows when "
                   f"the embargo lifts.</div>")

    # ---- the type badge and the lede ----
    # The badge states the survey's data type(s) beside the title, from the served station
    # documents' own type counts; a survey whose documents disclose no type shows no badge.
    type_str = " / ".join(f"{t}" if len(type_counts) == 1 else f"{t} {n}"
                          for t, n in sorted(type_counts.items())) if type_counts else ""
    # The leading space is content, not layout: without it the h1's text content, its accessible
    # name and a copy-paste of the title all run the badge onto the last word ("...2019BBMT"). The
    # .typebadge margin stays beside it, because a space before an inline-block can collapse at a
    # line wrap and the visual gap must not be the only separator either.
    type_badge = f' <span class="typebadge">{_e(type_str)}</span>' if type_str else ""
    # The lede is the blurb's OWN first sentence, never a rewrite: an opening line the reader can
    # take in before the map, with the full abstract one section down. A blurb whose first sentence
    # is the whole blurb simply reads twice, which is honest for a one-sentence abstract.
    lede_text = _first_sentences(blurb, limit=1)
    lede = f'<p class="lede">{_e(lede_text)}</p>' if lede_text else ""

    # ---- hero: the map leads, the fixed metric core rides beside it ----
    compact = False
    if points:
        lons = [pt[0] for pt in points]
        lats = [pt[1] for pt in points]
        compact = max(max(lons) - min(lons), max(lats) - min(lats)) < 8 and len(points) > 1
    maps = [_minimap_svg(points, compact=compact)]
    cap = ""
    if compact:
        maps.append(_footprint_svg(points))
        cap = ('<div class="mapcap">'
               + _range(_hemisphere(min(lats), "S", "N"), _hemisphere(max(lats), "S", "N"))
               + " &#183; "
               + _range(_hemisphere(min(lons), "W", "E"), _hemisphere(max(lons), "W", "E"))
               + "</div>")

    def tile(num, lab):
        return f'<div class="cstat"><div class="cnum">{num}</div><div class="clab">{lab}</div></div>'
    # The FIXED core: stations, type, acquisition, period. Every survey answers these in
    # the same four slots and the same order, so the rhythm is predictable across the corpus; each
    # is still presence-guarded, because a predictable slot is not a licence to invent a value.
    core = [tile(n_stations, "stations")]
    if type_str:
        core.append(tile(_e(type_str), "data type"))
    if years:
        core.append(tile(_e(years), "acquired"))
    if pmin is not None and pmax is not None:
        core.append(tile(f'{_range(_fmt_period(pmin), _fmt_period(pmax))} s', "period coverage"))
    # Two maps ride SIDE BY SIDE on a wide screen: stacked, the locator and the zoom together stand
    # over a thousand pixels tall in the widened column, which pushes the metric rail's own content
    # off the first screen and makes the hero a scroll rather than a view.
    hero = (f'<div class="hero"><div class="hero-maps{" two" if len(maps) > 1 else ""}">'
            f'{"".join(maps)}{cap}</div>'
            f'<div class="herofacts">{"".join(core)}</div></div>')

    # ---- the optional secondary metrics, after the hero ----
    # Channels recorded: what the survey actually measured, from its own declaration where it makes
    # one and from the served components where it does not. The declaration is the authority the
    # build already acts on (it masks the impedance and the tipper survey-wide), so a page that
    # contradicted it would contradict the data beside it. With no declaration the tile may assert
    # only what the served components corroborate: a survey serving nothing but tipper-only stations
    # recorded no electric field, and Ex Ey on that tile is an invented channel. The tipper tile
    # appears only where a tipper exists (a zero count is the channels tile's job).
    channels = _channels_declared(smeta.get("channels_recorded"))
    if not channels:
        if served_types and not (served_types - {"GDS"}):
            channels = "Bx By Bz"
        else:
            channels = "Ex Ey Bx By" + (" Bz" if tipper == n_stations and n_stations else "")
            if 0 < tipper < n_stations:
                channels = "Ex Ey Bx By (+Bz)"
    tiles = [tile(_e(channels), "channels recorded")] if channels else []
    if tipper:
        tiles.append(tile(f"{tipper} / {n_stations}", "tipper stations"))
    if len(rates) == 1:
        tiles.append(tile(f"{next(iter(rates)):,.0f} Hz", "sample rate"))
    if version:
        tiles.append(tile(_e(version), "version"))
    stats = f'<div class="cstats">{"".join(tiles)}</div>'

    # ---- facts ----
    facts = []
    if org:
        org_html = (f'<a href="{_e(smeta["org_ror"])}">{_e(org)}</a>'
                    if smeta.get("org_ror") else _e(org))
        facts.append(f"<dt>Organisation</dt><dd>{org_html}</dd>")
    if lic:
        facts.append(f"<dt>Licence</dt><dd>{_e(_fmt_licence(lic))}</dd>")
    if len(rates) > 1:
        facts.append(f"<dt>Sample rates</dt><dd>{', '.join(f'{r:,.0f}' for r in sorted(rates))} Hz</dd>")
    # No dipole summary and no survey-level instrument PID here: dipoles live in the station table,
    # and only per-station platform PIDs exist.
    if smeta.get("instrument_model"):
        instruments = "<br>".join(_e(part.strip())
                                  for part in str(smeta["instrument_model"]).split(";") if part.strip())
        facts.append(f"<dt>Instruments</dt><dd>{instruments}</dd>")
    if smeta.get("software"):
        facts.append(f"<dt>Processing</dt><dd>{_e(smeta['software'])}</dd>")
    # Activity-scope related identifiers (e.g. ANSIR project records): a labelled link, one per
    # line. The label is the record id where the URL carries one, else the bare host.
    projects = []
    for row in smeta.get("related_identifiers") or []:
        if (row or {}).get("scope") != "activity":
            continue
        u = str(row.get("identifier") or "")
        if not u:
            continue
        m = re.search(r"[?&]id=([A-Za-z0-9._-]+)", u)
        label = m.group(1) if m else re.sub(r"^https?://(www\.)?", "", u).split("/")[0]
        projects.append(f'<a href="{_e(_doi_url(u))}">{_e(label)}</a>')
    if projects:
        facts.append(f"<dt>Project</dt><dd>{'<br>'.join(projects)}</dd>")
    if funders:
        bits = []
        for f in funders:
            name = _e(f.get("name") or "")
            if not name:
                continue
            if f.get("pid"):
                name = f'<a href="{_e(f["pid"])}">{name}</a>'
            grant = f.get("grant_id")
            bits.append(name + (f" (grant {_e(grant)})" if grant else ""))
        facts.append(f"<dt>Funding</dt><dd>{'<br>'.join(bits)}</dd>")
    facts_html = f"<dl>{''.join(facts)}</dl>" if facts else ""

    # ---- contributors / publications ----
    people = _person_rows(smeta.get("contributors"))
    people_html = f'<div class="people">{"".join(people)}</div>' if people else ""
    pub_rows = []
    for p in pubs:
        doi = _doi_url(p.get("doi"))
        link = f' <a href="{_e(doi)}">{_e(_bare_doi(p.get("doi")) or "")}</a>' if doi else ""
        pub_rows.append(f'<p class="pub">{_e(p.get("a") or "")} ({_e(p.get("y") or "")}). '
                        f'{_e(p.get("t") or "")}. <i>{_e(p.get("j") or "")}.</i>{link}</p>')
    pubs_html = (f'<h2 id="publications">Publications</h2>{"".join(pub_rows)}'
                 if pub_rows else "")

    # ---- the station table ----
    # The five default columns. Deployment and instrument metadata do NOT belong
    # here in eight more columns: the survey table is a chooser, and the per-station detail belongs
    # behind the station link this table's first column already carries, in the station pages' Runs
    # section.
    header = ["Station", "Lat", "Lon", "T max (s)", "Time series"]
    rows_html = []
    for doc in docs:
        aid = doc["ausmt_id"]
        st = doc.get("station") or aid
        loc = doc.get("location") or {}
        data = doc.get("data") or {}
        drow = disc_by_station.get(aid) or {}
        cells = [f'<td><a href="/stations/{_e(aid)}">{_e(st)}</a></td>']
        for v in (loc.get("lat") if loc.get("lat") is not None else drow.get("latitude"),
                  loc.get("lon") if loc.get("lon") is not None else drow.get("longitude")):
            cells.append(f"<td>{v if v is not None else '-'}</td>")
        pm = data.get("period_max_s")
        cells.append(f"<td>{_fmt_period(pm) if pm is not None else '-'}</td>")
        level_bits = []
        for level_key, level_badge, _name in _TS_LEVELS:
            row = (ts_rows.get(level_key) or {}).get(aid)
            if row:
                size = _fmt_bytes((row or {}).get("bytes"))
                level_bits.append(f"{level_badge} {size}" if size else level_badge)
        cells.append(f'<td class="ts-y">{" &#183; ".join(level_bits)}</td>'
                     if level_bits else '<td class="ts-n">-</td>')
        rows_html.append("<tr>" + "".join(cells) + "</tr>")
    table = ""
    if rows_html:
        table = (f'<h2 id="stations">Stations ({n_stations})</h2>'
                 '<div class="scroll"><table class="stbl"><thead><tr>'
                 + "".join(f"<th>{h}</th>" for h in header)
                 + "</tr></thead><tbody>" + "".join(rows_html) + "</tbody></table></div>")

    # ---- the page, in the brief's sequence ----
    # Hero (geography and the fixed core) first, then the named sections in one fixed order, each
    # with an id anchor so a reader can be sent to a section rather than to a page. About carries
    # the FULL abstract; the hero's lede is its first sentence.
    # One prose element per paragraph: the abstract's paragraph breaks are the corpus's, and a
    # single element would run them together.
    about = ('<h2 id="about">About this survey</h2>\n'
             + "".join(f'<p class="prose">{_e(p)}</p>\n' for p in _paragraphs(blurb))) if blurb else ""
    # The dialog rides the page exactly when a time-series card can open it, once, after the cards;
    # the scripts that drive it ride the same condition, so a survey with no routed row loads none
    # of them and a page with only the transfer-function card stays script-free.
    has_fetch = any(ts_rows.get(level_key) for level_key, _b, _n in _TS_LEVELS)
    downloads = (f'<h2 id="data">Data and downloads</h2>\n{"".join(panels)}\n'
                 f'{_FETCH_DIALOG_HTML if has_fetch else ""}'
                 if panels else "")
    provenance = ""
    if people_html or facts_html:
        provenance = "\n".join(
            p for p in ('<h2 id="contributors">Contributors and organisations</h2>',
                        people_html, facts_html) if p)
    # Slots that render nothing leave NOTHING behind: joining the non-empty ones means a survey with
    # no collection, no citation record or no publications does not carry a stray blank line in
    # that block's place.
    body = "\n".join(part.rstrip("\n") for part in (
        crumb,
        nav,
        f"<h1>{_e(title)}{type_badge}</h1>",
        f'<p class="crumb">{_e(kind_lead)} &#183; {_e(region)}'
        + (f" &#183; {_e(org)}" if org else "") + "</p>",
        coll_line, cite, embargo, lede, hero, stats,
        about, downloads, _other_processing_section(other_processing, docs), table, provenance,
        pubs_html,
        '<h2 id="identifiers">Identifiers and provenance</h2>\n'
        f'<p><a href="/data/products/{_e(slug)}/survey-metadata.json">Machine-readable survey record</a>'
        ' &#183; catalogue schema <a href="/data/mtcat.schema.json">mtcat 2.0</a></p>',
    ) if part) + "\n"
    return _shell(title=f"{title} - {kind} data - AusMT",
                  description=desc_meta, canonical=url, body=body,
                  jsonld=[ld, _breadcrumb(base, [(_SITE_NAME, "/"), ("surveys", "/surveys"),
                                                 (title, f"/surveys/{slug}")])],
                  og_image=og_image, base=base, nav="navSurveys",
                  extra_css=(_FETCH_CSS if has_fetch else ""),
                  scripts=(_FETCH_SCRIPTS if has_fetch else ()))


def _unit_value(uv) -> str:
    """A unit_value rendered in BOTH the forms the document carries.

    The schema keeps `source_value` as "the source text, never discarded after normalisation" and
    makes `value` optional because "a missing value beats a confidently wrong one". So the page
    shows the normalised value with its unit where the parse was safe, and the source string it was
    read from beside it where the two differ; a row carrying only source text shows only that."""
    uv = uv or {}
    src = str(uv.get("source_value") or "").strip()
    value, unit = uv.get("value"), uv.get("unit")
    if value is None or not unit:
        return _e(src)
    shown = f"{value:,g} {unit}"
    return _e(shown) if shown == src else f"{_e(shown)} ({_e(src)})"


def _instrument_text(inst) -> str:
    """An instrument as the document states it: make and model, the serial where one is asserted,
    and each PID as a resolvable link. Every part is presence-guarded; an instrument object that
    carries nothing renders nothing, so a caller can test the return value for emptiness."""
    inst = inst or {}
    name = " ".join(b for b in (str(inst.get("manufacturer") or "").strip(),
                                str(inst.get("model") or "").strip()) if b)
    out = [_e(name)] if name else []
    serial = str(inst.get("serial_number") or "").strip()
    if serial:
        out.append(f"serial {_e(serial)}")
    for row in inst.get("identifiers") or []:
        ident = (row or {}).get("identifier")
        url = _doi_url(ident)
        if url:
            out.append(f'<a class="pidcell" href="{_e(url)}">{_e(_bare_doi(ident) or ident)}</a>')
    return " &#183; ".join(out)


# The channel columns, in render order: (header, reader). A column is emitted only where at least
# one channel of the run RENDERS it, so a run without electrodes draws no dipole column and a run
# whose source recorded no contact resistance draws no resistance column full of hyphens. Each guard
# asks the same reader the column's cells will ask, because a key can be present and still render
# nothing: a unit_value carrying only library defaults is a truthy dict and an empty string, and a
# guard on the object would head a column of hyphens over a measurement the source never made.
def _channel_cells(run):
    channels = [ch for ch in (run.get("channels") or []) if (ch or {}).get("component")]
    if not channels:
        return "", []
    cols = []
    if any(ch.get("measurement_azimuth_deg") is not None for ch in channels):
        cols.append(("Azimuth", lambda ch: (f"{ch['measurement_azimuth_deg']:g}&#176;"
                                            if ch.get("measurement_azimuth_deg") is not None
                                            else "-")))
    if any(ch.get("dipole_length_m") is not None for ch in channels):
        cols.append(("Dipole", lambda ch: (f"{ch['dipole_length_m']:g} m"
                                           if ch.get("dipole_length_m") is not None else "-")))
    if any(_unit_value(ch.get("contact_resistance")) for ch in channels):
        cols.append(("Contact resistance",
                     lambda ch: _unit_value(ch.get("contact_resistance")) or "-"))
    if any(_instrument_text(ch.get("sensor")) for ch in channels):
        cols.append(("Sensor", lambda ch: _instrument_text(ch.get("sensor")) or "-"))
    head = "<th>Channel</th>" + "".join(f"<th>{h}</th>" for h, _r in cols)
    rows = ["<tr><td>" + _e(str(ch["component"])) + "</td>"
            + "".join(f"<td>{read(ch)}</td>" for _h, read in cols) + "</tr>"
            for ch in channels]
    return head, rows


def _runs_section(doc) -> str:
    """The station's own runs[], rendered verbatim. An absent runs[] means run metadata NOT
    ASSERTED (schema wording), never "no runs occurred", so the section is not written at all."""
    runs = [r for r in (doc.get("runs") or []) if r]
    if not runs:
        return ""
    blocks = []
    for run in runs:
        facts = []
        period = run.get("time_period") or {}
        for key, label in (("start", "Deployed"), ("end", "Recovered")):
            when = str(period.get(key) or "")[:16].replace("T", " ")
            if when:
                facts.append(f"<dt>{label}</dt><dd>{_e(when)}</dd>")
        if run.get("sample_rate_hz"):
            facts.append(f"<dt>Sample rate</dt><dd>{run['sample_rate_hz']:,g} Hz</dd>")
        logger = _instrument_text(run.get("data_logger"))
        if logger:
            facts.append(f"<dt>Logger</dt><dd>{logger}</dd>")
        head, ch_rows = _channel_cells(run)
        # The channel table is the one table on a station page that can outgrow a phone: five
        # columns, one of them an instrument PID. It scrolls inside its own box rather than pushing
        # the document sideways.
        table = (f'<div class="tscroll"><table class="dtbl"><thead><tr>{head}</tr></thead><tbody>'
                 + "".join(ch_rows) + "</tbody></table></div>") if ch_rows else ""
        rid = str(run.get("id") or "").strip()
        blocks.append('<div class="run">'
                      + (f'<h3 class="runid">Run {_e(rid)}</h3>' if rid else "")
                      + (f"<dl>{''.join(facts)}</dl>" if facts else "")
                      + table + "</div>")
    return f'<h2 id="runs">Runs</h2>\n{"".join(blocks)}\n'


def _station_ts_section(ts_levels) -> str:
    """The archive routes this station's register rows opened, from ts_access.json. The path is the
    archive's own string and is shown as TEXT: AusMT hosts none of these bytes, so the page names
    the fileServer root the path is relative to rather than pretending to serve it."""
    rows = []
    for level_key, _badge, name in _TS_LEVELS:
        row = (ts_levels or {}).get(level_key)
        if not row:
            continue
        rows.append(f"<tr><td>{_e(name)}</td><td>{_fmt_bytes(row.get('bytes'))}</td>"
                    f'<td class="tspath">{_e(str(row.get("url_path") or ""))}</td></tr>')
    if not rows:
        return ""
    return ('<h2 id="time-series">Time series</h2>\n'
            '<p class="prose">Held at NCI, not by AusMT. Each path below is relative to the '
            f'THREDDS fileServer root <code>{_e(stcheck.TS_ACCESS_PREFIX)}</code>.</p>\n'
            '<div class="tscroll"><table class="dtbl">'
            "<thead><tr><th>Level</th><th>Size</th><th>Path</th></tr></thead>"
            f'<tbody>{"".join(rows)}</tbody></table></div>\n')


def _station_kind(dtype) -> str:
    """What KIND of station this is, in lower case, from the SAME band class the page's own Data
    type row prints. A geomagnetic depth sounding station recorded no electric field and serves no
    impedance, so calling its transfer function magnetotelluric is wrong in the crumb and in the
    description alike. The comparison is exact, against the classifier's own spelling, so the kind
    and the Data type row beside it can never read off different values. A station whose document
    discloses no type keeps the magnetotelluric reading, which is what the corpus is."""
    return "geomagnetic depth sounding" if dtype == "GDS" else "magnetotelluric"


def station_page(*, doc, survey_slug, base, ts_levels=None) -> str:
    aid = doc["ausmt_id"]
    st = doc.get("station") or aid
    survey = doc.get("survey") or survey_slug
    url = f"{base}/stations/{aid}"
    loc = doc.get("location") or {}
    data = doc.get("data") or {}
    facts = [f"<dt>AusMT id</dt><dd>{_e(aid)}</dd>",
             f"<dt>Survey</dt><dd><a href=\"/surveys/{_e(survey_slug)}\">{_e(survey)}</a></dd>"]
    # The served document's OWN presentation, verbatim: a generalised or withheld station's
    # document already carries the disclosed (or absent) position, so echoing it adds nothing.
    if loc.get("lat") is not None and loc.get("lon") is not None:
        facts.append(f"<dt>Location</dt><dd>{_e(loc['lat'])}, {_e(loc['lon'])}</dd>")
    else:
        facts.append("<dt>Location</dt><dd>withheld or generalised by the data custodian</dd>")
    if data.get("type"):
        facts.append(f"<dt>Data type</dt><dd>{_e(data['type'])}</dd>")
    if data.get("period_min_s") is not None and data.get("period_max_s") is not None:
        # The shared display helper, like every other period slot in the tier: this row printed the
        # stored float verbatim, so a station band read "0.0000625 to 100000.0 s". The full-precision
        # values stay in the station.json this page links to.
        facts.append("<dt>Period range</dt><dd>"
                     + _range(_fmt_period(data["period_min_s"]),
                              _fmt_period(data["period_max_s"])) + " s"
                     f" ({int(data.get('n_periods') or 0)} periods)</dd>")
    # The kind is derived once and spent on every surface that names it: the crumb under the h1 and
    # the description the meta and og:description tags both carry must tell one story, and the same
    # story as the Data type row this page already prints.
    kind = _station_kind(data.get("type"))
    kind_lead = kind[0].upper() + kind[1:]
    body = (
        f'<p class="crumb"><a href="/">AusMT</a> / <a href="/surveys/{_e(survey_slug)}">{_e(survey)}</a></p>\n'
        f"<h1>Station {_e(st)}</h1>\n"
        f'<p class="crumb">{_e(kind_lead)} transfer function &#183; {_e(survey)}</p>\n'
        "<dl>\n" + "\n".join(facts) + "\n</dl>\n"
        f'<p><a class="navbtn" href="/#/station/{_e(aid)}">Open in the interactive portal</a></p>\n'
        + _runs_section(doc)
        + _station_ts_section(ts_levels)
        + '<h2 id="identifiers">Identifiers and provenance</h2>\n'
        + f'<p><a href="/data/products/{_e(survey_slug)}/{_e(st)}/station.json">Machine-readable station record</a></p>\n'
    )
    return _shell(title=f"{st} - {survey} - AusMT",
                  description=f"{kind_lead} station {st} from the {survey} survey: "
                              "transfer function data, metadata and downloads on AusMT.",
                  canonical=url, body=body, noindex=True, base=base,
                  nav="navSurveys")


def _member_colours(n):
    """`n` distinct colours, deterministic in MEMBER ORDER and with no randomness anywhere.

    The portal's eight-entry palette leads while it can, so the two surfaces agree on the common
    case. Past eight it stops cycling (which gave two surveys one colour and made the legend
    useless) and the whole set becomes an evenly spaced hue ramp instead: hue i/n so the widest
    gap possible for this many members, and lightness alternating between two bands so that two
    neighbouring hues still separate on the dark ground. Same members in the same order, same
    colours, every build."""
    if n <= len(_COLL_PAL):
        return list(_COLL_PAL[:n])
    out = []
    for i in range(n):
        r, g, b = colorsys.hls_to_rgb(i / n, 0.62 if i % 2 == 0 else 0.46, 0.58)
        out.append("#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255)))
    return out


def _collection_scatter(member_labels, member_points, title, *, width=560, legend=True,
                        outline_ref=None) -> str:
    """The member-coloured footprint the portal collections view draws (collScatter), as static
    SVG: dots coloured per member survey, with a compact legend. `legend=False` is the hub card's
    form, where the roll-call belongs on the collection page itself.

    BOTH forms draw every member station. A card that sampled its footprint reported a programme
    as smaller and sparser than it is, which is the one thing a coverage map may not do, and it
    reported it worst for the largest collections. The per-dot cost carries the page instead (see
    the dot grouping in _minimap_svg), and the hub's own asserted size budget is what holds the
    line as the corpus grows: it fails loudly rather than quietly dropping stations.

    The per-dot `<title>` rides with the legend. It exists so that colour is not the only
    identifier of a member survey, and the legend is what gives those colours
    names. The card has no legend, and its whole surface is one stretched link, so no pointer can
    reach a dot there to read a title in the first place."""
    if not member_points:
        return ""
    present = [lbl for lbl in member_labels if member_points.get(lbl)]
    palette = _member_colours(len(present))
    colours, pts, legend_rows = {}, [], []
    for i, lbl in enumerate(present):
        colour = palette[i]
        colours[lbl] = colour
        pts += [(lon, lat, lbl) for lon, lat in member_points[lbl]]
        legend_rows.append(f'<span style="white-space:nowrap"><span style="display:inline-block;'
                           f'width:.6em;height:.6em;border-radius:50%;background:{colour}"></span> '
                           f'{_e(lbl)}</span>')
    if not pts:
        return ""
    # No locator ring on a collection footprint: a grouping of surveys has no single location, and
    # the centroid of a continent-spanning programme is a spot no member of it occupies.
    svg = _minimap_svg(pts, width=width, colours=colours, outline_ref=outline_ref,
                       labelled=legend, locator=False,
                       label=f"Member stations of {title} over Australia")
    if not legend:
        return svg
    # The AuScope mark rides the panel as an absolutely positioned sibling of the SVG, never inside
    # it: the map is generated geometry that several pins read and compare, and an <image> in it
    # would put a brand asset inside the thing those pins measure. The bottom-left corner is the one
    # part of this fixed-extent panel that is always open ocean (the nearest coastline in the bottom
    # 120 viewBox units is Tasmania, at x=326 of 560), so the overlay cannot reach the geography at
    # any rendered width. The legend is a sibling of the figure, so it is out of reach by structure.
    # This is the legend=True form alone: the hub card has no panel padding to spare. The mark is
    # the inked file, drawn on the light map panel.
    return (f'<figure class="collmap">{svg}'
            # One unbroken literal: portal/tests/test_collection_map_mark.py reads this source.
            '<img class="collmark" src="/vendor/auscope/auscope-mark.svg" alt="AuScope" width="42" height="42">'
            "</figure>"
            f'<p class="colllegend">{"".join(legend_rows)}</p>')


def _prose_block(paragraphs) -> str:
    """Curator paragraphs as escaped <p class="collprose">, with one structural
    convention: a paragraph whose first two characters are '# ' is that section's subheading and
    renders as <h3>. Everything else is a paragraph.

    This is NOT markdown and must not grow into it. There is one sigil, it is recognised only at
    the start of a paragraph, there is no inline syntax, and every character of every paragraph
    (subheadings included) goes through _e(). Author-supplied text can never carry markup onto a
    served page. A non-list value yields nothing rather than one <p> per character.
    """
    if not isinstance(paragraphs, (list, tuple)):
        return ""
    out = []
    for p in paragraphs:
        s = str(p or "").strip()
        if not s:
            continue
        if s.startswith("# "):
            out.append(f'<h3 class="collsub">{_e(s[2:].strip())}</h3>\n')
        else:
            out.append(f'<p class="collprose">{_e(s)}</p>\n')
    return "".join(out)


def _prose_of(coll, key) -> str:
    """The rendered block for one collection prose slot, or "" when the collection declares none.
    Every caller keeps its own fallback, so a collection with no prose renders exactly as before."""
    prose = (coll or {}).get("prose")
    if not isinstance(prose, dict):
        return ""
    return _prose_block(prose.get(key))


def collection_page(*, cid, coll, member_slugs, member_smeta, base, member_points=None,
                    member_facts=None, level_counts=None, formats=None,
                    og_image=None, member_datasets=None) -> str:
    """The collection page as an EXPLORATORY layer, not a catalogue record.

    `member_facts` ({slug: row}), `level_counts` ({level: n stations}) and `formats` are rollups the
    emitter computes from the SAME served documents the member survey pages render from. All three
    are optional: a caller that supplies none gets the hero, the map and the member list, and the
    sections those rollups would fill are simply not written.

    `og_image` is the absolute URL of the card the emitter has already written for this collection,
    or None for the portal's root card. A collection whose members disclose no position gets no card
    and therefore no URL: an empty coastline would read as a collection with no coverage.

    `member_datasets` ({slug: the stub survey_dataset_stub built for that survey}) is the rollup that
    lets each hasPart member state what it is. The emitter builds it from the same inputs the member
    pages render from; a caller that supplies none gets the bare node, which names a URL and nothing
    else.
    """
    title = (coll or {}).get("title") or cid
    # Only the preview copy is collapsed to one line. The body paragraph and the machine node
    # carry the record's own text, spacing and line breaks included.
    record_desc = " ".join(str((coll or {}).get("description") or "").split())
    desc = (coll or {}).get("description") or f"{title}: a collection of magnetotelluric surveys on AusMT."
    url = f"{base}/collections/{cid}"
    ld = {"@context": "https://schema.org", "@type": "Dataset",
          "name": title, "description": desc, "url": url,
          "identifier": url,
          "isAccessibleForFree": True,
          "includedInDataCatalog": {"@type": "DataCatalog", "name": "AusMT", "url": base + "/"},
          "measurementTechnique": "magnetotellurics",
          "variableMeasured": "magnetotelluric transfer function",
          # A nested Dataset is an ITEM to a search engine, evaluated on its own terms, so a member
          # that names only a URL is an invalid item with no name and no description. Each member
          # restates the four values its own page publishes, read from the shared derivation.
          "hasPart": [(member_datasets or {}).get(s)
                      or {"@type": "Dataset", "url": f"{base}/surveys/{s}"}
                      for _lbl, s in member_slugs],
          "keywords": _keywords(*[(m or {}).get("org") for m in member_smeta], title)}
    # licence / creators / temporal coverage roll up from the member surveys' own served records:
    # a single shared licence is stated; mixed licences state nothing (never overclaim).
    lics = {(_LICENSE_URLS.get((m or {}).get("lic"), (m or {}).get("lic")))
            for m in member_smeta if (m or {}).get("lic")}
    if len(lics) == 1:
        ld["license"] = next(iter(lics))
    orgs = []
    for m in member_smeta:
        name = (m or {}).get("org")
        if name and name not in [o["name"] for o in orgs]:
            orgs.append({"@type": "Organization", "name": name})
    if orgs:
        ld["creator"] = orgs
    y0 = [m.get("year_start") for m in member_smeta if (m or {}).get("year_start")]
    y1 = [m.get("year_end") for m in member_smeta if (m or {}).get("year_end")]
    if y0:
        ld["temporalCoverage"] = f"{min(y0)}/{max(y1)}" if y1 else f"{min(y0)}/.."
    scatter = _collection_scatter([lbl for lbl, _s in member_slugs], member_points, title)

    # ---- hero: what it is, where it is, how large it is ----
    # Chips state the rollup's OWN type and status and nothing else: a discovery layer never
    # asserts a taxonomy its record does not carry.
    chips = "".join(f'<span class="idxchip">{_e(str(v))}</span> '
                    for v in ((coll or {}).get("type"), (coll or {}).get("status")) if v)
    lede_text = _first_sentences(desc, limit=1)
    lede = f'<p class="lede">{_e(lede_text)}</p>' if lede_text else ""

    facts = list((member_facts or {}).values())

    def tile(num, lab):
        return f'<div class="cstat"><div class="cnum">{num}</div><div class="clab">{lab}</div></div>'
    # Headline metrics the brief asks for: how many surveys, how many stations, what band, what
    # years. NOT the angular extent it calls unhelpful, because the map above says it better.
    tiles = [tile(len(member_slugs), "surveys")]
    n_stations = int((coll or {}).get("n_stations") or 0)
    if n_stations:
        tiles.append(tile(f"{n_stations:,}", "stations"))
    pmins = [f["period_min_s"] for f in facts if f.get("period_min_s") is not None]
    pmaxs = [f["period_max_s"] for f in facts if f.get("period_max_s") is not None]
    if pmins and pmaxs:
        tiles.append(tile(f'{_range(_fmt_period(min(pmins)), _fmt_period(max(pmaxs)))} s',
                          "period coverage"))
    ystart = [m.get("year_start") for m in member_smeta if (m or {}).get("year_start")]
    yend = [m.get("year_end") for m in member_smeta if (m or {}).get("year_end")]
    if ystart:
        span = (f"{min(ystart)}" if yend and min(ystart) == max(yend)
                else _range(min(ystart), max(yend)) if yend else f"{min(ystart)}")
        tiles.append(tile(_e(span), "years"))
    stats = f'<div class="cstats">{"".join(tiles)}</div>'

    # ---- data available: rolled up from served facts only ----
    avail = []
    fmt_names = [_BUNDLE_LABELS.get(f, (f, ""))[0] for f in (formats or [])]
    if fmt_names:
        avail.append(f"<dt>Transfer functions</dt><dd>{' &#183; '.join(_e(n) for n in fmt_names)}"
                     "</dd>")
    for level_key, _badge, name in _TS_LEVELS:
        n = (level_counts or {}).get(level_key)
        if n:
            avail.append(f"<dt>{_e(name)}</dt><dd>{n:,} stations</dd>")
    data_section = ""
    if avail:
        # A collection that declares its own prose for this section speaks for itself; the engine
        # sentence is the fallback for one that does not. Either way the section must still say
        # that the data are the members' own, never the collection's as a single download.
        data_intro = _prose_of(coll, "data") or (
            '<p class="collprose">A collection groups surveys for discovery; each member survey '
            "publishes its own data under its own licence, and the rows below say what exists "
            f"across the {len(member_slugs)} members rather than offering the collection as one "
            "download.</p>\n")
        data_section = ('<h2 id="data">Data available</h2>\n'
                        f"{data_intro}"
                        f"<dl>{''.join(avail)}</dl>\n")

    # ---- member surveys, the brief's compact list ----
    rows = []
    for lbl, slug in member_slugs:
        row = (member_facts or {}).get(slug) or {}
        types = row.get("types") or {}
        bits = [_e(str(row.get("org") or "")),
                _plural(int(row["n_stations"]), "station") if row.get("n_stations") else "",
                _e(" / ".join(str(t) for t in sorted(types))) if types else "",
                _e(str(row.get("years") or "")),
                (f'{_range(_fmt_period(row["period_min_s"]), _fmt_period(row["period_max_s"]))} s'
                 if row.get("period_min_s") is not None and row.get("period_max_s") is not None
                 else "")]
        facts_line = _facts_line(bits)
        # The link text is the member's label, the display title the survey page, the hub card, the
        # map legend and every dot title above all print, never the formal title in the survey
        # document: two wordings for one survey on one page would read as two surveys.
        rows.append(f'<div class="mem"><p class="memt">'
                    f'<a href="/surveys/{_e(slug)}">{_e(lbl or row.get("title") or slug)}</a></p>'
                    + (f'<p class="memfacts">{facts_line}</p>' if facts_line else "")
                    + "</div>")
    # The curator's prose WRAPS the generated roll-call rather than replacing it: what a member
    # survey is goes before the cards, and any explanation of how to read them goes after.
    members_section = (f'<h2 id="surveys">Member surveys</h2>\n'
                       f'{_prose_of(coll, "members_before")}'
                       f'<div class="memlist">{"".join(rows)}</div>\n'
                       f'{_prose_of(coll, "members_after")}') if rows else ""

    # ---- participating organisations: names the members declare, ROR-linked, no logos ----
    org_bits, seen_orgs = [], set()
    for lbl, slug in member_slugs:
        row = (member_facts or {}).get(slug) or {}
        name = str(row.get("org") or "").strip()
        if not name or name in seen_orgs:
            continue
        seen_orgs.add(name)
        ror = str(row.get("org_ror") or "").strip()
        org_bits.append(f'<a href="{_e(ror)}">{_e(name)}</a>' if ror else _e(name))
    # The prose precedes the roll-call and never replaces it: the list is generated from the member
    # records, so a curator paragraph can qualify what the names mean but cannot restate them.
    orgs_section = (f'<h2 id="organisations">Participating organisations</h2>\n'
                    f'{_prose_of(coll, "organisations")}'
                    f'<p class="collprose">{" &#183; ".join(org_bits)}</p>\n') if org_bits else ""

    body = (
        f'<p class="crumb"><a href="/">AusMT</a> / <a href="/collections">collections</a> / '
        f"{_e(title)}</p>\n"
        f"<h1>{_e(title)}</h1>\n"
        + (f"<p>{chips}</p>\n" if chips else "")
        + f"{lede}\n"
        # The map and the headline metrics share one hero container so the numbers ride BESIDE the
        # map on a wide screen. Stacked, an 820px map stands tall enough to push the four figures
        # off the first screen, and a reader had to scroll the whole hero to learn how many surveys
        # and stations the collection holds. The survey page's hero already reads this way; below
        # the breakpoint the rail falls back under the map.
        + f'<div class="collhero"><div>{scatter}</div>{stats}</div>\n'
        + f'<p><a class="navbtn" href="/#/collection/{_e(cid)}">Open in the interactive portal</a></p>\n'
        + '<h2 id="about">About</h2>\n'
        + (_prose_of(coll, "about") or f'<p class="collprose">{_e(desc)}</p>\n')
        + data_section
        + members_section
        + orgs_section
    )
    return _shell(title=f"{title} - Australian magnetotelluric data - AusMT",
                  # The meta/og description is the RECORD's opening sentence: never the section
                  # prose, which is a page-length payload, and never the fallback the JSON-LD node
                  # keeps, because a preview line no curator wrote states curation as fact. A
                  # record carrying no description ships no line at all.
                  description=_meta_summary(_first_sentences(record_desc, limit=1,
                                                             budget=_META_LIMIT)),
                  canonical=url, body=body, base=base,
                  jsonld=[ld, _breadcrumb(base, [(_SITE_NAME, "/"),
                                                 ("collections", "/collections"),
                                                 (title, f"/collections/{cid}")])],
                  og_image=og_image, nav="navCollections")


# --------------------------------------------------------------------------- the two index pages

_INDEX_MAP_WIDTH = 230          # the surveys index card map
_COLL_INDEX_MAP_WIDTH = 380     # the collections index card map

# The vocabulary named here is the one docs/docs/developer/collection-ids.md declares, and the two
# must not drift: a reader meeting a chip on this hub looks the value up in that page. Every value but
# `other` is named; `other` is the catch-all, and a lede that named it would tell a reader nothing.
# gateway/tests/test_c43_collection_type_vocab.py holds this sentence to that rule.
_COLLECTIONS_LEDE = ("Collections group related surveys for discovery and exploration. A collection "
                     "may be a field programme, a data release, an institutional holding, or a "
                     "compilation of related surveys.")

# The surveys hub's own lede. It sits between the summary line and the list, and answers the question
# a hub page has to answer before its cards can: what IS this list, and what is it for.
_SURVEYS_LEDE = ("Discover magnetotelluric surveys from across Australia. Browse survey coverage, "
                 "acquisition periods and available data.")

# Two arrows, two meanings, used consistently. The RIGHT arrow marks a forward action that stays on
# the site; the UPWARD-RIGHT arrow marks a link that LEAVES the page (an outbound host, or a
# machine-readable document that is not this page). A reader should be able to tell which kind of
# link they are about to follow without reading the URL.
_ARROW_FWD = "&#8594;"
_ARROW_OUT = "&#8599;"

# The hover affordance on a stretched-link card: decoration only, so it is hidden from assistive
# technology (the card already has exactly one real link, and its title is the accessible name).
_CARD_ARROW = f'<span class="idxgo" aria-hidden="true">{_ARROW_FWD}</span>'


def _paragraphs(text) -> list:
    """An abstract's paragraphs: the corpus writes one line per paragraph, so the served string
    carries a newline at each break. A blank line is not a paragraph."""
    return [ln.strip() for ln in str(text or "").split("\n") if ln.strip()]


def _first_sentences(text, *, limit=2, budget=220) -> str:
    """The first sentence or two of a rollup description, cut at a SENTENCE boundary and never
    mid-word: an index card is a summary, and the full text is one click away on the entity page.
    A single over-long opening sentence is kept whole rather than chopped."""
    s = " ".join(str(text or "").split())
    if not s:
        return ""
    parts = [p.strip() for p in re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", s) if p.strip()]
    out = ""
    for part in parts[:limit]:
        cand = (out + " " + part).strip() if out else part
        if out and len(cand) > budget:
            break
        out = cand
    return out


_META_LIMIT = 160


def _meta_summary(text) -> str:
    """A BOUNDED single-line summary for <meta name="description"> and og:description.

    A slice at a fixed offset cuts mid-word, so a long description shipped a link preview ending on
    a broken word. Whole sentences are taken where they fit; where one opening sentence is already
    longer than the budget the cut still falls on a word boundary, never inside a word. The result
    is never longer than the budget, so the page cannot ship an unbounded preview.
    """
    s = " ".join(str(text or "").split())
    if len(s) <= _META_LIMIT:
        return s
    out = _first_sentences(s, limit=2, budget=_META_LIMIT)
    if out and len(out) <= _META_LIMIT:
        return out
    cut = s[:_META_LIMIT - 3]
    if " " in cut:
        cut = cut[:cut.rindex(" ")]
    return cut.rstrip(" ,;:") + "..."


def _plural(n, word) -> str:
    return f"{n:,} {word}" if n == 1 else f"{n:,} {word}s"


def _facts_line(bits) -> str:
    return " &#183; ".join(b for b in bits if b)


# The hub CARDS give each interpunct its air as CSS padding on a span (.sep, _INDEX_CSS), never as
# literal whitespace: text copied off a card must keep reading "1 station &#183; LPMT" with single
# spaces. Page-level summary lines and the entity pages keep the bare join above.
_CARD_SEP = ' <span class="sep">&#183;</span> '


def _card_facts_line(bits) -> str:
    return _CARD_SEP.join(b for b in bits if b)



def _hub_catalogue(*, name, description, url, base) -> dict:
    """The DataCatalog a hub page IS. Emitted BEFORE the breadcrumb, like every other entity node,
    so a consumer reading only the first block gets what the page is about."""
    return {"@context": "https://schema.org", "@type": "DataCatalog",
            "name": name, "description": description, "url": url,
            "isAccessibleForFree": True,
            "publisher": {"@type": "Organization", "name": "AuScope",
                          "url": "https://www.auscope.org.au"},
            "keywords": _keywords()}


# The one script the surveys hub loads, same-origin under /src like the survey page's dialog
# modules: the pages are served under a CSP whose script-src is 'self' alone.
_HUB_SCRIPTS = ("/src/surveys-hub.js",)

# The controls' sort orders, value then label, the first being the static order of the page.
_HUB_SORTS = (("title", "Title, A to Z"), ("stations", "Most stations"),
              ("newest", "Newest first"), ("oldest", "Oldest first"),
              ("org", "Organisation"))


def _card_data(fields) -> str:
    """The data attributes a hub card carries, in a fixed order so the page bytes are stable. A None
    value is written as an empty attribute: the script reads absence, never a placeholder."""
    return "".join(f' data-{k}="{_e("" if v is None else str(v))}"' for k, v in fields.items())


def _hub_controls(vocab, *, n_rows) -> str:
    """The search, filter and sort controls of the surveys hub, rendered HIDDEN. Without script the
    page is the whole list and the form never shows; the script reveals it. The form is a GET to the
    hub's own path, so a submit that reaches the server is a plain reload, and it carries no button:
    the hierarchy is catalogue, survey, data, and the only way off this page is a card's title.

    Every option is a value some row carries, so the controls can never offer a filter the
    catalogue cannot satisfy; the empty option is "any"."""
    def select(name, label, values):
        opts = "".join(f'<option value="{_e(v)}">{_e(v)}</option>' for v in values)
        return (f'<label class="idxsel"><span>{label}</span>'
                f'<select name="{name}"><option value="">Any</option>{opts}</select></label>')
    sorts = "".join(f'<option value="{v}">{t}</option>' for v, t in _HUB_SORTS)
    return (
        '<form class="idxctl" id="idxctl" method="get" action="/surveys" hidden>'
        '<label class="idxq"><span>Search</span>'
        '<input type="search" name="q" autocomplete="off" '
        'placeholder="Title, organisation, region or slug"></label>'
        + select("type", "Data type", sorted(vocab["type"]))
        + select("org", "Organisation", sorted(vocab["org"]))
        + select("region", "Region", sorted(vocab["region"]))
        + select("lic", "Licence", sorted(vocab["lic"]))
        + f'<label class="idxsel"><span>Sort</span><select name="sort">{sorts}</select></label>'
        f'<p class="idxshown" aria-live="polite"><span id="idxShown">{n_rows:,}</span> of '
        f'{n_rows:,} {"survey" if n_rows == 1 else "surveys"} shown'
        ' <a id="idxReset" href="/surveys" hidden>Clear</a></p>'
        '</form>')


def surveys_index_page(*, rows, base, og_image=None) -> str:
    """The /surveys hub: every published survey as one linked row with the facts a reader chooses
    on. Rendered from the catalogue rollups alone (mtcat.json / surveys.json), so it states nothing
    the served documents do not already publish and needs no survey-metadata read.

    Rows carry: slug, title, org, region, n_stations, years, year_start, year_end, types {type: n},
    period_min_s, period_max_s, lic, doi, points [(lon, lat, type)]. The card is a DISCOVERY
    SUMMARY, not a miniature survey record: no abstract, and exactly one action (the title link).

    The hub is searchable, filterable and sortable in the browser, and the page stays the whole
    list without script: every card carries its facts as data attributes, the controls are rendered
    HIDDEN with option lists drawn from the rows themselves (so the script can offer nothing the
    catalogue does not carry), and one same-origin file, /src/surveys-hub.js, reveals and drives
    them. The static order is by title, which is also the controls' default sort."""
    base = (base or "").rstrip("/")
    url = f"{base}/surveys"
    rows = sorted(rows or [], key=lambda r: (str(r.get("title") or ""), str(r.get("slug") or "")))
    n_stations = sum(int(r.get("n_stations") or 0) for r in rows)
    defs, ref = au_outline_defs(_INDEX_MAP_WIDTH)
    cards = []
    vocab = {"type": set(), "org": set(), "region": set(), "lic": set()}
    for r in rows:
        slug = str(r.get("slug") or "")
        title = str(r.get("title") or slug)
        types = r.get("types") or {}
        type_bit = " / ".join(str(t) for t in types) if types else ""
        pmin, pmax = r.get("period_min_s"), r.get("period_max_s")
        period = (f'{_range(_fmt_period(pmin), _fmt_period(pmax))} s'
                  if pmin is not None and pmax is not None else "")
        licence = _fmt_licence(r.get("lic"))
        facts = _card_facts_line([
            _e(_plural(int(r.get("n_stations") or 0), "station")),
            _e(type_bit), _e(str(r.get("years") or "")), _e(period), _e(licence),
            '<span class="idxdoi">DOI</span>' if r.get("doi") else ""])
        svg = _minimap_svg(r.get("points") or [], width=_INDEX_MAP_WIDTH, outline_ref=ref,
                           label=f"{title} location in Australia")
        # Organisation and location, one unlabelled line: the only thing that can say which is
        # which is ink. Two muted shades, the organisation the brighter of the two, because "who
        # collected this" is the coarser filter a reader applies first.
        org_line = _card_facts_line([
            f'<span class="idxorgn">{_e(str(r.get("org") or ""))}</span>' if r.get("org") else "",
            f'<span class="idxloc">{_e(str(r.get("region") or ""))}</span>' if r.get("region")
            else ""])
        org = str(r.get("org") or "")
        region = str(r.get("region") or "")
        vocab["type"].update(str(t) for t in types)
        if org:
            vocab["org"].add(org)
        if region:
            vocab["region"].add(region)
        if licence:
            vocab["lic"].add(licence)
        # The facts the controls read, one attribute each, in the card's own values: the script
        # never parses the printed line. A year the record does not state is an empty attribute.
        data = _card_data({
            "slug": slug, "title": title, "org": org, "region": region,
            "stations": int(r.get("n_stations") or 0),
            "y0": r.get("year_start"), "y1": r.get("year_end"),
            "types": " ".join(str(t) for t in types), "lic": licence,
            "doi": "1" if r.get("doi") else ""})
        cards.append(
            f'<article class="idxcard"{data}><div>{svg}</div><div>'
            f'<h2 class="idxt"><a href="/surveys/{_e(slug)}">{_e(title)}</a></h2>'
            f'<p class="idxorg">{org_line}</p>'
            f'<p class="idxfacts">{facts}</p></div>'
            f'{_CARD_ARROW}</article>')
    controls = _hub_controls(vocab, n_rows=len(rows))
    # The page-level counts go through _plural like the card counts do: a corpus of one is a real
    # state (it is where every new deployment starts), and the summary line and the description are
    # the two strings a reader and a search result actually read.
    summary = _facts_line([_plural(len(rows), "survey"), _plural(n_stations, "station")])
    desc = (f"Every magnetotelluric survey published on AusMT: {_plural(len(rows), 'survey')} and "
            f"{_plural(n_stations, 'station')}, with coverage, data types, licences and downloads.")
    # The footer's status slot, in the SPA counter's own grammar (bold figure, muted noun,
    # interpunct). The SPA's counter reports LIVE map state, which a static page has none of; this
    # hub does have a count to state, and it is the catalogue's own.
    counts = (f'<div class="counts"><b>{len(rows):,}</b> '
              f'{"survey" if len(rows) == 1 else "surveys"} &#183; '
              f'<b>{n_stations:,}</b> {"station" if n_stations == 1 else "stations"}</div>')
    body = (
        f'<p class="crumb"><a href="/">AusMT</a> / surveys</p>\n'
        "<h1>Surveys</h1>\n"
        f'<p class="idxsum">{summary}</p>\n'
        f'<p class="idxlede">{_SURVEYS_LEDE}</p>\n'
        f"{controls}\n"
        f"{defs}\n"
        f'<div class="idxlist">{"".join(cards)}</div>\n')
    return _shell(title="Surveys - magnetotelluric survey data - AusMT",
                  description=desc, canonical=url, body=body, base=base,
                  jsonld=[_hub_catalogue(name="AusMT surveys", description=desc, url=url,
                                        base=base),
                          _breadcrumb(base, [(_SITE_NAME, "/"), ("surveys", "/surveys")])],
                  extra_css=_INDEX_CSS, nav="navSurveys", status=counts,
                  og_image=og_image, scripts=_HUB_SCRIPTS)


def collections_index_page(*, rows, base, og_image=None) -> str:
    """The /collections hub. Rows carry: cid, title, description, n_surveys, n_stations, type,
    status, member_labels, member_points {label: [(lon, lat)]}. ONLY the fields the collections
    rollup actually carries are rendered: a collection whose record declares no type or status
    shows neither, because a discovery layer never asserts a taxonomy its members did not."""
    base = (base or "").rstrip("/")
    url = f"{base}/collections"
    rows = sorted(rows or [], key=lambda r: (str(r.get("title") or ""), str(r.get("cid") or "")))
    defs, ref = au_outline_defs(_COLL_INDEX_MAP_WIDTH)
    cards = []
    for r in rows:
        cid = str(r.get("cid") or "")
        title = str(r.get("title") or cid)
        chips = "".join(f'<span class="idxchip">{_e(str(v))}</span> '
                        for v in (r.get("type"), r.get("status")) if v)
        scatter = _collection_scatter(r.get("member_labels") or [], r.get("member_points") or {},
                                      title, width=_COLL_INDEX_MAP_WIDTH, legend=False,
                                      outline_ref=ref)
        blurb = _first_sentences(r.get("description"))
        chip_row = f"<p>{chips}</p>" if chips else ""
        desc_row = f'<p class="idxdesc">{_e(blurb)}</p>' if blurb else ""
        counts = _card_facts_line([_e(_plural(int(r.get("n_surveys") or 0), "survey")),
                                   _e(_plural(int(r.get("n_stations") or 0), "station"))])
        cards.append(
            '<article class="idxccard">'
            f'<h2 class="idxt"><a href="/collections/{_e(cid)}">{_e(title)}</a></h2>'
            f"{chip_row}{scatter}{desc_row}"
            f'<p class="idxfacts">{counts}</p>'
            f'<p class="idxact"><a href="/collections/{_e(cid)}">Explore collection '
            f"{_ARROW_FWD}</a></p>"
            "</article>")
    desc = (f"Collections on AusMT: {_plural(len(rows), 'curated grouping')} of related "
            "magnetotelluric surveys, each linking the surveys it gathers.")
    body = (
        f'<p class="crumb"><a href="/">AusMT</a> / collections</p>\n'
        "<h1>Collections</h1>\n"
        f'<p class="idxlede">{_COLLECTIONS_LEDE}</p>\n'
        f"{defs}\n"
        f'<div class="idxgrid">{"".join(cards)}</div>\n')
    return _shell(title="Collections - Australian magnetotelluric data - AusMT",
                  description=desc, canonical=url, body=body, base=base,
                  jsonld=[_hub_catalogue(name="AusMT collections", description=desc, url=url,
                                        base=base),
                          _breadcrumb(base, [(_SITE_NAME, "/"), ("collections", "/collections")])],
                  extra_css=_INDEX_CSS, nav="navCollections", og_image=og_image)


# --------------------------------------------------------------------------- og cards (Pillow)

def _og_available() -> bool:
    """Whether the card renderer is reachable. A corpus with surveys REQUIRES it and the emitter
    refuses without it; this gate is what lets a corpus with no cards to draw still build."""
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


_CARD_SIZE = (1200, 630)
_CARD_MARGIN = 60                 # the text margin every card's left column sits on
_CARD_WORDMARK = "ausmt.auscope.org.au"
_CARD_WORDMARK_Y = 470
_CARD_WORDMARK_SIZE = 34

# The kind label between the lockup and the title: it names what the reader has landed on before the
# title does. Tracked caps, in an ink muted enough to sit under the title without competing with it.
_CARD_KIND_SIZE = 22
_CARD_KIND_Y = 138
_CARD_KIND_TRACKING = 2
_CARD_KIND_INK = (150, 165, 195)

_CARD_TITLE_SIZES = (70, 57, 48, 40)
_CARD_TITLE_Y = 168
# Where the block below the title starts when the title leaves room for it, so a card whose title
# fits on one line keeps the baselines the design was drawn on whatever size that line landed at.
_CARD_BLOCK_FLOOR = 268
# The clear space the block keeps above the address's own first ink row. The address and the AuScope
# lockup close the column on fixed lines, and a block set up against them reads as one run of type
# rather than as a signature under a block.
_CARD_BLOCK_CLEAR = 16
# The block's fit ladder, as (type scale, leading scale) in the order the column gives things up.
# A value the survey disclosed is never discarded to make room, so the last pair holds the most a
# card can carry clear of the address and the walk always has an answer.
_CARD_BLOCK_FITS = ((1.0, 1.0), (1.0, 0.9), (1.0, 0.8),
                    (0.9, 0.9), (0.9, 0.8), (0.8, 0.8), (0.7, 0.8))
# The card's flat field: the root card artwork's own ground, so the three families a link preview
# can land on read at one brightness rather than as two slightly different dark blues.
_CARD_GROUND = (7, 22, 47)
# The SURVEY card's text column. It stops well short of the map panel's outset edge, because the
# gutter between a 70 px title and a bordered panel has to read as space rather than as a near miss;
# the ladder above steps the type down inside this width, it does not widen the column.
_CARD_TEXT_WIDTH = 476
# The map panel's air: what it keeps against the card's right edge, and the gutter it keeps against
# the text column. One number, because the two have to read as the same amount of space.
_CARD_PANEL_AIR = 34
_CARD_PANEL_INSET = 16            # the panel frame's outset from the map it holds
# The SURVEY card's footprint panel, as the map box the frame is outset from. It is the same box on
# every card: a panel fitted to its own data changes the card's composition per survey, and an
# east-west traverse collapses it to a strip with the rest of the card left empty.
_CARD_PANEL = (640, 70, 1150, 560)
# The share of the panel kept clear on every side. A station on the frame reads as a footprint that
# runs off the card, so the extent is fitted inside this band rather than up against the rule.
_CARD_PANEL_PAD = 0.10

# The AusMT mark opening the card's left column, and the height it is drawn at. It is square, so the
# height is the whole geometry; the pinned export is a whole multiple of it (see gen_brand.py), so
# the resample is a clean box rather than an arbitrary ratio.
_CARD_CORNER_SIZE = 52
_CARD_CORNER_Y = 44

# The Australia locator inset's opacity. The inset covers part of the footprint it is explaining,
# and an opaque panel hides exactly the stations a reader is trying to count, so the panel and its
# coastline are composited at this alpha and only the centre marker stays opaque.
_CARD_INSET_ALPHA = 0.7

# The collection card's map, as a multiple of the survey card's panel width. A collection map is
# read for its SHAPE (which parts of the continent a programme covers) rather than for a single
# footprint, and at the survey card's width that shape arrives at about a third of this size in a
# feed. The panel keeps _CARD_PANEL_AIR on the card's edge, and the text column below is what the
# enlarged panel leaves at the same air on the other side.
_COLL_CARD_MAP_WIDTH = 510
_COLL_CARD_MAP_SCALE = 1.2
_COLL_CARD_MAP_PX = round(_COLL_CARD_MAP_WIDTH * _COLL_CARD_MAP_SCALE)
_COLL_CARD_TEXT_WIDTH = (_CARD_SIZE[0] - _CARD_PANEL_AIR - 2 * _CARD_PANEL_INSET
                         - _COLL_CARD_MAP_PX - _CARD_PANEL_AIR - _CARD_MARGIN)

# The hub cards, as (the name their card and their reserved slot take, the kind label they carry,
# the title they set). A survey slugged like one of these would overwrite that hub's card, so the
# emitter refuses the slug rather than letting a hub page advertise a survey.
_HUB_CARDS = (("surveys", "SURVEYS", "Surveys"),
              ("collections", "COLLECTIONS", "Collections"))
# The line under each hub card's title, as the lines it is set on. The surveys hub sets the brand
# tagline, broken where the root card breaks it; the join of those two lines must equal the brand
# file's tagline. The collections hub says what a collection is instead of repeating the tagline.
_HUB_CARD_LINES = {"surveys": ("Australia's Magnetotelluric", "Data Portal"),
                   "collections": ("Curated programmes, regions,", "provinces and thematic datasets")}
# The hub card's artwork lattice, as columns x rows over the drawing extent. It is a whole multiple
# of the brand mark's own grid, so the card draws the SAME silhouette the mark does at a finer
# resolution: the mark is a simplified figure that has to survive a browser tab, while a card is
# read at preview size, where that lattice reads as a logo rather than as the continent. Six times
# the mark's pitch is the coarsest lattice on which Tasmania keeps its shape rather than a block.
_HUB_CARD_GRID = (126, 108)
# The box the lattice is fitted into, centred inside it. It keeps clear of the text column's edge by
# more than the survey card's panel gutter, because these dots carry no frame to separate them from
# the type beside them.
_HUB_CARD_BOX = (600, 30, 1180, 600)
# The factor the artwork is drawn at before it is resampled down. A disc drawn straight onto the
# card has hard stepped edges at this radius, and a lattice of them reads as a screen door rather
# than as the brand's artwork. Every further step costs bytes a link-preview fetcher pays for: the
# resampled edges are what a PNG compresses worst, and the third step buys no visible roundness.
_HUB_CARD_SUPERSAMPLE = 2
# What one card may weigh. Crawlers fetch these on every share, and the artwork is a field of
# resampled edges, which is the one thing a PNG cannot pack down.
_HUB_CARD_BUDGET = 300 * 1024

# The AuScope lockup that closes the left column: its drawn height, and the clear space it keeps
# above the card's bottom edge. It is never taller than the AusMT mark that opens the column, so the
# acknowledgement cannot outweigh the resource identity it acknowledges.
_CARD_LOCKUP_SIZE = 46
_CARD_LOCKUP_BASE = 44
# Where the shipped lockup is cut out of the wider vendored artwork. The columns to the right of it
# carry a second organisation's mark and a descriptor line that is unreadable at card height, and a
# line nobody can read is a line the card should not set.
_AUSCOPE_CROP_X = 1200

# The assets the cards draw with. They ship BESIDE this module rather than being read from
# portal/vendor/, because the engine image carries no portal tree: an emitter that reached across to
# the portal would draw an unsigned card in exactly the environment that serves the corpus. Each is
# pinned against the portal's own copy, so there is still one asset behind each of them.
_CARD_LOCKUP = Path(__file__).resolve().parent / "_auscope_lockup.png"
_CARD_CORNER_MARK = Path(__file__).resolve().parent / "_ausmt_mark.png"
_CARD_ADDRESS_FACE = Path(__file__).resolve().parent / "_inter_bold.ttf"

# The brand's declared geometry, palette and proportions. contract/ is a SIBLING of engine/ and the
# engine image ships it, so this resolves in the image as well as in a source tree.
_BRAND_JSON = Path(__file__).resolve().parents[2] / "contract" / "brand.json"


@functools.lru_cache(maxsize=1)
def _brand() -> dict:
    """The brand file, read once per process.

    Every number the cards take from it is read HERE at draw time rather than restated as a card
    literal: a card that carried its own copy of the accent hex or of the wordmark's proportion
    could drift from every other surface that renders the same brand."""
    with open(_BRAND_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def _brand_stop(name: str):
    """One palette stop's (r, g, b), by the name the brand file gives it."""
    for stop in _brand()["palette"]["stops"]:
        if stop["name"] == name:
            return _rgb(stop["hex"])
    raise KeyError(name)


def _rgb(colour):
    """'#RRGGBB' as the (r, g, b) tuple the raster cards draw with, so a card and the SVG panel it
    previews can share one declared colour instead of each carrying its own literal."""
    h = str(colour).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _brand_ramp(t):
    """The brand's declared stop ramp at `t` in [0, 1], as (r, g, b).

    Linear in sRGB between the two stops `t` falls between, which is what an SVG gradient does and
    what the established artwork's own blend looks like. The stops and their positions are read from
    the brand file, so the ramp here and the mark's mapped colours are one declaration."""
    stops = _brand()["palette"]["stops"]
    for a, b in zip(stops, stops[1:]):
        if t <= b["position"] or b is stops[-1]:
            span = b["position"] - a["position"]
            u = 0.0 if span == 0 else min(1.0, max(0.0, (t - a["position"]) / span))
            return tuple(round(x + (y - x) * u)
                         for x, y in zip(_rgb(a["hex"]), _rgb(b["hex"])))
    raise ValueError(f"the declared stops do not cover {t}")


def _brand_dot_radius(pitch, size_px):
    """A lattice dot's radius: the brand's declared ratio for an output of `size_px`, times the
    lattice pitch. Small outputs take fuller dots so the silhouette closes instead of dissolving,
    which is a band the brand file declares rather than a rule restated here."""
    bands = _brand()["geometry"]["radius_ratio_by_output_size"]
    ratio = bands["above"]
    for band in bands["bands"]:
        if size_px <= band["max_px"]:
            ratio = band["ratio"]
            break
    return pitch * ratio


def _on_land(lon, lat) -> bool:
    """Whether this coordinate falls inside any coastline ring, by even-odd crossing count.

    EVERY ring is tested, not the mainland alone: the coastline carries Tasmania and the islands,
    and a ring the lattice skipped would be land the artwork silently left out."""
    for ring in au.COAST:
        hit = False
        j = len(ring) - 1
        for i, (xi, yi) in enumerate(ring):
            xj, yj = ring[j]
            if (yi > lat) != (yj > lat) and lon < xi + (lat - yi) * (xj - xi) / (yj - yi):
                hit = not hit
            j = i
        if hit:
            return True
    return False


@functools.lru_cache(maxsize=4)
def _lattice_cells(cols, rows):
    """[(col, row)] for every cell of a `cols` x `rows` lattice over the drawing extent whose centre
    falls on land, in reading order.

    This is the construction the brand mark's own dot list comes from: run at the mark's grid it
    reproduces that list cell for cell, which is what makes the hub card's finer lattice the same
    silhouette at a second resolution rather than a second silhouette."""
    ext = au.EXTENT
    w, e, s, n = ext["w"], ext["e"], ext["s"], ext["n"]
    return tuple((i, j)
                 for j in range(rows)
                 for i in range(cols)
                 if _on_land(w + (i + 0.5) * (e - w) / cols, n - (j + 0.5) * (n - s) / rows))


def _card_mark(path, height):
    """One mark image at `height` pixels, at its own aspect."""
    from PIL import Image
    with Image.open(path) as src:
        mark = src.convert("RGBA")
        return mark.resize((round(height * mark.width / mark.height), height), Image.LANCZOS)


def _card_ausmt_lockup(img, d):
    """The AusMT lockup opening the card's left column, on the same text margin the title sits on.

    It leads rather than trails because it names the site the card belongs to. The word's size, its
    gap from the mark and its ink are read from the brand file and scaled by the mark's height, so
    the lockup here and the lockup on every other surface are one set of proportions rather than two
    that happen to agree. The word centres on the mark's INK box, not on its em box, which would pay
    out a descent this string does not use and sit the word high."""
    prop = _brand()["proportions"]
    mark = _card_mark(_CARD_CORNER_MARK, _CARD_CORNER_SIZE)
    img.paste(mark, (_CARD_MARGIN, _CARD_CORNER_Y), mark)
    word = _brand()["brand"]
    font = _card_address_font(round(prop["wordmark_font_size"] * _CARD_CORNER_SIZE))
    gap = round(prop["gap_mark_to_wordmark"] * _CARD_CORNER_SIZE)
    box = d.textbbox((0, 0), word, font=font)
    d.text((_CARD_MARGIN + mark.width + gap,
            _CARD_CORNER_Y + round((_CARD_CORNER_SIZE - (box[3] - box[1])) / 2) - box[1]),
           word, font=font, fill=_rgb(_brand()["palette"]["wordmark_ink"]["on_dark"]))


def _card_address_line(d):
    """The address, on a line of its own on the card's text margin, in the brand's coral accent.

    It carries no mark beside it: the column already opens with the AusMT lockup and closes with the
    AuScope one, and a third mark on this line would read as a logo with a caption."""
    d.text((_CARD_MARGIN, _CARD_WORDMARK_Y), _CARD_WORDMARK,
           font=_card_address_font(_CARD_WORDMARK_SIZE), fill=_brand_stop("coral"))


def _card_auscope_lockup(img):
    """The AuScope lockup, white, last in the card's left column.

    It sits on the same text margin every line above it does, and its clear space against the card's
    bottom edge is declared rather than derived, so the column ends on one line across every card
    family whatever the block above it does."""
    lockup = _card_mark(_CARD_LOCKUP, _CARD_LOCKUP_SIZE)
    img.paste(lockup, (_CARD_MARGIN, img.height - _CARD_LOCKUP_BASE - _CARD_LOCKUP_SIZE), lockup)


def _card_font(size):
    """Pillow's bundled scalable default face (no font files shipped or fetched)."""
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                     # Pillow < 10.1: tiny bitmap face, still legible
        return ImageFont.load_default()


def _card_address_font(size):
    """Inter Bold, the one face the address is set in on every card family.

    The generated cards draw the rest of their type in Pillow's bundled face, which ships with the
    library and so cannot go missing; the ADDRESS is the string the root card's hand-made artwork
    also carries, and that artwork is set in Inter Bold. Sharing the face is what makes the three
    families' signature rows one row rather than three that happen to say the same thing.

    BASIC layout is pinned, not defaulted: Pillow picks Raqm when its wheel bundles libraqm and
    Basic when it does not, and the two shape text differently, so the same call would render
    different pixels on a developer's wheel and on CI's."""
    from PIL import ImageFont
    return ImageFont.truetype(str(_CARD_ADDRESS_FACE), size,
                              layout_engine=ImageFont.Layout.BASIC)


def _card_lines(d, text, font, width, max_lines):
    """(lines, whether the WHOLE string fitted). Word boundaries only.

    A title that is silently cut is a title the card gets wrong, so the caller steps the type down
    while the whole string still fits and truncates only when nothing does."""
    lines, cur = [], ""
    for word in str(text).split():
        trial = f"{cur} {word}".strip()
        if cur and d.textlength(trial, font=font) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    whole = (len(lines) <= max_lines
             and all(d.textlength(ln, font=font) <= width for ln in lines))
    return lines[:max_lines] or [""], whole


def _card_title_options(d, title, width, max_lines):
    """Every (size, lines) the whole title fits in, in the order the design prefers them.

    The ladder is walked ONE LINE AT A TIME first, so a title that fits on a single line keeps the
    largest type that holds it; only when the smallest size still overflows does the block wrap, and
    it then walks the ladder again at each line count up to max_lines. The whole list is returned
    rather than the first entry, so the column below can take a later step when the block under the
    title has no room left. A title that is silently cut is a title the card gets wrong, so
    truncation is the last option and it is marked."""
    options = []
    for lines_allowed in range(1, max_lines + 1):
        for size in _CARD_TITLE_SIZES:
            lines, whole = _card_lines(d, title, _card_font(size), width, lines_allowed)
            if whole:
                options.append((size, lines))
    size = _CARD_TITLE_SIZES[-1]
    lines, _ = _card_lines(d, title, _card_font(size), width, max_lines)
    return options + [(size, lines[:-1] + [f"{lines[-1]} ..."])]


def _card_title_block(d, title, width, max_lines):
    """(size, lines) for a title inside a declared column: the option the ladder prefers."""
    return _card_title_options(d, title, width, max_lines)[0]


@functools.lru_cache(maxsize=1)
def _card_block_ceiling() -> int:
    """The row the block's ink may not cross.

    It is the address line's own first ink row less the clear space the column keeps above it, read
    off the face the address is set in rather than declared, so the block and the line under it
    cannot drift apart when either of them moves."""
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    top = d.textbbox((0, _CARD_WORDMARK_Y), _CARD_WORDMARK,
                     font=_card_address_font(_CARD_WORDMARK_SIZE))[1]
    return top - _CARD_BLOCK_CLEAR


def _card_lay_block(d, y, floor_y, rows, width, type_scale, lead_scale):
    """(each line as (y, text, font, ink), the last row its ink reaches) for one fit notch.

    Every row wraps inside the DECLARED column rather than running past it, and an empty value is
    skipped rather than reserved, so the block is shorter by exactly what the survey did not
    disclose: the period band follows whatever fact lines there were rather than standing on a slot
    of its own, so a survey that discloses no region closes the gap instead of leaving a hole.
    Every value the caller passes arrives whole, wrapped where it must be: what the notch cannot
    hold is the caller's answer to give, not this one's."""
    y = max(y, floor_y)
    placed, last = [], y
    for text, size, ink, step in rows:
        if not text:
            continue
        font = _card_font(max(1, round(size * type_scale)))
        leading = max(1, round(step * lead_scale))
        for line in _card_lines(d, text, font, width, 2)[0]:
            placed.append((y, line, font, ink))
            last = max(last, y + d.textbbox((0, 0), line, font=font)[3])
            y += leading
    return placed, last


def _card_block_fit(d, y, floor_y, rows, width, notches=_CARD_BLOCK_FITS):
    """(the block's placed lines, the last row its ink reaches) at the largest of `notches` that
    clears the column's ceiling.

    The measurement is on the glyphs the face sets, not on the nominal point size: a descender
    reaches below the size, so a block that cleared the arithmetic could still print into the
    address. When no notch clears it the last one is returned as it stands, because a card that sets
    every value it was given is worth more than a card that reads tidily by dropping one."""
    for type_scale, lead_scale in notches:
        placed, last = _card_lay_block(d, y, floor_y, rows, width, type_scale, lead_scale)
        if last <= _card_block_ceiling():
            return placed, last
    return placed, last


def _card_left_column(d, title, rows, width, max_title_lines):
    """(the title's size, its lines, the block's placed lines) for a card's whole left column.

    The title and the block are chosen TOGETHER, largest title first. The title has a LADDER and the
    block's sizes are DECLARED, so each title step is offered the block's leading and then gives way
    to the next step rather than setting a fact line below the size declared for it; the block's
    type gives only after the title's whole ladder has run out, which is the last resort that keeps
    every disclosed value on the card. Each block starts at the later of where the title ended and
    its own slot, so a card whose title fits on one line keeps the baselines the design was drawn
    on."""
    options = _card_title_options(d, title, width, max_title_lines)
    for notches in ([n for n in _CARD_BLOCK_FITS if n[0] == 1.0], _CARD_BLOCK_FITS):
        for size, lines in options:
            y = _CARD_TITLE_Y + len(lines) * round(size * 1.18) + 8
            placed, last = _card_block_fit(d, y, _CARD_BLOCK_FLOOR, rows, width, notches)
            if last <= _card_block_ceiling():
                return size, lines, placed
    return size, lines, placed


def _card_tracked(d, xy, text, font, ink, tracking):
    """One line of type with `tracking` px added between letters, and the x it ends at.

    Caps at label size close up on each other, and a label a reader has to resolve letter by letter
    at preview width is a label that has failed; the letters are set one at a time because a face
    carries no tracking of its own."""
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=font, fill=ink)
        x += d.textlength(ch, font=font) + tracking
    return x


def _card_kind_label(d, kind):
    """The word for what the card previews, between the lockup and the title."""
    _card_tracked(d, (_CARD_MARGIN, _CARD_KIND_Y), kind,
                  _card_address_font(_CARD_KIND_SIZE), _CARD_KIND_INK, _CARD_KIND_TRACKING)


def _card_footprint_fit(points, box=_CARD_PANEL, pad=_CARD_PANEL_PAD):
    """A (lon, lat) -> (x, y) that fits every one of `points` inside `box`, centred and padded.

    ONE scale carries both axes, so a traverse arrives as a traverse rather than being stretched to
    fill the panel; the scale is the largest that holds the whole extent inside the padded box, so a
    compact survey is not shrunk away either. What is optimised is the viewport: no station is moved,
    merged or dropped to make a footprint read better. An extent with no width or no height still
    lands in the middle rather than on an edge, which is the single-station case."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    lons = [pt[0] for pt in points]
    lats = [pt[1] for pt in points]
    lo0, la1 = min(lons), max(lats)
    dlo, dla = max(lons) - lo0, la1 - min(lats)
    limits = [side * (1 - 2 * pad) / span
              for side, span in ((bw, dlo), (bh, dla)) if span > 0]
    scale = min(limits) if limits else 1.0
    ox, oy = x0 + (bw - dlo * scale) / 2, y0 + (bh - dla * scale) / 2

    def project(lon, lat):
        return (ox + (lon - lo0) * scale, oy + (la1 - lat) * scale)
    return project


def _og_card(path, *, kind, title, subtitle, region_year, period_line, points):
    """One 1200x630 link-preview card in the portal card's design language: footprint dots,
    Australia locator inset, the survey's key numbers."""
    from PIL import Image, ImageDraw
    W, H = _CARD_SIZE
    ink, panel, line = _CARD_GROUND, (17, 26, 51), (43, 53, 87)
    text, muted, copper, cyan = (255, 255, 255), (143, 163, 176), (239, 114, 86), (79, 195, 217)
    img = Image.new("RGB", (W, H), ink)
    d = ImageDraw.Draw(img)
    font = _card_font

    # footprint panel, right side
    if points:
        lons = [pt[0] for pt in points]
        lats = [pt[1] for pt in points]
        lo0, lo1 = min(lons), max(lons)
        la0, la1 = min(lats), max(lats)
        px0, py0, px1, py1 = _CARD_PANEL
        d.rounded_rectangle([px0 - _CARD_PANEL_INSET, py0 - _CARD_PANEL_INSET,
                             px1 + _CARD_PANEL_INSET, py1 + _CARD_PANEL_INSET], radius=12,
                            fill=panel, outline=line, width=2)
        pr = 4 if len(points) <= 60 else (3 if len(points) <= 200 else 2.2)
        fit = _card_footprint_fit(points)
        for lo, la, _ty in points:
            x, y = fit(lo, la)
            d.ellipse([x - pr, y - pr, x + pr, y + pr], fill=cyan)
        # Australia locator inset, bottom-right over the panel. It is drawn on its own layer and
        # composited at _CARD_INSET_ALPHA, because the inset sits over the footprint it is
        # explaining and an opaque panel hides exactly the stations a reader is trying to count.
        # The centre marker is drawn afterwards, on the card, so the one mark that says WHERE stays
        # at full strength.
        ext = au.EXTENT
        iw = 190
        ih = round(iw * (ext["n"] - ext["s"]) / (ext["e"] - ext["w"]))
        ix, iy = W - iw - 36, H - ih - 36
        inset = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        idr = ImageDraw.Draw(inset)
        idr.rounded_rectangle([ix - 10, iy - 10, ix + iw + 10, iy + ih + 10], radius=10,
                              fill=ink + (255,), outline=line + (255,), width=2)

        def ip(lon, lat):
            return (ix + (lon - ext["w"]) / (ext["e"] - ext["w"]) * iw,
                    iy + (ext["n"] - lat) / (ext["n"] - ext["s"]) * ih)
        for ring in au.COAST:
            idr.polygon([ip(lo, la) for lo, la in ring],
                        fill=(20, 29, 54, 255), outline=(49, 64, 107, 255))
        # The layer's own alpha channel, scaled: scaling the CHANNEL rather than each fill keeps
        # the anti-aliased edges the shapes were drawn with instead of re-cutting them.
        img.paste(inset, (0, 0),
                  inset.getchannel("A").point(lambda a: round(a * _CARD_INSET_ALPHA)))
        cx, cy = ip((lo0 + lo1) / 2, (la0 + la1) / 2)
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=copper)
        d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], outline=copper, width=2)

    _card_ausmt_lockup(img, d)
    _card_kind_label(d, kind)
    # The text column, on the declared width. Nothing steps outside it: the title walks the ladder
    # and wraps, and the fact lines wrap, so a long survey name or a three-state region never runs
    # into the footprint panel beside it.
    tsize, lines, block = _card_left_column(
        d, title, ((subtitle, 29, muted, 42), (region_year, 29, muted, 42),
                   (period_line, 26, (201, 212, 232), 40)), _CARD_TEXT_WIDTH, 2)
    y = _CARD_TITLE_Y
    for ln in lines:
        d.text((_CARD_MARGIN, y), ln, font=font(tsize), fill=text)
        y += round(tsize * 1.18)
    for by, line, bfont, bink in block:
        d.text((_CARD_MARGIN, by), line, font=bfont, fill=bink)
    _card_address_line(d)
    _card_auscope_lockup(img)
    img.save(path, "PNG", optimize=True)


def _og_collection_card(path, *, kind, title, facts_line, taxonomy_line, coverage_line,
                        member_labels, member_points) -> bool:
    """One 1200x630 link-preview card per collection: the member-coloured footprint the collections
    hub card draws, at raster scale. Returns whether a card was written.

    The palette and the member ORDER are the hub card's, byte for byte (_member_colours over the
    members that declare a position), so one survey carries the same colour on the hub, on the
    collection page's own map and here. Two things deliberately differ from the SVG:

      - the dot radius is the SURVEY card's raster rule, not the hub's. A link preview is resampled
        to roughly a third of this width by the clients that show it, and the hub's rule scaled to
        this panel gives a radius under 1.5 px at AusLAMP density: those dots disappear.
      - the dots are opaque. Translucency on the hub buys a readable overlap for a map that can be
        hovered and has a legend; this card has neither, so it buys nothing and costs contrast.

    NO locator inset: a grouping of surveys has no single location to point at, and the centroid of
    a continent-spanning programme is a place no member of it occupies. A collection whose members
    disclose no position at all gets NO CARD rather than a bare coastline, which would read as a
    collection with no coverage."""
    from PIL import Image, ImageDraw
    present = [lbl for lbl in member_labels if (member_points or {}).get(lbl)]
    palette = _member_colours(len(present))
    pts = []
    for i, lbl in enumerate(present):
        colour = _rgb(palette[i])
        pts += [(lon, lat, colour) for lon, lat in member_points[lbl]]
    if not pts:
        return False

    W, H = _CARD_SIZE
    ink = _CARD_GROUND
    text, muted = (255, 255, 255), (143, 163, 176)
    img = Image.new("RGB", (W, H), ink)
    d = ImageDraw.Draw(img)

    # ---- the member footprint, enlarged into the slack the survey card's panel slot leaves ----
    # The map is the survey card's panel width at _COLL_CARD_MAP_SCALE. The panel keeps
    # _CARD_PANEL_AIR against the card's right edge and stays vertically centred on the card, and
    # the text column below is narrowed to whatever it leaves at the same air on the other side.
    ext = au.EXTENT
    pw = _COLL_CARD_MAP_PX
    ph = round(pw * (ext["n"] - ext["s"]) / (ext["e"] - ext["w"]))
    px0 = W - _CARD_PANEL_AIR - _CARD_PANEL_INSET - pw
    py0 = 70 + ((560 - 70) - ph) // 2
    d.rounded_rectangle([px0 - _CARD_PANEL_INSET, py0 - _CARD_PANEL_INSET,
                         px0 + pw + _CARD_PANEL_INSET, py0 + ph + _CARD_PANEL_INSET], radius=12,
                        fill=_rgb(_MAP_PANEL), outline=_rgb(_MAP_PANEL_LINE), width=2)
    # The hub card's own projection, with its 8 unit pad scaled by the width ratio so the coastline
    # sits in the panel exactly as it does at the hub's width.
    p = _proj(ext)(pw, ph, 8 * pw / _COLL_INDEX_MAP_WIDTH)
    for ring in au.COAST:
        d.polygon([(px0 + x, py0 + y) for x, y in (p(lo, la) for lo, la in ring)],
                  fill=_rgb(_COAST_FILL), outline=_rgb(_COAST_LINE))
    r = 4 if len(pts) <= 60 else (3 if len(pts) <= 200 else 2.2)
    for lon, lat, colour in pts:
        x, y = p(lon, lat)
        d.ellipse([px0 + x - r, py0 + y - r, px0 + x + r, py0 + y + r], fill=colour)

    # ---- the text column, stepped down until the WHOLE title fits ----
    _card_ausmt_lockup(img, d)
    _card_kind_label(d, kind)
    # The survey card's own fact slots, at its scale: a single-line title lands on the same
    # baselines there, so the two families read as one card design. The coverage row ranks with the
    # two above it; a record disclosing no start year passes none and the block closes up.
    tsize, lines, block = _card_left_column(
        d, title, ((facts_line, 29, muted, 42), (taxonomy_line, 29, muted, 42),
                   (coverage_line, 29, muted, 42)),
        _COLL_CARD_TEXT_WIDTH, 3)
    y = _CARD_TITLE_Y
    for ln in lines:
        d.text((_CARD_MARGIN, y), ln, font=_card_font(tsize), fill=text)
        y += round(tsize * 1.18)
    for by, line, bfont, bink in block:
        d.text((_CARD_MARGIN, by), line, font=bfont, fill=bink)
    _card_address_line(d)
    _card_auscope_lockup(img)
    img.save(path, "PNG", optimize=True)
    return True


def _hub_artwork_dots(box=_HUB_CARD_BOX, grid=_HUB_CARD_GRID):
    """[(cx, cy, radius, (r, g, b))] for the pixelated Australia fitted and centred inside `box`.

    ONE pitch carries both axes, so the silhouette arrives at the coastline's own shape; the clear
    fraction around it and the dot radius are the brand file's, and each dot's colour is the ramp
    evaluated at its position across the figure, west to east."""
    cells = _lattice_cells(*grid)
    c0 = min(c for c, _r in cells)
    c1 = max(c for c, _r in cells)
    r0 = min(r for _c, r in cells)
    r1 = max(r for _c, r in cells)
    w, h = c1 - c0 + 1, r1 - r0 + 1
    pad = _brand()["geometry"]["pad_fraction"]
    x0, y0, x1, y1 = box
    pitch = min((x1 - x0) * (1 - 2 * pad) / w, (y1 - y0) * (1 - 2 * pad) / h)
    ox = x0 + ((x1 - x0) - w * pitch) / 2
    oy = y0 + ((y1 - y0) - h * pitch) / 2
    radius = _brand_dot_radius(pitch, round(max(w, h) * pitch))
    return [(ox + (c - c0 + 0.5) * pitch, oy + (r - r0 + 0.5) * pitch, radius,
             _brand_ramp(round((c - c0) / (c1 - c0), 6)))
            for c, r in cells]


def _og_hub_card(path, *, kind, title, lines, counts_line):
    """One 1200x630 link-preview card for a hub page: the card's own left column beside the
    pixelated Australia the brand is drawn from.

    A hub previews a catalogue rather than a place, so the artwork is the site's identity and not a
    map of data: it is DRAWN from the coastline and the palette the brand file declares, never read
    out of a vendored image, because the engine image ships no portal tree and a card that reached
    for one would go blank exactly where the corpus is served. The counts arrive from the caller,
    which is the only place that knows what this build published; `lines` are the declared lines
    under the title, set one per row so no word is left to wrap on its own."""
    from PIL import Image, ImageDraw
    W, H = _CARD_SIZE
    img = Image.new("RGB", (W, H), _CARD_GROUND)
    # The artwork is drawn large and resampled down: a disc this size drawn straight onto the card
    # has stepped edges, and a lattice of them reads as a screen door rather than as the artwork.
    s = _HUB_CARD_SUPERSAMPLE
    x0, y0, x1, y1 = _HUB_CARD_BOX
    layer = Image.new("RGB", ((x1 - x0) * s, (y1 - y0) * s), _CARD_GROUND)
    ld = ImageDraw.Draw(layer)
    for cx, cy, r, colour in _hub_artwork_dots():
        dx, dy, dr = (cx - x0) * s, (cy - y0) * s, r * s
        ld.ellipse([dx - dr, dy - dr, dx + dr, dy + dr], fill=colour)
    # BOX, not LANCZOS: at this radius the two are indistinguishable, and a box filter leaves each
    # edge pixel one of five coverage levels, which halves the bytes a link-preview fetcher pays.
    img.paste(layer.resize((x1 - x0, y1 - y0), Image.BOX), (x0, y0))

    d = ImageDraw.Draw(img)
    _card_ausmt_lockup(img, d)
    _card_kind_label(d, kind)
    ink = _rgb(_brand()["palette"]["tagline_ink"]["on_dark"])
    rows = tuple((line, 29, ink, 36) for line in tuple(lines)[:-1])
    rows += ((tuple(lines)[-1], 29, ink, 42), (counts_line, 29, (143, 163, 176), 42))
    tsize, title_lines, block = _card_left_column(d, title, rows, _CARD_TEXT_WIDTH, 2)
    y = _CARD_TITLE_Y
    for ln in title_lines:
        d.text((_CARD_MARGIN, y), ln, font=_card_font(tsize), fill=(255, 255, 255))
        y += round(tsize * 1.18)
    for by, line, bfont, bink in block:
        d.text((_CARD_MARGIN, by), line, font=bfont, fill=bink)
    _card_address_line(d)
    _card_auscope_lockup(img)
    img.save(path, "PNG", optimize=True)


# --------------------------------------------------------------------------- the emitter

def emit_pages(out, base, *, surveys_meta, survey_docs, station_docs, collections,
               bundle_formats, survey_extent, survey_coll,
               bundle_rows=None, ts_access=None, mtcat=None, other_processing=None) -> int:
    """Write every entity page under <out>/pages/ (and, when Pillow is importable, the per-survey
    link-preview cards under <out>/pages/og/ and the per-collection cards under
    <out>/pages/og/collections/). Inputs are the served documents and rollups the build already
    produced; the return value is the page count the caller reconciles against the sitemap (the two
    must always agree, pinned in tests).

    Each card is written BEFORE the page that names it and the page is given the URL only once the
    file is on disk, so a page can never advertise a card a failed write left missing.

    `other_processing` is {survey slug: [page record]} for the sets of other processing this build
    wrote; a survey absent from it renders no Other processing section."""
    base = base.rstrip("/")
    n = 0
    # The hub pages occupy pages/<kind>/index.html, so an entity id of "index" would silently
    # replace one of them (and /surveys/index would then serve the wrong document). Refuse loudly.
    _clash = sorted(lbl for lbl, m in (surveys_meta or {}).items()
                    if ((m or {}).get("slug") or lbl) == "index")
    if _clash:
        raise ValueError(f"survey slug 'index' collides with the surveys index page: {_clash}")
    if "index" in (collections or {}):
        raise ValueError("collection id 'index' collides with the collections index page")
    # The hub cards sit in the same flat og tree the per-survey cards do, so a survey slugged like a
    # hub would replace that hub's card and the hub page would then advertise a survey.
    _hub_names = {name for name, _kind, _title in _HUB_CARDS}
    _card_clash = sorted(((m or {}).get("slug") or lbl)
                         for lbl, m in (surveys_meta or {}).items()
                         if ((m or {}).get("slug") or lbl) in _hub_names)
    if _card_clash:
        raise ValueError(f"survey slug collides with a hub card in pages/og/: {_card_clash}")
    slug_by_label = {}
    index_rows = []
    # {slug: the Dataset stub a collection page states for that member}, built in the survey loop
    # below from the same title, kind and record the survey page renders from.
    member_datasets: dict = {}
    docs_by_survey: dict = {}
    for doc in station_docs.values():
        docs_by_survey.setdefault(doc.get("survey_id"), []).append(doc)
    bundles_by_slug: dict = {}
    for row in bundle_rows or []:
        bundles_by_slug.setdefault((row or {}).get("slug"), []).append(row)
    # The public discovery layer per survey (the mtcat rollup): the embargoed-survey fallback.
    disc_stations: dict = {}
    disc_survey: dict = {}
    for row in (mtcat or {}).get("stations") or []:
        disc_stations.setdefault(row.get("survey_id"), []).append(row)
    for row in (mtcat or {}).get("surveys") or []:
        disc_survey[row.get("survey_id")] = row

    sdir = out / "pages" / "surveys"
    sdir.mkdir(parents=True, exist_ok=True)
    ogdir = out / "pages" / "og"
    draw_cards = _og_available()
    # A missing renderer is a BUILD failure wherever there is a card to draw: gated on
    # importability alone the loss was silent, every page falling back to the portal's root card
    # while the build still returned 0. A corpus with no surveys draws no card and still builds.
    if surveys_meta and not draw_cards:
        raise RuntimeError("the link-preview card renderer (Pillow) is not importable; a corpus "
                           "with surveys cannot ship pages whose previews fall back to the "
                           "portal's root card")
    if draw_cards:
        ogdir.mkdir(parents=True, exist_ok=True)
    for label in sorted(surveys_meta):
        smeta = surveys_meta.get(label) or {}
        slug = smeta.get("slug") or label
        slug_by_label[label] = slug
        docs = docs_by_survey.get(slug, [])
        rows = bundles_by_slug.get(slug)
        if rows is None and (bundle_formats or {}).get(slug):
            # Compatibility path for callers that pass only the format->path map: rows carry the
            # url alone and the size/sha cells stay absent.
            rows = [{"slug": slug, "format": f, "url": rel}
                    for f, rel in sorted(bundle_formats[slug].items())]
        # The card is drawn BEFORE the page that advertises it, and the page is handed the URL only
        # once the file is on disk: a page may never point a link-preview fetcher at a 404.
        og_image = None
        if draw_cards:
            points = _station_points(docs)
            pmin = pmax = None
            types: dict = {}
            for doc in docs:
                data = doc.get("data") or {}
                if data.get("period_min_s") is not None:
                    pmin = data["period_min_s"] if pmin is None else min(pmin, data["period_min_s"])
                if data.get("period_max_s") is not None:
                    pmax = data["period_max_s"] if pmax is None else max(pmax, data["period_max_s"])
                if data.get("type"):
                    types[data["type"]] = types.get(data["type"], 0) + 1
            tdesc = " + ".join(sorted(types)) if types else "magnetotelluric"
            years = _survey_years(survey_docs.get(slug), smeta)
            period_line = (f'{_range(_fmt_period(pmin), _fmt_period(pmax))} s'
                           if pmin is not None and pmax is not None else "")
            cardpath = ogdir / f"{slug}.png"
            _og_card(cardpath, kind="SURVEY", title=label,
                     # A raster card carries the interpunct as the CHARACTER, never as the entity
                     # the HTML slots use: nothing here goes through a markup parser.
                     subtitle=f"{len(docs)} stations · {tdesc}",
                     region_year=" · ".join(x for x in (smeta.get("region"), years) if x),
                     period_line=period_line, points=points)
            if not cardpath.is_file():
                raise ValueError(f"survey card {cardpath} was not written; the page must not "
                                 "advertise a card that does not exist")
            # The card lives in the DATA volume, which is served under /data/*; the pages/ tree has
            # no bare route of its own (the entity rewrite matches the two-segment shapes only), so
            # this is the one URL at which the rendered card is reachable.
            og_image = f"{base}/data/pages/og/{slug}.png"
        htmlpage = survey_page(slug=slug, label=label, sm_doc=survey_docs.get(slug),
                               smeta=smeta, station_docs=docs,
                               bundle_rows=rows or [], ts_access=ts_access,
                               base=base, extent=(survey_extent or {}).get(label),
                               og_image=og_image,
                               discovery={"stations": disc_stations.get(slug),
                                          "survey": disc_survey.get(slug)},
                               other_processing=(other_processing or {}).get(slug))
        (sdir / f"{slug}.html").write_text(htmlpage, encoding="utf-8")
        n += 1
        # The hand-off document the page's cards fetch, beside the page and only where a card exists:
        # absent means no routed row, never a pending file.
        fetch_doc = fetch_handoff_document(slug=slug, label=label, smeta=smeta, station_docs=docs,
                                           ts_access=ts_access, base=base)
        if fetch_doc is not None:
            fdir = out / "pages" / "fetch"
            fdir.mkdir(parents=True, exist_ok=True)
            (fdir / f"{slug}.json").write_text(json.dumps(fetch_doc, indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
        member_datasets[slug] = survey_dataset_stub(
            slug=slug, base=base, title=label,
            kind=_survey_kind(survey_served_types(
                docs, {"stations": disc_stations.get(slug), "survey": disc_survey.get(slug)})),
            blurb=smeta.get("blurb") or "", smeta=smeta)
        # The hub row for this survey, from the SAME rollups the catalogue publishes (the mtcat
        # survey row, with surveys.json filling the region the rollup does not carry). Positions
        # follow the survey page's own rule: the served station documents, falling back to the
        # public discovery rows for a survey whose documents withhold them.
        _drow = disc_survey.get(slug) or {}
        _pts = _station_points(docs)
        if not _pts:
            for _r in disc_stations.get(slug) or []:
                if _r.get("latitude") is not None and _r.get("longitude") is not None:
                    _pts.append((float(_r["longitude"]), float(_r["latitude"]),
                                 _r.get("data_type")))
        index_rows.append({
            "slug": slug,
            "title": label,
            "org": _drow.get("organisation") or smeta.get("org"),
            "org_ror": smeta.get("org_ror"),
            "region": smeta.get("region") or "Australia",
            "n_stations": _drow.get("n_stations") if _drow.get("n_stations") is not None
            else len(docs),
            "years": _survey_years(survey_docs.get(slug), smeta),
            "year_start": _survey_year_bounds(survey_docs.get(slug), smeta)[0],
            "year_end": _survey_year_bounds(survey_docs.get(slug), smeta)[1],
            "types": _drow.get("data_types"),
            "period_min_s": _drow.get("period_min_s"),
            "period_max_s": _drow.get("period_max_s"),
            "lic": _drow.get("license") or smeta.get("lic"),
            "doi": _drow.get("doi") or smeta.get("doi"),
            "points": _pts})

    stdir = out / "pages" / "stations"
    stdir.mkdir(parents=True, exist_ok=True)
    for doc in station_docs.values():
        (stdir / f"{doc['ausmt_id']}.html").write_text(
            station_page(doc=doc, survey_slug=doc.get("survey_id"), base=base,
                         ts_levels=(ts_access or {}).get(doc["ausmt_id"])), encoding="utf-8")
        n += 1

    cdir = out / "pages" / "collections"
    cdir.mkdir(parents=True, exist_ok=True)
    # The collection cards take a SUBDIRECTORY of their own, not the flat og/ tree the survey cards
    # sit in: a collection id equal to a survey slug would otherwise overwrite that survey's card,
    # silently and only for the pair that collided.
    cogdir = ogdir / "collections"
    if draw_cards:
        cogdir.mkdir(parents=True, exist_ok=True)
    coll_index_rows = []
    # The collection page's rollups come from the SAME rows the surveys hub was built from, so a
    # fact can never differ between a collection page and the survey page it names.
    facts_by_slug = {r["slug"]: r for r in index_rows}
    for cid in sorted(collections or {}):
        members = [(lbl, slug_by_label.get(lbl, lbl))
                   for lbl in sorted(surveys_meta) if (survey_coll or {}).get(lbl) == cid]
        member_smeta = [surveys_meta.get(lbl) or {} for lbl, _s in members]
        member_points = {lbl: [(pt[0], pt[1]) for pt in
                                _station_points(docs_by_survey.get(s, []))]
                         for lbl, s in members}
        # What the members between them publish, counted over the served register and the served
        # manifest rows. Nothing here is a claim about the collection: it is a count of member data.
        level_counts: dict = {}
        member_formats = set()
        for _lbl, s in members:
            for row in bundles_by_slug.get(s) or []:
                if (row or {}).get("format"):
                    member_formats.add(row["format"])
            for doc in docs_by_survey.get(s, []):
                for level in (ts_access or {}).get(doc.get("ausmt_id")) or {}:
                    level_counts[level] = level_counts.get(level, 0) + 1
        coll = collections[cid] or {}
        # The card first, on the same rule the survey cards follow. A collection whose members
        # disclose no position writes none, and the page then carries the portal's root card.
        coll_og = None
        if draw_cards:
            cardpath = cogdir / f"{cid}.png"
            n_st = int(coll.get("n_stations") or 0)
            if _og_collection_card(
                    cardpath, kind="COLLECTION",
                    title=coll.get("title") or cid,
                    # A raster card carries the interpunct as the CHARACTER, never as the entity
                    # the HTML slots use: nothing here goes through a markup parser.
                    facts_line=" · ".join(x for x in (_plural(len(members), "survey"),
                                                      _plural(n_st, "station") if n_st else "")
                                          if x),
                    taxonomy_line=" · ".join(str(x).upper() for x in (coll.get("type"),
                                                                      coll.get("status")) if x),
                    coverage_line=_collection_coverage(coll),
                    member_labels=[lbl for lbl, _s in members],
                    member_points=member_points):
                if not cardpath.is_file():
                    raise ValueError(f"collection card {cardpath} was not written; the page must "
                                     "not advertise a card that does not exist")
                coll_og = f"{base}/data/pages/og/collections/{cid}.png"
        (cdir / f"{cid}.html").write_text(
            collection_page(cid=cid, coll=collections[cid], member_slugs=members,
                            member_smeta=member_smeta, base=base,
                            member_points=member_points,
                            member_facts={s: facts_by_slug[s] for _lbl, s in members
                                          if s in facts_by_slug},
                            level_counts=level_counts, og_image=coll_og,
                            member_datasets={s: member_datasets[s] for _lbl, s in members
                                             if s in member_datasets},
                            formats=sorted(member_formats)),
            encoding="utf-8")
        n += 1
        coll_index_rows.append({
            "cid": cid, "title": coll.get("title") or cid,
            "description": coll.get("description"),
            "n_surveys": coll.get("n_surveys") if coll.get("n_surveys") is not None else len(members),
            "n_stations": coll.get("n_stations") or 0,
            "type": coll.get("type"), "status": coll.get("status"),
            "member_labels": [lbl for lbl, _s in members], "member_points": member_points})

    # The two HUB pages, last: they are views over the rows the loops above just built, so they
    # can never advertise a survey or collection this build did not write a page for. Their cards
    # come first, on the rule the entity cards follow, and their counts are summed from those same
    # rows rather than stated anywhere: a corpus that grows renders its own numbers.
    hub_counts = {
        "surveys": " · ".join(x for x in (
            _plural(len(index_rows), "survey"),
            _plural(sum(int(r.get("n_stations") or 0) for r in index_rows), "station")) if x),
        "collections": _plural(len(coll_index_rows), "collection"),
    }
    hub_og: dict = {}
    if draw_cards:
        for name, kind, title in _HUB_CARDS:
            cardpath = ogdir / f"{name}.png"
            _og_hub_card(cardpath, kind=kind, title=title, lines=_HUB_CARD_LINES[name],
                         counts_line=hub_counts[name])
            if not cardpath.is_file():
                raise ValueError(f"hub card {cardpath} was not written; the page must not "
                                 "advertise a card that does not exist")
            hub_og[name] = f"{base}/data/pages/og/{name}.png"
    (sdir / "index.html").write_text(
        surveys_index_page(rows=index_rows, base=base,
                           og_image=hub_og.get("surveys")), encoding="utf-8")
    n += 1
    (cdir / "index.html").write_text(
        collections_index_page(rows=coll_index_rows, base=base,
                               og_image=hub_og.get("collections")), encoding="utf-8")
    n += 1
    return n
