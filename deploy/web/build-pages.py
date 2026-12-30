#!/usr/bin/env python3
"""Turn deploy/web/content/**/*.md into static pages for catknows.app.

    python3 deploy/web/build-pages.py           # build, write, check
    python3 deploy/web/build-pages.py --check   # build in memory, fail if the
                                                # files on disk are out of date

Writes:
    deploy/web/pages/<slug>.html    one per content file (slug may nest: a/b/c)
    deploy/web/sitemap.xml          every indexable page, generated and hand-written
    deploy/web/llms.txt             the same list, for AI agents
    deploy/web/index.html           only the block between the seo:begin/end
    deploy/web/impressum.html       markers in <head> (canonical, OG, JSON-LD)

The server (catknows/dashboard.py) serves pages/<slug>.html at /<slug>, and
robots/sitemap/llms by exact name. It never reads the Markdown.

No dependencies: front matter and Markdown are parsed by the small readers
below, which accept exactly what the content contract in README.md allows and
refuse the rest with a message naming file and problem. A build that fails is
the point: a page with a 170-character description or a dead internal link
must not reach the site quietly.
"""

from __future__ import annotations

import ast
import datetime as dt
import html
import importlib.util
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPLOY = HERE.parent
REPO = DEPLOY.parent
CONTENT = HERE / "content"
PAGES_OUT = HERE / "pages"

sys.path.insert(0, str(HERE))
import site_meta  # noqa: E402

# The look (style, cat mark) is build-legal.py's, so every sub-page matches.
_spec = importlib.util.spec_from_file_location("build_legal", HERE / "build-legal.py")
build_legal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_legal)

TITLE_MAX = 60
DESCRIPTION_MAX = 155
SCHEMAS = ("article", "blogposting", "howto", "software", "faq", "none")
REQUIRED = ("slug", "title", "description", "h1", "updated", "schema")
OPTIONAL = ("faq", "noindex", "label", "published")

SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*")

# Hand-written and legal pages the server already publishes: (path, source of
# its content for <lastmod>, page name for llms.txt, one line for llms.txt).
LEGACY = [
    ("", HERE / "index.html", "catknows, the Skool MCP server",
     "what it does, prices, live numbers from the catknows community"),
    ("faq", DEPLOY / "FAQ.md", "FAQ",
     "what to ask, what it can't do, what it costs, where your password goes"),
    ("privacy", DEPLOY / "PRIVACY.md", "Privacy policy", ""),
    ("dpa", DEPLOY / "DPA.md", "Data processing agreement", ""),
    ("legal", REPO / "LEGAL.md", "Legal and responsible use", ""),
    ("impressum", HERE / "impressum.html", "Imprint", ""),
]
LEGACY_PATHS = {p for p, *_ in LEGACY if p}

# First path segments a page may not take: the dashboard's own routes, the
# machine files and the legal pages. A slug here would be shadowed or shadow.
RESERVED = LEGACY_PATHS | {
    "index", "auth", "connect", "media", "session", "pages", "content",
    "bg", "robots", "sitemap", "llms", "favicon", "apple-touch-icon", "icon-512",
    "well-known",
}

# Paths that are not pages but are fine to link to come from the server itself
# (server_routes below reads its Route table), so they cannot drift.
DASHBOARD = REPO / "catknows" / "dashboard.py"


class ContentError(ValueError):
    """A content file breaks the contract. The message names file and rule."""


# -- front matter ----------------------------------------------------------------

def _scalar(raw: str, where: str):
    raw = raw.strip()
    if raw in ("true", "false"):
        return raw == "true"
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        inner = raw[1:-1]
        if raw[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        else:
            inner = inner.replace("''", "'")
        return inner
    if raw.startswith(("[", "{", "|", ">", "&", "*", "!")):
        raise ContentError(f"{where}: YAML feature not supported here: {raw[:20]!r} "
                           "(quote the value if it is text)")
    return raw


def parse_front_matter(text: str, where: str) -> tuple[dict, str]:
    """`---` block of `key: value` lines plus an optional `faq:` list of q/a.

    A deliberate subset of YAML: scalars (quoted or bare), true/false, and one
    list of mappings. Anything else is an error rather than a guess."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ContentError(f"{where}: must start with a '---' front matter block")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ContentError(f"{where}: front matter is not closed with '---'") from None

    meta: dict = {}
    i = 1
    while i < end:
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([a-z_][a-z0-9_]*):(.*)$", line)
        if not m:
            raise ContentError(f"{where}: line {i + 1}: expected 'key: value', got {line!r}")
        key, rest = m.group(1), m.group(2).strip()
        if key in meta:
            raise ContentError(f"{where}: '{key}' appears twice")
        if key not in REQUIRED + OPTIONAL:
            raise ContentError(f"{where}: unknown field '{key}' "
                               f"(allowed: {', '.join(REQUIRED + OPTIONAL)})")
        if key == "faq":
            if rest:
                raise ContentError(f"{where}: 'faq:' takes a list on the following lines")
            items: list[dict] = []
            i += 1
            while i < end and (lines[i].startswith((" ", "\t", "-")) or not lines[i].strip()):
                item_line = lines[i]
                if not item_line.strip():
                    i += 1
                    continue
                mi = re.match(r"^\s*-\s+([qa]):(.*)$", item_line)
                mc = re.match(r"^\s+([qa]):(.*)$", item_line)
                if mi:
                    items.append({mi.group(1): _scalar(mi.group(2), where)})
                elif mc and items:
                    if mc.group(1) in items[-1]:
                        raise ContentError(f"{where}: faq item has '{mc.group(1)}' twice")
                    items[-1][mc.group(1)] = _scalar(mc.group(2), where)
                else:
                    raise ContentError(f"{where}: line {i + 1}: faq entries are "
                                       f"'- q: ...' followed by '  a: ...'")
                i += 1
            meta["faq"] = items
            continue
        meta[key] = _scalar(rest, where)
        i += 1
    return meta, "\n".join(lines[end + 1:])


# -- markdown --------------------------------------------------------------------

_CODE = re.compile(r"`([^`]+)`")
_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_AUTOLINK = re.compile(r"&lt;(https?://[^\s&]+)&gt;")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![*\w])\*([^*\s][^*]*?)\*(?![*\w])|(?<![\w])_([^_\s][^_]*?)_(?![\w])")
_SLOT = re.compile(r"\x00(\d+)\x00")


@dataclass
class Rendered:
    html: str
    links: list[str] = field(default_factory=list)
    headings: list[tuple[int, str, str]] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)   # first ordered list, as text
    images: list[tuple[str, str, int, int]] = field(default_factory=list)  # src, alt, w, h


def _check_href(href: str, where: str) -> str:
    if href.startswith(("https://", "http://", "mailto:", "#")):
        return href
    if href.startswith("/") and not href.startswith("//"):
        return href
    raise ContentError(f"{where}: link {href!r} must be absolute ('/skool-mcp', "
                       f"'https://…') or an anchor ('#setup')")


class Markdown:
    """The Markdown the content contract allows: headings 2-6, paragraphs,
    lists (nested by indent), tables, fenced code, blockquotes, rules, links,
    images, **bold**, *italic*, `code`. Raw HTML is escaped, never passed
    through; HTML comments are dropped (notes for editors)."""

    def __init__(self, where: str):
        self.where = where
        self.out = Rendered("")
        self._ids: dict[str, int] = {}
        self._steps_closed = False

    # inline
    def inline(self, text: str) -> str:
        slots: list[str] = []

        def stash(s: str) -> str:
            slots.append(s)
            return f"\x00{len(slots) - 1}\x00"

        text = _CODE.sub(lambda m: stash(f"<code>{html.escape(m.group(1))}</code>"), text)

        def image(m: re.Match) -> str:
            src = _check_href(m.group(2), self.where)
            self.out.links.append(src)
            alt = m.group(1).strip()
            size = ""
            if src.startswith("/media/"):
                # Our own pictures: alt text is required, and width/height come
                # from the file, so the page does not jump while it loads.
                if not alt:
                    raise ContentError(f"{self.where}: image {src!r} needs alt text")
                dims = image_size(HERE / src.removeprefix("/media/"))
                if dims:
                    self.out.images.append((src, alt, *dims))
                    size = f'width="{dims[0]}" height="{dims[1]}" '
            return stash(f'<img src="{html.escape(src)}" alt="{html.escape(alt)}" '
                         f'{size}loading="lazy">')

        text = _IMAGE.sub(image, text)

        def link(m: re.Match) -> str:
            href = _check_href(m.group(2), self.where)
            self.out.links.append(href)
            # The label may already hold slots (`code` is stashed first), so it
            # is formatted here rather than by a fresh inline() with its own
            # slots; the loop at the end resolves the nested ones.
            label = html.escape(m.group(1), quote=False)
            label = _BOLD.sub(r"<strong>\1</strong>", label)
            label = _ITALIC.sub(lambda i: f"<em>{i.group(1) or i.group(2)}</em>", label)
            return stash(f'<a href="{html.escape(href)}">{label}</a>')

        text = _LINK.sub(link, text)
        text = html.escape(text, quote=False)

        def auto(m: re.Match) -> str:
            href = html.unescape(m.group(1))
            self.out.links.append(href)
            return f'<a href="{html.escape(href)}">{m.group(1)}</a>'

        text = _AUTOLINK.sub(auto, text)
        text = _BOLD.sub(r"<strong>\1</strong>", text)
        text = _ITALIC.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)
        while _SLOT.search(text):
            text = _SLOT.sub(lambda m: slots[int(m.group(1))], text)
        return text

    def _id(self, text: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", html.unescape(re.sub(r"<[^>]+>", "", text)).lower()).strip("-") or "section"
        n = self._ids.get(base, 0)
        self._ids[base] = n + 1
        return base if n == 0 else f"{base}-{n + 1}"

    # blocks
    def convert(self, md: str) -> Rendered:
        md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
        lines = md.replace("\t", "    ").split("\n")
        parts: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if not stripped:
                i += 1
                continue
            if stripped.startswith("```"):
                lang = stripped[3:].strip()
                block = []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith("```"):
                    block.append(lines[i])
                    i += 1
                if i >= len(lines):
                    raise ContentError(f"{self.where}: code block opened with ``` is never closed")
                i += 1
                cls = f' class="language-{html.escape(lang)}"' if re.fullmatch(r"[\w+-]+", lang or "-") and lang else ""
                parts.append(f"<pre><code{cls}>{html.escape(chr(10).join(block))}</code></pre>")
                continue
            m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
            if m:
                level = len(m.group(1))
                if level == 1:
                    raise ContentError(f"{self.where}: '# {m.group(2)}' — the page's only H1 "
                                       "comes from the front matter field h1; start at '##'")
                inner = self.inline(m.group(2))
                hid = self._id(inner)
                self.out.headings.append((level, hid, inner))
                parts.append(f'<h{level} id="{hid}">{inner}</h{level}>')
                i += 1
                continue
            if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
                parts.append("<hr>")
                i += 1
                continue
            if stripped.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(lines[i].strip())
                    i += 1
                parts.append(self.table(rows))
                continue
            if stripped.startswith(">"):
                block = []
                while i < len(lines) and lines[i].strip().startswith(">"):
                    block.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                inner = Markdown(self.where)
                inner._ids = self._ids
                r = inner.convert("\n".join(block))
                self.out.links += r.links
                parts.append(f"<blockquote>{r.html}</blockquote>")
                continue
            if re.match(r"^\s*([-*+]|\d+\.)\s+", line):
                html_list, i = self.list_block(lines, i)
                parts.append(html_list)
                continue
            para = [stripped]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(
                r"^\s*(#{1,6}\s|\||>|```|([-*+]|\d+\.)\s|(-{3,}|\*{3,})\s*$)", lines[i]
            ):
                para.append(lines[i].strip())
                i += 1
            parts.append(f"<p>{self.inline(' '.join(para))}</p>")
        self.out.html = "\n".join(parts)
        return self.out

    def table(self, rows: list[str]) -> str:
        cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
        if len(cells) < 2 or not all(re.fullmatch(r":?-{3,}:?", c) for c in cells[1]):
            raise ContentError(f"{self.where}: a table needs a header row and a '|---|' separator")
        head, body = cells[0], cells[2:]
        if any(c[:1] in ("✓", "✗") for r in body for c in r):
            return self.compare_table(head, body)
        out = ['<div class="tablewrap"><table>', "<thead><tr>"]
        out += [f"<th>{self.inline(c)}</th>" for c in head]
        out.append("</tr></thead><tbody>")
        for row in body:
            if len(row) != len(head):
                raise ContentError(f"{self.where}: table row has {len(row)} cells, "
                                   f"header has {len(head)}: {row}")
            out.append("<tr>" + "".join(
                f'<td data-label="{html.escape(_plain(h), quote=True)}">{self.inline(c)}</td>'
                if h else f"<td>{self.inline(c)}</td>"
                for h, c in zip(head, row)) + "</tr>")
        out.append("</tbody></table></div>")
        return "".join(out)

    def compare_table(self, head: list[str], body: list[list[str]]) -> str:
        """Yes/no table: a cell is ✓ or ✗. The last column is ours and stands out.
        The mark differs in shape and colour, and screen readers get a word."""
        marks = {"✓": ("yes", "Yes", "M5 12.5l4.5 4.5L19 7.5"),
                 "✗": ("no", "No", "M7 7l10 10M17 7L7 17")}
        out = ['<table class="cmp"><thead><tr>']
        out += [f'<th scope="col">{self.inline(c)}</th>' for c in head]
        out.append("</tr></thead><tbody>")
        for row in body:
            if len(row) != len(head) or any(c not in marks for c in row[1:]):
                raise ContentError(f"{self.where}: a ✓/✗ table needs one ✓ or ✗ "
                                   f"per column after the first: {row}")
            out.append(f'<tr><th scope="row">{self.inline(row[0])}</th>')
            for c in row[1:]:
                cls, word, path = marks[c]
                out.append(f'<td><span class="mark {cls}"><svg viewBox="0 0 24 24" '
                           f'aria-hidden="true"><path d="{path}"/></svg>'
                           f'<span class="sr">{word}</span></span></td>')
            out.append("</tr>")
        out.append("</tbody></table>")
        return "".join(out)

    def list_block(self, lines: list[str], i: int) -> tuple[str, int]:
        first = re.match(r"^(\s*)([-*+]|\d+\.)\s+", lines[i])
        indent = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        items: list[list[str]] = []   # each: [text, nested html...]
        texts: list[str] = []
        while i < len(lines):
            line = lines[i]
            m = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", line)
            if m and len(m.group(1)) == indent and m.group(2)[0].isdigit() == ordered:
                items.append([m.group(3).strip()])
                texts.append(m.group(3).strip())
                i += 1
            elif m and len(m.group(1)) > indent and items:
                nested, i = self.list_block(lines, i)
                items[-1].append(nested)
            elif line.strip() and items and len(line) - len(line.lstrip()) > indent and not m:
                items[-1][0] += " " + line.strip()   # continuation line
                texts[-1] += " " + line.strip()
                i += 1
            elif not line.strip() and i + 1 < len(lines) and re.match(
                    rf"^\s{{{indent}}}([-*+]|\d+\.)\s+|^\s{{{indent + 1},}}\S", lines[i + 1]):
                i += 1   # loose list: blank line between items
            else:
                break
        tag = "ol" if ordered else "ul"
        start = int(first.group(2)[:-1]) if ordered else 1
        if ordered and indent == 0 and not self._steps_closed:
            # The steps are the first numbered list. A code block between two
            # steps ends the Markdown list, so a list that picks the numbering
            # up again ("4." after "3.") is the same list and its items are
            # steps too; any other numbered list closes the steps.
            if not self.out.steps or start == len(self.out.steps) + 1:
                self.out.steps += [_plain(t) for t in texts]
            else:
                self._steps_closed = True
        body = "".join(
            "<li>" + self.inline(it[0]) + "".join(it[1:]) + "</li>" for it in items)
        attr = f' start="{start}"' if start != 1 else ""
        return f"<{tag}{attr}>{body}</{tag}>", i


def image_size(path: Path) -> tuple[int, int] | None:
    """(width, height) of a PNG or JPEG, read from its header; None when the
    file is missing or neither (check_links reports a missing /media/ file)."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                return None
            marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2):
                return (int.from_bytes(data[i + 7:i + 9], "big"),
                        int.from_bytes(data[i + 5:i + 7], "big"))
            i += 2 + length
    return None


def _plain(md_inline: str) -> str:
    """Inline Markdown to plain text (for JSON-LD)."""
    t = _CODE.sub(r"\1", md_inline)
    t = _IMAGE.sub(r"\1", t)
    t = _LINK.sub(r"\1", t)
    t = re.sub(r"\*\*|__|(?<!\w)[*_]|[*_](?!\w)", "", t)
    return re.sub(r"\s+", " ", t).strip()


# -- pages -----------------------------------------------------------------------

@dataclass
class Page:
    source: Path
    slug: str
    title: str
    description: str
    h1: str
    updated: str
    schema: str
    noindex: bool = False
    label: str = ""
    published: str = ""
    faq: list[dict] = field(default_factory=list)
    body: Rendered | None = None

    @property
    def url(self) -> str:
        return site_meta.url_for(self.slug)

    @property
    def out(self) -> Path:
        return PAGES_OUT / f"{self.slug}.html"


def _date(value, field_name: str, where: str) -> str:
    try:
        d = dt.date.fromisoformat(str(value))
    except ValueError:
        raise ContentError(f"{where}: {field_name} must be YYYY-MM-DD, got {value!r}") from None
    if d > dt.date.today():
        raise ContentError(f"{where}: {field_name} {d} is in the future")
    return d.isoformat()


# "official" may only appear plainly negated, right in front of it: "not
# official", "no official", "not an official", "isn't official" (or the word
# "unofficial", which never matches \bofficial). Anything in between ("not
# only an official partner") or any other form ("officially", "OFFICIAL",
# "Official") is refused: a negation further away does not negate the claim.
_OFFICIAL = re.compile(r"(?i)\bofficial\w*")
_NEGATED = re.compile(r"(?i)\b(?:not|no|isn['’]t|is\s+not)\s+(?:an?\s+)?$")
# Editor markers, whole words in any case. Prose writes "to-do", which these
# never match; "todo list" is refused on purpose, a false alarm costs one word.
_MARKER = re.compile(r"(?i)\b(?:todo|todos|fixme|xxx|tbd)\b")


def _lint_claims(text: str, where: str) -> None:
    """House rules for public text that a build can check. Runs on the source,
    HTML comments included: a TODO hidden in a comment is still a TODO."""
    for m in _OFFICIAL.finditer(text):
        before = text[max(0, m.start() - 24):m.start()]
        if m.group(0) == "official" and _NEGATED.search(before):
            continue
        raise ContentError(f"{where}: says {m.group(0)!r} "
                           f"({text[max(0, m.start() - 30):m.end() + 20]!r}). catknows is "
                           "independent and unofficial; only 'not official', 'no official', "
                           "'not an official', 'isn't official' or 'unofficial' are allowed")
    if re.search(r"\b76\s+(MCP\s+)?tools\b", text) and not (
            "36" in text and re.search(r"CATKNOWS_ALLOW_WRITE|write", text, re.I)):
        raise ContentError(f"{where}: mentions 76 tools without saying that 36 are on "
                           "without the write switch (CATKNOWS_ALLOW_WRITE)")
    if m := _MARKER.search(text):
        raise ContentError(f"{where}: contains the editor marker {m.group(0)!r} "
                           "(write 'to-do' in prose)")


def load(path: Path) -> Page:
    where = str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"), where)
    missing = [k for k in REQUIRED if not str(meta.get(k, "")).strip()]
    if missing:
        raise ContentError(f"{where}: missing field(s): {', '.join(missing)}")
    slug = str(meta["slug"]).strip()
    if not SLUG_RE.fullmatch(slug):
        raise ContentError(f"{where}: slug {slug!r} must be lowercase words joined by '-', "
                           "segments by '/', no leading or trailing slash")
    if slug.split("/")[0] in RESERVED:
        raise ContentError(f"{where}: slug {slug!r} collides with an existing route")
    if len(slug) > 90:
        raise ContentError(f"{where}: slug is longer than 90 characters")
    title, desc = str(meta["title"]).strip(), str(meta["description"]).strip()
    if len(title) > TITLE_MAX:
        raise ContentError(f"{where}: title is {len(title)} characters, max {TITLE_MAX}: {title!r}")
    if len(desc) > DESCRIPTION_MAX:
        raise ContentError(f"{where}: description is {len(desc)} characters, "
                           f"max {DESCRIPTION_MAX}")
    if desc == title:
        raise ContentError(f"{where}: description repeats the title")
    schema = str(meta["schema"]).strip()
    if schema not in SCHEMAS:
        raise ContentError(f"{where}: schema must be one of {', '.join(SCHEMAS)}, got {schema!r}")
    for k in ("noindex",):
        if k in meta and not isinstance(meta[k], bool):
            raise ContentError(f"{where}: {k} must be true or false")
    faq = meta.get("faq", [])
    for n, item in enumerate(faq, 1):
        if set(item) != {"q", "a"} or not all(str(v).strip() for v in item.values()):
            raise ContentError(f"{where}: faq item {n} needs both q and a")
    if schema == "faq" and not faq:
        raise ContentError(f"{where}: schema faq needs a faq: list")
    page = Page(
        source=path, slug=slug, title=title, description=desc, h1=str(meta["h1"]).strip(),
        updated=_date(meta["updated"], "updated", where), schema=schema,
        noindex=bool(meta.get("noindex", False)), label=str(meta.get("label", "")).strip(),
        published=_date(meta["published"], "published", where) if meta.get("published") else "",
        faq=faq,
    )
    page.body = Markdown(where).convert(body)
    if not page.body.html.strip() and not faq:
        raise ContentError(f"{where}: the page has no body text")
    if schema == "blogposting" and not page.published:
        raise ContentError(f"{where}: schema blogposting needs published: (datePublished)")
    if schema == "howto" and not page.body.steps:
        raise ContentError(f"{where}: schema howto needs a numbered list (the steps)")
    _lint_claims("\n".join([title, desc, page.h1, body] +
                           [f"{x['q']} {x['a']}" for x in faq]), where)
    return page


def load_all(content: Path = CONTENT) -> list[Page]:
    pages = [load(p) for p in sorted(content.rglob("*.md")) if p.name != "README.md"]
    seen: dict[str, Path] = {}
    for kind in ("slug", "title", "description"):
        seen = {}
        for p in pages:
            v = getattr(p, kind)
            if v in seen:
                raise ContentError(f"{p.source.name} and {seen[v].name} share the same {kind}: {v!r}")
            seen[v] = p.source
    return pages


# -- rendering -------------------------------------------------------------------

PAGE_STYLE = build_legal.STYLE + """
.crumbs { font-family: var(--mono); font-size: 0.78rem; color: var(--dim);
          margin: -8px 0 18px; }
.crumbs ol { list-style: none; margin: 0; display: flex; flex-wrap: wrap; gap: 4px 0; }
.crumbs li { margin: 0; font-size: inherit; color: var(--dim); }
.crumbs li + li::before { content: "/"; margin: 0 8px; color: var(--muted); }
.crumbs a { color: var(--dim); text-decoration: none; }
.crumbs a:hover { color: var(--ink); text-decoration: underline; }
.crumbs [aria-current] { color: var(--ink); }
.card img { max-width: 100%; height: auto; border-radius: 8px; }
.card li > ul, .card li > ol { margin-top: 8px; }
.more { display: flex; flex-wrap: wrap; gap: 8px 18px; }
/* Inline code: little side padding, so a comma after it does not look detached. */
.card code { padding: 1px 3px; }
.card pre code { padding: 0; }
/* Narrow screens: every table row becomes a block, each cell labelled with its
   column header, so nothing needs a sideways swipe. */
@media (max-width: 640px) {
  .tablewrap { overflow-x: visible; }
  .card { padding: 20px 16px; }
  table, tbody, tr, td { display: block; width: 100%; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden;
          clip-path: inset(50%); }
  tr { border: 1px solid var(--line); border-radius: 8px; margin-bottom: 12px;
       overflow: hidden; }
  td { border: 0; border-top: 1px solid var(--line); padding: 8px 12px;
       overflow-wrap: anywhere; }
  td:first-child { border-top: 0; background: #221F1C; font-weight: 600; }
  td[data-label]::before { content: attr(data-label); display: block;
       font-family: var(--mono); font-size: 0.74rem; color: var(--dim);
       margin-bottom: 3px; }
  td:first-child[data-label]::before { display: none; }
}
/* Yes/no comparison: stays a three-column table on phones too. */
.card table.cmp { display: table; width: 100%; table-layout: fixed;
                  border-collapse: separate; border-spacing: 0; margin: 18px 0 22px; }
.cmp thead { display: table-header-group; position: static; clip-path: none; }
.cmp tbody { display: table-row-group; }
.cmp tr { display: table-row; border: 0; }
.cmp th, .cmp td { display: table-cell; width: auto; border: 0; background: none;
                   border-bottom: 1px solid var(--line); padding: 13px 8px;
                   vertical-align: middle; text-align: center; }
.cmp th:first-child { width: 48%; text-align: left; padding-left: 0; }
.cmp thead th { font-size: 0.86rem; line-height: 1.3; color: var(--dim);
                font-weight: 600; vertical-align: bottom; }
.cmp tbody th { color: var(--ink); font-weight: 500; font-size: 0.96rem; line-height: 1.4; }
.cmp tr > :last-child { background: rgba(255, 92, 138, 0.08);
                        border-left: 1px solid rgba(255, 92, 138, 0.35);
                        border-right: 1px solid rgba(255, 92, 138, 0.35); }
.cmp thead th:last-child { color: var(--ink); font-size: 0.95rem; padding-left: 2px; padding-right: 2px; font-weight: 700;
                           border-top: 3px solid var(--brand); border-radius: 10px 10px 0 0; }
.cmp tbody tr:last-child > * { border-bottom: 0; }
.cmp tbody tr:last-child > :last-child { border-bottom: 1px solid rgba(255, 92, 138, 0.35);
                                         border-radius: 0 0 10px 10px; }
@media (max-width: 350px) { .cmp thead th:last-child { font-size: 0.8rem; } }
.mark { display: inline-flex; align-items: center; justify-content: center;
        width: 30px; height: 30px; border-radius: 50%; }
.mark svg { width: 18px; height: 18px; fill: none; stroke: currentColor;
            stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
.mark.yes { color: #6EE7A0; background: rgba(74, 222, 128, 0.16); }
.mark.no { color: #8F8983; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden;
      clip-path: inset(50%); white-space: nowrap; }
"""


def _crumbs(page: Page, by_slug: dict[str, Page]) -> list[tuple[str, str]]:
    """Home, every parent that exists as a page, then this page."""
    out = [("Home", site_meta.url_for(""))]
    parts = page.slug.split("/")
    for n in range(1, len(parts)):
        parent = by_slug.get("/".join(parts[:n]))
        if parent:
            out.append((parent.label or parent.h1, parent.url))
    out.append((page.label or page.h1, page.url))
    return out


def _nice_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B')} {d.year}"


SOFTWARE_PAGES = {"skool-mcp"}   # plus the landing page (handwritten_heads)


def visible_text(page_html: str) -> str:
    """What a reader sees: no head, scripts, styles, comments or tags."""
    t = re.sub(r"<head>.*?</head>|<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->",
               " ", page_html, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def check_software_facts(page_html: str, name: str) -> None:
    """The SoftwareApplication node may only state what the page shows. The
    licence and both prices are the facts most likely to drift."""
    seen = visible_text(page_html)
    for fact, why in (("MIT", "the licence"), ("$7", "the monthly price"),
                      ("$77", "the yearly price"), ("25 free requests", "the free plan")):
        if fact not in seen:
            raise ContentError(f"{name}: JSON-LD states {why} ({fact}), the page never shows it")


def _jsonld_nodes(page: Page, crumbs: list[tuple[str, str]]) -> list[dict]:
    url = page.url
    nodes = [site_meta.ORG, site_meta.PERSON, site_meta.WEBSITE]
    page_type = "FAQPage" if page.schema == "faq" else "WebPage"
    extra: dict = {"author": {"@id": site_meta.PERSON_ID}}
    if page.published:
        extra["datePublished"] = page.published
    if page.schema == "faq":
        extra["mainEntity"] = [
            {"@type": "Question", "name": _plain(x["q"]),
             "acceptedAnswer": {"@type": "Answer", "text": _plain(x["a"])}}
            for x in page.faq
        ]
    nodes.append(site_meta.webpage(url, page.title, page.description, modified=page.updated,
                                   page_type=page_type,
                                   about_app=page.schema == "software" or page.slug in SOFTWARE_PAGES,
                                   extra=extra))
    nodes.append(site_meta.breadcrumb(url, crumbs))
    if page.schema in ("article", "howto"):
        art = {
            "@type": "TechArticle", "@id": f"{url}#article", "headline": page.h1,
            "description": page.description, "inLanguage": "en",
            "author": {"@id": site_meta.PERSON_ID}, "publisher": {"@id": site_meta.ORG_ID},
            "dateModified": page.updated, "mainEntityOfPage": {"@id": f"{url}#page"},
            "image": site_meta.OG_IMAGE, "about": {"@id": site_meta.APP_ID},
        }
        if page.published:
            art["datePublished"] = page.published
        nodes.append(art)
    if page.schema == "blogposting":
        # A blog post: author spelled out (name, url, sameAs) for readers of
        # this node alone; image is the post's first own picture, else the
        # link-preview image. Every value is visible on the page.
        first = page.body.images[0] if page.body.images else None
        nodes.append({
            "@type": "BlogPosting", "@id": f"{url}#article", "headline": page.h1,
            "description": page.description, "inLanguage": "en",
            "datePublished": page.published, "dateModified": page.updated,
            "author": {"@type": "Person", "@id": site_meta.PERSON_ID,
                       "name": site_meta.AUTHOR, "url": site_meta.PERSON["url"],
                       "sameAs": site_meta.PERSON["sameAs"]},
            "publisher": {"@id": site_meta.ORG_ID},
            "mainEntityOfPage": {"@id": f"{url}#page"},
            "image": ({"@type": "ImageObject", "url": site_meta.ORIGIN + first[0],
                       "width": first[2], "height": first[3], "caption": first[1]}
                      if first else site_meta.OG_IMAGE),
            "about": {"@id": site_meta.APP_ID},
        })
    if page.schema == "howto":
        nodes.append({
            "@type": "HowTo", "@id": f"{url}#howto", "name": page.h1,
            "description": page.description, "dateModified": page.updated,
            "step": [{"@type": "HowToStep", "position": n, "text": s}
                     for n, s in enumerate(page.body.steps, 1)],
        })
    # The full SoftwareApplication lives on the landing page and the pillar
    # only; every other page points at it by @id (about), never repeats it.
    if page.slug in SOFTWARE_PAGES:
        nodes.append(site_meta.SOFTWARE)
    return nodes


FOOT = ('<a href="/skool-mcp">Skool MCP</a><a href="/tools">Tools</a>'
        '<a href="/skool-mcp#how-to-set-up-a-skool-mcp">Guides</a><a href="/faq">FAQ</a><a href="/privacy">Privacy Policy</a>'
        '<a href="/dpa">Data Processing Agreement</a><a href="/legal">Legal &amp; Responsible Use</a>'
        '<a href="/impressum">Imprint</a>')


def render(page: Page, by_slug: dict[str, Page]) -> str:
    e = html.escape
    crumbs = _crumbs(page, by_slug)
    crumb_html = "".join(
        f'<li aria-current="page">{e(name)}</li>' if n == len(crumbs) - 1
        else f'<li><a href="{e(url.removeprefix(site_meta.ORIGIN) or "/")}">{e(name)}</a></li>'
        for n, (name, url) in enumerate(crumbs))
    faq_html = ""
    if page.faq:
        md = Markdown(str(page.source))
        md._ids = {}
        qa = "\n".join(f'<h3 id="{md._id(md.inline(x["q"]))}">{md.inline(x["q"])}</h3>\n'
                       f'<p>{md.inline(x["a"])}</p>' for x in page.faq)
        page.body.links += md.out.links
        faq_html = f'\n  <section class="card" aria-labelledby="questions">\n<h2 id="questions">Questions</h2>\n{qa}\n  </section>'
    published = (f'Published <time datetime="{page.published}">{_nice_date(page.published)}'
                 f'</time> &middot; ' if page.published else "")
    hub = "" if page.slug == "skool-mcp" else '<a class="back" href="/skool-mcp">Skool MCP overview &rarr;</a>'
    head = "\n".join([
        f"<title>{e(page.title)}</title>",
        f'<meta name="description" content="{e(page.description)}">',
        site_meta.head_tags(url=page.url, title=page.title, description=page.description,
                            og_type="article", noindex=page.noindex, modified=page.updated,
                            published=page.published or None),
        site_meta.jsonld(_jsonld_nodes(page, crumbs)),
    ])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
{head}
<style>{PAGE_STYLE}</style>
</head>
<body>
<div class="container">
  <div class="topbar">
    {build_legal.MARK}
    <a class="home" href="/">&larr; Back to catknows.app</a>
  </div>
  <nav class="crumbs" aria-label="Breadcrumb"><ol>{crumb_html}</ol></nav>
  <div class="header">
    <h1>{e(page.h1)}</h1>
    <p>{published}Last updated <time datetime="{page.updated}">{_nice_date(page.updated)}</time> &middot; by {e(site_meta.AUTHOR)}</p>
  </div>
  <article class="card">
{page.body.html}
  </article>{faq_html}
  <div class="more">
    <a class="back" href="/">&larr; catknows.app</a>
    {hub}
  </div>
  <div class="foot">
    {FOOT}
  </div>
</div>
</body>
</html>
"""


# -- sitemap, llms.txt, hand-written heads -------------------------------------

LASTMOD = HERE / "lastmod.json"


def legacy_lastmod(lm: site_meta.Lastmod) -> dict[str, str]:
    """{path: date} for the hand-written and legal pages: the day their
    source text last changed (the seo block in <head> does not count, the
    build writes it)."""
    out = {}
    for path, source, *_ in LEGACY:
        if not source.exists():
            continue
        text = _SEO_BLOCK.sub("", source.read_text(encoding="utf-8"))
        out[path] = lm.date(f"/{path}", text, seed=site_meta.git_date(source))
    return out


def sitemap(pages: list[Page], lastmods: dict[str, str] | None = None) -> str:
    lastmods = lastmods or {}
    rows = []
    for path, source, *_ in LEGACY:
        lastmod = lastmods.get(path)
        lm = f"<lastmod>{lastmod}</lastmod>" if lastmod else ""
        rows.append(f"  <url><loc>{site_meta.url_for(path)}</loc>{lm}</url>")
    for p in pages:
        if not p.noindex:
            rows.append(f"  <url><loc>{p.url}</loc><lastmod>{p.updated}</lastmod></url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n")


LLMS_INTRO = """# catknows

> catknows is an open-source MCP server that connects your Skool account to AI apps such as Claude, ChatGPT, Gemini and Meta AI. You ask about your communities, members, posts, comments, DMs, Classroom and Discovery rank in plain language. Free to run on your own computer (MIT licence), or hosted in Germany with 25 free requests a month and unlimited for $7 a month. Independent and unofficial, not affiliated with Skool.

Author: Niklas Schröer. Source code: https://github.com/nklsschroeer707/catknows
"""


def llms_txt(pages: list[Page]) -> str:
    out = [LLMS_INTRO, "## Start here"]
    for path, _, name, line in LEGACY[:2]:
        out.append(f"- [{name}]({site_meta.url_for(path)}): {line}")
    indexable = [p for p in pages if not p.noindex]
    if indexable:
        out += ["", "## Guides"]
        out += [f"- [{p.title}]({p.url}): {p.description}" for p in indexable]
    out += ["", "## Trust and legal"]
    for path, _, name, _ in LEGACY[2:]:
        out.append(f"- [{name}]({site_meta.url_for(path)})")
    out += ["", "## Optional",
            f"- [GitHub repository]({site_meta.REPO_URL}): code, issues, install steps",
            f"- [catknows community on Skool]({site_meta.COMMUNITY_URL}): where users share what they build with it",
            "- MCP endpoint for hosted accounts: https://mcp.catknows.app/mcp (sign-in required)",
            ""]
    return "\n".join(out)


SEO_BEGIN = "<!-- seo:begin (written by deploy/web/build-pages.py; edit there, not here) -->"
SEO_END = "<!-- seo:end -->"
_SEO_BLOCK = re.compile(re.escape(SEO_BEGIN) + r".*?" + re.escape(SEO_END) + r"\n?", re.S)


def _head_value(page_html: str, pattern: str, what: str, name: str) -> str:
    m = re.search(pattern, page_html, re.S)
    if not m:
        raise ContentError(f"{name}: no {what} found in <head>")
    return html.unescape(m.group(1)).strip()


def inject_head(page_html: str, name: str, block: str) -> str:
    """Put `block` between the seo markers, right after the description meta
    (or after <title> where there is none). Idempotent."""
    page_html = _SEO_BLOCK.sub("", page_html)
    wrapped = f"{SEO_BEGIN}\n{block}\n{SEO_END}\n"
    m = (re.search(r'<meta name="description"[^>]*>\n', page_html)
         or re.search(r"</title>\n", page_html))
    if not m:
        raise ContentError(f"{name}: cannot find where to put the head block")
    return page_html[:m.end()] + wrapped + page_html[m.end():]


def handwritten_heads() -> dict[Path, str]:
    """index.html and impressum.html: title and description stay as written
    by hand; this only adds what is derived from them."""
    out = {}
    index = (HERE / "index.html").read_text(encoding="utf-8")
    check_software_facts(index, "index.html")
    title = _head_value(index, r"<title>(.*?)</title>", "<title>", "index.html")
    desc = _head_value(index, r'<meta name="description" content="([^"]*)"', "description", "index.html")
    home = site_meta.url_for("")
    nodes = [site_meta.ORG, site_meta.PERSON, site_meta.WEBSITE, site_meta.SOFTWARE,
             site_meta.webpage(home, title, desc, about_app=True, has_breadcrumb=False)]
    out[HERE / "index.html"] = inject_head(index, "index.html", "\n".join([
        site_meta.head_tags(url=home, title=title, description=desc),
        site_meta.jsonld(nodes)]))

    imp = (HERE / "impressum.html").read_text(encoding="utf-8")
    title = _head_value(imp, r"<title>(.*?)</title>", "<title>", "impressum.html")
    desc = ("Impressum von catknows nach § 5 DDG: Anbieter Niklas Schröer, "
            "Kontakt und Verantwortlicher für den Inhalt.")
    url = site_meta.url_for("impressum")
    crumbs = [("catknows", home), ("Impressum", url)]
    nodes = [site_meta.ORG, site_meta.PERSON, site_meta.WEBSITE,
             site_meta.webpage(url, title, desc, lang="de"), site_meta.breadcrumb(url, crumbs)]
    has_desc = '<meta name="description"' in _SEO_BLOCK.sub("", imp)
    out[HERE / "impressum.html"] = inject_head(imp, "impressum.html", "\n".join(
        ([] if has_desc else [f'<meta name="description" content="{html.escape(desc)}">'])
        + [site_meta.head_tags(url=url, title=title, description=desc, locale="de_DE"),
           site_meta.jsonld(nodes)]))
    return out


# -- build -----------------------------------------------------------------------

def server_routes(dashboard: Path = DASHBOARD) -> tuple[set[str], set[str]]:
    """What catknows/dashboard.py really answers to on GET, read with ast (no
    import): the fixed Route paths and MACHINE_FILES, and the LANDING_MEDIA
    names under /media/. So a link to /auth/login is valid because the route
    exists, not because a list here says so."""
    tree = ast.parse(dashboard.read_text(encoding="utf-8"))
    paths: set[str] = set()
    media: set[str] = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Route"
                and node.args and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str) and "{" not in node.args[0].value):
            methods = next((k.value for k in node.keywords if k.arg == "methods"), None)
            if methods is not None and "GET" not in ast.literal_eval(methods):
                continue
            paths.add(node.args[0].value)
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(
                node.targets[0], ast.Name):
            name = node.targets[0].id
            if name == "MACHINE_FILES" and isinstance(node.value, ast.Dict):
                paths |= {f"/{k.value}" for k in node.value.keys}
            if name == "LANDING_MEDIA":
                media |= {c.value for c in ast.walk(node.value)
                          if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    return paths, media


def known_targets(pages: list[Page]) -> set[str]:
    routes, _ = server_routes()
    return ({"/"} | {f"/{p}" for p in LEGACY_PATHS} | {f"/{p.slug}" for p in pages} | routes)


_ID = re.compile(r'\bid="([^"]+)"')


def page_anchors(files: dict[Path, str], pages: list[Page]) -> dict[str, set[str]]:
    """{path: ids on that page} for the generated pages (as built now) and
    the hand-written and legal ones (as on disk)."""
    out = {f"/{p.slug}": set(_ID.findall(files[p.out])) for p in pages}
    for path, *_ in LEGACY:
        f = HERE / f"{path or 'index'}.html"
        out[f"/{path}"] = set(_ID.findall(f.read_text(encoding="utf-8"))) if f.exists() else set()
    return out


def check_links(pages: list[Page], files: dict[Path, str]) -> None:
    """Every internal link goes to a page or route that exists, every #anchor
    to an id on that page, every /media/ link to a file the server serves."""
    targets = known_targets(pages)
    _, media = server_routes()
    anchors = page_anchors(files, pages)
    for p in pages:
        for href in p.body.links:
            if href.startswith("#"):
                if href[1:] not in anchors[f"/{p.slug}"]:
                    raise ContentError(f"{p.source.name}: link to {href!r}, no such id on this page")
                continue
            if not href.startswith("/"):
                continue
            rest, _, frag = href.partition("#")
            path = rest.split("?")[0]
            if path.startswith("/media/"):
                name = path.removeprefix("/media/")
                if name not in media or not (HERE / name).is_file():
                    raise ContentError(f"{p.source.name}: link to {href!r}, which the server "
                                       "does not serve (LANDING_MEDIA in dashboard.py)")
                continue
            if path not in targets:
                raise ContentError(f"{p.source.name}: link to {href!r}, which is no page on the site")
            if frag:
                if path not in anchors:
                    raise ContentError(f"{p.source.name}: link to {href!r}, an anchor on a "
                                       "page this build cannot see")
                if frag not in anchors[path]:
                    raise ContentError(f"{p.source.name}: link to {href!r}, no id "
                                       f"{frag!r} on {path}")


def build(content: Path = CONTENT) -> dict[Path, str]:
    """Everything this script writes, as {path: text}. Raises ContentError."""
    pages = load_all(content)
    by_slug = {p.slug: p for p in pages}
    files: dict[Path, str] = {}
    for p in pages:
        files[p.out] = render(p, by_slug)
        if p.slug in SOFTWARE_PAGES:
            check_software_facts(files[p.out], p.source.name)
    check_links(pages, files)
    lm = site_meta.Lastmod(LASTMOD)
    files[HERE / "sitemap.xml"] = sitemap(pages, legacy_lastmod(lm))
    files[LASTMOD] = lm.text()
    files[HERE / "llms.txt"] = llms_txt(pages)
    files.update(handwritten_heads())
    return files


def main(argv: list[str]) -> int:
    try:
        files = build(CONTENT)
    except ContentError as err:
        print(f"build-pages: {err}", file=sys.stderr)
        return 1
    if "--check" in argv:
        stale = [str(p.relative_to(REPO)) for p, text in files.items()
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        on_disk = set(PAGES_OUT.rglob("*.html")) if PAGES_OUT.exists() else set()
        stale += [f"{p.relative_to(REPO)} (no source)" for p in on_disk - set(files)]
        if stale:
            print("build-pages: out of date, run python3 deploy/web/build-pages.py:\n  "
                  + "\n  ".join(stale), file=sys.stderr)
            return 1
        print(f"build-pages: {len(files)} files up to date")
        return 0
    # Pages whose source is gone must go too, or they stay published.
    if PAGES_OUT.exists():
        for old in PAGES_OUT.rglob("*.html"):
            if old not in files:
                old.unlink()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if PAGES_OUT.exists():   # drop directories left empty by removed pages
        for d in sorted(PAGES_OUT.rglob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
    n = sum(1 for p in files if p.is_relative_to(PAGES_OUT))
    print(f"build-pages: {n} pages, sitemap.xml, llms.txt, heads of index.html and impressum.html")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
