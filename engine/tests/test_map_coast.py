"""The coastline behind the station maps: the geometry helpers that cut and simplify it.

The helpers take numbers and give numbers back (engine/extract/_mapgeom.py), so they are held here on
shapes small enough to work out by hand. Everything this module reads is under engine/.
"""
import math
import random
import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ENGINE / "extract"))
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


# ------------------------------------------------------------------ the emptiest box


def test_the_emptiest_box_covers_the_fewest_points_and_a_tie_goes_to_the_first():
    boxes = [(0, 0, 4, 4), (6, 0, 10, 4), (0, 6, 4, 10)]
    assert geom._emptiest_box([], boxes) == 0
    assert geom._emptiest_box([(1, 1), (2, 2), (7, 1)], boxes) == 2
    assert geom._emptiest_box([(1, 1), (7, 1), (1, 7)], boxes) == 0
    assert geom._emptiest_box([(1, 1), (2, 2), (7, 1), (1, 7)], boxes) == 1
    assert geom._emptiest_box([(4, 4)], boxes) == 1, "a point on the edge of a box is covered"
