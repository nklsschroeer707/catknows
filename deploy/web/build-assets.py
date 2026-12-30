#!/usr/bin/env python3
"""Render the site icons and the Open Graph image from material in the repo.

    python3 deploy/web/build-assets.py      # everything: Pillow and Playwright
    python3 deploy/web/build-assets.py og   # only og-image.jpg: Playwright

Writes into deploy/web/:
    favicon.svg            hand-drawn here: the cat mark's heart and snout
    favicon.ico            16/32/48 px, from docs/assets/Logo Square.png
    apple-touch-icon.png   180 px, same source
    icon-512.png           512 px, same source (Organization logo in JSON-LD)
    og-image.jpg           1200x630, og-image.html, photographed by Chromium

The outputs are committed, so the server needs neither Pillow nor this
script. Pillow is a build-time dependency only: `pip install pillow` on the
machine that runs it (Playwright comes with catknows). Re-run after changing
the logo or og-image.html. og-image.jpg carries the SHA-256 of its template in a
JPEG comment, so test_true_sentences.py sees a preview nobody rendered again.

The logo is white whiskers on transparency, invisible on a light tab bar, so
every raster icon sits on the brand's dark ground (#0F0E0C).
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
LOGO = REPO / "docs" / "assets" / "Logo Square.png"
OG_TEMPLATE = HERE / "og-image.html"
BG = (15, 14, 12, 255)

# The heart and snout from the landing page's mark (index.html), cropped to a
# square around them; at 16 px the whiskers would only be noise.
FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="186 56 128 128">
<rect x="186" y="56" width="128" height="128" rx="26" fill="#0F0E0C"/>
<path d="M250 108 C 250 132, 240 146, 226 146 C 214 146, 208 137, 208 128" fill="none" stroke="#F5F0EB" stroke-width="7" stroke-linecap="round"/>
<path d="M250 108 C 250 132, 260 146, 274 146 C 286 146, 292 137, 292 128" fill="none" stroke="#F5F0EB" stroke-width="7" stroke-linecap="round"/>
<path d="M250 104 C 243 96, 232 92, 226 99 C 219 106, 224 116, 250 132 C 276 116, 281 106, 274 99 C 268 92, 257 96, 250 104 Z" fill="#FF5C8A" transform="translate(250 112) scale(1.35) translate(-250 -112)"/>
</svg>
"""


def on_dark(img, size: int, crop: tuple[int, int, int, int] | None = None):
    from PIL import Image

    src = img.crop(crop) if crop else img
    src = src.resize((size, size), Image.LANCZOS)
    ground = Image.new("RGBA", (size, size), BG)
    ground.alpha_composite(src)
    return ground


def render_og() -> None:
    """og-image.html -> og-image.jpg, with the landing page's own headline font."""
    from playwright.sync_api import sync_playwright

    template = OG_TEMPLATE.read_bytes()
    font = re.search(r'@font-face \{\s*font-family: "Fraunces";.*?\n\}',
                     (HERE / "index.html").read_text(encoding="utf-8"), re.S)
    if not font:
        raise SystemExit("index.html has no embedded Fraunces @font-face any more")
    page_html = template.decode("utf-8").replace("/* FONT_FACE */", font.group(0))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        page.set_content(page_html)
        page.evaluate("document.fonts.ready")
        jpg = page.screenshot(type="jpeg", quality=88)
        browser.close()
    note = b"og-image.html sha256 " + hashlib.sha256(template).hexdigest().encode()
    segment = b"\xff\xfe" + (len(note) + 2).to_bytes(2, "big") + note
    (HERE / "og-image.jpg").write_bytes(jpg[:2] + segment + jpg[2:])


def main() -> int:
    if sys.argv[1:] == ["og"]:
        render_og()
        print(f"deploy/web/og-image.jpg: {(HERE / 'og-image.jpg').stat().st_size:,} bytes")
        return 0
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is missing: pip install pillow (build time only)", file=sys.stderr)
        return 1

    (HERE / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")

    logo = Image.open(LOGO).convert("RGBA")
    # Heart and snout sit around (205, 195) in the 400 px logo; a 190 px square
    # keeps them big while the whiskers run off the edge.
    tight = (110, 100, 300, 290)
    on_dark(logo, 48, tight).save(HERE / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    on_dark(logo, 180).convert("RGB").save(HERE / "apple-touch-icon.png", optimize=True)
    on_dark(logo, 512).convert("RGB").save(HERE / "icon-512.png", optimize=True)

    render_og()

    for name in ("favicon.svg", "favicon.ico", "apple-touch-icon.png", "icon-512.png",
                 "og-image.jpg"):
        print(f"deploy/web/{name}: {(HERE / name).stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
