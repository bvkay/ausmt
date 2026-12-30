#!/usr/bin/env python3
"""The link-preview cards: one 1200 by 630 PNG for each survey, each collection, each hub page and the
site's home page.

_pages.emit_pages decides which cards a build writes and hands each its text and stations; nothing
here knows about a page. The page's own colours come in as an argument, so a card and the page it
previews are drawn in one set of them. Pillow is imported inside the functions that draw, so a build
with no surveys runs without it.
"""
from __future__ import annotations

import functools
import math
from pathlib import Path
from types import SimpleNamespace

import _au_coast_fine as fine
import _au_outline as au
from _mapgeom import (_clip_line, _clip_ring, _emptiest_box, _km_per_degree, _proj, _simplify_line,
                      _simplify_ring)
from _mapstyle import _COLL_INDEX_MAP_WIDTH, _TYPE_COL, _TYPE_FALLBACK, _member_colours

# The page token behind each colour a card draws in.
_CARD_TOKENS = {"ground": "--bg", "text": "--text", "muted": "--muted", "heading": "--heading",
                "line": "--map-line", "sea": "--map-bg", "land": "--coast-fill",
                "coast": "--coast-line", "dot_edge": "--dot-edge", "inset": "--map-panel"}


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
# The site name that opens the left column, as the part set bold and the part set regular. It is
# centred by its capitals in a band of this height from _CARD_WORDMARK_Y.
_CARD_WORDMARK = ("Aus", "MT")
_CARD_WORDMARK_Y = 44
_CARD_WORDMARK_BAND = 52
_CARD_WORDMARK_SIZE = 40
_CARD_ADDRESS = "ausmt.auscope.org.au"
_CARD_ADDRESS_Y = 470
_CARD_ADDRESS_SIZE = 34

# The kind label between the wordmark and the title: it names what the reader has landed on before
# the title does. Tracked caps, muted so that they do not compete with the title.
_CARD_KIND_SIZE = 22
_CARD_KIND_Y = 138
_CARD_KIND_TRACKING = 2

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

# The factor a map is drawn at before it is resampled down: a dot or a thin line drawn straight onto
# the card has stepped edges.
_CARD_SUPERSAMPLE = 2
_CARD_PANEL_RADIUS = 12           # the rounding of the panel frame's corners

# The survey card's map, in card pixels. A coast is kept to within the tolerance of where it runs, and
# a border is drawn as dashes this long, this far apart.
_CARD_MAP_TOLERANCE = 0.5
_CARD_MAP_STROKE = 2
_CARD_MAP_DASH = (9, 7)
# How far past the frame the map is drawn. A filled coast cut to a window leaves lines along the
# window's edge, and the frame's mask has to hide them.
_CARD_MAP_BLEED = 8

# The Australia locator inset: the width of its map, the panel's outset from that map, the gap the
# panel keeps from the frame it sits in, and its opacity. The inset covers part of the map it is
# explaining, so its panel and coastline let the stations under them show through and only the centre
# marker is opaque.
_CARD_INSET_WIDTH = 150
_CARD_INSET_OUTSET = 10
_CARD_INSET_GAP = 10
_CARD_INSET_ALPHA = 0.92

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

# The hub cards, as (the name their card takes, the kind label they carry, the title they set).
_HUB_CARDS = (("surveys", "SURVEYS", "Surveys"),
              ("collections", "COLLECTIONS", "Collections"))
# The line under each hub card's title, as the lines it is set on. The surveys hub sets the site's
# tagline, on two lines so that no word is left to wrap on its own. The collections hub says what a
# collection is instead of repeating the tagline.
_HUB_CARD_LINES = {"surveys": ("Australia's Magnetotelluric", "Data Portal"),
                   "collections": ("Curated programmes, regions,", "provinces and thematic datasets")}
# The box a hub card's map is fitted into, centred inside it. It keeps clear of the text column's edge
# by more than the survey card's panel gutter, because this map has no frame to separate it from the
# type beside it.
_HUB_CARD_BOX = (600, 30, 1180, 600)
# The share of the box a map of the continent keeps clear on each side, and the radius of a station's
# dot on it.
_CONTINENT_PAD = 0.04
_CONTINENT_DOT = 2.4
# The order the types are drawn in, which decides what shows where surveys overlap: the types with the
# most stations first, so that they do not cover the rest. A type not named here goes under them all.
_CONTINENT_ORDER = ("AMT", "BBMT", "LPMT", "GDS")
# What a hub card or the home card may weigh. Crawlers fetch these on every share, and the map is a
# field of resampled edges, which is the one thing a PNG cannot pack down.
_STATION_MAP_CARD_BUDGET = 300 * 1024

# The home card: the wordmark's band and type size, the site's tagline and what the site is for, each
# set one line to a row as (first row, step, type size). The text column stops short of the west edge
# of the drawing extent in the box, which is where the map can first carry ink.
_HOME_CARD = "home"
_HOME_CARD_BOX = (520, 20, 1190, 610)
_HOME_CARD_TEXT_WIDTH = 468
_HOME_CARD_WORDMARK = {"y": 70, "band": 92, "size": 71}
_HOME_CARD_TAGLINE = (214, 46, 38)
_HOME_CARD_ABOUT = (336, 34, 24)
_HOME_CARD_LINES = ("Discover, explore and access", "magnetotelluric data from across Australia",
                    "with station metadata and provenance.")
# The names in the flat card tree that belong to no survey. A survey slugged like one would overwrite
# that card, so the emitter refuses the slug.
_RESERVED_CARDS = frozenset({_HOME_CARD, *(name for name, _kind, _title in _HUB_CARDS)})

# The AuScope lockup that closes the left column: its drawn height, and the clear space it keeps
# above the card's bottom edge.
_CARD_LOCKUP_SIZE = 46
_CARD_LOCKUP_BASE = 44
# Where the shipped lockup is cut out of the wider vendored artwork. The columns to the right of it
# carry a second organisation's mark and a descriptor line that is unreadable at card height, and a
# line nobody can read is a line the card should not set.
_AUSCOPE_CROP_X = 1200

# The assets the cards draw with. They ship BESIDE this module rather than being read from
# portal/vendor/, because the engine image carries no portal tree: an emitter that reached across to
# the portal would draw an unsigned card in exactly the environment that serves the corpus. The
# lockup is pinned against the portal's file, and the face against its provenance note beside it.
_CARD_LOCKUP = Path(__file__).resolve().parent / "_auscope_lockup.png"
_CARD_ADDRESS_FACE = Path(__file__).resolve().parent / "_inter_bold.ttf"


def _rgb(colour):
    """'#RRGGBB' as the (r, g, b) tuple the raster cards draw with, so a card and the SVG panel it
    previews can share one declared colour instead of each carrying its own literal."""
    h = str(colour).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _card_colours(tokens) -> SimpleNamespace:
    """The colours of a card as (r, g, b), one attribute for each use in _CARD_TOKENS.

    Args:
        tokens: The page's colour tokens, as {"--name": "#RRGGBB"}.

    Raises:
        KeyError: A token the cards need is not among them. There is no default, because a card in a
            colour of its own would look like a page of another site."""
    missing = sorted(set(_CARD_TOKENS.values()) - set(tokens))
    if missing:
        raise KeyError(f"the page declares no {', '.join(missing)}, which the link-preview cards draw in")
    return SimpleNamespace(**{use: _rgb(tokens[token]) for use, token in _CARD_TOKENS.items()})


def _card_mark(path, height):
    """One mark image at `height` pixels, at its own aspect."""
    from PIL import Image
    with Image.open(path) as src:
        mark = src.convert("RGBA")
        return mark.resize((round(height * mark.width / mark.height), height), Image.LANCZOS)


def _card_wordmark(d, colours, y=_CARD_WORDMARK_Y, band=_CARD_WORDMARK_BAND, size=_CARD_WORDMARK_SIZE):
    """The site name, on the text margin at the top of the column: type alone, with no mark beside it.

    The first part is Inter Bold and the second the library's regular face, set on one cap line."""
    bold, regular = _card_address_font(size), _card_font(size)
    first, second = _CARD_WORDMARK
    _left, top, _right, bottom = d.textbbox((0, 0), first, font=bold)
    caps_y = y + round((band - (bottom - top)) / 2)
    d.text((_CARD_MARGIN, caps_y - top), first, font=bold, fill=colours.heading)
    d.text((_CARD_MARGIN + d.textlength(first, font=bold),
            caps_y - d.textbbox((0, 0), second, font=regular)[1]),
           second, font=regular, fill=colours.heading)


def _card_address_line(d, colours):
    """The address, on a line of its own on the card's text margin, with no mark beside it."""
    d.text((_CARD_MARGIN, _CARD_ADDRESS_Y), _CARD_ADDRESS,
           font=_card_address_font(_CARD_ADDRESS_SIZE), fill=colours.heading)


def _card_auscope_lockup(img):
    """The AuScope logo with its name, in colour, last in the card's left column and the only logo on
    the card.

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
    """Inter Bold, the face of the address, the kind label and the bold part of the wordmark.

    The rest of a card's type is in Pillow's bundled face, which ships with the library and so cannot
    go missing.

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
    top = d.textbbox((0, _CARD_ADDRESS_Y), _CARD_ADDRESS,
                     font=_card_address_font(_CARD_ADDRESS_SIZE))[1]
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


def _card_kind_label(d, colours, kind):
    """The word for what the card previews, between the wordmark and the title."""
    _card_tracked(d, (_CARD_MARGIN, _CARD_KIND_Y), kind,
                  _card_address_font(_CARD_KIND_SIZE), colours.muted, _CARD_KIND_TRACKING)


def _draw_left_column(img, d, colours, kind, title, rows, width, max_title_lines):
    """The column every card carries, top to bottom: the wordmark, the kind label, the title, the
    block of `rows`, the address and the AuScope lockup.

    Args:
        rows: The lines under the title, each as (text, type size, ink, step to the next line).
        width: The declared width. Nothing steps outside it: the title walks the size ladder and
            wraps, and the rows wrap, so no name however long runs into the map beside it."""
    _card_wordmark(d, colours)
    _card_kind_label(d, colours, kind)
    size, lines, block = _card_left_column(d, title, rows, width, max_title_lines)
    y = _CARD_TITLE_Y
    for line in lines:
        d.text((_CARD_MARGIN, y), line, font=_card_font(size), fill=colours.heading)
        y += round(size * 1.18)
    for row_y, line, font, ink in block:
        d.text((_CARD_MARGIN, row_y), line, font=font, fill=ink)
    _card_address_line(d, colours)
    _card_auscope_lockup(img)


def _dot_radius(n_stations):
    """The radius of a station's dot on a map of this many stations, in card pixels."""
    return 4 if n_stations <= 60 else (3 if n_stations <= 200 else 2.2)


def _card_footprint_fit(points, box=_CARD_PANEL, pad=_CARD_PANEL_PAD):
    """The projection that fits every one of `points` inside `box`, centred and padded.

    ONE scale in pixels per kilometre carries both axes, so a survey keeps its shape rather than
    being stretched to fill the panel; the kilometres are taken at the footprint's mid latitude. The
    scale is the largest that holds the whole extent inside the padded box, so a compact survey is
    not shrunk away either. What is optimised is the viewport: no station is moved,
    merged or dropped to make a footprint read better. An extent with no width or no height still
    lands in the middle rather than on an edge, and one with neither is drawn at one pixel to the
    kilometre.

    Returns:
        (lon, lat) -> (x, y), and its inverse, (x, y) -> (lon, lat)."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    lons = [pt[0] for pt in points]
    lats = [pt[1] for pt in points]
    lo0, la1 = min(lons), max(lats)
    kx, ky = _km_per_degree((min(lats) + la1) / 2)
    width, height = (max(lons) - lo0) * kx, (la1 - min(lats)) * ky
    limits = [side * (1 - 2 * pad) / span for side, span in ((bw, width), (bh, height)) if span > 0]
    scale = min(limits) if limits else 1.0
    ox, oy = x0 + (bw - width * scale) / 2, y0 + (bh - height * scale) / 2

    def project(lon, lat):
        return (ox + (lon - lo0) * kx * scale, oy + (la1 - lat) * ky * scale)

    def locate(x, y):
        return (lo0 + (x - ox) / (kx * scale), la1 - (y - oy) / (ky * scale))
    return project, locate


def _draw_dashes(d, points, ink, width, dash):
    """A line drawn as dashes, which run on through its corners. Pillow has no dashed line.

    Args:
        dash: (length of a dash, length of a gap)."""
    on, period = dash[0], sum(dash)
    before = 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        length = math.dist((x0, y0), (x1, y1))
        for n in range(int(before // period), int((before + length) // period) + 1):
            ends = [min(max(at - before, 0), length) for at in (n * period, n * period + on)]
            if ends[0] < ends[1]:
                d.line([(x0 + (x1 - x0) * at / length, y0 + (y1 - y0) * at / length) for at in ends],
                       fill=ink, width=width)
        before += length


def _survey_map(colours, project, locate, frame):
    """The country behind a survey's stations, as an image the size of `frame`: the sea, the land, the
    state borders and the fine coastline.

    The coast is cut to the window in degrees, projected and only then simplified, so the detail kept
    is what the map can show.

    Args:
        project, locate: The survey's projection and its inverse, from _card_footprint_fit.
        frame: (left, top, right, bottom) on the card, the last row and column included."""
    from PIL import Image, ImageDraw
    left, top, right, bottom = frame
    west, north = locate(left - _CARD_MAP_BLEED, top - _CARD_MAP_BLEED)
    east, south = locate(right + _CARD_MAP_BLEED, bottom + _CARD_MAP_BLEED)
    window = (west, east, south, north)
    s = _CARD_SUPERSAMPLE

    def drawn(points, simplify):
        placed = simplify([project(lon, lat) for lon, lat in points], _CARD_MAP_TOLERANCE)
        return [((x - left) * s, (y - top) * s) for x, y in placed]
    size = (right - left + 1, bottom - top + 1)
    layer = Image.new("RGB", (size[0] * s, size[1] * s), colours.sea)
    d = ImageDraw.Draw(layer)
    for ring in fine.COAST_FINE:
        land = _clip_ring(ring, window)
        if land:
            d.polygon(drawn(land, _simplify_ring), fill=colours.land)
    dash = tuple(n * s for n in _CARD_MAP_DASH)
    for border in fine.BORDERS_FINE:
        for piece in _clip_line(border, window):
            _draw_dashes(d, drawn(piece, _simplify_line), colours.line, _CARD_MAP_STROKE * s, dash)
    # The coast goes on last, so that a border ends at it and not on it. It is stroked from its own
    # cut, because the edge of a filled one is not coast where the window cut it.
    for ring in fine.COAST_FINE:
        for piece in _clip_line(ring, window):
            d.line(drawn(piece, _simplify_line), fill=colours.coast, width=_CARD_MAP_STROKE * s,
                   joint="curve")
    return layer.resize(size, Image.BOX)


def _in_extent(lon, lat) -> bool:
    """Whether a place is on the maps of the whole continent."""
    ext = au.EXTENT
    return ext["w"] <= lon <= ext["e"] and ext["s"] <= lat <= ext["n"]


def _draw_inset(img, d, colours, centre, plotted, frame):
    """The Australia locator inset, in the corner of `frame` that covers the fewest stations.

    It is drawn on a layer of its own and composited at _CARD_INSET_ALPHA. The centre marker is drawn
    afterwards, on the card, so the one mark that says WHERE stays at full strength. A survey centred
    off the inset's map gets no inset, because there is no place on it to mark.

    Args:
        centre: The (lon, lat) the marker stands on.
        plotted: The stations' (x, y) places on the card."""
    from PIL import Image, ImageDraw
    ext = au.EXTENT
    if not _in_extent(*centre):
        return
    iw = _CARD_INSET_WIDTH
    ih = round(iw * (ext["n"] - ext["s"]) / (ext["e"] - ext["w"]))
    out, near = _CARD_INSET_OUTSET, _CARD_INSET_GAP
    wide, high = iw + 2 * out, ih + 2 * out
    left, top, right, bottom = frame
    # In the order of preference, because the first of equals is taken.
    boxes = [(x, y, x + wide, y + high) for y in (bottom - near - high, top + near)
             for x in (right - near - wide, left + near)]
    box = boxes[_emptiest_box(plotted, boxes)]
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle(box, radius=10, fill=colours.inset, outline=colours.line, width=2)

    def place(lon, lat):
        return (box[0] + out + (lon - ext["w"]) / (ext["e"] - ext["w"]) * iw,
                box[1] + out + (ext["n"] - lat) / (ext["n"] - ext["s"]) * ih)
    for ring in au.COAST:
        ld.polygon([place(lon, lat) for lon, lat in ring], fill=colours.land, outline=colours.coast)
    # Scaling the layer's alpha CHANNEL rather than each fill keeps the edges the shapes were drawn
    # with instead of re-cutting them.
    img.paste(layer, (0, 0), layer.getchannel("A").point(lambda a: round(a * _CARD_INSET_ALPHA)))
    cx, cy = place(*centre)
    d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=colours.heading)
    d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], outline=colours.heading, width=2)


def _draw_survey_panel(img, d, colours, points):
    """The survey card's map: the country, the stations over it and the locator inset, in a frame that
    masks the country so that none of it shows past the rounded corners."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = _CARD_PANEL
    out = _CARD_PANEL_INSET
    frame = (x0 - out, y0 - out, x1 + out, y1 + out)
    project, locate = _card_footprint_fit(points)
    country = _survey_map(colours, project, locate, frame)
    mask = Image.new("L", country.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, country.width - 1, country.height - 1],
                                           radius=_CARD_PANEL_RADIUS, fill=255)
    img.paste(country, frame[:2], mask)
    d.rounded_rectangle(frame, radius=_CARD_PANEL_RADIUS, outline=colours.line, width=2)
    r = _dot_radius(len(points))
    # An edge on a smaller dot would leave none of the colour inside it.
    edge = colours.dot_edge if r >= 3 else None
    plotted = [project(lon, lat) for lon, lat, _ty in points]
    for (x, y), (_lon, _lat, ty) in zip(plotted, points):
        d.ellipse([x - r, y - r, x + r, y + r], fill=_rgb(_TYPE_COL.get(ty, _TYPE_FALLBACK)),
                  outline=edge)
    lons, lats = [pt[0] for pt in points], [pt[1] for pt in points]
    centre = ((min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2)
    _draw_inset(img, d, colours, centre, plotted, frame)


def _og_card(path, *, colours, kind, title, subtitle, region_year, period_line, points):
    """One 1200x630 link-preview card for a survey: its stations on the country they stand in, an
    Australia locator inset and the survey's key numbers."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", _CARD_SIZE, colours.ground)
    d = ImageDraw.Draw(img)
    if points:
        _draw_survey_panel(img, d, colours, points)
    _draw_left_column(img, d, colours, kind, title,
                      ((subtitle, 29, colours.muted, 42), (region_year, 29, colours.muted, 42),
                       (period_line, 26, colours.text, 40)), _CARD_TEXT_WIDTH, 2)
    img.save(path, "PNG", optimize=True)


def _og_collection_card(path, *, colours, kind, title, facts_line, taxonomy_line,
                        coverage_line, member_labels, member_points) -> bool:
    """One 1200x630 link-preview card per collection: the member-coloured map the collections hub page
    draws, at raster scale, on the page maps' own sea and land. Returns whether a card was written.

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
    img = Image.new("RGB", (W, H), colours.ground)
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
                         px0 + pw + _CARD_PANEL_INSET, py0 + ph + _CARD_PANEL_INSET],
                        radius=_CARD_PANEL_RADIUS,
                        fill=colours.sea, outline=colours.line, width=2)
    # The hub card's own projection, with its 8 unit pad scaled by the width ratio so the coastline
    # sits in the panel exactly as it does at the hub's width.
    p = _proj(ext)(pw, ph, 8 * pw / _COLL_INDEX_MAP_WIDTH)
    for ring in au.COAST:
        d.polygon([(px0 + x, py0 + y) for x, y in (p(lo, la) for lo, la in ring)],
                  fill=colours.land, outline=colours.coast)
    r = _dot_radius(len(pts))
    for lon, lat, colour in pts:
        x, y = p(lon, lat)
        d.ellipse([px0 + x - r, py0 + y - r, px0 + x + r, py0 + y + r], fill=colour)

    # The coverage row ranks with the two above it; a record disclosing no start year passes none and
    # the block closes up.
    _draw_left_column(img, d, colours, kind, title,
                      ((facts_line, 29, colours.muted, 42), (taxonomy_line, 29, colours.muted, 42),
                       (coverage_line, 29, colours.muted, 42)), _COLL_CARD_TEXT_WIDTH, 3)
    img.save(path, "PNG", optimize=True)
    return True


def _continent_fit(box):
    """The (lon, lat) -> (x, y) that fits the whole drawing extent inside `box`, centred, a degree of
    longitude as long as one of latitude."""
    x0, y0, x1, y1 = box
    ext = au.EXTENT
    wide, high = ext["e"] - ext["w"], ext["n"] - ext["s"]
    scale = (1 - 2 * _CONTINENT_PAD) * min((x1 - x0) / wide, (y1 - y0) / high)
    west, north = (x0 + x1 - wide * scale) / 2, (y0 + y1 - high * scale) / 2
    return lambda lon, lat: (west + (lon - ext["w"]) * scale, north + (ext["n"] - lat) * scale)


def _station_map(colours, box, stations):
    """Every station on the schematic outline of the continent, each in its data type's colour, as an
    image of `box`.

    The land stands on the card's own ground, with no colour for the sea. A station off the drawing
    extent is left off: held to the edge, it would mark a place that has no data.

    Args:
        box: (left, top, right, bottom) on the card.
        stations: (lon, lat, data type)."""
    from PIL import Image, ImageDraw
    s = _CARD_SUPERSAMPLE
    size = (box[2] - box[0], box[3] - box[1])
    place = _continent_fit((0, 0, size[0] * s, size[1] * s))
    layer = Image.new("RGB", (size[0] * s, size[1] * s), colours.ground)
    d = ImageDraw.Draw(layer)
    for ring in au.COAST:
        d.polygon([place(lon, lat) for lon, lat in ring], fill=colours.land, outline=colours.coast,
                  width=s)
    by_type: dict = {}
    for lon, lat, ty in stations:
        if _in_extent(lon, lat):
            by_type.setdefault(ty if ty in _CONTINENT_ORDER else None, []).append(place(lon, lat))
    r = _CONTINENT_DOT * s
    for ty in (None, *_CONTINENT_ORDER):
        ink = _rgb(_TYPE_COL.get(ty, _TYPE_FALLBACK))
        for x, y in by_type.get(ty, ()):
            d.ellipse([x - r, y - r, x + r, y + r], fill=ink)
    # BOX, not LANCZOS: at this radius the two are hard to tell apart, and a box filter leaves an edge
    # pixel few values to take, which at least halves the bytes a link-preview fetcher pays.
    return layer.resize(size, Image.BOX)


def _og_hub_card(path, *, colours, kind, title, lines, counts_line, stations):
    """One 1200x630 link-preview card for a hub page: the card's own left column beside a map of every
    station the build published.

    Args:
        lines: The declared lines under the title, set one per row so no word is left to wrap on its
            own.
        counts_line: What this build published, from the caller, the only place that knows it.
        stations: (lon, lat, data type) of each one."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", _CARD_SIZE, colours.ground)
    img.paste(_station_map(colours, _HUB_CARD_BOX, stations), _HUB_CARD_BOX[:2])
    d = ImageDraw.Draw(img)
    rows = [(line, 29, colours.text, 36) for line in lines]
    rows[-1] = (lines[-1], 29, colours.text, 42)
    rows.append((counts_line, 29, colours.muted, 42))
    _draw_left_column(img, d, colours, kind, title, rows, _CARD_TEXT_WIDTH, 2)
    img.save(path, "PNG", optimize=True)


def _og_home_card(path, *, colours, stations):
    """The 1200x630 link-preview card for the site itself: the wordmark set large, the tagline and what
    the site is for, beside a map of every station the build published.

    Args:
        stations: (lon, lat, data type) of each one."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", _CARD_SIZE, colours.ground)
    img.paste(_station_map(colours, _HOME_CARD_BOX, stations), _HOME_CARD_BOX[:2])
    d = ImageDraw.Draw(img)
    _card_wordmark(d, colours, **_HOME_CARD_WORDMARK)
    for lines, (y, step, size), ink in (
            (_HUB_CARD_LINES["surveys"], _HOME_CARD_TAGLINE, colours.heading),
            (_HOME_CARD_LINES, _HOME_CARD_ABOUT, colours.muted)):
        for n, line in enumerate(lines):
            d.text((_CARD_MARGIN, y + n * step), line, font=_card_font(size), fill=ink)
    _card_address_line(d, colours)
    _card_auscope_lockup(img)
    img.save(path, "PNG", optimize=True)
