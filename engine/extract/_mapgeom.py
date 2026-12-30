#!/usr/bin/env python3
"""The geometry of the station maps on the entity pages and the link-preview cards: kilometres in a
degree on WGS84, the fit of a station footprint to a panel at one scale, the test of a line segment
against a window, and the projection of a fixed extent of degrees onto a panel.

Numbers in, numbers out. Drawing belongs to _pages and _cards, which import this module; nothing
here knows about svg text, page classes, pixels or colours. Stdlib only, and it imports neither.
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


def _proj(extent):
    w, e, s, n = extent["w"], extent["e"], extent["s"], extent["n"]

    def to(width, height, pad):
        def p(lon, lat):
            x = pad + (lon - w) / (e - w) * (width - 2 * pad)
            y = pad + (n - lat) / (n - s) * (height - 2 * pad)
            return round(x, 1), round(y, 1)
        return p
    return to
