#!/usr/bin/env python3
"""The link-preview cards: one 1200 by 630 PNG for each survey, each collection and each hub page.

_pages.emit_pages decides which cards a build writes and hands each its text and stations; nothing
here knows about a page. Pillow is imported inside the functions that draw, so a build with no
surveys runs without it.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path

import _au_outline as au
from _mapgeom import _km_per_degree, _proj
from _mapstyle import _COLL_INDEX_MAP_WIDTH, _member_colours

# The raster collection card's map colours. The SVG panels take the tokens through their classes
# (.mm-panel, .mm-rule, .mm-coast, .mm-line); a PNG reads no stylesheet, so the card states its own
# navy ground here, the ground its white wordmark and tagline inks are chosen for.
_MAP_PANEL = "#18213D"
_MAP_PANEL_LINE = "#222C4E"
_COAST_FILL = "#1D3140"
_COAST_LINE = "#3A5266"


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

    ONE scale in pixels per kilometre carries both axes, so a survey keeps its shape rather than
    being stretched to fill the panel; the kilometres are taken at the footprint's mid latitude. The
    scale is the largest that holds the whole extent inside the padded box, so a compact survey is
    not shrunk away either. What is optimised is the viewport: no station is moved,
    merged or dropped to make a footprint read better. An extent with no width or no height still
    lands in the middle rather than on an edge, which is the single-station case."""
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
