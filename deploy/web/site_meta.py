"""Shared <head> metadata for every catknows.app page: canonical, Open Graph,
Twitter card, icons and JSON-LD.

Imported by build-legal.py and build-pages.py (both put this directory on
sys.path). Build-time only: the server never imports it, it just serves the
HTML these scripts write.

Only facts that are visible on the site go into the structured data: the two
prices, "25 free requests a month" and "free on your own computer" from the landing page, the MIT licence
from LICENSE, the AI apps from the landing's "Works with" line, the author
from the imprint. No ratings, no counts. A fact that changes on the page has to
change here too.
"""

from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

ORIGIN = "https://catknows.app"
SITE_NAME = "catknows"
AUTHOR = "Niklas Schröer"
REPO_URL = "https://github.com/nklsschroeer707/catknows"
COMMUNITY_URL = "https://www.skool.com/cat-knows-1423/about"
OG_IMAGE = f"{ORIGIN}/media/og-image.jpg"
OG_IMAGE_SIZE = (1200, 630)
OG_IMAGE_ALT = ("catknows, the unofficial Skool MCP server: "
                "your AI finds who needs a reply on Skool and drafts it")
THEME_COLOR = "#0F0E0C"

ORG_ID = f"{ORIGIN}/#org"
PERSON_ID = f"{ORIGIN}/#niklas"
SITE_ID = f"{ORIGIN}/#site"
APP_ID = f"{ORIGIN}/#app"

ORG = {
    "@type": "Organization",
    "@id": ORG_ID,
    "name": SITE_NAME,
    "url": f"{ORIGIN}/",
    "logo": {"@type": "ImageObject", "url": f"{ORIGIN}/icon-512.png",
             "width": 512, "height": 512},
    "founder": {"@id": PERSON_ID},
    "sameAs": [REPO_URL, COMMUNITY_URL],
}

PERSON = {
    "@type": "Person",
    "@id": PERSON_ID,
    "name": AUTHOR,
    "url": f"{ORIGIN}/impressum",
    "sameAs": ["https://github.com/nklsschroeer707"],
    "worksFor": {"@id": ORG_ID},
}

WEBSITE = {
    "@type": "WebSite",
    "@id": SITE_ID,
    "url": f"{ORIGIN}/",
    "name": SITE_NAME,
    "inLanguage": "en",
    "publisher": {"@id": ORG_ID},
}

SOFTWARE = {
    "@type": "SoftwareApplication",
    "@id": APP_ID,
    "name": SITE_NAME,
    "alternateName": "catknows Skool MCP server",
    "description": (
        "catknows is an open-source MCP server that connects your Skool account "
        "to AI apps such as Claude, ChatGPT, Gemini and Meta AI, so you can ask "
        "about your communities, members, posts and DMs. Free on your own "
        "computer, or hosted in Germany with 25 free requests a month and "
        "unlimited for $7 a month."
    ),
    "applicationCategory": "BusinessApplication",
    "operatingSystem": "Any (hosted); macOS, Windows, Linux (self-hosted)",
    "url": f"{ORIGIN}/",
    "codeRepository": REPO_URL,
    "license": "https://opensource.org/licenses/MIT",
    "isAccessibleForFree": True,
    "author": {"@id": PERSON_ID},
    "publisher": {"@id": ORG_ID},
    "offers": [
        {"@type": "Offer", "name": "Self-hosted", "price": "0", "priceCurrency": "USD"},
        {"@type": "Offer", "name": "Hosted, free plan", "price": "0", "priceCurrency": "USD",
         "description": "25 requests a month per Skool account"},
        {"@type": "Offer", "name": "Hosted, monthly", "price": "7", "priceCurrency": "USD",
         "priceSpecification": {"@type": "UnitPriceSpecification", "price": "7",
                                "priceCurrency": "USD", "billingDuration": "P1M",
                                "unitCode": "MON"}},
        {"@type": "Offer", "name": "Hosted, yearly", "price": "77", "priceCurrency": "USD",
         "priceSpecification": {"@type": "UnitPriceSpecification", "price": "77",
                                "priceCurrency": "USD", "billingDuration": "P1Y",
                                "unitCode": "ANN"}},
    ],
}


def url_for(path: str) -> str:
    """'' or '/' is the home page; everything else is extensionless, no slash."""
    path = path.strip("/")
    return f"{ORIGIN}/{path}" if path else f"{ORIGIN}/"


def breadcrumb(url: str, crumbs: list[tuple[str, str]]) -> dict:
    """crumbs: [(name, absolute url), ...] from Home to this page."""
    return {
        "@type": "BreadcrumbList",
        "@id": f"{url}#breadcrumb",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": name, "item": item}
            for i, (name, item) in enumerate(crumbs, 1)
        ],
    }


def webpage(url: str, title: str, description: str, *, lang: str = "en",
            modified: str | None = None, page_type: str = "WebPage",
            about_app: bool = False, has_breadcrumb: bool = True,
            extra: dict | None = None) -> dict:
    node = {
        "@type": page_type,
        "@id": f"{url}#page",
        "url": url,
        "name": title,
        "description": description,
        "inLanguage": lang,
        "isPartOf": {"@id": SITE_ID},
        "publisher": {"@id": ORG_ID},
    }
    if modified:
        node["dateModified"] = modified
    if about_app:
        node["about"] = {"@id": APP_ID}
    if has_breadcrumb:
        node["breadcrumb"] = {"@id": f"{url}#breadcrumb"}
    node.update(extra or {})
    return node


def jsonld(nodes: list[dict]) -> str:
    """One <script> with an @graph. '</' is escaped so no string inside can
    close the script element."""
    doc = {"@context": "https://schema.org", "@graph": nodes}
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    return ('<script type="application/ld+json">\n'
            + text.replace("</", "<\\/") + "\n</script>")


def head_tags(*, url: str, title: str, description: str, og_type: str = "website",
              noindex: bool = False, modified: str | None = None,
              published: str | None = None, locale: str = "en_US") -> str:
    """Canonical, robots, icons, Open Graph and Twitter. Not <title> and not
    the description meta: those stay where each page already writes them."""
    e = lambda s: html.escape(s, quote=True)  # noqa: E731
    w, h = OG_IMAGE_SIZE
    lines = [
        f'<link rel="canonical" href="{e(url)}">',
    ]
    if noindex:
        lines.append('<meta name="robots" content="noindex">')
    lines += [
        '<link rel="icon" href="/favicon.ico" sizes="48x48">',
        '<link rel="icon" href="/favicon.svg" type="image/svg+xml">',
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
        f'<meta name="theme-color" content="{THEME_COLOR}">',
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:site_name" content="{SITE_NAME}">',
        f'<meta property="og:locale" content="{locale}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:url" content="{e(url)}">',
        f'<meta property="og:image" content="{OG_IMAGE}">',
        f'<meta property="og:image:width" content="{w}">',
        f'<meta property="og:image:height" content="{h}">',
        f'<meta property="og:image:alt" content="{e(OG_IMAGE_ALT)}">',
    ]
    if published and og_type == "article":
        lines.append(f'<meta property="article:published_time" content="{published}">')
    if modified and og_type == "article":
        lines.append(f'<meta property="article:modified_time" content="{modified}">')
    lines += [
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(description)}">',
        f'<meta name="twitter:image" content="{OG_IMAGE}">',
    ]
    return "\n".join(lines)


class Lastmod:
    """Dates that move only when the content moves.

    A small JSON file next to the generated files keeps, per key, a hash of
    the content and the date it was first seen with that hash. Same hash:
    the stored date, whatever day it is and whatever git did (commits on
    another day, rebases, a dirty tree). New hash: today. So `--check` on a
    tree built and committed together never reports a difference, and the
    date a reader sees is the day the text last changed.

    The file is one of the build's outputs: it is written with the pages and
    compared by `--check` like them. `seed` is used once, for a key the file
    does not know yet (the first build after this was introduced)."""

    def __init__(self, path: Path, today: str | None = None):
        import datetime
        self.path = path
        self.today = today or datetime.date.today().isoformat()
        try:
            self.old = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.old = {}
        self.new: dict[str, dict[str, str]] = {}

    def date(self, key: str, content: str, seed: str | None = None) -> str:
        import hashlib
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        old = self.old.get(key)
        if old and old.get("sha256") == digest:
            date = old["date"]
        elif old is None and seed:
            date = seed
        else:
            date = self.today
        self.new[key] = {"sha256": digest, "date": date}
        return date

    def text(self) -> str:
        return json.dumps(self.new, indent=1, sort_keys=True) + "\n"


def git_date(path: Path) -> str | None:
    """Date (YYYY-MM-DD) of the last commit that touched `path`, or None.

    Only a seed for Lastmod now, used once for a page it does not know yet.
    A file with uncommitted changes counts as changed today."""
    try:
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", path.name],
            cwd=path.parent, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        if dirty:
            import datetime
            return datetime.date.today().isoformat()
        out = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", path.name],
            cwd=path.parent, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return out or None
