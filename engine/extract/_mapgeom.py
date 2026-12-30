#!/usr/bin/env python3
"""The geometry of the station maps on the entity pages and the link-preview cards: kilometres in a
degree on WGS84, the fit of a station footprint to a panel at one scale, the projection of a fixed
extent of degrees onto a panel, the cutting of a coast to a window for stroking and for filling, its
simplification, the join of a border to a coast, and the choice of the box that covers the fewest
points.

Numbers in, numbers out. Drawing belongs to _pages and _cards, which import this module, as the
outline's build script does for the simplification and the borders; nothing here knows about svg
text, page classes, pixels or colours. Stdlib only, and it imports none of them.
"""
from __future__ import annotations

import math

# The station-grid zoom, in SVG user units. The margins hold station centres clear of the frame, and
# the bottom one is the band the scale bar and its label sit in.
_ZOOM_PAD = 0.12                  # share of the width kept clear at each side
_ZOOM_TOP, _ZOOM_BOTTOM = 12, 26
_ZOOM_MIN_HEIGHT, _ZOOM_MAX_HEIGHT = 90, 320
# The least span the scale is computed for, in km, so stations on one line or in one place still
# have a finite scale.
_ZOOM_MIN_SPAN_KM = 0.05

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


def _share_inside(a, b, window):
    """The share of the straight segment from `a` to `b` that lies in the window, edges included.

    The Liang-Barsky test: each edge of the window narrows the share of the segment that can be
    inside, and the segment misses when nothing is left.

    Args:
        a, b: The ends, as (x, y).
        window: (west, east, south, north).

    Returns:
        (start, end), each from 0 at `a` to 1 at `b`, or None where the segment misses."""
    west, east, south, north = window
    start, end = 0.0, 1.0
    for at, step, low, high in ((a[0], b[0] - a[0], west, east), (a[1], b[1] - a[1], south, north)):
        if step == 0:
            if not low <= at <= high:
                return None
            continue
        enter, leave = sorted(((low - at) / step, (high - at) / step))
        start, end = max(start, enter), min(end, leave)
    return (start, end) if start <= end else None


def _segment_meets_window(a, b, window) -> bool:
    """Whether any part of the straight segment from `a` to `b` lies in the window, edges included."""
    return _share_inside(a, b, window) is not None


def _clip_line(points, window) -> list:
    """The parts of a line inside a window, cut at its edge, for STROKING.

    A ring is given as a line whose last point repeats its first; the point where it closes is not a
    cut. A line that only touches the window has no part inside. Filling takes _clip_ring instead:
    the cuts leave these pieces open.

    Args:
        points: The line, as (x, y).
        window: (west, east, south, north).

    Returns:
        The pieces in the line's own order and direction, each a list of two points or more."""
    west, east, south, north = window

    def at(a, b, share):
        if share in (0, 1):
            return b if share else a
        # Held to the window, because the interpolation can round to just outside the edge it is on.
        return (min(max(a[0] + share * (b[0] - a[0]), west), east),
                min(max(a[1] + share * (b[1] - a[1]), south), north))
    pieces, piece = [], []
    for a, b in zip(points, points[1:]):
        if a == b:
            continue
        share = _share_inside(a, b, window)
        if share is None or share[0] == share[1]:
            piece = []
            continue
        if not piece or share[0] > 0:
            piece = [at(a, b, share[0])]
            pieces.append(piece)
        piece.append(at(a, b, share[1]))
        if share[1] < 1:
            piece = []
    if len(pieces) > 1 and points[0] == points[-1] == pieces[0][0] == pieces[-1][-1]:
        pieces[0] = pieces.pop() + pieces[0][1:]
    return pieces


def _in_ring(point, ring) -> bool:
    """Whether a point is inside a closed ring, by the even-odd rule."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
            inside = not inside
    return inside


def _ring_area(ring) -> float:
    """The area inside a closed ring, in the square of its own units."""
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))) / 2


def _clip_ring(ring, window) -> list:
    """A closed ring cut to a window, for FILLING.

    The cut runs along the window's edge, so the result is never stroked: the edge would be drawn as
    coast. Stroking takes _clip_line. Where the window cuts the ring into several parts they stay
    joined by lines of no area along the edge. A renderer that paints the outline of what it fills
    shows those, so give it a window a little larger than the panel.

    Args:
        ring: The closed ring, as (x, y).
        window: (west, east, south, north).

    Returns:
        A closed ring: the window itself where it is all inside, and an empty list where no part of
        it is."""
    west, east, south, north = window
    frame = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    middle = ((west + east) / 2, (south + north) / 2)
    if not _clip_line(ring, window):
        return frame if _in_ring(middle, ring) else []
    # Sutherland-Hodgman: the ring is cut by the line of each edge in turn.
    out = list(ring[:-1])
    for axis, edge, side in ((0, west, 1), (0, east, -1), (1, south, 1), (1, north, -1)):
        before, out = out, []
        for a, b in zip(before[-1:] + before[:-1], before):
            a_in, b_in = side * (a[axis] - edge) >= 0, side * (b[axis] - edge) >= 0
            if a_in != b_in:
                share = (edge - a[axis]) / (b[axis] - a[axis])
                other = a[1 - axis] + share * (b[1 - axis] - a[1 - axis])
                out.append((edge, other) if axis == 0 else (other, edge))
            if b_in:
                out.append(b)
    out += out[:1]
    # A ring that only runs along an edge leaves a shape of no area, or the whole window.
    filled, whole = _ring_area(out), _ring_area(frame)
    if filled <= 1e-12 * whole:
        return []
    return frame if filled >= (1 - 1e-12) * whole else out


def _simplify_line(points, tolerance) -> list:
    """Douglas-Peucker over a line: some of its own points, each one dropped lying within
    `tolerance` of the straight line through the two kept on either side of it. Both ends are kept.

    Iterative, because a long coast at a fine tolerance nests deeper than the interpreter's stack
    allows. The distance is to the endless line through the two points kept, not to the chord
    between them, so a coast that doubles back just past the end of a chord can lose that turn. The
    committed schematic outline depends on this measure to the byte."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        (x1, y1), (x2, y2) = points[a], points[b]
        dx, dy = x2 - x1, y2 - y1
        den = math.hypot(dx, dy)
        worst, idx = -1.0, -1
        for i in range(a + 1, b):
            x0, y0 = points[i]
            d = (math.hypot(x0 - x1, y0 - y1) if den == 0
                 else abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / den)
            if d > worst:
                worst, idx = d, i
        if worst > tolerance:
            keep[idx] = True
            stack.append((a, idx))
            stack.append((idx, b))
    return [p for p, k in zip(points, keep) if k]


def _simplify_ring(ring, tolerance) -> list:
    """Douglas-Peucker on a CLOSED ring, which is returned closed.

    The ring is first turned to start at its western-most vertex: the routine keeps the two ends it
    is given, so a seam wherever the source starts the ring would make the output depend on it."""
    body = ring[:-1] if ring[0] == ring[-1] else list(ring)
    k = min(range(len(body)), key=lambda i: body[i])
    return _simplify_line(body[k:] + body[:k + 1], tolerance)


def _coast_along(start, step, rings, limit):
    """How many of `step` the nearest crossing of any ring lies from `start`, or None beyond
    `limit` steps."""
    (x, y), (dx, dy) = start, step
    nearest = None
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            ex, ey = x2 - x1, y2 - y1
            cross = dx * ey - dy * ex
            if cross == 0:
                continue
            along = ((x1 - x) * ey - (y1 - y) * ex) / cross
            across = ((x1 - x) * dy - (y1 - y) * dx) / cross
            if 0 <= along <= limit and 0 <= across <= 1 and (nearest is None or along < nearest):
                nearest = along
    return nearest


def _meet_coast(line, rings, reach_km) -> list:
    """Bring the ends of a border to the coast.

    An end on land is run on along its own last segment to the first coast it crosses, and an end at
    sea is cut back along that segment to the first coast behind it. An end with no such crossing
    within reach stays where it is, as a corner where borders meet inland must.

    Args:
        line: The border, as (lon, lat).
        rings: The closed rings of the coast, as (lon, lat).
        reach_km: The furthest an end may move, in km."""
    def met(end, before):
        dx, dy = end[0] - before[0], end[1] - before[1]
        kx, ky = _km_per_degree(end[1])
        limit = reach_km / math.hypot(dx * kx, dy * ky)
        if not any(_in_ring(end, ring) for ring in rings):
            dx, dy, limit = -dx, -dy, min(limit, 1)
        along = _coast_along(end, (dx, dy), rings, limit)
        return end if along is None else (end[0] + along * dx, end[1] + along * dy)
    return [met(line[0], line[1]), *line[1:-1], met(line[-1], line[-2])]


def _emptiest_box(points, boxes) -> int:
    """The index of the box that covers the fewest points, its edges included. The first of equals
    wins, so the caller lists the boxes in its order of preference.

    Args:
        points: (x, y) places.
        boxes: (left, top, right, bottom), in the same units."""
    def covered(box):
        left, top, right, bottom = box
        return sum(left <= x <= right and top <= y <= bottom for x, y in points)
    return min(range(len(boxes)), key=lambda i: covered(boxes[i]))


def _proj(extent):
    w, e, s, n = extent["w"], extent["e"], extent["s"], extent["n"]

    def to(width, height, pad):
        def p(lon, lat):
            x = pad + (lon - w) / (e - w) * (width - 2 * pad)
            y = pad + (n - lat) / (n - s) * (height - 2 * pad)
            return round(x, 1), round(y, 1)
        return p
    return to
