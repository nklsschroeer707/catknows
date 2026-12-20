#!/usr/bin/env python3
"""Render the site icons and the Open Graph image from material in the repo.

    python3 deploy/web/build-assets.py      # needs Pillow (build time only)

Writes into deploy/web/:
    favicon.svg            hand-drawn here: the cat mark's heart and snout
    favicon.ico            16/32/48 px, from docs/assets/Logo Square.png
    apple-touch-icon.png   180 px, same source
    icon-512.png           512 px, same source (Organization logo in JSON-LD)
    og-image.jpg           1200x630, cut from header-poster.jpg

The outputs are committed, so the server needs neither Pillow nor this
script. Pillow is a build-time dependency only: `pip install pillow` on the
machine that runs it. Re-run after changing the logo or the poster.

The logo is white whiskers on transparency, invisible on a light tab bar, so
every raster icon sits on the brand's dark ground (#0F0E0C).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
LOGO = REPO / "docs" / "assets" / "Logo Square.png"
POSTER = HERE / "header-poster.jpg"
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


def main() -> int:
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

    # 1920x960 poster -> 1260x630, then the middle 1200 px: same picture the
    # landing opens with, at the size link previews ask for.
    poster = Image.open(POSTER).convert("RGB").resize((1260, 630), Image.LANCZOS)
    poster.crop((30, 0, 1230, 630)).save(HERE / "og-image.jpg", quality=84, optimize=True,
                                         progressive=True)

    for name in ("favicon.svg", "favicon.ico", "apple-touch-icon.png", "icon-512.png",
                 "og-image.jpg"):
        print(f"deploy/web/{name}: {(HERE / name).stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
