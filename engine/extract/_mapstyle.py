#!/usr/bin/env python3
"""The data colours of the station maps and the width of the collections index map, for the entity
pages and the link-preview cards alike.

Stdlib only, and it imports nothing of the engine's, so _pages and _cards can both import it. The
portal suite lifts _TYPE_COL, _COLL_PAL and _member_colours out of this file's source text, so each
keeps its name at top level and _COLL_PAL stays on one line.
"""
from __future__ import annotations

import colorsys

# The portal's own data-type ramp (portal/src/state.js TYPE_COL and the --lpmt, --bbmt, --amt and
# --gds tokens), byte for byte, so the page maps and the SPA map speak one colour language. It is a
# data encoding, not chrome. On the page maps every mark drawn in it takes a var(--dot-edge) stroke
# (.mm-dots), which is what keeps the lighter hues legible on the light map panel; a survey card's
# marks take the same edge where they are large enough to hold one.
_TYPE_COL = {"LPMT": "#3F88C8", "BBMT": "#FFC14F", "AMT": "#9FCB5A", "GDS": "#CE348A"}
_TYPE_FALLBACK = "#4FC3D9"

# The portal collections view's member palette (portal/src/state.js COLL_PAL), same order. It has
# eight entries and must NOT cycle: a collection with more members than that would give two surveys the
# same colour and its legend could not disambiguate them (AusLAMP: 14 members, 8 colours, 6 reused).
_COLL_PAL = ("#2E8FA3", "#EF7256", "#8A5FC0", "#5BAE6A", "#3F6FC4", "#C255A0", "#D9A23B", "#A85454")

_COLL_INDEX_MAP_WIDTH = 380     # the collections index card map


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
