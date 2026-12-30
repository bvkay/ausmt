#!/usr/bin/env python3
"""Derive _au_outline.py, _au_coast_fine.py and portal/vendor/au-outline.js from Natural Earth.

    python3 extract/_au_outline_build.py            # rewrite the three generated files
    python3 extract/_au_outline_build.py --check    # drift gate: exit 1 if any is stale

Both fetch the three source layers. --source, --fine-source and --borders-source name local copies,
and a run given all three uses no network.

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

THE COASTS. Natural Earth admin-0 countries, the `Australia` feature: the 1:50m layer for the
schematic outline and the 1:10m layer, the finest there is, for the fine one. The physical
COASTLINE layer would be the more obvious pick and is deliberately not used: it is a MultiLineString,
so every ring has to be stitched closed by hand before it can be filled, which is exactly
the hand step this script exists to remove. The admin-0 country polygon is already closed rings, and
for Australia specifically it carries no political boundary at all - the country is an island
continent, so its national outline IS its coastline. Nothing is given up by taking the easier layer.

THE STATE BORDERS. The schematic outline's are stated below as constants. The fine outline's are the
named Australian features of the 1:10m layer of state and province lines. That layer cuts a border
into many pieces, so the pieces are joined end to end wherever exactly two of them share an end, and
a dash pattern then runs along each border unbroken. Where three or more meet, each line ends. The
features with no name are left out: two stubs a few metres long at the east coast, and two lines at
sea in Bass Strait. A line that ends anywhere but at another line has to end at the fine coast, and
the script writes nothing when one does not.

THE SIMPLIFICATION, of the schematic outline alone. Douglas-Peucker on raw (lon, lat) degrees. That
is the right error metric here because the surfaces draw an EQUIRECTANGULAR fit of a fixed extent,
which over 112E-154E / 44S-9S resolves to 5.095 px per degree of longitude against 5.029 px per
degree of latitude: isotropic to 1.3 per cent, so one tolerance in degrees is one tolerance in
pixels everywhere on the map. The fine outline keeps every point of its coast and of its borders: the
scale of a station map is its survey's, so each map simplifies the part it shows to its own pixels.

WHAT THE CONSTANTS BUY. See the headers of the generated files: TOLERANCE_DEG, MIN_ISLAND_AREA_DEG2,
and FINE_MIN_ISLAND_AREA_DEG2 are the measured choices, and each is recorded there for the reader who
never opens this script.
"""
import argparse
import hashlib
import json
import math
import sys
import urllib.request
from collections import Counter
from pathlib import Path

from _mapgeom import _km_per_degree, _ring_area, _simplify_ring

HERE = Path(__file__).resolve().parent               # engine/extract/
REPO = HERE.parent.parent                            # the ausmt monorepo root
PY_OUT = HERE / "_au_outline.py"
FINE_OUT = HERE / "_au_coast_fine.py"
JS_OUT = REPO / "portal" / "vendor" / "au-outline.js"

# ==================================================================================================
# THE DECLARED CONSTANTS. A change here is a coastline change: regenerate, then re-measure the page
# budgets.
# ==================================================================================================

# Pinned to a COMMIT, not to a branch, so re-running this script years from now reproduces the same
# bytes rather than whatever master has drifted to. The digest is checked on every fetch.
NE_COMMIT = "9380cca83db5f9aef52d5e762765100745f84b27"
NE_VERSION = "5.1.1"
NE_LAYER = "ne_50m_admin_0_countries"
NE_SHA256 = "3e458fc036ad0a66411f2c1e6cac49c5d7bfb81cb1123bc513b22511a2b7fdeb"
FINE_LAYER = "ne_10m_admin_0_countries"
FINE_SHA256 = "239eec57ac17f100a11e2536cffc56752c318b50ae765b0918ff7aab4ce8f255"
BORDERS_LAYER = "ne_10m_admin_1_states_provinces_lines"
BORDERS_SHA256 = "1a1f30ccaaf4cc9c4bde34266f0b8cbb955d3a4cf254b756912255f2ec7c75b6"
NE_LICENCE = "public domain (Natural Earth terms of use; CC0-equivalent, no attribution required)"

# THE TOLERANCE, MEASURED RATHER THAN GUESSED. Candidates from 0.01 to 0.80 degrees were rendered and
# scored on worst-case deviation from the full-resolution ring, per region and overall. 0.08 is the
# coarsest tolerance whose worst error is still about ONE PIXEL at 560 px, the widest the outline is
# ever drawn (the collection page scatter); at the 230 px survey minimap it is 0.41 px and at the
# 150 px link-preview inset 0.27 px, both comfortably sub-pixel against a 1 px stroke. Going finer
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

# The furthest a border may end from the fine coast. The two 1:10m layers agree to within a metre
# there and rounding adds a few more, so an end past this comes from layers that do not match.
BORDER_END_KM = 0.5

# The fixed drawing extent every surface projects through. Rings outside it are dropped: Macquarie
# Island (158.9E / 54.6S) in both layers, and Lord Howe Island (159.1E / 31.6S) in the fine one.
EXTENT = {"w": 112, "e": 154, "s": -44, "n": -9}

# The SCHEMATIC outline's inter-state borders are NOT derived. They are the legislated meridian and
# parallel segments - geographic facts, not a simplification of anything - so they are carried through
# verbatim and a change to Natural Earth must never move them.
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


def _rounded(line, precision: int) -> list:
    """A line at the emitted precision. Rounding can collide adjacent vertices; the duplicates go. A
    closed ring stays closed."""
    out = []
    for x, y in line:
        pt = (round(x, precision), round(y, precision))
        if not out or pt != out[-1]:
            out.append(pt)
    return out


def derive(raw: bytes) -> list:
    """The schematic rings for the mainland, Tasmania and every island above the cut, largest first.

    The order is held by a test: COAST[0] is the mainland and COAST[1] is Tasmania, so a reader may
    name either by its position."""
    out = [_rounded(_simplify_ring(ring, TOLERANCE_DEG), PRECISION)
           for ring in _source_rings(raw, MIN_ISLAND_AREA_DEG2)]
    # Ranked by SOURCE area above (selection is a fact about the island, not about how coarsely we
    # drew it), then re-ranked by the area actually emitted so "largest first" is true of the
    # committed file itself and can be checked there. Simplification moves the small rings by a few
    # per cent, which is enough to swap neighbours like Fraser and Flinders.
    return sorted(out, key=_ring_area, reverse=True)


def derive_fine(raw: bytes) -> list:
    """The fine rings, every point of the source kept, largest first by the area emitted."""
    return sorted((_rounded(ring, FINE_PRECISION)
                   for ring in _source_rings(raw, FINE_MIN_ISLAND_AREA_DEG2)),
                  key=_ring_area, reverse=True)


def _border_pieces(raw: bytes) -> list:
    """The pieces of the named Australian state borders, in the source's own numbers and order."""
    pieces = []
    for feature in json.loads(raw)["features"]:
        about, shape = feature["properties"], feature["geometry"]
        if (about.get("ADM0_A3") == "AUS" and about.get("FEATURECLA") == "Admin-1 boundary"
                and about.get("NAME")):
            lines = shape["coordinates"]
            pieces += [lines] if shape["type"] == "LineString" else lines
    return [[(c[0], c[1]) for c in piece] for piece in pieces]


def _ends(lines) -> Counter:
    """How many of the lines' ends stand at each place."""
    return Counter(end for line in lines for end in (line[0], line[-1]))


def _least(line, loop: bool) -> list:
    """The one list, of those that draw this line, that sorts first: the lesser of its two directions,
    and for a loop also the least point to start from."""
    if not loop:
        return min(line, line[::-1])
    start = min(line)
    return min(way[i:] + way[:i + 1] for way in (line[:-1], line[-2::-1])
               for i, pt in enumerate(way) if pt == start)


def _joined(pieces) -> list:
    """The pieces joined end to end wherever exactly two ends share a place, so a chain that closes on
    itself is one closed line. Three or more ends at a place stay ends.

    The direction of a line, and where a loop starts, do not depend on the pieces' order or
    direction."""
    ends = _ends(pieces)
    lines = list(pieces)
    for place in (end for end, n in ends.items() if n == 2):
        here = [line for line in lines if place in (line[0], line[-1])]
        if len(here) == 1:
            continue                                  # its own two ends: the line is closed
        a, b = here
        lines = [line for line in lines if line is not a and line is not b]
        lines.append((a if a[-1] == place else a[::-1]) + (b if b[0] == place else b[::-1])[1:])
    return [_least(line, line[0] == line[-1] and ends[line[0]] == 2) for line in lines]


def _length_km(line) -> float:
    total = 0.0
    for (x1, y1), (x2, y2) in zip(line, line[1:]):
        kx, ky = _km_per_degree((y1 + y2) / 2)
        total += math.hypot((x2 - x1) * kx, (y2 - y1) * ky)
    return total


def _km_to_coast(place, rings) -> float:
    """Kilometres from a place to the nearest point of any ring, on a plane scaled at the place."""
    kx, ky = _km_per_degree(place[1])
    nearest = math.inf
    for ring in rings:
        near = [((x - place[0]) * kx, (y - place[1]) * ky) for x, y in ring]
        for (ax, ay), (bx, by) in zip(near, near[1:]):
            dx, dy = bx - ax, by - ay
            along = min(max(-(ax * dx + ay * dy) / (dx * dx + dy * dy), 0), 1)
            nearest = min(nearest, math.hypot(ax + along * dx, ay + along * dy))
    return nearest


def derive_borders(raw: bytes, rings) -> list:
    """The fine borders, every point of the source kept, longest first and then by first point.

    Args:
        rings: The fine rings as emitted. A border end that no other border shares has to stand within
            BORDER_END_KM of one."""
    lines = _joined(_border_pieces(raw))
    for end, n in _ends(lines).items():
        [place] = _rounded([end], FINE_PRECISION)
        away = _km_to_coast(place, rings) if n == 1 else 0
        if away > BORDER_END_KM:
            raise SystemExit(f"ERROR: the border end {place[0]}, {place[1]} is {away:.2f} km from the "
                             f"coast, more than {BORDER_END_KM} km")
    return sorted((_rounded(line, FINE_PRECISION) for line in lines),
                  key=lambda line: (-_length_km(line), line))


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


def _wrapped(lines) -> list:
    """The source text of a tuple's lists of points, twelve points to a row."""
    body = []
    for line in lines:
        body.append("    [")
        for i in range(0, len(line), 12):
            body.append("     " + ", ".join(f"({_num(x)}, {_num(y)})" for x, y in line[i:i + 12]) + ",")
        body[-1] = body[-1][:-1] + "],"
    return body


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
            f'  The borders: layer {BORDERS_LAYER} of the same version, commit',
            '  and terms (the ADM0_A3=AUS features of class Admin-1 boundary that carry a name),',
            f'  sha256 {BORDERS_SHA256};',
            f'  every point of the source, rounded to {FINE_PRECISION} decimal places.',
            '',
            'A BACKDROP for placing stations, never a survey-grade or legal boundary. Coordinates are',
            '(longitude, latitude), WGS84. COAST_FINE is closed rings, largest first: the mainland,',
            f'Tasmania, then {len(rings) - 2} islands. BORDERS_FINE is {len(borders)} lines, longest first: '
            'the borders of the',
            'states and territories, each joined from the pieces the source cuts it into. A line ends at',
            f'the coast, to within {BORDER_END_KM} km, or where three or more pieces meet. One that repeats '
            'its first',
            'point last is closed.',
            '"""',
            '',
            'COAST_FINE = (']
    body += _wrapped(rings) + [')', '', 'BORDERS_FINE = (', *_wrapped(borders), ')', '']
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
    ap.add_argument("--borders-source",
                    help=f"local copy of the pinned {BORDERS_LAYER} GeoJSON (not fetched)")
    a = ap.parse_args(argv)

    # Every layer is read and checked before anything is written.
    raw, fine_raw = fetch(NE_LAYER, NE_SHA256, a.source), fetch(FINE_LAYER, FINE_SHA256, a.fine_source)
    borders_raw = fetch(BORDERS_LAYER, BORDERS_SHA256, a.borders_source)
    rings, fine = derive(raw), derive_fine(fine_raw)
    borders = derive_borders(borders_raw, fine)
    want = {PY_OUT: render_py(rings), JS_OUT: render_js(rings),
            FINE_OUT: render_fine_py(fine, borders)}
    counts = (f"schematic: {len(rings)} rings, {sum(map(len, rings))} points "
              f"({', '.join(str(len(r)) for r in rings)}) at tolerance {TOLERANCE_DEG} deg; "
              f"fine: {len(fine)} rings, {sum(map(len, fine))} points; "
              f"borders: {len(borders)} lines, {sum(map(len, borders))} points")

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
