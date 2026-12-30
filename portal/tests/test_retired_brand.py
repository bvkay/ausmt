"""AusMT has no drawn logo: its name is type, and no logo file, logo page or logo generator ships.

The site is branded as an AuScope service, by the AuScope mark beside the name, and the data build
draws the link previews (engine/extract/_cards.py). A logo file in this tree would be a brand that no
page shows and that nothing keeps in step.

The web server redirects the address /vendor/social-card.png to the built card, for links already
shared (deploy/docker/caddy/Caddyfile). The redirect needs no file here, and its pin is
deploy/tests/test_box_index_and_url_canonicalisation.py.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # portal/
REPO = ROOT.parent

RETIRED_FILES = (
    "portal/brand.html",
    "portal/vendor/brand",
    "portal/vendor/social-card.png",
    "portal/vendor/social-card-source.png",
    "portal/tools/gen_brand.py",
    "portal/tools/gen_social_card.py",
    "portal/tools/brand_font",
    "contract/brand.json",
    "engine/extract/_ausmt_mark.png",
)
# Each of those by the spelling a link, an image or an import of it needs.
RETIRED_NAMES = ("brand.html", "vendor/brand", "social-card", "brand.json", "gen_brand", "ausmt-mark",
                 "ausmt-logo", "ausmt-icon", "brand_font")


def test_the_old_brand_is_gone_and_no_page_names_it():
    """FAILS IF a retired file is back in the tree, or if a portal page, a portal script or an engine
    module names one: a page restored from an earlier revision links the whole kit."""
    back = [rel for rel in RETIRED_FILES if (REPO / rel).exists()]
    assert not back, f"retired brand files are back in the tree: {back}"

    pages = sorted(ROOT.glob("*.html"))
    scripts = sorted(ROOT.glob("*.js")) + sorted((ROOT / "src").glob("*.js"))
    engine = sorted((REPO / "engine" / "extract").glob("*.py"))
    assert pages and scripts and engine, "a glob has moved and this test would be reading nothing"
    named = [f"{path.relative_to(REPO)}: {name}" for path in pages + scripts + engine
             for name in RETIRED_NAMES if name in path.read_text(encoding="utf-8")]
    assert not named, "the retired brand is named again:\n" + "\n".join(named)
