"""The coastline behind the station maps: the geometry helpers that cut and simplify it, the script
that derives it, and the committed fine coast itself.

The helpers take numbers and give numbers back (engine/extract/_mapgeom.py), so they are held here on
shapes small enough to work out by hand. The script (engine/extract/_au_outline_build.py) is run on
made-up country layers, because the two real ones are not in the repository. Everything this module
reads is under engine/.
"""
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE / "extract"))
import _au_coast_fine as fine  # noqa: E402
import _au_outline as au  # noqa: E402
import _mapgeom as geom  # noqa: E402

# (west, east, south, north), as every helper that takes a window reads it.
WINDOW = (0, 10, 0, 10)
FRAME = {(0, 0), (10, 0), (10, 10), (0, 10)}


def _area(ring):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))) / 2


# ------------------------------------------------------------------ a line cut for stroking


@pytest.mark.parametrize("line, pieces", [
    ([(2, 2), (8, 8)], [[(2, 2), (8, 8)]]),
    ([(-5, 5), (15, 5)], [[(0, 5), (10, 5)]]),
    ([(5, 5), (5, 15), (8, 15), (8, 5)], [[(5, 5), (5, 10)], [(8, 10), (8, 5)]]),
    ([(-1, 12), (12, 11)], []),
    ([(-5, 5), (5, 15)], []),
    ([(-5, 5), (0, 5), (-5, 6)], []),
    ([(-5, 5), (0, 5), (5, 5)], [[(0, 5), (5, 5)]]),
    ([(5, 5), (5, 5), (6, 5)], [[(5, 5), (6, 5)]]),
    ([(5, 5)], []),
], ids=["inside", "straight across", "out and back in", "beside", "through a corner alone",
        "touching an edge", "a vertex on the edge", "a repeated vertex", "a single point"])
def test_a_line_is_cut_at_the_edges_of_the_window(line, pieces):
    """The pieces are the parts inside, cut at the edge, in the line's own direction."""
    assert geom._clip_line(line, WINDOW) == pieces


def test_a_ring_drawn_as_a_line_is_one_piece_where_it_closes_inside_the_window():
    """The point where a ring's list starts and ends is not an end of the coast, so no gap or cut
    falls there. A ring wholly inside stays closed."""
    ring = [(5, 5), (15, 5), (15, 8), (5, 8), (5, 5)]
    assert geom._clip_line(ring, WINDOW) == [[(10, 8), (5, 8), (5, 5), (10, 5)]]
    whole = [(2, 2), (4, 2), (3, 4), (2, 2)]
    assert geom._clip_line(whole, WINDOW) == [whole]


# ------------------------------------------------------------------ a ring cut for filling


def test_a_ring_is_cut_to_the_window_for_filling():
    """The cut ring is closed, stays in the window and has the area of the part inside."""
    ring = [(5, 5), (15, 5), (15, 15), (5, 15), (5, 5)]
    cut = geom._clip_ring(ring, WINDOW)
    assert cut[0] == cut[-1]
    assert all(0 <= x <= 10 and 0 <= y <= 10 for x, y in cut)
    assert _area(cut) == pytest.approx(25)
    whole = [(2, 2), (4, 2), (3, 4), (2, 2)]
    assert _area(geom._clip_ring(whole, WINDOW)) == pytest.approx(_area(whole))


def test_a_window_wholly_on_land_fills_as_the_whole_rectangle():
    """No coast crosses the window, so the fill is the window itself."""
    ring = [(-5, -5), (20, -5), (20, 20), (-5, 20), (-5, -5)]
    cut = geom._clip_ring(ring, WINDOW)
    assert len(cut) == 5 and cut[0] == cut[-1] and set(cut) == FRAME
    same = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    assert set(geom._clip_ring(same, WINDOW)) == FRAME


@pytest.mark.parametrize("ring", [
    [(20, 20), (30, 20), (30, 30), (20, 20)],
    [(-5, -5), (20, -5), (20, 20), (15, 20), (15, -2), (-5, -2), (-5, -5)],
    [(10, 0), (20, 0), (20, 10), (10, 10), (10, 0)],
    [(10, 10), (20, 10), (20, 20), (10, 10)],
], ids=["far away", "round two sides", "sharing an edge", "sharing a corner"])
def test_a_ring_with_no_part_in_the_window_fills_nothing(ring):
    assert geom._clip_ring(ring, WINDOW) == []


def test_a_bay_in_the_window_is_left_out_of_the_fill():
    """Land on three sides of a bay fills those three sides alone."""
    ring = [(-5, -5), (15, -5), (15, 15), (6, 15), (6, 4), (4, 4), (4, 15), (-5, 15), (-5, -5)]
    assert _area(geom._clip_ring(ring, WINDOW)) == pytest.approx(100 - 2 * 6)


# ------------------------------------------------------------------ simplification


def _off(point, a, b):
    """The distance from a point to the endless line through `a` and `b`."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    return abs(dy * (point[0] - a[0]) - dx * (point[1] - a[1])) / math.hypot(dx, dy)


def test_a_simplified_line_keeps_its_ends_and_stays_within_the_tolerance():
    """Only corners of the line are kept, in order, and every corner dropped is within the
    tolerance of the line through the two kept on either side of it."""
    rng = random.Random(3)
    for _ in range(20):
        line = [(0.0, 0.0)]
        for _step in range(200):
            line.append((line[-1][0] + rng.uniform(-0.5, 1), line[-1][1] + rng.uniform(-0.8, 0.8)))
        out = geom._simplify_line(line, 0.5)
        assert len(out) < len(line) * 0.7, "sensitivity: the tolerance must drop corners"
        kept = [line.index(pt) for pt in out]
        assert kept == sorted(kept) and kept[0] == 0 and kept[-1] == len(line) - 1
        for i, j in zip(kept, kept[1:]):
            assert all(_off(pt, line[i], line[j]) <= 0.5 + 1e-9 for pt in line[i + 1:j])
    assert geom._simplify_line([(0, 0), (4, 0.2), (9, 0)], 0.5) == [(0, 0), (9, 0)]
    assert geom._simplify_line([(0, 0), (4, 0.2), (9, 0)], 0.1) == [(0, 0), (4, 0.2), (9, 0)]


def test_a_simplified_ring_does_not_depend_on_where_its_list_starts():
    body = [(math.cos(n / 20 * math.tau), math.sin(n / 20 * math.tau)) for n in range(20)]
    first = geom._simplify_ring(body + body[:1], 0.1)
    assert first[0] == first[-1] and 4 <= len(first) < 21
    for start in (3, 11, 19):
        turned = body[start:] + body[:start]
        assert geom._simplify_ring(turned + turned[:1], 0.1) == first


def test_a_ring_with_nothing_in_the_window_simplifies_to_nothing():
    """The cut for filling gives an empty list there, and the simplification takes it as it is."""
    far = [(20, 20), (30, 20), (30, 30), (20, 20)]
    assert geom._simplify_ring(geom._clip_ring(far, WINDOW), 0.5) == []


# ------------------------------------------------------------------ borders and the coast


# A square of land one degree a side, with an islet of sea and land beyond its northern coast.
_LAND = [(130.0, -21.0), (131.0, -21.0), (131.0, -20.0), (130.0, -20.0), (130.0, -21.0)]
_ISLET = [(130.4, -19.8), (130.6, -19.8), (130.6, -19.7), (130.4, -19.7), (130.4, -19.8)]


def test_a_border_end_short_of_the_coast_is_run_on_to_the_first_crossing():
    """The end runs on along its own last segment, and stops at the first coast it meets."""
    line = [(130.5, -20.8), (130.4, -20.6), (130.5, -20.3)]
    out = geom._meet_coast([(130.5, -20.9), (130.5, -20.3)], [_LAND, _ISLET], 50)
    assert out[-1] == pytest.approx((130.5, -20.0))
    bent = geom._meet_coast(line, [_LAND, _ISLET], 50)
    assert bent[1] == line[1]
    assert bent[-1] == pytest.approx((130.6, -20.0)), "the last segment's own direction"


def test_a_border_end_past_the_coast_is_cut_back_to_it():
    out = geom._meet_coast([(130.5, -20.5), (130.5, -19.9)], [_LAND, _ISLET], 50)
    assert out[0] == (130.5, -20.5) and out[-1] == pytest.approx((130.5, -20.0))
    assert len(out) == 2


def test_a_border_end_with_no_coast_within_reach_is_left_alone():
    """A corner where borders meet inland is an end too, and it does not move."""
    line = [(130.5, -20.5), (130.5, -20.3)]
    assert geom._meet_coast(line, [_LAND], 20) == line
    # The northern end is 33.2 km short of the coast and the southern end 55.4 km short.
    north_only = geom._meet_coast(line, [_LAND], 40)
    assert north_only[0] == line[0] and north_only[-1] == pytest.approx((130.5, -20.0))
    past = [(130.5, -20.5), (130.5, -19.5)]
    assert geom._meet_coast(past, [_LAND], 20) == past


def test_a_border_end_given_twice_has_no_direction_and_is_left_alone():
    line = [(130.5, -20.8), (130.5, -20.3), (130.5, -20.3)]
    out = geom._meet_coast(line, [_LAND], 50)
    assert out[1:] == line[1:] and out[0] == pytest.approx((130.5, -21.0))


# ------------------------------------------------------------------ the emptiest box


def test_the_emptiest_box_covers_the_fewest_points_and_a_tie_goes_to_the_first():
    boxes = [(0, 0, 4, 4), (6, 0, 10, 4), (0, 6, 4, 10)]
    assert geom._emptiest_box([], boxes) == 0
    assert geom._emptiest_box([(1, 1), (2, 2), (7, 1)], boxes) == 2
    assert geom._emptiest_box([(1, 1), (7, 1), (1, 7)], boxes) == 0
    assert geom._emptiest_box([(1, 1), (2, 2), (7, 1), (1, 7)], boxes) == 1
    assert geom._emptiest_box([(4, 4)], boxes) == 1, "a point on the edge of a box is covered"


# ------------------------------------------------------------------ the build script


def _wavy(west, south, east, north, steps=40, depth=0.02):
    """A closed box whose sides wander by `depth` degrees, so simplification has corners to drop."""
    corners = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    out = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        for n in range(steps):
            t = n / steps
            off = depth if n % 2 else 0.0
            out.append((ax + t * (bx - ax) + (off if ax == bx else 0),
                        ay + t * (by - ay) + (off if ay == by else 0)))
    return [list(pt) for pt in out + out[:1]]


def _layer(*extra):
    """A made-up country layer: a mainland, a Tasmania, one speck of an island above the fine floor
    and one below it, a territory outside the extent, and a neighbour that is not Australia."""
    rings = [
        _wavy(145.12345, -42.98765, 147.9, -41.0),
        _wavy(158.0, -40.0, 159.0, -39.0),
        _wavy(114.0, -38.123456, 153.0, -14.0),
        _wavy(150.0, -40.02, 150.02, -40.0, steps=4, depth=0.0),
        _wavy(150.1, -40.005, 150.105, -40.0, steps=4, depth=0.0),
        *extra]

    def feature(name, rings):
        return {"type": "Feature", "properties": {"ADMIN": name},
                "geometry": {"type": "MultiPolygon", "coordinates": [[r] for r in rings]}}
    return json.dumps({"type": "FeatureCollection", "features": [
        feature("Australia", rings), feature("Elsewhere", [_wavy(120, -10, 121, -9.5)])]}).encode()


@pytest.fixture
def builder(tmp_path, monkeypatch):
    """The build script, writing under a folder of its own and pinned to made-up source files.

    Returns the module and a function that writes the two layers, pins their digests and gives the
    arguments that name them."""
    import _au_outline_build as build
    monkeypatch.setattr(build, "REPO", tmp_path)
    for name in ("PY_OUT", "JS_OUT", "FINE_OUT"):
        monkeypatch.setattr(build, name, tmp_path / getattr(build, name).name)
    monkeypatch.setattr(build.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no network"))

    def pin(schematic, fine):
        args = []
        for option, digest, raw in (("--source", "NE_SHA256", schematic),
                                    ("--fine-source", "FINE_SHA256", fine)):
            path = tmp_path / f"{digest}.geojson"
            path.write_bytes(raw)
            monkeypatch.setattr(build, digest, hashlib.sha256(raw).hexdigest())
            args += [option, str(path)]
        return args
    return build, pin


def _module(path):
    names = {}
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), names)
    return names


def test_one_run_writes_the_schematic_pair_and_the_fine_coast(builder):
    """The two layers give three files, and the schematic pair does not depend on the fine layer."""
    build, pin = builder
    assert build.main(pin(_layer(), _layer())) == 0
    pair = [build.PY_OUT.read_bytes(), build.JS_OUT.read_bytes()]
    fine = build.FINE_OUT.read_bytes()
    assert build.main(pin(_layer(), _layer(_wavy(149.0, -39.9, 149.5, -39.4)))) == 0
    assert [build.PY_OUT.read_bytes(), build.JS_OUT.read_bytes()] == pair
    assert build.FINE_OUT.read_bytes() != fine, "sensitivity: the second layer must differ"
    assert build.main(pin(_layer(), _layer())) == 0
    assert build.FINE_OUT.read_bytes() == fine, "the same input gives the same bytes"


def test_the_fine_rings_are_the_source_rings_at_four_decimals_largest_first(builder):
    """Nothing is simplified: every corner of the source is there, rounded, and the rings are the
    ones inside the extent and above the floor."""
    build, pin = builder
    build.main(pin(_layer(), _layer()))
    rings = _module(build.FINE_OUT)["COAST_FINE"]
    source = json.loads(_layer())["features"][0]["geometry"]["coordinates"]
    assert [[tuple(pt) for pt in ring] for ring in rings] == [
        [(round(x, 4), round(y, 4)) for x, y in source[i][0]] for i in (2, 0, 3)]
    assert (145.1234, -42.9877) in rings[1] or (145.1235, -42.9877) in rings[1], \
        "a longitude above 100 keeps its fourth decimal in the written file"


def test_the_fine_borders_meet_the_fine_coast_and_the_schematic_ones_do_not_move(builder):
    build, pin = builder
    build.main(pin(_layer(), _layer()))
    assert [list(seg) for seg in _module(build.PY_OUT)["BORDERS"]] == [list(b) for b in build.BORDERS]
    fine = _module(build.FINE_OUT)["BORDERS_FINE"]
    assert len(fine) == len(build.BORDERS)
    # 26 S from 129 E to 141 E joins two borders and has no end at the coast.
    assert fine[1] == build.BORDERS[1]
    # The made-up mainland reaches 14 S, with a side that wanders by 0.02 degrees.
    assert fine[0][0] != build.BORDERS[0][0]
    assert fine[0][0] == pytest.approx((129, -14), abs=0.03)


@pytest.mark.parametrize("digest", ["NE_SHA256", "FINE_SHA256"])
def test_a_source_that_is_not_the_pinned_bytes_is_refused(builder, monkeypatch, digest):
    """FAILS IF either layer is read without its digest, or a refusal leaves a file written."""
    build, pin = builder
    args = pin(_layer(), _layer())
    monkeypatch.setattr(build, digest, "0" * 64)
    with pytest.raises(SystemExit, match="is not the pinned " + "0" * 64):
        build.main(args)
    assert not any(p.exists() for p in (build.PY_OUT, build.JS_OUT, build.FINE_OUT))


def test_check_names_each_stale_file(builder, capsys):
    build, pin = builder
    args = pin(_layer(), _layer())
    build.main(args)
    capsys.readouterr()
    assert build.main([*args, "--check"]) == 0
    assert "STALE" not in capsys.readouterr().out
    for path in (build.PY_OUT, build.JS_OUT, build.FINE_OUT):
        kept = path.read_bytes()
        path.write_bytes(kept + b"\n")
        assert build.main([*args, "--check"]) == 1
        out = capsys.readouterr().out
        assert [line for line in out.splitlines() if line.startswith("STALE")] == [f"STALE: {path.name}"]
        path.write_bytes(kept)
    build.FINE_OUT.unlink()
    assert build.main([*args, "--check"]) == 1


# ------------------------------------------------------------------ the committed fine coast


def test_every_fine_ring_is_a_closed_polygon_inside_the_extent():
    """A ring left open would fill to an arbitrary chord. The extent also keeps out the territories
    the source carries with Australia: Macquarie Island and Lord Howe Island lie east of it."""
    ext = au.EXTENT
    for n, ring in enumerate(fine.COAST_FINE):
        assert ring[0] == ring[-1] and len(ring) >= 4 and geom._ring_area(ring) > 0, n
        assert all(a != b for a, b in zip(ring, ring[1:])), f"ring {n} repeats a point"
        assert all(ext["w"] <= x <= ext["e"] and ext["s"] <= y <= ext["n"] for x, y in ring), n


def test_the_fine_coast_holds_every_ring_its_header_counts():
    """The mainland, Tasmania and the islands the header states. The full comparison is the script's
    --check, which needs source files that are not in the repository."""
    stated = re.search(r"Tasmania, then (\d+) islands", " ".join(fine.__doc__.split()))
    assert len(fine.COAST_FINE) == 2 + int(stated.group(1))


def test_the_fine_rings_run_from_the_largest_with_the_mainland_and_tasmania_first():
    areas = [geom._ring_area(ring) for ring in fine.COAST_FINE]
    assert areas == sorted(areas, reverse=True)
    mainland, tasmania = fine.COAST_FINE[:2]
    assert geom._in_ring((133.88, -23.7), mainland), "Alice Springs is on the first ring"
    assert geom._in_ring((146.6, -42.0), tasmania), "the middle of Tasmania is on the second"


def _km_to_coast(place, rings):
    """Kilometres from a place to the nearest point of any ring, on a plane scaled at the place."""
    lon, lat = place
    kx, ky = geom._km_per_degree(lat)
    best = math.inf
    for ring in rings:
        near = [((x - lon) * kx, (y - lat) * ky) for x, y in ring]
        for (ax, ay), (bx, by) in zip(near, near[1:]):
            dx, dy = bx - ax, by - ay
            t = max(0, min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def test_every_schematic_vertex_lies_within_six_kilometres_of_the_fine_coast():
    """The two outlines are one country at two scales. FAILS IF either is derived again from a source
    or a projection the other does not share."""
    far = max((_km_to_coast(pt, fine.COAST_FINE), pt) for ring in au.COAST for pt in ring[:-1])
    assert far[0] < 6, far


def test_the_fine_borders_are_the_schematic_ones_with_their_coastal_ends_on_the_fine_coast():
    """Every corner stays, every inland end stays, and the six ends at the sea stand on the coast."""
    assert len(fine.BORDERS_FINE) == len(au.BORDERS)
    met = 0
    for ours, theirs in zip(fine.BORDERS_FINE, au.BORDERS):
        assert ours[1:-1] == theirs[1:-1]
        for end, was in ((ours[0], theirs[0]), (ours[-1], theirs[-1])):
            if end != was:
                met += 1
                assert _km_to_coast(end, fine.COAST_FINE) < 0.02, end
    assert met == 6
    corners = {(129, -26), (141, -26), (138, -26), (141, -29), (141, -34.1)}
    ends = {tuple(end) for seg in fine.BORDERS_FINE for end in (seg[0], seg[-1])}
    assert corners <= ends


def test_the_fine_coast_records_where_it_came_from_and_what_it_is_for():
    """FAILS IF the header stops naming the layer, the commit, the digest, the terms, the island
    floor, the script or the one use the file has."""
    import _au_outline_build as build
    head = " ".join(fine.__doc__.split())
    for needle in ("Natural Earth", build.FINE_LAYER, build.NE_COMMIT, build.FINE_SHA256,
                   "public domain", f"islands from {build.FINE_MIN_ISLAND_AREA_DEG2} square degrees",
                   f"within {build.BORDER_REACH_KM} km", "_au_outline_build.py", "STATION MAPS ONLY"):
        assert needle in head, needle
