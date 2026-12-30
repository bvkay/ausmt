#!/usr/bin/env python3
"""Derive _au_outline.py, _au_coast_fine.py and portal/vendor/au-outline.js from Natural Earth.

    python3 extract/_au_outline_build.py            # rewrite the three generated files
    python3 extract/_au_outline_build.py --check    # drift gate: exit 1 if any is stale

Both fetch the two source layers. --source and --fine-source name local copies, and a run given both
uses no network.

WHY THIS EXISTS. A hand-typed outline cannot be checked: a reader has no way to tell a deliberate
generalisation from a typo, and two surfaces that claim to draw ONE map have no mechanical
guarantee they agree. Here the geometry is
DERIVED, so the numbers in every file are reproducible from a named public-domain source rather
than trusted, and the Python and the JavaScript are emitted in the same pass from the same rings.

TWO OUTLINES. The SCHEMATIC one, _au_outline.py and au-outline.js, is what every map of the whole
continent draws. The FINE one, _au_coast_fine.py, is for a map that shows the stations of one
survey, where the schematic's straight runs would put the coast kilometres from where it is. A
continent map drawn from the fine outline would carry thirty times the points for detail under a
pixel, so the two stay apart.

THE SOURCES. Natural Earth admin-0 countries, the `Australia` feature: the 1:50m layer for the
schematic outline and the 1:10m layer, the finest there is, for the fine one. The physical
COASTLINE layer would be the more obvious pick and is deliberately not used: it is a MultiLineString,
so every ring has to be stitched closed by hand before it can be filled, which is exactly
the hand step this script exists to remove. The admin-0 country polygon is already closed rings, and
for Australia specifically it carries no political boundary at all - the country is an island
continent, so its national outline IS its coastline. Nothing is given up by taking the easier layer.

THE SIMPLIFICATION, of the schematic outline alone. Douglas-Peucker on raw (lon, lat) degrees. That is the right error metric here
because the surfaces draw an EQUIRECTANGULAR fit of a fixed extent, which over 112E-154E / 44S-9S
resolves to 5.095 px per degree of longitude against 5.029 px per degree of latitude: isotropic to
1.3 per cent, so one tolerance in degrees is one tolerance in pixels everywhere on the map. The
fine outline keeps every point: the scale of a station map is its survey's, so each map simplifies
the part it shows to its own pixels.

WHAT THE CONSTANTS BUY. See the headers of the generated files: TOLERANCE_DEG, MIN_ISLAND_AREA_DEG2,
FINE_MIN_ISLAND_AREA_DEG2 and BORDER_REACH_KM are the measured choices, and each is recorded there
for the reader who never opens this script.
"""
import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

from _mapgeom import _meet_coast, _ring_area, _simplify_ring

HERE = Path(__file__).resolve().parent               # engine/extract/
REPO = HERE.parent.parent                            # the ausmt monorepo root
PY_OUT = HERE / "_au_outline.py"
FINE_OUT = HERE / "_au_coast_fine.py"
JS_OUT = REPO / "portal" / "vendor" / "au-outline.js"

# ==================================================================================================
# THE DECLARED CONSTANTS. A change here is a coastline change: regenerate, re-measure the page
# budgets, and regenerate the brand mark (portal/tools/gen_brand.py), which rasterises these rings.
# ==================================================================================================

# Pinned to a COMMIT, not to a branch, so re-running this script years from now reproduces the same
# bytes rather than whatever master has drifted to. The digest is checked on every fetch.
NE_COMMIT = "9380cca83db5f9aef52d5e762765100745f84b27"
NE_VERSION = "5.1.1"
NE_LAYER = "ne_50m_admin_0_countries"
NE_SHA256 = "3e458fc036ad0a66411f2c1e6cac49c5d7bfb81cb1123bc513b22511a2b7fdeb"
FINE_LAYER = "ne_10m_admin_0_countries"
FINE_SHA256 = "239eec57ac17f100a11e2536cffc56752c318b50ae765b0918ff7aab4ce8f255"
NE_LICENCE = "public domain (Natural Earth terms of use; CC0-equivalent, no attribution required)"

# THE TOLERANCE, MEASURED RATHER THAN GUESSED. Candidates from 0.01 to 0.80 degrees were rendered and
# scored on worst-case deviation from the full-resolution ring, per region and overall. 0.08 is the
# coarsest tolerance whose worst error is still about ONE PIXEL at 560 px, the widest the outline is
# ever drawn (the collection page scatter); at the 230 px survey minimap it is 0.41 px and at the
# 190 px link-preview inset 0.34 px, both comfortably sub-pixel against a 1 px stroke. Going finer
# buys nothing a reader can see and costs bytes on 27 survey pages: 0.05 would add 110 points for a
# 0.4 px improvement nobody can resolve. For scale, the hand-drawn outline this replaced was out by
# 1.57 degrees, or 20 px at the same width.
TOLERANCE_DEG = 0.08

# WHICH ISLANDS EARN A RING. The outline exists to LOCATE STATIONS, so the test that decides this is
# whether the served corpus puts stations on an island, not whether the island is famous. Of the
# candidates, Kangaroo Island carries 5 stations (Eyre Peninsula & Kangaroo Island 2014) and Flinders
# Island carries 2 (AusLAMP Tasmania); without their rings those 7 dots float on blank sea, which is
# the one defect a locator map must not have. Melville, Groote Eylandt and Fraser Island carry none.
# The cut is set at 0.10 square degrees because that is the band which covers both islands the corpus
# actually needs AND completes the two natural pairs a reader would notice were broken - the Tiwis
# (Melville with Bathurst) and the Bass Strait pair (Flinders with King). Seven islands cost 45
# points and about 520 bytes in total, so drawing the neighbour is cheaper than explaining its
# absence. Below the cut the next island is a sub-pixel speck carrying no data.
MIN_ISLAND_AREA_DEG2 = 0.10

# Coordinate precision in the emitted files. 0.001 degrees is 0.005 px at the survey minimap, well
# under the 0.1 px the projection rounds to, so this is lossless as far as any surface can tell.
PRECISION = 3

# The fine outline's own floor and precision. The floor is about 1 km2: of the 92 rings the 1:10m
# layer has inside the extent it drops one, of 0.2 km2, and the smallest it keeps is 15 km2.
# Rounding to 0.0001 degrees moves a point by 8 m at most.
FINE_MIN_ISLAND_AREA_DEG2 = 0.0001
FINE_PRECISION = 4

# The furthest a border end may move to meet the fine coast. Measured along each border's own line,
# the ends that belong at the coast lie within 129 km of it, and the nearest coast ahead of a corner
# where borders meet inland is 339 km away, so any reach between the two tells them apart.
BORDER_REACH_KM = 200

# The fixed drawing extent every surface projects through. Rings outside it are dropped: Macquarie
# Island (158.9E / 54.6S) in both layers, and Lord Howe Island (159.1E / 31.6S) in the fine one.
EXTENT = {"w": 112, "e": 154, "s": -44, "n": -9}

# The inter-state borders are NOT derived. They are the legislated meridian and parallel segments -
# geographic facts, not a simplification of anything - so they are carried through verbatim and a
# change to Natural Earth must never move them.
BORDERS = (
    [(129, -14.8), (129, -31.9)],
    [(129, -26), (141, -26)],
    [(138, -26), (138, -17.7)],
    [(141, -29), (141, -38)],
    [(141, -29), (148.9, -29), (151, -28.9), (152.5, -28.2)],
    [(141, -34.1), (143.5, -35.3), (144.5, -35.9), (146, -36.1), (147, -36.1), (148.1, -36.8),
     (149.9, -37.8)],
)
BORDER_NOTES = (
    "WA border (129E meridian)",
    "SA northern border (26S parallel)",
    "NT / QLD (138E meridian)",
    "SA eastern border (141E meridian)",
    "QLD / NSW (29S + rivers)",
    "NSW / VIC (River Murray, approximated)",
)

# ------------------------------------------------------------------------------ derivation


def fetch(layer: str, sha256: str, source: str | None) -> bytes:
    """The pinned GeoJSON bytes of one layer, from a local path when given one, else the pinned URL.
    The digest is verified either way: a source that is not the pinned bytes is refused rather than
    silently producing a different coastline."""
    if source:
        raw = Path(source).read_bytes()
    else:
        url = (f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{NE_COMMIT}"
               f"/geojson/{layer}.geojson")
        with urllib.request.urlopen(url, timeout=120) as r:   # noqa: S310 (pinned https URL)
            raw = r.read()
    got = hashlib.sha256(raw).hexdigest()
    if got != sha256:
        raise SystemExit(f"ERROR: the digest {got} of {layer} is not the pinned {sha256}")
    return raw


def _within_extent(ring) -> bool:
    lons = [p[0] for p in ring]
    lats = [p[1] for p in ring]
    return (min(lons) >= EXTENT["w"] and max(lons) <= EXTENT["e"]
            and min(lats) >= EXTENT["s"] and max(lats) <= EXTENT["n"])


def _source_rings(raw: bytes, min_area: float) -> list:
    """The outer rings of the Australia feature inside the extent, largest first: the two largest,
    the mainland and Tasmania, and every island of at least `min_area` square degrees."""
    doc = json.loads(raw)
    feats = [f for f in doc["features"] if f["properties"].get("ADMIN") == "Australia"]
    if len(feats) != 1:
        raise SystemExit(f"ERROR: expected exactly one Australia feature, found {len(feats)}")
    rings = [[(c[0], c[1]) for c in poly[0]] for poly in feats[0]["geometry"]["coordinates"]]
    rings = [r for r in rings if _within_extent(r)]
    ranked = sorted(((r, _ring_area(r)) for r in rings), key=lambda t: t[1], reverse=True)
    return [r for i, (r, a) in enumerate(ranked) if i < 2 or a >= min_area]


def _rounded(ring, precision: int) -> list:
    """A closed ring at the emitted precision. Rounding can collide adjacent vertices; the
    duplicates go and the closing repeat stays."""
    out = []
    for x, y in ring:
        pt = (round(x, precision), round(y, precision))
        if not out or pt != out[-1]:
            out.append(pt)
    if out[-1] != out[0]:
        out.append(out[0])
    return out


def derive(raw: bytes) -> list:
    """The schematic rings for the mainland, Tasmania and every island above the cut, largest first.

    The order is load-bearing: COAST[0] is the mainland and COAST[1] is Tasmania, and both
    portal/tools/gen_brand.py and the brand pin name them by that position."""
    out = [_rounded(_simplify_ring(ring, TOLERANCE_DEG), PRECISION)
           for ring in _source_rings(raw, MIN_ISLAND_AREA_DEG2)]
    # Ranked by SOURCE area above (selection is a fact about the island, not about how coarsely we
    # drew it), then re-ranked by the area actually emitted so "largest first" is true of the
    # committed file itself and can be checked there. Simplification moves the small rings by a few
    # per cent, which is enough to swap neighbours like Fraser and Flinders.
    return sorted(out, key=_ring_area, reverse=True)


def derive_fine(raw: bytes):
    """The fine rings, every point of the source kept, and the state borders brought to them.

    Returns:
        (rings, borders): the rings largest first, by the area emitted; the borders in the order and
        direction of BORDERS."""
    rings = sorted((_rounded(ring, FINE_PRECISION)
                    for ring in _source_rings(raw, FINE_MIN_ISLAND_AREA_DEG2)),
                   key=_ring_area, reverse=True)
    borders = [[(round(x, FINE_PRECISION), round(y, FINE_PRECISION))
                for x, y in _meet_coast(seg, rings, BORDER_REACH_KM)] for seg in BORDERS]
    return rings, borders


# ------------------------------------------------------------------------------ emission


def _num(v) -> str:
    """A coordinate, already rounded, as its shortest exact decimal: 129.0 prints as 129, not
    129.0."""
    return str(int(v)) if v == int(v) else repr(float(v))


def _provenance_lines():
    return (f"Natural Earth {NE_VERSION}, layer {NE_LAYER} (the ADMIN=Australia feature), "
            f"commit {NE_COMMIT[:12]};",
            f"{NE_LICENCE};",
            f"Douglas-Peucker tolerance {TOLERANCE_DEG} degrees; islands above "
            f"{MIN_ISLAND_AREA_DEG2} square degrees.")


def render_py(rings) -> str:
    prov = _provenance_lines()
    isl = len(rings) - 2
    body = ['#!/usr/bin/env python3',
            '"""True Australia coastline for the survey-page location minimap.',
            '',
            'SAME GEOMETRY as portal/vendor/au-outline.js (the collections footprint minimap), so the',
            'two surfaces draw one map; both files are emitted in one pass by _au_outline_build.py and a',
            'test compares them coordinate for coordinate. GENERATED - edit the build script, not this',
            'file. The inter-state borders are NOT derived: they are the legislated meridian and parallel',
            'segments, which are plain geographic facts rather than a simplification of anything.',
            '',
            'PROVENANCE',
            f'  {prov[0]}',
            f'  {prov[1]}',
            f'  {prov[2]}',
            '',
            'A LOCATOR BACKDROP for placing a survey, never a survey-grade or legal boundary.',
            'Coordinates are (longitude, latitude), WGS84. COAST is closed rings, largest first:',
            f'the mainland, Tasmania, then {isl} islands large enough to matter at this scale',
            '(the corpus puts stations on Kangaroo and Flinders). BORDERS are open polylines.',
            '"""',
            '',
            'COAST = (']
    for ring in rings:
        body.append("    [" + ", ".join(f"({_num(x)}, {_num(y)})" for x, y in ring) + "],")
    body += [')', '', 'BORDERS = (']
    for seg, note in zip(BORDERS, BORDER_NOTES):
        body.append("    [" + ", ".join(f"({_num(x)}, {_num(y)})" for x, y in seg)
                    + f"],  # {note}")
    body += [')', '',
             "# The fixed drawing extent the portal's collScatter uses: the outline and any dots "
             "projected",
             '# through the same equirectangular fit stay registered automatically.',
             'EXTENT = {'
             + ", ".join(f'"{k}": {EXTENT[k]}' for k in ("w", "e", "s", "n")) + '}',
             '']
    return "\n".join(body)


def render_fine_py(rings, borders) -> str:
    body = ['#!/usr/bin/env python3',
            '"""The fine coastline of Australia, for STATION MAPS ONLY: the maps that show the stations',
            'of one survey, where the coast has to stand where it is. Every map of the whole continent',
            'draws the schematic outline in _au_outline.py instead.',
            '',
            'GENERATED by _au_outline_build.py, in the same pass as the schematic outline: edit the',
            'build script, not this file.',
            '',
            'PROVENANCE',
            f'  Natural Earth {NE_VERSION}, layer {FINE_LAYER} (the ADMIN=Australia feature),',
            f'  commit {NE_COMMIT},',
            f'  sha256 {FINE_SHA256};',
            f'  {NE_LICENCE};',
            f'  every point of the source, rounded to {FINE_PRECISION} decimal places; islands from',
            f'  {FINE_MIN_ISLAND_AREA_DEG2} square degrees.',
            '',
            'A BACKDROP for placing stations, never a survey-grade or legal boundary. Coordinates are',
            '(longitude, latitude), WGS84. COAST_FINE is closed rings, largest first: the mainland,',
            f'Tasmania, then {len(rings) - 2} islands. BORDERS_FINE is the state borders of the schematic',
            'outline as open polylines, each end that belongs at the coast run on or cut back along its',
            f'own last segment to meet it, within {BORDER_REACH_KM} km. They are approximate, and so is the',
            'place where each one meets the coast.',
            '"""',
            '',
            'COAST_FINE = (']
    for ring in rings:
        body.append("    [")
        for i in range(0, len(ring), 12):
            body.append("     " + ", ".join(f"({_num(x)}, {_num(y)})" for x, y in ring[i:i + 12]) + ",")
        body[-1] = body[-1][:-1] + "],"
    body += [')', '', 'BORDERS_FINE = (']
    for seg, note in zip(borders, BORDER_NOTES):
        body.append("    [" + ", ".join(f"({_num(x)}, {_num(y)})" for x, y in seg)
                    + f"],  # {note}")
    body += [')', '']
    return "\n".join(body)


def render_js(rings) -> str:
    prov = _provenance_lines()
    labels = ["Mainland.", "Tasmania."] + ["Island." for _ in rings[2:]]
    body = ['// Australia coastline and state boundaries for the footprint mini-map: a classic script',
            "// assigning one global, so drawer.js draws it with no fetch under a script-src 'self' CSP.",
            '// GENERATED by engine/extract/_au_outline_build.py: edit the build script, not this file.',
            '// See docs: portal internals, au-outline.js.',
            '',
            '// FORMAT: coordinates are [longitude, latitude] in WGS84, `coast` an array of closed rings',
            '// (largest first) and `borders` an array of open polylines. Same geometry as',
            '// engine/extract/_au_outline.py, held coordinate for coordinate by a test.',
            '',
            '// SOURCE AND LICENCE. The geometry is derived from Natural Earth under its own licence',
            '// terms, which ask for no attribution, and no rights are claimed over this file: it is a',
            '// locator backdrop for context, never a survey-grade or legal boundary.',
            f'//   {prov[0]}',
            f'//   {prov[1]}',
            f'//   {prov[2]}',
            '//   Inter-state boundaries are the legislated meridian and parallel segments, which are',
            '//   plain geographic facts.',
            'window.AU_OUTLINE = {',
            '  coast: [']
    for n, (ring, label) in enumerate(zip(rings, labels)):
        body.append(f"    // {label}")
        body.append("    [")
        for i in range(0, len(ring), 5):
            chunk = ", ".join(f"[{_num(x)}, {_num(y)}]" for x, y in ring[i:i + 5])
            body.append("      " + chunk + ("," if i + 5 < len(ring) else ""))
        body.append("    ]," if n < len(rings) - 1 else "    ]")
    body += ['  ],', '  borders: [']
    for i, (seg, note) in enumerate(zip(BORDERS, BORDER_NOTES)):
        pts = ", ".join(f"[{_num(x)}, {_num(y)}]" for x, y in seg)
        comma = "," if i < len(BORDERS) - 1 else ""
        body.append(f"    [{pts}]{comma}   // {note}")
    body += ['  ]', '};', '']
    return "\n".join(body)


# ------------------------------------------------------------------------------ cli


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if any generated file differs from what this script produces")
    ap.add_argument("--source", help=f"local copy of the pinned {NE_LAYER} GeoJSON (not fetched)")
    ap.add_argument("--fine-source",
                    help=f"local copy of the pinned {FINE_LAYER} GeoJSON (not fetched)")
    a = ap.parse_args(argv)

    # Both layers are read and checked before anything is written.
    raw, fine_raw = fetch(NE_LAYER, NE_SHA256, a.source), fetch(FINE_LAYER, FINE_SHA256, a.fine_source)
    rings = derive(raw)
    fine, borders = derive_fine(fine_raw)
    want = {PY_OUT: render_py(rings), JS_OUT: render_js(rings),
            FINE_OUT: render_fine_py(fine, borders)}
    counts = (f"schematic: {len(rings)} rings, {sum(map(len, rings))} points "
              f"({', '.join(str(len(r)) for r in rings)}) at tolerance {TOLERANCE_DEG} deg; "
              f"fine: {len(fine)} rings, {sum(map(len, fine))} points")

    if a.check:
        stale = [p for p, text in want.items()
                 if not p.is_file() or p.read_text(encoding="utf-8") != text]
        for p in stale:
            print(f"STALE: {p.relative_to(REPO)}")
        if stale:
            print("re-run: python3 engine/extract/_au_outline_build.py")
            return 1
        print(f"up to date; {counts}")
        return 0

    for p, text in want.items():
        p.write_text(text, encoding="utf-8")
        print(f"wrote {p.relative_to(REPO)}")
    print(counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
