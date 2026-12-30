# Portal internals

The portal ships its markup, its stylesheet and its scripts to every visitor, so a comment in those
files is part of the download. The house rule keeps a comment there to the constraint it states, in
one or two sentences; where the reasoning behind a constraint runs longer than that, the reasoning
lives here and the file carries the constraint and a pointer to this page.

This is a reference for someone editing the portal, not a description of the served data. Each
section is one shipped file, and each entry under it is one note, in the order the file carries
them. Nothing here is a contract: the machine-readable surfaces are in the rest of this Reference
section, and the pins named in these notes are the authority on the behaviour they hold.

## portal/index.html

#### The token block is DUPLICATED verbatim in every portal page

```text
The token block is DUPLICATED verbatim in every portal page and in engine/extract/_pages.py's
sheet: one block on :root, the AuScope house style and the portal's one appearance. No stylesheet
declares a second block, a data-theme selector or a prefers-color-scheme query, and no script
chooses an appearance (tests/test_one_appearance.py). A browser that still holds the retired
"ausmt_theme" localStorage entry is unaffected: no script reads the key, so the page paints the
house style from its stylesheet alone, with nothing to flash. Roles, not colours, name the
tokens: --bg is the page ground; --surface the header, footer, rail, drawer, dialogs and cards;
--surface-2 inputs, inactive tabs, chips and raised rows; --line rules and borders; --text,
--muted and --heading the three inks; --accent links, the active tab, selection and focus rings,
with --accent-ink for text on it. A card on the page ground (the About and Releases cards, the
survey cards and the compact survey list, every card on add-survey.html) takes a --line border, a
4px radius and --shadow. The data-type ramp (--lpmt, --bbmt, --amt, --gds) is declared in the same
block; it is a data encoding, not chrome. Pinned by tests/test_theme_tokens.py.
```

#### --no is rendered as TEXT on --surface and --surface-2

```text
--no is rendered as TEXT on --surface and --surface-2. The house style's #EA1E31 reads 4.44:1 on white and 3.99:1 on
--surface-2, a hair under the 4.5:1 floor for small text, so a status that matters is never carried
by the colour alone (every status chip and indicator also carries a glyph or a word).
```

#### Three-zone header

```text
Three-zone header. The side zones must take equal ZERO-basis shares (flex:1 1 0, min-width:0) or
each grows with its own content and the centred tabs land at a different x per view; pinned by
tests/test_header_geometry_parity.py.
```

At 900px and narrower every surface that wears the chrome (this page, about.html, add-survey.html,
brand.html, releases.html and the pages `engine/extract/_pages.py` emits) replaces the three zones
with one phone row: one rule block, `PHONE_HEADER` in `portal/tests/chrome_contract.py`, carried
verbatim by all six and placed after the base rules it overrides. The row is 52px tall plus the top
safe-area inset, with the AuScope mark and AusMT's name at left and the tabs at right as 44px
targets; the tagline zone and the About control are hidden. The map page's Map tab is a button,
and the block hides that button only while it carries `.active`, which `setView` in `main.js` gives it
on the map view and takes from it on the Surveys and Collections views (and `openCollectionPage` on a
collection's page). Off the map the tab is the phone's way back to it: at 375 x 812 on `#/surveys` and
`#/collections` it measured 44 x 44 at 165 to 209 across, hit-tested to itself, and a tap returned to
the map view, where it is hidden again. Before, those views had no Map control on a phone. The static
pages keep Map, Surveys and Collections. Its header, nav and tab selectors carry a `:root` prefix so that they tie
on specificity with the pages sheet's `header.site` rules and source order decides. At 360px and
narrower the three static-page tabs do not fit beside the name, so the nav scrolls sideways inside
itself rather than pushing the page wider. Measured in headless Chrome: 52px tall at every width
from 320px to 900px, 57px from 901px; at 375px the three tabs end at 367px against the 8px right
padding. `tests/test_header_geometry_parity.py` and `tests/test_header_vertical_geometry.py` pin the
block on every surface; the zone rules they compare are the base rules, read with the media blocks
set aside.

#### The identity zone is the AuScope mark and AusMT's name

```text
The identity zone is the AuScope mark and AusMT's name on every surface: the brand kit's
vector icon, vendor/auscope/auscope-mark.svg, 36px square, then the name set at the AuScope logo's own proportions scaled to that mark. The
zone's 12px gap is the logo's gap from mark to text, the 24.5px name has a cap height 0.48 of the
mark, and "Aus" is set at 900 against "MT" at 300, tracked at .02em, as "Au" is heavy against "Scope". The name's
line-height is 1, so its line box is its font size and the 36px mark sets the zone's height, short
of the tabs' 40px floor: from 761px of viewport up the header is 57px. The block sits in the
zero-basis .hleft zone without moving the centre tabs. Pinned by tests/test_header_geometry_parity.py
and tests/test_header_vertical_geometry.py.
```

#### The wordmark's family leads with Calibre

```text
The wordmark's family is 'Calibre' over the --sans token. Calibre is AuScope's typeface, and
AuScope's licence covers its use on this site; no sheet declares an @font-face for it and nothing
names a font file, so until the face is served a reader without it installed sees the --sans stack
the rest of the page is set in. Pinned by tests/test_theme_tokens.py, on every page and on the
engine's sheets.
```

#### The right zone is the tagline, on one line

```text
The right zone is the tagline, "Magnetotelluric Data Discovery & Access", at 14px in --muted, on
one line. The zone is zero-basis, so a nowrap line wider than the zone would spill out of its left
edge and paint over the centre zone's right end, all of the About control and the end of the
Collections tab. The tagline also takes min-width:0, overflow:hidden and text-overflow:ellipsis, so
where the zone is narrower than the line it ends in an ellipsis inside the zone. Measured in Chrome
with the fallback stack, that band ran up to 976px of viewport; at 900px and narrower the phone row
hides the tagline, so the band now starts at 901px. Stated character-identically on every surface; pinned by
tests/test_header_geometry_parity.py and tests/test_header_vertical_geometry.py.
```

#### The ACTIVE view is filled with --accent and lettered in --accent-ink ...

```text
The ACTIVE view is filled with --accent and lettered in --accent-ink: white on Royal Blue
     (13.14:1), above AA. Every view
     control keeps a 40px click target. Inactive buttons read as buttons, not muted links.
The static header and this one must agree on the container's wrap mode: nowrap and wrap hand
     zero-basis flex children different resolved widths. Pinned pairwise by
     tests/test_header_geometry_parity.py.
```

#### The AuScope and NCRIS lock-up, bottom right of the MAP: a screenshot ...

```text
The AuScope and NCRIS lock-up, bottom right of the MAP: a screenshot carries no header and no
footer, so this is the attribution that travels with the image. It is the brand kit's colour PNG on
the light basemap, 44px tall with the width following the artwork,
and its inset equals its own height, the style guide's breathing space; that corner holds nothing
else: the attribution control sits top right and the legend bottom left. It draws at 80 percent
opacity, opacity:.8 exactly, the one change permitted on it: the file keeps its own colours,
with no filter, tint or blend. pointer-events:none and a z-index below Leaflet's control and popup
layers keep it out of hit testing, and the legend stacks above it. The lock-up is about 260px wide,
so a narrow map brings the expanded legend to it: measured with the rail open, the legend overlaps
the lock-up's left end from 761px to about 852px of viewport, and the clear space against the
legend holds from about 897px. Below 900px the lock-up is not drawn, so the two never meet. The
map page's footer carries no lock-up of its own.
```

#### The map's attribution, collapsed to one glyph

```text
The map's attribution, collapsed to one glyph in Leaflet's top-right corner, which leaves the
bottom-right to the AuScope and NCRIS lock-up and its clear space. The credit is a licence term and
stays with the map, because only the layer that is drawing knows which provider to name, and the
240px cap keeps the opened text clear of the legend at 560px of map. Shared character for character
with add-survey.html; pinned by tests/test_map_attribution.py.
```

Under a coarse pointer the glyph stays a 20 x 20 drawing but hit-tests as 44 x 44: the line after the
control's rule set gives the glyph `position:relative` and an empty `::after` at `inset:-11px -11px
-15px -15px`. The inset is taken from the glyph's padding box, inside its 1px border, so the box is 44px
each way, and it stops at the map's top and right edges, 10px from the glyph, where the map's own clip
would otherwise cut it short. Measured in the Claude desktop browser pane at 375 x 812 (a coarse
pointer): the glyph draws at 345 to 365 across and 62 to 82 down, and `elementFromPoint` returns it from
331 to 374 across and 52 to 95 down, against 345 to 363 and 62 to 80 before. add-survey.html carries the
same line (`tests/test_map_attribution.py`); `tests/test_phone_chrome.py` pins the arithmetic.

#### flex-shrink:0 is load-bearing: #filterPane is a column flex, so a tall ...

```text
flex-shrink:0 is load-bearing: #filterPane is a column flex, so a tall mode pane squashes this
control, and .seg clips its overflow, so it collapses silently to its 2px borders and leaves the
rail a one-way door into Select and download.
```

#### The tree fills the rail's remaining height and scrolls INTERNALLY; the ...

```text
The tree fills the rail's remaining height and scrolls INTERNALLY; the rail must NOT gain a second
outer scrollbar. The flex chain that allows it (each ancestor min-height:0) is on #browseMode and
treeSection below.
```

#### Disclosure carets are a separate click target inside each label row ...

```text
Disclosure carets are a separate click target inside each label row, and the handler preventDefaults
so the label never activates its checkbox. .coll and .treegroup are shared between .tree and
.collgroup.
```

#### The three link sites must be given the site accent, or they take the ...

```text
The three link sites must be given the site accent, or they take the UA's own link blue and go
purple once followed. :visited is stated explicitly, because an identifier
is not consumed by being clicked.
```

#### min-width is plots.js's design width (W=372), so the modal svg can ...

```text
min-width is plots.js's design width (W=372), so the modal svg can never render narrower than the
drawer's and shrink its axis text; the svg's matching viewBox keeps the aspect ratio at width:100%.
```

#### FOUR across at the cap and at a plain 1500px viewport, never a fifth ...

```text
FOUR across at the cap and at a plain 1500px viewport, never a fifth: the 352px floor packs four
into 1460px of grid content. The floor is min(352px,100%) because a bare minimum cannot shrink and
a 375px phone would scroll sideways.
```

#### One footer, three regions: the MTCAT link LEFT, the AuScope ...

```text
One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the page's
status RIGHT. THIS IS THE MASTER RULE SET, carried character for character by every other portal
document and by engine/extract/_pages.py's _CSS, so nothing here may be tuned for one page. The
equal zero-basis side zones and the two queries on the FOOTER's own content width are load-bearing;
the right zone is a row of its own so what it holds sits against the right edge: here the live
counts alone, and on every page without the big map the AuScope and NCRIS lock-up, after the
status where the page has one. This page declares no .orglockup rule, because its footer draws no
lock-up; the map's corner carries it. The footer carries no control. Pinned by
tests/test_footer_regions.py.
```

#### The hand-off snackbar sits ABOVE #toast so the two can coexist (a ...

```text
The hand-off snackbar sits ABOVE #toast so the two can coexist (a hand-off can follow an export
toast within its dwell). It carries at most one action button; it never carries a progress bar.
```

#### This sheet must carry NO rule for .introoverlay, .intropanel ...

```text
This sheet must carry NO rule for .introoverlay, .intropanel, .introclose, .introhero, .introtiles,
.introtile or .introtour, and no element here may carry those ids or classes; pinned by
tools/interaction_test.js.
```

#### --- guided tour spotlight (tour.js) --- The dim is JS-driven (tour.js ...

```text
--- guided tour spotlight (tour.js) ---
The dim is JS-driven (tour.js TOUR_DIM): on a targeted step the backdrop stays TRANSPARENT and the
     spot's box-shadow supplies it, so the element shows through the cutout. z-order backdrop 3000 <
     spot 3001 = leader < card 3002.
```

#### ===== map page and sidebar structure ...

```text
===== map page and sidebar structure ==============================================
Wrapping the rail sections in two containers costs them aside.filters' column gap, so it is
     restored here.
```

#### The Browse pane and its tree section are the flex chain that lets #tree ...

```text
The Browse pane and its tree section are the flex chain that lets #tree flex-fill and scroll
internally: each level needs min-height:0 to shrink below its content, or the tree pushes the rail
into an outer scrollbar instead.
```

#### width:36px!important must beat BOTH the 363px base rule and the inline ...

```text
width:36px!important must beat BOTH the 363px base rule and the inline width the resizer writes,
     which is not !important.
Anchored BOTTOM-right (margin-top:auto pushes it past the flex-filling pane and tree). The rail
     itself never scrolls, so it stays visible.
```

#### The four TYPE rows are real toggle BUTTONS proxying the rail's ...

```text
The four TYPE rows are real toggle BUTTONS proxying the rail's #typeBoxes checkboxes (main.js
toggleLegendType), so the UA chrome is stripped back to the .legrow look and the affordances a
control owes are added.
```

#### The metric scale bar, re-parented out of the Leaflet corner (main.js ...

```text
The metric scale bar, re-parented out of the Leaflet corner (main.js buildScaleBar) under its OWN
class, so the legend's dot and parenting pins are untouched. position:static undoes Leaflet's
absolute corner placement.
```

#### text-shadow:none is the point: Leaflet ships this control with a WHITE ...

```text
text-shadow:none is the point: Leaflet ships this control with a WHITE text-shadow, a halo the
house style draws around no text. Weight drops to 500 for the same reason.
```

#### Twin of the static collection page's .collmap/.collmark rule ...

```text
Twin of the static collection page's .collmap/.collmark rule (engine/extract/_pages.py). The panel
is capped at the SVG's own width, so the corner the mark is pinned to is the MAP's, not the
column's. The mark is the AuScope pair every header opens with, and the panel behind it is
--map-panel.
```

#### The AuScope mark, then AusMT's name set at the AuScope logo's proportions

```text
The AuScope mark, then AusMT's name set at the AuScope logo's proportions; the tagline is the right
zone's. On this page alone the name sits inside the page's h1, whose clipped remainder carries the
page name for a crawler and a screen reader; the heading still reads "AusMT" and then the rest,
because the heavy "Aus" is a <b> inside the name and changes its weight, not its text. Same markup
on every surface apart from that heading, the Map control (a button here, a link elsewhere) and
the current page's active state; pinned by tests/test_header_geometry_parity.py.
```

#### Surveys and Collections are served as pages, so these two controls are ...

```text
Surveys and Collections are served as pages, so these two controls are LINKS; Map stays a
<button>, because it is the application itself. The ids are unchanged, so the header-parity pins
and the active-state toggles address the same three elements.
```

#### FOUR header items: Map, Surveys, Collections, About

```text
FOUR header items: Map, Surveys, Collections, About. Contributing a survey is reached from About's
own body, which is where a contributor reads what the submission involves; add-survey.html stays
served. index.html?tour=1 is the on-demand way back into the guided tour, which About links.
```

#### The single "Recently added" surface is the surveys-view #recentStrip: a ...

```text
The single "Recently added" surface is the surveys-view #recentStrip: a rail copy would un-hide
it on every view and leak onto Surveys and Collections.
The Collections group renders here as its OWN block, above the tree header. buildTree()
(filters.js) fills #collGroup when the boot data has collections; #collGroup:empty hides it
otherwise.
```

#### Availability is a single-select VIEWING filter beside data type; Level 2 ...

```text
Availability is a single-select VIEWING filter beside data type. The three time-series options
are state.js TS_LEVELS, label for label (tests/test_level_labels.py), filter on ts_access.json
membership and are DISABLED until the index settles (filters.js paintAvailSelect), because the
level filter is never live over data that has not arrived. There is no NetCDF option: the route
table may still carry level1_netcdf (state.js TS_ROUTE_LEVELS), but no control offers it.

"Level 2 (Transfer Functions)" is a catalogue predicate, not a route: it keeps the stations whose
transfer functions AusMT itself serves (filters.js servesTransferFunction), and it is live from
first paint because catalogue.json and surveys.json are phase-1 products. It is there for
completeness beside the time-series levels, so the chooser names every data level AusMT handles,
and it is the slot a Level 3 (Model Inputs and Outputs) option will sit after once survey records
carry model DOI links.

The chooser carries no note beneath it: the option labels name the levels, and what each option
keeps is stated here and on the external archives page (tests/test_level_labels.py).
```

#### Discoverability: these arm the SAME rectangle/polygon draw handlers as ...

```text
Discoverability: these arm the SAME rectangle/polygon draw handlers as the map's top-left
toolbar icons (map.js armDraw); .armed mirrors the shared armedDrawMode both surfaces read.
```

#### The DOWNLOAD block

```text
The DOWNLOAD block. One scope rule, no modes: every count and size reflects the current SELECTION
when one exists, else the filtered corpus, and the scope line states which. Level 2 is served by
AusMT; the time-series rows are hand-offs (/go/ts/ 302s) to the archive that holds the files.
```

#### The rail collapse control toggles the 36px icon rail, its state ...

```text
The rail collapse control toggles the 36px icon rail, its state persisted in localStorage. As the
last rail child with margin-top:auto it stays anchored to the bottom, visible while the tree
scrolls.
```

#### Discovery controls: search, sort, live count, facet chips, a ...

```text
Discovery controls: search, sort, live count, facet chips, a compact-list toggle and
clear-filters, all wired in drawer.js where the state lives. There is deliberately NO sort or
facet for the automated completeness check, which is never a ranking.
```

#### A set year hides every undated survey, which is a SILENT exclusion that ...

```text
A set year hides every undated survey, which is a SILENT exclusion that a title attribute states
only to a reader with a mouse. Last child of the bar and full-width, so it wraps without
breaking the controls' row.
```

#### One wrapping line BELOW the discovery controls, so this reads as a ...

```text
One wrapping line BELOW the discovery controls, so this reads as a shortcut into the grid rather
than a preamble to it. The 30-day build-window rule that decides what it lists is untouched.
```

#### Dim backdrop behind the drawer on the Surveys, Collections and ...

```text
Dim backdrop behind the drawer on the Surveys, Collections and collection views, never the map
view. Click-closes the drawer, and sits beneath the drawer and its resize handle (z-index).
```

#### First-visit welcome popup: role=dialog, focus-managed, closed by Esc ...

```text
First-visit welcome popup: role=dialog, focus-managed, closed by Esc, click-out or "Browse
immediately". "Don't show this again" gates persistence via the localStorage key; ?tour=1 is the
on-demand way back into the tour. The popup offers the tour, browsing straight away and the
dismissal checkbox, and nothing else: the portal has one appearance, so there is no choice to offer
(tests/test_one_appearance.py).
The wget dialog: the command is SHOWN, scrollable, with its run instructions, before anything
lands on a clipboard. Filled and wired by fetchdialog.js showWgetDialog(); the same markup rides every
generated survey page, driven by page-fetch.js.
```

#### Per-platform tabs, the DETECTED platform pre-selected: wget -P ...

```text
Per-platform tabs, the DETECTED platform pre-selected: wget -P <survey>/<level> on Linux, curl
with explicit -o paths elsewhere, so same-named files land in their own directories. The Windows
tab must name curl.exe in full, because PowerShell aliases bare curl away.
role=tab and aria-selected on each button, set by _paintWgetTab alongside the .on class: a
tablist of plain buttons is an ARIA contract the assistive layer cannot read.
```

#### LEFT

```text
LEFT. The machine-readable MTCAT link, the same document from every page on both surfaces. Its
text is "MTCAT JSON" with the leaves-the-site arrow, because it hands over a JSON document rather
than another page; the href and the title are kept verbatim.
```

#### CENTRE

```text
CENTRE. Who enables AusMT, then the licence note. The organisation's name is the one link in the
line, opening https://www.auscope.org.au in a new tab with rel="noopener noreferrer"; the address
is never printed, so the footer carries one anchor to it and no address as text. The line carries
no copyright clause: the documentation site states the software's, and each survey carries its
own data licence.
```

#### RIGHT

```text
RIGHT. The live counts, and nothing after them: the footer names no data build. One SHELL, a
contextual SLOT: #footerCounts is the same element in the same place on every view and
#countSlot's content is what changes (filters.js updateCounts); the markup here is the MAP form.
The map page's footer carries no lock-up, because the map's corner does. The footer carries no
control.
```

#### PROGRESS BELONGS TO THE BROWSER: the 302 hands the bytes ...

```text
PROGRESS BELONGS TO THE BROWSER: the 302 hands the bytes browser-to-archive, CORS forbids an
in-page fetch of the payload, and a multi-GB Blob would be a proxy in disguise. So this page carries
no progress bar, no download-manager panel and no completion claim.
```

### index.html stylesheet

#### tokens, header and map chrome

```text
The token block on :root, DUPLICATED verbatim in every portal page and in the engine's sheet. See
       docs: portal internals, index.html.

--lpmt, --bbmt, --amt and --gds MUST equal src/state.js TYPE_COL byte-for-byte: a legend swatch and its
       map dot are one claim held in two files. Pinned by tests/test_type_palette_separability.py.

--no is rendered as TEXT on --surface and --surface-2. See docs: portal internals, index.html.

Three-zone header. The side zones must take equal ZERO-basis shares (flex:1 1 0, min-width:0) or each
     grows with its own content and the centred tabs land at a different x per view; pinned by
     tests/test_header_geometry_parity.py. See docs: portal internals, index.html.

The AuScope mark is 36px square; the name is set at the AuScope logo's proportions in 'Calibre' over
     --sans. See docs: portal internals, index.html.

The heading wraps the wordmark and takes no type of its own, so the identity block measures as it
     does on every other surface; the page name is clipped.

The tagline sits on one line and ends in an ellipsis inside its zone where the zone is narrower. See
     docs: portal internals, index.html.

The ACTIVE view is filled with --accent and lettered in --accent-ink, and every view control keeps a
     40px click target. See docs: portal internals, index.html.

Two of these controls are links and one is a button, so they take the same box, token and active
     look and read as one control group.

The MTCAT link lives in the footer's bottom-left; the footer's flex gap handles its spacing.

Mute the basemap only: station overlays render outside the tile pane, so they keep full colour.

The AuScope and NCRIS lock-up, bottom right of the MAP, 44px tall, inset by its own height and drawn
     at 80 percent opacity. See docs: portal internals, index.html.

The map's attribution, collapsed to one glyph in the top-right corner. See docs: portal internals,
     index.html.

flex-shrink:0 is load-bearing: #filterPane is a column flex, so a tall mode pane squashes this control,
     and .seg clips its overflow, so it collapses silently to its 2px borders and leaves the rail a one-way
     door into Select and download. See docs: portal internals, index.html.

The tree fills the rail's remaining height and scrolls INTERNALLY; the rail must NOT gain a second
     outer scrollbar. The flex chain that allows it (each ancestor min-height:0) is on #browseMode and
     treeSection below. See docs: portal internals, index.html.

Disclosure carets are a separate click target inside each label row, and the handler preventDefaults so
     the label never activates its checkbox. See docs: portal internals, index.html.

With no collections in the boot data this stays empty, and :empty removes it so no gap remains.

Reuses the drawer's Related-products tile language verbatim: the whole tile is the action.

.armed: a draw button reflecting the shared armedDrawMode (its tool is live) - matches the accent
     active look of .primary / .seg button.on, so it reads as "currently on".

```

#### drawer

```text
drawer

Dim backdrop behind the drawer, never on the map view. Its z-index sits BELOW the drawer (1100) and
     its resize handle (#drawerResizer, 1101), so the resizer keeps working.

Tiles reuse .prod/.prodgrid verbatim. An UNRECORDED level stays visible as .prod.dis with a HOLLOW
     dot, so the six-slot chain keeps its shape on every survey.

The three link sites must be given the site accent, or they take the UA's own link blue and go
     purple once followed. See docs: portal internals, index.html.

Links inside .meta tables must be given the site accent, or they fall back to the UA default link
     blue.

Self-hosted identifier logos (ORCID next to an investigator, ROR next to an organisation) - small,
     baseline-aligned, non-shrinking; vendor pngs are same-origin (CSP-safe).

The accent, like every other in-drawer link, and not word-break:break-all material.

Tab strip reuses .seg; six tabs need a tighter type scale and horizontal scroll safety on narrow drawers

The expand affordance is SECTION-level: .plotexp rides the "Response functions" heading row and
     never sits inside a .ptitle.

Full-station RESPONSE modal, closing on Esc, click-out or the button. The panels reuse
     .plot / .ptitle / .psubline.

The modal content column is CAPPED, not viewport-filling: plots.js puts .plotmodal-capw on the box,
     so this rule IS the cap (about 760px, 92vw ceiling).

min-width is plots.js's design width (W=372), so the modal svg can never render narrower than the
     drawer's and shrink its axis text; the svg's matching viewBox keeps the aspect ratio at width:100%. See
     docs: portal internals, index.html.

```

#### drawer density and stewardship

```text
===== drawer density, Station summary, screening indicators, record stewardship =====

Screening indicator list: glyph, label and state word, so a colour-blind reader sees the word too.

The completeness ramp is dot material, not a text colour, so it rides the dot and the value stays
     plain readable text.

FOUR across at the cap and at a plain 1500px viewport, never a fifth: the 352px floor packs four into
     1460px of grid content. See docs: portal internals, index.html.

The card title is a real link, so it must not take the browser's link colour: the heading keeps the
     body colour and the link says so on hover.

Absence markers use neutral --muted, not amber --part: absence is ordinary, and amber is reserved
     for genuine attention. 12px is the size floor.

The LOADING state a section shows while its heavy product is still in flight. Deliberately quiet
     and NOT an absence marker, which is the muted --prov styling above.

One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the status
     RIGHT. See docs: portal internals, index.html.

The hand-off snackbar sits ABOVE #toast so the two can coexist (a hand-off can follow an export toast
     within its dwell). It carries at most one action button; it never carries a progress bar. See docs:
     portal internals, index.html.

At 900px and narrower the three zones give way to the one phone row (PHONE_HEADER in
       portal/tests/chrome_contract.py): the mark and the name at left, the tabs at right.

```

#### left panel, selection and collection

```text
--- left panel, selection, drawer and collection ---

#tree flex-fills on every view; body.tree-tall is still toggled by main.js and is inert here.

The org NAME is the ROR link, given the accent colour so the <a> reads as a link.

This sheet must carry NO rule for .introoverlay, .intropanel, .introclose, .introhero, .introtiles,
     .introtile or .introtour, and no element here may carry those ids or classes; pinned by
     tools/interaction_test.js. See docs: portal internals, index.html.

```

#### guided tour spotlight

```text
--- guided tour spotlight (tour.js) --- The dim is JS-driven (tour.js TOUR_DIM): on a targeted step the
     backdrop stays TRANSPARENT and the spot's box-shadow supplies it, so the element shows through the
     cutout. See docs: portal internals, index.html.

The card must be a CONSTANT size and centred position on EVERY step: _tourCardBox centres via
     (viewport - offsetWidth/offsetHeight)/2, so a variable size shifts it off centre.

Primary advance button (Next/Done): accent fill with --accent-ink text, the active tab's pair.

```

#### filter controls

```text
--- year range, downloadable-only, go-to-place, recently-added ---

ONE wrapping line, capped with the grid and the discovery bar so all three line up.

```

#### map page and sidebar structure

```text
===== map page and sidebar structure ============================================== Wrapping the rail
     sections in two containers costs them aside.filters' column gap, so it is restored here. See docs:
     portal internals, index.html.

The Browse pane and its tree section are the flex chain that lets #tree flex-fill and scroll
     internally: each level needs min-height:0 to shrink below its content, or the tree pushes the rail into
     an outer scrollbar instead. See docs: portal internals, index.html.

width:36px!important must beat BOTH the 363px base rule and the inline width the resizer writes, which
     is not !important. See docs: portal internals, index.html.

The drawer's resize handle is parented to .content, NOT to #drawer, whose innerHTML drawer.js
     rewrites on every open; parented there it would be wiped.

The data-type dots read the live --lpmt/--bbmt/--amt/--gds tokens; no hard-coded colours here.

The four TYPE rows are real toggle BUTTONS proxying the rail's #typeBoxes checkboxes (main.js
     toggleLegendType), so the UA chrome is stripped back to the .legrow look and the affordances a control
     owes are added. See docs: portal internals, index.html.

The metric scale bar, re-parented out of the Leaflet corner (main.js buildScaleBar) under its OWN
     class, so the legend's dot and parenting pins are untouched. See docs: portal internals, index.html.

text-shadow:none is the point: Leaflet ships this control with a WHITE text-shadow, a halo the
     house style draws around no text. See docs: portal internals, index.html.

Collapsible ONLY on small widths. On desktop the body is always shown and the toggle hidden, so a
     narrow-built legend can never get stuck collapsed with no way to expand it.

```

#### discovery, collections and feature card

```text
===== discovery controls, compact list, collections landing, feature card =========

auto-FILL, not -fit: with one collection the card keeps its half-width column instead of stretching
     full-bleed.

Half-width cards clamp the abstract; the full text lives on the collection page itself.

Collection DETAIL two-column hero: abstract left, footprint scatter right on wide screens, single
     column on narrow.

Twin of the static collection page's .collmap/.collmark rule (engine/extract/_pages.py). The panel is
     capped at the SVG's own width, so the corner the mark is pinned to is the MAP's, not the column's. See
     docs: portal internals, index.html.

The SVG is inline, so without this its line box leaves a 3px descender gap and the panel's bottom
     edge stops being the MAP's. The static page's sheet blocks its own the same way.

```

#### phone and touch

Every rule in this part of the sheet sits inside a media query, so a desktop window with a mouse
renders exactly what it rendered before. `tests/test_phone_chrome.py` pins each rule and pins that
none of them leaks into a base rule.

**Coarse pointer.** `@media (pointer:coarse)` gives every control a finger is expected to hit a
floor of 44px in both directions: the data-type rows (`.typegrid label`), the collection rows
(`.collgroup .coll`), every segmented control (`.seg button`, which covers Browse and Select and the
drawer's tabs), the Leaflet zoom and draw controls (`.leaflet-touch .leaflet-bar a`), the legend's
toggle and rows, the drawer's close control, the plot expand control and the footer links. The map's
attribution glyph takes its 44px as a hit area beside the control's own rules (see the map's
attribution, above). On a
375 x 812 phone these measured 13 x 13 (the checkboxes), 27px (Browse and Select), 30 x 30 (zoom and
draw), 154 x 20 (legend rows), 34 x 28 (drawer close), 84 x 27 (drawer tabs) and 21 x 18 (plot expand)
before the floor (`AusMT_2026/mobile-audit/measurements.json`, `tap_targets_wxh`).

* A footer link is inline, where `min-height` does nothing, so under a coarse pointer it becomes an
  inline flex box.
* The draw toolbar's icons are cells of one 30px sprite strip. A 44px button would show the
  neighbouring cells, so the button pads 7px and draws its sprite in the content box only; the
  armed tool's Cancel and Finish row moves out to clear the wider toolbar.
* The text inputs and selects (`#find`, `#availSel`, `#surveySearch`, `#sortSel`, `#yearFrom`,
  `#yearTo`) are 16px. iOS Safari zooms the page when a smaller input takes focus; they were 12.5px
  to 13px. The /surveys controls in `engine/extract/_pages.py` take the same 16px.

**The phone layout: a map under a bottom sheet.** At 900px and narrower the map page is one screen
tall (`body{height:100dvh}`) and the map fills it under the 52px header. The panel sits in
`<section class="sheet" id="sheet">`, a `position:fixed` box at the bottom of the screen that is as tall
as its full height and is moved down by `transform:translateY()` until only the current snap height
shows. Three snap heights are selected by `data-snap`: `peek` (120px plus the bottom safe-area inset:
the handle, the counts and the Browse and Select control), `half` (`50dvh`, the default) and `full`
(`100dvh` less the 52px header and the top inset). A spacer (`.sheet::after`) fills the part of the
sheet below the screen's edge, so the panel, which takes the rest of the column, is exactly as tall
as the part that shows and scrolls inside it; Browse and Select (`#modeSeg`) is sticky at its top.
Without a script the sheet stays at half and scrolls, which is the whole no-JS behaviour. The sheet
holds, in order, the handle (`#sheetHandle`, a 44px button), the peek row (`#sheetPeek`, which takes
the counts on the phone layout), the Back bar (`#sheetBack`, shown only while the drawer is the
sheet's host) and the panel. Above 900px the wrapper is `display:contents` and its own parts are
`display:none`, so the panel stays a flex child of `main` and the desktop layout is the same box for
box: at 1280 x 800 a headless Chrome screenshot of the page is pixel identical with and without
the sheet.

Measured in the Claude desktop browser pane (Chromium emulating a 375 x 812 touch phone) on the
interaction fixture: header 0 to 52, map 52 to 812, the sheet at half from 406 with its handle 406 to
450 and the panel 457 to 812, the document 375px wide. The closed drawer is clipped by
`.content{overflow:hidden}`; without that it widened the layout viewport to 758px and the phone
zoomed the whole page out.

**The tablet card.** From 761px to 900px the sheet is a card 420px wide, 16px in from the left and the
bottom, with a 14px radius, so the map shows beside it; its full height is 32px less. The card does not
slide: its bottom stays 16px above the screen's edge and it takes the snap height as its own
(`height:var(--sheet-snap)`, `transform:none`, the transition on height), so it carries no spacer
(`.sheet::after{display:none}`) and clips its content to the radius. A card moved down by
`translateY` like the phone sheet ran off the screen: at 768 x 1024 its bottom edge measured 1828 at
peek and 1436 at half. Measured in the same pane at 768 x 1024 and at 800 x 1024, the card spans 16
to 436 across with its bottom edge at 1008 and a 14px radius at every snap: peek 888 to 1008, half 496
to 1008, full 68 to 1008.

At full the card covered Leaflet's zoom control in the map's top-left corner: at 768 x 1024 the zoom
buttons measured 12 to 42 across and 64 to 124 down, and `elementFromPoint` at their centres returned the
card's handle. In the card band `sheet.js` therefore moves the zoom control to the top-right corner
(`sheetPlaceZoom`, through Leaflet's own `setPosition`), where Leaflet stacks it under the attribution
glyph, and moves it back on leaving the band; the draw toolbar, the corner's other control, is not drawn
at these widths. Measured at 768 x 1024 the glyph sits at 738 to 758 across and 62 to 82 down and the
zoom buttons at 726 to 756 across and 94 to 154 down (800 x 1024: 758 to 788), and `elementFromPoint` at
each button's centre returns that button at peek, half and full. The credit opened pushes the zoom
control down rather than covering it (credit 62 to 102, zoom from 112). On a phone and above 900px the
control stays top left. The legend moves to
the bottom right at 900px and narrower, and on a phone it sits above the peek height. The map's
attribution control keeps its top-right corner: the sheet is anchored to the bottom edge and rests
at peek or half below it, and at full it covers the whole map, the credit with the dots
(`tests/test_map_attribution.py`).

**The drawer in the sheet.** On the phone layout the sheet hosts the drawer in place of the
filters: `.sheet[data-host="drawer"]` hides the peek row and the panel and shows the Back bar and
`#drawer`, which inside the sheet is `position:static` with no slide and no width of its own. Its plots
are `max-width:100%; height:auto`, so the 372px design width scales to the sheet. The welcome and
fetch dialogs are fixed above the sheet.

**The footer's contents.** On the phone layout the map page's footer leaves the screen while the
map is the active view (`body:has(#navMap.active) footer{display:none}`) and its contents ride the
sheet: the panel ends with `#sheetFoot`, holding an About link, the MTCAT link and the AuScope line
exactly as the footer writes them, each link a 44px target. The header hides About at these widths,
so on the map view this link is the phone's route to About. The sheet is not drawn on the Surveys and
Collections views (`.sheet:has(> #filterPane.hidden)`), so there the footer stays, and its own About
link (`<a class="fabout">`, below) is the route to About; `footer a.fabout{display:inline-flex}` keeps
the coarse-pointer 44px floor that `.fabout`'s inline display would drop. At 375 x 812 on `#/surveys`
and `#/collections` the footer measured 682 to 812, its About link 44 x 44 at 126 across and 690 down,
hit-testing to itself, and the document stayed 375px wide; before, neither the footer nor the sheet
was drawn there and no About link could be reached. `tests/test_footer_regions.py` pins the phone
form; every other surface keeps the constant footer.

**About in the static footers.** The phone header hides About on every surface, so each footer
whose page carries About in its header (`add-survey.html`, `brand.html`, `releases.html`, every
page `engine/extract/_pages.py` emits and, for its Surveys and Collections views, `index.html`) ends its left zone with `<a class="fabout">` to the header
link's own address. `.fabout{display:none}` hides it above 900px, and inside `@media
(max-width:900px)` it is drawn inline, 18px after the MTCAT link (the footer's own column gap). The
About page marks its header link active and is the page the link would open, so its footer carries
none; neither does the not-found page, whose header has no About. `FOOTER_ABOUT_RULES` in
`portal/tests/chrome_contract.py` holds the rule pair, and `tests/test_footer_regions.py` and
`engine/tests/test_index_pages.py` hold the markup. Measured in the same pane at 375 x 812, with the
pages in a 375px frame: on `releases.html`, `brand.html`, `add-survey.html` and a page built from the
engine's own header, footer and stylesheet, the link showed beside MTCAT JSON and hit-tested to
itself, and the document stayed 375px wide; at 901px and 1024px it was not drawn, and the two-row
footer stayed 57px tall at 800px, 900px, 901px and 1024px.

**The /surveys controls on a phone.** On the engine's /surveys page each control is a label
holding its select, laid out in a wrapping flex row; a flex item's floor is its content, so a select
as wide as its longest option pushed the page sideways (the Organisation select reached 474px on a
375px screen, `surveys_page_375` in the measurements file). At 760px and narrower each label takes
`min-width:0` and `max-width:100%` and each select `max-width:100%` (`_INDEX_CSS` in
`engine/extract/_pages.py`). Measured in headless Chrome on a page built from that sheet with a
591px-wide option: the document is 375px wide at 375px and 320px at 320px, against 591px without
the rule; from 761px nothing changes.

**No drawing on a phone.** At 900px and narrower the Leaflet draw toolbar
(`.leaflet-draw.leaflet-control`) is not drawn, and neither are the Select pane's own Draw rectangle
and Draw polygon buttons (`#drawRect`, `#drawPoly`): drawing a polygon with one finger is the selection
model the phone layout replaces with "Select what's in view", a tap that toggles a station and the
selection list (see the phone selection, under `filters.js`). The buttons' row is hidden by
`.selbox .btnrow:has(> #drawRect)`, a rule of its own so a browser that cannot read `:has()` drops only
that rule and still hides the two buttons. This is CSS only: the buttons, `armDraw` and the toolbar
are untouched above 900px. The pane keeps Select all filtered, and its Clear selection drops " &
shapes" from its name (`.deskonly`). On the phone layout the pane also shows the in-view row and the
selection list (`.phonesel`), which are `display:none` above 900px, so the desktop pane draws exactly
what it drew.

**Safe areas.** Every page the portal ships and every page the engine emits declares
`viewport-fit=cover`, so a phone draws the page under its rounded corners, notch and home indicator
and reports their size through `env(safe-area-inset-*)`. Every surface with a footer carries one rule
for it, the same text everywhere (`SAFE_AREA` in `portal/tests/chrome_contract.py`): under a coarse
pointer the body pads its sides by the side insets and the footer pads its bottom to the larger of
its own 7px and the bottom inset. Where a screen has no inset `env()` resolves to 0px, so nothing
moves.

## portal/about.html

#### Search snippet and link preview

```text
Search snippet and link preview. The description is this page's OWN lede, word for word: an
invented summary is a second wording of the page that nobody maintains. Preview crawlers resolve
nothing relative, so og:url and og:image are absolute.
```

#### Uniform chrome: the three-zone header below is index.html's, so About ...

```text
Uniform chrome: the three-zone header below is index.html's, so About carries the same chrome as
the portal: the AuScope mark and AusMT's name at the left, the tabs and About in the centre, the
tagline at the right. This page is STATIC, so the centre items are links rather than app buttons;
the sticky positioning is shared with the other scrolling pages. The rules are
the shared header rule set, colours in tokens.
```

#### flex-wrap is a term of the header's HEIGHT

```text
flex-wrap is a term of the header's HEIGHT, not a detail of the nav: the three tabs hold a 112px
floor each, so on a narrow viewport a nowrap container keeps them on one row and overruns the zone
instead of stacking. Character-identical on every surface wearing the chrome.
```

#### THE IN-PAGE ANCHOR OFFSET FOLLOWS THE HEADER

```text
THE IN-PAGE ANCHOR OFFSET FOLLOWS THE HEADER. The header is sticky, so an anchor that scrolls its
section to y=0 puts the heading underneath it and scroll-margin-top is the clearance. One number
will not do: at 900px and narrower the header is the phone row, measured 52px tall from 320px to
900px in headless Chrome, and from 901px it is the desktop row, 57px, so each band carries the
TALLEST header in its own range (overshooting drops a heading a few pixels low, undershooting hides
it). These are measurements of this header's content at this font stack: anything that changes its
wording, its nav or its zones moves them and the ladder must be re-measured, and no source-read pin
can see the header get taller. tests/test_about_uniform_chrome.py holds the shape and the values at
375px and 1280px.
```

#### The AuScope-NCRIS lock-up in the body, the file the footer carries ...

```text
The AuScope-NCRIS lock-up in the body, the file the footer carries, drawn larger: the brand kit's
colour PNG. The image declares the artwork's intrinsic 1919x325 and the rule draws it 320px wide
with height:auto, so the declared height sets the proportion and never the size. The wrapper takes
no line box of its own, so no descender gap opens under it.
```

#### One footer, three regions: the MTCAT link LEFT, the AuScope ...

```text
One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the AuScope and
NCRIS lock-up RIGHT. The rule set below is index.html's, character for character, where the zone
geometry and the two container states are stated once; tests/test_footer_regions.py holds all seven
surfaces identical, so an edit here that is not an edit there fails. The two .orglockup rules are
shared with every surface whose footer draws the lock-up: 30px tall with the width following the
artwork, and a negative block margin of 5.625px that makes the anchor's margin box one footer text
line (12.5px at line-height 1.5), so the lock-up never sets a row's height and the sticky footer
keeps the height its text gives it, 33.75px on one row and 56.5px on two. STICKY, not fixed: it
keeps its own box in flow, so the last line of the page is never hidden under it, which is why body
is a viewport-tall column and main takes its free space. Below 560px of viewport it would cover most
of a phone screen, so it returns to flow, where the lock-up's stacked row adds one text line.
```

#### The AuScope mark, then AusMT's name set at the AuScope logo's proportions

```text
The AuScope mark, then AusMT's name set at the AuScope logo's proportions, the name linking the
portal root; the tagline is the right zone's. About marks itself current on its own .about
control, because none of the three tabs is this page. The page carries no counts anywhere: it has no
map, filter or selection to report, so the live ids (nVis/nSel/nTot) stay off it.
```

#### About is the two-minute front door: it answers seven questions and hands off

```text
About is the two-minute front door: it answers seven questions and hands off. Every deeper topic is a link into the docs site, and every target was fetched
and returned 200 before it was written here. The #howto and #api ids are kept, because other
surfaces deep-link them.
```

#### The no-hosting claim and the hand-off are ONE statement: the no-hosting ...

```text
The no-hosting claim and the hand-off are ONE statement: the no-hosting half alone reads as a dead
end, and stating the pair twice gives a reader two wordings of one fact to reconcile.
tests/test_about_copy_batch.py holds both halves, and holds them to being said once.
```

#### The machine-contract paragraph

```text
The machine-contract paragraph. Everything it asserts is read off engine/schema/mtcat.schema.json,
the file it links, or off the emitter that writes the document, and is pinned test-side against
both.
```

#### The releases page's ONLY route in, which is what keeps the citable ...

```text
The releases page's ONLY route in, which is what keeps the citable snapshots reachable; the
releases-page pins hold it here. No version chip: this is a route, not the running build's
identity.
```

#### The site's ONE footer

```text
The site's ONE footer, the same strings and the same targets index.html carries. A sibling of
main, not a child of it: it is the page's bottom edge, and only a body-level footer is a
contentinfo landmark.
```

#### LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up

```text
LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up. The organisation's name is the
acknowledgement's one link, and the line carries no copyright clause. About has no status to report
and the footer carries no control, so the right zone is the AuScope and NCRIS lock-up alone: the
brand kit's colour PNG, linking AuScope in a new
tab with rel="noopener noreferrer", at the bottom right of the page.
```

#### The cards on a phone

The "What you can do here" cards (`#howto`) sit in `.two`, a grid of three equal columns. The columns
were set inline on the element, where no media query could reach them, and a grid item's floor is its
content, so on a 375px phone the API access card ran from 274 to 391 and widened the layout viewport
to 391px. The columns are now the `.two` rule's, at 560px and narrower `.two` is one column, and
`.card` takes `min-width:0` and `overflow-wrap:break-word`, so no card can be wider than its column
whatever word it holds. Measured in the Claude desktop browser pane: `document.scrollingElement.scrollWidth`
equals `innerWidth` at 375 x 812 (375, the three cards 335px wide one under another), at 320 x 640
(320) and at 600 x 900 (600, three cards 175px wide); at 1024 x 768 the three cards sit at 122, 388 and
654 across, 248 x 275 each, as on `origin/main`. `tests/test_phone_chrome.py` pins the rules.

## portal/add-survey.html

#### Uniform chrome: the three-zone header, index.html's geometry

```text
Uniform chrome: the three-zone header, index.html's geometry and the shared rule set, so the page a
contributor reaches from About wears the header every other surface wears. Its way back to the
portal is that header's own Map tab and identity link, both straight to the root.
```

#### flex-wrap is a term of the header's HEIGHT

```text
flex-wrap is a term of the header's HEIGHT: three 112px tabs must be free to stack on a narrow
viewport. Character-identical on every surface wearing the chrome.
```

#### AA text contrast on the status-chip tints

```text
AA text contrast on the status-chip tints: the house style's status inks sit on a white ground,
and each chip also carries its level as a word, so a level is never carried by colour alone.
```

#### One footer, three regions: the MTCAT link LEFT, the AuScope ...

```text
One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the AuScope and
NCRIS lock-up RIGHT. The rule set is index.html's, character for character, where the zone geometry
and the two container states are stated once; tests/test_footer_regions.py holds all seven surfaces
identical. The two .orglockup rules are shared with every surface whose footer draws the lock-up:
30px tall with the width following the artwork, and a negative block margin of 5.625px that makes
the anchor's margin box one footer text line (12.5px at line-height 1.5), so the lock-up never sets
a row's height and the sticky footer keeps the height its text gives it, 33.75px on one row and
56.5px on two. STICKY, not fixed, so it keeps its box in flow and body is a viewport-tall column;
below 560px it returns to ordinary flow.
```

#### Wide enough to show a full-length folder name (SLUG_MAX = 40 mono ...

```text
Wide enough to show a full-length folder name (SLUG_MAX = 40 mono characters) without scrolling:
the slug becomes au.<slug>.<station> in every id and URL and is expensive to change once a DOI is
minted, so the submitter must be able to READ it. ch units track the mono font, and max-width
keeps the field inside the flex row on a narrow viewport.
```

#### The map's attribution, collapsed to one glyph

```text
The map's attribution, collapsed to one glyph in Leaflet's top-right corner. The credit is a licence
term and stays with the map, because only the layer that is drawing knows which provider to name,
and the 240px cap keeps the opened text clear of the legend at 560px of map. Shared character for
character with index.html, because these three maps wear the same control in the same corner;
pinned by tests/test_map_attribution.py.
```

The coarse-pointer line after the rule set is index.html's too: a 44 x 44 hit area on the 20 x 20
glyph (see the same heading under `portal/index.html`).

#### The AuScope mark, then AusMT's name set at the AuScope logo's proportions

```text
The AuScope mark, then AusMT's name set at the AuScope logo's proportions, the name linking the
portal root; the tagline is the right zone's. None of the tabs is this page, so none is active.
```

#### Options are populated at runtime from the generated contract (LICENSES ...

```text
Options are populated at runtime from the generated contract (LICENSES in src/contract.js),
grouped redistributable against recognised-only with a TBD option, never a hand-copied list.
```

#### Always-visible disclosure of what each access level actually exposes ...

```text
Always-visible disclosure of what each access level actually exposes, and truthful to current
behaviour: every level lists the survey publicly and emits its stations with lat/lon, and only
'open' serves data bytes.
```

#### embargo_until and access contact, revealed only for a non-open level ...

```text
embargo_until and access contact, revealed only for a non-open level, mirroring the page's other
show/hide blocks. Emitted into survey.yaml's access block by buildSurveyYaml (empty to null, date
as YYYY-MM-DD).
```

#### The plain-language citation-authorship question feeds creators[], an ...

```text
The plain-language citation-authorship question feeds creators[], an ORDERED citation list. Basic
tier: a name per row, with an Organisation checkbox that sets name_type; ORCID and ROR optional.
```

#### Citation block

```text
Citation block. TWO outputs, never a third: the custodian's own wording verbatim, and a typed
related_identifiers row for a pasted identifier. The form NEVER writes
citation.preferred_identifier, because designating which identifier a citation quotes is
curation.
```

#### organisations[]

```text
organisations[]. The essential Organisation above stays the custodial discovery value AND seeds
the first row, marked for curator review; extra rows say who else was involved and how. A
publisher is NEVER inferred: it is written only when ticked.
```

#### ==================== CARD 4, "Collection / program" ...

```text
==================== CARD 4, "Collection / program" ================================
Its own tier-style disclosure, collapsed by default, so the common single-survey submission is
not slowed by programme fields. The IDs (m_coll_*) are unchanged, so the collections.json
autofill IIFE still addresses them.
```

#### Identifiers by data level, mirroring the curator editor

```text
Identifiers by data level, mirroring the curator editor. Each row states WHAT the identifier
points at in NCI Table 1 terms; the DataCite relation is DERIVED server-side from the level and
is never asked here.
```

#### LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up

```text
LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up. The organisation's name is the
acknowledgement's one link, and the line carries no copyright clause. The page has no status and
the footer carries no control, so the right zone is the AuScope and NCRIS lock-up alone, the brand
kit's colour PNG linking AuScope in a new tab, at the bottom right of the page.
```

#### INFO-block coords, decimal (Geotools style) or DMS ('LATITUDE ...

```text
INFO-block coords, decimal (Geotools style) or DMS ('LATITUDE : -28:31:33.45', NSW
re-export style) + DMS sign-bug detection. Mirrors the backend _edi_catalog: a decimal-only
match truncated DMS INFO values at the first colon, manufacturing whole-degree (~55 km)
HEAD/INFO conflicts. head == 2*floor(info) - info is the floored-DMS signature, so the
HEAD coordinate may be ~tens-to-hundreds of km wrong while the INFO decimal is correct.
```

#### ---------- DATAID-based packaging ---------- The pipeline keys a ...

```text
---------- DATAID-based packaging ----------
The pipeline keys a station off the EDI-INTERNAL DATAID (see engine/extract/_edi_catalog.parse_dataid
+ build_portal.safe_component), NOT the on-disk filename. A submission whose files are named
LineNo__StationNo_1.edi (whose DATAIDs are ROX000 …) therefore packages under names that don't match
the station identity the engine will assign. These helpers make the PACKAGED filename match the
DATAID so the two agree at submission time. Gateway/engine are unchanged, they already glob the EDI
dir and read the DATAID; this only renames the bytes we put in the zip.

ediDataId: extract the DATAID from an EDI's >HEAD block. Reads only a bounded prefix (the DATAID is
always in the header, within the first few hundred bytes); tolerates the quoting/whitespace variants
seen across real dialects, DATAID="WG-1" (Geotools, no indent), leading-indented `   DATAID="ST01"`
(EDL), and unquoted DATAID=A01. Returns the trimmed id, or null when absent/blank (the caller blocks).
```

#### safeEdiComponent: sanitise a DATAID for use as a packaged filename ...

```text
safeEdiComponent: sanitise a DATAID for use as a packaged filename component. MIRRORS the engine's
build_portal.safe_component EXACTLY (charset [A-Za-z0-9._-], neutralise '..', strip leading dots/
dashes, never empty), NOT a new rule. The engine applies this same function to the DATAID when it
forms on-disk product paths/filenames, so packaging under the same transform keeps the two in step
(and inherits its path-traversal/XSS neutralisation for untrusted submitted DATAIDs).
```

#### deriveDataId: when an EDI carries NO DATAID in its >HEAD block, the ...

```text
deriveDataId: when an EDI carries NO DATAID in its >HEAD
block, the station id is auto-derived from the on-disk FILENAME (extension stripped, then run through
the SAME safe_component sanitiser the engine applies) rather than blocking the submission. The derived
id is flagged for curator review in the package; only a true post-sanitisation COLLISION still blocks.
```

#### effectiveDataId: the id a packaged EDI is named by, its real DATAID ...

```text
effectiveDataId: the id a packaged EDI is named by, its real DATAID when present, else the filename-
derived fallback. Single source for both the rename preview and the packaged filename.
```

#### ediNameGate: the SUBMISSION-time COLLISION guard (design: fail loud, no ...

```text
ediNameGate: the SUBMISSION-time COLLISION guard (design: fail loud, no silent auto-suffixing). Input
is the EDI entries [{name, dataid}] in list order; output is a list of blocking error strings (empty
= clean). A missing DATAID is not a hard error on its own, it auto-derives from the filename
(deriveDataId) and is flagged for curator review. The ONE remaining blocking failure is a real on-disk
collision: two files whose EFFECTIVE ids (real DATAID or filename-derived) map to the SAME packaged
name (compared on the SANITISED name, catching ids that differ only in characters the sanitiser folds).
```

#### ---------- identifiers-by-level (tier 2; mirrors the curator editor ...

```text
---------- identifiers-by-level (tier 2; mirrors the curator editor IDENTIFIES_LEVELS/_IDENTIFIES_DISPLAY
+ editor_form.IDENTIFIER_TYPES). The `relation` is DERIVED server-side from the level, so it is NOT asked
and NOT emitted here. NCI Table 1 order + human labels, kept in step with gateway/editor_form.py. ----------
```

#### relatedIdentifiersEmit: filter a meta.related_identifiers list to the ...

```text
relatedIdentifiersEmit: filter a meta.related_identifiers list to the rows worth writing (an identifier
value is the signal) and vocab-guard `identifies`/`identifier_type` so a hand-crafted out-of-vocab value
(buildSurveyYaml is a pure export callable with arbitrary meta) is dropped, never emitted. `relation`
is intentionally absent, the server derives it from `identifies`.
```

#### ---------- contributor credit model

```text
---------- contributor credit model. creators[] is the ORDERED "who
should be credited?" citation list; contributors[] is the typed who-did-what list. NAME_TYPES and
CONTRIBUTOR_ROLES are kept byte-in-step with the surveys validator (validate_survey.NAME_TYPES /
CONTRIBUTOR_ROLES_ORDERED) so the form only ever offers the fail-closed vocab the server accepts;
CONTRIBUTOR_ROLES is the DataCite contributorType subset in declared order (it feeds the role <select>
AND the emit-time vocab guard). CONTRIBUTOR_ROLE_DISPLAY is the human label per token (curator-facing;
the DataCite tokens are jargon). ----------
```

#### creditRowsEmit: filter a creators/contributors list to the rows worth ...

```text
creditRowsEmit: filter a creators/contributors list to the rows worth writing (a name is the signal)
and vocab-guard name_type (both lists) + role (contributors) so a hand-crafted out-of-vocab value
(buildSurveyYaml is a pure export callable with arbitrary meta) is DROPPED, never emitted, exactly as
relatedIdentifiersEmit guards identifies/identifier_type. ORDER is preserved: it is the citation order.
```

#### ---------- The MTCAT 2.0 curated homes the plain-language tier-3 ...

```text
---------- The MTCAT 2.0 curated homes the plain-language tier-3
questions write. Every vocabulary is a BAKED copy kept byte-in-step with the surveys validator
(validate_survey.ORG_ROLES_ORDERED / ACKNOWLEDGEMENT_TYPES / CITATION_TEXT_SOURCES) and with
gateway/editor_form.py, pinned by tests/add_survey_logic.test.js. Out-of-vocab values are DROPPED at
emit time, never written, exactly as relatedIdentifiersEmit guards identifies/identifier_type.
```

#### hosting_institution is AusMT's own export-side role (who hosts the ...

```text
hosting_institution is AusMT's own export-side role (who hosts the archive), never a contributor's
claim about their survey, so the form OFFERS every other role and simply does not show it.
```

#### A contributor's citation wording is ALWAYS source_provided: they are ...

```text
A contributor's citation wording is ALWAYS source_provided: they are telling us how the dataset is
already cited. `ausmt_generated` describes wording AusMT composed and is never a contributor value.
```

#### The marker written above the row seeded from the essential ...

```text
The marker written above the row seeded from the essential Organisation, and the note written above a
pasted citation identifier. Both are YAML COMMENTS: invisible to every parser, never served, and
surfaced only by the curator editor's read job, which is exactly where they are meant to be answered.
```

#### organisationsEmit: the organisations[] rows to write

```text
organisationsEmit: the organisations[] rows to write. The essential Organisation ALWAYS seeds row 0 as
the marked custodian with primary_custodian: true (the projection and the role statement cannot
disagree, and the marker keeps the mechanical seed distinguishable from a curated claim). A row naming
that same organisation MERGES its ticked roles into the seed rather than making a second row; every
other named row is appended. Roles are vocab-guarded and emitted in ORG_ROLES_ORDERED order. A publisher
is NEVER inferred: it appears only where it was ticked.
```

#### citationIdentifierRow: the ONE related_identifiers row a pasted ...

```text
citationIdentifierRow: the ONE related_identifiers row a pasted citation identifier becomes. The paste
is normalised FIRST (a resolver URL folds to the bare DOI, so the row's identifier equals what a
curator would type), then typed: a '10.' shape is a DOI, an http(s) string that is not a DOI is a URL,
and anything else is not emitted at all. `identifies` is the contributor's optional answer to "what
does it point at?"; the default ("let the curator decide") omits the key rather than guessing a level.
Returns null when there is nothing to write.
```

#### ISO 7064 MOD 11-2 checksum over the 16 chars, mirrors ...

```text
ISO 7064 MOD 11-2 checksum over the 16 chars, mirrors gateway/orcid.py::is_valid_orcid EXACTLY
. This is the STRICT check: a well-formed pattern with a WRONG check digit is rejected,
so we fail fast client-side before an upload the gateway would 400. isOrcid() above (format only)
is left untouched for the non-blocking format WARNING. `X` is allowed only in the final position.
```

#### Gateway detection: PRESENT only if HTTP 200 AND the body parses as ...

```text
Gateway detection: PRESENT only if HTTP 200 AND the body parses as JSON AND json.ok === true.
Anything else (network error/timeout -> status 0 by convention here, non-200, HTML body that a
200-ing SPA-fallback/404 page could return) is ABSENT. Strict by design, the anti-false-positive
guard. Pure so the detection rule's strictness is unit-tested without a DOM.
```

#### Anchor guard: a 201 status_url is used verbatim as an href ONLY if ...

```text
Anchor guard: a 201 status_url is used verbatim as an href ONLY if it is a same-origin relative
/gateway/status/<urlsafe-token> path. Rejects absolute URLs (http://…), protocol-relative (//…),
javascript:, path traversal, and any tampered prefix. Token chars are the urlsafe base64 alphabet
(A-Za-z0-9_-), matching secrets.token_urlsafe on the server.
```

#### Message mapping: HTTP status (+ parsed JSON body or null) -> plain ...

```text
Message mapping: HTTP status (+ parsed JSON body or null) -> plain human text (NO HTML; the page
escapes it through esc() at render time). Server `detail` for a 400 is passed through verbatim as
text. Pure + exported so every code path is unit-tested.
```

#### Wire contract form fields: submitter_name + submitter_email always ...

```text
Wire contract form fields: submitter_name + submitter_email always; submitter_orcid ONLY when
non-empty (the field is OMITTED entirely when blank, per the gateway's ≤8-field parser + the PII rule
note). Email/ORCID ride as multipart fields into sqlite only, never into the package.
```

#### slugValid MIRRORS the AUTHORITATIVE slug rule in the vendored validator ...

```text
slugValid MIRRORS the AUTHORITATIVE slug rule in the vendored validator, the slug checks of validate() in
gateway/tests/fixtures/vendored_validation/validate_survey.py (the charset gate, _has_reserved_word and
SLUG_MAX_LEN), which admit lower-case alphanumerics in hyphen-separated groups, none of them the reserved
word "processing".
The slug becomes au.<slug>.<station> in every id/URL, so anything outside [a-z0-9-] (uppercase,
spaces, underscores, dots, slashes, leading/trailing hyphens) is silently rewritten by the pipeline's
safe_component() and forks the survey identity, a server-side hard FAIL. Mirroring it here catches
the most common first-timer mistake before a wasted quarantine cycle. Keep in sync with that rule.

SLUG_RESERVED_WORD is refused as a whole word only: "alpha-processing" is refused and "alpha-reprocessing"
is not. A set of other processing is bundled as <slug>-processing-<set id>, so a slug that carried the
word could name the same file as another survey's set. The tests run the page and the vendored validator
over one list of slugs and compare the answers.

SLUG_MAX is the LENGTH half of the same rule. A slug longer than this survives validation and
publication and then breaks the station-MTH5 tier HOURS later, at build time: the producer passes
the slug through verbatim as the MTH5 survey id (build_portal.py, normalize(survey_id=slug)), the
HDF5 survey group name comes back TRUNCATED AT 45 CHARACTERS, and the round-trip gate then cannot
find the group it just wrote, so it withholds every station .h5 in the survey. Observed on a
54-character slug: the gate reported the group as slug[:45], exactly.
40 is the cap with margin under that 45, and every survey in the corpus at the time was 9-30.
Enforced HERE (blocking, via validateSurvey) and derived-to-fit in deriveSlug, so the form cannot
mint one; the server-side validator carries the matching check for hand-edited packages.
```

#### deriveSlug: the project name -> the auto folder name shown in the slug ...

```text
deriveSlug: the project name -> the auto folder name shown in the slug chip. Capped at SLUG_MAX so
the AUTO value never breaks the length rule - a long project name ("AusLAMP EFTF Phase 1 - Northern
Territory and Queensland (Geoscience Australia)") otherwise derives a 54-character slug that passes
every gate and then withholds every station MTH5 at build time, which is the case
this cap exists to prevent. The cut lands on a HYPHEN BOUNDARY when one falls in the last third of
the budget, so the result reads as whole words ("auslamp-eftf-phase-1-northern-territory") rather
than a severed one ("auslamp-eftf-phase-1-northern-territor"); trailing hyphens are stripped after
the cut so the output still satisfies slugValid's charset rule. It does not remove the reserved word: a
project name that holds "processing" derives a slug the field refuses, with the reason, and the submitter
chooses another word. Pure, and exported for the tests.
```

#### emtfxmlLooksReal: the browser-side anti-masquerade check for a ...

```text
emtfxmlLooksReal: the browser-side anti-masquerade check for a submitted EMTF XML, the sibling of the
validator's magic-byte gate for binary TF types and its NUL-byte gate for .edi. EMTF XML is text, and
its root element is <EM_TF> (the EarthScope schema), so a .xml that never opens that element is not a
transfer function whatever it is named. Reads a bounded prefix only, like ediDataId. This is a local
pre-submission check, not the authority: validate_survey.py in the pipeline decides.
```

#### Slug gate, mirrors the authoritative server-side FAIL ...

```text
Slug gate, mirrors the authoritative server-side FAIL (the slug checks of validate() in
validate_survey.py), so a slug it refuses is caught HERE instead of after a full quarantine cycle.
Only when a slug is present (the REQUIRED loop above already FAILs an empty slug; we do not
double-report it).
The three rules are reported SEPARATELY: "too long", "wrong characters" and "carries the reserved word"
are different mistakes with different fixes, and a single merged message sends the submitter hunting for
a bad character that is not there. Length is checked first and hides the character rule; the reserved
word is always reported.
```

#### dates.issued is a PUBLICATION date (interface contract section 6): a ...

```text
dates.issued is a PUBLICATION date (interface contract section 6): a full ISO date, never a bare
year and never inferred from the acquisition window. Blocking, so the contributor fixes it here
rather than meeting the same refusal from the server validator after upload.
```

#### Provenance-identifier completeness: the hint now keys off the NEW ...

```text
Provenance-identifier completeness: the hint now keys off the NEW carrier, the identifiers-by-level
related_identifiers list (the single place a dataset DOI / collection PID / archive handle is recorded,
matching the curator editor's "This dataset elsewhere"). Warn only when NO related identifier carries a
value. The retired dataset_doi/sources slots are gone.
```

#### DATAID naming gate: a MISSING DATAID does not block, the station id ...

```text
DATAID naming gate: a MISSING DATAID does not block, the station
id auto-derives from the filename and is flagged for curator review (a WARNING, and a package note). The
ONLY blocking failure now is a true post-sanitisation COLLISION (two files -> the same packaged name).
```

#### Station-location gate (softened): BLOCKING only when the DMS resolver ...

```text
Station-location gate (softened): BLOCKING only when the DMS resolver actually found a HEAD/INFO
conflict/anomaly. Otherwise the stations are just plotted with an informational nudge (no checkbox wall).
```

#### The recognised licence-id vocabulary for the licence <select>s, derived ...

```text
The recognised licence-id vocabulary for the licence <select>s, derived from the GENERATED contract
(portal/src/contract.js LICENSES), never a hand-copied list. redistributable first, then
recognised-only (metadata-only display). Pure, so the jsdom test can pin it to the contract file.
```

#### Attribution capture: persist the uploader's licence declaration (who + ...

```text
Attribution capture: persist the uploader's licence declaration (who + when), and any upstream
source dataset. declared_date is a bare ISO scalar derived from the tsUTC seam (or an explicit
m.declared_date). A package carrying any attribution field declares schema_version 0.3.
```

#### "Does this dataset already have a citation or DOI?" -> the pasted ...

```text
"Does this dataset already have a citation or DOI?" -> the pasted identifier becomes ONE typed
related_identifiers row, deduped against an existing "This dataset elsewhere" row (a contributor who
listed it in both places gets one row, not two).
```

#### The two RETIRED flat credit keys are NEVER written

```text
The two RETIRED flat credit keys are NEVER written. The migration
seeded creators[]/contributors[] from them and deleted them corpus-wide, the engine reads neither,
and the curator editor models neither - so a form that still wrote them would be producing keys
nobody can read or fix. "Who led this survey?" writes a ProjectLeader contributors row instead
and the organisations[] block below carries the role statement.
Contributor credit model (the contributor-credit model): creators[] (ORDERED citation names, the
"who should be credited?" question) then contributors[] (the typed who-did-what rows). A row is
emitted only when it carries a name; absent -> absent (no empty list) so a bare survey stays lean, and
DOM order is preserved as the citation order. name is QUOTED (free text: a bare "2020" / "No" /
"Sponsor, Inc" would be mis-typed unquoted, the declared_date lesson), as are orcid/ror; name_type and
role are vocab-GUARDED bare scalars (only an in-vocab token survives creditRowsEmit), the same
bare-vocab discipline as the identifies / identifier_type rows above.
```

#### "Who led this survey?" -> ONE ProjectLeader contributors row, FIRST (it ...

```text
"Who led this survey?" -> ONE ProjectLeader contributors row, FIRST (it is the question asked
first), deduped against an identical typed row so naming the lead twice does not credit them twice.
```

#### Optional acquisition window

```text
Optional acquisition window. Bare scalars; a year or an ISO date. Injection-guarded: only a
4-digit year or a strict YYYY-MM-DD is emitted unquoted, anything else is quoted as free text.
```

#### dates.issued is the PUBLICATION/RELEASE date (interface contract ...

```text
dates.issued is the PUBLICATION/RELEASE date (interface contract section 6): a full ISO date, never
a bare year, never inferred from the acquisition window. Anything else is not emitted at all (and
validateSurvey FAILs it, so the contributor is told rather than silently trimmed).
```

#### identifiers block, the CURRENT schema: only the two ...

```text
identifiers block, the CURRENT schema: only the two survey/platform-level PIDs a submitter sets
(project RAiD + the survey/platform instrument PID). The retired flat dataset-identifier keys
(dataset_doi, related_publication[_doi], project) are GONE, a dataset DOI / collection PID / archive
handle is now a typed related_identifiers row (below), matching the curator editor.
```

#### related_identifiers (identifiers by data level)

```text
related_identifiers (identifiers by data level). Each row states WHAT it points at (`identifies`, an
NCI Table 1 level); the DataCite `relation` DERIVES from that server-side and is NOT emitted here.
```

#### The contributor's intent survives into curation as a COMMENT above the ...

```text
The contributor's intent survives into curation as a COMMENT above the row: they told us this
identifier is how the dataset is cited, and only a curator may turn that into a designation.
```

#### citation{} (interface contract section 3): the custodian's own wording ...

```text
citation{} (interface contract section 3): the custodian's own wording, VERBATIM, plus where it came
from. TWO keys, never a third: citation.preferred_identifier is a curated designation and the
form never writes it. text_source rides a non-empty preferred_text and is meaningless without
one, so both appear together or not at all.
```

#### organisations[] (survey scope section 3)

```text
organisations[] (survey scope section 3). Row 0 is the marked custodian seeded from the essential
Organisation; every other row is what the contributor ticked. ror is OMITTED when blank (never
`ror: null`), roles ride as bare guarded vocab tokens, and primary_custodian: true appears on the
seeded custodian only.
```

#### acknowledgements[] (interface contract section 3): plural, verbatim ...

```text
acknowledgements[] (interface contract section 3): plural, verbatim, never a citation. The wording is
the row, so a textless row was already dropped; type is a bare guarded token and source is free text.
```

#### embargo_until / contact are only meaningful for a non-open survey ...

```text
embargo_until / contact are only meaningful for a non-open survey; blank -> null. The date is
emitted as a bare ISO YYYY-MM-DD scalar (the <input type=date> value format the validator parses),
the contact as a quoted string. For an open survey both stay null (nothing to withhold, no release
contact needed) even if the fields carry stale text from a level the submitter changed away from.
INJECTION GUARD: the date line is UNQUOTED, and this is a pure export callable with arbitrary meta
(a browser's <input type=date> constrains values; a scripted DOM does not). Anything that is not
strictly \d{4}-\d{2}-\d{2} collapses to null, a value with an embedded newline would otherwise
smuggle an injected YAML key into the generated file. Mirrors the validator's ISO-date rule
(the access.embargo_until check of validate() in validate_survey.py, date.fromisoformat) the
same way slugValid mirrors the slug rule.
```

#### QUOTED ISO string (validated shape / tsUTC-derived)

```text
QUOTED ISO string (validated shape / tsUTC-derived). The engine threads attribution VERBATIM into
SMETA and never parses declared_date as a real date, so an UNQUOTED value here was implicit-typed by
PyYAML safe_load into a datetime.date and crashed the build's json.dumps (surveys.json/mtcat). Quoting
it makes it round-trip as a plain string everywhere, matching the curator-yaml convention. (embargo_until
above is left UNQUOTED on purpose: the engine DELIBERATELY parses it as a calendar date for the access
gate and str()-normalises it in SMETA, so it is date-typed by design and never a serialisation hazard.)
```

#### time_series: pointers only

```text
time_series: pointers only. The hard-coded collection_pid null is retired, a collection DOI/PID is a
related_identifiers row (identifies: collection). Only levels_available is emitted here.
```

#### publications: built from the DOI-first publication rows (each ...

```text
publications: built from the DOI-first publication rows (each {author,year,title,journal,doi},
harvested from Crossref/DataCite or hand-entered). The engine's _publications_of reads all five keys.
Emitted key order is author, year, title, journal, doi; only NON-EMPTY descriptive keys are written,
and doi is always emitted last (null when blank) whenever the row has any descriptive field, so the
legacy title-only / DOI-only shapes stay byte-identical. A DOI-only row emits the bare `- doi:` form.
Empty -> [].
```

#### ROR response parsing, robust across API v1 ({name ...

```text
ROR response parsing, robust across API v1 ({name, country.country_name, acronyms}) and v2
({names:[{value,types}], locations:[{geonames_details.country_name}]}). Returns clean rows only;
any item we cannot name AND identify is dropped, so the UI never shows or stores "undefined".
```

#### DOI harvest core -- normalizeDoi, looksLikeDoi, parseCrossref ...

```text
DOI harvest core -- normalizeDoi, looksLikeDoi, parseCrossref, parseDatacite, formatCitation and
harvestDoi now live in the SINGLE shared source src/doi_harvest.js (loaded in <head>; it attaches to
window.AusmtDoiHarvest), reused verbatim by the curator metadata editor so the registry parsing can
never drift between the two surfaces (the contributor-credit model, curator DOI harvest). Alias the shared
functions into this block's scope so every call site below (and the node module.exports) is unchanged.
```

#### Fold the repeatable publication rows (each ...

```text
Fold the repeatable publication rows (each {author,year,title,journal,doi}, harvested or hand-entered) into
the emission list buildSurveyYaml writes. Trims + DOI-normalises every field; a row counts when it carries
ANY content. LEGACY back-compat: when no publications[] array is supplied, the retired single-field
{pub, pub_doi} pair is folded into one row, so a caller (or an old test) built on the flat pair still emits the
same publications[] shape. Pure; the emission is byte-identical whether the row was harvested or typed.
```

#### Slug-collision awareness: the served surveys.json is {surveyName ...

```text
Slug-collision awareness: the served surveys.json is {surveyName: SMETA}, each entry carrying its
published `slug`. servedSlugMap folds that into {slug: surveyName} so a derived slug can be checked
against the ALREADY-PUBLISHED set. Tolerant of the empty portal ({}), a non-object, or a missing slug.
Pure, so the collision states are unit-tested without a fetch/DOM.
```

#### Station-count context: surveys.json carries no per-survey station ...

```text
Station-count context: surveys.json carries no per-survey station count, so the "(N stations)" the
collision warning shows is derived from the served catalogue.json (an array of station rows whose index
1 is the survey NAME). Counts rows per survey name; the warning joins slug -> name -> count. Best-effort:
an unreachable/absent catalogue simply yields no counts and the warning drops the parenthetical.
```

#### Gateway state: set true ONLY by a passing same-origin healthz probe ...

```text
Gateway state: set true ONLY by a passing same-origin healthz probe . Read by the
shared package builder so SUBMISSION.md lists the direct-upload path first when a gateway is live.
```

#### Populate the licence <select>s from the GENERATED contract vocab ...

```text
Populate the licence <select>s from the GENERATED contract vocab (LICENSES from
src/contract.js), grouped redistributable vs recognised metadata-only + a TBD workflow option.
Never a hand-copied list, the pure exported vocab is licenseSelectIds(LICENSES).
```

#### ----- identifiers-by-level rows (tier 2)

```text
----- identifiers-by-level rows (tier 2). Mirrors the curator "This dataset elsewhere" editor: an
`identifies` level <select> FIRST (human labels, exact vocab value), then the identifier, its type,
and an optional custodian. The DataCite relation is NOT collected, it derives server-side. -----
```

#### ----- DOI-first publication rows

```text
----- DOI-first publication rows. Each row's PRIMARY input is one DOI; on a valid-looking DOI the
page harvests the citation (Crossref for journal papers, DataCite for dataset DOIs, via the pure
harvestDoi) and fills the row's HIDDEN manual fields, showing a compact read-only preview. The manual
fields (author/year/title/journal) are the SINGLE source of truth readPublications reads, so the
emission is byte-identical whether a row was harvested or hand-typed. Harvest failure (network, unknown
DOI, a no-DOI report) expands those fields prefilled with whatever partial data exists; the "Edit"
affordance on a good preview opens the same fields prefilled with the harvested values (registry
formatting is sometimes ugly, the contributor stays in charge). PUB_CACHE harvests each DOI at most
once per page load; a per-row `token` keeps ONE in-flight fetch per row (a newer edit voids an older
reply); the fetch DEGRADES SILENTLY to the manual fields if it is blocked (older cached CSP, offline).
```

#### ----- Credit: creators[] (the plain-language citation-authorship ...

```text
----- Credit: creators[] (the plain-language citation-authorship question). Basic tier: an
ordered list of citation names, each a person or (org checkbox) an organisation, ORCID/ROR optional.
DOM order IS the citation order. Emitted as creators[] {name, name_type, orcid?/ror?} by readMeta ->
buildSurveyYaml. One empty row shows by default so the question is visible; a nameless row is dropped
at emit time (name is the signal), and the org toggle switches both name_type and the id hint.
```

#### ----- Credit: contributors[] (who did what)

```text
----- Credit: contributors[] (who did what). Advanced tier: typed rows adding a name_type <select>
and the fail-closed role <select> (the 8 DataCite tokens, CONTRIBUTOR_ROLES). The <select>s only ever
offer the declared vocab, so the form cannot author a value the server would block. Emitted as
contributors[] {name, name_type, role, orcid?/ror?}. Starts empty (added on demand, like the PIs).
```

#### ----- organisations[] rows ("Which organisations were involved, and ...

```text
----- organisations[] rows ("Which organisations were involved, and how?"). A name plus an
optional ROR plus a role checkbox group over ORG_ROLES_OFFERED (every declared role except
hosting_institution, which is AusMT's own export-side role, never a contributor's claim). The
checkboxes are the honest control: an organisation is often several things at once. The essential
Organisation is NOT repeated here - organisationsEmit seeds it as the marked custodian row.
```

#### ----- acknowledgements[] rows ("Is there wording you must include?")

```text
----- acknowledgements[] rows ("Is there wording you must include?"). The wording IS the row, so
a textless row is dropped at emit time; the type <select> only offers the declared candidate vocab.
```

#### ----- The citation question's "what does it point at?" <select>

```text
----- The citation question's "what does it point at?" <select>. Same NCI Table 1 vocabulary and
labels as the tier-2 identifier rows; its DEFAULT is "let the curator decide", which omits the key
rather than guessing a level on the contributor's behalf.
```

#### ----- DOI normalisation on blur

```text
----- DOI normalisation on blur. A contributor who pastes a full resolver URL (https://doi.org/
10.x/y, dx.doi.org, http variants) into a DOI slot triggered the live validator's "publication DOI
looks malformed" warning. wireDoiBlur folds the field down to the bare DOI on blur and SHOWS the
normalised value, so the contributor sees exactly what will be recorded. A bare DOI and any non-DOI
string are left untouched. wireConditionalDoiBlur only folds when a sibling type <select> reads "DOI"
(a URL-typed identifier row keeps its URL, the URL is the value there).
```

#### ----- slug: AUTO-DERIVED from the project name (within the length and ...

```text
----- slug: AUTO-DERIVED from the project name (within the length and charset rules of slugValid), shown as
an editable chip. The derived value is a live convenience; the moment the submitter edits the slug
themselves it stops tracking the name (slugTouched). Inline validation mirrors the authoritative
validator FAIL so the most common first-timer mistake is caught at the field, not after a quarantine
cycle. The blocking gate itself lives in validateSurvey (slugValid), this is just the field-level cue.
deriveSlug lives in the pure-logic section above (beside slugValid, whose length and charset rules it must satisfy)
so the node tests can exercise the SLUG_MAX cap directly.
```

#### Slug-collision awareness: the derived slug can already match a ...

```text
Slug-collision awareness: the derived slug can already match a PUBLISHED survey (e.g. "vulcan
2022" -> vulcan-2022, already served). Lazily fetch the same-origin data/surveys.json (slug set) +
data/catalogue.json (station counts, for the "(N stations)" context) on first name/slug input, and
WARN with context on a match without ever BLOCKING (a custodian updating an existing survey is
legitimate). Both fetches degrade silently (opened as file://, empty portal, or no data yet).
```

#### Use the name-search `query` endpoint, NOT `affiliation`: the ...

```text
Use the name-search `query` endpoint, NOT `affiliation`: the affiliation matcher is built for parsing
full publication affiliation strings (NER-style) and mis-ranks bare names, e.g. "University of Adelaide"
returns "University of Aden" (score 0.97, chosen) and omits Adelaide entirely. `query` relevance-ranks
by name and returns the right org (verified live against api.ror.org).
```

#### wires an organisation text input -> ROR suggestion box -> fills a ROR ...

```text
wires an organisation text input -> ROR suggestion box -> fills a ROR field; on pick, also
normalises the (user-confirmed) organisation name. Never overwrites typed text before selection,
and never writes an empty/undefined value (guards below).
```

#### ----- access level: reveal the embargo date + access contact only for a ...

```text
----- access level: reveal the embargo date + access contact only for a non-open level .
Same show/hide idiom as #gatewayBlock / #dmsChoice. The disclosure hint (#accessDisclosure) is always
visible; this only toggles the input block, so a submitter who never touches a non-open level sees no
extra fields, and buildSurveyYaml already null-guards on level==open regardless of any stale value.
The hint is where a custodian chooses a level, so it names what each withheld level still
publishes: under embargoed, each station's occupation dates and the serial numbers and DOIs of its
logger and magnetic sensors from run-metadata.csv; under metadata_only, none of them.
```

#### Per-EDI rename preview: shows "originalname.edi → ROX000.edi" so the ...

```text
Per-EDI rename preview: shows "originalname.edi → ROX000.edi" so the submitter sees the DATAID-based
packaged name BEFORE uploading. A missing DATAID shows a red "no DATAID" note, the same
condition validateSurvey turns into a blocking FAIL, so the UI and the gate agree.
```

#### Per-row remove: one delegated listener (data-i indexes the `files` ...

```text
Per-row remove: one delegated listener (data-i indexes the `files` array). Splice + re-render, which
ends in updateConf() (keeps the DMS/confirm state consistent) and feeds every downstream flow
(Validate/Preview/Package/Submit all read live from `files` via ediFiles()/mth5Files()/parsed()).
```

#### EMTF XML is a TEXT format like EDI, so it is read as text and its bytes ...

```text
EMTF XML is a TEXT format like EDI, so it is read as text and its bytes are the UTF-8 encoding of
that text, the same convention the EDI branch uses for its sha256. It is NOT parsed here: the
station identity lives in the file's own Site metadata and the engine reads it at build time.
```

#### dataid: extracted once at ingest from the >HEAD block (bounded prefix)

```text
dataid: extracted once at ingest from the >HEAD block (bounded prefix). null when absent -
the validation gate turns that into a blocking FAIL. Drives both the rename preview and the
packaged filename, so a file's original name never leaks the station identity into the zip.
```

#### THE THREE MAPS ON THIS PAGE WEAR THE PORTAL MAP'S ATTRIBUTION CONTROL ...

```text
THE THREE MAPS ON THIS PAGE WEAR THE PORTAL MAP'S ATTRIBUTION CONTROL: Leaflet's default one
carries the flag and the word, which must appear on no map on this site, so each map is created
without one and src/mapattrib.js mounts a collapsed control in its place. The credit itself is
the tile layer's own and is unchanged: these three draw OpenStreetMap raster tiles directly.
```

#### The inline map: stations are plotted the instant files land

```text
The inline map: stations are plotted the instant files land. Guarded on Leaflet, so
it degrades to just the count when the map library is unavailable (e.g. the jsdom interaction driver).
```

#### Only EDIs are parsed in the browser, so only their stations plot

```text
Only EDIs are parsed in the browser, so only their stations plot. EMTF XML and MTH5 carry their
coordinates in structured metadata the engine reads at build time; rather than write a second
coordinate parser here (a second derivation of the same fact, and a divergence risk), the page
says plainly that those files were accepted and where their stations are read. Never a silent
"no stations" for a submission that is entirely EMTF XML or MTH5.
```

#### ----- shared package builder (ONE builder feeds BOTH the ...

```text
----- shared package builder (ONE builder feeds BOTH the download and the direct-
upload paths, so the bytes are identical either way). Reads the submitter's DMS choice, gates on
validation FAILs (returns null when blocked), and produces the byte-payload + metadata both
callers need. It performs NO DOM writes and NO download/upload side effect, the caller decides
what to do with the blob. Email/ORCID are NEVER written here : the package is PII-clean
whether it goes out as a public-PR attachment OR as a same-origin gateway upload.
```

#### EDI packaging: the zip entry + MANIFEST `file` path are named by the ...

```text
EDI packaging: the zip entry + MANIFEST `file` path are named by the EDI's DATAID
(<sanitized-DATAID>.edi), NOT the submitter's on-disk filename, so the packaged names match the
station identity the engine keys off. A missing DATAID auto-derives from the filename (softened gate)
and is recorded as `dataid_source: filename-derived` + a curator flag so a reviewer can confirm the
station id. validateSurvey has already blocked any real collision above. `source_filename` records
the ORIGINAL selected name as additive provenance (curator-facing).
```

#### EMTF XML is NOT renamed, for the same reason MTH5 is not: the station ...

```text
EMTF XML is NOT renamed, for the same reason MTH5 is not: the station identity travels INSIDE
the file (the Site id and, where the id needed sanitising, the Site Name), and the engine reads
it there rather than from the filename. Renaming would invent an identity the file does not
claim. source_filename == the packaged name here, uniform provenance across every tf entry.
```

#### SUBMISSION.md travels INSIDE the zip on BOTH transport paths (design ...

```text
SUBMISSION.md travels INSIDE the zip on BOTH transport paths , so it must stay accurate
for both: the direct-upload path is listed as option 1 where a gateway is available, emailing the
packaged zip to the operator as the fallback. It NEVER references email/ORCID as file CONTENT;
the operator-email path is a submission INSTRUCTION, not a stored address. `gatewayAvailable` only
reorders the guidance, the fallback is documented regardless, since the file may be read after the
fact by someone on a different deploy.
Plain-language meaning of each access level, restated in the package  so the choice's
consequence travels with the data. Truthful to build_portal.py: every level is publicly discoverable
with exact coordinates; only 'open' serves data bytes; an embargo never auto-lifts.
```

#### Submission paths, honest to the current infrastructure : the ...

```text
Submission paths, honest to the current infrastructure : the gateway upload is the
primary path where detected; the fallback is emailing the packaged zip to the operator (the
ausmt-surveys repo is private, so there is no public PR path). Numbering stays sequential in both
branches. Contact email rides OUTSIDE this package (email body / gateway field), never in a file.
```

#### ----- collection autofill: prefill from EXISTING collections so a ...

```text
----- collection autofill: prefill from EXISTING collections so a contributor JOINS an existing
collection (exact id) instead of re-typing it and risking a typo that silently spawns a duplicate
(collection grouping is an EXACT id match in the engine). Degrades to a plain text field when
data/collections.json isn't reachable (opened as file://, or no collections published yet).
```

#### ----- Direct upload to the same-origin submission gateway ...

```text
----- Direct upload to the same-origin submission gateway ------------------------------------
Detection : one healthz probe per page load, 5 s AbortController timeout, no polling.
The submit UI stays hidden unless gatewayPresent(status, body) is strictly true (200 + JSON +
ok===true). A failed/absent probe leaves the page byte-identical to the earlier page, the
download-and-email path (Package submission .zip) remains primary. Same-origin literal /gateway/...
only (no config knob, no new origin, CORS-free and covered by the existing connect-src 'self').
```

#### With a live gateway the primary public flow is validate -> submit ...

```text
With a live gateway the primary public flow is validate -> submit directly, so the package-and-
download-zip path (the email-the-operator fallback) is HIDDEN. It is shown ONLY in the degraded
no-gateway state (its default). All zip code stays intact; this is
visibility wiring only. Hiding is visual (display:none) - the packager still works if invoked.
```

#### ----- key request (a client-side stub; the endpoint is the sibling ...

```text
----- key request (a client-side stub; the endpoint is the sibling security work's). POSTs {email}
to the same-origin /gateway/request-key and ALWAYS shows the same neutral message regardless of the
response, so it can never confirm whether an address is eligible (no account enumeration). Disabled
with a clear note until the gateway probe passes.
```

#### Submit flow 

```text
Submit flow . The submit key is RADIOACTIVE : it lives only in the password
input and, transiently, in the X-AusMT-Submit-Key request header. It is NEVER stored, never put
in a URL, never in a track() payload, never echoed to the DOM, never written into the zip.
```

#### 2

```text
2. Submitter-ORCID CHECKSUM (fail fast, the server enforces ISO 7064 MOD 11-2 and would 400
   after a full upload). Blank ORCID is fine (optional); a present one must pass the checksum.
```

#### 5

```text
5. POST via XMLHttpRequest (upload progress + Cancel). No client timeout (250 MB on slow links
   is legitimate); Cancel is the escape hatch. multipart per the wire contract: one file part + submitter
   fields; submitter_orcid is OMITTED entirely when empty (submitFormFields).
```

#### Response rendering, EVERY server-derived string goes through esc()

```text
Response rendering, EVERY server-derived string goes through esc(). The status link is an
anchor ONLY when statusUrlSafe() accepts the server's status_url (else the id is shown, no link).
```

### add-survey.html, the collapsed commentary

```text
canonical esc/escAttr/escUrl, shared with the portal (single source)

Generated licence vocabulary (LICENSES), the single source for the licence selects; never hand-copied.

DOI citation-harvest core (window.AusmtDoiHarvest); single source, shared byte-for-byte with the curator editor

the collapsed map attribution control, shared with the portal map (single source)

Without an apple-touch-icon iOS renders a screenshot of the page instead of an icon. The AuScope mark on opaque white at 180px, from portal/tools/gen_auscope_icons.py.

The one true URL for this page. It is substantive, indexable, linked from the root and advertised in sitemap.xml, so it must say which address it is served at.

The description is the first three sentences of this page's own lede, verbatim and cut at a sentence boundary.

--no carries the danger red that clears WCAG AA as text; see index.html.

The identity zone is the AuScope mark and AusMT's name on every surface of the site, and the tagline is the right zone's. See docs: portal internals, add-survey.html.

originalname.edi → ROX000.edi rename preview

missing DATAID, blocks submission

AA text contrast on the status-chip tints: the PASS tint is light enough for --ok text to clear 4.5:1 (4.65:1), the FAIL tint for --no text (4.74:1) and the WARNING tint for --part (4.56:1). See docs: portal internals, add-survey.html.

A non-blocking "slug already served" context warning, distinct from valid and invalid. Amber like a WARNING chip, and allowed to wrap.

One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the AuScope and NCRIS lock-up RIGHT. See docs: portal internals, add-survey.html.

Direct upload ("Submit to AusMT"): hidden until the same-origin gateway healthz probe passes.

---- tiered contribution layout (files first, five minutes, enrich later) ----

slug chip: the auto-derived folder name, editable inline

Wide enough to show a full-length folder name (SLUG_MAX = 40 mono characters) without scrolling: the slug becomes au.<slug>.<station> in every id and URL and is expensive to change once a DOI is minted, so the submitter must be able to READ it. See docs: portal internals, add-survey.html.

The map's attribution, collapsed to one glyph in the top-right corner. The credit is a licence term and stays with the map, because only the layer that is drawing knows which provider to name, and the 240px cap keeps the opened text clear of the legend at 560px of map. See docs: portal internals, add-survey.html.

DATAID auto-derived from filename (curator-flagged, not blocking)

The AuScope mark, then AusMT's name set at the AuScope logo's proportions. See docs: portal internals, add-survey.html.

============================ TIER 0, the only required screen ============================

(1) FILE DROP FIRST: EDIs land, auto-extraction runs, the station map + count render at once.

the wow moment: stations plotted the instant files land

The DMS resolver appears ONLY when a HEAD/INFO conflict is detected; otherwise a plain informational nudge.

keep the confirm checkbox in the DOM even when no conflicts (harmless when non-blocking)

Always-visible disclosure of what each access level actually exposes, and truthful to current behaviour: every level lists the survey publicly and emits its stations with lat/lon, and only 'open' serves data bytes. See docs: portal internals, add-survey.html.

==================== TIER 1, "Helps us publish faster" (visible, optional) ====================

The plain-language citation-authorship question feeds creators[], an ORDERED citation list. Basic tier: a name per row, with an Organisation checkbox that sets name_type; ORCID and ROR optional. See docs: portal internals, add-survey.html.

One plain-language question, ONE typed contributors row (role ProjectLeader). It is a who-did-what fact, not a citation fact: it never touches creators[].

contributors[] (who did what) sits in this tier, because it is the only home for who led, collected, holds or distributes.

Citation block. TWO outputs, never a third: the custodian's own wording verbatim, and a typed related_identifiers row for a pasted identifier. See docs: portal internals, add-survey.html.

organisations[]. The essential Organisation above stays the custodial discovery value AND seeds the first row, marked for curator review; extra rows say who else was involved and how. See docs: portal internals, add-survey.html.

==================== CARD 4, "Collection / program" ================================ Its own tier-style disclosure, collapsed by default, so the common single-survey submission is not slowed by programme fields. See docs: portal internals, add-survey.html.

==================== TIER 2, "I know my metadata" (collapsed disclosure) ====================

contributors[] ("Who did what?") sits beside the citation-authorship question, because it is the only home for who led the survey.

Identifiers by data level, mirroring the curator editor. Each row states WHAT the identifier points at in NCI Table 1 terms; the DataCite relation is DERIVED server-side from the level and is never asked here. See docs: portal internals, add-survey.html.

7. VALIDATE / PREVIEW / PACKAGE

Key request. It always shows the same neutral message regardless of the response, so it can never confirm whether an address exists.

LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up. See docs: portal internals, add-survey.html.

MAINTAINER NOTE: this page is the largest single file in the portal. It is intentionally one file while it stays manageable.

INFO-block coords, decimal (Geotools style) or DMS ('LATITUDE : -28:31:33.45', NSW re-export style) + DMS sign-bug detection. See docs: portal internals, add-survey.html.

64 KB: bounded prefix, never the whole file

Line-anchored, indentation-tolerant (^\s* absorbs the EDL/Phoenix leading spaces). Captures a quoted value up to the closing quote, or an unquoted token up to end-of-line/whitespace.

packagedEdiName: the zip entry / MANIFEST filename for an EDI, derived from its DATAID.

effectiveDataId: the id a packaged EDI is named by, its real DATAID when present, else the filename- derived fallback. Single source for both the rename preview and the packaged filename. See docs: portal internals, add-survey.html.

ediNameGate: the SUBMISSION-time COLLISION guard (design: fail loud, no silent auto-suffixing). Input is the EDI entries [{name, dataid}] in list order; output is a list of blocking error strings (empty = clean). See docs: portal internals, add-survey.html.

---------- identifiers-by-level (tier 2; mirrors the curator editor IDENTIFIES_LEVELS/_IDENTIFIES_DISPLAY + editor_form.IDENTIFIER_TYPES). See docs: portal internals, add-survey.html.

relatedIdentifiersEmit: filter a meta.related_identifiers list to the rows worth writing (an identifier value is the signal) and vocab-guard `identifies`/`identifier_type` so a hand-crafted out-of-vocab value (buildSurveyYaml is a pure export callable with. See docs: portal internals, add-survey.html.

---------- contributor credit model. creators[] is the ORDERED "who should be credited?" citation list; contributors[] is the typed who-did-what list. See docs: portal internals, add-survey.html.

creditRowsEmit: filter a creators/contributors list to the rows worth writing (a name is the signal) and vocab-guard name_type (both lists) + role (contributors) so a hand-crafted out-of-vocab value (buildSurveyYaml is a pure export callable with arbitrary. See docs: portal internals, add-survey.html.

hosting_institution is AusMT's own export-side role (who hosts the archive), never a contributor's claim about their survey, so the form OFFERS every other role and simply does not show it. See docs: portal internals, add-survey.html.

A contributor's citation wording is ALWAYS source_provided: they are telling us how the dataset is already cited. `ausmt_generated` describes wording AusMT composed and is never a contributor value. See docs: portal internals, add-survey.html.

The marker written above the row seeded from the essential Organisation, and the note written above a pasted citation identifier. See docs: portal internals, add-survey.html.

organisationsEmit: the organisations[] rows to write. See docs: portal internals, add-survey.html.

a row needs a name to count

a named row with no role ticked states nothing: dropped

acknowledgementsEmit: rows worth writing (the wording IS the row, so a textless row is dropped) with a vocab-guarded bare type token and an optional quoted source.

citationIdentifierRow: the ONE related_identifiers row a pasted citation identifier becomes. See docs: portal internals, add-survey.html.

not an identifier shape we can type honestly

Required (browser/full submission): small set; everything else is a warning at most.

16 chars: 15 digits + final check char

Message mapping: HTTP status (+ parsed JSON body or null) -> plain human text (NO HTML; the page escapes it through esc at render time). See docs: portal internals, add-survey.html.

deriveSlug: the project name -> the auto folder name shown in the slug chip. See docs: portal internals, add-survey.html.

64 KB: bounded prefix, never the whole file

submitter + declarations (submission envelope; email stays private, never published)

recommended (warnings only)

Provenance-identifier completeness: the hint now keys off the NEW carrier, the identifiers-by-level related_identifiers list (the single place a dataset DOI / collection PID / archive handle is recorded, matching the curator editor's "This dataset elsewhere"). See docs: portal internals, add-survey.html.

DATAID naming gate: a MISSING DATAID does not block, the station id auto-derives from the filename and is flagged for curator review (a WARNING, and a package note). See docs: portal internals, add-survey.html.

Station-location gate (softened): BLOCKING only when the DMS resolver actually found a HEAD/INFO conflict/anomaly. Otherwise the stations are just plotted with an informational nudge (no checkbox wall). See docs: portal internals, add-survey.html.

dms_sign_ambiguous | info_anomalous

Attribution capture: persist the uploader's licence declaration (who + when), and any upstream source dataset. declared_date is a bare ISO scalar derived from the tsUTC seam (or an explicit m.declared_date). See docs: portal internals, add-survey.html.

Identifiers-by-level (tier 2) + publications built from the publication fields. A row/entry is emitted only when it carries an identifier/DOI; empty tiers stay empty lists.

"Does this dataset already have a citation or DOI?" -> the pasted identifier becomes ONE typed related_identifiers row, deduped against an existing "This dataset elsewhere" row (a contributor who listed it in both places gets one row, not two). See docs: portal internals, add-survey.html.

backward-compatible alias

semver; see release policy

optional finer geographic facet

The two RETIRED flat credit keys are NEVER written. See docs: portal internals, add-survey.html.

"Who led this survey?" -> ONE ProjectLeader contributors row, FIRST (it is the question asked first), deduped against an identical typed row so naming the lead twice does not credit them twice. See docs: portal internals, add-survey.html.

submitter resolved a HEAD/INFO DMS conflict on the confirmation map

Optional acquisition window. Bare scalars; a year or an ISO date. See docs: portal internals, add-survey.html.

primary, backward-compatible

related_identifiers (identifiers by data level). Each row states WHAT it points at (`identifies`, an NCI Table 1 level); the DataCite `relation` DERIVES from that server-side and is NOT emitted here. See docs: portal internals, add-survey.html.

The contributor's intent survives into curation as a COMMENT above the row: they told us this identifier is how the dataset is cited, and only a curator may turn that into a designation. See docs: portal internals, add-survey.html.

bare vocab scalar (guarded)

bare vocab scalar (guarded)

bare guarded vocab token

organisations[] (survey scope section 3). Row 0 is the marked custodian seeded from the essential Organisation; every other row is what the contributor ticked. See docs: portal internals, add-survey.html.

bare vocab scalar (guarded)

bare vocab scalar (guarded)

QUOTED ISO string (validated shape / tsUTC-derived). See docs: portal internals, add-survey.html.

time_series: pointers only. The hard-coded collection_pid null is retired, a collection DOI/PID is a related_identifiers row (identifies: collection). See docs: portal internals, add-survey.html.

publications: built from the DOI-first publication rows (each {author,year,title,journal,doi}, harvested from Crossref/DataCite or hand-entered). See docs: portal internals, add-survey.html.

YYYYMMDDTHHMMSSZ

YYYY-MM-DD from the tsUTC seam

ROR response parsing, robust across API v1 ({name, country.country_name, acronyms}) and v2 ({names:[{value,types}], locations:[{geonames_details.country_name}]}). See docs: portal internals, add-survey.html.

v1

v2

v1

v2

v1

v1

v2

query items are bare orgs; affiliation items wrap in .organization, handle both

drop anything un-nameable / un-identifiable

Fold the repeatable publication rows (each {author,year,title,journal,doi}, harvested or hand-entered) into the emission list buildSurveyYaml writes. See docs: portal internals, add-survey.html.

legacy single-field fallback: the flat pub/pub_doi pair.

Slug-collision awareness: the served surveys.json is {surveyName: SMETA}, each entry carrying its published `slug`. servedSlugMap folds that into {slug: surveyName} so a derived slug can be checked against the ALREADY-PUBLISHED set. See docs: portal internals, add-survey.html.

first published slug wins (survey names are unique keys anyway)

Station-count context: surveys.json carries no per-survey station count, so the "(N stations)" the collision warning shows is derived from the served catalogue.json (an array of station rows whose index 1 is the survey NAME). See docs: portal internals, add-survey.html.

---------- UI wiring (browser only) ----------

----- identifiers-by-level rows (tier 2). Mirrors the curator "This dataset elsewhere" editor: an `identifies` level <select> FIRST (human labels, exact vocab value), then the identifier, its type, and an optional custodian. See docs: portal internals, add-survey.html.

Normalise a pasted DOI resolver URL ONLY when this row's type is DOI; a URL-typed row keeps its URL.

----- instrument systems: manufacturer + model rows (models depend on manufacturer) -----

----- funding rows (organisation + ROR + grant id/title + DOI); ROR reuses the lookup helper.

reuse ROR lookup for the funding organisation field

Normalise a pasted resolver URL in the funding DOI slot

----- DOI-first publication rows. See docs: portal internals, add-survey.html.

not a complete DOI yet, stay quiet

harvestDoi is total (never throws)

a newer edit in THIS row superseded this reply

PII-free

degrade to manual, PREFILL partial without clobbering anything the contributor already typed

PII-free

debounce

one publication row present by default

----- Credit: creators[] (the plain-language citation-authorship question). Basic tier: an ordered list of citation names, each a person or (org checkbox) an organisation, ORCID/ROR optional. See docs: portal internals, add-survey.html.

ORCID for a person, ROR for an organisation

a credited party needs a name; order = citation order

one creator row visible by default (the primary credit question)

----- Credit: contributors[] (who did what). Advanced tier: typed rows adding a name_type <select> and the fail-closed role <select> (the 8 DataCite tokens, CONTRIBUTOR_ROLES). See docs: portal internals, add-survey.html.

----- organisations[] rows ("Which organisations were involved, and how?"). See docs: portal internals, add-survey.html.

a row needs a name to count

----- acknowledgements[] rows ("Is there wording you must include?"). The wording IS the row, so a textless row is dropped at emit time; the type <select> only offers the candidate vocab. See docs: portal internals, add-survey.html.

the wording is the row

----- The citation question's "what does it point at?" <select>. Same NCI Table 1 vocabulary and labels as the tier-2 identifier rows; its DEFAULT is "let the curator decide", which omits the key rather than guessing a level on the contributor's behalf. See docs: portal internals, add-survey.html.

----- ORCID format check (format only; no API/auth) -----

PII-free

URL/Handle/RAiD row: leave as-is

----- slug: AUTO-DERIVED from the project name (within the length and charset rules of slugValid), shown as an editable chip. The derived value is a live convenience; the moment the submitter edits the slug themselves it stops tracking the name (slugTouched). See docs: portal internals, add-survey.html.

Slug-collision awareness: the derived slug can already match a PUBLISHED survey (e.g. "vulcan 2022" -> vulcan-2022, already served). See docs: portal internals, add-survey.html.

charset-valid: check the collision set (exists-with-context). Never blocks, only informs.

----- ROR organisation lookup (live, debounced; suggestions only; name shown first) -----

Use the name-search `query` endpoint, NOT `affiliation`: the affiliation matcher is built for parsing full publication affiliation strings (NER-style) and mis-ranks bare names, e.g. "University of Adelaide" returns "University of Aden" (score 0.97. See docs: portal internals, add-survey.html.

wires an organisation text input -> ROR suggestion box -> fills a ROR field; on pick, also normalises the (user-confirmed) organisation name. See docs: portal internals, add-survey.html.

PII-free: no org name/ID sent

offline/aborted, silent; manual entry still works

----- access level: reveal the embargo date + access contact only for a non-open level . Same show/hide idiom as #gatewayBlock / #dmsChoice. See docs: portal internals, add-survey.html.

Per-EDI rename preview: shows "originalname.edi → ROX000.edi" so the submitter sees the DATAID-based packaged name BEFORE uploading. See docs: portal internals, add-survey.html.

Softened DATAID gate: a missing DATAID auto-derives from the filename and is flagged for the curator (amber), it does not block. A real DATAID renames the packaged file (in the accent colour).

Per-row remove: one delegated listener (data-i indexes the `files` array). See docs: portal internals, add-survey.html.

EMTF XML is a TEXT format like EDI, so it is read as text and its bytes are the UTF-8 encoding of that text, the same convention the EDI branch uses for its sha256. See docs: portal internals, add-survey.html.

dataid: extracted once at ingest from the >HEAD block (bounded prefix). null when absent - the validation gate turns that into a blocking FAIL. See docs: portal internals, add-survey.html.

----- map picker -----

THE THREE MAPS ON THIS PAGE WEAR THE PORTAL MAP'S ATTRIBUTION CONTROL: Leaflet's default one carries the flag and the word, which must appear on no map on this site. See docs: portal internals, add-survey.html.

----- confirm station locations (catch wrong coords + resolve HEAD/INFO DMS conflicts) -----

The inline map: stations are plotted the instant files land. Guarded on Leaflet, so it degrades to just the count when the map library is unavailable (e.g. the jsdom interaction driver). See docs: portal internals, add-survey.html.

dms_sign_ambiguous | info_anomalous

The DMS resolver + confirmation checkbox appear ONLY when a real conflict/anomaly is found.

No conflict -> an informational nudge, no checkbox wall.

Only EDIs are parsed in the browser, so only their stations plot. See docs: portal internals, add-survey.html.

PII-free

----- shared package builder: ONE builder feeds BOTH the download and the direct- upload paths, so the bytes are identical either way). See docs: portal internals, add-survey.html.

MTH5 files are NOT renamed (they carry no single EDI DATAID; a station map lives inside the HDF5). source_filename == the packaged name here, uniform provenance across every tf entry.

PII-free

DOM build = injection-safe

offline / file:// / none yet -> silent; manual entry still works

exact id match -> prefill the EMPTY fields only, never clobber what the contributor typed

a case/space-only variant of an existing id is almost certainly a typo -> warn

PII-free, no ids

ancient/file://, degrade silently

network error/timeout/HTML -> ABSENT; stay hidden

----- key request (a client-side stub; the endpoint is the sibling security work's). See docs: portal internals, add-survey.html.

Same neutral message whatever happens, no enumeration. Fire-and-forget; never reveal the result.

count only, no email, no result

Submit flow. The submit key is RADIOACTIVE: it lives only in the password input and, transiently, in the X-AusMT-Submit-Key request header. See docs: portal internals, add-survey.html.

the live XMLHttpRequest, so Cancel can abort it

engaged SYNCHRONOUSLY on click (before the async build) so a fast

double-click cannot start a second build/upload (double-submit guard)

double-submit guard

Cancel only meaningful while the XHR is live

already building or in flight

1. Validation gate, same gate as packaging; any FAIL blocks.

2. Submitter-ORCID CHECKSUM (fail fast, the server enforces ISO 7064 MOD 11-2 and would 400 after a full upload). See docs: portal internals, add-survey.html.

3. Empty submit key blocks.

Engage the double-submit guard NOW, synchronously, before the async package build, and clear the previous result panel. Any failure below re-enables via setSubmitting(false).

4. Build the package via the SHARED builder (byte-identical to the download path).

5. POST via XMLHttpRequest (upload progress + Cancel). See docs: portal internals, add-survey.html.

count only, no ids, no key, no email

literal same-origin relative path

the ONLY place the key goes on the wire

code only, no id, no key, no email

Response rendering: EVERY server-derived string goes through esc. The status link is an anchor ONLY when statusUrlSafe accepts the server's status_url (else the id is shown, no link). See docs: portal internals, add-survey.html.

plain text (no HTML) from the pure mapper

start with one funding row

```

## portal/releases.html

#### The token block every portal page declares verbatim

```text
The token block every portal page declares verbatim; see the index.html notes.
tests/test_theme_tokens.py holds every copy to the same values.
```

#### Uniform chrome: the header below is about.html's

```text
Uniform chrome: the header below is about.html's, copied rather than shared because the portal
ships as classic static pages with no template step. tests/test_header_geometry_parity.py compares
every surface's header with the one contract, so the copies cannot drift apart.
```

#### flex-wrap is a term of the header's HEIGHT

```text
flex-wrap is a term of the header's HEIGHT: three 112px tabs must be free to stack on a narrow
viewport. Character-identical on every surface wearing the chrome.
```

#### One footer, three regions: the MTCAT link LEFT, the AuScope ...

```text
One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the AuScope and
NCRIS lock-up RIGHT. The rule set below is index.html's, character for character, where the zone
geometry and the two container states are stated once; tests/test_footer_regions.py holds all seven
surfaces identical. The two .orglockup rules are shared with every surface whose footer draws the
lock-up: 30px tall with the width following the artwork, and a negative block margin of 5.625px that
makes the anchor's margin box one footer text line (12.5px at line-height 1.5), so the lock-up never
sets a row's height and the sticky footer keeps the height its text gives it, 33.75px on one row and
56.5px on two. STICKY, not fixed, so it keeps its box in flow and body is a viewport-tall column;
below 560px of viewport it returns to ordinary flow.
```

#### The AuScope mark, then AusMT's name set at the AuScope logo's proportions

```text
The AuScope mark, then AusMT's name set at the AuScope logo's proportions, the name linking the
portal root; none of the three tabs is this page, so none is active, and the right zone is the
tagline.
```

#### The site's ONE footer

```text
The site's ONE footer, the same strings and the same targets index.html carries. A sibling of
main, not a child of it: only a body-level footer is a contentinfo landmark.
```

#### LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up

```text
LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up. The organisation's name is the
acknowledgement's one link, and the line carries no copyright clause. The page has no status and
the footer carries no control, so the right zone is the AuScope and NCRIS lock-up alone, the brand
kit's colour PNG linking AuScope in a new tab, at the bottom right of the page.
```

## portal/brand.html

#### Out of the search index and out of the sitemap: this page is an asset ...

```text
Out of the search index and out of the sitemap: this page is an asset shelf reached from About,
and a brand page ranking beside the survey and collection pages would spend the site's own
discovery surface on it. It stays crawlable on purpose, because a robots.txt Disallow would stop
the crawler ever reading the noindex below.
```

#### flex-wrap is a term of the header's HEIGHT

```text
flex-wrap is a term of the header's HEIGHT: three 112px tabs must be free to stack on a narrow
viewport. Character-identical on every surface wearing the chrome.
```

#### One footer, three regions: the MTCAT link LEFT, the AuScope ...

```text
One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the AuScope and
NCRIS lock-up RIGHT. The rule set below is index.html's, character for character, where the zone
geometry and the two container states are stated once; tests/test_footer_regions.py holds all seven
surfaces identical, so an edit here that is not an edit there fails. The two .orglockup rules are
shared with every surface whose footer draws the lock-up: 30px tall with the width following the
artwork, and a negative block margin of 5.625px that makes the anchor's margin box one footer text
line (12.5px at line-height 1.5), so the lock-up never sets a row's height and the sticky footer
keeps the height its text gives it, 33.75px on one row and 56.5px on two. STICKY, not fixed: it
keeps its own box in flow, so the last line of the page is never hidden under it, which is why body
is a viewport-tall column and main takes its free space. Below 560px of viewport it would cover most
of a phone screen, so it returns to flow, where the lock-up's stacked row adds one text line.
```

#### The AuScope mark, then AusMT's name set at the AuScope logo's proportions

```text
The AuScope mark, then AusMT's name set at the AuScope logo's proportions, the name linking the
portal root; the tagline is the right zone's. The AusMT symbol this page offers for download is
AusMT's product mark, carried by the documentation sidebar and the social card; the site's favicon
and app icons carry the AuScope mark, and the page says so in its Mark section; every header opens
with the same mark.
```

#### LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up

```text
LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up. The organisation's name is the
acknowledgement's one link, and the line carries no copyright clause. The page has no status and
the footer carries no control, so the right zone is the AuScope and NCRIS lock-up alone, the brand
kit's colour PNG linking AuScope in a new tab, at the bottom right of the page.
```

## portal/404.html

#### One footer, three regions: the MTCAT link LEFT, the AuScope ...

```text
One footer, three regions: the MTCAT link LEFT, the AuScope acknowledgement CENTRE, the AuScope and
NCRIS lock-up RIGHT. The rule set below is index.html's, character for character: this page carries
the token block like every other, so the tokens reach the page Caddy serves for any unmatched path
too. The two .orglockup rules are shared with every surface whose footer draws the lock-up: 30px
tall with the width following the artwork, and a negative block margin of 5.625px that makes the
anchor's margin box one footer text line (12.5px at line-height 1.5), so the lock-up never sets a
row's height and the sticky footer keeps the height its text gives it, 33.75px on one row and 56.5px
on two. tests/test_footer_regions.py holds all seven surfaces identical.
STICKY, not fixed: it keeps its own box in flow, so body is a viewport-tall column and the last line
is never hidden under it; below 560px of viewport it returns to ordinary flow.
```

#### LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up

```text
LEFT the MTCAT link, CENTRE the acknowledgement, RIGHT the lock-up. Every href and every src are
root-absolute, because this document answers any address at any depth.
```

## portal/src/analytics-shim.js

#### Analytics no-op shim - EXTERNAL file so no page needs an inline ...

```text
Analytics no-op shim - EXTERNAL file so no page needs an inline <script> for it (inline script
on index.html was the only thing forcing CSP 'unsafe-inline' there; extracted so the
deployed Caddy policy can be strict script-src 'self' everywhere except add-survey.html, whose
application code is still one intentional inline block).
Safe no-op queue so track() calls never error when analytics is disabled (the default).
```

## portal/src/data.js

#### The portal computes nothing

```text
The portal computes nothing. It loads generated JSON products (incl. survey metadata and
build provenance). build_provenance.json is optional: older data sets still load without it.

POSITIONAL CONTRACT - these files are arrays read BY INDEX (no field names). The SINGLE SOURCE is
contract/columns.json, generated into engine/extract/_contract.py + portal/src/contract.js by
`python contract/generate.py`; the human reference is docs/docs/developer/data-files.md. The portal
reads columns through contract.js's NAMED index maps - r[C.*], sc[SC.*], t[T.*] - so a reorder in
columns.json regenerates the indices and no consumer can silently lag. Legend (index -> name):
  CAT[i]  r[]  = [0 id,1 survey,2 lat,3 lon,4 pmin,5 pmax,6 nper,7 comps,8 type,9 region,
                  10 file,11 coord_flag,12 ausmt_id,13 edi_available,14 sha256,15 site_name]
  SCI[i]  sc[] = [0 q,1 qb,2 rr,3 sw,4 alg,5 dim,6 p3d,7 gd,8 ellip,9 skew,10 mre,11 decades]
  TFD[i]  t[]  = (filled one survey at a time by loadSurveyCurves, below)
                 [0 periods,1 rho_xy,2 rho_yx,3 phs_xy,4 phs_yx_adj,5 tip_mag,6 pt_min,7 pt_max,
                  8 pt_az,9 pt_beta,10 rho_xy_err,11 rho_yx_err,12 phs_xy_err,13 phs_yx_err,
                  14 tzx_re,15 tzx_im,16 tzy_re,17 tzy_im]   (18 columns; tip_mag kept for compat).
To change a column: edit contract/columns.json, run `python contract/generate.py`, then data-files.md. APPEND, never reorder.
Data files are produced by the AusMT engine. By default they are served from the portal's own
./data/ directory; a deployment may instead point at a remote base (AUSMT_CONFIG.data_base_url,
e.g. the engine's gh-pages URL) so the portal and its data can live in separate repos.
```

#### Hydration fetches carry the low priority hint: they share the ...

```text
Hydration fetches carry the low priority hint: they share the connection with anything the user
does next (a drawer open, a tile fetch), and none of them is awaited on the first-paint path.
Browsers without priority hints ignore the field; the value must stay a VALID hint ("low"), as
supporting browsers throw on an unknown one.
```

#### ---- PHASE 1: the first-paint set ...

```text
---- PHASE 1: the first-paint set ---------------------------------------------------------------
Everything the map dots, the filter rail and the survey/collection views need, and nothing else:
catalogue.json (~320KB, REQUIRED: it IS the dots) + surveys.json (REQUIRED: the per-survey metadata
every card and drawer header reads) + the four SMALL optionals. All SIX are issued together.
The transfer-function curves are in neither phase: each survey's curve file is fetched when a station
of that survey first opens (loadSurveyCurves, below). The whole-corpus tf.json was 16,405,514 bytes
encoded (47,442,001 decoded) on a first visit measured on the live site, and the dots must not wait on
curves no reader has asked for. Issuing the optionals sequentially would stack round trips on the
first paint, so the optionals must not wait on each other either.
```

#### build.json (build_id/engine_commit/source_commit/generated), optional ...

```text
build.json (build_id/engine_commit/source_commit/generated), optional and tolerant of absence
(older builds predate it); the new-build check compares against it, and no page text shows it.
No skew-handshake check here yet (comparing this against a contract hash the portal itself
carries); that waits on the contract-hash plumbing.
```

#### Optional coordinate-policy markers (ausmt_id -> ...

```text
Optional coordinate-policy markers (ausmt_id -> 'generalised'|'withheld'), emitted
by the engine ONLY when a survey has a non-exact station. Absent for an all-exact corpus (the common
case) => {} => no badges. Same tolerant-of-absence pattern as collections/build above.
```

#### ---- PHASE 2: background hydration ...

```text
---- PHASE 2: background hydration --------------------------------------------------------------
The products every view may read, issued AFTER phase 1 settles (they would otherwise contend with the
catalogue for the same connection) and awaited by NOBODY on the first-paint path: sci.json and
ts_access.json. Each assigns its global and settles its own gate, so a consumer waits only for the
product it actually reads. Returns the two gates so a caller (and the headless drivers) can observe
hydration. Two products are not here because most visits never need them: the curves (per survey, when
a station opens) and the download manifest (loadManifest, below). The manifest's gate is set to
"pending" here all the same, so no surface can read its absence as "nothing is served".
```

#### A sci FAILURE is not absence

```text
A sci FAILURE is not absence. First paint must not depend on it, so a failure is recorded
as "failed" and the product falls back to an EMPTY array; the empty array keeps every positional deref
safe, and hydrFailed() is what the consumers render, so a broken build is never mistaken for a station
that genuinely has no processing record. A survey's curve file follows the same rule under its own gate.
```

#### ts_access.json is OPTIONAL by contract - the engine writes it only when ...

```text
ts_access.json is OPTIONAL by contract - the engine writes it only when the
register projects at least one open, verified route, so a 404 IS the honest absence and there
is no "failed" state to report. The fallback is {} rather than null so every consumer reads one
shape, and the difference the Availability controls render is TSACC===null (still in flight)
against an empty object (this deployment publishes no download index).
```

#### ---- the response curves, one survey at a time ...

```text
---- the response curves, one survey at a time -------------------------------------------------
A survey's curve file (its surveys.json entry names it in tf_url, always tf/<slug>.json) holds that
survey's tf rows in catalogue order: row k belongs to the survey's k-th station in catalogue order. The
station drawer asks for it (loadSurveyCurves(slug)) the first time a station of that survey opens, and
places row k at that station's index in TFD, so tfRow(i) reads exactly as it did when TFD was the whole
tf.json. One request per survey per visit: the Promise is memoised per slug, a second station of the
same survey resolves from TFD at once, and a failed load stays failed (the drawer says so rather than
retrying on every open).

Each survey has its own gate, HYDR["tf:<slug>"], set to "pending" the moment the load starts, so
hydrGate renders the same loading and could-not-load blocks it renders for every other late product.
A file whose length differs from the survey's station count is a failure, never a partial load: there
is no key on the wire, so a short file would put one station's curves on another. The request carries
no low-priority hint, because a reader is waiting on it.

A same-length file from a different build would pass that check and still misplace every row, and a
page can outlive its build by hours (every product is served no-cache, so a curve file fetched late
comes from the build that is live then, not the one the catalogue in memory came from). So once the
rows land, build.json is re-read and compared with the boot's BUILDID (buildMoved). A different
build_id refuses the rows: the gate settles "failed", the drawer says the curves could not be loaded,
and the snackbar offers the reload (announceNewBuild, the build check's own message). The re-read
comes AFTER the rows, not beside them: a build swap is atomic, so a file from the new build always
means build.json already names the new build, while a parallel read could see the old build.json and
then the new file. An absent build.json, or a boot that had none, is not a change.

A build that predates the per-survey files names no tf_url on any survey and serves only tf.json; a
portal image deployed ahead of its data build meets one. Then (curvesPredateSplit) loadAllCurves
fetches tf.json once per visit, checks it holds one row per station, and every survey's load takes
its rows from it by catalogue index, under the same build re-read. A survey with no tf_url in a build
where other surveys have one is a defect, not an older build, and fails like a 404 does; a tf_url that
fails never falls back to tf.json.
```

#### ---- the download manifest, on demand ...

```text
---- the download manifest, on demand ----------------------------------------------------------
manifest.json was 2,026,061 bytes encoded (14,825,691 decoded) on a first visit measured on the live
site, and only the surfaces that offer files read it. loadManifest() fetches it once per visit, the
first time one of them is used, and every consumer awaits that one Promise (MANIFEST_READY):
  * switching the sidebar to Select (the Download block's rows and zip sizes);
  * selecting a station drawer's Files or Provenance tab (the Files rows, the Provenance format badges,
    lineage formats and API line read it), and clicking the header Download EDI before it has landed;
  * opening a survey drawer (its bundle grid);
  * every selection export (the EDI zip and the per-format zips await it before packaging, so no
    station silently takes the legacy fallback path).
Opening a station drawer does not load it: the Response tab, the one a station opens on, reads
nothing from it, and the header Download EDI is decided by the survey's access gate alone until it
lands (headerDownloadBtn, below). Until it lands the gate reads "pending" and every surface that reads
it shows its loading state; those surfaces sit on the tabs that start the load, so a loading state is
not shown to a reader with nothing in flight. When it lands main.js manifestLanded re-renders the open drawer and repaints the Download
block. A 404 is the honest absence (MANIFEST=null, as before), not a failure. A harness that assigns
MANIFEST directly leaves the gate "ready", and loadManifest then fetches nothing.
```

#### ---- download manifest resolver: the distribution backbone ...

```text
---- download manifest resolver: the distribution backbone -----------------------------------
manifest.json indexes every downloadable artifact: per-station files (EDI/EMTF-XML) and per-survey
bundles (EDI zip / survey MTH5), each with a portal-RELATIVE url + size + sha256 + tier. The portal
joins each url onto data_base_url via dataUrl() - so migrating a tier to NCI later is a manifest
change with zero consumer edits. tier=nci rows carry an ABSOLUTE NCI fileServer url that dataUrl()
passes through unchanged and renders as a live download link (url is null only if a row is unresolvable).
```

#### ONE ausmt_id -> served-rows index over files[], built once per manifest ...

```text
ONE ausmt_id -> served-rows index over files[], built once per manifest and shared by every consumer.
Filtering the whole files[] array per call is nothing for a drawer opened once and quadratic for the
selection panel: paintExportSizes asks it per selected station on every keystroke, so at corpus scale
(3k stations selected, ~9k manifest rows) one repaint walks ~27M rows and takes 670ms, on the input
path. Measured 18ms at 500 stations, 77ms at 1000, 290ms at 2000: the cost grows with the SQUARE of the
corpus, so it is invisible in every fixture and worst on the full selection.

The cache is keyed on the MANIFEST OBJECT ITSELF, not on a "loaded" flag or a reset call. MANIFEST is
assigned whole (data.js hydration, and the drivers/harnesses that poke it directly) and never mutated in
place, so identity is exactly the invalidation signal, and a caller that swaps the manifest cannot forget
to invalidate a cache it does not know exists. A cache that had to be reset by hand would go stale
silently, showing one manifest's files under another's, which is worse than the cost it saves.

The returned array is SHARED and must be treated as read-only: every caller reads it with find/some/
filter. Copying per call would defeat the point on the very path this exists for.
```

#### ---- the time-series hand-off index ...

```text
---- the time-series hand-off index ---------------------------------------------------------------
ts_access.json indexes the archive routes this deployment may hand a reader off to:
{ausmt_id: {level token: {bytes, url_path}}}. MEMBERSHIP IS THE ACCESS DECISION and it was made in
the build - a withheld, coordinate-gated, adjudication-pending or retired station is absent, and
level_2 (which holds transfer functions, not time series) never appears at all. So no consumer
here re-derives availability from survey metadata; it reads this index and nothing else.
```

#### The archive's own address for one register url_path (the reference ...

```text
The archive's own address for one register url_path (the reference field beside the route).
MIRRORS _stationcheck.ts_access_url (quote(url_path, safe="/")): encodeURIComponent alone eats
`/` and leaves !'()* unescaped where Python escapes them, so the set is spelled out. A mirror,
not a caller, so the agreement is held by the shared vector file
(engine/tests/fixtures/ts_url_vectors.json) pinning both sides; `C5 [REMOTE].zip` is the case.
```

#### The `u` flag is load-bearing, not tidiness: without it the class ...

```text
The `u` flag is load-bearing, not tidiness: without it the class matches per UTF-16 CODE UNIT, so
a code point above the BMP arrives as a lone surrogate and encodeURIComponent throws URIError -
which, from #dlTs, would abort the whole hand-off export with no file and no message. With it the
replacer receives whole code points and encodes their UTF-8 bytes, which is what the Python leaf
does. Pinned by the astral vector in the shared file.
```

## portal/src/doi_harvest.js

#### AusMT DOI citation-harvest core - the SINGLE SOURCE shared by the ...

```text
AusMT DOI citation-harvest core - the SINGLE SOURCE shared by the public Add Survey form
(add-survey.html) and the curator metadata editor (served by the gateway at
/gateway/curator/doi-harvest.js). The contributor-credit model (curator DOI harvest): the curator
publications rows reuse THIS code rather than duplicating it, so a fix to the registry parsing lands
on both surfaces at once. Both consumers load it as a classic external script tag (it attaches to
window.AusmtDoiHarvest); node tests require() it (module.exports). It is PURE of the DOM and, for
harvestDoi, of a live network (the fetch implementation is injected), so the whole module is unit-
tested with a stubbed fetch and never touches the real registries in CI.

The gateway ships a BYTE-IDENTICAL copy at gateway/static/doi_harvest.js (the gateway app image is
content-blind - it cannot read portal/ at runtime); a gateway parity test pins the two equal so the
shared code cannot drift between the two served copies.
```

#### DOI normalisation: fold a pasted resolver URL down to the bare DOI the ...

```text
DOI normalisation: fold a pasted resolver URL down to the bare DOI the validator records. Strips
an http/https doi.org or dx.doi.org (optional www.) resolver prefix and returns the bare 10.x/y
suffix; a bare DOI (no resolver prefix) and any non-DOI string are returned UNCHANGED. Only doi.org
resolver URLs are folded, a URL-typed identifier row keeps its URL.
```

#### Fold a registry author/creator record ([{family|familyName ...

```text
Fold a registry author/creator record ([{family|familyName, given|givenName, name}]) into a compact
"Family I, Family I" string (family name + given initials). An organisation author (no family/given, a
bare `name`) rides through verbatim. The FULL author list is kept (no data loss); formatCitation does
the "et al." truncation for the compact preview only.
```

#### Parse a Crossref /works/<doi> payload ({message:{...}}) to the emission ...

```text
Parse a Crossref /works/<doi> payload ({message:{...}}) to the emission shape {author,year,title,
journal,doi}. Best-effort and total: a missing key yields "" for that field, a non-object payload
yields null (a miss, not a crash). Journal is container-title; year is issued.date-parts[0][0].
```

#### Parse a DataCite /dois/<doi> payload ({data:{attributes:{...}}}) to the ...

```text
Parse a DataCite /dois/<doi> payload ({data:{attributes:{...}}}) to the same emission shape.
titles[].title -> title, creators[] -> author, publicationYear -> year, container.title or publisher
-> journal (dataset DOIs carry a publisher, not a journal). Same total/guarded posture as parseCrossref.
```

#### Compact human citation for a read-only preview line: "Kay B, Heinson G ...

```text
Compact human citation for a read-only preview line: "Kay B, Heinson G, et al. (2023). Title. Journal."
Three or more authors collapse to the first two + "et al." (the stored author field keeps the full
list). Omits any empty segment cleanly; falls back to the bare DOI when there is nothing else to show.
```

#### Harvest one DOI's metadata: Crossref first (journal papers), DataCite ...

```text
Harvest one DOI's metadata: Crossref first (journal papers), DataCite on any Crossref miss/404
(dataset DOIs). Async and PURE of the DOM; the fetch implementation is INJECTED so tests stub it and
never touch the real network. Returns {ok:true, source, pub} when a registry yields a record WITH A
TITLE (the citation's human anchor -> a confident preview). A thin record (no title) or a total miss
returns {ok:false, reason, pub}, where pub carries whatever partial data exists (at least the DOI) so
the row can expand the manual fields PREFILLED. A non-DOI string never fetches. Every fetch is
try/caught so a network error, a non-JSON body, or a blocked request degrades to a graceful miss.
```

## portal/src/drawer.js


#### The survey abstract keeps its paragraphs

```text
The corpus writes a multi-paragraph abstract as one line per paragraph, so SMETA[sv].blurb carries a
newline at each break. The drawer's abstract element is `.dim.abstract`, styled white-space: pre-line
in index.html, so the breaks render as breaks; the text is still escaped, never parsed as markup. The
static survey page does the same by emitting one prose element per line (engine survey_page).
```

#### drawer.js - station/survey/provenance/citation/download rendering for ...

```text
drawer.js - station/survey/provenance/citation/download rendering for the detail drawer.
A station/survey/provenance file split is a tracked deferred refactor:
feasible (classic scripts, hoisted globals) but low-priority churn for one cohesive concern, and the
no-build smoke harness can't fully verify drawer rendering, so it's its own task - not a loose marker.
```

#### Station drawer (science first), survey cards, survey story, citations

```text
Station drawer (science first), survey cards, survey story, citations. All event handling is
delegated (no inline onclick): .close buttons, [data-act] card actions, [data-cite] citation
copy, [data-prod] product tiles. Cross-module calls (setView/map/refresh) happen at event
time only. Citations live here because this is the only consumer.
```

#### The drawer is a dialog

```text
The drawer is a dialog. role + a base aria-label are set here (index.html's #drawer
element is declared in index.html, so the ARIA is stamped from JS); openStation/openSurvey refine the
aria-label per subject. tabindex=-1 lets us move focus onto the container as a fallback. This does not
disturb the tab keyboard nav (its handler is scoped to [role="tab"] descendants).
```

#### preventScroll: on the FIRST open the drawer is still ...

```text
preventScroll: on the FIRST open the drawer is still transform:translateX(102%) off-screen mid-slide,
so focusing its .close button makes the browser scroll documentElement ~428px left to reveal the
off-screen target, then snap back when the .16s slide settles - a visible page-wide bounce. preventScroll
keeps focus (accessibility) without that scroll-into-view. Guarded fallback for engines lacking the option.
```

#### A dim backdrop shown behind the drawer while it is open on the Surveys ...

```text
A dim backdrop shown behind the drawer while it is open on the Surveys /
Collections / collection-detail views (where the drawer floats over full-width content). NOT on the
map view: there the drawer sits side-by-side with the map, so no scrim. Clicking the backdrop closes
the drawer. It lives in #content BENEATH the drawer and the drawer's left-edge resize handle
(both higher z-index in index.html), so the resizer keeps working. Guarded for the headless harness.
```

#### Two-phase boot: WHAT the drawer is currently showing ...

```text
Two-phase boot: WHAT the drawer is currently showing: {kind:"station",i} | {kind:"survey",sv} | null,
so a phase-2 product landing can re-render exactly that subject in place (rehydrateOpenDrawer). null means
"nothing that reads a phase-2 product is on screen": the drawer is shut, or something that builds its own
markup (the strike rose) owns it.
```

#### ---- two-phase boot: the loading surfaces ...

```text
---- two-phase boot: the loading surfaces ------------------------------------------------------
The drawer is the densest consumer of the late products (a survey's curve file -> the response curves;
sci.json -> the processing/screening rows; manifest.json -> every served-artifact row, badge and
download tile), and
almost every one of those surfaces has an HONEST-ABSENCE rendering: "not currently available", "not
recorded", "not stated in EDI", "none currently served", "not evaluated". Each of those is a CLAIM about
the corpus. None of them may be shown for a product that is merely still in flight, so every such site
below routes through hydrGate(): pending -> a loading state; failed -> an explicit could-not-load line;
ready -> the untouched pre-existing rendering. The open drawer re-renders when each gate settles
(rehydrateOpenDrawer), so nothing that showed a loading state stays showing one.
```

#### A hydration re-render rewrites the whole drawer, which would otherwise ...

```text
A hydration re-render rewrites the whole drawer, which would otherwise snap every expander shut under a
reader who opened one, up to three times (once per gate) across a multi-second hydration window. Record
which <details> are open by their summary text (stable across a re-render, and the only key that survives
an innerHTML rewrite) and put them back. A summary whose text legitimately CHANGES with hydration simply
fails to match and reverts to its default state, which is the pre-fix behaviour, never worse. Guarded for
the stubbed-DOM smoke harness (querySelectorAll -> []).
```

#### Activate one drawer tab (ARIA roving-tabindex + hidden toggle)

```text
Activate one drawer tab (ARIA roving-tabindex + hidden toggle). Degrades to a no-op under the smoke
harness (stubbed drawer with querySelectorAll()->[]). Falls back to the first tab for an unknown name.
Two-phase boot: the active tab is remembered so a hydration re-render (rehydrateOpenDrawer) puts the
reader back on the panel they were reading, not back on the default Response tab.
```

#### The display gate, factored: the served-EDI descriptor for a station ...

```text
The display gate, factored: the served-EDI descriptor for a station, {sub,st,d}. When access REFUSES
(a non-open survey with no served EDI artifact) d is null, so neither the header Download action, the
Overview primary-download tile, nor the Files "Transfer function" tile offers a download affordance - 
they say "embargoed"/"metadata only" instead. An OPEN survey keeps today's exact tile text (byte-for-
byte), including the "EDI (via source archive)" fallback the pins assert is ABSENT when embargoed.
```

#### Two-phase boot: the manifest loads on demand, so before it lands ...

```text
Two-phase boot: the manifest loads on demand, so before it lands there is no honest answer here:
the served-artifact branch and BOTH fallbacks ("EDI (via source archive)" / the embargo wording) are
claims about what this deployment serves. Report the pending state with NO download affordance (d:null;
headerDownloadBtn does not call this while the manifest is pending), and let MANIFEST_READY re-render
the drawer into the real descriptor.
```

#### The sticky-header Download EDI action

```text
The sticky-header Download EDI action. Renders NOTHING where the gate refuses (no download
affordance for an embargoed/metadata-only station) - otherwise a primary button routed through the
same [data-prod] dispatch as the product tiles.
Two-phase boot: rendering NOTHING is precisely this function's embargo signal, so a manifest that has
not landed must not be allowed to borrow it. ediDescriptor returns d:null while the manifest is pending
(correctly: it cannot yet know the route), which would silently render an OPEN-access station as
embargoed: absence by omission, the same defect surveyBundleTiles gets a loading tile for. The access
gate alone already answers whether there is a download: an open-access station always has a route (a
served file, else the legacy edi/ path or its source archive), and an embargoed or metadata-only one
has none. So before the manifest lands the header renders "Download EDI" for an open-access station
(data-prod "edi-resolve") and nothing for a gated one. The click (resolveEdi) awaits loadManifest,
then takes the route ediDescriptor resolves; when the manifest lands manifestLanded re-renders the
header into the resolved button.
```

#### (The Overview "primary download" tile - overviewDownload(), the gated ...

```text
(The Overview "primary download" tile - overviewDownload(), the gated
descriptor rendered as a single product tile inside the Station summary - is REMOVED. It
duplicated the Files tab's Level 2 EDI row and blurred the summary-vs-downloads separation the tabs draw.
ediDescriptor() above is unaffected and still gates BOTH surviving download surfaces: the sticky-header
Download EDI action and the Files tab's EDI sub-row.)
```

#### The DISPLAY-ONLY APA citation rendered inside the Cite box

```text
The DISPLAY-ONLY APA citation rendered inside the Cite box. Identical to apa() except the trailing
DOI is a resolution-aware HYPERLINK: ok/unknown/absent (uncached) -> a doi.org anchor; reserved -> plain
text (never a dead link, honouring the r2 reserved-sweep posture). The COPY/EXPORT path stays apa()
(plain text) - a citation string that lands on a clipboard must remain text, not markup.
```

#### Licence class/badge routed through the CANONICAL contract tables ...

```text
Licence class/badge routed through the CANONICAL contract tables (contract.js LICENSES) - never
a `startsWith('CC')` guess (which mis-classed CC0/ODbL/ODC-BY and every non-CC open licence, and would
have passed a hostile "CCwhatever"). licCanon normalises aliases + case exactly like exports.canonLic.
licIsOpen = "redistributable" (openly licensed - the 'Open licence' facet + the 'Licence verified' star).
licBadgeState maps the canonical id: redistributable -> ok, recognised-but-not-open -> part, else unk.
```

#### This row is CHROME, not a data slot, and it sits on the same drawer as ...

```text
This row is CHROME, not a data slot, and it sits on the same drawer as the licence /
access row, so it takes the human form. licCanon still does the canonicalisation (aliases, case);
licHuman only decides how the canonical id is READ. The SPDX identifier stays untouched wherever a
machine reads it: the exports, the GeoJSON properties and the citation builder.
```

#### A survey's access.level is authoritative for whether the portal has its ...

```text
A survey's access.level is authoritative for whether the portal has its DISPLAY data. "open" (or
absent, which this reader defaults to open) => served, curves present. The producer emits only the three
ACCESS_LEVELS values. Anything else (embargoed | metadata_only | an unknown value)
=> NON-OPEN: the engine emits EMPTY tf series for these stations (the response curves ARE the embargoed
data), so the drawer must render an ACCESS PANEL in place of the four plots rather than four blank frames.
```

#### Withheld-download copy: the TRUTHFUL access reason for a survey with NO ...

```text
Withheld-download copy: the TRUTHFUL access reason for a survey with NO dataset DOI (so no honest
source-archive pointer exists). Embargo and licence are DISTINCT access states: a licence-restricted
station must never be blanket-labelled as embargoed (same access-integrity discipline as the Kalkaroo
Fix). No em/en dashes in this copy; plain punctuation only.
```

#### The boot-loaded coordinate policy for a station ('generalised' | ...

```text
The boot-loaded coordinate policy for a station ('generalised' | 'withheld' | null),
folded onto s by buildState() from coord_policy.json. The engine masks the VALUE (generalised => 0.1°
cell rendered verbatim, withheld => null lat/lon) AND - for a non-exact station - emits this policy
marker so the portal can badge honestly WITHOUT re-deriving precision client-side (forbidden by the
record). Pure (no DOM/Leaflet) so the jsdom driver exercises it.
```

#### The drawer's lat/lon cell

```text
The drawer's lat/lon cell. Withheld => the honest withheld line (no coords). Generalised => the masked
0.1° cell rendered VERBATIM (never re-rounded - the record forbids client-side re-derivation) PLUS the
"position generalised" badge, so a reader knows the ~0.1° number is a custodian generalisation, not a
precise fix. Exact => the verbatim 6-dp position.
```

#### The identity header for the full-station RESPONSE modal (the expand ...

```text
The identity header for the full-station RESPONSE modal (the expand affordance).
Station id, the source site name when it differs from the displayed id, and the data-type chip on the
first line; survey · organisation on the second; the honest coordinate line on the third. Reuses
coordCellHtml VERBATIM so a masked position is never printed raw here (custodian policy holds inside the
modal exactly as in the drawer), and orgNameLink so the ROR link styling matches the drawer header.
```

#### The location-publicity clause is only asserted when EVERY station's ...

```text
The location-publicity clause is only asserted when EVERY station's position is served exact.
When a custodian has generalised/withheld any station, "locations are public" is FALSE - say so.
(Disclosing that a location is generalised/withheld reveals POLICY, not POSITION.)
```

#### Dataset-maturity model

```text
Dataset-maturity model. Five RECORD-STEWARDSHIP dimensions - how completely a record is
archived, licensed and reproducible, NOT its scientific quality (said in the block's subline). Stars =
achieved count. PURE so the star count is unit-testable: flip m.doi / m.ts and the count changes.
"not recorded" / "not available" phrasing per the honesty rules (never "pending").
Identifier consolidation: the resolution state of the survey's dataset DOI, across BOTH the flat dataset_doi
(engine fallback, m.doi_resolution) and the typed related_identifiers DOI rows. Returns "ok" when at
least one DOI-typed identifier is live-or-uncached (ok / unknown / absent - anything not "reserved");
"reserved" ONLY when a DOI-typed identifier exists and EVERY one is reserved (doi.org's own 404); null
when none is recorded. A reserved DOI is not a working identifier, so it must NOT light the DOI star.
```

#### The AGGREGATE presentation is removed

```text
The AGGREGATE presentation is removed. The "Dataset maturity" heading, the
five-star summary row and the "Record-stewardship maturity ... Not a measure of scientific quality."
explainer are gone; what a reader gets is the ITEMISED list, where every row states its own dimension in
words. The model above is untouched and still drives the per-row stars and their honest notes, so this is
a change of presentation, not of information: the summary said in one number what the rows say in five
lines, and a single star count invited exactly the scientific-quality reading the explainer had to deny.
```

#### Two-phase boot: the "Reproducible" dimension reads sc[SC.sw] (sci.json ...

```text
Two-phase boot: the "Reproducible" dimension reads sc[SC.sw] (sci.json, PHASE 2). An unlit star is a
statement that the dimension was NOT achieved, so the whole LIST waits rather than under-stating a
dimension for a moment and then silently lighting it. With the heading gone the gate is anchored to the
surviving list, and names it in the reader's terms ("stewardship details") rather than by the retired
block title.
```

#### The raw-TS pointer

```text
The raw-TS pointer. A survey's OWN time_series.collection_pid (SMETA.ts_pid) is authoritative
when declared; TS_COLLECTION (the AusLAMP/NCI collection DOI) is only the DEPLOYMENT-WIDE default for
surveys that genuinely belong to that shared collection and declare no PID of their own - never a
stand-in for a survey's dataset DOI (see tsUrlFor's caller sites vs. fetchEdi/exports.js source-citation).
```

#### mth5BundleFor() lived here: the survey's <slug>-tf.h5 bundles[] row ...

```text
mth5BundleFor() lived here: the survey's <slug>-tf.h5 bundles[] row, looked up by slug. It is gone
because every surface that called it was STATION-scoped and therefore reading the wrong scope. The
survey bundle has exactly one surface left, the survey drawer's Downloads grid, and surveyBundleTiles
renders it straight off bundlesForSlug with its two sibling bundles; a second, MTH5-only accessor was
only ever a way for a station surface to reach a survey fact.
A manifest artifact url rendered as the ENDPOINT a reader can GET. A tier=repo row
carries a portal-relative path ("edi/<slug>/<file>.edi") which the hosted site serves under /data/;
a tier=nci row already carries the ABSOLUTE fileServer url, so it is shown verbatim; prefixing /data/
there would print a path that does not exist. Display only; the download path still goes through
dataUrl() (which honours a deployment's data_base_url).
```

#### The Files tab, structured to the NCI data-level standard as a SINGLE ...

```text
The Files tab, structured to the NCI data-level standard as a SINGLE COLUMN of full-width rows
(Packed raw / Level 0 / Level 1 time series -> Level 2 transfer functions with EDI/EMTF-XML/MTH5
sub-rows -> Level 3 models, when ever served -> Publication). Each row carries an explicit ORIGIN tag
("AusMT-derived" vs "source archive") so there is zero ambiguity about what AusMT computed vs what came
from the source. The Phase tensor tile is gone (it is a visual product; it lives in the Response tab).
```

#### Scheme guard: only an http(s) href becomes a product-tile open action ...

```text
Scheme guard: only an http(s) href becomes a product-tile open action (its data-url reaches
window.open). A URL-typed identifier is relatedIdHref's raw value, so a javascript:/data: value
would otherwise route straight into window.open - gate it here and fall through to the reserved /
tsOpen branches (escUrl still guards the block anchor edge).
```

#### THE JOIN RULE, binding

```text
THE JOIN RULE, binding. `m.ts_levels` above is CURATOR-DECLARED and SURVEY-scope;
ts_access.json is CRAWL-VERIFIED and STATION-scope, and the two answer different questions. Read
naively, hasLevel() would gate the hand-off too, so a station with a verified Level 1 file whose
curator never ticked `level1` would read NOT AVAILABLE for a level this deployment can hand it
straight to - exactly the falsehood the verified-at fieldnote exists to prevent. So the ACTION is
driven by the INDEX ALONE and never by hasLevel(); ts_levels keeps its own job, the survey-scope
"exists upstream" sub-text above, and where the two disagree the register wins the station row
while the curator census raises the levels_available gap.

Level 1 is ONE level row with ONE action, format-labelled "Level 1 MTH5 (Transformed Time
Series)". The archive also publishes the same product as NetCDF and the route table can still carry
it (state.js TS_ROUTE_LEVELS), but the portal offers no NetCDF action: a station's level1_netcdf
route reaches the Pointers (JSON) export and nothing on this tab. level_2 reaches none of this by
design.
```

#### The Level 2 MTH5 sub-row is THIS STATION's own transfer-function h5 ...

```text
The Level 2 MTH5 sub-row is THIS STATION's own transfer-function h5: the manifest files[] row with
format mth5 (the h5/<slug>/<station>.h5 family), read from the very same `arts` rows the EDI and
EMTF XML sub-rows beside it read. It must not read mth5BundleFor(m), the SURVEY-aggregated
<slug>-tf.h5 bundles[] row: with a per-station producer in the build (build_portal
emit_station_mth5) that row offers the WHOLE SURVEY under a station heading (reported:
SA026E showed the 1.74 MB survey bundle in place of its own 174,696 B file).
There is deliberately NO fallback to the bundle. A station with no row of its own gets none: the
engine emits no station h5 for a coordinate-generalised or withheld station, exactly as it serves no
EDI for one, so the honest not-available state the EMTF XML row uses is the truthful answer and the
survey bundle is not a substitute for it. That bundle keeps the surface it belongs to, the survey
drawer's Downloads grid (surveyBundleTiles). Download is wired exactly like the EMTF XML row
({prod:"fetch"}), so the pull is counted by the same masked front-door analytics, and the label
stays TF-only honest ("transfer functions").
```

#### Two-phase boot: all three Level 2 sub-rows resolve against the download ...

```text
Two-phase boot: all three Level 2 sub-rows resolve against the download manifest (loaded on demand), and each of
them degrades to a "not currently available" / "via source archive" line, i.e. statements about what the
build actually served. Render the loading state in place of the three rows until the manifest lands
(the time-series rows above and the publication row below read survey metadata from phase 1, so they
are honest immediately and are left alone).
```

#### The MOST SPECIFIC processing-software string available for a station

```text
The MOST SPECIFIC processing-software string available for a station. The
station-level string the source EDI carried (sc[SC.sw], e.g. "Geotools 4.0.5.12583") wins because it
is the one that names a VERSION; the survey-level declared software field (m.software, often the bare
product name) is the fallback; with neither, the honest "not stated in EDI" stands. No version is ever
synthesised. SINGLE SOURCE for the Provenance tab's own row AND the lineage graph node, so the two
surfaces in one tab cannot disagree about what processed this station.
Two-phase boot: the station-level string lives in sci.json (PHASE 2). The fallbacks are honest ONLY once
that row is known: "not stated in EDI" asserts the EDI carried no software field, and the survey-level
m.software would silently win over a station string that simply had not arrived. So while sci is
unresolved this says so instead. PURE (no DOM) as before; the caller escapes it.
```

#### LINEAGE: programs that WRITE transfer-function files they did not ...

```text
LINEAGE: programs that WRITE transfer-function files they did not process. MIRRORED from the engine's
_edi_catalog.KNOWN_WRITERS - keep the two in step. Matched as a case-insensitive substring, so
"WINGLINK EDI 1.0.22" and "Geotools 4.0.5.12583" both hit.
```

#### The lineage's "File written by" cell: the program that SERIALISED this ...

```text
The lineage's "File written by" cell: the program that SERIALISED this station's file, from
station.json's processing.file_written_by. It must not be shown under the heading "Processing software":
that tells the reader Geotools/WinGLink/MTpy processed the data when those tools only exported a file
somebody else's code had estimated. The exporter belongs under its own heading, and a known exporter is
annotated so the distinction is legible without the reader having to know the tool. PURE (no DOM); the
caller escapes it.
```

#### The formats AusMT actually distributes for THIS STATION, dot-separated ...

```text
The formats AusMT actually distributes for THIS STATION, dot-separated with no
ticks and no "(pipeline)" qualifier. It renders inside the station drawer's lineage graph, so every input
must be station-scoped. Availability comes from the SAME sources the Files tab reads: ediDescriptor for
the EDI (its manifest artifact first, then the served-here fallback, and "no" for an embargoed/
metadata-only station, so a withheld EDI is never listed), and this station's own manifest files[] rows
for the two AusMT-derived formats. A format that is not served is simply ABSENT from the list; the old
line asserted "EDI ✓ · EMTF XML (pipeline)" unconditionally, claiming an XML for the 8 surveys the build
pipeline never produced one for and an EDI for embargoed stations.
```

#### Two-phase boot: every input here is a manifest row (loaded on demand)

```text
Two-phase boot: every input here is a manifest row (loaded on demand). Pre-hydration the list would come back
empty and print "none currently served", a false claim about the corpus and exactly the overclaim in
the other direction that this function was written to remove. Say it is loading instead.
```

#### MTH5 reads the STATION's own files[] row, like its two neighbours

```text
MTH5 reads the STATION's own files[] row, like its two neighbours. Reading the survey's
bundles[] row (mth5BundleFor) makes one drawer contradict itself the moment the two disagree:
the Files tab, reading the station row, said "not currently available" while this line, reading the
survey bundle, listed MTH5 as distributed for the station. Nothing on the screen told the reader
which of the two was about their station.
```

#### A publication reduced to a short lineage cite, "FirstAuthor et al. ...

```text
A publication reduced to a short lineage cite, "FirstAuthor et al. (Year)".
Never fabricates a co-author: names split on "; " when the row uses that separator, else on "," where
THREE or more parts prove a real list (a single "Last, First" name splits into exactly two, so it is
kept verbatim, as does a two-name comma list). Falls back to the title, then the bare DOI, so a row
with no author still says something true. Mirrors doi_harvest.formatCitation's ">2 parts" convention.
```

#### The lineage PUBLICATION cell, read from the survey's related ...

```text
The lineage PUBLICATION cell, read from the survey's related publications
(pubs[], the same list the survey card renders). It must not read the dataset DOI (m.doi), which is the
identifier of the DATA, not an interpretation publication: a survey with a real paper in pubs[] and no
dataset DOI then reads "none recorded" (Newer Volcanic Province 2019 and its 2023 paper). The
first publication renders as a short cite, DOI-linked when it carries one, with a "+N more" tail.
```

#### "Method" renders only where the source file actually states an ...

```text
"Method" renders only where the source file actually states an algorithm or a remote reference, or
while sci.json is still in flight, where the honest answer is that the answer is not known yet. The
structured fields it draws on are empty for most EDI dialects, so an unconditional row would say
"not stated" on nearly the whole corpus: noise in a six-row graph, crowding out the rows that do
carry lineage.
```

#### The file-WRITER, under its own heading, next to the processor it is not

```text
The file-WRITER, under its own heading, next to the processor it is not. Read from station.json
(loadStationFrameLine's fetch), so the cell is a placeholder the async resolve fills in; on a re-render
the cache answers synchronously. Rendered only where that fetch actually runs: for a non-open survey
no station.json science is served, and a permanent loading cell would be its own small lie.
```

#### Titled "AusMT Provenance", not "Processing provenance"

```text
Titled "AusMT Provenance", not "Processing provenance". Every row below is about the
AUSMT PIPELINE's own run (extractor, pipeline version, build date, build commit), not the custodian's
MT data processing, and readers took the old title to mean the latter. The MT processing software the
custodian used has its own row at the top of this tab (and its own lineage node).
```

#### The engine serves impedances AS STORED in the source's declared ...

```text
The engine serves impedances AS STORED in the
source's declared acquisition frame and NEVER de-rotates. When that frame is non-trivial we report
it to the READER - terse, honest, no interpretation. frameLineText is PURE (DOM-free) so a Node pin
(tools/frame_line_test.js) can drive it. Inputs are the VERBATIM station.json `frame` block values:
  declared_azimuth_deg - the recorded acquisition-frame angle (0 => served in the
                                declared-zero / geographic reference; no line by itself).
  tipper_declared_azimuth_deg: present ONLY when the tipper's uniform declared frame DIVERGES
                                from the impedance's declared azimuth (the engine omits it when
                                equal or undeclared), so presence itself is the trigger.
  survey_frame_note - the arm-B "mixed declared frames across stations" note (present only
                                for an inconsistent survey).
Trigger: a non-zero declared angle, a divergent tipper frame, or a survey mixed-frames note.
```

#### Per-station frame facts live ONLY in the per-station station.json (the ...

```text
Per-station frame facts live ONLY in the per-station station.json (the positional catalogue has no
frame column, and adding one would need a contract change). So fetch it lazily at drawer-open - the
SAME product the curator workbench reads - and inject the line if the drawer still shows this station.
Best-effort: an absent/withheld station.json (older builds, no --products, or a file:// portal) just
yields no line, never an error. Only called for OPEN-access surveys (a withheld survey serves no
impedances, so a "served in frame X" line would be false).
Two-phase boot: a hydration re-render calls this again for the SAME station (the innerHTML rewrite blanks
the #frameline placeholder, so it does have to be re-injected), and with three gates that is up to four
identical station.json requests per drawer open. Cache the RESOLVED LINE per station instead: "" covers
every no-line outcome (absent station.json, no frame block, nothing worth saying, an offline/file:// error)
so a station that produced no line is not re-requested either.
The SAME fetch also resolves the lineage's "File written by" cell (station.json
processing.file_written_by), for the same reason and at the same cost: it is a per-station fact with no
catalogue column. One request answers both; the cache holds {line, writer} so a re-render re-injects both
without re-requesting. The entry appears only once the request SETTLES, and it settles either way: an
unreadable/absent station.json resolves `writer` to the honest failure cell, so the placeholder the graph
renders can never stand as a permanent loading state - which would be its own false claim.
```

#### The five Screening indicators, each derived ONLY from a quantity the ...

```text
The five Screening indicators, each derived ONLY from a quantity the pipeline already computes.
PURE (no DOM) so the field->indicator->threshold mapping is falsifiable: flip one input and exactly one
indicator flips state. Each row is {key,label,state,word}; state ∈ green|amber|red|na and `word` is the
plain-language state so meaning never rides on colour alone. A NOT-computable input renders the neutral
grey 'not evaluated' - never a fabricated green. Thresholds echo PROV.parameters where the pipeline
records one (phase-tensor consistency uses PROV pct_periods_3d_threshold, passed in as pctThr); the
others use the documented screen thresholds below.
  d.q          completeness/smoothness check (0..5), null on a tipper-only station -> Smoothness  green>=4  amber>=3
  d.azR/azN    circular resultant length + count of low-skew PT azimuths -> Strike stability  green>=.9 amber>=.75 (need >=3)
  d.beta,betaThr median |β| (deg) vs its PROV threshold skew_3d_deg -> Phase tensor consistency  green<=thr amber<=2*thr
  d.phaseSplit median |φxy − φyx| separation (deg) -> Phase split           green<=15 amber<=35
  d.decades    period band width in decades -> Coverage              green>=4  amber>=2
```

#### The "Transfer function / Download" tile is REMOVED from this summary ...

```text
The
"Transfer function / Download" tile is REMOVED from this summary group. It duplicated the Files tab's
Level 2 EDI row and blurred the summary-vs-downloads separation the tabs exist to draw: a summary
states facts, the Files tab serves bytes. overviewDownload() is deleted with its only call site (dead
code is the trap tests/test_no_dead_prov_feature.py enforces against); the EDI stays downloadable from
the sticky header action and the Files tab. _ssGroup keeps its optional `extra` slot for future groups.
```

#### Two-phase boot: `opts.rehydrate` marks a re-render driven by a phase-2 ...

```text
Two-phase boot: `opts.rehydrate` marks a re-render driven by a phase-2 product LANDING (main.js
wireHydration -> rehydrateOpenDrawer), not by a reader opening the drawer. Such a re-render must not
re-capture the opener, must not pull focus back into the dialog, must not rewrite the hash, and must leave
the reader exactly where they were (same scroll offset, same tab), so the only visible change is the
section that was showing a loading state filling in.
```

#### sc[SC.dim] (dimensionality) is not surfaced in the drawer screening ...

```text
sc[SC.dim] (dimensionality) is not surfaced in the drawer screening grid: it is inferable from the
phase tensor + skew, which are shown (strike/|β|/3-D-periods line below). The sc.json field itself
carries it either way, and the map's colour-by-dim mode reads s.dim, so `dim` is deliberately not
destructured here.
```

#### ---- Panel content ...

```text
---- Panel content -------------------------------------------------------------------------------
Response (default) - the four plots FIRST (the centerpiece; all four always shown - phase tensor +
induction arrows are never collapsed and carry no minimise control), then the collapsible "Station
Summary" which absorbs the former Overview
facts. A non-open station shows the
access panel here INSTEAD of the plots (curves ARE the withheld data). #pt_anchor is kept so the
"Phase tensor" related-product scroll target never dangles; the frame line is populated lazily.
The response section carries exactly ONE expand control, on this heading
row, instead of a ⤢ button per plot block (all four opened the same full-station modal). It is rendered
only for an open-access station: without curves openStationModal has no panels to show and would open
nothing, so a control there would be a dead affordance over the access panel.
```

#### The curves arrive with the survey's curve file; the open drawer ...

```text
The curves arrive with the survey's curve file; the open drawer re-renders once it settles. Opening an
open-access station starts loadSurveyCurves for its survey unless that survey's gate has already
settled. An empty TF row renders NO plot at all (plotBlock guards on an empty series), so painting the
plots before the file lands would show an open-access station as having no response functions, the
loudest absence claim in the drawer. While the file is in flight the panel carries a loading state
instead, and the expand control is withheld with it (openStationModal would find no panels and open an
empty overlay). When the load settles the drawer re-renders in place, but only if the station it is
still showing belongs to that survey; a re-render (opts.rehydrate) never starts a load, so a failed
file cannot loop. A station of a survey that is not open access fetches nothing: its panel is the
access panel, and the engine empties those curves anyway.
```

#### NO SCREENING SURFACE RENDERS in the drawer: the automated indicators ...

```text
NO SCREENING SURFACE RENDERS in the drawer: the automated indicators are not public, so there is no
"screening" panel and no ["screening","Screening"] TABS entry. The pure model behind them
(screeningIndicators) stays defined and is pinned by tools/interaction_test.js, so it cannot rot
while it is unrendered; screeningIndicatorList, _inds and strikeClause are the render side of the
same model and stay with it.
The check screens an impedance, so sc[SC.q] is null on every tipper-only station; the line says so
from the components column rather than showing a bare "n/a" a reader could mistake for a missing
value. A null q on a station that DOES carry Z is the access gate withholding it, and reads
"not available" instead: the two absences have two reasons and must not share one sentence.
Files: the NCI data-level product list. The section-level role chip is dropped; each product row
now carries its OWN origin tag (AusMT-derived vs source archive), so a single section chip would be
wrong (the list spans both source-archive time series and AusMT-derived deliverables).
```

#### Provenance: three source-data rows visible (processing software ...

```text
Provenance: three source-data rows visible (processing software, transfer function
source file+sha · source archive), then the Dataset-maturity stars, then EVERYTHING ELSE
(lineage graph, full provenance table, identifiers, format availability, record metadata, API)
behind collapsed <details>. Nothing is dropped, only demoted; the API box is the last, small expander.
```

#### This station's served artifact rows (manifest `files`), read once and ...

```text
This station's served artifact rows (manifest `files`), read once and reused by the format-availability
badge and the API section below. Empty for a withheld/embargoed survey: the engine emits no manifest
rows for one, so absence here IS the embargo, never a "row we failed to find".
Two-phase boot: that reading of an empty list only holds once the manifest has LANDED, so both consumers
below gate on _manGate first: pre-hydration an empty list means "not received yet", not "not served".
```

#### The same question for MTH5, off the same station rows

```text
The same question for MTH5, off the same station rows. It must not be answered by the SURVEY's
<slug>-tf.h5 bundle (mth5BundleFor), which puts a survey fact under a station heading: a station with
no h5 of its own inside a survey that has a bundle then shows a green MTH5 badge two tabs from a Files
row reading "not currently available". A badge in a station drawer answers about the station.
```

#### The writer row rides alongside the processing-software row for the same ...

```text
The writer row rides alongside the processing-software row for the same reason it does in the lineage
graph: this table is the OTHER surface in this tab that names software, and leaving the exporter out of
it would put the two back in disagreement - the failure processingSoftwareText was factored to prevent.
Same cache, same async fill, own element id (two injection targets, one fetch).
```

#### Coordinate access: a custodian-withheld station carries null lat/lon ...

```text
Coordinate access: a custodian-withheld station carries null lat/lon (masked VALUE), so show the
honest withheld line instead of null-derefing .toFixed. A generalised station carries the 0.1° cell,
rendered VERBATIM (no client-side re-rounding) with a "position generalised" badge driven by the
engine's coord_policy marker. coordCellHtml encapsulates all three; hasPosition is the shared predicate.
```

#### The Metadata & API box collapses to a single small "API" expander at ...

```text
The Metadata & API box collapses to a single small "API" expander at the tab's foot.
No /api tier has ever existed on any AusMT deployment, so the section must never advertise one.
What the site serves is read-only static JSON under /data/, and the section lists that LIVE public
surface for the station in front of the reader.
The only public metadata contracts are mtcat.json
and station.json (survey-metadata.json to come); manifest.json is the download index; everything
else under /data is portal-internal and carries no contract, so the drawer must not advertise it.
The rows are therefore:
  * this station's station.json, keyed by the survey slug + the station id (the same path
    loadStationFrameLine() already fetches, so it is provably the real product location).
    station.json is emitted for EVERY station: a non-served one gets a withheld stub that states
    the access level, so the line resolves and is worth pointing at. dimensionality.json is NOT
    listed: it is served alongside station.json but is not a contract (its fate, folding into
    station.json or staying a feature file, is undecided), and it 404s for every
    embargoed / metadata_only station;
  * this station's OWN served EDI, taken from its manifest artifact row. The url is READ, never
    templated: the served filename is genuinely not derivable from the station id (live corpus:
    station A1 of vulcan-2022 is served as edi/vulcan-2022/Vulcan_A1.edi). No row => no line,
    which is exactly the embargo case (withheld by construction, so there is nothing to link);
  * /data/manifest.json, the download index every artifact is located through. The former
    /data/products/manifest.json twin and /data/surveys.json rows are gone: the twin is retired and
    surveys.json is portal-internal (superseded as a contract by survey-metadata.json).
The trailing pointer sends a reader to the docs site's API reference, where the worked patterns
(per-station manifest fetch, bounding box, checksum verification) live; About carries the quickstart
alone. It is the same stable RTD path About links, so the two surfaces agree on where depth lives.
tests/test_drawer_api_endpoints.py pins the URL string against About's.
```

#### Two-phase boot: the per-station EDI line is READ from a manifest row ...

```text
Two-phase boot: the per-station EDI line is READ from a manifest row, and "no row => no line" is a
deliberate embargo signal. Before the manifest lands there is no row for ANY station, so the list would
silently under-state itself; the loading line says which line is still to come rather than omitting it
in silence. The station.json and manifest.json rows above are static and stay listed immediately.
```

#### The badge set tells the DISTRIBUTED-FORMATS story - EDI, EMTF XML (via ...

```text
The badge set tells the DISTRIBUTED-FORMATS story - EDI, EMTF XML (via pipeline), MTH5, time
series (from the levels metadata) and the licence badge. The bare "DOI" badge is dropped (it failed
as communication; dataset-DOI presence is already conveyed by the DOI stewardship row and the identifiers
block). States stay honest (ok/unknown/no). EMTF XML is ok when a served artifact exists, else part.
Two-phase boot: the EMTF XML and MTH5 badge STATES are manifest-derived, so the whole badge row waits
rather than briefly showing "part"/"unknown" for formats that are in fact served.
```

#### Cite - the citation box

```text
Cite - the citation box. A no-cite survey is EXPLICIT ("custodian citation not recorded - cite
the survey package") rather than a silent AUSMT_SELF masquerade, and the captured attribution statement
(verbatim, else org(year) synthesis) renders alongside. The copy buttons keep their assembly helpers.
```

#### The hash prefixes that describe SOMETHING OPEN IN THE DRAWER, and which ...

```text
The hash prefixes that describe SOMETHING OPEN IN THE DRAWER, and which a
close must therefore hand back to the plain root. #/collection is deliberately absent: it addresses a
full-width PAGE that outlives the drawer (openCollectionPage closes the drawer on its way in), so clearing
it on close would blank the URL of a view still on screen.
```

#### Two-phase boot: re-render whatever the drawer is currently showing, IN ...

```text
Two-phase boot: re-render whatever the drawer is currently showing, IN PLACE, because a phase-2 product
just landed and one of its sections was rendering a loading state. A no-op when the drawer is closed, or
when it is showing something that reads no phase-2 product (the strike rose writes its own markup and
clears the subject). Scroll offset and the active tab are preserved, so nothing jumps under the reader.
```

#### The SURVEY hash is cleaned up on exactly the same terms the station ...

```text
The SURVEY hash is cleaned up on exactly the same terms the station hash
always was. Leaving it behind means the address bar still claims
#/survey/<slug> while nothing is open: reload or Back re-opens a drawer the reader deliberately
shut, and a copied URL shares a state the page is not in. One list, both prefixes, so the two routes
cannot drift apart again. Every close path goes through here (the close control, the map-background
click, the scrim, Escape, a view switch), so this is the single seam that has to be right.
```

#### This EDI isn't redistributable here

```text
This EDI isn't redistributable here. Its dataset DOI (m.doi), when the survey has one, is the
TF source archive and is safe to open. There is NO honest substitute when no dataset DOI is
recorded - TS_COLLECTION is the raw TIME-SERIES collection, not a transfer-function source archive,
and silently opening it mislabels a different dataset as "the source archive" (the earlier defect).
```

#### SLIM survey card

```text
SLIM survey card. Field set is deliberately reduced to: title · organisation ·
collection chip · acquisition year · station count · data-type mixbar · period range · licence + DOI
badges · short description · two actions (View survey, Download). The heavier blocks - the
persistent-identifiers rollup (identifiersHtml), the APA citation (.cite), the spatial extent, the
coordinate-QC flag tally, and the per-format availability matrix (EDI/time-series/MTH5 badges) - do
NOT belong on the card; they render in the survey DETAIL (openSurvey) and the station drawer. The automated completeness/smoothness check is intentionally OMITTED from the
card (it must never read as a card-level verdict) and stays in the detail + drawer with its framing.
```

#### The CANONICAL display order for a person's role phrases when they hold ...

```text
The CANONICAL display order for a person's role phrases when they hold several . Pinned
explicitly (not left to object-key order) so a grouped person's phrases read in ONE stable sequence
regardless of the order their contributor rows were declared in. Keyed against CONTRIBUTOR_ROLE_LABELS.
```

#### One contributor's NAME cell (no role phrase): an organisation links to ...

```text
One contributor's NAME cell (no role phrase): an organisation links to its ROR, a person carries the
ORCID icon-link. Shared by the grouped Contributors list. "" for a nameless row (blank-over-placeholder,
so the caller drops it silently rather than printing an empty placeholder).
```

#### Credit model: the survey's contributors[] as a COLLAPSED ...

```text
Credit model: the survey's contributors[] as a COLLAPSED <details> (styled like the
Persistent-identifiers rollup), GROUPED by person. The old surface printed one line per (person, role)
row; a survey with 7 people across 15 role rows printed 15 lines. Now rows dedupe by ORCID (case /
URL-form-insensitive) else by exact name + name_type, preserving first-appearance order, and each distinct
person renders ONE line: the name (ORCID/ROR link as before) then their role phrases comma-joined in the
CANONICAL role order. An unknown/absent role adds no phrase (never a raw token); a nameless row is dropped
silently and never counted. The summary counts the DISTINCT people/orgs. Returns "" (no section, no
placeholder) when the list is absent or empty, matching sourcesListHtml/instrumentPidsHtml.
```

#### Credit model: the survey's ORDERED creators[], the ...

```text
Credit model: the survey's ORDERED creators[], the attribution-author list. Order IS the
attribution order; a person carries the ORCID icon-link, an organisation's name links to its ROR. No role
phrase (that is the contributors[] surface). Reads the pinned seam field verbatim; a creator row is the
same {name, name_type, orcid, ror} shape as a contributor minus the role. "" for a nameless row.
```

#### ONE attribution box, never two

```text
ONE attribution box, never two. The engine builds cite.au from creators[] (the contributor-credit
model, names joined "; "), so a second .attn box for the creator names would carry the SAME names
twice. The single box renders the ONE attribution sentence with each creator name ORCID/ROR-linked IN
PLACE (creatorRow), keeping the "; " separators and the "(year)" tail of the plain sentence.
The links are substituted ONLY when the creators reconstruct the sentence's own name string (the
credit model's guarantee: cite.au IS the "; "-joined creators). A verbatim custodian attribution.statement is never
rewritten, and a survey whose recorded citation names someone else keeps that recorded string: in both
cases the flat escaped sentence renders exactly as today, in the SAME single box. That keeps the drawer
byte-identical in TEXT to exports.attributionLine (the CSV / citation-pack / Cite-tab attribution).
Returns "" when the survey has no attribution sentence at all, so the caller omits the whole section.
```

#### When the organisation carries a ROR, its NAME is the link to the ...

```text
When the organisation carries a ROR, its NAME is the link to the ror.org landing page
(replacing the separate ROR logo badge). No ROR -> plain escaped name. esc/escUrl keep a hostile org/ror value inert.
```

#### PID-schema: an instrument's `pid` is a persistent identifier for an ...

```text
PID-schema: an instrument's `pid` is a persistent identifier for an instrument SYSTEM (the AuScope
Instrument Registry URL/handle). It is curator-asserted free text - render it as a link ONLY through
the same escUrl guard the other PID links use (a non-http(s)/mailto/relative value -> href "#", inert),
so a hostile `javascript:...` / `<img onerror=...>` value can never become an executable/anchor. A bare
handle falls back to the handle-resolver host, mirroring pidLink. Absent pid -> no link (caller omits it).
```

#### PID-schema: the per-instrument PID line, shown only when SMETA carries ...

```text
PID-schema: the per-instrument PID line, shown only when SMETA carries the structured `instruments`
list (the engine attaches it ONLY when at least one instrument declares a pid - see _instruments_of).
Each instrument prints its manufacturer/model label with its registry PID as a trailing link; an
instrument WITHOUT a pid in that list prints just the (escaped) label. Returns "" when no list -> the
existing "Instrument model:" line above remains the sole instrument row (byte-identical old surveys).
```

#### Identifiers by level: `identifies` states WHAT the identifier points at ...

```text
Identifiers by level: `identifies` states WHAT the identifier points at, in NCI Table 1 data-level terms.
When present it labels the row by LEVEL (e.g. "Raw time series", "Collection", "Entire dataset"),
falling back to the DataCite relation label for a legacy row that carries no identifies. Table 1 order.
```

#### The provenance-identifier rule: a typed provenance identifier -> a link whose resolver host is ...

```text
The provenance-identifier rule: a typed provenance identifier -> a link whose resolver host is chosen by identifier_type, ALWAYS
through the escUrl guard (a hostile identifier value can never become an executable/relative anchor - 
same posture as pidLink/instrumentPidLink). DOI -> doi.org (unless already a URL); Handle ->
hdl.handle.net; URL -> itself. ANY OTHER type (RAiD, an unknown, or none) -> escaped PLAIN TEXT with NO
anchor: we will not invent a resolver for a type we do not model, and an unlinked value stays inert.
The provenance-identifier rule: the resolver URL for a typed identifier, chosen by identifier_type. DOI -> doi.org (unless already
a URL); Handle -> hdl.handle.net; URL -> itself. ANY OTHER type (RAiD, unknown, none) -> null: we do not
invent a resolver for a type we do not model. Shared by relatedIdLink (the block anchor) and the files
tab (which needs the raw URL for a product tile's data-url). escUrl still guards at the anchor/attr edge.
```

#### Render an identifier HONESTLY given its resolution facet from the ...

```text
Render an identifier HONESTLY given its resolution facet from the pid_status
cache (attached by build_portal.apply_pid_resolution). "reserved" = doi.org's OWN 404, a reserved-but-
not-yet-active DOI (e.g. a freshly-minted NCI PID whose handle mapping is not live) -> plain escaped
text + a muted "(reserved - not yet active)" note, NEVER an anchor: we do not ship a dead link. "ok" /
"unknown" / absent (no cache) -> the caller's normal link, byte-for-byte as today (unknown = today).
```

#### The Provenance-tab "Source archive" cell

```text
The Provenance-tab "Source archive" cell. Preference: the related_identifier that IDENTIFIES the source
data by NCI data level (raw_packed, then collection, then entire), rendered with the SAME resolution
honesty the Files tab / identifiers block use (reserved -> plain text + note, else a typed link); then
the flat dataset DOI; then the raw-TS collection cell; else the honest "not recorded". Derives from the
same typed provenance the Files tab keys off, so an identifier-bearing survey shows its real archive
instead of "not recorded". Pure (reads m only) so the derivation is unit-testable.
```

#### The provenance-identifier rule: the related-identifiers block - one line per typed relation ...

```text
The provenance-identifier rule: the related-identifiers block - one line per typed relation (SMETA.related_identifiers, served by
the engine mapper as always-a-list). The relation prints as a human label, the identifier as a
type-linked value, the custodian (when present) in muted text. Empty list -> "" (the section simply
does not render, mirroring instrumentPidsHtml). Non-mapping entries are skipped defensively.
```

#### The provenance-identifier rule: "a persistent dataset identifier exists in this survey's ...

```text
The provenance-identifier rule: "a persistent dataset identifier exists in this survey's provenance chain" - the declared reading
of the DOI maturity badge. TRUE when a minted dataset DOI is set OR any typed related_identifier is a
DOI, so a curator survey (dataset_doi null, the DOI living in the typed provenance list) still lights
the badge. Shared by BOTH badge sites (station format-availability + survey card) via this one predicate.
```

#### The rollup renders ONLY the rows that carry a value

```text
The rollup renders ONLY the rows that
carry a value. No "not recorded", no "(no PID)", no "not recorded in source metadata" noise; an instrument
with a model but no PID shows just the model; a group with no content is omitted (heading included). The
underlying keys are still SERVED - only the empty ROWS are dropped, and the retired Survey-PID row
stays gone.
```

#### One related-publication citation

```text
One related-publication citation. Robust to two real-corpus shapes: (1) a DOI value that is already a
full https://doi.org/ URL (the NVP harvester emits URL-form DOIs); the prefix is stripped before the
href/label so the resolver gets a single prefix (no doi.org/https://doi.org/ double-prefix) and the
label reads doi:<id>; (2) a row missing author/year/journal, the empty "(). ." skeleton is skipped and
only the present pieces (title + link) render.
```

#### Discovery controls for the Surveys view

```text
Discovery controls for the Surveys view. State lives in this module (the controls are
static in index.html; the coordinator/rail filters are untouched). FORBIDDEN by contract: sorting or
faceting by the automated completeness/smoothness check - the screen must never become a ranking, so
none of the sort modes or facets below reference s.q / the check.
```

#### The survey-level reading of ONE rule, which lives in filters.js ...

```text
The survey-level reading of ONE rule, which lives in filters.js (passesYearWindow); this is not a
second verbatim copy of it. Only the field names differ between the two surfaces, so only the field
names belong here. Guarded like the other cross-module calls: a harness that loads drawer.js without
filters.js has no filter UI either, which is the same no-op the rule itself returns.
```

#### "View on map" from the survey drawer header

```text
"View on map" from the survey drawer header. It must not CHECK ONLY this survey in the rail tree
and refresh(): that removes every other survey from the map, so the reader loses all context for where
the survey sits in the national coverage, and closing the drawer leaves the map still filtered. Other
surveys STAY VISIBLE BUT DIMMED, so this touches neither the tree nor the filter
state; it dims (opacity only, see setSurveyDim in map.js) and frames. Nothing to reload on close.
```

#### The drawer is position:absolute over the RIGHT of the map (index.html ...

```text
The drawer is position:absolute over the RIGHT of the map (index.html #drawer, z-index 1100), so a plain
fitBounds centres the survey in the full container and lands half of it under the panel. Pad the fit's
bottom-right by the drawer's CURRENT rendered width (it is user-resizable, so this is measured, never the
420px default) to frame the extent in the map area the drawer does NOT cover. Returns a plain array
padding, which Leaflet's toPoint accepts, so the value is inspectable by the jsdom driver. Width 0 (drawer
shut, or the headless DOM's zero-size boxes) degrades to today's unpadded fit.
```

#### Stage B (selection-state isolation): scoping the map to one survey is a ...

```text
Stage B (selection-state isolation): scoping the map to one survey is a TEMPORARY LENS. Snapshot the
tree BEFORE mutating it (enterSelectLens, filters.js) and enter Select & download so the downloads this
selection enables are visible (they live in the Select pane). The lens is restored when the visitor
returns to Browse or leaves the map. The Surveys catalogue reads none of this tree state
(surveyVisible), so the scoping can never empty it; the snapshot keeps the MAP tree honest too.
```

#### Survey footprint mini-scatter

```text
Survey footprint mini-scatter. The in-plot corner label is gone; instead the plot box carries OUTSIDE
axis ticks: 3 latitude labels down the left margin, 3 longitude labels along the bottom (1 dp, degree
suffix, monospace 9px), with a small tick mark on the box edge at each. The SVG is responsive (viewBox +
width:100%) so it scales inside the resizable drawer. A degenerate/withheld-coords bbox (0° box) draws
no dots and repeated 0.0° labels but never crashes (dx/dy carry the ||1 guard; bbox is empty-safe).
```

#### The "Related surveys" section and its relatedSurveys() scorer are ...

```text
The "Related surveys" section and its relatedSurveys() scorer are REMOVED
. The score mixed same-org, bbox-overlap and same-country into one unexplained ranking, so the
section asserted a relationship the corpus does not record; a reader could not tell why a survey was
listed. Related PUBLICATIONS (a declared, citable relation) stay exactly as they were. Deleted rather
than commented out because nothing else called it and a dead scorer is a maintenance trap (the same
posture tests/test_no_dead_prov_feature.py enforces for dead survey-metadata branches).
Survey-level summary (10-second view): aggregates of already-computed per-station values + survey metadata only
```

#### The "dimensionality mix (screening only)" row was removed from this ...

```text
The "dimensionality mix (screening only)" row was removed from this table (dimensionality
is inferable from the phase tensor + skew). The per-station dim tally that fed it (dimCount/nClass/
dimPct) is gone with it; sc[SC.dim] itself is untouched (data products unchanged - display only).
Two-phase boot: the remote-reference tally and the derived processing-software mode come from sci.json
(PHASE 2). "not recorded" and the m.software fallback are claims about the source EDIs, so those two
rows wait for SCI_READY; every other row here is catalogue/survey metadata and is honest immediately.
```

#### Pre-built per-survey download bundles from the manifest (EDI zip + ...

```text
Pre-built per-survey download bundles from the manifest (EDI zip + EMTF-XML zip always when served;
survey MTH5 only when the survey_h5_enabled flag produced one). Empty string when the survey isn't
served. The MTH5 bundle holds TRANSFER FUNCTIONS ONLY (never time series), and the label says so,
matching the engine's <slug>-tf.h5 filename.
```

#### One line to the survey page's Other processing section ...

```text
One line to the survey page's Other processing section, only for a survey the manifest lists a set
for. surveyOtherProcessingLine reads the manifest's other_processing rows (otherProcessingForSlug in
data.js, keyed on the row's `slug`, as a bundle row is), the same manifest the survey drawer already
loads for its bundle grid, so the line costs no request of its own and none on the map's first load.
It sits under the Downloads grid and links to /surveys/<slug>#other-processing; the drawer offers no
set itself, because the survey page is where each set's provenance, note and station list are stated
beside its download. Before the manifest lands it renders nothing rather than a loading state: the
line is an offer, and its absence claims nothing about the survey. When the manifest lands the open
drawer re-renders (manifestLanded) and the line appears. Pinned by tests/test_other_processing_line.py.
```

#### ---- the survey DATA AT EVERY LEVEL tile grid ...

```text
---- the survey DATA AT EVERY LEVEL tile grid ---------------------------
The block is a DATA-LEVEL grid: six fixed slots, always all six, rendered in the Downloads tile styling.
A collapsed <details> of whatever single-value identifier rows happen to be recorded varies in LENGTH
per survey, which hides from the reader what a survey has NOT deposited; six fixed slots cannot.
The vocabulary is the citable NCI scheme of Rees et al. 2019 - the same family the STATION Files tab
already speaks - and the slot keys ARE the shipped `identifies` enum (engine/schema/mtcat.schema.json),
so a slot can never drift from what the survey validator permits to publish. There is deliberately no
"Level 4 / models" slot: models ARE level3 in the canonical scheme.
```

#### [identifies key, tile name, one-line description]

```text
[identifies key, tile name, one-line description]. WORDING RULE: where a slot names the
same level as a station Files-tab row (relatedProducts -> tsLevelRow/level2), the description carries that
row's gloss VERBATIM, so the two surfaces read as one vocabulary rather than two paraphrases:
  level0 -> "instrument-recorded, full resolution"   level1 -> "calibrated, resampled, filtered"
  level2 -> "transfer functions"
Level 1 names its MTH5 TIME-SERIES holding explicitly, because the Downloads grid separately offers
"Survey MTH5 (transfer functions) / TFs only" - level-2 CONTENT in the same container format. The two
must never read as the same object, so one says "time series" and the other keeps saying "TFs only".
```

#### SLOT ALIASES

```text
SLOT ALIASES. `entire` - ONE record covering all levels, the
shape the survey template gives a state-survey landing page - IS the umbrella record the Collection
slot names, so it FILLS that slot instead of falling through to the extra-tile bucket. Gawler Phase 2
is the case that forced this: its only umbrella identifier is the GSSA/SARIG record (identifies:
entire), so the drawer read "1 of 6 recorded" with an empty Collection tile and an orphan hanging
under the grid, when the survey plainly HAS deposited its umbrella record.
COLLISION RULE: when a survey carries BOTH `collection` and `entire`, the EXACT key takes the slot and
the alias renders as an EXTRA tile below the six. Two properties this preserves, in order: nothing is
ever silently dropped (the extra-tile rule is the section's one answer to "recorded, but not one of the
six"), and "N of 6" counts SLOTS, so a colliding pair tallies one, never two. Declaration order in the
survey.yaml is irrelevant - the exact match wins wherever it sits in the list.
```

#### One tile

```text
One tile. UNRECORDED is explicit: muted BUT VISIBLE (.prod.dis + a hollow dot +
"not yet recorded"), never omitted, so the deposit chain has the same shape on every survey and a gap is
legible as a gap. RECORDED renders the identifier with the SAME resolution honesty every other identifier
surface in this file uses (reserved -> inert plain text + note, never a dead link) and the custodian as
the repository tag. SCHEME GUARD, mirroring the Files tab: only an http(s) href becomes the tile's ACTION,
because a URL-typed identifier is relatedIdHref's raw value and a javascript:/data: value would otherwise
route straight into window.open; such a row still SHOWS its value, it simply carries no action.
```

#### The whole section: the six fixed slots, then any identifier NO slot ...

```text
The whole section: the six fixed slots, then any identifier NO slot claimed (directly or through
SLOT_ALIASES) as an EXTRA tile below them. Nothing is ever silently dropped - the `identifies`
vocabulary may grow, and a row this build does
not model must still be visible rather than vanishing between releases. "N of 6" counts the six FIXED
slots only (an extra tile is not one of the six), per the slot mapping.
```

#### Resolve the six slots ONCE, recording which rows they consumed

```text
Resolve the six slots ONCE, recording which rows they consumed. With aliases in play, "this row's
identifies is not a slot key" is not a safe proxy for "no slot took it", and getting that wrong
would either drop a row or render it twice - so the consumed set is tracked explicitly and the extras
bucket is derived from it. `taken` also makes single-consumption structural: no row can fill two slots.
```

#### Unclaimed rows: an out-of-slot `identifies`, the alias that LOST a ...

```text
Unclaimed rows: an out-of-slot `identifies`, the alias that LOST a collision (a survey declaring both
`collection` and `entire`), or a legacy row that predates the level model and carries only a DataCite
relation. Labelled by the same tables the retired Related-identifiers block used, so the label
vocabulary is unchanged for these rows.
```

#### The survey drawer OWNS its route the way openStation always has

```text
The survey drawer OWNS its
route the way openStation always has. Without this, opening survey B over survey A left #/survey/<A> in
the address bar - the same stale-URL defect the close path had, one step further along. Skipped on a
hydration re-render (which must never rewrite the URL) and on a survey with no slug to address.
```

#### Section order - (1) title+description, (2) geographic footprint, (3) ...

```text
Section order - (1) title+description, (2) geographic footprint, (3) station count +
period-range stats, (4) licence + downloads, (5) acquisition + processing, (6) contributors + funding,
(7) publications, (8) identifiers (the rollup), (9) release history. Content is unchanged from before -
only the order. Acquisition/processing are carried inside the survey-summary table (sections 3/5 share
that atomic block). Contributors (the credit model) do not trail
below Downloads, they sit inside the ATTRIBUTION block directly beneath the attribution box.
Downloads move up ahead of funding/publications/identifiers; release history moves last.
```

#### The captured attribution statement rendered where the survey's ...

```text
The captured attribution statement rendered where the survey's attribution lives (verbatim
custodian statement, else the org(year) synthesis). That sentence is ONE box
(attributionBoxHtml) carrying the creator names ORCID/ROR-linked in place, never a second names box,
and the collapsed "Contributors (N)" details moves UP to sit directly beneath it (credit reads as one
block: who to attribute, then who did what) instead of trailing below Downloads. The upstream
"Source datasets" list follows.
```

#### The identifiers rollup is the always-open DATA-LEVEL tile grid

```text
The identifiers rollup is the always-open DATA-LEVEL tile grid. The
Organisation ROR row is gone with it - the custodian's ROR still reaches the reader as the
link on the organisation name in the header subline above (orgNameLink) and on the About page.
identifiersHtml() itself is untouched and still serves the STATION drawer's identifiers expander.
```

#### Collections INDEX (the "Collections" tab): one rich card per collection ...

```text
Collections INDEX (the "Collections" tab): one rich card per collection in COLL, opening the
full-width collection page. A collection appears automatically when surveys share a collection.id.
The participating organisations of a collection, derived from its member surveys' SMETA (deduped, sorted).
```

#### ONE rich collection card at ANY count, with no compact variant beside it

```text
ONE rich collection card at ANY count, with no compact variant beside it.
Title + type/status, the FULL abstract (no 240-char truncation, no Show more), the footprint
scatter, rollup stats, participating organisations, and a prominent Explore action. Rendered into a
responsive auto-fit grid (index.html .collfeature-grid) so it reads from one collection today to
several (WA-MT, Vulcan) soon. Keeps the .scard.collfeature class the styling + tests key off.
```

#### Collection footprint

```text
Collection footprint. Fixed-Australia extent with a simplified coastline + state-
boundary outline (vendor/au-outline.js - public-domain Natural Earth, see that file's header) drawn
BENEATH the station dots; dots are COLOURED BY MEMBER SURVEY with a small legend. Degrades cleanly when
AU_OUTLINE is absent (e.g. the headless harness doesn't load the vendor asset) - dots + legend still
render. The projection is a plain equirectangular fit of the fixed AU box, so the outline and the dots
stay registered; the canvas aspect matches the box to avoid squashing. The panel, the coastline and
the dot edges are tokens (--map-panel, .mm-coast and .mm-dot in index.html); the member colours
are data and stay literal.
```

#### Fluid (viewBox + width:100%) so it scales inside its container; `maxW` ...

```text
Fluid (viewBox + width:100%) so it scales inside its container; `maxW` optionally raises the max-width
cap (the detail-page hero gives it more room than a list card). W stays the viewBox coordinate space so
the geometry is identical regardless of rendered size.
`mark` puts the AuScope mark in the panel's bottom-left corner, matching the static collection page's
figure. Off by default: the list card is a thumbnail with no corner to spare, and the detail hero is the
full-size map this belongs on. The mark is a sibling of the SVG inside a panel capped at the same width,
never an <image> in the SVG, so the geometry stays what the colour and dot pins measure.
```

#### The members that PLOT, which is the engine's `present` list (_pages.py ...

```text
The members that PLOT, which is the engine's `present` list (_pages.py _collection_scatter assigns
colours over the members that have positioned stations) expressed with the SPA's own predicate. A
wholly coordinate-withheld member is a live corpus state; counting it here gives this ramp a
different n from the page's and moved every later member's colour one step along it.
```

#### A two-column HERO on wide screens: the abstract (+ the ...

```text
A two-column HERO on wide screens: the abstract (+ the type/status/counts subline) on the left, the
fluid footprint scatter on the right; the stat tiles span full-width below and the member table
breathes to full width. No .collnote explainer renders. Single column on narrow screens
(index.html .collhero).
```

#### Yield to an open plot-expand modal - its own Esc handler (plots.js) ...

```text
Yield to an open plot-expand modal - its own Esc handler (plots.js) closes it, so the drawer
must NOT also close underneath it. Otherwise Escape closes the drawer as before.
...and to an open wget/curl dialog, for the same reason: it is aria-modal, its own Esc handler closes
it, and without this yield Escape closed the drawer BEHIND an open dialog. Tested by not-hidden rather
than by existence: unlike the plot modal, that dialog's markup is always in the document.
```

#### Discovery-controls wiring for the Surveys view

```text
Discovery-controls wiring for the Surveys view. Static registrations - the controls
live in index.html's #surveysview and exist at parse time (drawer.js loads after them). Each handler
mutates this module's discovery state then re-renders the cards; the container listener on #facetChips
survives its own innerHTML re-render (the container element is stable, only its children change).
```

## portal/src/exports.js

#### Scope-following downloads + toast/snackbar

```text
Scope-following downloads + toast/snackbar. Every download acts on scopeSel() (the selection,
else the filtered corpus); paintDownloadRows() owns the Download block's scope line, priced rows
and disabled states. Citation/EDI helpers are referenced at click time only.
CSV/GeoJSON columns are built from the station object + the positional sci row sc[] (sc[SC.q]=q,
sc[SC.qb]=qb, sc[SC.rr]=rr, sc[SC.sw]=sw, sc[SC.dim]=dim) - see the legend in data.js / data-files.md before
reordering export columns.
```

#### ---- the hand-off snackbar ------------------------------------------ ...

```text
---- the hand-off snackbar ------------------------------------------
PROGRESS BELONGS TO THE BROWSER: a hand-off is a 302, the bytes travel browser-to-archive, and
CORS forbids fetching the payload in-page. No progress bar, no download panel, no completion
claim - the page says only what it handed over. It differs from toast() in exactly one way, which is why it is a second element and not a
second use of the first: it can carry ONE action, the wget command for a whole list.
```

#### CSV rows (header + one per station)

```text
CSV rows (header + one per station). Derefs the positional sci row sc[SC.q/qb/rr/dim/sw] at THE export
call site - extracted from the click handler so it is unit-testable: tests/test_populated_portal_smoke.py
value-binds these columns, which is the ONLY coverage of the qb/rr/sw call sites (buildState/drawer
don't expose them). Output is unchanged from the inline version.
```

#### `license`, `license_url` (the deed URL keyed off the canonical id) and ...

```text
`license`, `license_url` (the deed URL keyed off the canonical id) and `attribution` (the
rendered attribution line - the custodian's verbatim statement when declared, else the org(year)
synthesis) travel with the exported rows so the rights don't get stripped when a CSV of the selection
is shared.
The station CSV DROPS six columns - quality, quality_basis, remote_ref,
dimensionality, software and file - leaving a lean identity/geometry/rights row. (These derived-screen
and per-station-file fields stay in the GeoJSON export; the smoke test's column value-binds moved to
the reduced set.) The rights columns license/license_url/attribution stay.
```

#### The LICENSE.txt content that travels inside the client-side ...

```text
The LICENSE.txt content that travels inside the client-side bulk-download zip, mirroring the
engine's _license_text.license_instrument_text EXACTLY - the two implementations are pinned to a shared
vector file (engine/tests/fixtures/license_instrument_vectors.json), consumed by both an engine pytest
AND portal/tests/license_text_vectors.test.js, so they cannot drift silently. Deed URLs + attribution
PROFILES come from the generated LICENSES and PROFILES tables, keyed by the canonical id.
Signature MIRRORS the Python leaf (lic, licensor, year, attribution, sources, changes) so the shared
vectors drive both sides with identical inputs; the m -> (who, yr, attn) derivation lives at the call
site below (as it does in build_portal), not inside the renderer.
```

#### Each custodian profile's s.5 disclaimer once (dedup, first-seen), the ...

```text
Each custodian profile's s.5 disclaimer once (dedup, first-seen), the final paragraph(s)
of the Source-datasets block - a profile-level legal notice, so it renders even under a verbatim
statement. Byte-inert when no source's profile carries a disclaimer. Pinned to the Python leaf.
```

#### Two-phase boot: quality/dimensionality/remote_ref ride each GeoJSON ...

```text
Two-phase boot: quality/dimensionality/remote_ref ride each GeoJSON feature and come from sci.json, a
PHASE 2 product. An export is a FILE that outlives the page, so it must never carry a value the portal
simply had not received yet. AWAIT the gate (already-resolved in the normal case, so the click is
unchanged once hydration is done) rather than degrade.
If sci.json FAILED, awaiting settles on nothing: sciRow returns [] for every station, and the
quality/dimensionality/remote_ref keys would vanish as undefined (JSON.stringify drops them) with no
trace of why. remote_ref carries its own per-row guard besides: a station with no usable sci row
omits the key rather than claiming false, matching its two siblings. So when the product is not usable the
three screening properties are omitted DELIBERATELY and the FILE ITSELF carries the reason: a toast does
not travel with the download, and whoever opens this file next has no other way to learn the difference
between "not screened" and "the screening data never loaded".
```

#### `quality` is the completeness/smoothness diagnostic (sci.json column ...

```text
`quality` is the completeness/smoothness diagnostic (sci.json column q), never a quality ranking; the
property keeps the name it shipped under because renaming it would break every saved GIS project
joined on it. It screens an impedance, so it is null on a tipper-only station (`components` without
`Z`) and on a station whose survey withholds its science, and it is ABSENT rather than null when the
screening product failed to load, which is the distinction GEO_SCI_UNAVAILABLE above exists to state.
Extracted from the click handler for the same reason csvRows was (see above): the honesty rule now has a
branch here, and a branch that only exists inside an onclick is a branch no test can reach.
```

#### POINTERS: the merged provenance-and-hand-off document, one per scope ...

```text
POINTERS: the merged provenance-and-hand-off document, one per scope station. It is
the union of the two files it replaces: EVERY station in scope appears (the archive-pointers
rule), and stations with verified open files carry actionable levels[] rows (the fetch-list
rule), including explicit gap rows where a route could not be built. source_doi is the survey's
OWN dataset DOI or null with the reason - never the time-series collection DOI standing in for a
TF source archive (the earlier mislabel the EDI zip's gap file already refuses).
```

#### ---- the time-series HAND-OFF list ...

```text
---- the time-series HAND-OFF list ---------------------------------------------------------------
The offer is a POINTER FILE, never a server-built zip or a fourth exportSelectionFormat:
AusMT holds none of these bytes, and packaging them would make
this portal a proxy for an archive that already serves them properly.

PORTAL-GENERATED, not gateway-generated. A fifth public gateway route would touch two
independent allowlists, their parity test, both deny-by-default blocks and the route table; the
/go/ts/ path shape already carries survey, station and level, which is the whole of what the
measurement needs. That is also why nothing here calls track(): the request the reader actually
makes is counted at the front door, from the route it names.

Each row states the ROUTE, because that is the string to fetch, and the archive's own address
alongside as an inert reference - so the file still names its bytes if AusMT is down, without
pretending that address is what you were asked to fetch.
```

#### One level's hand-off for the current scope, from the Download block's ...

```text
One level's hand-off for the current scope, from the Download block's time-series rows. The row
names its own level, so no hidden chooser state can narrow it (the defect it replaced: a collapsed
accordion's level toggles silently scoped the old Time-series list export).

A SMALL scope gets its FILES, not a file about them: each route is
handed to the browser exactly as the drawer's single-station tile hands one, and the browser
owns the downloads and their progress; AusMT still hosts and fetches nothing, because the
302s do the pointing. The gate is the TOTAL SIZE, not the file count: up to the gate the
browser is the best tool, and beyond it the offer is the TERMINAL
COMMAND, which is resumable and verifiable at a scale where browser downloads quietly are not.
5 GB, lowered from 10: raw_packed files run 0.2-1.2 GB each, so 10 GB could
hand a browser two dozen large transfers at once, which is where the browser stops being the
better tool. 5 GB keeps the direct path to a handful of files.
```

#### Over the gate the terminal command IS the offer, so the dialog opens ...

```text
Over the gate the terminal command IS the offer, so the dialog opens straight away rather than
behind a snackbar action: an intermediate "Show terminal command" step is a click between the
reader and the only thing that can serve them at this size. No standalone list file either -
the metadata pack already carries the same document as handoff.json, so saving it twice put an
unwanted .json at the head of the reader's downloads.
```

#### The human-readable CITATIONS.txt line for ONE entry

```text
The human-readable CITATIONS.txt line for ONE entry. When the entry has NO DOI the
pack SAYS SO explicitly - "[no DOI assigned]" - rather than silently omitting the field, because a
reference pack should state the absence. The .bib/.ris twins simply OMIT their doi=/DO/UR
fields (drawer.js apa/bibtex/ris already guard on a falsy doi, d2bc616); emitting placeholder text there
would be ingested by reference managers as real bibliographic data - the earlier defect, where
AUSMT_SELF.pb carried "(DOI to be minted per release via Zenodo)" into every no-DOI publisher field.
```

#### An EXPLICIT fallback - a survey with no custodian cite block must not ...

```text
An EXPLICIT fallback - a survey with no custodian cite block must not be SILENTLY rendered as
the AusMT brand, which a bare `m.cite||AUSMT_SELF` does. The human line SAYS the custodian
citation is unrecorded and points at the AusMT package citation instead; the .bib/.ris twins keep
the package fallback but under a survey-slug key, never claiming to BE the custodian's own citation.
```

#### The acknowledgement is DATA-DRIVEN, assembled from the ACTUAL selection ...

```text
The acknowledgement is DATA-DRIVEN, assembled from the ACTUAL selection - the custodians of
record (attribution.custodian, else the organisation) plus each unique source-dataset attribution
(verbatim statement, else the profile-rendered form). The AusLAMP/AuScope/NCI sentence is included
ONLY when the selection references that archive (a survey's ts_pid or a source pointing at NCI/AuScope
/ the collection DOI), never a hardcoded paragraph on every pack.
```

#### Every data download travels with its metadata: the citation files, the ...

```text
Every data download travels with its metadata: the citation files, the
station table and the geometry for the SAME station set, written beside the data - the licence
rights-travel principle extended from LICENSE.txt to citation and context. Awaits the sci gate
so the GeoJSON keeps its honesty rules (the omission note when screening never loaded).
```

#### The BULK-EXPORT LABEL

```text
The BULK-EXPORT LABEL. The multi-file export below marks each file fetch it
issues with this query flag, so the server-log aggregator can tell a drag-selected bulk export from a
single station download. It is a LABEL on a request that already happens: no extra request, no beacon,
nothing about who is asking. The flag rides the QUERY and never the path, because the aggregator strips
the query before attributing a download, so a flagged and an unflagged fetch of the same file are still
one file (see deploy/scripts/aggregate_stats.py: the dedupe key is the query-stripped path).

ONLY this flow labels anything. The drawer's own single-station downloads go through drawer.js
downloadUrl() and stay unlabelled, which is the whole point: an unlabelled fetch is exactly what
"single" means downstream, so leaking the flag onto that path would reclassify every single download
as a bulk one. The gate is therefore the CALL SITE, not the shared dataUrl() helper both use.
```

#### Rights travel with the bytes: one LICENSE.txt per included survey ...

```text
Rights travel with the bytes: one LICENSE.txt per included survey, beside that survey's files
(same slug namespace). Built entirely from client-side SMETA (no fetch), mirroring the served-zip
instrument. The m -> (who, yr, attn) derivation mirrors build_portal's LICENSE.txt call site;
sources/changes ride on SMETA when present (dormant until a survey carries an attribution/sources
block). Extracted from the EDI flow, byte for byte, when the EMTF XML and MTH5 selection zips arrived:
three archives of the same custodian's files must carry the same instrument, and a second copy of this
derivation is exactly how they would come to differ. `included` maps survey name -> zip subdirectory.
```

#### The SELECTION-ZIP EVENT SHAPE, shared by all three bulk buttons

```text
The SELECTION-ZIP EVENT SHAPE, shared by all three bulk buttons. `format` is what the reader receives
and `files` is what is inside it, so the three flows are one comparable series: an operator can ask "how
often is a selection taken as an archive" and "which format is asked for" separately, and the answers
still add up. The three must not disagree: an EDI zip reporting format:"zip" beside derived-format
zips reporting format:"emtfxml"/"mth5" puts ONE action in two vocabularies. Nothing downstream can
tell a naming difference from a behaviour difference, so a chart of "zip exports" would silently
exclude two of the three buttons and a chart by format would double-count the third against the
single-file downloads, which report their own extension through the drawer's dispatchProd.
Bounded-concurrency fetch for the bulk zips. Results keep the INPUT order (zip entries stay
deterministic across runs) and a failure lands as null in its slot, so per-file accounting is
the caller's, unchanged. Six in flight matches a browser's per-host default; the sequential
loop this replaces serialised ~300 round trips behind one another.
```

#### m.doi (the survey's OWN dataset DOI) is the honest TF source archive

```text
m.doi (the survey's OWN dataset DOI) is the honest TF source archive. There is no substitute
when it is absent (TS_COLLECTION is the raw time-series collection, not a TF source archive, and
citing it here would mislabel a different dataset as "the source archive", the earlier defect); so
when no DOI is recorded we state the ACTUAL access reason (embargo vs licence) via withheldReason().
```

#### ---- selection exports for the two AusMT-derived formats ...

```text
---- selection exports for the two AusMT-derived formats ------------------
A reader who has drawn a box around forty stations can take their EDIs in one click. AusMT also serves
a per-station EMTF XML and a per-station MTH5, and until now the only way to collect those over a
selection was forty visits to forty drawers. These two flows are the EDI flow over a different format:
same per-station manifest rows, same bulk label on every fetch, same LICENSE.txt beside the bytes.

One thing genuinely differs, and it drives the honesty rules below. An EDI is the custodian's own file,
so "is it served here?" is a LICENCE question (s.ediAvail) with a legacy flat path to fall back on. A
derived file exists only where the build produced one: eight surveys have no served XML at all, and a
coordinate-generalised or withheld station gets neither format. So availability here is simply "does
this station have a manifest row of this format", there is no fallback path to guess at, and a
selection will routinely contain stations that must be skipped. Skipping them quietly would hand back
an archive of 31 files for 40 stations with nothing to say which nine went missing or why.
```

#### Size honesty: each zip button states what THIS selection would cost ...

```text
Size honesty: each zip button states what THIS selection would cost before it is
clicked, so nobody starts a multi-hundred-megabyte MTH5 pull to find out. It counts only the rows the
export will actually fetch, so it is the estimate for the archive that will arrive, not for the
selection: an EDI whose station has no manifest row (the legacy flat path) contributes no size, which
is why every figure is prefixed "~". No manifest, no figure: a total of 0 would render "~0 B", a claim
that the selection costs nothing, when the truth is that nothing is known yet.

This runs on EVERY KEYSTROKE (filters.js refresh() calls it after re-filtering), so it is a hot path and
is written as ONE pass over the selection that sums all three formats at once, reading each station's
rows through the manifest index (data.js mfFileIndex) rather than rescanning files[] per station per
format. Three passes, each doing a linear scan of the whole manifest per station, cost 670ms per
repaint at 3000 selected stations against a 9000-row manifest, on the input path. The one indexed pass
is ~0.3ms there, and flat in the manifest size.
```

#### The time-series rows: one per level token, priced over the scope ...

```text
The time-series rows: one per level token, priced over the scope, action = that level's fetch
list. Two-phase honesty carries over from the retired chooser: in flight is busy-and-disabled
with the pending hint; a settled-empty deployment says so in the note (a curation state, never a
load error); membership in ts_access.json is the access decision.
```

#### The gap file

```text
The gap file. A station can be absent from this archive for two DIFFERENT reasons and they are not
interchangeable: its survey is not redistributable here at all (licence/embargo, the same wording and
the same archive pointers the EDI zip writes), or the survey IS served but this format was never
produced for that station. A third list records files that were served but did not come back, which
is a transport failure and not a statement about the corpus at all.
```

## portal/src/fetchcmd.js

#### The terminal-command composers, with no DOM and no SPA state

```text
The composers turn a list of hand-off rows (the document exports.js tsHandoffDocument builds in the
SPA, and the engine writes as /data/pages/fetch/<slug>.json for a survey page) into the command a
reader runs in their own terminal: wget on Linux, curl on macOS and Windows. index.html loads this
before exports.js and every generated survey page loads it beside fetchdialog.js, so the SPA's
Select and download flow and the page's download card compose the same bytes from the same rows.
Both trees are held to one fixture, contract/fetch_handoff.json: the portal node test asserts the
composers reproduce its commands and the SPA's own document builder reproduces its document; the
engine test asserts its emitter over the fixture register equals the same document.
```

#### The output PATH for one fetched level: <survey slug>/<level>/<archive ...

```text
The output PATH for one fetched level: <survey slug>/<level>/<archive basename>. The bare basename is
NOT unique - across the corpus a station's level0 and level1_mth5 can carry the same one, and basenames
repeat across surveys - so writing by basename alone lets a second product overwrite (or, with curl -C -,
RESUME INTO and corrupt) the first. Keying by slug+level is collision-free over every corpus row, and
mirrors the selection zips' own survey-slug namespacing.
```


#### POSIX single-quote a token so a register-derived path segment is ...

```text
POSIX single-quote a token so a register-derived path segment is LITERAL in bash/zsh: inside single
quotes $( ), backticks, ", ; and space are all inert, and an embedded ' is close-escape-reopen'd. The
filename is the one field taken VERBATIM from third-party ts-index registers with no charset gate
upstream, so it is quoted at the client (belt-and-braces; the url is already per-segment encoded).
```


#### Windows curl.exe may be pasted into PowerShell OR cmd, which quote ...

```text
Windows curl.exe may be pasted into PowerShell OR cmd, which quote INCOMPATIBLY (PowerShell interpolates
$()/backtick/$var inside "", cmd expands %VAR%; single quotes are literal text in cmd, not quoting), so
no one wrap is both safe and faithful in both. The built path is therefore restricted to a
metacharacter-free charset (others -> _), which leaves double quotes inert in either shell. The bytes
are unchanged; only the LOCAL name is normalised, and WGET_OS_NOTES.win says so.
```


#### The unix form

```text
The unix form. One `wget` per file, not a single --content-disposition -i - here-doc: the header
filename lands in the CURRENT dir, so two files that share a Content-Disposition name would collide and
wget silently forks the loser to name.1. -P <slug>/<level> gives each its own directory - wget creates
the tree and the collision cannot happen. -c makes a re-run RESUME (a completed file is skipped, a
partial continues; the archive serves ranges). -q --show-progress keeps one clean bar per file. Single
quotes keep the prefix and the route literal. It fetches the ROUTES, never the archive addresses beside
them, because the route is what the front door counts.
```


#### The curl form, for macOS and Windows: curl is PREINSTALLED on both ...

```text
The curl form, for macOS and Windows: curl is PREINSTALLED on both (Apple ships it; Microsoft ships a
real curl.exe on Windows 10+), so neither platform is sent to a third-party binary. Output names are
explicit -o paths (which is also what lets -C - resume coexist with names: curl's header-naming -J
refuses -C), namespaced by slug+level so no two collide, with --create-dirs building the tree. -L
follows the 302s. The name is shell-quoted at the client: single quotes on macOS (POSIX, verbatim), a
safe-charset restriction on Windows (curl.exe is pasted into PowerShell or cmd, which quote
incompatibly). The url stays double-quoted - it is already per-segment encoded, so it carries no
metacharacter. On Windows the exe is named in full: PowerShell aliases bare curl to a different command.
```


#### The OS table and the platform detector

```text
One line per platform: what to run the command with, and nothing the dialog's shared instructions
already say. Detection only picks the tab that opens first; researchers copy commands for other
machines, so all three stay one click away. "windows" is matched, never bare "win": Darwin, the
kernel some macOS user-agent strings report, contains "win".
```

## portal/src/fetchdialog.js

#### The "Fetch from your terminal" dialog, shared by the SPA and the survey pages

```text
The controller for #wgetModal: paint the command for the chosen tab, open with focus on the box,
close on Escape, on a click on the scrim, or on Close, and hand focus back to whatever opened it.
The SPA's index.html and every generated survey page carry the same markup (same ids, roles and
tab structure, held equal by the engine's page test), so one file drives both. The only host
difference is how a copy reports itself: the SPA's toast where drawer.js copyTxt exists, the Copy
button's own label for a moment on a page, which has no toast. Bindings are guarded, because a
harness that stubs the document must still load the file.
```

#### The wget dialog: show the command (scrollable), say where to run it ...

```text
The wget dialog: show the command (scrollable), say where to run it, THEN offer the copy - a
reader should see what lands on their clipboard. Per-platform tabs, with the DETECTED platform
pre-selected (detection only picks the default tab; researchers copy commands for other
machines, so all three stay one click away). Guarded binds like every other control.
```


#### Modal contract

```text
The dialog declares aria-modal, so it owes the three behaviours the welcome popup (its own visual
shell) already has: Escape, click-out, and focus back to whatever opened it. Escape is also the
reason drawer.js yields to an open #wgetModal: otherwise Esc over this dialog would close the
drawer behind it. aria-selected rides with the .on class on the OS tabs, never separately: the
class is the paint, the attribute is the only thing a screen reader can read, and two states that
can disagree eventually do.
```

## portal/src/filters.js

#### Shared station filter (drives both Map and Surveys) + the hierarchy tree

```text
Shared station filter (drives both Map and Surveys) + the hierarchy tree. buildTree() is
data-dependent and called by main after ST is built. recolor lives in map.js and is
referenced only inside event handlers (runtime), never at load time.

A survey row in the tree prints the survey's label, which is its survey.yaml `name`, whole and
unedited: the display title every surface shows (tree, catalogue cards, recently-added strip,
survey and hub pages, link-preview cards), so a prefix such as "AusLAMP " is part of it and is
never stripped here. A shorter row is the curator's call, made in `name`.
```

#### up here so renderFind() (which resets it) is never in its temporal dead ...

```text
up here so renderFind() (which resets it) is never in its temporal dead zone.
The period-window control is retired; the predicate is HEADLESS like qMin below - the
bounds live in state.js (periodLo/periodHi, full-range by default) and are drivable by harnesses.
A revival note: the old heading said "cover this period window" while the predicate is an OVERLAP
test; any returning control must state the overlap semantics.
Year-range predicate. A station passes when its SURVEY's [year_start,year_end] overlaps the
typed [from,to] range; either input may be blank (an open end on that side). Unknown years
(survey declares no dates) PASS when both inputs are empty (no filter in effect) but FAIL as soon
as either is set - a modeller who typed a year range is asking for DATED data, so silently
including undated stations would misrepresent the range as covering them.
The rule itself, over a record's OWN two years. It is read on two surfaces - the map filters stations
(passesYearRange below) and the survey grid filters surveys (drawer.js _surveyPassesYears) - and it
lived as two verbatim copies in two files, differing only in the field names each surface spells its
years with. That is the shape a rule drifts in: one copy gets corrected and the other does not. One
definition, two callers, and the harness pins the two readings against each other.
```

#### Two-phase boot: s.q comes from sci.json, a PHASE 2 product

```text
Two-phase boot: s.q comes from sci.json, a PHASE 2 product. Until that product is USABLE this predicate
is INERT: a completeness value that has not arrived is not a FAILING one, and applying it would hide
every station on the map (and empty the counts) over data the portal does not have. hydrUsable, not
!hydrating: a FAILED sci.json leaves s.q undefined exactly as an in-flight one does, so a pending-only
gate would go live on a broken build and report "0 of 5 shown", which reads as a screening outcome.
SCI_READY re-runs refresh() the moment the values land, so a filter set early still takes effect.
No completeness THRESHOLD control is offered with the Availability group; the predicate
is kept because qMin is still drivable (the headless drivers set it) and because deleting a
screening rule is a curation decision, not a rail-layout one.
```

#### "Downloadable here" is the s.ediAvail licence predicate (the retired ...

```text
"Downloadable here" is the s.ediAvail licence predicate (the retired tickbox's, then the Data
available dropdown's "tf" option, the same flag the selection exports read for their not-included
honesty). The CONTROL was promoted to the discovery bar and the predicate stayed exactly here, so
the map filters on it as it always did; only where a reader sets it has changed.
```

#### Data available: the single-select level chooser in Browse

```text
Data available: the single-select level chooser in Browse. Level 2 reads the catalogue; a
time-series level reads ts_access.json. A time-series token filters on ts_access.json membership
and is INERT until the index has landed: a route that has not arrived is not a missing one, and
filtering on it would empty the map over data the portal does not have. paintAvailSelect disables
the time-series options across the same window (belt and braces), and TSACC_READY re-runs
refresh() so a choice made early still takes effect. Membership in the index IS the access
decision: nothing here re-derives time-series availability, and no filter state can surface a
station the build gated out. Level 2 is never inert, because the catalogue it reads is a phase-1
product, and it returns before the index is consulted.
```

#### Level 2 (Transfer Functions): a station whose transfer function AusMT ...

```text
Level 2 (Transfer Functions): a station whose transfer function AusMT serves, read from the
catalogue. The station has periods (catalogue n_periods above zero), and its survey's access level
is open (drawer.js isOpenAccess over surveys.json), which is the build's own display gate: for an
embargoed or metadata-only survey the engine empties the station's curves and withholds its
derived products, so the transfer function is not served even though the station stays in the
catalogue. This is deliberately NOT the "Downloadable here" chip (s.ediAvail): an open survey under
a non-redistributable licence still has its transfer functions plotted and screened here, it just
offers no file. On a corpus with no embargoed or metadata-only survey the option keeps every
station; it exists so the chooser names every data level AusMT handles, and as the place a Level 3
option will follow.
```

#### Surveys-view search: a case-insensitive substring across the survey ...

```text
Surveys-view search: a case-insensitive substring across the survey name, org,
region and blurb. Reads the discovery-bar #surveySearch input (NOT the rail #find; the rail is
hidden on the Surveys view, so the discovery search REPLACES #find as that view's search). Empty
query (or no input present, e.g. a bare fixture) matches everything.
```

#### Stage B (selection-state isolation): the Surveys CATALOGUE is filtered ...

```text
Stage B (selection-state isolation): the Surveys CATALOGUE is filtered ONLY by its own discovery
controls, the #surveySearch box (surveyMatchesSearch) plus the discovery facets (surveyPassesFacets,
applied by renderCards / updateCounts). It must not read passesCore, so the map rail's tree / type /
period / year / selection state can never hide a card. Coupling passesCore here lets the All-EDIs tile,
which checks a single tree box to scope the MAP, empty the whole catalogue with the rail (its only undo)
hidden on this view. The MAP still filters on passesCore via passes() / `visible`; only the catalogue is
cut loose.
```

#### Make the live results keyboard-usable

```text
Make the live results keyboard-usable. The container is role="listbox" (index.html);
tag each REAL result (a data-find row, not the "no matches" filler) as an option with a stable id so
the input can point aria-activedescendant at the highlighted one. Matching logic above is untouched.
```

#### Coordinate access: a custodian-withheld station has null lat/lon (no ...

```text
Coordinate access: a custodian-withheld station has null lat/lon (no position). It must NOT be
spatially selectable - without this guard null coerces to 0 and a polygon over (0,0) would phantom-
select it. It stays in ST/visible (counted, findable by name/text), just never in a bbox/shape hit.
```

#### The footer counter is ONE shell with a CONTEXTUAL slot

```text
The footer counter is ONE shell with a CONTEXTUAL slot, and the whole of the footer's right zone.
A fixed "N shown / M selected / T total" describes what the reader is looking at only on the map:
on the Surveys view it counts stations while the screen shows survey cards, and on the Collections
views it counts something not on screen at all. The shell never moves; only this slot's content
changes, and where nothing true can be said about what is on screen it says nothing rather than
leaving a stale number standing.
```

#### The WORKSPACE LINE

```text
The WORKSPACE LINE. Its first number mirrors the discovery-filtered catalogue (#surveyCount) - the
search box AND the discovery facets - never the map rail's tree / type / period / year. Its second
counts STATIONS, because stations are what a selection holds and what the download builder takes.
With nothing selected the clause is hidden: "0 stations selected" is true and is noise.
```

#### MAP: the three station counts, rebuilt into the form index.html ships ...

```text
MAP: the three station counts, rebuilt into the form index.html ships (ids included, since other
surfaces paint them by id). The three numbers are plain integers; _countN belongs to the workspace
line beside them. The counts pin drives a 1,200-station window, because at the fixture's five the
two formats are the same string.
```

#### ONE call paints the visible set into the map's single dot container ...

```text
ONE call paints the visible set into the map's single dot container; map.js owns the layer and this
stays the caller it always was. Nothing collapses, so a filter change is the only thing that can alter
what is on the map: only POSITIONED stations reach the layer, and a withheld-coordinate station has
no marker (buildMarkers skipped it). It remains in `visible` (counted), just not on the map.
```

#### Downloads follow the SCOPE (scopeStations), so the metadata buttons ...

```text
Downloads follow the SCOPE (scopeStations), so the metadata buttons enable whenever the
scope is non-empty - with nothing selected they act on the filtered corpus, and the scope line
says so. Guarded per element: a renamed button must not abort every later line of this function
on each selection change (the bind-time console.error is the loud signal).
```

#### The Download block (scope line, the three Level 2 rows, the time-series ...

```text
The Download block (scope line, the three Level 2 rows, the time-series rows) is owned by
exports.js, which owns the packaging the metas must agree with; re-painted here, where the
selection is known to have changed. Guarded like the other cross-module calls: a harness that
loads filters.js without exports.js still updates the counts.
```

#### Tree disclosure state

```text
Tree disclosure state. Collapse is IN-MEMORY only (no persistence - polish item), keyed
"c:<country>" / "o:<country||org>" / "k:<collection id>" (the || separator is the tree's existing
org-namespacing convention). Visibility is applied by WALKING the flat rows: a row hides when ANY
ancestor key is collapsed, so re-expanding a country keeps a collapsed org's surveys hidden.
INVARIANT (test-pinned): collapse/expand touches ONLY row visibility - never a checkbox, never the
filter result (passesCore reads `input[value]:checked`, and a hidden row's checkbox still matches),
so checked-but-hidden surveys stay on the map.
```

#### Caret factory - its OWN click target INSIDE the label-wrapped row

```text
Caret factory - its OWN click target INSIDE the label-wrapped row. preventDefault stops
the label from activating its checkbox (the click-target hazard, test-pinned); stopPropagation
keeps the click out of any delegated handlers. Glyph is synced by applyTreeVisibility above.
```

#### Collections toggle group - FIRST, above all countries, only when the ...

```text
Collections toggle group - FIRST, above all countries, only when the boot data has
collections (same non-empty gating as the Collections tab). Collections are CROSS-CUTTING (a
programme can span orgs) so this is NOT a nesting level: the checkbox is a PUSH-ONLY bulk toggle
with the country/org semantics - on change it sets every MEMBER survey's checkbox (matched by
LABEL: COLL[cid].surveys holds labels and survey checkboxes use value=<label>) and refreshes. No
derived/indeterminate state (country/org don't either). The row is
just name + survey count + station count: no nested member list, no caret (per-survey toggling
lives in the org hierarchy). Org rows/counts below are untouched: member surveys still live under their orgs.
The Collections group is mounted in its OWN block (#collGroup) ABOVE the country/org/survey
tree, not first-within #tree. Only the mount point changed - the heading, the row label, the push-only
bulk-toggle semantics and the member-survey sync (still matched against #tree's value checkboxes) are
unchanged. Fallback to `tree` keeps any harness without the #collGroup element working as before.
```

#### static control wiring (registrations only; functions resolved at event ...

```text
static control wiring (registrations only; functions resolved at event time)
The SINGLE data-type state path. Both ends of the type filter reach it: the rail's own checkboxes, and
the map legend's type rows (which proxy those checkboxes and dispatch this very event - see
toggleLegendType/syncLegendTypes in main.js). syncLegendTypes repaints the legend FROM the checkbox
state, so a rail flip dims the legend row and a legend flip confirms itself, off one function. Guarded
on typeof for the same reason every other handler here resolves late: main.js loads after this file.
```

#### Activation is shared between a mouse click and a keyboard Enter ...

```text
Activation is shared between a mouse click and a keyboard Enter (below), so both take
the identical path. `it` is a .fitem option element (has data-find). Kept verbatim from the old click
handler body - no routing change, only extracted so Enter can reuse it.
```

#### Keyboard path for the Find dropdown

```text
Keyboard path for the Find dropdown. ArrowUp/Down move an active-descendant highlight,
Enter activates the highlighted option (same activateFindItem as a click), Esc clears the query. No CSS
rule is added to index.html for the highlight - the active option is
styled inline to match the existing :hover look (accent fill, accent ink), and un-styled on move-off.
(findActive is declared at the top of this file to avoid a temporal-dead-zone hazard in renderFind.)
```

#### ---- Availability > Time series: the per-level chooser ...

```text
---- Availability > Time series: the per-level chooser ------------------------------------------
The access posture, restated where the level filter reads it (passesCore) and where the Download
rows price it (exports.js paintDownloadRows): which stations appear in ts_access.json was decided
in the build - open access, a verified register row, never level_2 - so nothing in the portal
re-derives availability from survey metadata, and no control state can bring back a station the
build gated out. The two-phase hints are shared by the Data available options and the Download
rows; in flight and settled-empty are NOT the same fact (one resolves itself, one is a statement
about the build), so each surface names which it is in.
```

#### The current DOWNLOAD SCOPE: the selection when one exists, else the ...

```text
The current DOWNLOAD SCOPE: the selection when one exists, else the filtered corpus -
exactly what "Select all filtered" would take. One rule, no modes; the scope line in the Download
block states which. exports.js reads this for every download and every priced row.
```

#### Rail Browse and Select-and-download mode

```text
Rail Browse and Select-and-download mode. Browse (default) is
every map filter (find, data type, Data available, year, tree); Select & download is the
map-selection box and the Download/Metadata blocks
(advanced). It is a pure show/hide of the two mode panes - it never touches data-views (view/mode are
orthogonal: a section is visible iff its mode pane is shown AND its own data-views allows the view).
```

#### Stage B (selection-state isolation): the All-EDIs / survey "Download" ...

```text
Stage B (selection-state isolation): the All-EDIs / survey "Download" tile (selectSurvey, drawer.js)
enters Select & download mode and scopes the MAP by checking ONLY its own survey in the tree. That map
scoping is a TEMPORARY LENS, not a durable filter: snapshot the survey checkboxes it is about to mutate
on entry (enterSelectLens) and put them back when the visitor leaves the lens - returns to Browse
(setSidebarMode below) or navigates off the map (setView, main.js). The snapshot is taken ONLY by the
tile flow, so a visitor hand-toggling tree boxes in Browse mode is NEVER captured or restored (their
state stands). Scope is tight: only the `input[value]` survey checkboxes selectSurvey touches are
captured / restored; country / org parents and every other control are left exactly as they are.
```

#### Stage B: leaving Select & download for Browse ends any All-EDIs lens - ...

```text
Stage B: leaving Select & download for Browse ends any All-EDIs lens - restore the survey checkboxes the
tile scoped so the Browse pane shows the visitor's own tree again, never the single-survey scoping the
tile applied. Guarded on the select->browse transition so repeated setSidebarMode("browse") calls and a
visitor's plain Browse use are untouched.
```

#### "Select all filtered" makes a selection, so auto-switch to Select & ...

```text
"Select all filtered" makes a selection, so auto-switch to Select & download for discoverability of
the exports it just enabled: the same nudge the draw-created handler in map.js makes.
It also CLEARS any drawn shape: refresh() re-derives the selection from shapes, so a stale shape
would silently discard the select-all on the next filter change.
```

#### Availability > Transfer functions: the #tfAvail CHECKBOX is gone ...

```text
Availability > Transfer functions: the #tfAvail CHECKBOX is gone, folded into the Browse
"Data available" single-select (#availSel, its "tf" option).
The PREDICATE s.ediAvail outlived the control exactly as this comment always said it would: it is
read in passesCore() above and by the selection exports' three-way not-included honesty.
```

#### The phone selection

At 900px and narrower (`sheetPhone()` in `sheet.js`, the phone sheet and the tablet card alike) a
station is selected by what the map shows, not by a drawn shape. Above 900px none of this runs and
the desktop selection is what it was.

**Select what is in view.** `stationsInView(bounds)` returns the catalogue indices of the stations
that pass the current filters (`visible`) and lie inside `bounds`, in catalogue order. It reads only
the four edges a Leaflet `LatLngBounds` gives (`getSouth`, `getNorth`, `getWest`, `getEast`), so a test
passes a stub, and a map that cannot state its edges has nothing in view. It applies the exclusions a
drawn shape applies (`inShapes`): a station hidden by its data type, its survey or collection in the
tree, Find or any other filter is not in `visible`, and a station whose position the custodian
withholds (`hasPosition` false) is never in a view. An embargoed station keeps its place on the map
and is selected as a drawn shape selects it; the selection exports leave its files out and say why,
exactly as at desktop. A view panned across the antimeridian reports longitudes past 180, so each
station is also tried at its longitude plus and minus 360. `selectInView()` clears any drawn shape,
because `refresh()` re-derives the selection from shapes, and replaces the selection with the
stations in the map's current view (`map.getBounds()`). The map runs under the sheet on a phone and
under the card in the tablet band, so the view, its count and the selection include the stations the
panel covers, not only those left visible beside it.

The Select pane shows the control as "Select what's in view" (`#selInView`, a `type="button"` with
`aria-describedby` pointing at the count) with the number it would take beside it (`#selInViewN`,
"N in view"). The count is repainted when the map stops moving (`moveend`) and on every selection or
filter change (`updateSel` calls `paintPhoneSelection`), and `sheetSync` repaints it when the window
crosses 900px. With nothing selected the hint (`#selHint`) reads its `data-phone` text, which names the
phone's two ways to select instead of the draw toolbar; above 900px it keeps the markup's own text.
Clear selection is the desktop's control, whose " & shapes" is hidden at these widths
(`.selbox .deskonly`). `interaction_test.js` drives a stubbed view at the phone query: the stations it
selects, a hidden survey and a withheld position left out, Find narrowing the result, the count
following `moveend`, and the button and Clear.

**The selection list.** On the phone layout the selection box ends with `#selList`, a labelled
`<ul>` of the selected stations in catalogue order (the order the exports write them, whatever order
the taps came in). Each row (`li.selrow`, 44px tall) names the station and its survey and ends with a
remove button (`button.sr-rm`, 44px square, labelled `Remove <id> from the selection`); a click on it
goes through `toggleSelected`, so the counts, the peek row, the hint, the downloads and the dot's
stroke follow, and focus moves to the remove control that took the removed row's place. The rows are
built with `createElement` and `textContent`. Past `SEL_LIST_MAX` rows (100) the list ends with a
line saying how many more stations the downloads take, so a view selection of thousands of stations
does not build thousands of rows. An empty list draws nothing (`.selbox .sellist:empty`), and above
900px it is neither drawn nor filled. The counts line in the peek row is the desktop's own line
(`updateCounts`), so it states the selection there as it does in the desktop footer.

Measured in headless Chrome (a fine pointer) on the five-station interaction fixture with the sheet
at full and a view selection of four stations: at 375 x 812, "Select what's in view" 239 x 44 with
"4 in view" beside it, Clear selection 317 x 44, each list row 317 x 45 with its remove control
44 x 44, the list ending above the Download block, the draw buttons not drawn (0 x 0) and the
document 375px wide; at 800 x 1024, in the tablet card, the same control 282 x 44, rows 360 x 45
and remove controls 44 x 44.

**The exports.** A view selection, a tapped selection and a drawn one are the same `selected` set, so
every selection export reads it through `scopeSel()` unchanged: the station CSV, the GeoJSON, the
citation pack, the pointers and the three file exports, whose file requests each carry the
`sel=bulk` flag (`SEL_BULK_FLAG` in `exports.js`), so a phone's bulk export counts as one bulk
export. `exports.js` has no phone branch. `interaction_test.js` runs every export over a view selection
on the phone layout and over the same stations set by id in a desktop window, and holds that the
two request the same files, each flagged, and write the same documents and archive entries,
including the pointers that name the stations whose files are not redistributed (a station whose
EDI is not redistributable and the embargoed one).

## portal/src/main.js

#### The counts line rides the sheet's peek row on the phone layout

```text
The counts line rides the sheet's peek row on the phone layout and the footer's right zone otherwise.
```

`placeCounts()` moves `#footerCounts` (and the `#countSlot` filters.js paints) into `#sheetPeek` while
`sheetPhone()` holds, and back into `footer .fright` otherwise. The element moves; it is never
copied, so the ids the counters are painted by stay unique.

#### Fold the boot-loaded coordinate policy onto each station (generalised | ...

```text
Fold the boot-loaded coordinate policy onto each station (generalised | withheld), keyed by
the authoritative ausmt_id just derived; null when exact/unmarked. Positions are already masked in the
catalogue - this signals POLICY, not position - so the drawer can badge a generalised station honestly
without re-deriving precision client-side (forbidden by the record). Tolerant of an absent artifact.
```

#### slug -> survey label, for the #/survey/<slug> route (the published ...

```text
slug -> survey label, for the #/survey/<slug> route (the published /surveys/<slug> path URLs;
the sitemap emits 301 into this route at the front door under the path-URL contract).
ausmt_id is
au.<slug>.<station> - mirrors the engine's own slug_of derivation in extract/build_portal.py
rather than re-slugifying the label, so it stays correct even if a label's slugification is
irregular). Prefer the authoritative SMETA[survey].slug; fall back to deriving it from a
station's own ausmt_id (strip "au." and the trailing ".<station>") for older data without it.
```

#### Two-phase boot: the ONLY two station fields that come from sci.json

```text
Two-phase boot: the ONLY two station fields that come from sci.json. buildState() runs at first paint,
before sci.json has landed, so it derives them from an empty row; this re-folds them from the real data
the moment SCI_READY settles. Identical expressions to buildState's own (sciRow keeps the deref shared),
so a hydrated station is byte-for-byte what a single-phase boot produced.
```

#### Build AUSLAMP_SET (survey SLUGS in the `auslamp` collection) from the ...

```text
Build AUSLAMP_SET (survey SLUGS in the `auslamp` collection) from the boot data. The
collections.json member list (COLL.auslamp.surveys) holds survey LABELS, not slugs (the engine keys
_group_collections by the survey.yaml name; see build_portal.py); the portal's partition/colour
predicates key off s.slug, so each label is resolved through SMETA[label].slug here - the SAME
authoritative slug the engine wrote (no re-derivation). Absent collection / absent slug => empty set
(graceful degrade). Rebuildable (not a boot-only const) so a test can repopulate COLL and re-run it.
```

#### corpus-wide year hints on the two Year range ...

```text
corpus-wide year hints on the two Year range inputs - placeholder + min/max
attrs from the min year_start / max year_end across ALL of SMETA (not just ST, so an undated-in-CAT
survey with declared dates still counts), plus the range appended to the section label, e.g.
"Year range (2019-2022)". Values themselves stay EMPTY on load - deliberately NOT defaulted to the
corpus range: passesYearRange() treats a set input as "a range WAS requested" and hides undated
surveys, so pre-filling the inputs would immediately (and silently) drop every undated survey the
moment the page loads. These are hints for what values are meaningful, not a default filter.
```

#### ---- "Recently added" ...

```text
---- "Recently added" -------------------------------------------------------------------------
LOCKSTEP RULE (keep identical to the engine's _survey_latest_date at
engine/extract/build_portal.py:467-489): a survey's "latest date" is the max well-formed
YYYY-MM-DD among all release_notes[].date PLUS attribution.declared_date when present; else
Dec-31 of (year_end||year_start); else null. Expressed here in JS, not shared code (Python vs
JS), so the portal strip and the Atom feed can never name a different "latest" survey; when the
rule changes on either side, change BOTH. The 30-day window and 3-item cap below are PORTAL-ONLY
display rules for the strip; feed.xml keeps every dated survey.
```

#### ONE concise horizontal line, wrapping - "Recently added: Vulcan ...

```text
ONE concise horizontal line, wrapping - "Recently added: Vulcan 2022 (interpunct)
AusLAMP Queensland Phase 3" - not a heading over a column of rows. A block form leaves a large
sparse box of mostly empty space between the reader and the catalogue, which is information kept
only because it exists. The date is what makes an entry recent, so
it is not dropped: it rides each link as its title rather than spending a second line.
```

#### ONE surface only (the surveys-view #recentStrip)

```text
ONE surface only (the surveys-view #recentStrip). The map-rail #recentSideSection/#recentSide was
deleted: rendering it here un-hid its section on EVERY view whenever any survey was dated (the
data-views toggle in setView un-hid it for the map view, and this render then un-hid it wholesale),
which leaked the section onto the Surveys/Collections views. Hidden entirely when empty.
```

#### Stage B (selection-state isolation): navigating OFF the map ends any ...

```text
Stage B (selection-state isolation): navigating OFF the map ends any All-EDIs selection lens - the lens
is a map-scoped view and its rail is hidden on other views, so it must not persist. Restore BEFORE
curView flips so restoreSelectLens's refresh() runs against the outgoing view. Entering the map
(v==="map") is deliberately excluded, so selectSurvey's own setView("map") never undoes the scoping it
just applied. (The only mode-exit path, the Browse button, is covered in setSidebarMode; Escape and the
export / done actions change neither the mode nor the view, so there is nothing to restore for them.)
```

#### The left filter rail (+ its resize handle) belong to the MAP view

```text
The left filter rail (+ its resize handle) belong to the MAP view. On Surveys and
Collections the rail's controls don't apply (search + facet chips live in the discovery bar there),
so hide both and let the content span the width. The map view restores them, and the invalidateSize
on its setTimeout below reclaims the space. openCollectionPage mirrors this on its manual path.
```

#### Only Map switches a view in place

```text
Only Map switches a view in place. Surveys and
Collections are real links to the served hub pages, and a click handler on a control that is
navigating away would run a view switch the page is about to leave: a visible flash of the wrong
view on a slow load, and dead work otherwise. setView("surveys"/"collections") stays the way IN to
the in-app grids for routeFromHash, the tour and the drawer's own back-navigation.
```

#### The fetch deep link

```text
#/survey/<slug>?fetch=<level> is the href of every "Build a download script" anchor on a generated
survey page: the route a reader without script follows, and the fallback when the page's own fetch
of its hand-off document fails. routeFromHash opens the survey exactly as the plain route does, then
answerFetchDeepLink consumes the query first, with history.replaceState as the tour parameter is
removed, so a reload or a Back lands on #/survey/<slug> and the dialog does not re-open behind the
reader. Once the hand-off index has landed (TSACC_READY), the survey's own stations at the linked
level become the hand-off document and the dialog, and nothing else: no browser hand-off, no
metadata pack, no snackbar chain. A level outside the TS_ROUTE_LEVELS vocabulary opens the survey
and no dialog; level1_netcdf is inside it, because the engine still prints a card for a routed
NetCDF file and that card's href must still open its dialog. A survey with nothing routable at that
level says so in the snackbar.
```

#### The PLURAL routes

```text
The PLURAL routes. Published HTML has pointed at #/surveys since the entity pages shipped (every
survey page's back-nav, plus 404.html's recovery link) and no branch matched it, so the hash fell
through and the reader stayed on whatever view was showing. Those links now target the served
/surveys and /collections index pages, but the hash form is out in the wild for good, so it lands
where its name promises. Listed first, and matched EXACTLY, so neither shadows the singular
entity routes below (the strings share a prefix).
```

#### The entity page's button for this route is labelled "View all stations ...

```text
The entity page's button for this route is labelled "View all stations on the main map", so the
route must FRAME the survey: openSurvey rewrites the hash and renders but frames nothing, and the
setView above is on the station branch only. focusSurvey is the seam the drawer's own "View on
map" control uses, so the route delivers the same framing and the same Option-A dim. Called AFTER
openSurvey so the fit padding measures the drawer that is actually open.
Called directly, as filters.js does: focusSurvey is a top-level declaration in drawer.js,
which index.html loads before this file, so a typeof guard here could never be false and
would only turn a real regression into a silent no-op.
```

#### "View all stations on main map" from a collection page - switch to the ...

```text
"View all stations on main map" from a collection page - switch to the map view and
fit the map to the collection's extent. Prefers the collection's declared bbox; falls back to the
bounds of its member stations' positions. Uses the same setView/map seams the rest of the app does.
```

#### Drawer left-edge drag handle

```text
Drawer left-edge drag handle. It reuses the resizer pattern but is created HERE
(never in drawer.js) and parented to .content - NOT #drawer, whose innerHTML drawer.js rewrites on every
open (which would wipe a child handle). A MutationObserver mirrors the drawer's open state onto the
handle's visibility + left-edge position, so drawer.js internals stay untouched. min 420px, max 60vw;
invalidateSize on drag end.
```

#### Load-error copy distinguishes the two real causes rather than always ...

```text
Load-error copy distinguishes the two real causes rather than always blaming file:// (which was
this message's original, pre-container diagnosis): over HTTP a failed data load almost always
means the deployment simply has no published data build yet (e.g. site-data/current absent on a
fresh server) - an operator hint, phrased so a visitor still understands the portal is fine.
```

#### --- First-visit welcome popup ...

```text
--- First-visit welcome popup -----------------------------------------------------------
The first-visit surface is a small centred MODAL popup (#introWelcome).
It offers exactly: "Take the 2-minute tour" (starts the tour),
"Browse immediately" (close), and a "Don't show this again" checkbox that
GATES persistence - ticked, every close path (tour / browse / Esc / click-out) persists the dismissal
via the existing localStorage key; unticked, the popup may return next visit. Esc and click-out behave
as "Browse immediately". First-visit show fires from runInit() (populated AND empty-data paths).
There is no header "How to use AusMT" item and no #introOverlay "How AusMT works" panel, so there is
no on-demand tour button either.
The tour is reached by the ?tour=1 query parameter handled in maybeShowIntro() below, which About links as
"start the guided tour". It is checked BEFORE the seen flag on purpose: someone who ticked "don't show
this again" months ago is exactly the person who follows that link, so the flag must not swallow it.
```

#### ?tour=1 (About's "start the guided tour" link) starts the tour outright ...

```text
?tour=1 (About's "start the guided tour" link) starts the tour outright and shows no popup. Anything
else falls back to the first-visit rule: show the welcome popup unless the visitor dismissed it.
The parameter is dropped from the address bar once the tour is running (same replaceState pattern the
drawer and the tour itself use for their hashes), so a later reload browses the portal rather than
replaying the tour at someone who has finished it.
```

#### Static map legend (bottom-left): a coloured dot per data type, and ...

```text
Static map legend (bottom-left): a coloured dot per data type, and nothing else, since
a dot is the only thing the map draws. The dots read the LIVE --lpmt/--bbmt/--amt/--gds tokens via var(),
so they track any future colour change automatically. Built once (idempotent). Collapsible on small
widths (the toggle only shows there via CSS); starts collapsed on a narrow viewport.
The legend is parented INTO the Leaflet map container (#map), not to .content. As a
child of #content it was a sibling of #map in that flex row - an absolutely-positioned box, but living
in the same positioned/flex context as the map, so it participated in that layout and could nudge the
map's framing at load. Inside #map (which Leaflet keeps position:relative) it is an overlay that can
NEVER affect the map container's own size or centre: #map's box is measured before this child is
appended and an absolute child adds nothing to it. It also rides #map's display toggle for free.

INTERACTIVE LEGEND: a visitor tried to CLICK the data-type rows to show/hide sites, which
is the reasonable reading - the rail's DATA TYPE checkboxes use the identical dot+label visual language
and ARE toggles, and mapping tools conventionally make a legend a layer switch. So the four TYPE rows are
real toggle buttons that PROXY the rail's #typeBoxes checkboxes. There is deliberately NO second state
store: a legend click flips the SAME checkbox the rail owns and dispatches its change event, so the one
existing #typeBoxes path (filters.js) runs every consumer - passesCore, the map redraw, the footer
counts, the surveys-view decoupling and the select-lens semantics - exactly as a rail click does.
There is no survey-badge row: the legend may not key an object the
map does not draw, and the map draws nothing but the four data types.

Resolve a rail type checkbox by its type key (LPMT / BBMT / AMT / GDS - the keys passesCore compares
against s.type). Read live from the DOM on each call: the rail is the single source of truth.
```

#### Two-way sync: repaint the legend FROM the checkboxes

```text
Two-way sync: repaint the legend FROM the checkboxes. Called from the one #typeBoxes change path, so a
rail flip and a legend flip both land here. An off type renders dimmed (the .legoff opacity covers the
dot AND the label together) and reports aria-pressed=false.
```

#### The metric scale bar, RE-PARENTED into the legend body

```text
The metric scale bar, RE-PARENTED into the legend body. Leaflet drops a control into one of the
map's own corners, where a scale would sit apart from the key it belongs with and over the dots;
moving its container is the smallest change that puts it where a reader already looks. Constructing a
Leaflet control deliberately has one precedent here, map.js's layer control.
IT TAKES ITS OWN CLASS, and that is load-bearing rather than tidy: the legend's own pins count
`.legrow .dot` and assert #mapLegend is a child of #map, so a scale bar that borrowed either would
break a claim about the data-type key. Metric only (this is an Australian corpus) and capped at
120px so it cannot outgrow the legend it now sits in.
```

#### Explicit keyboard activation

```text
Explicit keyboard activation. A <button> already activates on Enter/Space in a browser, but the
default action is CANCELLED here so the browser cannot then synthesise its own click on top of this
handler (one keypress must be one flip, not two). It also makes the keyboard path directly drivable
in the headless jsdom harness, which does not synthesise clicks from key events.
```

#### ---- two-phase boot ...

```text
---- two-phase boot ------------------------------------------------------------------------------
HYDRATION_DONE settles once every phase-2 product (sci, ts_access) has landed AND its late-render work
has run; the on-demand products (a survey's curves, the manifest) have their own Promises. It is not
on any user-facing path (nothing awaits it to paint); it exists so a headless driver can say "now the app
is in the state a single-phase boot produces" without racing the continuations.
```

#### Late hydration must never leave a stale render standing

```text
Late hydration must never leave a stale render standing. Each gate re-runs EXACTLY the surfaces that read
its product, and nothing else:
  sci -> re-folds s.q/s.dim (applySciToStations), re-enables the completeness/dimensionality
              colour modes, then refresh() so the map/counts/cards reflect a completeness predicate
              that was inert until now.
  tf:<slug> -> the open station drawer, when it still shows a station of that survey (drawer.js wires
              this on the load it starts).
  manifest -> manifestLanded: the open drawer again (Files rows, format badges, download tiles),
              station OR survey, and the Download block's rows and zip-size estimates.
Re-rendering the open drawer is the deliberate simplest correct answer: it is one innerHTML rewrite of a
panel the user is already looking at, and rehydrateOpenDrawer preserves scroll position and the selected
tab so the only visible change is the section that was showing a loading state.
```

#### The on-demand manifest landed: repaint what read it

```text
The on-demand manifest landed: repaint what read it. loadManifest calls this when manifest.json
settles: the open drawer is re-rendered in place, and the Download block's rows and the selection
card's zip-size estimates are repainted, since updateSel last ran before the manifest arrived and would
otherwise leave them blank until the reader next changed the selection.
```

#### ---- the build check: offers a reload, never reloads ...

```text
---- the build check: offers a reload, never reloads ---------------------------------------------
Every product is served no-cache with an ETag, so a reload always fetches the current build; the
risk is a page that is never reloaded. A tab restored from the back-forward cache (pageshow with
event.persisted) shows the data of whatever build it was frozen with, and a tab left open for hours
keeps its boot data. So on such a pageshow, and on visibilitychange to visible when more than five
minutes (BUILD_CHECK_MS) have passed since the last check, the portal re-reads build.json (a few
hundred bytes, no-cache) and compares its build_id with the one it booted from (BUILDID). If they
differ the snackbar says "A newer data build is available" with a Reload action; an identical id, an
absent build.json or a boot that had no build id raise nothing. It never reloads by itself: a reader
may be mid-selection or mid-export, and a reload would throw that state away. The boot itself counts
as the first check, so a tab hidden and shown again within five minutes costs no request. The
comparison (buildMoved) and the snackbar (announceNewBuild) live in data.js, because a survey's curve
load makes the same check before it places rows.
```

#### ts_access.json settles the availability facet: until it lands nothing ...

```text
ts_access.json settles the availability facet: until it lands nothing on the page knows which
stations this deployment can hand off, so the Download rows and the Data available options are
repainted here (counts, sizes, the disabled state that was in-flight a moment ago) and
refresh() re-applies a level filter chosen while it was inert. It never rejects - absence is
the honest answer - so there is no failure branch to mirror sci's.
```

#### Hydration starts only AFTER phase 1 has its bytes: the phase-2 products ...

```text
Hydration starts only AFTER phase 1 has its bytes: the phase-2 products share one connection
with the catalogue the dots need, so issuing them earlier delays the exact first paint the
two-phase split exists to protect.
Nothing on the first-paint path awaits these gates, and no consumer can read them before
runInit attaches the UI below, so the later start is invisible everywhere but the network.
```

#### openStation WRITES this hash, so the browser delivers it straight back

```text
openStation WRITES this hash, so the browser delivers it straight back as a hashchange a tick later.
Re-opening a drawer that is already showing that station rebuilds its whole markup for no new
information, and the rebuild resets the active tab and the scroll offset under a reader who has just
moved off the default panel. The route is idempotent instead: it opens what is not open.
```

#### The entity page's button for this route is labelled "View all stations

```text
The entity page's button for this route is labelled "View all stations on the main map". Without
framing, the route would open a drawer over whatever view was showing with the map at its default
national extent: openSurvey rewrites the hash and renders but frames nothing, and the setView
above is on the station branch only. focusSurvey is the seam the drawer's own "View on map"
control uses, so the route delivers the same framing and the same survey dim. Called
AFTER openSurvey so the fit padding measures the drawer that is actually open.
Called directly, as filters.js does: focusSurvey is a top-level declaration in drawer.js,
which index.html loads before this file, so a typeof guard here could never be false and
would only turn a real regression into a silent no-op.
Idempotent for the same reason the station branch above is: openSurvey WRITES this hash, so the
browser hands it straight back. Re-running the route then re-renders the record and, worse, re-frames
the map, so opening a survey's record from the Surveys grid threw the reader onto the map view a tick
later. A drawer already showing this survey has nothing to route to.
```

## portal/src/map.js

#### Map + layers + markers

```text
Map + layers + markers. Data-dependent work (markers, footprints) is in buildMarkers()/
buildFootprints(), called by main after ST is built. No direct call into drawer/filters at
load time; the only cross-module reference is the marker click -> openStation (one-way).
default to a fixed Australia extent on load (was an arbitrary centre/zoom pair
that didn't reliably frame the continent on typical viewport sizes). Bounds: [[south,west],[north,east]]
chosen to cover the AU mainland + Tasmania with a small margin.
buildMarkers() must NOT re-fit to the tight station-marker extent once data loads: no station sits
north of ~-22.5 lat, so that fit drops the view SOUTH (centre ~-33.6) and clips northern Australia.
The home view is ALWAYS this fixed box (below), which frames the whole continent. The full corpus build
serves 15,265 stations over lat -43.44..-12.38, lon 113.67..166.18; all but the four Tasman Project
seafloor stations (out to 166.18 E) fall inside it. Defined ONCE
here as AU_HOME_BOUNDS and shared by the initial fit and buildMarkers()'s HOME_BOUNDS so the two frames
cannot drift apart.
```

#### The zoom floor, the pan box and one world

Without a floor, zooming out runs on to zoom 0, where the basemap repeats side by side across the map
and the archive shrinks to a thumbnail. Three settings stop that.

**The zoom floor.** The map is built with `minZoom: MAP_MIN_ZOOM` (3). That is the smallest zoom at
which `AU_HOME_BOUNDS` fits the map pane on the three viewports the portal is checked on, measured in
headless Chrome against the full corpus build with `map.getBoundsZoom(AU_HOME_BOUNDS)`:

| Viewport | Map pane | Fitted zoom |
| --- | --- | --- |
| 1280 x 800 desktop | 824 x 686 | 4 |
| 1024 x 768 desktop | 655 x 654 | 4 |
| 375 x 812 phone | 375 x 760 | 3 |

So a phone still opens on the whole continent, and no viewport can zoom out past it. Without the
floor, eight presses of zoom out take every one of the three panes to zoom 0.

**The pan box.** `maxBounds` is `MAP_MAX_BOX`, south 60, west 88.25, north 15.42, east 178.25, with
`maxBoundsViscosity: 1`, so a drag stops solid at its edge rather than leaving the data behind. The box
holds the served extent (lat -43.44 to -12.38, lon 113.67 to 166.18) with at least 10 degrees to spare
on every side: 12.07 east of the Tasman Project seafloor line, 25.42 west of the westernmost station.
It is centred on `AU_HOME_BOUNDS`, its longitudes at 133.25 plus and minus 45 and its latitudes
symmetric about the home frame's centre in Mercator. That symmetry is what keeps the fitted home view
where a map without a box puts it: when the box is wider than the pane Leaflet leaves the view alone,
and when it is narrower (zoom 3 on a desktop pane) Leaflet centres the box, which is the home centre.
A build that serves a station outside the box drops it (`buildMarkers` calls `map.setMaxBounds(null)`
when `boxHolds` fails), because a box that strands a station is worse than none.

**One world.** The floor is what stops the world repeating. At zoom 3 the world is 2048px wide, wider
than every measured pane (824, 655 and 375px), so two copies can never sit side by side. The basemap
layers are left to wrap: at the floor a desktop pane is wider than the pan box, Leaflet centres the box,
and the view reaches past 180 E (tile x 8 at zoom 3 on both desktop panes). A wrapping layer draws the
Pacific there; `noWrap` would leave that strip of real ocean as a blank grey band.

`tools/map_zoom_test.js` drives all three on the vendored Leaflet in jsdom, with `#map` given the three
measured pane sizes: the home frame fits at 4, 4 and 3, eight zoom-outs and a request for zoom 0 both
stop at 3, a view requested over Africa and a pan far west are held inside the box, the home view
with the box matches a map without one to the pixel on every pane at the fitted zoom and at the floor,
a build with a station at 20 N drops the box, the world at the floor is wider than each pane, and at
zoom 3 every tile the view covers on each pane, past 180 E included, is one the basemap layer draws. `tools/interaction_test.js` pins the exact option set the
map is built with on a fine pointer and on a coarse one.

#### A coarse pointer reaches a dot within TAP_TOLERANCE px of its edge

A station dot is 1.8px in radius at the national view, and in a simulation of 2,000 thumb taps on a
375 x 390 map at zoom 3, 95 percent had more than one station within 10px
(`AusMT_2026/mobile-audit/measurements.json`, `markers`). So on a coarse pointer
(`matchMedia("(pointer:coarse)")`, read once at load into `COARSE_POINTER`) the map is built on
`L.canvas({tolerance:8})`: Leaflet's canvas hit test then counts a tap as on a dot when it lands
within the dot's radius, plus half its stroke, plus 8px (`tapReach`), which is 10.05px at the national
views (a 1.8px dot with a 0.5px edge).

The dot's click handler on a coarse pointer is `onStationTap`. It projects every visible dot to
container pixels and asks `tapCandidates` which of them the tap reaches, nearest first and then in
catalogue order. The reach is measured from the finger: for a circle marker of radius 10px or less
Leaflet hands the click the dot's own centre as `containerPoint`, so `tapPoint` reads the point from
the DOM event (`map.mouseEventToContainerPoint(e.originalEvent)`) and falls back to `containerPoint`
only when the event carries no position. Measured from the hit dot's centre instead, a tap between
two dots farther apart than the reach would act on the one Leaflet hit without asking. One dot opens
that station, as a tap always did. More than one raises a small chooser (`#tapChooser`, a `role="dialog"` listing each station's id and survey as 44px buttons, with
a labelled close control): choosing an entry opens it, and the close control, Escape, a tap on the
map, a pan or a zoom dismiss it. The chooser is built with `createElement` and `textContent` and
sits in `#content` beside the map rather than inside Leaflet's container, so its taps never reach the
map. The bottom sheet stacks over `#content`, so on the phone layout the chooser keeps to the map the
sheet leaves clear (`sheetClearArea` in `sheet.js`, read from the sheet's own box): `tapChooserBox`
places it below the tap when it fits there, above the tap when it fits there, and otherwise against
the outer edge of the side with more room, 8px in from the clear map's edges, with an inline
`max-height` of the clear height less 16px; beside the tablet card the clear map starts right of the
card. Off the phone layout the chooser keeps the placement it always had. In the same pane at
375 x 812, with the sheet at half (its edge at 406), a tap 2px above the sheet edge raised the
chooser from 258 to 392 with its close control and both rows hit-testing to themselves; at peek
(edge 692) the same tap placed it from 544 to 678. At 765 x 1024 with the card at half, a tap at
x 600 placed it from 480 to 720 across, right of the card's 436. On a fine pointer the map takes no renderer option, so Leaflet builds its own, and a dot click
opens its station directly, exactly as before. `tools/map_dots_test.js` pins the reach and the
candidates on plain numbers (a tap 6px from an isolated dot reaches it alone; a tap between two dots
10px apart reaches both) and the chooser's placement inside a clear area; `tools/interaction_test.js` boots a window that answers the coarse query
and drives both cases through the bound handler and the chooser; a second window that also answers
the phone query holds the chooser above the sheet edge at half and at peek. In the desktop app's Chromium pane
emulating a 375 x 812 touch phone, on the five-station interaction fixture at zoom 3 with the real
Leaflet: a click between two dots 8.6px apart raised the chooser with both stations as 44px rows and
opened neither, and a click 6px beside an isolated dot opened that station. In headless Chrome
emulating a 375 x 812 touch phone (`pointer:coarse` true) on the same fixture with its 36-station
grid, at zoom 4 (reach 9.8px) with two stations 11px apart and one of them selected, a touch tap at
their midpoint in Select raised the chooser with both and changed nothing; measured from the hit
dot's centre, the same tap raised no chooser and took the selected one out of the selection.

**A tap in Select on the phone layout toggles.** Every dot has one click handler, `onMarkerClick`.
While the phone layout is active on the map view (`sheetActive()`) and the panel is in Select
(`sidebarMode==="select"`), it passes `toggleSelected` (`filters.js`) to `onStationTap` as the action,
so a tap adds its station to the selection or takes it out and the drawer stays shut; when the tap
reaches more than one dot the chooser lists them, each entry carrying `aria-pressed` for whether it
is selected, and the entry chosen is toggled. A selected entry also shows it: at 900px and narrower
`.tapchooser-item[aria-pressed="true"]` draws a 4px `--accent` bar on its left edge and a tick after
its id (`.tc-id::after`), so a sighted reader sees which way a choice goes. In that same headless
run the selected entry computed `rgb(40, 37, 114) 4px 0px 0px 0px inset` and a tick in the same
colour, and the unselected entry neither. A fine pointer at these widths reaches only the dot it
clicked (the reach takes no tolerance without a coarse pointer). In Browse, and at every width above
900px whatever the mode, the handler does what it did: `onStationTap` on a coarse pointer and
`openStation` otherwise. `toggleSelected` clears any drawn shape first, because `refresh()` re-derives
the selection from shapes, and adds a station only when it passes the filters and has a position.

A tap or a view selection draws no shape, so on the phone layout a selected dot carries the stroke a
drawn selection shape carries: the `--accent` token at weight 2 (`markSelection`, `SEL_MARK_W`). A dot
that leaves the selection takes back the `--dot-edge` stroke at its zoom's weight, and
`restyleForZoom` re-marks the selected dots after it restyles every dot. `paintPhoneSelection` passes
the selection on the phone layout and nothing above 900px, so a desktop window never marks a dot.
`interaction_test.js` drives the bound handler at the phone query and in the tablet band (a tap
toggles, a second tap untoggles, the stroke follows, the peek row's counts follow, Browse opens the
drawer, above 900px Select opens the drawer), a coarse window drives the chooser in Select and in
Browse and hands it Leaflet's own event shape (the hit dot's centre as `containerPoint`, the finger 5px
from it in `originalEvent`, a second dot 11px away) to hold that the chooser opens and nothing is
toggled, and the desktop leg holds that a click in Select still opens the drawer.
`test_phone_chrome.py` pins the chooser's selected mark to the 900px query.

#### THE ATTRIBUTION CONTROL IS MOUNTED BELOW, not here

```text
THE ATTRIBUTION CONTROL IS MOUNTED BELOW, not here. Leaflet's default control is the one that
carries the flag and the word "Leaflet", which is a courtesy to a library rather than a licence
term and is what came off the map, so the map is created without one and
src/mapattrib.js mounts a control with prefix:false in its place, collapsed behind a small (i).
The CREDIT itself stays on the map: it is a licence obligation, and only the layer that is
actually drawing knows which provider to name.
```

#### The basemap is config-driven

```text
The basemap is config-driven. provider "pmtiles" serves OUR OWN files through the vendored
protomaps-leaflet renderer, ending the portal's last runtime third party: the world file
carries the low zooms, from the zoom 3 floor up, and the region file
carries full detail for Australia and its surrounds; the z7 crossover is where the region
bbox has data the world file lacks. "carto" is the hosted fallback while the files roll out
(or if the renderer failed to load); CARTO watermarks un-keyed raster requests, so the
deployment's key (config, public by nature) rides the tile URL when set.
EACH BRANCH STATES ITS OWN CREDIT, and the control prints whichever layer is on the map. This is
what a single fixed line of prose elsewhere on the page could not do: a deployment running on the
fallback serves CARTO tiles, and a fixed line would credit Protomaps for them. Both are rendered from
OpenStreetMap data, so both name OSM; the second name is the provider that built the tiles.
The links open the way every outbound anchor on this site opens.
```

#### A token's value, for what is drawn outside CSS

```text
A token's value, for what is drawn outside CSS: Leaflet strokes the station dots on a canvas and
leaflet.draw styles a shape from options, so neither can read a var(). They read the token with
getComputedStyle when they are built. A headless harness with no stylesheet reads every token empty, which is why the read is guarded.
```

#### The two pmtiles layers state the SAME credit and Leaflet prints it once

```text
The two pmtiles layers state the SAME credit and Leaflet prints it once: they are one basemap split at
the z7 crossover. The protomaps renderer paints a named flavour, and both layers take "light", the
flavour the house style sits on; they are mounted once and never remounted. The CARTO fallback is a
raster and keeps its light tiles. Pinned by tests/test_map_colours.py and driven by
tools/map_colours_test.js.
```

#### Mounted after the basemap so the control collects the layer already on ...

```text
Mounted after the basemap so the control collects the layer already on the map, which is the
order Leaflet's own default control is created in. Reached through window, the way every shared
module on this site is (src/doi_harvest.js sets the precedent): the headless harnesses build a
context where window is an object of their own rather than the global, and a bare identifier
would resolve in the browser and nowhere else.
```

#### SITE LOCATIONS ONLY, at every zoom

```text
SITE LOCATIONS ONLY, at every zoom. The per-survey badge bubbles that
replaced proximity clustering are removed with it - no badge, no leader tail, no decoration pane, no
zoom threshold. A compact survey now overlaps into a tight group of dots at national zoom and the
click-to-open-survey affordance the badge carried is gone. The
drawer's own survey route (#/survey/<slug>) and a dot click are what remain.
ONE dot container. Two containers - a never-clustered plain layer for AusLAMP members and a
markerClusterGroup for everything else - are only needed while clustering has to be withheld from the
national LP grid. Nothing collapses, so every station dot on the map is on the map the same way.
```

#### AusLAMP membership is COLLECTION membership, not a data type - a ...

```text
AusLAMP membership is COLLECTION membership, not a data type - a station is AusLAMP iff its
survey slug is a member of the collection with id `auslamp` in collections.json. AUSLAMP_SET (a Set of
member SLUGS) is built once at boot from COLL/SMETA (buildAuslampSet, main.js); the pure predicate here
takes it explicitly so it stays Leaflet-free and unit-testable (jsdom can't load Leaflet).
NO MAP PATH READS IT now the map is dots-only: its one consumer was the badge rule's
never-collapse privilege, and nothing collapses now. Kept (with AUSLAMP_SET and buildAuslampSet) because
it is collection membership rather than map furniture; retiring the three is a separate decision,
and the boot resolution of labels to slugs is pinned on its own.
```

#### Coordinate access: a station whose custodian WITHHELD its coordinates ...

```text
Coordinate access: a station whose custodian WITHHELD its coordinates carries null lat/lon in the
served catalogue - the engine masks the VALUE (there is no separate policy field; withheld => null,
generalised => a 0.1° cell rendered verbatim). hasPosition is the ONE pure predicate every map path
uses to skip a position-less station: no marker, no footprint vertex, no fitBounds point, no spatial
selection. It stays in ST (counted, findable by name); it simply is not ON the map. PURE + Leaflet-free
so jsdom drives it directly (same idiom as isAuslampSurvey).
```

#### Paint the currently-visible stations into the ONE dot container

```text
Paint the currently-visible stations into the ONE dot container. Called by refresh() (a filter changed).
`visible` (filters.js) is already the filtered set; only POSITIONED stations reach the layer, because a
coordinate-withheld station has no marker and no place on the map. Every one of them is a dot: the
set depends on neither zoom nor the sidebar mode, so nothing else has to trigger a re-route.
Returns what this pass painted. The app ignores the value; the jsdom driver calls the pass directly and
reads it, because under a stubbed Leaflet the layer contents are unreadable Proxies.
```

#### The shape colour is the --accent token

```text
The shape colour is the --accent token, Royal Blue on the light basemap. The guided tour draws its demo rectangle in the same style, so a
demonstrated selection looks like a hand-drawn one.
```

#### Explicit aria-labels on the draw + zoom toolbar anchors, set AFTER the ...

```text
Explicit aria-labels on the draw + zoom toolbar anchors, set AFTER the controls
are on the map (their DOM exists by then). leaflet.draw already writes the title from L.drawLocal above;
the aria-label makes the accessible name unambiguous for AT. No-op where the anchors aren't rendered
(e.g. the jsdom/smoke harness, which stubs Leaflet) - querySelectorAll simply returns nothing.
```

#### Discoverability: the SELECTION panel gained "Draw rectangle"/"Draw ...

```text
Discoverability: the SELECTION panel gained "Draw rectangle"/"Draw polygon"
buttons that ARM the SAME leaflet.draw handlers the map's top-left toolbar icons arm - the panel used
to point users to a tool at the opposite corner. We REUSE the control's own mode handlers
(drawControl._toolbars.draw._modes[mode].handler - the exact object each toolbar icon enables), never
a second draw invocation. Panel button, toolbar icon and armedDrawMode mirror ONE state: enabling a
handler fires DRAWSTART (whatever the source) and disabling/completing/cancelling fires DRAWSTOP, so
the armed reflection below stays true no matter which surface armed it.
```

#### Arm a mode FROM THE PANEL by enabling the control's own handler - ...

```text
Arm a mode FROM THE PANEL by enabling the control's own handler - identical to clicking the toolbar
icon (leaflet.draw binds each icon to _modes[type].handler.enable). Setting armedDrawMode here gives
immediate feedback and covers the L-stubbed harness, where the real DRAWSTART event never fires;
production reconciles via the listeners below.
```

#### All LPMT renders TYPE_COL.LPMT whatever its AusLAMP membership

```text
All LPMT renders TYPE_COL.LPMT (the long-period blue) in type mode regardless of AusLAMP
membership, and every colour mode
is membership-blind. Since the map is dots-only, NO map surface carries the AusLAMP/legacy
distinction at all: it was last held by the clustering split, which the badge rule inherited and
which is now gone.
The colour-by control is retired; markers carry the data-type colour, a
phase-1 fact (the legend is the surviving colour surface). qColor lives on for the drawer's
completeness dot.
```

#### ---- the survey FOCUS DIM ...

```text
---- the survey FOCUS DIM --------------------------------------------------------
"View on map" with a survey open frames that survey while the rest of the catalogue STAYS ON THE MAP,
dimmed. The rejected alternative (what shipped before) filtered every other survey out of the layers, so
the reader lost the national context that makes a survey's position meaningful, and the map stayed
filtered after the drawer shut. This is OPACITY ONLY: no layer is added, removed, cleared or rebuilt, so
there is nothing to reload when the focus lifts - clearSurveyDim just puts the opacities back.
The focused survey, or null when nothing is focused. Read by applySurveyDim on every re-application.
```

#### Apply the current focus to every marker

```text
Apply the current focus to every marker. Markers are canvas circleMarkers (preferCanvas), so setStyle
carries their opacity; it passes ONLY the opacity keys, so it composes with recolor()/restyleForZoom()
(colour and radius) instead of fighting them. Every map object is a station dot now, so this one loop is
the whole dim: the per-survey panes existed because a badge was a divIcon setStyle could not reach.
```

#### Zoom-scaled marker geometry

```text
Zoom-scaled marker geometry. PURE step functions (unit-tested, monotone non-decreasing in z),
the SINGLE source for both the initial draw (buildMarkers) and the zoomend restyle below - markers read
too large at national zoom but right when zoomed in, so they grow with zoom. Values are the starting
points; the final table is recorded in the design doc.
Every radius tier shifted ONE STEP SMALLER - each tier takes the next-smaller
tier's old value (z5 4.5->3.5, z6 5->4.5, z>=7 6->5) and the smallest tier drops by the bottom step
(z<=4 3.5->2.5, the 1.0 gap that separated it from the z5 tier). Still monotone non-decreasing in z.
weightForZoom left as-is: a 1.0 stroke does not overwhelm a 2.5 fill.
Change 6: CONTINUOUS dot radii, replacing the four-step ladder (2.5 / 3.5 / 4.5 / 5). A step ladder
jumps: a zoom notch changed every dot's size by a visible 1px in one frame. A linear ramp in zoom is
continuous across the range and monotone non-decreasing (the pinned property).
UNIFORM SITE DOT SIZE: "the same size as the icons set for the AusLAMP sites". The
per-type base split change 6 introduced (LP 2.0 / everything else 3.0) is REMOVED, because it cost the map
a second visual variable encoding the same fact as colour. Data type is carried by COLOUR; size carries
ZOOM. One variable, one meaning. The surviving base is the LP one, so BB/AMT/GDS come DOWN to the AusLAMP
texture size rather than the fabric coming up.
FLOOR and CEILING are both load-bearing and mean different things. The floor stops a dot going sub-pixel
at far-out zooms, where an invisible dot reads as "no coverage here" - a false claim about the corpus.
The ceiling stops close zooms growing discs that overlap into one blob and hide the site spacing, which
at site zoom IS the information. Between them the ramp is 0.5px per zoom level.
```

#### The dot edge at the national views

At zoom 3 and 4 every dot keeps a 0.5px edge (`DOT_W_Z4`) in the `--dot-edge` colour, over the
unchanged per-type fill. Without an edge, overlapping dots of the same type paint one continuous fill,
and the dense surveys and grids read as coloured shapes rather than sites: at zoom 4, 93 percent of
the 15,265 served stations have a neighbour closer than a dot's 3.6px diameter. The edge each later dot
draws over the earlier ones is what keeps them apart.

0.5px is the thinnest of the weights tried (0.5, 0.6 and 0.8), and with 0.6 it separates about twice
as many sites as no edge does. Measured in
headless Chrome against the full corpus build on a 120 x 90 CSS pixel window at zoom 4 between the
Gawler and Curnamona grids (4,705 stations), counting the separate fill regions of each type colour in a
4x capture:

| Edge weight | Regions at device pixel ratio 1 | Regions at device pixel ratio 2 |
| --- | --- | --- |
| none | 282 | 293 |
| 0.5 | 569 | 612 |
| 0.6 | 542 | 627 |
| 0.8 | 473 | 492 |
| 1.0 | 467 | 486 |

Past 0.6 the edge starts to eat the fill, and dense lines darken into the edge colour. `DOT_R_Z4` stays
1.8px: the AusLAMP grid pitch (nearest neighbour across the collection's 1,354 stations) is a median
5.48px at zoom 4 (10th percentile 4.47px), so a 1.8px dot with its edge (4.1px across) leaves a median
gap of 1.38px, which a 2.0px dot would shrink to under 1px and close at the 10th percentile. At zoom 3
the pitch is 2.74px and the grid dots overlap; the edge is what still marks each one.

The cost is one stroke per dot on the zoom restyle. Timing `restyleForZoom()` plus the canvas renderer's
synchronous redraw of all 15,265 dots at zoom 4, on a 1280 x 800 pane at device pixel ratio 2, median
of 5 runs, three page loads each: with no edge 14.0, 15.4 and 15.1 ms; with the 0.5px edge 17.6, 18.9
and 21.9 ms. The tap reach (`tapReach`) counts half the edge, so a coarse pointer reaches a national
view dot from 10.05px. `tools/map_dots_test.js` pins the weight at zoom 3 and 4, the unchanged radius
and that reach.

#### PURE, and a function of ZOOM ALONE

```text
PURE, and a function of ZOOM ALONE. A caller that still passes a data type is harmless: the argument is
not read, so a call site missed in the removal cannot quietly resurrect the per-type split. That
inertness is itself pinned (tools/map_dots_test.js) rather than left as an accident of JS arity.
```

#### The home frame buildMarkers fits to, remembered module-level so the ...

```text
The home frame buildMarkers fits to, remembered module-level so the setView("map") 60ms
corrector can re-fit to it (null until data is in). This is the FIXED Australia frame
(AU_HOME_BOUNDS), NOT the tight station extent - see buildMarkers. _fitWasDegenerate records whether that
primary fit landed at a degenerate container size (see buildMarkers).
```

#### A marker click OPENS that station and must never ALSO read as a ...

```text
A marker click OPENS that station and must never ALSO read as a
background click that closes the drawer. L.Path defaults bubblingMouseEvents to TRUE, so without this
a marker click would fire the marker handler and then bubble to the map's click handler below - the
drawer would open and immediately close. DOM-target discrimination cannot do this job here: the map is
preferCanvas, so every marker and the background share ONE canvas element as e.target. Leaflet's own
layer hit-testing is the discriminator, and this flag is how it is expressed.
```

#### Home frame once data is in: re-fit to the FIXED Australia box ...

```text
Home frame once data is in: re-fit to the FIXED Australia box
(AU_HOME_BOUNDS), NOT the tight positioned-station extent. The tight extent dropped the view south and
clipped northern Australia; every station falls inside AU_HOME_BOUNDS, so this frames the continent AND
shows every dot. Guarded on there being at least one positioned station so an all-withheld catalogue
simply keeps the map-create fit (identical box) rather than re-running the size/timing repair for nothing.
```

#### Reclaim the true container size BEFORE fitting: on first load the map's ...

```text
Reclaim the true container size BEFORE fitting: on first load the map's cached size can be stale/0x0
(its container was unlaid-out at map-create), which makes fitBounds compute against a degenerate box
and land at zoom 0 / the wrong centre. invalidateSize repairs the cached size first; the fit is the
PRIMARY attempt (the 60ms timer is only the corrector). We record whether the size was still degenerate
at fit time so the corrector runs exactly when it is needed.
```

#### One-shot corrector, called from the setView("map") 60ms timer AFTER ...

```text
One-shot corrector, called from the setView("map") 60ms timer AFTER invalidateSize has
repaired the container size. Re-fits HOME_BOUNDS when the gate allows (user hasn't taken control and the
primary fit was degenerate), then clears the flag so it runs at most once - a later return to the map, or
a programmatic collection fit, is never clobbered.
```

#### The ACTUAL off-centre-on-load fix

```text
The ACTUAL off-centre-on-load fix. The one-shot corrector above only re-fits when the primary fit was
DEGENERATE (0x0). But on a real page load the flex layout has not settled at fit time, so the container
size is NONZERO-BUT-WRONG: the fit lands off-centre yet the degenerate gate never trips, and the bad fit
STICKS. (Dispatching a window 'resize' - which triggers the app's unconditional invalidateSize + re-layout
 -  snaps it to correct framing every time; this is that same correction, done once, automatically.) This
deferred re-fit re-claims the true size and re-fits HOME_BOUNDS UNCONDITIONALLY - it is NOT gated on the
degenerate flag (that gate is the bug). It is gated ONLY on the user not having taken control, so it never
fights a deliberate pan/zoom. Because HOME_BOUNDS is remembered, the re-fit is idempotent when the fit was
already correct and corrective when it was wrong.
```

#### Schedule the deferred re-fit AFTER layout settles

```text
Schedule the deferred re-fit AFTER layout settles. Double requestAnimationFrame: a single rAF can still
run before the browser has performed the final layout+paint, so we wait one more frame - by the second
frame the container is at its settled flex size and the re-fit measures the RIGHT box. Falls back to a
small timeout where rAF is absent (e.g. a non-visual headless host).
```

#### Mark that the USER has taken control of the map, so the corrector never ...

```text
Mark that the USER has taken control of the map, so the corrector never fights a deliberate pan/zoom.
Gated on genuine user gestures ONLY: Leaflet's dragstart is user-initiated (a programmatic setView/
fitBounds does NOT fire it), and the container wheel/touch listeners catch scroll- and pinch-zoom.
movestart is deliberately NOT used - it also fires on the app's own programmatic moves.
```

#### A click on the MAP BACKGROUND closes an open drawer (survey OR station)

```text
A click on the MAP BACKGROUND closes an open drawer (survey OR station).
Leaflet only routes a click here when its hit-testing found no interactive layer under the pointer:
station markers set bubblingMouseEvents:false (buildMarkers) and a drawn shape is an L.Path target that
consumes its own click, so "reached this handler" IS "landed on the background". PURE decision split
out as _bgClickShouldClose so the jsdom driver can pin the RULE; note that the pointer/capture semantics
themselves are Leaflet's and are only exercised in a real browser.
An ARMED DRAW is excluded: mid-rectangle the click is placing a corner, not dismissing a panel.
```

#### Leaflet renders an attribution as HTML, and the source half of this ...

```text
Leaflet renders an attribution as HTML, and the source half of this line is FILE CONTENT (a fetched
layers/*.geojson), so both halves are escaped. The guard is here while the path is DORMANT (the layer
control below is not mounted, so the fetch never runs) precisely so re-enabling the control cannot
re-open the sink by omission: a later change must not have to rediscover this.
The guard on the control existing stays: a document that failed to load src/mapattrib.js draws a
map with no control at all, and a layer added there must toast rather than throw.
```

#### The selection-feedback toast copy

```text
The selection-feedback toast copy. PURE (unit-tested) so the exact string -
proper singular/plural, the word "stations" (never "sites"), and the shape word - is pinned. Any
layerType other than "rectangle" reads as "polygon" (the only two draw modes enabled above).
```

#### One active selection shape: a new box replaces the previous one rather ...

```text
One active selection shape: a new box replaces the previous one rather than stacking. refresh()
recomputes `selected` from the new shape, THEN we toast the fresh count and surface the exports by
auto-switching the rail to Select & download. Named (not inline) so the jsdom driver can invoke it.
```

## portal/src/mapattrib.js

#### The map's attribution, collapsed to one glyph in the top-right corner

```text
The map's attribution, collapsed to one glyph in the top-right corner, which leaves the bottom-right
to the AuScope and NCRIS lock-up and its clear space. Shared by every map this site draws: the
SPA's, and add-survey's picker, station preview and confirmation maps, so the corner a reader looks
in for the credit is the same on all four.

THE CREDIT IS A LICENCE TERM, not a courtesy. The basemap is OpenStreetMap data under ODbL and
each tile provider asks for credit of its own, so what leaves the corner is the LINE and the
Leaflet flag and word beside it, which are the courtesy. The control stays, with prefix:false.

IT READS THE LAYERS, and that is why the credit is here rather than in a fixed line elsewhere on
the page: map.js keeps a fallback to a different tile provider, and only the layer that is
actually on the map knows which one is drawing. Leaflet's own control collects each layer's
declared attribution, so the text is always what the reader is looking at.

THE TOGGLE GOES IN A WRAPPER AROUND THE CONTROL, never inside it. Leaflet rewrites the
attribution container's innerHTML on every attribution update, which is every time a layer is
added or removed, so anything placed inside it is discarded the next time a layer changes.

No dependency and no asset: the glyph is a text node and the rules live in the document that
mounts this.
```

#### Decorate a mounted control's container

```text
Decorate a mounted control's container. `el` is Leaflet's own container; the wrapper this
returns is what the page's rules style. Returns null when there is nothing real to decorate:
the headless harnesses stub Leaflet, and a stub's container is not a node.
```

#### THREE WAYS IN and the same three ways out, so the control can never be ...

```text
THREE WAYS IN and the same three ways out, so the control can never be left open with no way
to close it and never left closed with no way to open it without a pointer.

A CLICK TOGGLES FROM THE STATE THE POINTER FOUND, not from the state at the moment of the
click, and that distinction is the whole of this code rather than a nicety. A mouse click on
a hovered control arrives AFTER the hover and the focus have already opened it, so a plain
toggle read "open" and closed it; measured in Chrome, clicking the glyph collapsed a control
the pointer had just expanded. A tap has the opposite problem: there is no hover, focus lands
on the button as part of the tap, and a plain toggle then closed what the tap had opened, so
a tap did nothing at all. Reading the state from pointerdown, which precedes both, gets a
pointer and a tap right; a keyboard activation fires no pointerdown, so it falls back to the
current state, which is the state a reader who tabbed in is looking at.
```

#### Mount the control on `map` and collapse it

```text
Mount the control on `map` and collapse it. No credit is passed in: each tile layer declares
its own and the control collects them, which is what keeps the text honest about the provider.
The caller creates the map with attributionControl:false, because the control Leaflet mounts by
default is the one carrying the flag and the word.
```

## portal/src/page-fetch.js

#### The survey page's driver for "Build a download script"

```text
A generated survey page (engine/extract/_pages.py survey_page) carries one anchor per raw-family
level card, `a.lvlact-fetch[data-fetch][data-level]`, the SPA's #wgetModal markup once, and three
external scripts at the end of the body: fetchcmd.js, fetchdialog.js and this file. The pages are
served under a CSP whose script-src is 'self' alone, so nothing is inline. On click the driver
prevents the navigation, fetches the page's hand-off document (data-fetch, the same document for
every card on the page), keeps the rows of the clicked level (data-level), composes the three
commands with the shared composers and opens the shared dialog. A whole packed-raw survey is
always over the SPA's direct hand-off gate, so the terminal command is the page's only offer: no
browser hand-off, no metadata pack.

The anchor's href is the SPA deep link, #/survey/<slug>?fetch=<level>, which main.js answers with
the same dialog. That is where a reader without script lands, and where the driver sends a reader
whose fetch fails (a network error, or a 404 for a document the build did not write). The
navigation goes through pageFetchFallback, a window-level name, because jsdom implements no
navigation and the page test replaces it to observe the hand-off. The card also links the document
itself as "Pointers file (JSON)", the no-script way to the urls.
```

## portal/src/surveys-hub.js

#### The surveys hub's search, filter and sort

```text
The /surveys hub (engine/extract/_pages.py surveys_index_page) renders its controls as one hidden
GET form, #idxctl, on its own path: a search box (q) and selects for data type, organisation,
region, licence and sort, whose option lists are drawn from the rows themselves, so the page can
offer nothing the catalogue does not carry. Every card carries its facts as data attributes (slug,
title, org, region, stations, y0, y1, types, lic, doi), and the page loads this file at the end of
its body under the same strict CSP as the survey pages, script-src 'self' alone, so nothing is
inline. Without script the page is the whole list in title order and the form never shows.

The driver reveals the form, reads the URL query into the controls (a value no option offers reads
as any), and on every input, change or submit keeps the cards whose title, organisation, region or
slug carry every search word and whose facts match each set select, sorts them (title; most
stations; newest or oldest by the stated years, a survey with no year last; organisation), hides
the rest, moves the kept cards to the front of the list, and writes the shown count into
#idxShown. The view is written back to the URL with history.replaceState, only the values that
differ from the page's defaults, so a bare /surveys stays canonical and a shared or reloaded URL
opens as it was left. Submit is answered in the page; a submit that reaches the server is a plain
reload. Clear (#idxReset, a link to /surveys hidden until something is set) empties the controls
in the page. There is no button anywhere: the hierarchy is catalogue, survey, data, and the only
way off the hub is a card's title.

The engine's page test pins the ids, names, options and attributes this file reads, and
tests/surveys_hub.test.js drives the driver in jsdom against a fixture that mirrors them.
```

## portal/src/plots.js

#### Pure SVG transfer-function plotters (no data/DOM dependency): ρ, φ ...

```text
Pure SVG transfer-function plotters (no data/DOM dependency): ρ, φ, phase tensor, induction arrows.
Each plotter takes a TF entry `t` (one per station, from its survey's curve file). Columns are POSITIONAL - see
the legend in data.js / docs developer/data-files.md (TF_COLUMNS):
  t[T.periods] periods · t[T.rho_xy] ρ_xy · t[T.rho_yx] ρ_yx · t[T.phs_xy] φ_xy · t[T.phs_yx_adj] φ_yx(+180°) · t[T.tip_mag] |T| ·
  t[T.pt_min] pt_min · t[T.pt_max] pt_max · t[T.pt_az] pt_az · t[T.pt_beta] pt_β ·
  t[T.rho_xy_err]/t[T.rho_yx_err] ρ errors · t[T.phs_xy_err]/t[T.phs_yx_err] φ errors (°) ·
  t[T.tzx_re]/t[T.tzx_im] Tx (Hz/Hx) · t[T.tzy_re]/t[T.tzy_im] Ty (Hz/Hy)
Source-data frame: x = north, y = east (so Tx couples Hz to the north field, Ty to the east field).
The SVG builders are viewBox-responsive. svgOpen emits the DESIGN size
as width/height AND the same design coordinates as the viewBox, so ONE plotter serves both surfaces: the
drawer renders it at 1:1 and the expand modal CSS-stretches the identical markup to fill its capped
content column. No geometry is recomputed and every pinned <line/rect/path> signature is untouched. The
former `_k` display-scale argument (a fixed 2x pixel blow-up in the modal, which grew with the monitor
rather than with the layout) is gone: modal sizing is CSS now. Series markers are shape-differentiated
(xy = circle, yx = square) so the copper/teal pair is not colour-only. The curve COLOURS are frozen.
```

#### Open an <svg> whose viewBox carries the design coordinates and whose ...

```text
Open an <svg> whose viewBox carries the design coordinates and whose width/height carry that
SAME design size (the viewBox is purely additive, so every pinned coordinate signature still matches).
Consumers do the resizing in CSS: the drawer leaves it at 1:1, the expand modal stretches it to
width:100% of a capped column, and the viewBox keeps the render crisp at whatever size it lands on.
```

#### Vertical error bars

```text
Vertical error bars. For each period draw a whisker between y(lo(v,e)) and y(hi(v,e)),
only where BOTH the value and its error are present. `lo`/`hi` let the caller clip the low end
(rho lives in the log domain and cannot go <=0, so it clips at a small positive floor). No bar is
emitted for absent errors, so a survey without errors renders exactly as before.
```

#### Phase error bars in DEGREES (symmetric ± the propagated error)

```text
Phase error bars in DEGREES (symmetric ± the propagated error). The yx error rides its
+180°-adjusted value (the error is orientation-independent). Bars only where the error is present.
```

#### Induction-arrow panel - REPLACES the |T|-magnitude plot, rendered below ...

```text
Induction-arrow panel - REPLACES the |T|-magnitude plot, rendered below the phase tensor.
One vector arrow pair per thinned period, from a baseline on the log-period axis:
  REAL (Parkinson convention): (east, north) = (-tzy_re, -tzx_re), solid copper - real arrows point
    TOWARD conductors.
  IMAGINARY (unreversed):      (east, north) = ( tzy_im,  tzx_im), lighter.
Screen mapping is the standard map view: east -> +x (right), north -> +y (UP, i.e. screen -y). A
|T| = 0.5 reference arrow is drawn in the corner at the SAME scale. Absent/masked tippers (all four
components null) render the "no tipper" state - the panel simply does not appear (as the old |T|
plot did when tip_mag was absent). The x=north / y=east source frame is documented in data-files.md.
```

#### Plot kind registry

```text
Plot kind registry. Each kind has a heading, an always-visible subline (the convention /
axis-key text that must survive VISIBLY, not hover-only, for the arrows), and an svg builder that
takes only the TF row. plotBlock renders the always-shown in-drawer form (all four panels); plotCollapsible
renders the collapsed-by-default <details> form (phase tensor + induction arrows) with the heading +
subline living in the ALWAYS-VISIBLE <summary> so the convention never hides behind a closed panel.
```

#### ONE expand control for the WHOLE response section

```text
ONE expand control for the WHOLE response section. Every plot block used to
carry its own ⤢ button and all four opened the SAME full-station modal, so the drawer showed four controls
for one action. The per-plot buttons are gone; the drawer puts this single control on the "Response
functions" section heading row instead (same affordance style, section-level label). It is a real
<button>, so it is tab-reachable and Enter/Space activate it, and the delegated [data-act="expand"]
handler in drawer.js is unchanged.
```

#### Collapsed <details> block: the heading + subline sit in the summary ...

```text
Collapsed <details> block: the heading + subline sit in the summary (always visible); the svg + axis unit
are the collapsible body. Empty svg -> "". Retained as the reversible collapsed form; unused since the
pt and arrows are always shown.
```

#### The expand affordance opens ONE full-station RESPONSE modal, not a ...

```text
The expand affordance opens ONE full-station RESPONSE modal, not a single-plot
popup. It carries a station-identity header (built by the drawer, which owns the honest coordCellHtml /
orgNameLink) plus ALL response panels: apparent resistivity, phase, phase tensor, and the induction
arrows ONLY when the station carries tipper (arrowSvg returns "" otherwise, so that panel is simply
absent, exactly as in the drawer). The overlay is appended to <body>, scrolls, and
closes on Esc, click-out, or the close button, with focus returned to the opener. The drawer's own Esc
handler yields while the modal is open (it checks for #plotmodal) so Esc closes the modal, not the
drawer. All data is already client-side (the stashed TF row); no fetches.

SIZING. A fixed STATION_MODAL_SCALE pixel blow-up sizes the modal to the MONITOR rather than to the
layout, so there is no such constant.
The panels are emitted at design size and stretched by CSS to FILL a CAPPED content column
(.plotmodal-capw in index.html: max-width min(92vw,760px), centred, with the overlay's viewport margin;
.plotmodal-svg svg{width:100%;min-width:372px}). So the modal is comfortably larger than the drawer
plots (~1.95x at the cap) but never wall-sized, the svg never renders NARROWER than the drawer's 372px
design width (axis/label text can never end up smaller than in the drawer), and the height keeps the
box's existing internal scroll.
```

#### One modal panel: title + optional convention subline + svg + axis unit

```text
One modal panel: title + optional convention subline + svg + axis unit. An empty svg
(arrowSvg for a non-tipper station, or any uncollected panel) yields "" so the panel is ABSENT, no empty
box, mirroring plotBlock's guard. No expand button here (the modal IS the expansion).
```

## portal/src/security.js

#### HTML-escaping helpers

```text
HTML-escaping helpers. ALL survey/station metadata is escaped through these before it
reaches innerHTML. esc -> text nodes; escAttr -> quoted attribute values; escUrl -> hrefs.
```

#### The "/" branch is a SAME-ORIGIN path and nothing else

```text
The "/" branch is a SAME-ORIGIN path and nothing else. A second slash starts an off-site authority
(//host), and a backslash is folded to a slash while an http(s) URL is parsed, so /\host reaches the
same authority; both collapse to "#" like every other off-allowlist form. Third-party field values
arrive here raw (a related identifier of type URL), so this branch is an allowlist, not a shorthand.
```

## portal/src/sheet.js

The phone layout's bottom sheet. It is loaded before `drawer.js`, as a file under `script-src 'self'`
(no inline script and no handler in the markup), and every change it makes to the page is gated on one
query, `matchMedia("(max-width:900px)")` (`sheetPhone()`). Above 900px no function here moves an
element, sets an attribute or calls the map, so the desktop page is the one it was; the one call it
makes there is to return a zoom control it moved in the card band to the top-left corner.

#### The host and the snaps

The sheet is `#sheet` in `index.html` (see the phone layout under `index.html`). Its state is two
attributes: `data-snap` (`peek`, `half` or `full`, read by the stylesheet) and `data-host` (`filters`
or `drawer`). `sheetSnap(name)` sets the height and keeps the handle's `aria-expanded` (false only at
peek) and its label ("Panel at half height. ...") in step. The handle's tap cycles half, full, peek,
half; a pointer drag on it moves the sheet by an inline `translateY` with the transition off (on the
tablet card, `sheetCard()`, it sets the card's inline height instead, since the card's bottom stays put),
and on release drops the inline value and snaps to whichever of the three heights is nearest the visible
height (`sheetNearestSnap`). `sheetSnapHeights()` reads the full height from the phone sheet's own box,
which is always its full height; the card's box is only as tall as its current snap, so for the card the
full height is the screen less the header's bottom edge and the two 16px gaps. At 800 x 1024 a drag of
200px up from half measured the card's top at 296 and its bottom still at 1008.
A pointer that moves no more than 6px is a tap. The click a drag ends with is swallowed, so a drag is
never also read as a tap, and the handle stays a button that a keyboard cycles with Enter or Space.

#### The drawer hand-off

`drawer.js` calls `sheetHostDrawer()` as `openStation` and `openSurvey` open a subject (not on a
hydration re-render), before focus moves into the drawer, and `sheetReleaseDrawer()` from `closeDrawer`.
On the map view of the phone layout the first moves `#drawer` into the sheet, records the filters'
height and sets the sheet to half with the drawer as host, so the station's header and Download EDI
show; a second subject opened over the first keeps the recorded height. The second gives the sheet
back to the filters at that height. The Back control (`#sheetBack`) closes the drawer through
`closeDrawer`, and so do the drawer's own close control and Escape (the drawer's existing keydown
handler), so every way out restores the filters the same way. Off the map view, or above 900px, the
drawer goes back to where `index.html` declares it, in `.content`.

After a station opens in the sheet, `sheetRecentre` pans the map (`map.panBy`, unanimated under
reduced motion) so the station sits at the centre of the part of the map the sheet leaves clear:
above the sheet on a phone, right of the 420px card from 761px (`sheetFreeArea`). A station with no
position is not panned. `sheetClearArea` gives the same area in the content box's pixels for the
tap chooser in `map.js`, taking the visible height from the sheet's own box once the page has laid
it out and from the current snap height before then.

#### Width changes

`sheetSync()` brings the page into line with the current width and runs at boot (`main.js runInit`)
and on every change of the query: on the phone layout it opens a rail the reader collapsed on a
desktop (without storing the choice, and closes it again above 900px) and hosts an open drawer; above
900px it returns the drawer and the host. Both ends call `placeCounts()` in `main.js`. It also runs on
every change of the card query, `matchMedia("(min-width:761px)")` (`sheetCard()`), and places the map's
zoom control (`sheetPlaceZoom`): top right in the card band, top left everywhere else, calling Leaflet
only when the position changes and relabelling the rebuilt buttons (`labelToolbar` in `map.js`).
Last, it calls `paintPhoneSelection()` in `filters.js`, so crossing 900px with a selection marks its
dots, fills the selection list and counts the view on the way in, and takes the marks away and empties
the list on the way out (see the phone selection, under `filters.js`).

#### No script

Without this file the sheet stays at its markup default, half with the filters as host, and the
stylesheet makes the panel scroll inside it; a station still opens in the drawer where the page
declares it. The interaction driver boots the page without `sheet.js` to hold that.

## portal/src/state.js

#### ---- two-phase boot: background hydration gates ...

```text
---- two-phase boot: background hydration gates ------------------------------------------------
The boot paints from the SMALL products (catalogue + surveys, plus the four small optionals). The
rest (sci.json, the download manifest, and each survey's curve file when a station of it opens) arrive
AFTERWARDS, so between first paint and their arrival SCI/MANIFEST and a survey's rows of TFD are
simply NOT LOADED YET. That is a THIRD state, distinct both
from "loaded and empty" and from "this deployment does not serve it", and the honesty rule of this
codebase forbids collapsing it into either: no consumer may render "not recorded" / "not currently
available" / "not evaluated" / "none currently served" for a product that is merely still in flight.
  HYDR[k] === "ready" -> assigned; render exactly as before
  HYDR[k] === "pending" -> in flight; render an unobtrusive LOADING state, NEVER absence
  HYDR[k] === "failed" -> the fetch resolved not-ok / unparseable; say THAT, never dress it as absence
SCI_READY / MANIFEST_READY are the awaitable gates for consumers that cannot degrade (the exports read
SCI; the bulk EDI zip awaits loadManifest(), which sets MANIFEST_READY), and loadSurveyCurves(slug)
returns the one for a survey's curves. A survey's curve gate is HYDR["tf:<slug>"], absent until a station of the survey opens. The
defaults are the SETTLED values so every harness that assigns SCI/MANIFEST directly (the coord-access
and bundle-tile drivers do) behaves as it did before phasing: only a boot that actually starts phase 2
flips them to pending.
```

#### A product is USABLE only when it is loaded

```text
A product is USABLE only when it is loaded. "pending" and "failed" are two different REASONS for one
fact: the values are not here. A surface that can name the reason (the drawer, which renders a loading
line or a could-not-load line) distinguishes them; a surface that cannot (a filter predicate, a marker
fill, a property written into an exported file) must gate on THIS, because a failed sci.json leaves s.q
undefined for every station exactly as a pending one does. Gating those on hydrating() alone would resume
claiming "fails the threshold" / "not evaluated" / "remote_ref: false" the instant the fetch errored,
which is the same dishonesty one state later. Phase 2 made a sci failure survivable (before the split
it was fatal and the portal blanked), so this state is reachable and has to be answered here.
```

#### The set of survey SLUGS that belong to the `auslamp` collection, built ...

```text
The set of survey SLUGS that belong to the `auslamp` collection, built once at boot
(buildAuslampSet, main.js) from COLL[auslamp].surveys (which holds survey LABELS) resolved through
SMETA[label].slug. Empty when collections.json is absent or has no auslamp collection, in which case
isAuslampSurvey() returns false for everything. NO MAP PATH READS IT since the dots-only rule:
its one consumer was the badge rule's never-collapse privilege, and nothing collapses now. Kept
because it is collection membership rather than map furniture; retiring it is a separate decision.
```

#### ausmt_id -> coordinate policy ('generalised' | 'withheld') for ...

```text
ausmt_id -> coordinate policy ('generalised' | 'withheld') for NON-EXACT stations,
loaded at boot from the OPTIONAL coord_policy.json (absent for an all-exact corpus => empty => no
badges - graceful degrade, same tolerant-of-absence pattern as collections/manifest). buildState()
folds it onto each station as s.coordPolicy; the drawer badges from that. It carries POLICY, never a
coordinate - positions are already masked in the catalogue (generalised => 0.1° cell, withheld => null).
```

#### The hand-off index: ausmt_id -> {level token: {bytes, url_path}} for ...

```text
The hand-off index: ausmt_id -> {level token: {bytes, url_path}} for stations with a VERIFIED route
into the NCI archive, loaded at phase 2 from the OPTIONAL ts_access.json. `null` means the fetch
has not settled; `{}` means it settled on absence, which is the honest answer for a deployment
that publishes no download index (a corpus with no verified routes ships no file). Membership is
the access rule: a withheld or coordinate-gated station is simply not in it.
```

#### The data-type ramp, a data encoding rather than chrome

```text
The data-type ramp, a data encoding rather than chrome: LPMT
#3F88C8 (blue), BBMT #FFC14F (amber), AMT #9FCB5A (green), GDS #CE348A (magenta), the AuScope house
style's. These are the map-marker colours; the --lpmt/--bbmt/--amt/--gds tokens carry the SAME hexes
so the legend, the type-filter swatches and the map agree byte for byte, and the engine's _TYPE_COL
draws the same four on every generated page. (plots.js TF-curve colours are independent and
unchanged.) DIM_COL is a NON-STATUS palette (a cool to warm violet and magenta ramp): dimensionality
is not a quality ranking, so it must not borrow the red, amber and green status colours.
LP/BB SEPARABILITY was the pair the review reported ("Long Period and Broadband icon colours are too
similar"): small marks are discriminated by VALUE, not hue. The house ramp puts the pair on opposite
ends of the blue-yellow axis, 53.2 dE00 apart with a 26.9 L* gap, and 68.2 / 61.7 under simulated
deuteranopia / protanopia, which is the axis a red-green deficient reader keeps. Every pair is at
least 27.1 dE00 apart, and no type comes within the palette floor of the accent, the page ground,
the card surface or the dot edge. All of it is recomputed and gated in
tests/test_type_palette_separability.py; the floors are stated there, not here.
```

#### The INK a type chip needs

```text
The INK a type chip needs: .chip's near-black clears WCAG AA on LPMT (4.97:1), BBMT (11.61:1) and
AMT (9.98:1), and GDS takes white (4.68:1 against 4.01:1 for the default). A per-type override,
never a blanket flip. The ink is a literal rather than a token because the chip sits on the ramp,
which is data rather than chrome.
```

#### The time-series levels the portal OFFERS, [token, label, gloss], IN THE ...

```text
The time-series levels the portal OFFERS, [token, label, gloss], IN THE ORDER THEY RENDER.
These tokens ARE ts_access.json's keys, so the chooser, the drawer rows and the Download rows name a
level the same way and none of them re-derives the list. The labels follow the data-level bracket
scheme ("Level 0 (Edited Time Series)") that the engine's survey and station pages print from
engine/extract/_pages.py _TS_LEVELS; tests/test_level_labels.py holds the two tables and the Data
available options equal. `level2` is absent BY DESIGN, not by omission: the archive's level_2 tree
holds transfer functions, not time series, so it opens no route, takes no button and gets no row
here. The chooser's "Level 2 (Transfer Functions)" option is a catalogue predicate (filters.js
servesTransferFunction), not a route.
```

#### Every token the route table can carry, in render order: TS_LEVELS plus ...

```text
Every token the route table can carry, in render order: TS_LEVELS plus level1_netcdf, which still
routes and still reaches a hand-off document but is offered by no control. The engine keeps
level1_netcdf in its route vocabulary (engine/extract/_tsindex.py LEVELS, the build's route table,
the front door's ts-routes), so a register row at that level stays valid; the portal stops OFFERING
it and nothing more. The Pointers (JSON) export (exports.js tsHandoffLevels) and the survey page's
?fetch= deep link (main.js answerFetchDeepLink) read this list, so a document built here over every
level says what the engine's pages/fetch/<slug>.json says over the same routes
(contract/fetch_handoff.json). tests/ts_url_vectors.test.js holds this list equal to the shared
routable_levels and TS_LEVELS equal to it minus level1_netcdf, so a new routable token has to take
a row in TS_LEVELS or be named in that test as unoffered.
```

#### "Go to place" (+ its AU_PLACES quick-zoom list) ...

```text
"Go to place" (+ its AU_PLACES quick-zoom list) was removed as redundant - 
see index.html/filters.js for the rest of the removal.
Pb is the HONEST plain "AusMT". The earlier value - "AusMT (DOI to be minted per
release via Zenodo)" - leaked into EVERY no-DOI citation's publisher/PB field of the exported .bib/.ris
Packs (reference managers ingest that placeholder as real bibliographic
data). Absence of a DOI is expressed by OMISSION in .bib/.ris (drawer.js apa/bibtex/ris guard on a
falsy doi, since d2bc616) and EXPLICITLY in CITATIONS.txt ("[no DOI assigned]", exports.js citeLine) - 
never by placeholder text in a bibliographic field.
```

#### ---- display grammar: one period, one range and one licence, printed ...

```text
---- display grammar: one period, one range and one licence, printed one way ------------------
These three are JS TWINS of the engine's reference implementations (engine/extract/_pages.py:
_fmt_period, _range, _cc_human/_fmt_licence). A reader meets the same values on a static entity
page and in the workspace, so the two surfaces owe each other the same output; the parity is held
by tests/display_grammar.test.js against the worked examples the engine suite pins the Python leaf
against. Change one side and the other must move with it.
```

#### Round `v` to `d` decimals the way Python's format() does

```text
Round `v` to `d` decimals the way Python's format() does. The reason this is not a bare toFixed:
the two runtimes break an EXACT .5 tie differently - Python to the even neighbour, JS away from
zero - so a 1.25 s period read "1.3" in the workspace and "1.2" on the survey page. A tie is
exactly a decimal expansion that terminates in a 5 one place past the target, which is detectable
on the expansion itself; every other value toFixed already rounds correctly.
```

#### A period in seconds as a READER sees it; the stored value never changes

```text
A period in seconds as a READER sees it; the stored value never changes. Under 100: two
significant figures, trailing zeros stripped. At or above 100: a thousands-separated integer.
Never exponent notation, whatever the magnitude - "9.6e-05 s" is a number a processing log can
carry and a survey card cannot. The unit belongs to the caller's slot, not to this string.
```

#### ---- collection member colours: the same ramp the static collection ...

```text
---- collection member colours: the same ramp the static collection pages lay ------------------
A collection is drawn twice, as the static page's scatter and as the SPA's collScatter, and a reader
moving between them is entitled to find the same survey the same colour. This is the JS twin of
engine/extract/_mapstyle.py _member_colours; tests/collection_colours.test.js holds the two to the same
lists. The palette leads while it can, so the common case matches exactly.
```

#### `n` distinct colours, deterministic in MEMBER ORDER and with no ...

```text
`n` distinct colours, deterministic in MEMBER ORDER and with no randomness anywhere. Past the
palette's eight the set stops CYCLING - which gave two surveys one colour and made the legend
useless - and becomes an evenly spaced hue ramp instead: hue i/n for the widest gap possible at this
many members, with lightness alternating between two bands so neighbouring hues still separate on the
dark ground.
```

#### The human form of a Creative Commons identifier, DERIVED from the ...

```text
The human form of a Creative Commons identifier, DERIVED from the identifier's own grammar rather
than from a hand-kept map: the prefix, the clause letters (which keep their internal hyphens:
BY-NC-SA), the version, and a jurisdiction port where one exists. A map covering only today's
corpus goes wrong silently - a 3.0, -AU, NC or ND id added to the instrument would print
"CC-BY-3.0-AU" on one card beside "CC BY 4.0" on the next, and display_grammar.test.js walks
contract.js's own tables to prove no recognised id is missing a form.
The DERIVATION runs over the identifiers the INSTRUMENT recognises, which is the engine's domain
exactly: _pages.py builds _LICENCE_DISPLAY from redistributable + recognised_only and _fmt_licence
echoes anything else. An id outside those tables is echoed here for the same reason - the SPA
saying "CC BY 2.0" where the survey page says "CC-BY-2.0" is one identifier read two ways across
two surfaces, and the badge beside it already tells the reader this licence is not recognised.
Non-CC ids (PUBLIC DOMAIN, ODBL-1.0, ALL RIGHTS RESERVED...) have no published reader's form and
are printed verbatim too, because guessing one would be inventing metadata.
The SPDX identifier itself stays untouched in exports, data slots and citation output.
```

#### CVD: the completeness ramp is a CVD-safe SEQUENTIAL ...

```text
CVD: the completeness ramp is a CVD-safe
SEQUENTIAL dark→light progression (viridis principle) - dark slate-blue #2A3B66 → olive #6E7F46 → pale
warm yellow #F2E27E - because the old red→green endpoints measured dE76≈9.6 under a deuteranopia
simulation (indistinguishable for red-green CVD readers). LIGHTNESS carries the signal (relative
luminance rises monotonically 0.046 → 0.75 along the lerp path), so the ramp survives all three
dichromacies: simulated low↔high separation deutan 106.8 / protan 103.1 / tritan 69.1 dE76. The olive
mid kept the ramp off the navy palette's data-type and status colours (every stop ≥17 dE00). Against
the house-style ramp the pale top stop sits 13.6 dE00 from BBMT's amber and the olive mid 8.7 from
the --ok green; the completeness dot is drawer material that always sits beside its
own readable value, never a map mark, so the two are not read for each other. The null/"not
evaluated" grey #5A6E7D stays clearly apart from the dark low end (dE00 20, L* 45 vs 26). The dark low end is marker-fill/dot material, so drawer text must not take
qColor as a text colour; it renders a .qvdot swatch beside plain readable text instead.
```

## portal/src/tour.js

#### Each step names the sheet height that shows its target

On the phone layout the panel and the drawer are in the bottom sheet, so a step whose target is there
would spotlight something below the handle at peek. Every deck entry carries `snap`, the sheet height
that shows its target: half for the filters, the drawer and the selection box; full for Find, the
tree, the Files tab and the two download offers; peek for the map steps and the two header tabs, so
the map stays in view. `_tourPosition` sets it (`_tourSheetSnap`, through `sheetSnap` in `sheet.js`)
after the step's enter hook, which may open the drawer at half, and before the target is scrolled
into view and measured; the settle watcher then follows the sheet's slide. Above 900px `sheetActive()`
is false and nothing is set. The pre-tour snapshot carries the sheet's height, restored after the
visitor's drawer (whose opening sets half). `tests/test_tour_deck.py` pins the heights and the order,
and the interaction driver walks the deck in a phone window.

#### tour.js - the guided spotlight tour. Classic script, zero dependencies

```text
tour.js - the guided spotlight tour. Classic script, zero dependencies, loaded LAST so it may call
setView()/openStation()/setSidebarMode() and the rest of the app's seams; nothing else depends on it,
so a missing or broken tour.js must never break the app (main.js guards its entry point with typeof).

Constraints this file has to keep:
  * The tour NEVER auto-starts. It opens from the welcome popup's button or the ?tour=1 entry only.
  * A step whose target element is absent renders CENTRED with no spotlight rather than crashing or
    silently skipping, so an empty corpus, a filtered-out demo or a build without an optional control
    still walks end to end.
  * Nothing is persisted. The tour is stateless between visits and re-runnable from either entry.
  * Every step's enter() establishes its COMPLETE state from either direction and is idempotent:
    entering a step twice is a no-op the second time. Backward navigation is therefore correct by
    construction rather than by a per-step undo.
  * The map is the tour's whole subject. No step leaves the map view: the Surveys and Collections navs
    are spotlighted where they sit and never clicked, so the tour has no view of its own to undo and a
    reader is never carried somewhere the copy did not say they were going.
  * Shared state belongs to a GROUP of steps, not to one step: the group's cleanup runs when the walk
    crosses the group boundary, never on a move inside it. There are two: the BROWSE steps own the
    rail's browse mode, and the SELECT steps own the select mode and the demo rectangle and selection.
  * stopTour() from ANY step restores the visitor's pre-tour snapshot. Nothing the tour did leaks.
  * The step counter is computed from the deck. No step count is ever written as a literal.
```

#### The demo survey the copy and the demo steps prefer, and the size below

```text
The demo survey the copy and the demo steps prefer, and the size below which a survey is too small to
make the selection demo read. Both are preferences, not requirements: _tourDemoSurvey degrades to the
largest positioned survey and then to nothing, because a corpus without the preferred survey (the test
fixture, an empty portal, any future corpus) must still walk.
```

#### The deck. `sel` is a static selector, so it can be pinned and so a ste

```text
The deck. `sel` is a static selector, so it can be pinned and so a step spotlights the same element
whichever way the walk arrives at it. `text` is the copy verbatim; {survey} and {n} are resolved at
render from the loaded corpus, never written into the source.
```

#### The SELECT group: the steps that share the select rail mode, the demo 

```text
The SELECT group: the steps that share the select rail mode, the demo rectangle and the demo selection.
The group owns that state, so it is established on entering ANY member and cleaned up only when the
walk leaves the group in either direction (or the tour stops). A per-step exit hook cannot express this:
it would tear the shared state down on every move inside the group and rebuild it on the next arrival.
```

#### demo resolution

```text
---- demo resolution -------------------------------------------------------------------------------
Every step that would otherwise name a survey resolves one from the corpus that is actually loaded.
Preference order: the preferred slug when it has positioned stations, else the first survey large
enough for the selection demo to read, else the largest positioned survey, else nothing. The last
case is a real state (an empty portal), and the steps that use it render centred with no demo.
```

#### The station the drawer steps open, as an index into ST. Resolved from 

```text
The station the drawer steps open, as an index into ST. Resolved from the CORPUS, not from the filtered
map: the demo survey's preferred station where it exists, else that survey's first positioned station,
else the first visible station so a corpus with no positioned survey still shows a drawer. -1 = nothing
to open, which is the empty-corpus state and renders the step centred with no spotlight.
```

#### The count the selection-demo copy prints: whatever the demo rectangle 

```text
The count the selection-demo copy prints: whatever the demo rectangle actually took. Never a literal.
Once the demo has been applied that is the live selection. BEFORE it is applied the rectangle's bounds
are already known, and its membership is the same number the apply will produce, so the copy states it
from the first frame rather than counting up from a zero that is only true while the shape is still
being drawn.
```

#### Map-view steps. No step of the deck leaves the map, so the view switch

```text
Map-view steps. No step of the deck leaves the map, so the view switch has one job: a visitor who
started the tour from the Surveys or Collections view, where the map-only targets are display:none and
every step would fall back to a centred card. The drawer close is the same job in the other axis:
stepping back from the drawer steps must leave the map these steps are describing unobstructed, and a
step that only looked right because the previous step happened to leave the drawer shut is exactly the
failure the walk pins exist to catch.
```

#### The opening step. The map housekeeping above, plus Advanced search CLO

```text
The opening step. The map housekeeping above, plus Advanced search CLOSED. The step AFTER this one is
the step that opens the accordion, so an opening step that merely inherits it reads one way arriving
forward from the start and another way arriving backward from step 2, and every step of this deck has
to establish its complete state from either direction. The visitor's own accordion is in the pre-tour
snapshot and comes back on close.
```

#### The select group's shared state: the rail mode, the demo rectangle and

```text
The select group's shared state: the rail mode, the demo rectangle and the demo selection. The visitor's
own mode is captured ONCE on entering the group and restored when the walk leaves it, so a move inside
the group never touches it. `created` records whether the tour made a selection of its own, so the
teardown clears the demo and never a selection the visitor brought with them.
```

#### the selection demo

```text
---- the selection demo ----------------------------------------------------------------------------
The demo shows selection happening: frame the demo survey, move a cursor to the Draw rectangle button,
grow a rectangle over the survey, and leave the stations inside it selected. Constraints:
  * No dependency and no asset. The cursor is an inline glyph and the preview is a Leaflet layer.
  * The demo never ARMS the real draw handler. A handler armed and never completed would swallow the
    visitor's next map click; the button is lit for the beat the cursor presses it and nothing more.
  * The end state is applied through the same seam a hand-drawn shape uses, so the selection, the rail
    mode and the toast are the app's own behaviour rather than a second implementation of it.
  * Reduced motion, and any environment with no frame clock to rely on, take the INSTANT path straight
    to that end state. The animation is decoration over a result that stands without it.
  * Every frame and timer is registered, so an interrupt cancels all of them: no loop may outlive the
    step that started it.
```

#### Phase durations. The whole demo is about two seconds, which is long en

```text
Phase durations. The whole demo is about two seconds, which is long enough to read as an action and
short enough that a reader does not start reaching for Next. The fit wait is an upper bound only: it
resolves on the map's own moveend, which on a large jump is immediate.
```

#### The margin the rectangle is padded by, as a fraction of the demo surve

```text
The margin the rectangle is padded by, as a fraction of the demo survey's extent. TOUR_RECT_PAD is the
most it can be and the floor is the least; between them it is the LARGEST fraction that admits no station
of any OTHER survey. The step frames one survey and says every station inside the rectangle is selected,
so a margin that reaches the sites of the survey next door leaves the sentence true and the reading
wrong. Stations are weighed as the membership weighs them, over what is VISIBLE: a station a filter has
taken off the map is not one the rectangle can select.

Each station enters at the margin where BOTH axes stop keeping it out, so its own admitting margin is the
larger of the two; an axis the floor already covers cannot exclude it at any margin, and an axis with no
span can only ever be widened by the floor. The smallest of those is the first margin that would take a
neighbour, and the chosen one sits just inside it. Where that is the floor itself, the floor stands and
the rectangle keeps the neighbour: shrinking further would drop the demo survey's own sites, and the copy
prints the membership, so what it says is still what the map shows.
```

#### The end state, applied the way a completed draw applies one: the shape

```text
The end state, applied the way a completed draw applies one: the shape replaces any previous shape,
refresh() re-derives the selection from it, and the rail surfaces the exports the selection enabled.
The demo's selection IS the rectangle's membership: where no shape layer carried the rectangle, the
same membership is applied directly, so the count the copy prints is always the rectangle's contents
and never a lower number from a shape the map did not take.
```

#### Find demo. Save the visitor's own query, type the demo query and dispa

```text
Find demo. Save the visitor's own query, type the demo query and dispatch a REAL bubbling input event
so the live wiring in filters.js (refresh() + renderFind()) filters the map and renders the actual
dropdown: the demo is the real code path, not a mock. Exit restores the saved value the same way and
hides the dropdown, matching the click-away behaviour.
```

#### Tree browse demo. Save the tree scroll AND the expand/collapse state, 

```text
Tree browse demo. Save the tree scroll AND the expand/collapse state, expand the demo survey's
ancestors through the same treeSetCollapsed API the disclosure carets use (a collapsed rail must never
hide the demo), then bring the row into view. No checkbox is touched. Exit puts back the saved
scrollTop and the saved collapse set on all three ways out.
```

#### The station-drawer steps open the demo station's drawer, the same as c

```text
The station-drawer steps open the demo station's drawer, the same as clicking its marker. Idempotent:
arriving with that station already open opens nothing, so stepping back from the Files step neither
rewrites the hash nor throws away the reader's scroll position. Opening a station resets the drawer to
its default panel, so the tab is (re-)selected here in both cases and this step is the Response tab's
establishing step in either direction.
```

#### the pre-tour snapshot

```text
---- the pre-tour snapshot -------------------------------------------------------------------------
The tour navigates, opens drawers, switches rail modes, draws a shape and makes a selection. Undoing
"only what the tour opened" cannot express that: it can restore a drawer and a hash, but it has nothing
to say about a selection a filter change silently dropped or a map frame a fit moved. So the visitor's
workspace is snapshotted ONCE at startTour and put back whole on stop, from any step. The snapshot is
the authority; the group teardowns below exist for the boundaries the walk crosses while the tour is
still running.
```

#### The LEADER is an SVG overlay spanning the viewport; a line + arrowhead

```text
The LEADER is an SVG overlay spanning the viewport; a line + arrowhead connect the centred card to
the spotlight. Its z-order sits BETWEEN the spot (which carries the dim) and the card, so the line
reads over the dim and the card stays on top. The line element is held directly rather than looked
up, so it is robust in a DOM that does not render SVG; the arrowhead marker is cosmetics.
```

#### SETTLE-UNTIL-STABLE re-layout. Some steps' enter hooks trigger layout 

```text
SETTLE-UNTIL-STABLE re-layout. Some steps' enter hooks trigger layout changes on their OWN target that
keep going after _tourLayout first measures it. The station-drawer step is the worst case: openStation
renders synchronously, then adds .open, which SLIDES the drawer in over a CSS transform transition so
its left travels; then an async station.json fetch injects the frame line and reflows its HEIGHT; then
a deferred map re-fit can reflow the map column under it. A single transitionend re-measure fires after
the slide only and leaves the spotlight on a stale early box. So after entering a step, POLL the target
rect each animation frame; on ANY change, position OR size (a size-only observer misses the slide,
which MOVES the box), re-run _tourLayout; stop once the rect has held stable for _TOUR_SETTLE_STABLE_MS
or after a hard _TOUR_SETTLE_CAP_MS. General, not a per-step special case: a static target reads stable
on the first frame and the watcher stands down immediately. The transitionend hook is kept as a cheap
extra nudge but is not relied on alone. The watcher is ATTACHED on arrival and DETACHED on EVERY
departure, so no poll loop or listener leaks past the step or the tour. _tourLayoutRuns is bumped by
_tourLayout purely so a driver can observe re-runs.
```

#### The tour card is CENTRED for EVERY step. This PURE fn returns the card

```text
The tour card is CENTRED for EVERY step. This PURE fn returns the card's fixed-position box. Base = the
viewport centre. OVERLAP RULE: when a target rect would sit under the centred card, nudge the card by
the MINIMAL vertical offset so it clears the target by _TOUR_CLEAR, deterministically DOWNWARD when
that still fits the viewport (bottom margin _TOUR_M), else UPWARD. No DOM, so the geometry is testable
on synthetic rects in a DOM with no layout engine.
```

#### Geometry of the LEADER from the centred card to the spotlight. PURE: t

```text
Geometry of the LEADER from the centred card to the spotlight. PURE: the endpoints are the boundary
points where the card-centre to spot-centre axis crosses each rect, so the line leaves the card edge
nearest the target and lands on the spot edge nearest the card. visible is false when suppressed: the
map steps (where the spotlight over the map IS the cue) and the no-target fallback.
```

#### The containers whose content SCROLLS. A target inside one of them can 

```text
The containers whose content SCROLLS. A target inside one of them can sit outside the part of it that is
on screen, and a spotlight measured there lands on empty space while the copy talks about a control the
reader cannot see. The containers themselves are not in this class: scrolling a scroller into view moves
the page it sits on, not the content inside it.
```

#### Bring a target inside a scroller into view, so what the layout measure

```text
Bring a target inside a scroller into view, so what the layout measures next is where the element ends
up. "nearest" is the smallest scroll that makes it visible, so a target already on screen does not move
and the reader's position in the rail is disturbed no more than the step requires. Guarded: a headless
DOM has no scrollIntoView, and the resolution the step depends on is asserted separately from this.
```

## portal/config.js

#### The browser-side reflection of portal.config.yaml

```text
config.js is written by portal/tools/gen_config.py from portal.config.yaml and is the browser-side
reflection of the portal configuration: branding, version, deployment URLs and the analytics switch.
To change any of that, edit portal.config.yaml and regenerate; a hand edit to config.js is lost on
the next generate and the two surfaces then disagree about what the deployment is.
```

## portal/releases.js

#### What the page reads

```text
The Releases page is filled from the served release index and from each release's own document. A
release is a quarterly, frozen copy of one build's catalogue surface (mtcat.json / surveys.json /
manifest.json) plus that build's survey bundles, cut by engine/extract/cut_release.py into
<data-root>/releases/<tag>/ and indexed by <data-root>/releases/releases.json. The script reads BOTH
documents and hard-codes nothing about any release, so the page cannot go stale or advertise a
release that was never cut.

Every value that reaches the DOM does so through textContent or a DOM property, never innerHTML:
tags, notes, commits and file paths all originate in a served JSON document.
```

#### The honesty rules, which are the whole point of the page

```text
1. Absent-or-empty index and unreadable index are DIFFERENT states. A 404 (or an index whose
   releases[] is empty) means no release is published here, and the page says so. A network failure,
   a non-404 status or a malformed document means this request could not find out, and the page says
   THAT instead. Collapsing the two would let a routing problem be reported to every reader as "no
   releases have ever been cut".
2. Nothing is linked that has not been confirmed to exist. Every file link is built from the
   release's OWN files[] block in its release.json, so a release whose document cannot be read gets
   an explanation rather than a row of links that would 404.
3. A DOI is either resolvable or absent. When a release carries a syntactically real DOI it becomes
   a doi.org link; otherwise the citation shows the plain text "DOI: not yet minted". There is never
   a dead resolver link, and the pending marker is never an anchor.
4. The catalogue documents are only ever LINKED here, never parsed, so this page has no opinion
   about the MTCAT payload shape and nothing to break when the schema version moves.
```

#### Showing the working on the empty and unreadable states

```text
The probe line names the exact document that was requested, on both the empty and the unreadable
state. "No releases cut yet" and "the release tier is not published at this path on this deployment"
are indistinguishable from a 404 alone, and the difference is an operator's problem to diagnose, not
a reader's to guess at. It ships hidden, so it can only ever state a URL that was really requested.
```

#### The release citation

```text
The citation reads: AusMT contributors (<year>). AusMT Data Portal, Release <tag>. AuScope.

The year comes from the release's own cut timestamp. If that is missing or unparseable the
parenthetical is omitted rather than guessed: an invented year in a citation is worse than none.
```

## portal/vendor/au-outline.js

#### Why the outline is a global rather than a fetch

```text
au-outline.js carries the Australia coastline and the state and territory boundaries for the
collection footprint mini-map (drawer.js collScatter). It is loaded as a classic script that assigns
one global, so collScatter can draw it synchronously with NO fetch: the portal's CSP is
script-src 'self', and a JS global avoids the async fetch dance.

It is GENERATED by engine/extract/_au_outline_build.py, which emits the SAME GEOMETRY into
engine/extract/_au_outline.py in the same pass; a test compares the two coordinate for coordinate so
they cannot drift apart. Edit the build script, never a generated file.

The same pass writes engine/extract/_au_coast_fine.py, a finer coastline for the engine's maps of one
survey's stations; no page of the portal loads it.
```

#### The format the mini-map expects

```text
Coordinates are [longitude, latitude] in WGS84. `coast` is an array of closed rings, largest first;
`borders` is an array of open polylines. collScatter projects both through the SAME fixed-Australia
transform it uses for the station dots, so the outline stays registered to the dots automatically.
```
