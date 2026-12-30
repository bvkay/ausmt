"""The link-preview cards: what every card family carries, and what the collection card carries.

A card is the only thing most people ever see of a page. It is shared into Slack, Teams and X, and
it is resampled to roughly a third of its width on the way, so what it says has to survive at that
size. These are the properties pinned here, all measured off the rendered PNG rather than read back
out of the drawing code, so a constant that still looks right cannot hide a card that is wrong.

THE COLOURS. A card is drawn in the page's own tokens, read out of the stylesheet's :root block, and
a token the cards need that the block does not declare stops the import.

THE WORDMARK. Every card opens its left column with AusMT as type alone, "Aus" bold and "MT"
regular, on the same text margin the title sits on, with no mark beside it.

THE ADDRESS LINE. ausmt.auscope.org.au sits on the card's text margin on a line of its own, in the
heading colour and in Inter Bold, so the card families sign themselves in one face and one colour.

THE AUSCOPE LOCKUP. AuScope's icon with its name sits last in the left column, in colour, at a
declared height above the card's bottom edge. It is the only logo on a card and it is there once.

THE TEXT COLUMN. Every card declares the width its text may occupy, and nothing crosses it: the
title walks the size ladder and wraps, and the fact lines wrap. This is scanned on the pixels of
every card the fixture builds, because the failure it prevents is type running into the map panel.

THE COLLECTION CARD. It previews the collection page's own map at its declared scale: every member
station, coloured by member survey in the hub's palette, with NO locator inset (a grouping of
surveys has no single place to point at).

THE SURVEY MAP. A survey card draws its stations over the sea, the land, the fine coastline and the
state borders, inside a frame nothing crosses.

THE LOCATOR INSET. On a survey card it sits in the corner of the map that covers the fewest stations.
It is composited at _CARD_INSET_ALPHA rather than painted opaque, so the stations it covers still show
through it, and only its centre marker stays solid.

THE HUB CARDS. /surveys and /collections carry cards of their own. They take the same left column,
beside a map of every published station on the schematic outline of the continent, each in its data
type's colour.

THE HOME CARD. It previews the site itself: the wordmark set large, the tagline and what the site is
for, beside the hub cards' map. The portal's own pages name it, and so does a page of the build that
has no card of its own.
"""
import hashlib
import itertools
import json
import math
import random
import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("mt_metadata")
pytest.importorskip("PIL")

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "extract"))
sys.path.insert(0, str(REPO))
import _pages  # noqa: E402
import build_portal  # noqa: E402

_WORKFLOW = REPO.parent / ".github" / "workflows" / "build-products.yml"
SAMPLE_EDIS = sorted((REPO / "data" / "sample-survey" / "transfer_functions" / "edi").glob("*.edi"))
BASE = "https://ausmt.example.test"

# The AuScope lockup's band, under the address's own. The address's band is read off the emitter
# (_address_rows) rather than declared here, because a band that names rows the address does not
# stand on answers for a line it is not measuring. Each is read across the card's left column only,
# out to the edge the family declares, so the map panel beside them can never answer for either.
_LOCKUP_ROWS = (535, 630)
# The light blue of the AuScope icon.
_LOCKUP_LIGHT = (168, 164, 199)
# The top-left corner, wide enough to catch a wordmark that drifted off the margin and short enough to
# stop above the kind label under it. Nothing but the AusMT wordmark may put ink here.
_CORNER_REGION = (0, 0, 400, 110)
# The colours the cards draw in. test_the_cards_draw_in_the_pages_own_tokens holds each to its token.
_COLOURS = _pages._CARD_COLOURS
# The inks of the block between the title and the address: the fact lines and the one under them.
_MUTED_INK = _COLOURS.muted
_PERIOD_INK = _COLOURS.text
_BLOCK_INKS = (_MUTED_INK, _PERIOD_INK)
# Every ink the left column sets. A pixel of any of them past the declared column edge is type that
# has crossed into the map panel, which is the failure the column rule exists to prevent.
_TEXT_INKS = (*_BLOCK_INKS, _COLOURS.heading)
# The four colours of the dotted Australia, which no card may carry.
_OLD_MARK_INKS = ((57, 83, 220), (148, 68, 206), (228, 70, 150), (255, 102, 85))


# A few stations of every type, and one of a type that is not among the four, spread over the
# continent for the hub cards.
_HUB_STATIONS = [(116.0 + 1.3 * i, -23.0 - 0.45 * (i % 9), ty) for i, ty in
                 enumerate(("LPMT", "BBMT", "AMT", "GDS", None) * 5)]


def _cards_module():
    sys.path.insert(0, str(REPO / "extract"))
    import _cards
    return _cards


def _address_rows(cardmod):
    """The address's OWN band: the line the emitter sets it on, down to the lockup's band."""
    return (cardmod._CARD_ADDRESS_Y, _LOCKUP_ROWS[0])


def _survey(tmp_path, slug, name, lat, extra="", region="South Australia"):
    pkg = tmp_path / "surveys" / slug
    edir = pkg / "transfer_functions" / "edi"
    edir.mkdir(parents=True)
    (pkg / "survey.yaml").write_text(
        f"name: {name}\nslug: {slug}\ncountry: Australia\nregion: {region}\n"
        f"organisation: Test Org\naccess: open\nlicense: CC-BY-4.0\n"
        f"abstract: A card fixture survey.\n{extra}", encoding="utf-8")
    for src in SAMPLE_EDIS:
        text = src.read_text(encoding="latin-1")
        # Move each member off its sibling so the members' dots land in different places and the
        # colour pin measures real separation rather than one pile of overlapping circles.
        text = re.sub(r"(?m)^(\s*LAT\s*=\s*)[-\d.:]+", rf"\g<1>{lat}", text)
        (edir / src.name).write_text(text, encoding="latin-1")
    return tmp_path / "surveys"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """One corpus of three surveys in two collections, built once with the cards on.

    TWO collections, because a card rule proven over one collection cannot be told apart from a
    special case for that collection's id. The second is a closed compilation rather than an open
    programme, so the corpus also carries a card for each of the two coverage forms a record can
    disclose.

    The two surveys carry the two text lengths the column rule has to hold, because a scan over
    cards that all fit anyway would stay green with the rule deleted. card-a is the corpus's worst
    case, shaped on the survey the rule was written for: a name that overflows the 476 px column at
    the top of the size ladder and still overflows it at the bottom, so the title has to step down
    to the smallest size AND wrap; and a region naming three states with a year range, which
    overflows the same column at 29 px, so the fact line has to wrap under it. card-b stays short
    enough that neither happens, so the scan also covers a card the rule leaves alone. card-c is the
    TALLEST block the corpus can make: a title that holds two lines above the ladder's last step and
    a geography line that wraps under it, so the block runs down to the clear space the address
    keeps and the sweep over that clear space measures a card that comes near it."""
    tmp = tmp_path_factory.mktemp("ogcards")
    coll = ("collection:\n  id: cardcoll\n  title: Card Collection\n  type: programme\n"
            "  status: active\n  start_year: 2013\n")
    coll_b = ("collection:\n  id: cardcoll-b\n  title: Card Compilation\n  type: compilation\n"
              "  status: completed\n  start_year: 1966\n")
    surveys = _survey(tmp, "card-a", "AusLAMP Musgraves APY Lands Deployment 2016", "-30.5",
                      coll + "dates: {start: 2016, end: 2018}\n",
                      region="South Australia / Western Australia / Northern Territory")
    _survey(tmp, "card-b", "Card B", "-24.5", coll)
    _survey(tmp, "card-c", "Hanekup Eastern Queensland 2003", "-22.5",
            coll_b + "dates: {start: 2003, end: 2003}\n",
            region="Queensland / Northern Territory")
    out = tmp / "out"
    rc = build_portal.main(["--surveys", str(surveys), "--out", str(out), "--bundle-edi",
                            "--no-validate", "--products", str(out / "products"),
                            "--sitemap-base", BASE])
    assert rc == 0, f"build rc={rc}"
    return out


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    """One card of each generated family, drawn straight through the emitters.

    The card's own left column is the same on every card by construction, so the properties of that
    column are held here rather than over a corpus: these two cards need Pillow and the shipped
    assets and nothing else, which is what lets the column be held on an interpreter that can draw a
    card but cannot run an ingest. The corpus is still scanned by the pins whose INPUT varies, the
    column-edge scan over real survey names among them.

    Each entry is (card, the family's declared column edge, the word the card must name itself with)."""
    cardmod = _cards_module()
    out = tmp_path_factory.mktemp("drawn")
    for name, kind, title in cardmod._HUB_CARDS:
        cardmod._og_hub_card(out / f"{name}.png", colours=_COLOURS, kind=kind, title=title,
                             lines=cardmod._HUB_CARD_LINES[name], stations=_HUB_STATIONS,
                             counts_line=f"27 {name}" if name == "collections"
                             else "27 surveys · 2,625 stations")
    pts = [(129.0 + 0.1 * i, -12.5 - 0.05 * i, "mt") for i in range(40)]
    cardmod._og_card(out / "survey.png", colours=_COLOURS, kind="SURVEY", title="Vulcan 2022",
                     subtitle="40 stations · BBMT", region_year="South Australia · 2022",
                     period_line="0.005 - 10,000 s", points=pts)
    assert cardmod._og_collection_card(
        out / "collection.png", colours=_COLOURS, kind="COLLECTION", title="AusLAMP",
        facts_line="14 surveys · 500 stations", taxonomy_line="PROGRAMME · ACTIVE",
        coverage_line="2013 - present",
        member_labels=["A", "B"],
        member_points={"A": [(133.0, -25.0), (134.0, -26.0)], "B": [(140.0, -30.0)]})
    return ((out / "survey.png", cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH, "SURVEY"),
            (out / "collection.png", cardmod._CARD_MARGIN + cardmod._COLL_CARD_TEXT_WIDTH,
             "COLLECTION"),
            (out / "surveys.png", cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH, "SURVEYS"),
            (out / "collections.png", cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH, "COLLECTIONS"))


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    """The home card over the hub cards' stations, drawn straight through its emitter."""
    card = tmp_path_factory.mktemp("home") / "home.png"
    _cards_module()._og_home_card(card, colours=_COLOURS, stations=_HUB_STATIONS)
    return card


def _hex_rgb(value):
    """'#RRGGBB' as the (r, g, b) a rendered pixel carries."""
    h = str(value).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _ink(path, region):
    """(card size, every non-ground pixel in `region` as (x, y, colour)).

    Read off the rendered file rather than computed from the drawing code, so a change that moves a
    band fails here even if the constants behind it still look right."""
    from PIL import Image
    with Image.open(path) as im:
        img = im.convert("RGB")
    px = img.load()
    x0, y0, x1, y1 = region
    return img.size, [(x, y, px[x, y])
                      for y in range(y0, min(y1, img.size[1]))
                      for x in range(x0, min(x1, img.size[0]))
                      if px[x, y] != _COLOURS.ground]


def _box(pts):
    return (min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts))


def _line_stamp(cardmod, text, font, ink, tracking=0):
    """(the glyphs `text` makes on the card's ground, their offset from the draw origin).

    A PNG holds no strings, so a pin that a card SETS a given line has to look for the glyphs that
    line makes. The stamp is drawn with the emitter's own face, ink and ground at an integer origin,
    which is how the card draws it, so a match is exact rather than approximate."""
    from PIL import Image, ImageDraw
    ref = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    rd = ImageDraw.Draw(ref)
    if tracking:
        cardmod._card_tracked(rd, (cardmod._CARD_MARGIN, 100), text, font, ink, tracking)
    else:
        rd.text((cardmod._CARD_MARGIN, 100), text, font=font, fill=ink)
    ground = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    from PIL import ImageChops
    bbox = ImageChops.difference(ref, ground).getbbox()
    assert bbox, f"the stamp for {text!r} carries no ink"
    return ref.crop(bbox), (bbox[0], bbox[1] - 100, bbox[2] - bbox[0], bbox[3] - bbox[1])


def _sets_line(card_img, stamp, offset, rows):
    """The y the card sets that line's glyphs on, or None. Scanned over `rows` because the line
    above it may have wrapped and pushed it down."""
    dx, dy, w, h = offset
    want = stamp.tobytes()
    for y in range(rows[0], rows[1]):
        if card_img.crop((dx, y + dy, dx + w, y + dy + h)).tobytes() == want:
            return y
    return None


def _line_h():
    """The address's own line height, from the face the cards actually set the address in."""
    cardmod = _cards_module()
    return sum(cardmod._card_address_font(cardmod._CARD_ADDRESS_SIZE).getmetrics())


def _assert_address_line(path, edge):
    """The address is a line of its own: in the heading colour, on the text margin, inside its declared line box,
    with no other ink sharing its band, and with the block above it stopping the clear space the
    column declares short of its first row.

    The clear space is measured from the block's OWN last ink row, scanned from the kind label
    down, because a block that stops one row above the address clears the band and still reads as
    one run of type with the signature inside it."""
    cardmod = _cards_module()
    band = _address_rows(cardmod)
    size, ink = _ink(path, (0, band[0], edge, band[1]))
    assert size == (1200, 630), f"{path}: a link-preview card is 1200x630, got {size}"
    assert ink, f"{path}: no address ink in the address band"
    assert any(c == _COLOURS.heading for _x, _y, c in ink), \
        f"{path}: the address is set in the heading colour {_COLOURS.heading}, none of it is there"
    box = _box(ink)
    # The first glyph's own left side bearing is the only slack: the line starts on the margin.
    assert cardmod._CARD_MARGIN <= box[0] <= cardmod._CARD_MARGIN + 2, \
        f"{path}: the address starts on the text margin, its ink starts at x={box[0]}"
    _size, above = _ink(path, (0, cardmod._CARD_KIND_Y, edge, band[0]))
    block = [y for _x, y, colour in above if colour in _TEXT_INKS]
    assert block, f"{path}: the card's left column sets no type above the address"
    assert box[1] - max(block) >= cardmod._CARD_BLOCK_CLEAR, (
        f"{path}: the block's last ink row {max(block)} leaves {box[1] - max(block)} px above the "
        f"address's first at {box[1]}; the column declares {cardmod._CARD_BLOCK_CLEAR}")
    assert box[3] <= cardmod._CARD_ADDRESS_Y + _line_h(), (
        f"{path}: the address must sit inside its {_line_h()} px line from "
        f"{cardmod._CARD_ADDRESS_Y}, its ink reaches y={box[3]}")
    assert not [p for p in ink if p[2] in _BLOCK_INKS], \
        f"{path}: the block above must not reach into the address band"


def _lockup_slot(cardmod):
    """The AuScope lockup's declared box, rebuilt from the shipped asset's own aspect."""
    from PIL import Image
    with Image.open(cardmod._CARD_LOCKUP) as im:
        w = round(cardmod._CARD_LOCKUP_SIZE * im.width / im.height)
    top = cardmod._CARD_SIZE[1] - cardmod._CARD_LOCKUP_BASE - cardmod._CARD_LOCKUP_SIZE
    return (cardmod._CARD_MARGIN, top, cardmod._CARD_MARGIN + w - 1,
            top + cardmod._CARD_LOCKUP_SIZE - 1)


def _assert_auscope_lockup(path, edge):
    """The lockup is the shipped artwork in its own colours, in its declared bottom-left box, and
    nowhere else in the column.

    Its light blue is on no other mark of the column, so a second logo shows as that colour above
    the box."""
    cardmod = _cards_module()
    from PIL import Image
    assert (cardmod._CARD_LOCKUP_SIZE, cardmod._CARD_LOCKUP_BASE) == (46, 44), (
        "the lockup is 46 px high and 44 px clear of the card's edge, got "
        f"{(cardmod._CARD_LOCKUP_SIZE, cardmod._CARD_LOCKUP_BASE)}")
    _size, ink = _ink(path, (0, _LOCKUP_ROWS[0], edge, _LOCKUP_ROWS[1]))
    assert ink, f"{path}: no AuScope lockup ink in its declared band"
    slot = _lockup_slot(cardmod)
    box = _box(ink)
    assert box[0] == slot[0] and box[1] >= slot[1] and box[2] <= slot[2] and box[3] <= slot[3], \
        f"{path}: the lockup's ink {box} must fill its declared slot {slot}"
    size = (slot[2] - slot[0] + 1, slot[3] - slot[1] + 1)
    with Image.open(cardmod._CARD_LOCKUP) as im:
        art = im.convert("RGBA").resize(size, Image.LANCZOS)
    want = Image.new("RGB", size, _COLOURS.ground)
    want.paste(art, (0, 0), art)
    with Image.open(path) as im:
        got = im.convert("RGB").crop((slot[0], slot[1], slot[2] + 1, slot[3] + 1))
    assert got.tobytes() == want.tobytes(), \
        f"{path}: the lockup's box holds something other than the shipped artwork"
    _size, above = _ink(path, (0, 0, edge, slot[1]))
    assert any(c == _LOCKUP_LIGHT for _x, _y, c in ink), \
        f"{path}: the scan for a second logo is vacuous unless the first carries {_LOCKUP_LIGHT}"
    assert not [p for p in above if p[2] == _LOCKUP_LIGHT], \
        f"{path}: the AuScope logo is on the card a second time"
    bleed = [p for p in ink if p[0] < cardmod._CARD_MARGIN]
    assert not bleed, \
        f"{path}: the lockup starts on the text margin, found ink at {bleed[:3]}"


def test_the_address_is_set_in_the_pinned_bold_face_at_the_declared_size():
    """The signature row's face and size, held as the numbers they are.

    The address is the one string every card family carries, and the cards read its face from a pinned
    copy beside the emitter, so the families share one row rather than agreeing on the spelling.

    FAILS IF the address falls back to the library's face, or the size drifts."""
    cardmod = _cards_module()
    assert cardmod._CARD_ADDRESS_SIZE == 34, \
        f"the address is set at 34 px, got {cardmod._CARD_ADDRESS_SIZE}"
    assert cardmod._CARD_ADDRESS_FACE.name == "_inter_bold.ttf", \
        f"the address face is the pinned Inter Bold beside the emitter, got {cardmod._CARD_ADDRESS_FACE}"
    font = cardmod._card_address_font(cardmod._CARD_ADDRESS_SIZE)
    assert Path(font.path) == cardmod._CARD_ADDRESS_FACE, \
        f"the face must be loaded from {cardmod._CARD_ADDRESS_FACE}, got {font.path}"
    assert sum(font.getmetrics()) == 42, \
        f"the line stands on this face's 42 px line, got {sum(font.getmetrics())}"


def test_the_engine_carries_the_auscope_lockup_the_portal_serves():
    """The engine image ships no portal tree, so the cards draw the AuScope lockup from a copy
    beside the emitter. The pin compares PICTURES: the portal file is cropped the same way here and
    the two RGBA arrays must agree. A byte pin on a re-encoded crop compares one Pillow build's
    encoder against another's rather than comparing the artwork.

    FAILS IF the shipped crop stops being the AuScope half of the lockup the portal serves, or if an
    asset no card draws still ships beside the emitter."""
    cardmod = _cards_module()
    engine_copy = REPO / "extract" / "_auscope_lockup.png"
    portal_copy = REPO.parent / "portal" / "vendor" / "auscope-ncris-colour.png"
    assert engine_copy.is_file(), "the emitter must ship the lockup it draws"
    assert sorted(p.name for p in (REPO / "extract").glob("*.png")) == [engine_copy.name], \
        "an asset no card draws must not ship beside the emitter"
    if not portal_copy.is_file():
        pytest.skip("engine image build: portal tree not shipped "
                    "(designed topology; the vendored lockup is pinned from the checkout workflows)")
    from PIL import Image
    with Image.open(portal_copy) as src:
        full = src.convert("RGBA")
    assert full.size == (1919, 325), \
        f"the portal lockup moved off the size the crop was measured on, now {full.size}"
    cut = full.crop((0, 0, cardmod._AUSCOPE_CROP_X, full.height))
    want = cut.crop(cut.getbbox())
    with Image.open(engine_copy) as im:
        got = im.convert("RGBA")
    assert got.size == want.size, \
        f"the shipped crop is {got.size}, the portal file's own crop is {want.size}"
    assert got.tobytes() == want.tobytes(), \
        "the shipped lockup must be the AuScope crop of the portal's lockup, pixel for pixel"


def test_the_bundled_face_is_the_one_its_provenance_note_records():
    """The face, the licence text and the note ship beside the emitter, and the note's table describes
    the bytes beside it. FAILS IF the face or the licence is swapped without a new record, the record
    is edited without a new file, or one of the three goes missing.

    The licence text is held because it is not documentation. Inter is Open Font Licence, and a copy
    of the face shipped without its licence is a licence breach rather than an untidy tree."""
    here = REPO / "extract"
    face, licence = here / "_inter_bold.ttf", here / "_inter_bold_OFL.txt"
    note = (here / "_inter_bold_PROVENANCE.md").read_text(encoding="utf-8")

    def recorded(label):
        row = re.search(rf"^\|\s*{label}\s*\|\s*(.*?)\s*\|$", note, flags=re.M)
        assert row, f"the provenance table must carry a {label!r} row"
        return row.group(1)

    assert "https://github.com/rsms/inter" in recorded("Project")
    assert face.name in recorded("Bundled file")
    assert licence.name in recorded("Licence file")
    assert f"`{hashlib.sha256(face.read_bytes()).hexdigest()}`" in recorded("Bundled sha256")
    assert f"`{hashlib.sha256(licence.read_bytes()).hexdigest()}`" in recorded("Licence file")
    assert recorded("Bundled size") == f"{face.stat().st_size:,} bytes"
    assert "SIL Open Font License, Version 1.1" in licence.read_text(encoding="utf-8")


def test_every_card_names_the_kind_of_thing_it_previews(drawn):
    """The card says what the reader has landed on before the title does: a tracked cap label
    between the wordmark and the title, in the muted ink.

    The label is read as GLYPHS, drawn here with the emitter's own tracked setter, so a card that
    labelled a collection SURVEY fails. The pin is checked to discriminate on the same line: no two
    of the four words make the same stamp, and an entity card must not answer for the plural its hub
    carries. The band between the wordmark and the label is held empty, so a label that drifted up
    into the wordmark's clear space fails here rather than looking tidy."""
    cardmod = _cards_module()
    from PIL import Image
    font = cardmod._card_address_font(cardmod._CARD_KIND_SIZE)
    stamps = {word: _line_stamp(cardmod, word, font, _MUTED_INK,
                                cardmod._CARD_KIND_TRACKING)
              for word in ("SURVEY", "COLLECTION", "SURVEYS", "COLLECTIONS")}
    made = {word: stamp.tobytes() for word, (stamp, _o) in stamps.items()}
    assert len(set(made.values())) == len(made), \
        "the label pin is vacuous unless the four words make different glyphs"
    for card, _edge, word in drawn:
        stamp, offset = stamps[word]
        with Image.open(card) as im:
            img = im.convert("RGB")
        at = _sets_line(img, stamp, offset, (cardmod._CARD_KIND_Y, cardmod._CARD_KIND_Y + 1))
        assert at == cardmod._CARD_KIND_Y, \
            f"{card.name}: the label {word} must be set on the card's own label line"
        # An entity card must not answer for the plural its hub carries. Only this direction can be
        # held: the singular's glyphs are the plural's own first letters, so a hub card sets them
        # too, while a card labelled SURVEY sets nothing that reads as SURVEYS.
        for other in (w for w in stamps if w.startswith(word) and w != word):
            ostamp, ooffset = stamps[other]
            assert _sets_line(img, ostamp, ooffset,
                              (cardmod._CARD_KIND_Y, cardmod._CARD_KIND_Y + 1)) is None, \
                f"{card.name}: a card labelled {word} must not read as {other}"
        _size, quiet = _ink(card, (0, cardmod._CARD_WORDMARK_Y + cardmod._CARD_WORDMARK_BAND + 1,
                                   400, cardmod._CARD_KIND_Y))
        assert not quiet, \
            f"{card.name}: the wordmark's clear space carries ink at {quiet[:3]}"


def _survey_cards(built):
    """The per-survey cards the build wrote.

    The flat og tree also holds the two HUB cards and the HOME card, which share the directory
    without being a survey each, so they are named out of this by the emitter's own list."""
    reserved = {f"{name}.png" for name in _cards_module()._RESERVED_CARDS}
    return sorted(p for p in (built / "pages" / "og").glob("*.png") if p.name not in reserved)


def test_the_survey_cards_identity_line_counts_stations_and_names_the_type(built):
    """Level 2 of the block is a count of stations and the instrument type, joined by an
    interpunct, which is the form a reader can scan at preview size.

    Held on the glyphs the card sets rather than on the string the emitter passed, and the count
    comes from the fixture corpus's own EDI files rather than from a number written here."""
    cardmod = _cards_module()
    from PIL import Image
    stamp, offset = _line_stamp(cardmod, f"{len(SAMPLE_EDIS)} stations", cardmod._card_font(29),
                                _MUTED_INK)
    old_stamp, old_offset = _line_stamp(cardmod, f"{len(SAMPLE_EDIS)}-station",
                                        cardmod._card_font(29), _MUTED_INK)
    assert stamp.tobytes() != old_stamp.tobytes(), \
        "the pin is vacuous unless the two forms make different glyphs"
    cards = _survey_cards(built)
    assert cards, "the build must render a card per survey"
    for card in cards:
        with Image.open(card) as im:
            img = im.convert("RGB")
        rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
        assert _sets_line(img, stamp, offset, rows) is not None, \
            f"{card.name}: the identity line must count stations"
        assert _sets_line(img, old_stamp, old_offset, rows) is None, \
            f"{card.name}: the identity line must not compound the count into the type"


def test_no_card_sets_the_extent_line(built):
    """The card lost its extent line: a footprint's kilometres are a number the survey PAGE carries,
    and on a card they crowd out the period band a reader can actually use.

    FAILS IF any card sets that line again, and the scan is checked to have teeth on the same line
    against a card drawn with it."""
    cardmod = _cards_module()
    import inspect
    assert "dims_line" not in inspect.signature(cardmod._og_card).parameters, \
        "the card takes no extent line any more"
    from PIL import Image, ImageDraw
    stamp, offset = _line_stamp(cardmod, "about", cardmod._card_font(26), _PERIOD_INK)
    rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
    for card in sorted((built / "pages" / "og").rglob("*.png")):
        with Image.open(card) as im:
            img = im.convert("RGB")
        assert _sets_line(img, stamp, offset, rows) is None, \
            f"{card.name}: the extent line is set on this card"
    bad = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    ImageDraw.Draw(bad).text((cardmod._CARD_MARGIN, 300), "about 118 x 22 km",
                             font=cardmod._card_font(26), fill=_PERIOD_INK)
    assert _sets_line(bad, stamp, offset, rows) == 300, \
        "the extent scan is vacuous unless a card that sets that line fails it"


def test_a_disclosed_value_is_never_dropped_to_make_room(tmp_path):
    """A value the card was handed is a value the reader gets, whatever room the block has left.

    The strings are a corpus survey's own: a title that holds two lines, a geography line that wraps
    and a period band whose page discloses it. Every line is read as GLYPHS off the rendered card in
    the ink and at the size the card sets it, so a block that made room by discarding its last row,
    or by stopping a wrapped value after its first line, fails here. The type sizes are the
    declared ones, because the column closes its leading before it steps its type down.

    The same card drawn without the period band must set none, so the pin cannot be answered by a
    card that sets every line whether or not it was given one."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    strings = dict(title="Hanekup Eastern Queensland 2003", subtitle="33 stations · GDS",
                   region_year="Queensland, Northern Territory · 2003")
    pts = [(140.0 + 0.2 * i, -22.0 - 0.1 * i, "mt") for i in range(33)]
    card, bare = tmp_path / "disclosed.png", tmp_path / "undisclosed.png"
    cardmod._og_card(card, colours=_COLOURS, kind="SURVEY", period_line="16 - 1,024 s", points=pts, **strings)
    cardmod._og_card(bare, colours=_COLOURS, kind="SURVEY", period_line="", points=pts, **strings)
    with Image.open(card) as im:
        img = im.convert("RGB")
    with Image.open(bare) as im:
        without = im.convert("RGB")
    rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
    wrapped, whole = cardmod._card_lines(d, strings["region_year"], cardmod._card_font(29),
                                         cardmod._CARD_TEXT_WIDTH, 2)
    assert whole and len(wrapped) == 2, \
        f"the pin is vacuous unless its geography line wraps, got {wrapped}"
    for line in wrapped:
        stamp, offset = _line_stamp(cardmod, line, cardmod._card_font(29), _MUTED_INK)
        assert _sets_line(img, stamp, offset, rows) is not None, \
            f"the card must set {line!r}: a wrapped value arrives whole or not at all"
    stamp, offset = _line_stamp(cardmod, "16 - 1,024 s", cardmod._card_font(26), _PERIOD_INK)
    assert _sets_line(img, stamp, offset, rows) is not None, \
        "the card must set the period band this survey disclosed"
    assert _sets_line(without, stamp, offset, rows) is None, \
        "a card handed no period band must set none"
    # Every line above arrived at its declared size, so the room came out of the leading; the title
    # is the step the ladder preferred, so it did not come out of the title either.
    block = ((strings["subtitle"], 29, _MUTED_INK, 42),
             (strings["region_year"], 29, _MUTED_INK, 42), ("16 - 1,024 s", 26, _PERIOD_INK, 40))
    chosen = cardmod._card_left_column(d, strings["title"], block, cardmod._CARD_TEXT_WIDTH, 2)
    assert chosen[:2] == cardmod._card_title_block(d, strings["title"], cardmod._CARD_TEXT_WIDTH, 2), \
        "the column closes its leading before it steps the title down"


def test_the_title_takes_the_step_before_the_block_gives_up_its_declared_type():
    """The title has a ladder and the block's sizes are declared, so when the column cannot hold
    both, the step comes out of the TITLE and every fact line still arrives at its declared size.

    The case is a title that holds at the step the ladder prefers over a block that overflows under
    it: the whole column then fits one step further down the title's ladder, at the block's own
    sizes. FAILS IF the walk offers the block its type ladder under a title step it has not taken
    yet, which sets the science below the smallest size the card declares while the title keeps a
    size it was never promised."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = (("56 stations · BBMT", 29, _MUTED_INK, 42),
            ("South Australia · 2016 - 2018", 29, _MUTED_INK, 42),
            ("0.000122 - 117,029 s across broadband bands", 26, _PERIOD_INK, 40))
    title = "Vulcan Deep Crustal Survey"
    preferred = cardmod._card_title_block(d, title, cardmod._CARD_TEXT_WIDTH, 2)
    assert preferred[0] > cardmod._CARD_TITLE_SIZES[-1], \
        f"the pin is vacuous unless the title starts above the ladder's last step, got {preferred}"
    tight = min(lead for type_scale, lead in cardmod._CARD_BLOCK_FITS if type_scale == 1.0)
    y = cardmod._CARD_TITLE_Y + len(preferred[1]) * round(preferred[0] * 1.18) + 8
    _under, last = cardmod._card_lay_block(d, y, cardmod._CARD_BLOCK_FLOOR, rows,
                                           cardmod._CARD_TEXT_WIDTH, 1.0, tight)
    assert last > cardmod._card_block_ceiling(), (
        "the pin is vacuous unless the block overflows at its declared sizes under the title step "
        f"the ladder prefers; its last ink row {last} already clears {cardmod._card_block_ceiling()}")

    tsize, tlines, placed = cardmod._card_left_column(d, title, rows, cardmod._CARD_TEXT_WIDTH, 2)
    assert tsize < preferred[0], (
        f"the title must take the step: it stayed at {preferred[0]} px while the block under it "
        "had to give up its declared type")
    assert " ".join(tlines) == title, f"the title must still arrive whole, got {tlines}"
    declared = {size for _text, size, _ink_, _step in rows}
    set_at = sorted({font.size for _y, _line, font, _i in placed})
    assert set(set_at) <= declared, \
        f"every fact line is set at its declared size, one of {sorted(declared)}; got {set_at}"


def test_the_column_has_a_fit_for_the_most_a_card_can_carry():
    """The column's walk has to have an answer at the bottom of both its ladders, or the rule that
    no disclosed value is dropped cannot be kept: three fact rows that each wrap to two lines, under
    a title long enough to take the ladder's own last resort.

    All six lines are placed, and the last of their INK clears the address's own first row by the
    clear space the column declares. Measured on the glyphs the face sets rather than on the nominal
    point sizes, because a descender reaches below the size and a fit chosen on the arithmetic alone
    would print into the address."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = (("3,236 stations · Broadband and long-period magnetotelluric", 29, _MUTED_INK, 42),
            ("Queensland, Northern Territory and South Australia · 2016 - 2018", 29,
             _MUTED_INK, 42),
            ("0.000122 - 117,029 s across broadband and long-period bands", 26, _PERIOD_INK, 40))
    for text, size, _ink_, _step in rows:
        lines, whole = cardmod._card_lines(d, text, cardmod._card_font(size),
                                           cardmod._CARD_TEXT_WIDTH, 2)
        assert whole and len(lines) == 2, \
            f"the pin is vacuous unless {text!r} wraps to two whole lines, got {lines}"
    title = "Hanekup Eastern Queensland 2003"
    preferred = cardmod._card_title_block(d, title, cardmod._CARD_TEXT_WIDTH, 2)
    assert len(preferred[1]) == 2 and preferred[0] > cardmod._CARD_TITLE_SIZES[-1], \
        f"the pin is vacuous unless the title starts above the ladder's last step, got {preferred}"
    tsize, tlines, placed = cardmod._card_left_column(d, title, rows, cardmod._CARD_TEXT_WIDTH, 2)
    assert tsize in cardmod._CARD_TITLE_SIZES and len(tlines) <= 2, \
        f"the title must land on the ladder inside its two lines, got {tsize} on {len(tlines)}"
    assert tsize < preferred[0], (
        "the title has to step down when the block under it has no room left at any notch; it "
        f"stayed at {tsize}")
    assert " ".join(tlines) == title, f"the title must still arrive whole, got {tlines}"
    assert len(placed) == 6, \
        f"every line of every disclosed row must be placed, got {len(placed)} of 6"
    last = max(y + d.textbbox((0, 0), line, font=font)[3] for y, line, font, _i in placed)
    assert last <= cardmod._card_block_ceiling(), (
        f"the block's last ink row {last} must clear the column's ceiling "
        f"{cardmod._card_block_ceiling()}")
    address_top = d.textbbox((0, cardmod._CARD_ADDRESS_Y), cardmod._CARD_ADDRESS,
                             font=cardmod._card_address_font(cardmod._CARD_ADDRESS_SIZE))[1]
    assert cardmod._card_block_ceiling() + cardmod._CARD_BLOCK_CLEAR <= address_top, (
        f"the ceiling must keep {cardmod._CARD_BLOCK_CLEAR} px above the address's first ink row "
        f"{address_top}")


def test_the_block_rebalances_when_the_survey_discloses_no_years_and_no_periods(tmp_path):
    """Absent means absent: a survey with no years and no period band renders a SHORTER block rather
    than one with holes in it. Measured on the two cards' own ink, so a blank line reserved for an
    undisclosed value fails here."""
    cardmod = _cards_module()
    pts = [(133.0, -25.0, "mt"), (140.0, -30.0, "mt")]
    full = tmp_path / "full.png"
    bare = tmp_path / "bare.png"
    cardmod._og_card(full, colours=_COLOURS, kind="SURVEY", title="Vulcan", subtitle="2 stations · BBMT",
                     region_year="South Australia · 2016 - 2018", period_line="0.005 - 6310 s",
                     points=pts)
    cardmod._og_card(bare, colours=_COLOURS, kind="SURVEY", title="Vulcan", subtitle="2 stations · BBMT",
                     region_year="", period_line="", points=pts)
    band = (0, cardmod._CARD_TITLE_Y, cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH,
            cardmod._CARD_ADDRESS_Y)
    _s, full_ink = _ink(full, band)
    _s, bare_ink = _ink(bare, band)
    assert _box(bare_ink)[3] < _box(full_ink)[3], \
        "a survey that discloses less must render a shorter block"
    rows = sorted({y for _x, y, _c in bare_ink})
    runs = [r for r in range(1, len(rows)) if rows[r] - rows[r - 1] > 1]
    assert len(runs) == 1, (
        "the shorter block is the title and one fact line with nothing between them, "
        f"found {len(runs) + 1} bands of ink")


def test_the_block_never_reaches_into_the_address_or_the_lockup(drawn, tmp_path):
    """The two lines that close the column keep their own bands whatever the block above them does.

    FAILS IF a long title plus a wrapped fact line pushes the block down over the address or the
    lockup; the check has teeth on the same line against a card whose block is drawn past the
    ceiling."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    for card, edge, _word in drawn:
        slot = _lockup_slot(cardmod)
        for rows in (_address_rows(cardmod), _LOCKUP_ROWS):
            _size, ink = _ink(card, (0, rows[0], edge, rows[1]))
            # The lockup's blended edges can land on any ink, so its own slot is left out.
            crossed = [p for p in ink if p[2] in _BLOCK_INKS
                       and not (slot[0] <= p[0] <= slot[2] and slot[1] <= p[1] <= slot[3])]
            assert not crossed, \
                f"{card.name}: block ink in the band at {rows}, at {crossed[:3]}"
    bad = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    ImageDraw.Draw(bad).text((cardmod._CARD_MARGIN, _address_rows(cardmod)[0] + 4), "0.005 - 6310 s",
                             font=cardmod._card_font(26), fill=_PERIOD_INK)
    bad.save(tmp_path / "crossed.png", "PNG")
    _size, ink = _ink(tmp_path / "crossed.png",
                      (0, _address_rows(cardmod)[0], 536, _address_rows(cardmod)[1]))
    assert [p for p in ink if p[2] in _BLOCK_INKS], \
        "the band scan is vacuous unless a block drawn into it fails"


def test_the_cards_draw_in_the_pages_own_tokens():
    """Each colour a card draws in is the one the page stylesheet declares for that use, read out of
    the :root block here by a reader of this file's own.

    FAILS IF a card colour stops following its token, or a use moves to another token."""
    block = _pages._CSS[_pages._CSS.index(":root{"):]
    declared = {name.strip(): value.strip() for name, _, value in
                (part.partition(":") for part in block[len(":root{"):block.index("}")].split(";"))}
    uses = {"ground": "--bg", "text": "--text", "muted": "--muted", "heading": "--heading",
            "line": "--map-line", "sea": "--map-bg", "land": "--coast-fill",
            "coast": "--coast-line", "dot_edge": "--dot-edge", "inset": "--map-panel"}
    assert vars(_COLOURS) == {use: _hex_rgb(declared[token]) for use, token in uses.items()}


@pytest.mark.parametrize("token", ["--bg", "--coast-line"])
def test_a_token_the_cards_need_and_the_page_lacks_stops_the_import(token):
    """FAILS IF a renamed or deleted token falls back to a colour of the card's own."""
    source = Path(_pages.__file__).read_text(encoding="utf-8")
    declared = re.search(rf"(?<=[\s;]){token}:[^;]+;", source).group(0)
    with pytest.raises(KeyError, match=token):
        exec(compile(source.replace(declared, "", 1), "pages", "exec"), {"__name__": "pages"})


def test_the_generated_cards_stand_on_the_pages_ground(built):
    """One ground across the card families, and it is the ground of the page each card previews."""
    from PIL import Image
    cards = sorted((built / "pages" / "og").rglob("*.png"))
    assert cards, "the build must render cards"
    for card in cards:
        with Image.open(card) as im:
            px = im.convert("RGB").load()
        for probe in ((0, 0), (1199, 0), (3, 315)):
            assert px[probe] == _COLOURS.ground, \
                f"{card.name}: the field at {probe} is {px[probe]}, not {_COLOURS.ground}"


def test_no_card_carries_a_colour_of_the_dotted_australia(drawn, home):
    from PIL import Image
    for card in (*(entry[0] for entry in drawn), home):
        with Image.open(card) as im:
            size = im.size
        found = _count(card, (0, 0, *size), _OLD_MARK_INKS)
        assert not any(found.values()), f"{card.name}: {found}"


def test_every_card_opens_with_the_site_name_as_type_alone(drawn):
    """AusMT stands on the text margin with no mark beside it: "Aus" in Inter Bold and "MT" in the
    library's regular face, both in the heading colour, both on one baseline.

    The corner is compared pixel for pixel with the two parts set here, so a mark, a shifted part or
    another ink all fail."""
    cardmod = _cards_module()
    assert "".join(cardmod._CARD_WORDMARK) == _pages._SITE_NAME
    assert cardmod._CARD_WORDMARK == ("Aus", "MT")
    from PIL import Image, ImageDraw
    want = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    d = ImageDraw.Draw(want)
    bold, regular = cardmod._card_address_font(40), cardmod._card_font(40)
    left, top, _right, bottom = d.textbbox((0, 0), "Aus", font=bold)
    y = 44 + round((52 - (bottom - top)) / 2) - top
    d.text((60, y), "Aus", font=bold, fill=_COLOURS.heading)
    base = y + top - d.textbbox((0, 0), "MT", font=regular)[1]
    d.text((60 + d.textlength("Aus", font=bold), base), "MT", font=regular, fill=_COLOURS.heading)
    for card, _edge, _word in drawn:
        with Image.open(card) as im:
            got = im.convert("RGB").crop(_CORNER_REGION)
        assert got.tobytes() == want.crop(_CORNER_REGION).tobytes(), \
            f"{card.name}: the corner holds something other than the wordmark alone"


def test_every_card_family_signs_itself_with_the_address_and_the_auscope_lockup(drawn):
    for card, edge, _word in drawn:
        _assert_address_line(card, edge)
        _assert_auscope_lockup(card, edge)


def _card_edge(cardmod, card):
    """The declared column edge of the family the card at this path belongs to."""
    width = (cardmod._COLL_CARD_TEXT_WIDTH if card.parent.name == "collections"
             else cardmod._HOME_CARD_TEXT_WIDTH if card.name == "home.png"
             else cardmod._CARD_TEXT_WIDTH)
    return cardmod._CARD_MARGIN + width


def test_every_card_the_build_writes_signs_itself_and_leaves_the_address_its_line(built):
    """The same two properties, over the cards the EMITTER wrote rather than over cards this file
    drew for itself.

    The pair above needs Pillow and the shipped assets and nothing else, which is what lets the
    column be held on an interpreter that cannot run an ingest; but their blocks are short by
    construction, and it is a real survey name over a wrapped geography line that pushes a block
    down towards the lines that close the column. Both are scanned, so neither can answer for the
    other.

    The clear space between the block's last ink and the address's first is measured too, because a
    block that stops one row above the address clears the band and still reads as one run of type
    with the signature under it."""
    cardmod = _cards_module()
    from PIL import Image
    cards = sorted((built / "pages" / "og").rglob("*.png"))
    assert cards, "the build must render cards"
    address_top = _address_rows(cardmod)[0]
    for card in cards:
        edge = _card_edge(cardmod, card)
        _assert_address_line(card, edge)
        _assert_auscope_lockup(card, edge)
        with Image.open(card) as im:
            px = im.convert("RGB").load()
        block = [y for y in range(cardmod._CARD_KIND_Y, address_top)
                 for x in range(edge)
                 if px[x, y] in _TEXT_INKS]
        assert block, f"{card.name}: the card's left column carries no block ink at all"
        ink = [(x, y) for y in range(address_top, _LOCKUP_ROWS[0])
               for x in range(edge) if px[x, y] != _COLOURS.ground]
        gap = min(y for _x, y in ink) - max(block)
        assert gap >= cardmod._CARD_BLOCK_CLEAR, (
            f"{card.name}: the block's last ink row {max(block)} leaves {gap} px above the "
            f"address's first at {min(y for _x, y in ink)}; the column declares "
            f"{cardmod._CARD_BLOCK_CLEAR}")


# The survey card's map frame, its last row and column included.
_FRAME = (624, 54, 1166, 576)
# The colour of a station whose data type is not one of the four, as the footprints below have it, so
# a scan can count the stations a card plotted.
_DOT_INK = (79, 195, 217)
# Three footprints the viewport rule has to hold at once: an east-west traverse, its north-south
# mirror, and a compact block. A rule that only centres square footprints passes on the third alone.
_FOOTPRINTS = {
    "wide": [(129.0 + 0.25 * i, -12.5 - 0.04 * i, "mt") for i in range(24)],
    "traverse": [(138.0 + 0.04 * i, -20.0 - 0.25 * i, "mt") for i in range(24)],
    "compact": [(133.0 + 0.05 * i, -25.0 - 0.05 * j, "mt")
                for i in range(5) for j in range(5)],
}


def _km_per_degree(lat):
    """Kilometres in one degree of longitude and of latitude, from the WGS84 radii of curvature."""
    a, e2 = 6378.137, 0.00669437999014
    w = 1 - e2 * math.sin(math.radians(lat)) ** 2
    return (math.radians(1) * a / math.sqrt(w) * math.cos(math.radians(lat)),
            math.radians(1) * a * (1 - e2) / w ** 1.5)


def _survey_card(cardmod, path, points):
    """One survey card over `points`, everything else held constant."""
    cardmod._og_card(path, colours=_COLOURS, kind="SURVEY", title="Panel", subtitle=f"{len(points)} stations · BBMT",
                     region_year="South Australia · 2022", period_line="0.005 - 10,000 s",
                     points=points)
    return path


def _drawn_box(path, inks, over):
    """The bbox of any of `inks` inside `over` on a rendered card."""
    from PIL import Image
    with Image.open(path) as im:
        px = im.convert("RGB").load()
    pts = [(x, y) for y in range(over[1], over[3]) for x in range(over[0], over[2])
           if px[x, y] in inks]
    assert pts, f"{path}: none of {inks} is on the card"
    return _box(pts)


def _blob_count(path, colour):
    """How many separate runs of exactly `colour` a rendered card carries.

    A count of PIXELS cannot answer whether a card plotted every station it was given; a count of
    connected marks can, as long as the caller keeps the marks apart."""
    from PIL import Image
    with Image.open(path) as im:
        px = im.convert("RGB").load()
    w, h = im.size
    seen, blobs = set(), 0
    for y0 in range(h):
        for x0 in range(w):
            if px[x0, y0] != colour or (x0, y0) in seen:
                continue
            blobs += 1
            stack = [(x0, y0)]
            seen.add((x0, y0))
            while stack:
                x, y = stack.pop()
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if (0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen
                            and px[nx, ny] == colour):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
    return blobs


def _fit_box(cardmod):
    """The box the footprint is fitted into: the panel less the padding it keeps on every side."""
    px0, py0, px1, py1 = cardmod._CARD_PANEL
    dx, dy = cardmod._CARD_PANEL_PAD * (px1 - px0), cardmod._CARD_PANEL_PAD * (py1 - py0)
    return (px0 + dx, py0 + dy, px1 - dx, py1 - dy)


def test_every_survey_card_draws_the_one_declared_footprint_panel(tmp_path):
    """The footprint panel is a FIXED box: the same frame on every survey card, whatever shape the
    survey it previews is.

    A panel that follows its data is a card whose composition changes per survey, and on an
    east-west traverse it collapses to a strip against the top of the card with the rest of the
    frame empty. Both the declared box and the frame the emitter actually drew are held, so a pair
    of constants cannot be changed in step to move the panel while every derived number agrees.

    FAILS IF the panel is fitted to the data instead of the data being fitted to the panel."""
    cardmod = _cards_module()
    px0, py0, px1, py1 = cardmod._CARD_PANEL
    inset = cardmod._CARD_PANEL_INSET
    frame = (px0 - inset, py0 - inset, px1 + inset, py1 + inset)
    assert frame == _FRAME, f"the panel frame's declared box moved, now {frame}"
    edge = cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH
    for name, pts in sorted(_FOOTPRINTS.items()):
        card = _survey_card(cardmod, tmp_path / f"{name}.png", pts)
        drawn = _drawn_box(card, (_COLOURS.line,), (edge, 0, cardmod._CARD_SIZE[0], cardmod._CARD_SIZE[1]))
        assert drawn == frame, f"{name}: the drawn panel {drawn} must be the declared panel {frame}"


def test_the_footprint_is_aspect_fitted_and_centred_inside_its_padding(tmp_path):
    """The station extent is fitted into the panel at ONE scale, padded on every side and centred
    on both axes.

    Four properties over the same three shapes. The fit is never distorted: the drawn spans are the
    kilometre spans at a single scale, so a traverse arrives as a traverse. It is padded: nothing
    reaches into the band the panel keeps clear, which is what stops an edge station from sitting on
    the frame. It is centred: the footprint's own centre is the panel's centre. And it is MAXIMAL:
    one axis fills the padded box, so a rule that centred a footprint by shrinking it to a dot
    cannot pass. The last one is measured on the pixels as well, so the emitter and the fit it
    declares cannot drift apart.

    FAILS IF the fit anchors a corner, or pads one axis only, or scales the axes separately."""
    cardmod = _cards_module()
    assert 0.08 <= cardmod._CARD_PANEL_PAD <= 0.15, (
        f"the panel keeps between 8 and 15 percent of itself clear, it declares "
        f"{cardmod._CARD_PANEL_PAD}")
    px0, py0, px1, py1 = cardmod._CARD_PANEL
    fx0, fy0, fx1, fy1 = _fit_box(cardmod)
    for name, pts in sorted(_FOOTPRINTS.items()):
        proj, _locate = cardmod._card_footprint_fit(pts)
        plotted = [proj(lon, lat) for lon, lat, _t in pts]
        box = _box(plotted)
        assert box[0] >= fx0 - 0.5 and box[1] >= fy0 - 0.5, \
            f"{name}: the footprint {box} reaches into the panel's padding {(fx0, fy0, fx1, fy1)}"
        assert box[2] <= fx1 + 0.5 and box[3] <= fy1 + 0.5, \
            f"{name}: the footprint {box} reaches into the panel's padding {(fx0, fy0, fx1, fy1)}"
        assert abs((box[0] + box[2]) / 2 - (px0 + px1) / 2) < 0.5, \
            f"{name}: the footprint is not centred across the panel, its box is {box}"
        assert abs((box[1] + box[3]) / 2 - (py0 + py1) / 2) < 0.5, \
            f"{name}: the footprint is not centred down the panel, its box is {box}"
        lats = [p[1] for p in pts]
        kx, ky = _km_per_degree((min(lats) + max(lats)) / 2)
        wide = (max(p[0] for p in pts) - min(p[0] for p in pts)) * kx
        tall = (max(lats) - min(lats)) * ky
        assert (box[2] - box[0]) / wide == pytest.approx((box[3] - box[1]) / tall, rel=1e-9), (
            f"{name}: the two axes must share one scale; {wide} x {tall} km arrived as "
            f"{box[2] - box[0]} x {box[3] - box[1]} pixels")
        assert (box[2] - box[0] > fx1 - fx0 - 0.5) or (box[3] - box[1] > fy1 - fy0 - 0.5), (
            f"{name}: the fit must fill the padded box on one axis, it drew "
            f"{box[2] - box[0]} x {box[3] - box[1]} inside {fx1 - fx0} x {fy1 - fy0}")
        card = _survey_card(cardmod, tmp_path / f"{name}.png", pts)
        radius = 4
        ink = _drawn_box(card, (_DOT_INK, _COLOURS.dot_edge), (px0, py0, px1, py1))
        assert all(abs(a - b) <= 2 for a, b in zip(
            ink, (box[0] - radius, box[1] - radius, box[2] + radius, box[3] + radius))), (
            f"{name}: the dots the card drew sit at {ink}, not where its declared fit puts them")


@pytest.mark.parametrize("lat", [-12.0, -30.0, -43.0])
def test_the_card_draws_a_kilometre_the_same_length_in_both_directions(lat):
    """Two stations 100 km apart east to west are drawn as far apart as two 100 km apart north to
    south, at the north, the middle and the south of the country."""
    kx, ky = _km_per_degree(lat)
    west, east = (135.0 - 50 / kx, lat), (135.0 + 50 / kx, lat)
    south, north = (135.0, lat - 50 / ky), (135.0, lat + 50 / ky)
    proj, _locate = _cards_module()._card_footprint_fit(
        [(*pt, "mt") for pt in (west, east, south, north)])
    across = math.dist(proj(*west), proj(*east))
    down = math.dist(proj(*south), proj(*north))
    assert across == pytest.approx(down, rel=1e-9), (
        f"at {-lat} S, 100 km is {across:.1f} px across and {down:.1f} px down")


@pytest.mark.parametrize("points", [
    [(137.0, -30.0, "mt")],
    [(137.0, -30.0, "mt"), (137.0, -30.0, "mt")],
    [(137.0, -30.0, "mt"), (137.0, -30.4, "mt")],
    [(137.0, -30.0, "mt"), (137.4, -30.0, "mt")],
], ids=["one station", "one place", "no width", "no height"])
def test_an_extent_with_no_width_or_no_height_lands_in_the_middle(points):
    """The panel's middle is the middle of the stations on an axis they do not span."""
    cardmod = _cards_module()
    px0, py0, px1, py1 = cardmod._CARD_PANEL
    proj, _locate = cardmod._card_footprint_fit(points)
    box = _box([proj(lon, lat) for lon, lat, _t in points])
    assert ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2) == pytest.approx(
        ((px0 + px1) / 2, (py0 + py1) / 2))


def test_the_card_plots_every_station_it_was_given_and_moves_none(tmp_path):
    """The viewport is optimised, never the data: no station is moved, merged, smoothed away or
    dropped to make a footprint read better.

    The card is drawn over a station set spread widely enough that every dot stands on its own, so
    the marks can be counted: there are exactly as many as there were stations, and each one is
    where the declared fit puts its station. A card that thinned a dense footprint, snapped stations
    to a grid or dropped an outlier to tighten the fit fails on the count or on the positions.

    FAILS IF the emitter plots anything but the point set it was handed."""
    cardmod = _cards_module()
    pts = [(129.0 + 0.45 * i, -20.0 - 0.05 * (i % 7), "mt") for i in range(24)]
    card = _survey_card(cardmod, tmp_path / "plotted.png", pts)
    assert _blob_count(card, _DOT_INK) == len(pts), (
        f"the card must plot each of the {len(pts)} stations it was handed as its own mark, it "
        f"drew {_blob_count(card, _DOT_INK)}")
    from PIL import Image
    with Image.open(card) as im:
        px = im.convert("RGB").load()
    proj, _locate = cardmod._card_footprint_fit(pts)
    for lon, lat, _t in pts:
        x, y = proj(lon, lat)
        assert px[round(x), round(y)] == _DOT_INK, (
            f"the station at {lon}, {lat} belongs at {round(x)}, {round(y)}; the card put "
            f"{px[round(x), round(y)]} there")


def _panel_ink(card, inks):
    """How many pixels of each of `inks` a survey card's map carries, its frame and inset left out."""
    seen = dict.fromkeys(inks, 0)
    for box in ((640, 70, 1150, 370), (640, 370, 940, 560)):
        for ink, n in _count(card, box, inks).items():
            seen[ink] += n
    return seen


def test_the_survey_map_shows_sea_and_land_by_the_coast_and_land_alone_inland(tmp_path):
    """The map behind the stations is the country they stand in: water north of the Tamar mouth and
    land south of it, both read clear of the inset, and nothing but land where no coast is near.

    FAILS IF the coast is missing or misplaced, or a window all on land is drawn as sea."""
    cardmod = _cards_module()
    from PIL import Image
    inks = (_COLOURS.sea, _COLOURS.land, _COLOURS.coast)
    pts = [(146.70 + 0.05 * i, -41.02 - 0.05 * i, "BBMT") for i in range(8)]
    coastal = _survey_card(cardmod, tmp_path / "coastal.png", pts)
    assert all(n > 1_000 for n in _panel_ink(coastal, inks).values())
    project, _locate = cardmod._card_footprint_fit(pts)
    with Image.open(coastal) as im:
        px = im.convert("RGB").load()
    for place, want in (((146.80, -40.98), _COLOURS.sea), ((146.75, -41.25), _COLOURS.land)):
        x, y = project(*place)
        assert px[round(x), round(y)] == want, f"{place} is drawn {px[round(x), round(y)]}"
    inland = _survey_card(cardmod, tmp_path / "inland.png",
                          [(136.7 + 0.05 * i, -30.4 - 0.03 * i, "AMT") for i in range(8)])
    seen = _panel_ink(inland, inks)
    assert seen[_COLOURS.land] > 180_000 and not seen[_COLOURS.sea] and not seen[_COLOURS.coast], seen


def test_the_survey_maps_coast_is_kept_to_half_a_pixel(tmp_path, monkeypatch):
    """One station is drawn at a pixel to the kilometre, over a straight coast with a headland on it.
    A headland a little under half a pixel high leaves the coast as it was, and one a little over
    half a pixel is drawn.

    FAILS IF the coast is simplified to another tolerance, or in units other than the card's pixels."""
    import _au_coast_fine as fine
    cardmod = _cards_module()
    kx, ky = _km_per_degree(-30.0)

    def coast(headland):
        shore = -30.0 + 100 / ky
        ring = [(125.0, shore), (135.0 - 40 / kx, shore), (135.0, shore + headland / ky),
                (135.0 + 40 / kx, shore), (145.0, shore), (145.0, -40.0), (125.0, -40.0)]
        monkeypatch.setattr(fine, "COAST_FINE", (ring + ring[:1],))
        return _survey_card(cardmod, tmp_path / "coast.png", [(135.0, -30.0, "BBMT")]).read_bytes()
    straight = coast(0)
    assert coast(0.45) == straight
    assert coast(0.55) != straight


def _strays(img, inks):
    """The colours of an image that are not the average of four pixels of `inks`, as {colour: count},
    and how many pixels are a mix of two or more of them.

    A resample rounds twice, so a channel may be one off."""
    mixes = [tuple(sum(channel) / 4 for channel in zip(*four))
             for four in itertools.combinations_with_replacement(inks, 4)]
    strays, mixed = {}, 0
    for n, colour in img.getcolors(1 << 20):
        mixed += n * (colour not in inks)
        if not any(all(abs(a - b) <= 1 for a, b in zip(colour, mix)) for mix in mixes):
            strays[colour] = n
    return strays, mixed


def test_every_map_with_a_coast_line_is_drawn_at_twice_its_size(tmp_path, monkeypatch):
    """A map drawn at twice its size and averaged down holds quarters of its colours along its edges.
    Drawn straight onto the card it holds its own colours alone, and at three or four times the size
    it holds finer shares than quarters.

    FAILS IF the survey card's map, or the one the hub and home cards share, is drawn at another
    size."""
    cardmod = _cards_module()
    from PIL import Image
    monkeypatch.setattr(cardmod, "_draw_inset", lambda *_args: None)
    survey, hub, home_card = (tmp_path / name for name in ("survey.png", "hub.png", "home.png"))
    _survey_card(cardmod, survey, [(147.1, -41.2, "BBMT")])
    cardmod._og_hub_card(hub, colours=_COLOURS, kind="SURVEYS", title="Surveys", lines=("A", "B"),
                         counts_line="", stations=[])
    cardmod._og_home_card(home_card, colours=_COLOURS, stations=[])
    continent = (_COLOURS.ground, _COLOURS.land, _COLOURS.coast)
    # The survey's map is read above its one station, which is drawn on the card itself.
    for card, box, inks in ((survey, (640, 70, 1150, 300), (_COLOURS.sea, *continent[1:])),
                            (hub, cardmod._HUB_CARD_BOX, continent),
                            (home_card, (_home_map_left(cardmod), *cardmod._HOME_CARD_BOX[1:]),
                             continent)):
        with Image.open(card) as im:
            strays, mixed = _strays(im.convert("RGB").crop(box), inks)
        assert mixed > 1_000, f"{card.name}: {mixed} pixels lie between two colours"
        assert not strays, f"{card.name}: {strays} are not quarters of the map's colours"


def test_the_survey_map_draws_the_state_borders_as_dashes(tmp_path):
    """The border of Western Australia runs down the middle of this map, on the 129th meridian."""
    cardmod = _cards_module()
    from PIL import Image
    pts = [(128.0, -29.0, "LPMT"), (130.0, -29.0, "LPMT")]
    card = _survey_card(cardmod, tmp_path / "border.png", pts)
    project, _locate = cardmod._card_footprint_fit(pts)
    x = round(project(129.0, -29.0)[0])
    with Image.open(card) as im:
        px = im.convert("RGB").load()
    column = [px[x, y] for y in range(70, 560)]
    assert set(column) >= {_COLOURS.line, _COLOURS.land}
    runs = sum(a != _COLOURS.line and b == _COLOURS.line for a, b in zip(column, column[1:]))
    assert 25 <= runs <= 35, f"490 px of a line dashed 9 on and 7 off holds about 31 dashes, not {runs}"


def test_the_survey_map_draws_the_borders_brought_to_the_fine_coast(tmp_path, monkeypatch):
    """Each outline module is handed a border of its own, on its own meridian, so the one drawn says
    which module the card read, whatever either holds.

    FAILS IF the card draws the schematic outline's borders, which stop short of the fine coast or
    run past it."""
    import _au_coast_fine as fine
    import _au_outline as schematic
    cardmod = _cards_module()
    monkeypatch.setattr(fine, "BORDERS_FINE", (((133.0, -20.0), (133.0, -30.0)),))
    monkeypatch.setattr(schematic, "BORDERS", (((135.0, -20.0), (135.0, -30.0)),))
    pts = [(132.0, -25.0, "LPMT"), (136.0, -25.0, "LPMT")]
    card = _survey_card(cardmod, tmp_path / "borders.png", pts)
    project, _locate = cardmod._card_footprint_fit(pts)
    # The rows above the inset, whose own outline is drawn in the borders' colour.
    drawn = {}
    for name, lon in (("fine", 133.0), ("schematic", 135.0)):
        x = round(project(lon, -25.0)[0])
        drawn[name] = _count(card, (x - 3, 70, x + 4, 370), (_COLOURS.line,))[_COLOURS.line]
    assert drawn["fine"] > 100 and not drawn["schematic"], f"border pixels by module: {drawn}"


@pytest.mark.parametrize("points", [
    [(144.7 + 0.2 * i, -40.8 - 0.18 * i, "LPMT") for i in range(16)],
    [(137.0, -34.0, "BBMT")],
    [(136.7 + 0.05 * i, -30.4 - 0.03 * i, "AMT") for i in range(8)],
], ids=["island", "one station", "inland"])
def test_nothing_of_the_survey_map_is_outside_its_frame(tmp_path, points):
    """The coast, the inset and the stations all stay inside the frame, whose corners are rounded."""
    card = _survey_card(_cards_module(), tmp_path / "card.png", points)
    left, top, right, bottom = _FRAME
    _size, ink = _ink(card, (537, 0, 1200, 630))
    outside = [p for p in ink if not (left <= p[0] <= right and top <= p[1] <= bottom)]
    assert not outside, f"ink outside the frame at {outside[:3]}"
    corners = {(x, y) for x in (left, left + 1, right - 1, right)
               for y in (top, top + 1, bottom - 1, bottom)}
    assert not corners & {(x, y) for x, y, _c in ink}, "the map shows past the rounded corners"


def test_every_station_is_drawn_over_the_coast_in_its_data_types_colour(tmp_path, monkeypatch):
    """Stations standing on the coastline itself: each shows its own colour at its own place, edged
    where the dot is large enough to hold an edge. The inset is left off, because it covers stations."""
    import _au_coast_fine as fine
    cardmod = _cards_module()
    from PIL import Image
    monkeypatch.setattr(cardmod, "_draw_inset", lambda *_args: None)
    tasmania = fine.COAST_FINE[1]
    types = ("LPMT", "BBMT", "AMT", "GDS", None)
    pts = [(*place, types[i % 5]) for i, place in enumerate(tasmania[::len(tasmania) // 40])]
    card = _survey_card(cardmod, tmp_path / "shore.png", pts)
    project, _locate = cardmod._card_footprint_fit(pts)
    with Image.open(card) as im:
        px = im.convert("RGB").load()
    want = {"LPMT": (63, 136, 200), "BBMT": (255, 193, 79), "AMT": (159, 203, 90),
            "GDS": (206, 52, 138), None: _DOT_INK}
    places = [(*project(lon, lat), ty) for lon, lat, ty in pts]
    apart = [p for p in places if all(p is q or math.dist(p[:2], q[:2]) > 9 for q in places)]
    assert {ty for _x, _y, ty in apart} == set(want), "the scan needs a clear station of each type"
    for x, y, ty in apart:
        assert px[round(x), round(y)] == want[ty], f"{ty} at {(x, y)} is {px[round(x), round(y)]}"
    whole = (0, 0, *cardmod._CARD_SIZE)
    assert _count(card, whole, (_COLOURS.dot_edge,))[_COLOURS.dot_edge]
    dense = _survey_card(cardmod, tmp_path / "dense.png", pts * 6)
    assert not _count(dense, whole, (_COLOURS.dot_edge,))[_COLOURS.dot_edge]


@pytest.mark.parametrize("stations, radius, edged", [(60, 4, True), (200, 3, True), (201, 2.2, False)])
def test_a_survey_dot_takes_an_edge_from_a_radius_of_three_pixels(tmp_path, monkeypatch, stations,
                                                                  radius, edged):
    """Every dot is read on its own, on a grid that keeps them apart: one of 3 pixels or more has the
    edge colour around its own, and a smaller one is all its own colour.

    FAILS IF the edge starts at another radius. The inset is left off, because it covers stations."""
    cardmod = _cards_module()
    from PIL import Image
    monkeypatch.setattr(cardmod, "_draw_inset", lambda *_args: None)
    assert cardmod._dot_radius(stations) == radius, "the counts here no longer stand either side of 3"
    pts = [(132.0 + 0.25 * (i % 15), -23.0 - 0.25 * (i // 15), "GDS") for i in range(stations)]
    card = _survey_card(cardmod, tmp_path / "dots.png", pts)
    project, _locate = cardmod._card_footprint_fit(pts)
    with Image.open(card) as im:
        px = im.convert("RGB").load()
    edges = []
    for lon, lat, _ty in pts:
        x, y = (round(v) for v in project(lon, lat))
        assert px[x, y] == _type_ink("GDS"), f"the station at {(x, y)} is {px[x, y]}"
        edges.append(sum(px[i, j] == _COLOURS.dot_edge
                         for i in range(x - 6, x + 7) for j in range(y - 6, y + 7)))
    if edged:
        assert min(edges) >= 12, f"{edges.count(0)} of {stations} dots of radius {radius} have no edge"
    else:
        assert not any(edges), f"{stations - edges.count(0)} dots of radius {radius} have an edge"


def _inset_corner(card):
    """Which corner of the map the locator inset sits in, read off its marker."""
    box = _drawn_box(card, (_COLOURS.heading,), _FRAME)
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return ("bottom " if y > 315 else "top ") + ("right" if x > 895 else "left")


def test_the_inset_sits_in_the_corner_that_covers_the_fewest_stations(tmp_path):
    """Stations crowded into three corners in turn leave the inset the fourth, and stations in one
    corner alone move it only when that corner is the one it prefers.

    FAILS IF the inset stays put over stations it could step clear of."""
    cardmod = _cards_module()
    crowds = {name: [(lon + 0.1 * i, lat + 0.1 * j, "BBMT") for i in range(3) for j in range(3)]
              for name, lon, lat in (("bottom right", 136.3, -28.0), ("bottom left", 132.0, -28.0),
                                     ("top right", 136.3, -23.8), ("top left", 132.0, -23.8))}
    middle = [(134.3, -25.9, "BBMT")]
    for free in crowds:
        points = sum((pts for name, pts in crowds.items() if name != free), middle)
        assert _inset_corner(_survey_card(cardmod, tmp_path / "three.png", points)) == free
    # A station in each corner keeps the extent, so one crowd on top of them is what differs.
    corners = middle + [pts[0] for pts in crowds.values()]
    for crowded, want in (("bottom right", "bottom left"), ("bottom left", "bottom right"),
                          ("top right", "bottom right"), ("top left", "bottom right")):
        card = _survey_card(cardmod, tmp_path / "one.png", corners + crowds[crowded])
        assert _inset_corner(card) == want, f"a crowd in the {crowded}"
    assert _inset_corner(_survey_card(cardmod, tmp_path / "even.png", corners)) == "bottom right"


def test_the_insets_panel_is_its_150_wide_map_and_its_outset_on_each_side(tmp_path, monkeypatch):
    """The panel is what differs between a card with the inset and the same card without it. Its map
    is 150 wide and 125 high, the shape of the extent it draws, and the outset is 10 on each side. The
    outline takes one pixel more, because the last row and column are drawn.

    FAILS IF the inset is drawn at another size or away from its place in the corner."""
    from PIL import Image, ImageChops
    cardmod = _cards_module()
    pts = [(135.0, -25.0, "BBMT")]
    paths = [_survey_card(cardmod, tmp_path / "with.png", pts)]
    monkeypatch.setattr(cardmod, "_draw_inset", lambda *_args: None)
    paths.append(_survey_card(cardmod, tmp_path / "without.png", pts))
    with Image.open(paths[0]) as shown, Image.open(paths[1]) as bare:
        left, top, right, bottom = ImageChops.difference(shown.convert("RGB"), bare.convert("RGB")).getbbox()
    assert (right - left, bottom - top) == (150 + 2 * 10 + 1, 125 + 2 * 10 + 1)
    assert (right - 1, bottom - 1) == (_FRAME[2] - 10, _FRAME[3] - 10), "ten pixels from the frame"


def test_a_survey_centred_off_the_insets_map_gets_no_inset(tmp_path):
    """Seafloor stations far to the east have no place on the locator's map of the continent. A marker
    set down beside that map would sit past the frame, and one held to its edge would be in the
    wrong place."""
    cardmod = _cards_module()
    pts = [(150.0 + 2.0 * i, -36.0 - 0.3 * i, "LPMT") for i in range(9)]
    card = _survey_card(cardmod, tmp_path / "far.png", pts)
    _size, ink = _ink(card, (537, 0, 1200, 630))
    assert not [p for p in ink if p[2] == _COLOURS.heading]
    assert max(p[0] for p in ink) == _FRAME[2]


def test_a_survey_with_no_extent_is_drawn_at_a_pixel_to_the_kilometre(tmp_path):
    """One station, or all of them in one place, gives no span to scale by: the map then shows the
    country around it at one pixel to the kilometre, with the station in the middle."""
    cardmod = _cards_module()
    from PIL import Image
    one = [(147.1, -41.2, "BBMT")]
    project, locate = cardmod._card_footprint_fit(one)
    west, north = locate(640, 70)
    kx, ky = _km_per_degree(-41.2)
    assert ((147.1 - west) * kx, (north + 41.2) * ky) == pytest.approx((255, 245))
    assert project(147.1, -41.2) == pytest.approx((895, 315))
    cards = []
    for name, points in (("one.png", one), ("place.png", one * 2)):
        cardmod._og_card(tmp_path / name, colours=_COLOURS, kind="SURVEY", title="One place",
                         subtitle="", region_year="", period_line="", points=points)
        with Image.open(tmp_path / name) as im:
            cards.append(im.convert("RGB"))
    assert cards[0].tobytes() == cards[1].tobytes()
    assert cards[0].getpixel((895, 315)) == (255, 193, 79)
    seen = _panel_ink(tmp_path / "one.png", (_COLOURS.sea, _COLOURS.land, _COLOURS.coast))
    assert all(n > 1_000 for n in seen.values()), "Tasmania and the mainland's south coast are in view"


def test_the_insets_marker_is_a_dot_in_a_ring_both_in_the_heading_colour(tmp_path):
    """The marker is read off a card whose stations are far from it: the ring gives its place, and the
    dot fills the middle of it."""
    from PIL import Image
    card = _survey_card(_cards_module(), tmp_path / "card.png", [(135.0, -25.0, "BBMT")])
    left, top, right, bottom = _drawn_box(card, (_COLOURS.heading,), _FRAME)
    assert (right - left, bottom - top) == (28, 28), "the ring is 14 px in radius"
    x, y = (left + right) // 2, (top + bottom) // 2
    with Image.open(card) as im:
        dot = im.convert("RGB").crop((x - 3, y - 3, x + 4, y + 4))
    assert dot.getcolors() == [(49, _COLOURS.heading)]


def _panel_geometry(cardmod):
    """(map box, panel frame box) for the collection card, REBUILT from the constants the emitter
    draws with rather than restated here, so a change to the map scale moves this with it. The pin
    below then holds the arithmetic's answer against the literal geometry the design was drawn on,
    which is what stops a self-consistent change from quietly resizing the card."""
    import _au_outline as au
    ext = au.EXTENT
    pw = cardmod._COLL_CARD_MAP_PX
    ph = round(pw * (ext["n"] - ext["s"]) / (ext["e"] - ext["w"]))
    px0 = cardmod._CARD_SIZE[0] - cardmod._CARD_PANEL_AIR - cardmod._CARD_PANEL_INSET - pw
    py0 = 70 + ((560 - 70) - ph) // 2
    inset = cardmod._CARD_PANEL_INSET
    return (px0, py0, pw, ph), (px0 - inset, py0 - inset, px0 + pw + inset, py0 + ph + inset)


def _panel_box(cardmod):
    """The collection card's map, shrunk 24 px per side so an edge pixel of the panel's own frame
    cannot answer either of the pins below."""
    (px0, py0, pw, ph), _ = _panel_geometry(cardmod)
    return (px0 + 24, py0 + 24, px0 + pw - 24, py0 + ph - 24)


def _count(path, box, wanted):
    """How many pixels of each wanted colour fall inside `box` on a rendered card."""
    from PIL import Image
    with Image.open(path) as im:
        px = im.convert("RGB").load()
    seen = dict.fromkeys(wanted, 0)
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            c = px[x, y]
            if c in seen:
                seen[c] += 1
    return seen


def test_the_collection_card_draws_its_members_in_their_own_colours_and_no_inset(built, tmp_path):
    """The card IS the collection page's map: one colour per member survey, drawn from the hub's
    own palette so a survey is the same colour on all three surfaces, and no locator inset, because
    a collection spanning a continent has no single place to point at.

    The inset is detected by the colour its own PANEL FILL lands on when composited at
    _CARD_INSET_ALPHA, a colour only compositing can produce.

    The pin is checked to have teeth on the same line: a survey card built over a footprint the
    inset actually covers must be full of that blend."""
    cardmod = _cards_module()
    box = _panel_box(cardmod)
    from _mapstyle import _COLL_PAL
    palette = {cardmod._rgb(c) for c in _COLL_PAL}
    inset_fill = _blend(cardmod, _COLOURS.land)
    assert inset_fill not in palette, \
        f"the inset probe {inset_fill} must not be a member colour, or it cannot discriminate"
    card = built / "pages" / "og" / "collections" / "cardcoll.png"
    assert card.is_file(), "the collection must get a card"
    seen = _count(card, box, tuple(palette) + (inset_fill,))
    hits = {c for c in palette if seen[c]}
    assert len(hits) >= 2, \
        f"a two-member collection must draw two member colours, found {sorted(hits)}"
    assert seen[inset_fill] == 0, \
        f"an inset would put {seen[inset_fill]} composited pixels in the map; this card has none"
    survey = _grid_card(cardmod, tmp_path / "inset.png")
    covered = _count(survey, (900, 380, 1200, 630), (inset_fill,))[inset_fill]
    assert covered > 1000, (
        "the no-inset pin is vacuous unless an inset-bearing card fails it; the survey card showed "
        f"only {covered} composited pixels")


def test_the_collection_card_draws_land_on_the_page_maps_sea(drawn):
    """The panel is the sea's colour in open water and in the corner of its frame, and the land's in
    the middle of the continent.

    FAILS IF the panel takes the ground of the locator inset, which is a colour of its own."""
    import _au_outline as au
    cardmod = _cards_module()
    from PIL import Image
    card = next(path for path, _edge, word in drawn if word == "COLLECTION")
    (px0, py0, pw, ph), frame = _panel_geometry(cardmod)
    ext = au.EXTENT
    with Image.open(card) as im:
        px = im.convert("RGB").load()

    def at(lon, lat):
        return px[round(px0 + (lon - ext["w"]) / (ext["e"] - ext["w"]) * pw),
                  round(py0 + (ext["n"] - lat) / (ext["n"] - ext["s"]) * ph)]
    assert _COLOURS.sea not in (_COLOURS.inset, _COLOURS.ground, _COLOURS.land)
    assert at(130.0, -36.0) == at(114.0, -42.0) == px[frame[0] + 8, frame[1] + 8] == _COLOURS.sea
    assert at(133.0, -28.0) == _COLOURS.land


def test_the_collection_map_is_drawn_at_the_declared_scale(built):
    """The collection map is the survey card's panel width at _COLL_CARD_MAP_SCALE, and the panel
    around it keeps _CARD_PANEL_AIR on the card's edge. Both the arithmetic and the geometry it
    lands on are held: the constants must multiply out, AND the frame the emitter actually drew must
    be the box the design was drawn on, so a pair of constants cannot be changed in step to move the
    panel while every derived number still agrees with itself."""
    cardmod = _cards_module()
    assert cardmod._COLL_CARD_MAP_PX == round(
        cardmod._COLL_CARD_MAP_WIDTH * cardmod._COLL_CARD_MAP_SCALE), \
        "the map's pixel width is its base width at the declared scale"
    _, frame = _panel_geometry(cardmod)
    assert frame == (522, 44, 1166, 586), f"the panel frame's declared box moved, now {frame}"
    from PIL import Image
    card = built / "pages" / "og" / "collections" / "cardcoll.png"
    with Image.open(card) as im:
        px = im.convert("RGB").load()
    frame_ink = (_COLOURS.sea, _COLOURS.line)
    pts = [(x, y) for y in range(630) for x in range(400, 1200) if px[x, y] in frame_ink]
    drawn = (min(p[0] for p in pts), min(p[1] for p in pts),
             max(p[0] for p in pts), max(p[1] for p in pts))
    assert drawn == frame, f"the drawn panel {drawn} must be the declared panel {frame}"
    air = cardmod._CARD_SIZE[0] - 1 - drawn[2]
    assert air == cardmod._CARD_PANEL_AIR - 1, \
        f"the panel keeps {cardmod._CARD_PANEL_AIR} px against the card's edge, its ink leaves {air}"


def _grid_card(cardmod, path, alpha=None):
    """A survey card over a square footprint dense enough that stations land under the locator
    inset, which is what no survey of the fixture corpus does: every corner of the map is as full as the
    next, so the inset cannot step clear of them."""
    pts = [(120.0 + 25.0 * i / 19, -35.0 + 24.0 * j / 19, "mt")
           for i in range(20) for j in range(20)]
    saved = cardmod._CARD_INSET_ALPHA
    if alpha is not None:
        cardmod._CARD_INSET_ALPHA = alpha
    try:
        cardmod._og_card(path, colours=_COLOURS, kind="SURVEY", title="Grid", subtitle="400 stations",
                         region_year="Test", period_line="period", points=pts)
    finally:
        cardmod._CARD_INSET_ALPHA = saved
    return path


def _blend(cardmod, over):
    """The colour the inset's own fill lands on when composited over `over` at the declared alpha."""
    alpha = round(255 * cardmod._CARD_INSET_ALPHA) / 255
    return tuple(round(alpha * g + (1 - alpha) * o)
                 for g, o in zip(_COLOURS.inset, over))


def test_the_locator_inset_lets_the_footprint_show_through(tmp_path):
    """The inset explains WHERE the footprint is, and it sits on top of that footprint to do it. An
    opaque panel there hides exactly the stations a reader is trying to count, so the panel and its
    coastline are composited at _CARD_INSET_ALPHA and only the centre marker stays solid.

    Three properties, all read off the pixels. The inset's fill over the footprint panel is the
    declared blend rather than either of the two flat colours. Stations UNDER the inset survive as
    the blend of the station colour, which is the whole point. And the centre marker is still
    exactly the heading colour, because the one mark that says where must not be halved.

    Teeth: the same card rendered opaque shows none of the second colour at all."""
    cardmod = _cards_module()
    assert cardmod._CARD_INSET_ALPHA == 0.92
    panel_blend, dot_blend, marker = (_blend(cardmod, _COLOURS.land),
                                      _blend(cardmod, _DOT_INK), _COLOURS.heading)
    assert panel_blend not in (_COLOURS.land, _COLOURS.inset), \
        "a translucent inset cannot land on either flat colour it sits between"
    card = _grid_card(cardmod, tmp_path / "grid.png")
    inset = (900, 380, 1200, 630)
    seen = _count(card, inset, (panel_blend, dot_blend, marker))
    assert seen[panel_blend] > 1000, \
        f"the inset's fill must be the {panel_blend} blend, found {seen[panel_blend]} pixels"
    assert seen[dot_blend] > 100, (
        f"stations under the inset must show through as {dot_blend}; found {seen[dot_blend]}, so "
        "the inset is hiding the footprint it is explaining")
    assert seen[marker] > 100, \
        f"the centre marker stays opaque, found {seen[marker]} pixels"
    opaque = _count(_grid_card(cardmod, tmp_path / "opaque.png", alpha=1.0), inset, (dot_blend,))
    assert opaque[dot_blend] == 0, (
        "the show-through pin is vacuous unless an opaque inset fails it; the opaque card still "
        f"showed {opaque[dot_blend]} blended pixels")


def _column_overrun(cardmod, path, edge, right):
    """Every text-ink pixel on a rendered card between the declared column edge and its map.

    The scan runs the WHOLE column, from the wordmark that opens it to the lockup that closes it, so
    each line that can grow is answered for. It stops at the map, whose own marks take the heading
    colour, and a line that crossed the edge starts before it."""
    from PIL import Image
    with Image.open(path) as im:
        px = im.convert("RGB").load()
    return [(x, y) for y in range(cardmod._CARD_WORDMARK_Y, _LOCKUP_ROWS[1])
            for x in range(edge + 1, right) if px[x, y] in _TEXT_INKS]


def _panel_left(cardmod):
    """Where the survey card's map frame starts."""
    return cardmod._CARD_PANEL[0] - cardmod._CARD_PANEL_INSET


def test_each_card_family_declares_a_column_that_clears_its_map():
    """The column widths themselves, held against literals and against the panels they sit beside.

    The pixel scan below cannot do this on its own: it derives its edge from the same constant the
    emitter wraps to, so widening the column widens the scan in lockstep and the card runs into the
    map panel with the pin still green. What has to be pinned is the AIR each column leaves.

    The survey column stops 88 px short of the footprint panel's leftmost edge, which is the gutter
    the design argues for: a 70 px title beside a bordered panel needs to read as space rather than
    as a near miss. The collection column gives up width to the enlarged map and keeps exactly
    _CARD_PANEL_AIR, the same air that panel keeps against the card's own edge."""
    cardmod = _cards_module()
    survey_edge = cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH
    assert (cardmod._CARD_TEXT_WIDTH, survey_edge) == (476, 536), \
        f"the survey column is 476 px ending at x 536, got {cardmod._CARD_TEXT_WIDTH} to {survey_edge}"
    # 640 is the footprint panel's map origin and _CARD_PANEL_INSET its frame's outset from it.
    assert 640 - cardmod._CARD_PANEL_INSET - survey_edge == 88, \
        "the survey column must keep 88 px of gutter against the footprint panel"

    coll_edge = cardmod._CARD_MARGIN + cardmod._COLL_CARD_TEXT_WIDTH
    assert (cardmod._COLL_CARD_TEXT_WIDTH, coll_edge) == (428, 488), (
        f"the collection column is 428 px ending at x 488, got {cardmod._COLL_CARD_TEXT_WIDTH} "
        f"to {coll_edge}")
    _, frame = _panel_geometry(cardmod)
    assert frame[0] - coll_edge == cardmod._CARD_PANEL_AIR, (
        f"the collection column must keep {cardmod._CARD_PANEL_AIR} px against its panel at "
        f"{frame[0]}, it leaves {frame[0] - coll_edge}")


def test_no_card_lets_its_text_cross_its_declared_column_edge(built):
    """The column rule, measured rather than argued. A survey name is whatever the survey is called,
    and the corpus carries names long enough to run a 70 px title clean across the map panel beside
    it, so the title steps down the ladder and wraps and the fact lines wrap.

    Each family is scanned against ITS OWN declared width, because the collection card gives up
    column to its enlarged map."""
    cardmod = _cards_module()
    for card in _survey_cards(built):
        over = _column_overrun(cardmod, card, cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH,
                               _panel_left(cardmod))
        assert not over, f"{card.name}: text ink past the survey column edge at {over[:3]}"
    for name, _kind, _title in cardmod._HUB_CARDS:
        card = built / "pages" / "og" / f"{name}.png"
        over = _column_overrun(cardmod, card, cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH,
                               cardmod._HUB_CARD_BOX[0])
        assert not over, f"{card.name}: text ink past the hub column edge at {over[:3]}"
    for card in sorted((built / "pages" / "og" / "collections").glob("*.png")):
        over = _column_overrun(cardmod, card, cardmod._CARD_MARGIN + cardmod._COLL_CARD_TEXT_WIDTH,
                               _panel_geometry(cardmod)[1][0])
        assert not over, f"{card.name}: text ink past the collection column edge at {over[:3]}"
    card = built / "pages" / "og" / "home.png"
    over = _column_overrun(cardmod, card, _card_edge(cardmod, card), _home_map_left(cardmod))
    assert not over, f"{card.name}: text ink past the home column edge at {over[:3]}"


def test_the_column_scan_catches_a_title_that_crosses_the_edge(tmp_path):
    """The scan above is vacuous unless it fails on a card that breaks the rule. The corpus has no
    such card any more, by construction, so one is drawn here: the same title the emitter would set,
    put down at the top of the ladder with no wrapping, which is what the old card did."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    title = "Southwest Western Australia Array registry code 15"
    img = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    ImageDraw.Draw(img).text((cardmod._CARD_MARGIN, cardmod._CARD_TITLE_Y), title,
                             font=cardmod._card_font(cardmod._CARD_TITLE_SIZES[0]), fill=_COLOURS.heading)
    bad = tmp_path / "overrun.png"
    img.save(bad, "PNG")
    over = _column_overrun(cardmod, bad, cardmod._CARD_MARGIN + cardmod._CARD_TEXT_WIDTH,
                           _panel_left(cardmod))
    assert over, "the column scan must catch a title set at the top of the ladder with no column rule"


def test_the_known_offender_fits_the_column_by_stepping_down_and_wrapping(tmp_path):
    """The card the column rule was written for. Its title at 70 px and its three-state region line
    both once ran across the footprint panel; the title now steps down the ladder to fit on one
    line, and the region wraps to a second rather than crossing the edge."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    assert cardmod._CARD_TITLE_SIZES == (70, 57, 48, 40), \
        f"the title ladder's declared steps moved, now {cardmod._CARD_TITLE_SIZES}"
    size, lines = cardmod._card_title_block(d, "Musgraves APY 2016", cardmod._CARD_TEXT_WIDTH, 2)
    assert lines == ["Musgraves APY 2016"], f"the title must stay on one line, got {lines}"
    assert size == 48, f"the title steps down to 48 px to hold that line, got {size}"
    region = "South Australia / Western Australia / Northern Territory - 2016 - 2018"
    wrapped, whole = cardmod._card_lines(d, region, cardmod._card_font(29), cardmod._CARD_TEXT_WIDTH, 2)
    assert whole and len(wrapped) == 2, \
        f"the region line must arrive whole across two lines, got {wrapped}"


def test_a_page_only_ever_advertises_a_card_that_was_written(built):
    """FAILS IF a page names a card URL with no file behind it. The page once derived the URL from
    "is Pillow importable", which is a claim about the environment and not about the file, so a
    failed write shipped an og:image that every link-preview fetcher resolved to a 404.

    A station page has no card of its own, so it names the home card."""
    station = min(page.stem for page in (built / "pages" / "stations").glob("*.html"))
    for rel, want in (("surveys/card-a.html", "/data/pages/og/card-a.png"),
                      ("collections/cardcoll.html", "/data/pages/og/collections/cardcoll.png"),
                      ("surveys/index.html", "/data/pages/og/surveys.png"),
                      ("collections/index.html", "/data/pages/og/collections.png"),
                      (f"stations/{station}.html", "/data/pages/og/home.png")):
        page = (built / "pages" / rel).read_text(encoding="utf-8")
        m = re.search(r'property="og:image" content="([^"]+)"', page)
        assert m, f"{rel}: og:image required"
        assert m.group(1) == f"{BASE}{want}", \
            f"{rel}: og:image must be the served card URL, got {m.group(1)}"
        onto = built / m.group(1)[len(BASE) + len("/data/"):]
        assert onto.is_file() and onto.read_bytes()[:2] == b"\x89P", \
            f"{rel}: the advertised card {onto} must exist and be a PNG"


def test_a_collection_with_no_disclosed_positions_gets_no_card(tmp_path):
    """A bare coastline would read as a collection with no coverage, which is a claim about the data
    rather than about the map. Nothing is written, and the page falls back to the home card."""
    cardmod = _cards_module()
    card = tmp_path / "empty.png"
    wrote = cardmod._og_collection_card(card, colours=_COLOURS, kind="COLLECTION", title="Empty",
                                        facts_line="0 surveys", taxonomy_line="",
                                        coverage_line="",
                                        member_labels=["A"], member_points={"A": []})
    assert wrote is False and not card.exists(), "no positions means no card at all"


def test_every_collection_whose_members_place_them_gets_its_own_card(built):
    """A card for every collection, and every collection page pointing at its own.

    Nothing in the card path names a collection: the emitter writes a card for each collection whose
    members disclose a position, and hands the page the URL only once the file is on disk. A corpus
    that grows another collection therefore grows another card with no line of code added for it,
    which is why the fixture carries two: a pin over a single collection cannot tell an automatic
    rule from a special case.

    FAILS IF a collection whose members disclose positions reaches its page with the home card's
    URL, or if a card is written for a collection no page names."""
    cards = {p.stem for p in (built / "pages" / "og" / "collections").glob("*.png")}
    named = {}
    for page in sorted((built / "pages" / "collections").glob("*.html")):
        # index.html is the collections HUB, which is not a collection; the emitter refuses a
        # collection id of "index" for that reason, so the name can never belong to both.
        if page.stem == "index":
            continue
        found = re.search(r'property="og:image" content="([^"]+)"', page.read_text(encoding="utf-8"))
        assert found, f"{page.name}: a collection page must carry an og:image"
        named[page.stem] = found.group(1)
    assert len(named) >= 2, (
        "the pin cannot tell an automatic rule from a special case over the single collection "
        f"{sorted(named)}")
    assert set(named) == cards, (
        f"every collection page must have its card and every card its page; pages {sorted(named)}, "
        f"cards {sorted(cards)}")
    for cid, url in sorted(named.items()):
        assert url == f"{BASE}/data/pages/og/collections/{cid}.png", \
            f"{cid}: the page must point at its own card, it points at {url}"


def test_the_collection_card_states_the_coverage_its_record_carries(tmp_path):
    """A collection's temporal coverage comes from the collection record and from nowhere else.

    A record still taking members has no end year to give, so its coverage runs to the present. A
    record that carries a start year and makes no such claim states the start alone, because a
    closed range needs an end year the record does not hold and the date it was last maintained is
    not one. A record with no start year gets no coverage line at all.

    The line is read back as GLYPHS off the rendered card, in the ink and at the size the card sets
    it, and the card drawn from a record that discloses none must set none, so the pin cannot be
    answered by a card that sets a line whatever it was given."""
    cardmod, pages = _cards_module(), _pages
    assert pages._collection_coverage({"start_year": 2013, "status": "active"}) == "2013 - present"
    assert pages._collection_coverage({"start_year": 1966, "status": "completed"}) == "from 1966"
    assert pages._collection_coverage({"start_year": None, "status": "active"}) == ""
    assert pages._collection_coverage({}) == ""
    pts = {"A": [(133.0, -25.0), (140.0, -30.0)]}
    card, bare = tmp_path / "covered.png", tmp_path / "bare.png"
    for path, coverage in ((card, "2013 - present"), (bare, "")):
        assert cardmod._og_collection_card(
            path, colours=_COLOURS, kind="COLLECTION", title="AusLAMP",
            facts_line="14 surveys · 500 stations", taxonomy_line="PROGRAMME · ACTIVE",
            coverage_line=coverage, member_labels=["A"], member_points=pts)
    from PIL import Image
    with Image.open(card) as im:
        img = im.convert("RGB")
    with Image.open(bare) as im:
        without = im.convert("RGB")
    stamp, offset = _line_stamp(cardmod, "2013 - present", cardmod._card_font(29), _MUTED_INK)
    rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
    assert _sets_line(img, stamp, offset, rows) is not None, \
        "the card must set the coverage its record carries"
    assert _sets_line(without, stamp, offset, rows) is None, \
        "a record that discloses no coverage gets no coverage line"


def test_the_built_collection_card_takes_its_coverage_from_its_own_record(built):
    """The same line, over the card the EMITTER wrote rather than one this file drew: the corpus
    collection declares an open-ended programme, so its card carries the open-ended range.

    FAILS IF the coverage is assembled from the member surveys' years, or from the date the record
    was last maintained, rather than read off the collection record itself."""
    cardmod = _cards_module()
    from PIL import Image
    with Image.open(built / "pages" / "og" / "collections" / "cardcoll.png") as im:
        img = im.convert("RGB")
    stamp, offset = _line_stamp(cardmod, "2013 - present", cardmod._card_font(29), _MUTED_INK)
    assert _sets_line(img, stamp, offset,
                      (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)) is not None, \
        "the built card must set the coverage its collection record declares"


def test_the_collection_card_keeps_the_whole_title_by_stepping_the_type_down(tmp_path):
    """A title that is silently cut is a title the card gets wrong. The longest name in the corpus
    is a programme's full expansion, and it has to arrive whole."""
    cardmod = _cards_module()
    long_title = "Australian Lithospheric Architecture Magnetotelluric Project"
    card = tmp_path / "long.png"
    assert cardmod._og_collection_card(card, colours=_COLOURS, kind="COLLECTION", title=long_title,
                                       facts_line="14 surveys", taxonomy_line="programme",
                                       coverage_line="2013 - present",
                                       member_labels=["A"],
                                       member_points={"A": [(133.0, -25.0), (140.0, -30.0)]})
    from PIL import ImageDraw, Image
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    size, lines = cardmod._card_title_block(d, long_title, cardmod._COLL_CARD_TEXT_WIDTH, 3)
    assert " ".join(lines) == long_title, f"the title must arrive whole, got {lines}"
    assert size in cardmod._CARD_TITLE_SIZES, f"the title must land on the ladder, got {size}"


def test_the_cards_are_reachable_at_the_url_the_pages_name(built):
    """The cards live in the DATA volume, served under /data/*. The pages/ tree has no bare route of
    its own, so {base}/data/pages/og/... is the only URL a crawler can fetch a card at; a
    {base}/pages/... form advertises a 404 to every preview fetcher there is."""
    report = json.loads((built / "build_report.json").read_text(encoding="utf-8"))
    assert report.get("pages"), "the build must record the pages it wrote"
    for page in (built / "pages").rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for url in re.findall(r'property="og:image" content="([^"]+)"', text):
            assert url.startswith(f"{BASE}/data/pages/og/"), \
                f"{page.name}: og:image must be a served URL, got {url}"


# ==================================================================================================
# The hub cards
# ==================================================================================================

# The ink of the lines under a hub card's title. Its counts take the block's muted one.
_TAGLINE_INK = _COLOURS.text


def _hub_cards(built):
    """The two hub cards the build wrote, as (name, path)."""
    cardmod = _cards_module()
    return [(name, built / "pages" / "og" / f"{name}.png") for name, _k, _t in cardmod._HUB_CARDS]


def _type_ink(ty):
    return _cards_module()._rgb(_pages._TYPE_COL.get(ty, _pages._TYPE_FALLBACK))


def test_a_hub_card_draws_every_station_on_the_continent_in_its_types_colour(drawn):
    """Each station handed to the card is a dot of its data type's colour at its own place, over land
    with a coast line and no sea colour, and the gutter beside the text stays empty.

    FAILS IF a station is left out for having a type the card does not know, or drawn elsewhere."""
    cardmod = _cards_module()
    from PIL import Image
    box = cardmod._HUB_CARD_BOX
    project = cardmod._continent_fit(box)
    hubs = {kind for _n, kind, _t in cardmod._HUB_CARDS}
    for card, edge, word in (entry for entry in drawn if entry[2] in hubs):
        with Image.open(card) as im:
            px = im.convert("RGB").load()
        for lon, lat, ty in _HUB_STATIONS:
            x, y = project(lon, lat)
            assert px[int(x), int(y)] == _type_ink(ty), \
                f"{word}: the {ty} station at {(lon, lat)} is {px[int(x), int(y)]}"
        # The middle of the continent, the open water of the Bight, and the shore between them.
        x, y = project(133.0, -28.0)
        assert px[round(x), round(y)] == _COLOURS.land
        x, y = project(130.0, -36.0)
        assert px[round(x), round(y)] == _COLOURS.ground
        seen = _count(card, box, (_COLOURS.coast, _COLOURS.sea))
        assert seen[_COLOURS.coast] > 100 and not seen[_COLOURS.sea], seen
        _size, gutter = _ink(card, (edge + 1, 0, box[0], cardmod._CARD_SIZE[1]))
        assert not gutter, f"{word}: the gutter carries ink at {gutter[:3]}"


def test_a_station_on_the_continent_is_a_dot_2_4_pixels_in_radius(tmp_path):
    """The dots are measured by the ink they add to the land under them, over stations that stand at
    different places on the pixel grid.

    Pillow paints both end pixels of an ellipse's box, which adds half a pixel to its width at twice
    the size and so a quarter of a pixel to the radius on the card."""
    cardmod = _cards_module()
    from PIL import Image
    stations = [(125.0 + 1.37 * i, -23.0 - 1.13 * j, "GDS") for i in range(10) for j in range(5)]
    path = tmp_path / "hub.png"
    cardmod._og_hub_card(path, colours=_COLOURS, kind="SURVEYS", title="Surveys", lines=("A", "B"),
                         counts_line="", stations=stations)
    ink, land = _type_ink("GDS"), _COLOURS.land
    project = cardmod._continent_fit(cardmod._HUB_CARD_BOX)
    covered = 0.0
    with Image.open(path) as im:
        px = im.convert("RGB").load()
    for lon, lat, _ty in stations:
        x, y = (int(v) for v in project(lon, lat))
        covered += sum((land[1] - px[i, j][1]) / (land[1] - ink[1])
                       for i in range(x - 6, x + 7) for j in range(y - 6, y + 7))
    radius = math.sqrt(covered / len(stations) / math.pi)
    assert radius == pytest.approx(2.4 + 0.25, abs=0.08)


def test_a_station_off_the_continents_map_leaves_no_ink(tmp_path):
    """A station past the drawing extent is left off, and not held to the edge of the map, where it
    would say that data exists at a place it does not."""
    cardmod = _cards_module()

    def hub(name, stations):
        path = tmp_path / name
        cardmod._og_hub_card(path, colours=_COLOURS, kind="SURVEYS", title="Surveys",
                             lines=("A", "B"), counts_line="", stations=stations)
        return path.read_bytes()
    inside = [(135.0, -25.0, "AMT")]
    far = [(154.2, -30.0, "LPMT"), (166.0, -38.0, "GDS"), (111.9, -20.0, "AMT"),
           (130.0, -8.9, "AMT"), (130.0, -44.1, "AMT")]
    assert hub("with.png", inside + far) == hub("without.png", inside)
    assert hub("without.png", inside) != hub("none.png", [])
    assert hub("one.png", _HUB_STATIONS) == hub("two.png", _HUB_STATIONS[::-1]), \
        "stations of different types that do not touch are drawn alike in any order"


def test_the_hub_and_home_cards_are_handed_every_published_position(tmp_path, monkeypatch):
    """The stations come from the served documents, and from the public discovery rows for a survey
    whose documents withhold their positions, as the hub page's own maps take them."""
    handed = {}

    def hub(path, *, stations, **_kw):
        handed[path.name] = sorted(stations)
        path.write_bytes(b"card")
    monkeypatch.setattr(_pages, "_og_hub_card", hub)
    monkeypatch.setattr(_pages, "_og_home_card", hub)
    docs = {f"au.{sid}.1": {"ausmt_id": f"au.{sid}.1", "station": "1", "survey_id": sid,
                            "survey": sid.upper(), "location": loc, "data": {"type": "BBMT"}}
            for sid, loc in (("a", {"lat": -30.0, "lon": 135.0}), ("b", {}))}
    _pages.emit_pages(tmp_path, BASE, surveys_meta={"A": {"slug": "a"}, "B": {"slug": "b"}},
                      survey_docs={}, station_docs=docs, collections={}, bundle_formats={},
                      survey_extent={}, survey_coll={},
                      mtcat={"surveys": [], "stations": [
                          {"survey_id": "b", "longitude": 146.0, "latitude": -42.0,
                           "data_type": "GDS"}]})
    want = [(135.0, -30.0, "BBMT"), (146.0, -42.0, "GDS")]
    assert handed == {"surveys.png": want, "collections.png": want, "home.png": want}


def test_the_collections_hub_card_says_what_a_collection_is(drawn):
    """The collections hub card sets its own two declared lines under the title, and not the
    surveys hub's tagline: a reader landing on the collections catalogue is told what a collection
    is, not what the site is. FAILS IF the two hub cards share a line."""
    cardmod = _cards_module()
    from PIL import Image
    rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
    card = next(c for c, _e, word in drawn if word == "COLLECTIONS")
    with Image.open(card) as im:
        img = im.convert("RGB")
    for line in cardmod._HUB_CARD_LINES["collections"]:
        stamp, offset = _line_stamp(cardmod, line, cardmod._card_font(29), _TAGLINE_INK)
        assert _sets_line(img, stamp, offset, rows) is not None, \
            f"the collections hub card must set {line!r}"
    for line in cardmod._HUB_CARD_LINES["surveys"]:
        stamp, offset = _line_stamp(cardmod, line, cardmod._card_font(29), _TAGLINE_INK)
        assert _sets_line(img, stamp, offset, rows) is None, \
            f"the collections hub card must not set the surveys hub's {line!r}"


def test_the_collection_cards_taxonomy_line_is_set_in_capitals(built):
    """A collection card's type and status line is set in capitals, as the record's two words are
    a label rather than a sentence: the fixture collection declares a programme that is active and
    its card reads PROGRAMME · ACTIVE. FAILS IF the emitter passes the record's own case through."""
    cardmod = _cards_module()
    from PIL import Image
    rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
    card = built / "pages" / "og" / "collections" / "cardcoll.png"
    with Image.open(card) as im:
        img = im.convert("RGB")
    stamp, offset = _line_stamp(cardmod, "PROGRAMME · ACTIVE", cardmod._card_font(29), _MUTED_INK)
    assert _sets_line(img, stamp, offset, rows) is not None, \
        "the collection card must set its type and status in capitals"
    stamp, offset = _line_stamp(cardmod, "programme · active", cardmod._card_font(29), _MUTED_INK)
    assert _sets_line(img, stamp, offset, rows) is None, \
        "the collection card must not set the record's lower-case type and status"


def test_a_hub_card_states_the_counts_and_the_tagline_it_is_handed(tmp_path):
    """A hub card's numbers are the build's own, and the card renders whatever it is handed rather
    than a figure of its own.

    Two cards drawn from two different corpora set their own counts and NOT each other's, so a
    hardcoded number fails here; and both set the site's tagline on the two lines the card
    declares, and the wrap that would leave one word on a
    line of its own is not on the card. All of it is read back as glyphs off the rendered cards."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    declared = cardmod._HUB_CARD_LINES["surveys"]
    tagline = " ".join(declared)
    orphan_wrap = cardmod._card_lines(d, tagline, cardmod._card_font(29), cardmod._CARD_TEXT_WIDTH, 2)[0]
    assert list(orphan_wrap) != list(declared), \
        "the declared break must differ from the wrap that leaves the last word alone"
    counts = ("58 surveys · 4,182 stations", "3 surveys · 66 stations")
    rows = (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)
    cards = []
    for i, line in enumerate(counts):
        path = tmp_path / f"hub-{i}.png"
        cardmod._og_hub_card(path, colours=_COLOURS, kind="SURVEYS", title="Surveys", lines=declared,
                             counts_line=line, stations=_HUB_STATIONS)
        with Image.open(path) as im:
            cards.append(im.convert("RGB"))
    for i, img in enumerate(cards):
        for j, line in enumerate(counts):
            stamp, offset = _line_stamp(cardmod, line, cardmod._card_font(29), _MUTED_INK)
            found = _sets_line(img, stamp, offset, rows) is not None
            assert found is (i == j), (
                f"the card built over corpus {i} must set {counts[i]!r} and no other count; "
                f"it {'set' if found else 'did not set'} {line!r}")
        for line in declared:
            stamp, offset = _line_stamp(cardmod, line, cardmod._card_font(29), _TAGLINE_INK)
            assert _sets_line(img, stamp, offset, rows) is not None, \
                f"the hub card must set the tagline on its declared lines, {line!r} is not on it"
        stamp, offset = _line_stamp(cardmod, orphan_wrap[0], cardmod._card_font(29), _TAGLINE_INK)
        assert _sets_line(img, stamp, offset, rows) is None, \
            f"the hub card must not set the wrap that orphans the last word, found {orphan_wrap[0]!r}"


def test_the_surveys_hub_card_sets_the_tagline_the_home_page_states():
    """The home page's WebSite node names the site by its tagline, and the card sets the same one."""
    home = REPO.parent / "portal" / "index.html"
    if not home.is_file():
        pytest.skip("engine image build: portal tree not shipped "
                    "(designed topology; the tagline is pinned from the checkout workflows)")
    nodes = [json.loads(block) for block in re.findall(
        r'<script type="application/ld\+json">([\s\S]*?)</script>', home.read_text(encoding="utf-8"))]
    site = next(node for node in nodes if node.get("@type") == "WebSite")
    assert " ".join(_cards_module()._HUB_CARD_LINES["surveys"]) == site["alternateName"]


def test_the_hub_cards_state_the_counts_this_build_computed(built):
    """The same numbers, over the cards the EMITTER wrote: the fixture corpus's own survey, station
    and collection counts, derived here from the pages the build wrote rather than written down.

    FAILS IF a hub card states a corpus other than the one that drew it."""
    cardmod = _cards_module()
    from PIL import Image
    n_surveys = len([p for p in (built / "pages" / "surveys").glob("*.html")
                     if p.stem != "index"])
    n_collections = len([p for p in (built / "pages" / "collections").glob("*.html")
                         if p.stem != "index"])
    n_stations = n_surveys * len(SAMPLE_EDIS)
    assert n_surveys > 1 and n_collections > 1, \
        f"the pin is vacuous unless the corpus has more than one of each, got {n_surveys}"
    want = {"surveys": f"{n_surveys:,} surveys · {n_stations:,} stations",
            "collections": f"{n_collections:,} collections"}
    for name, card in _hub_cards(built):
        assert card.is_file(), f"the build must write the {name} hub card"
        with Image.open(card) as im:
            img = im.convert("RGB")
        stamp, offset = _line_stamp(cardmod, want[name], cardmod._card_font(29), _MUTED_INK)
        assert _sets_line(img, stamp, offset,
                          (cardmod._CARD_TITLE_Y, cardmod._CARD_ADDRESS_Y)) is not None, \
            f"{name}: the hub card must state {want[name]!r}, this build's own count"


def test_the_hub_cards_are_byte_identical_when_drawn_twice(tmp_path):
    """Two draws over one input produce one file. A card that carried a timestamp, or that walked a
    set or an id hash to choose a colour, would differ between two builds of one corpus and every
    deploy would ship a new card for data that had not changed."""
    cardmod = _cards_module()
    for name, kind, title in cardmod._HUB_CARDS:
        digests = set()
        for run in ("first", "second"):
            path = tmp_path / f"{name}-{run}.png"
            cardmod._og_hub_card(path, colours=_COLOURS, kind=kind, title=title,
                                 lines=cardmod._HUB_CARD_LINES[name], stations=_HUB_STATIONS,
                                 counts_line="58 surveys · 4,182 stations")
            digests.add(hashlib.sha256(path.read_bytes()).hexdigest())
        assert len(digests) == 1, f"{name}: two draws over one input gave {len(digests)} files"


def test_the_survey_and_collection_cards_are_byte_identical_when_drawn_twice(tmp_path):
    """Two draws over one input produce one file, on the two families the corpus writes most of.

    A card tree is rebuilt on every deploy and re-fetched by the clients that cache it, so a
    renderer that stamped a time, walked a set, or seeded a colour off an id hash would ship a new
    byte stream for data that had not changed and would make a diff of two builds unreadable.

    The comparison is proven sensitive on the same line: one station moved, and one member colour
    more, must each give a different file, so a pin that compared two empty pictures cannot pass."""

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    cardmod = _cards_module()
    pts = _FOOTPRINTS["wide"]
    members = {"A": [(133.0, -25.0), (140.0, -30.0)], "B": [(146.0, -35.0)]}

    def survey(name, points):
        return _survey_card(cardmod, tmp_path / f"{name}.png", points)

    def collection(name, labels):
        path = tmp_path / f"{name}.png"
        assert cardmod._og_collection_card(
            path, colours=_COLOURS, kind="COLLECTION", title="AusLAMP",
            facts_line="14 surveys · 500 stations", taxonomy_line="PROGRAMME · ACTIVE",
            coverage_line="2013 - present", member_labels=labels, member_points=members)
        return path

    assert digest(survey("s-first", pts)) == digest(survey("s-second", pts)), \
        "two draws of one survey footprint gave two files"
    assert digest(collection("c-first", ["A", "B"])) == digest(collection("c-second", ["A", "B"])), \
        "two draws of one collection membership gave two files"
    moved = [(lon + 0.5, lat, kind) for lon, lat, kind in pts]
    assert digest(survey("s-moved", moved)) != digest(survey("s-first", pts)), \
        "the comparison is vacuous: a survey card did not change when a station did"
    assert digest(collection("c-one", ["A"])) != digest(collection("c-first", ["A", "B"])), \
        "the comparison is vacuous: a collection card did not change when its membership did"


def test_a_survey_slug_that_would_overwrite_a_hub_card_or_the_home_card_is_refused(tmp_path):
    """The hub cards and the home card share the flat og tree with the per-survey cards, so a survey
    slugged like one would silently replace it and the page that names it would advertise a survey.

    The build refuses instead, loudly and before it writes anything."""
    cardmod, pages = _cards_module(), _pages
    for name in (*(name for name, _kind, _title in cardmod._HUB_CARDS), "home"):
        with pytest.raises(ValueError) as raised:
            pages.emit_pages(tmp_path, BASE, surveys_meta={"lbl": {"slug": name}},
                             survey_docs={}, station_docs={}, collections={},
                             bundle_formats={}, survey_extent={}, survey_coll={})
        assert name in str(raised.value), \
            f"the refusal must name the slug it refused, it said {raised.value}"


def test_a_card_of_the_whole_corpus_stays_inside_the_preview_fetchers_budget(tmp_path):
    """A card is fetched by a crawler on every share, and a field of resampled dots is what a PNG
    packs down worst. The cards here are made up: 16,000 stations scattered over the mainland at random
    with their types mixed, which no real corpus of lines and grids is hard enough to match.

    The dots' edges are held to few blends as well, because that is what a box average gives and
    where the bytes go under a smoother one.

    FAILS IF the map's dots, its supersampling or its filter change without the weight being looked
    at."""
    import _au_outline as au
    from _mapgeom import _in_ring
    cardmod = _cards_module()
    rng = random.Random(1)
    stations = []
    while len(stations) < 16_000:
        place = (rng.uniform(113.0, 154.0), rng.uniform(-39.0, -11.0))
        if _in_ring(place, au.COAST[0]):
            stations.append((*place, rng.choice(("LPMT", "BBMT", "AMT", "GDS"))))
    hub, home_card = tmp_path / "hub.png", tmp_path / "home.png"
    cardmod._og_home_card(home_card, colours=_COLOURS, stations=stations)
    cardmod._og_hub_card(hub, colours=_COLOURS, kind="SURVEYS", title="Surveys",
                         lines=cardmod._HUB_CARD_LINES["surveys"],
                         counts_line="161 surveys · 16,000 stations", stations=stations)
    assert cardmod._STATION_MAP_CARD_BUDGET == 300 * 1024
    from PIL import Image
    for card, left in ((hub, cardmod._HUB_CARD_BOX[0]), (home_card, _home_map_left(cardmod))):
        assert card.stat().st_size <= cardmod._STATION_MAP_CARD_BUDGET, (
            f"{card.name} weighs {card.stat().st_size:,} bytes against the "
            f"{cardmod._STATION_MAP_CARD_BUDGET:,} a preview fetcher is asked to pay")
        with Image.open(card) as im:
            colours = im.convert("RGB").crop((left, 0, *im.size)).getcolors(1 << 20)
        assert len(colours) <= 1_000, f"{card.name}: the map holds {len(colours)} colours"


def test_a_build_with_surveys_refuses_to_ship_previews_it_could_not_draw(tmp_path, monkeypatch):
    """The renderer is a build requirement, not an optional extra.

    Gated on importability alone, a lost Pillow made every card vanish and the build still return
    0, so the whole preview surface could
    regress into a deployment without one failing check. A corpus that has surveys to draw now
    stops the build instead. A corpus with none has no card to draw and still builds: that is the
    escape hatch a machine without Pillow needs, and it is what the importability gate is for.

    FAILS IF a corpus with surveys builds without its renderer, or if an empty corpus refuses."""
    cardmod, pages = _cards_module(), _pages
    monkeypatch.setitem(sys.modules, "PIL", None)
    assert cardmod._og_available() is False, "the renderer must actually be out of reach here"
    with pytest.raises(RuntimeError):
        pages.emit_pages(tmp_path / "with", BASE, surveys_meta={"S": {"slug": "s"}},
                         survey_docs={}, station_docs={}, collections={}, bundle_formats={},
                         survey_extent={}, survey_coll={})
    n = pages.emit_pages(tmp_path / "without", BASE, surveys_meta={}, survey_docs={},
                         station_docs={}, collections={}, bundle_formats={}, survey_extent={},
                         survey_coll={})
    assert n == 2, f"a corpus with no surveys still writes its two hub pages, got {n}"
    assert not (tmp_path / "without" / "pages" / "og").exists(), \
        "no card tree is written where no card can be drawn"
    for hub in (tmp_path / "without" / "pages").glob("*/index.html"):
        text = hub.read_text(encoding="utf-8")
        assert "og:image" not in text and "twitter:image" not in text, \
            f"{hub}: a page names no image where no card was written"
        for tag in ('property="og:title"', 'property="og:url"', 'property="og:site_name"',
                    'name="twitter:title"', 'name="twitter:card"'):
            assert tag in text, f"{hub}: {tag} does not depend on a card"


# ==================================================================================================
# The home card
# ==================================================================================================

def _home_map_left(cardmod):
    """Where the home card's map can first carry ink: the west edge of the drawing extent."""
    import _au_outline as au
    return round(cardmod._continent_fit(cardmod._HOME_CARD_BOX)(au.EXTENT["w"], 0)[0])


def test_the_home_card_says_what_the_site_is_beside_every_station(home):
    """The wordmark large and alone at the top of the column, the site's tagline on the lines the
    surveys hub declares, what the site is for, the address and the AuScope logo, and the hub cards'
    map: every station in its data type's colour over land with a coast and no sea colour.

    FAILS IF a line of it is not set, a second mark joins the wordmark, or a station is left out."""
    cardmod = _cards_module()
    from PIL import Image, ImageDraw
    with Image.open(home) as im:
        img = im.convert("RGB")
    want = Image.new("RGB", cardmod._CARD_SIZE, _COLOURS.ground)
    d = ImageDraw.Draw(want)
    bold, regular = cardmod._card_address_font(71), cardmod._card_font(71)
    _left, top, _right, bottom = d.textbbox((0, 0), "Aus", font=bold)
    caps = 70 + round((92 - (bottom - top)) / 2)
    d.text((60, caps - top), "Aus", font=bold, fill=_COLOURS.heading)
    d.text((60 + d.textlength("Aus", font=bold),
            caps - d.textbbox((0, 0), "MT", font=regular)[1]), "MT", font=regular, fill=_COLOURS.heading)
    head = (0, 0, _home_map_left(cardmod), 200)
    assert img.crop(head).tobytes() == want.crop(head).tobytes(), \
        "the top of the column holds something other than the wordmark alone"
    for lines, size, ink in ((cardmod._HUB_CARD_LINES["surveys"], 38, _COLOURS.heading),
                             (("Discover, explore and access", "magnetotelluric data from across Australia",
                               "with station metadata and provenance."), 24, _COLOURS.muted)):
        for line in lines:
            stamp, offset = _line_stamp(cardmod, line, cardmod._card_font(size), ink)
            assert _sets_line(img, stamp, offset, (200, cardmod._CARD_ADDRESS_Y)) is not None, \
                f"the home card must set {line!r} at {size} px"
    edge = _card_edge(cardmod, home)
    _assert_address_line(home, edge)
    _assert_auscope_lockup(home, edge)
    project = cardmod._continent_fit(cardmod._HOME_CARD_BOX)
    px = img.load()
    for lon, lat, ty in _HUB_STATIONS:
        x, y = project(lon, lat)
        assert px[int(x), int(y)] == _type_ink(ty), f"the {ty} station at {(lon, lat)}"
    x, y = project(133.0, -28.0)
    assert px[round(x), round(y)] == _COLOURS.land
    seen = _count(home, cardmod._HOME_CARD_BOX, (_COLOURS.coast, _COLOURS.sea))
    assert seen[_COLOURS.coast] > 100 and not seen[_COLOURS.sea], seen


def test_the_home_cards_text_stays_inside_its_declared_column(home):
    """FAILS IF a line is reworded or enlarged past the width the card declares, or the column is
    widened into the map. The gutter is measured to the first column the map can put ink in."""
    cardmod = _cards_module()
    edge, left = _card_edge(cardmod, home), _home_map_left(cardmod)
    assert (cardmod._HOME_CARD_TEXT_WIDTH, edge) == (468, 528)
    assert left - edge >= 16, f"the column ends at {edge} and the map can start at {left}"
    _size, gutter = _ink(home, (edge + 1, 0, left, cardmod._CARD_SIZE[1]))
    assert not gutter, f"the gutter carries ink at {gutter[:3]}"


def test_the_home_card_is_byte_identical_when_drawn_twice_and_follows_its_stations(tmp_path, home):
    cardmod = _cards_module()

    def draw(name, stations):
        cardmod._og_home_card(tmp_path / name, colours=_COLOURS, stations=stations)
        return (tmp_path / name).read_bytes()
    assert draw("again.png", _HUB_STATIONS) == home.read_bytes()
    assert draw("fewer.png", _HUB_STATIONS[1:]) != home.read_bytes()
    assert draw("far.png", [*_HUB_STATIONS, (166.0, -38.0, "GDS")]) == home.read_bytes(), \
        "a station off the continent's map leaves no ink"


def test_a_home_card_that_was_not_written_stops_the_build(tmp_path, monkeypatch):
    """FAILS IF a page could name the home card where its write left no file."""
    monkeypatch.setattr(_pages, "_og_home_card", lambda path, **_kw: None)
    with pytest.raises(ValueError, match="home.png was not written"):
        _pages.emit_pages(tmp_path, BASE, surveys_meta={}, survey_docs={}, station_docs={},
                          collections={}, bundle_formats={}, survey_extent={}, survey_coll={})


def test_a_collection_with_no_card_of_its_own_names_the_home_card(tmp_path):
    _pages.emit_pages(tmp_path, BASE, surveys_meta={}, survey_docs={}, station_docs={},
                      collections={"bare": {"title": "Bare"}}, bundle_formats={}, survey_extent={},
                      survey_coll={})
    page = (tmp_path / "pages" / "collections" / "bare.html").read_text(encoding="utf-8")
    url = f"{BASE}/data/pages/og/home.png"
    assert f'<meta property="og:image" content="{url}">' in page
    assert f'<meta name="twitter:image" content="{url}">' in page
    assert (tmp_path / "pages" / "og" / "home.png").is_file()


# The maps that show one survey's stations, and so read the fine coastline. The survey card's inset
# shows the whole continent, so that card reads both.
_FINE_MAPS = {"station-grid zoom", "survey card"}


def _every_map(out):
    """Every map a page or a card draws, as {name: bytes}, for one made-up survey off the coast."""
    cardmod, pages = _cards_module(), _pages
    out.mkdir()
    pts = [(128.0 + 0.1 * n, -34.0 - 0.1 * n, "BBMT") for n in range(9)]
    members = {"A": [pt[:2] for pt in pts], "B": [(140.0, -30.0)]}
    cardmod._og_card(out / "survey card", colours=_COLOURS, kind="SURVEY", title="Bight", subtitle="9 stations",
                     region_year="", period_line="", points=pts)
    cardmod._og_collection_card(out / "collection card", colours=_COLOURS, kind="COLLECTION", title="Bight",
                                facts_line="2 surveys", taxonomy_line="", coverage_line="",
                                member_labels=["A", "B"], member_points=members)
    for name, kind, title in cardmod._HUB_CARDS:
        cardmod._og_hub_card(out / f"{name} hub card", colours=_COLOURS, kind=kind, title=title,
                             lines=cardmod._HUB_CARD_LINES[name], counts_line="2 surveys",
                             stations=pts)
    cardmod._og_home_card(out / "home card", colours=_COLOURS, stations=pts)
    maps = {path.name: path.read_bytes() for path in out.iterdir()}
    for name, svg in (("station-grid zoom", pages._footprint_svg(pts)),
                      ("survey page locator", pages._minimap_svg(pts, compact=True)),
                      ("shared hub outline", pages.au_outline_defs(230)[0]),
                      ("collection map", pages._collection_scatter(["A", "B"], members, "T"))):
        maps[name] = svg.encode("utf-8")
    return maps


def test_only_a_map_of_one_surveys_stations_reads_the_fine_coastline(tmp_path, monkeypatch):
    """With the fine coast swapped for a marker, the station maps change and every map of the whole
    continent keeps its bytes. With the schematic one marked, those maps change in their turn, which
    shows that the comparison would see it.

    FAILS IF a map of the continent takes up the fine coast, or a station map goes back to the
    schematic one."""
    import _au_coast_fine as fine
    import _au_outline as au
    # At sea in both outlines, so that a map which draws it shows land where it had none.
    marker = [(126.0, -36.0), (131.0, -36.0), (131.0, -34.4), (126.0, -34.4), (126.0, -36.0)]
    plain = _every_map(tmp_path / "plain")
    assert len(plain) == 9 and _every_map(tmp_path / "again") == plain

    def changed(name):
        return {key for key, drawn in _every_map(tmp_path / name).items() if drawn != plain[key]}
    with monkeypatch.context() as patch:
        patch.setattr(fine, "COAST_FINE", (marker,))
        assert changed("fine") == _FINE_MAPS
    monkeypatch.setattr(au, "COAST", (*au.COAST, marker))
    assert changed("schematic") == set(plain) - {"station-grid zoom"}


@pytest.mark.skipif(not _WORKFLOW.is_file(),
                    reason="engine image build: workflow tree not shipped "
                           "(designed topology; the CI guards are pinned from the checkout workflows)")
def test_the_card_pins_run_on_a_pull_request():
    """The PR gate enumerates its test files by name, so a file that is not listed runs only on a
    push to main and on the image build. This file holds the whole card surface: the panel
    geometry, the column, the two lockups, the kind label, the counts the hubs state and the refusal
    a build makes when it cannot draw. A regression in any of those reaches a reviewer as a rendered
    card, which is exactly what nobody re-renders while reading a diff."""
    steps = re.split(r"\n(?=      - name: )", _WORKFLOW.read_text(encoding="utf-8"))
    subset = [s for s in steps if "PR gate subset" in s.split("\n")[0]]
    assert len(subset) == 1, [s.split("\n")[0] for s in steps]
    listed = set(re.findall(r"tests/(test_\w+\.py)", subset[0]))
    assert Path(__file__).name in listed, \
        f"{Path(__file__).name} is not in the PR-gate subset, which lists {len(listed)} files"
