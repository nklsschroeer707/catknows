"""Self-check: the public pages of catknows.app, end to end through the app.

What must hold (search work, 2026-12-20):
* Every public address answers 200 with the right content type: the landing,
  the legal pages, the generated pages from deploy/web/content/, robots.txt,
  sitemap.xml, llms.txt, the icons, the link-preview image, and the IndexNow
  key file when (and only when) its key is set in the environment.
* Path tricks get a 404, never a file: "..", encoded "..", absolute paths,
  extensions, upper case, the pages/ directory itself, dot files.
* sitemap.xml lists exactly the indexable pages: the hand-written and legal
  ones plus every generated page without noindex. Nothing else.
* Every page has one <title>, one canonical (its own absolute address), one
  <h1>, Open Graph pointing at the same address, and JSON-LD that parses.
* The build refuses content that breaks the contract (description > 155,
  title > 60, bad slug, a second H1, dead internal link, "official" claim,
  "76 tools" without the 36) and exits non-zero.
* The landing's live numbers still get filled in (dashboard._fill_live).
* The files on disk are what the build produces (nobody forgot to run it).

Run: python test_site_pages.py    (no network, no pytest)
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "deploy" / "web"

tmp = tempfile.TemporaryDirectory()
NUMBERS = Path(tmp.name, "numbers.json")
NUMBERS.write_text(json.dumps({
    "date": "2026-12-01", "members": 4242, "signups": 12, "visitors": 100,
    "join_pct": 12, "rank": 999, "requests": 1234, "people": 7}))
os.environ["CATKNOWS_LIVE_NUMBERS"] = str(NUMBERS)
os.environ.pop("CATKNOWS_INDEXNOW_KEY", None)

from catknows import dashboard  # noqa: E402

_spec = importlib.util.spec_from_file_location("build_pages", WEB / "build-pages.py")
bp = importlib.util.module_from_spec(_spec)
sys.modules["build_pages"] = bp   # dataclasses look their module up here
_spec.loader.exec_module(bp)

checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    assert cond, msg


def get(path: str, method: str = "GET") -> tuple[int, dict, bytes]:
    """One request straight into the ASGI app, raw path as given (no client
    normalising '..' away first, which is the point of the traversal checks)."""
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "scheme": "http", "path": path,
        "raw_path": path.encode(), "root_path": "", "query_string": b"",
        "headers": [(b"host", b"catknows.app")],
        "server": ("catknows.app", 80), "client": ("127.0.0.1", 5555),
    }
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(dashboard.app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    headers = {k.decode().lower(): v.decode() for k, v in start["headers"]}
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], headers, body


pages = bp.load_all()
indexable = [p for p in pages if not p.noindex]
ok(pages, "no content pages found")

# -- every public address: 200 + content type -------------------------------------
expect = {
    "/": "text/html",
    "/faq": "text/html", "/privacy": "text/html", "/dpa": "text/html",
    "/legal": "text/html", "/impressum": "text/html",
    "/robots.txt": "text/plain", "/sitemap.xml": "application/xml",
    "/llms.txt": "text/plain", "/favicon.ico": "image/x-icon",
    "/favicon.svg": "image/svg+xml", "/apple-touch-icon.png": "image/png",
    "/icon-512.png": "image/png", "/media/og-image.jpg": "image/jpeg",
}
expect.update({f"/{p.slug}": "text/html" for p in pages})
for path, ctype in expect.items():
    status, headers, body = get(path)
    ok(status == 200, f"{path}: {status}")
    ok(headers.get("content-type", "").startswith(ctype),
       f"{path}: content-type {headers.get('content-type')!r}, want {ctype}")
    ok(body, f"{path}: empty body")
    if ctype.startswith("text/"):
        body.decode("utf-8")   # must be valid UTF-8
    h_status, _, h_body = get(path, "HEAD")
    ok(h_status == 200, f"HEAD {path}: {h_status}")  # uvicorn drops a HEAD body on the wire

for name in ("favicon.svg",):
    ET.fromstring((WEB / name).read_bytes())  # well-formed SVG
from struct import unpack  # noqa: E402
w, h = unpack(">II", (WEB / "icon-512.png").read_bytes()[16:24])
ok((w, h) == (512, 512), f"icon-512.png is {w}x{h}")
jpg = (WEB / "og-image.jpg").read_bytes()
sof = re.search(rb"\xff[\xc0\xc2]..\x08(..)(..)", jpg, re.S)
ok(sof and unpack(">HH", sof.group(1) + sof.group(2)) == (630, 1200),
   "og-image.jpg must be 1200x630")

# -- one address per page -----------------------------------------------------------
for p in pages:
    status, headers, _ = get(f"/{p.slug}/")
    ok(status == 301 and headers["location"] == f"/{p.slug}", f"/{p.slug}/: {status}")
status, headers, _ = get("/faq/")
ok(status == 301 and headers["location"] == "/faq", f"/faq/: {status}")
# Retired tool pages move for good to the page of the tool that took them in.
for old, new in dashboard.MOVED_PAGES.items():
    for path in (f"/{old}", f"/{old}/"):
        status, headers, _ = get(path)
        ok(status == 301 and headers["location"] == new, f"{path}: {status} {headers.get('location')}")
    ok(get(new)[0] == 200, f"{new}: the moved page's target must exist")
    ok(not (WEB / "pages" / f"{old}.html").exists(), f"{old}: moved, so no page of its own")

# -- path tricks: 404, never a file -------------------------------------------------
for bad in (
    "/../catknows/dashboard.py", "/..%2f..%2fetc%2fpasswd", "/%2e%2e/%2e%2e/etc/passwd",
    "/skool-mcp/../faq", "/skool-mcp/../../catknows/sessions.py", "//etc/passwd",
    "/etc/passwd", "/pages/skool-mcp", "/pages/skool-mcp.html", "/skool-mcp.html",
    "/faq.html", "/index", "/index.html", "/SKOOL-MCP", "/skool-mcp/nope",
    "/.git/config", "/deploy/web/index.html", "/content/skool-mcp", "/build-pages.py",
    "/site_meta.py", "/robots.txt/", "/sitemap.xml.bak", "/media/../index.html",
    "/media/site_meta.py", "/llms-full.txt", "/skool-mcp//claude", "/-skool",
    "/skool-mcp/claude/x", "/nonexistent",
):
    status, _, body = get(bad)
    ok(status == 404, f"{bad}: {status}, want 404")
    ok(b"import " not in body and b"root:" not in body, f"{bad}: leaked a file")

# -- very long paths: 404, never a 500 from "File name too long" ----------------------
for bad in ("/" + "a" * 2000, "/" + "a" * 256, "/skool-mcp/" + "b" * 300,
            "/" + "a" * 300 + "/", "/" + "-".join(["ab"] * 40)):
    status, _, _ = get(bad)
    ok(status == 404, f"long path ({len(bad)} chars): {status}, want 404")
from unittest import mock  # noqa: E402
with mock.patch.object(Path, "is_file", side_effect=OSError(36, "File name too long")):
    ok(dashboard._page_file("skool-mcp") is None, "_page_file must swallow OSError")
    ok(get("/skool-mcp")[0] == 404, "an OSError in the page route is a 404, not a 500")

# -- IndexNow key file: only with a key in the environment --------------------------
status, _, _ = get("/0123456789abcdef.txt")
ok(status == 404, "no key set, so no key file")
os.environ["CATKNOWS_INDEXNOW_KEY"] = "0123456789abcdef"
status, headers, body = get("/0123456789abcdef.txt")
ok(status == 200 and body == b"0123456789abcdef"
   and headers["content-type"].startswith("text/plain"), f"IndexNow key file: {status}")
ok(get("/fedcba9876543210.txt")[0] == 404, "a different key must 404")
os.environ["CATKNOWS_INDEXNOW_KEY"] = "../../etc/passwd"
ok(get("/../../etc/passwd.txt")[0] == 404, "a malformed key is ignored")
os.environ.pop("CATKNOWS_INDEXNOW_KEY")

# -- sitemap: exactly the indexable pages --------------------------------------------
ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
tree = ET.fromstring(get("/sitemap.xml")[2])
locs = [u.findtext("s:loc", namespaces=ns) for u in tree.findall("s:url", ns)]
want = {"https://catknows.app/"} | {f"https://catknows.app/{p}" for p in bp.LEGACY_PATHS} \
    | {p.url for p in indexable}
ok(len(locs) == len(set(locs)), "sitemap has duplicates")
ok(set(locs) == want, f"sitemap: extra {set(locs) - want}, missing {want - set(locs)}")
for p in pages:
    if p.noindex:
        ok(p.url not in locs, f"{p.slug} is noindex but in the sitemap")
for u in tree.findall("s:url", ns):
    lm = u.findtext("s:lastmod", namespaces=ns)
    ok(lm is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}", lm), f"lastmod {lm!r}")
    ok(u.find("s:priority", ns) is None and u.find("s:changefreq", ns) is None,
       "priority/changefreq are ignored by Google; leave them out")
for p in indexable:
    row = next(u for u in tree.findall("s:url", ns) if u.findtext("s:loc", namespaces=ns) == p.url)
    ok(row.findtext("s:lastmod", namespaces=ns) == p.updated, f"{p.slug}: lastmod != updated")

robots = get("/robots.txt")[2].decode()
ok("Sitemap: https://catknows.app/sitemap.xml" in robots, "robots.txt names the sitemap")
ok(not re.search(r"(?m)^Disallow:\s*/\s*$", robots), "robots.txt must not block the site")
llms = get("/llms.txt")[2].decode()
ok(llms.startswith("# catknows\n\n> "), "llms.txt: title then one-line summary")
for p in pages:
    ok((p.url in llms) == (not p.noindex), f"llms.txt and noindex disagree on {p.slug}")


# -- every page: one title, one canonical, one h1, OG, JSON-LD ----------------------
def head_checks(path: str, url: str, html_text: str, *, max_desc: int | None = 155):
    ok(len(re.findall(r"<title>", html_text)) == 1, f"{path}: not exactly one <title>")
    canon = re.findall(r'<link rel="canonical" href="([^"]+)">', html_text)
    ok(canon == [url], f"{path}: canonical {canon}, want [{url}]")
    ok(len(re.findall(r"<h1[ >]", html_text)) == 1, f"{path}: not exactly one <h1>")
    ok(re.findall(r'<meta property="og:url" content="([^"]+)">', html_text) == [url],
       f"{path}: og:url must equal canonical")
    for prop in ("og:title", "og:description", "og:image", "twitter:card"):
        ok(html_text.count(f'"{prop}"') == 1, f"{path}: {prop} missing or doubled")
    descs = re.findall(r'<meta name="description" content="([^"]*)">', html_text)
    ok(len(descs) == 1, f"{path}: {len(descs)} meta descriptions")
    if max_desc:
        import html as _h
        ok(len(_h.unescape(descs[0])) <= max_desc, f"{path}: description too long")
    blocks = re.findall(r'<script type="application/ld\+json">\n(.*?)\n</script>', html_text, re.S)
    ok(len(blocks) == 1, f"{path}: {len(blocks)} JSON-LD blocks")
    graph = json.loads(blocks[0])["@graph"]
    types = {n["@type"] for n in graph}
    ok({"Organization", "Person", "WebSite"} <= types, f"{path}: JSON-LD types {types}")
    return graph, types


for p in pages:
    text = get(f"/{p.slug}")[2].decode()
    graph, types = head_checks(f"/{p.slug}", p.url, text)
    ok("BreadcrumbList" in types, f"{p.slug}: no BreadcrumbList")
    ok('aria-label="Breadcrumb"' in text, f"{p.slug}: no visible breadcrumbs")
    ok("Last updated" in text and f'datetime="{p.updated}"' in text, f"{p.slug}: no Last updated")
    pg = next(n for n in graph if n["@id"] == f"{p.url}#page")
    ok(pg["dateModified"] == p.updated, f"{p.slug}: dateModified")
    ok(pg["author"] == {"@id": "https://catknows.app/#niklas"}, f"{p.slug}: author")
    ok('href="/"' in text, f"{p.slug}: no link home")
    ok(p.slug == "skool-mcp" or 'href="/skool-mcp"' in text, f"{p.slug}: no link to /skool-mcp")
    ok(('<meta name="robots" content="noindex">' in text) == p.noindex, f"{p.slug}: robots meta")
    ok(len(p.title) <= 60 and len(p.description) <= 155, f"{p.slug}: lengths")
    ok(".html" not in "".join(re.findall(r'href="(/[^"]*)"', text)), f"{p.slug}: .html link")
    # editor notes and their sources never reach the reader
    source = p.source.read_text(encoding="utf-8")
    ok("<!--" not in text and "--&gt;" not in text, f"{p.slug}: an HTML comment reached the page")
    for note in re.findall(r"<!--(.*?)-->", source, re.S):
        bit = note.strip()[:40]
        ok(not bit or bit not in text, f"{p.slug}: comment text {bit!r} on the page")
    ok("Draft." not in text, f"{p.slug}: still the draft placeholder")

# -- the Skool MCP pages (search work, 2026-12-20) ----------------------------------
by_slug = {p.slug: p for p in pages}
for slug in ("skool-mcp", "skool-api", "skool-mcp/claude", "skool-mcp/chatgpt",
             "skool-mcp/cursor", "skool-mcp/openclaw", "skool-mcp/free-open-source"):
    ok(slug in by_slug, f"page {slug} missing")
ok({p.slug for p in pages if p.noindex} == {"skool-mcp/openclaw"},
   f"noindex pages: {sorted(p.slug for p in pages if p.noindex)}")
pillar = get("/skool-mcp")[2].decode()
for anchor in ("is-a-skool-mcp-safe", "which-tools-does-the-skool-mcp-have"):
    ok(f'id="{anchor}"' in pillar, f"/skool-mcp has no #{anchor}")
for guide in ("claude", "chatgpt", "cursor", "openclaw", "free-open-source"):
    ok(f'href="/skool-mcp/{guide}"' in pillar, f"/skool-mcp does not link /skool-mcp/{guide}")


def crumb_names(path: str) -> list[str]:
    nav = re.search(r'<nav class="crumbs"[^>]*><ol>(.*?)</ol>', get(path)[2].decode(), re.S)[1]
    return [re.sub(r"<[^>]+>", "", li) for li in re.findall(r"<li[^>]*>(.*?)</li>", nav)]


ok(crumb_names("/skool-mcp/claude") == ["Home", "Skool MCP", "Claude"],
   f"crumbs /skool-mcp/claude: {crumb_names('/skool-mcp/claude')}")
ok(crumb_names("/tools/list-members") == ["Home", "Tools", "list_members"],
   f"crumbs /tools/list-members: {crumb_names('/tools/list-members')}")
for p in pages:   # the shared footer: Skool MCP, Tools, Guides, FAQ
    text = get(f"/{p.slug}")[2].decode()
    for href in ("/skool-mcp", "/tools", "/skool-mcp#how-to-set-up-a-skool-mcp", "/faq"):
        ok(f'href="{href}"' in text, f"{p.slug}: footer misses {href}")

# every page is at most two clicks from the landing page
def links_of(path: str) -> set[str]:
    return {h.split("#")[0].split("?")[0] or path
            for h in re.findall(r'href="(/[^"]*)"', get(path)[2].decode())}


one = links_of("/")
two = set().union(*(links_of(x) for x in one if x.strip("/") in by_slug))
for p in pages:
    ok(f"/{p.slug}" in one | two, f"/{p.slug} is more than two clicks from the landing page")

for path in ("/", "/faq", "/privacy", "/dpa", "/legal", "/impressum"):
    text = get(path)[2].decode()
    graph, types = head_checks(path, f"https://catknows.app{path}" if path != "/" else
                               "https://catknows.app/", text)
home = get("/")[2].decode()
ok("SoftwareApplication" in {n["@type"] for n in json.loads(re.search(
    r'<script type="application/ld\+json">\n(.*?)\n</script>', home, re.S)[1])["@graph"]},
   "landing page: no SoftwareApplication")

# -- the full SoftwareApplication only on / and /skool-mcp, facts visible there ---------
APP = "https://catknows.app/#app"
for path in ["/", "/faq", "/privacy", "/impressum"] + [f"/{p.slug}" for p in pages]:
    text = get(path)[2].decode()
    graph = json.loads(re.search(r'<script type="application/ld\+json">\n(.*?)\n</script>',
                                 text, re.S)[1])["@graph"]
    apps = [n for n in graph if n["@type"] == "SoftwareApplication"]
    if path in ("/", "/skool-mcp"):
        ok(len(apps) == 1 and apps[0]["@id"] == APP and apps[0].get("offers"),
           f"{path}: wants the one full SoftwareApplication")
        seen = bp.visible_text(text)
        ok("MIT" in seen and "$7" in seen and "$77" in seen,
           f"{path}: licence and prices in JSON-LD must be visible")
    else:
        ok(not apps, f"{path}: repeats the SoftwareApplication, should only point at {APP}")
        if path.startswith(("/skool-", "/tools")):
            ok(any(n.get("about") == {"@id": APP} for n in graph),
               f"{path}: should point at the app by @id (about)")

# -- the landing's live numbers still work ---------------------------------------
ok('<span data-live="members">4,242</span>' in home, "live numbers not filled in")
ok('<time data-live="date" datetime="2026-12-01">1 December 2026</time>' in home, "live date")
raw = (WEB / "index.html").read_text()
ok(len(dashboard._LIVE_SPAN.findall(raw)) == 7, "data-live markers changed")
ok(home.count(bp.SEO_BEGIN) == 1, "seo block doubled on the landing page")
ok(len(re.findall(r'data-live="', raw)) == 8, "the 8 data-live markers (7 numbers + date) stay")
ok("<title>Skool MCP server for Claude, ChatGPT &amp; more | catknows</title>" in home, "landing title")
ok(re.search(r"<h1>[^<]*<em>This Skool MCP starts free\.</em></h1>", home), "landing H1")
for href in ("/skool-mcp", "/skool-api", "/tools", "/faq"):
    ok(f'href="{href}"' in home, f"landing page does not link {href}")

# -- the build refuses broken content ---------------------------------------------
GOOD = """---
slug: {slug}
title: "{title}"
description: "{desc}"
h1: A page
updated: 2026-12-01
schema: {schema}
{extra}---

{body}
"""


def page_src(slug="test-page", title="A test page", desc="A description of the test page.",
             schema="article", extra="", body="Some text, [home](/)."):
    return GOOD.format(slug=slug, title=title, desc=desc, schema=schema, extra=extra, body=body)


def refuses(src: str, why: str, *more: str):
    with tempfile.TemporaryDirectory() as d:
        Path(d, "a.md").write_text(src)
        for n, extra_src in enumerate(more):
            Path(d, f"b{n}.md").write_text(extra_src)
        try:
            bp.build(Path(d))
        except bp.ContentError:
            ok(True, why)
            return
    ok(False, f"build accepted: {why}")


with tempfile.TemporaryDirectory() as d:   # the good one builds
    Path(d, "a.md").write_text(page_src(extra="faq:\n  - q: Is it free?\n    a: Yes, **on your computer**.\n",
                                        body="## Steps\n\n1. One\n2. Two\n\n| a | b |\n|---|---|\n| `x<y` | [faq](/test-page#steps) |\n\nSee [`get_x` **tool**](/faq).\n\n```bash\necho '<b>'\n```\n\n<script>alert(1)</script>"))
    built = bp.build(Path(d))
    out = built[bp.PAGES_OUT / "test-page.html"]
    ok("<script>alert" not in out and "&lt;script&gt;" in out, "raw HTML must be escaped")
    ok("<code>x&lt;y</code>" in out and "echo &#x27;&lt;b&gt;&#x27;" in out, "code escaped")
    ok('<a href="/test-page#steps">faq</a>' in out, "internal link with anchor")
    ok('<a href="/faq"><code>get_x</code> <strong>tool</strong></a>' in out, "code inside a link label")
    ok('<h2 id="steps">Steps</h2>' in out, "heading ids")
    ok("<strong>on your computer</strong>" in out and "Is it free?" in out, "faq visible")
    sm = built[bp.HERE / "sitemap.xml"]
    ok("<url><loc>https://catknows.app/test-page</loc><lastmod>2026-12-01</lastmod></url>" in sm,
       "an indexable page goes into the sitemap with its updated date")
    ok("https://catknows.app/test-page" in built[bp.HERE / "llms.txt"], "and into llms.txt")
    Path(d, "b.md").write_text(page_src(slug="test-page/child", title="Child page",
                                        desc="The child page.", schema="howto",
                                        extra="noindex: true\n", body="1. Do this\n2. Then that"))
    built = bp.build(Path(d))
    child = built[bp.PAGES_OUT / "test-page" / "child.html"]
    ok('<li><a href="/test-page">A page</a></li>' in child, "parent page in the breadcrumbs")
    ok("test-page/child" not in built[bp.HERE / "sitemap.xml"], "noindex child not in sitemap")
    g = json.loads(re.search(r'ld\+json">\n(.*?)\n</script>', child, re.S)[1])["@graph"]
    howto = next(n for n in g if n["@type"] == "HowTo")
    ok([s_["text"] for s_ in howto["step"]] == ["Do this", "Then that"], "HowTo steps")
    crumbs = next(n for n in g if n["@type"] == "BreadcrumbList")["itemListElement"]
    ok([c["item"] for c in crumbs] == ["https://catknows.app/", "https://catknows.app/test-page",
                                       "https://catknows.app/test-page/child"], "BreadcrumbList")

# HowTo steps survive code blocks between them; a new list starting at 1 is not a step
with tempfile.TemporaryDirectory() as d:
    Path(d, "a.md").write_text(page_src(schema="howto", body=(
        "Intro.\n\n## Way 1\n\n1. Open the app.\n2. Click **Add**.\n3. Paste this:\n\n"
        "```text\nhttps://mcp.catknows.app/mcp\n```\n\n4. Click `Connect`.\n\n"
        "```json\n{\"a\": 1}\n```\n\nA note between.\n\n5. Ask a question.\n\n"
        "## Way 2\n\n1. Something else.\n2. And more.\n\n6. Not a step either.")))
    page_html = bp.build(Path(d))[bp.PAGES_OUT / "test-page.html"]
    g = json.loads(re.search(r'ld\+json">\n(.*?)\n</script>', page_html, re.S)[1])["@graph"]
    steps = [s_["text"] for s_ in next(n for n in g if n["@type"] == "HowTo")["step"]]
    ok(steps == ["Open the app.", "Click Add.", "Paste this:", "Click Connect.",
                 "Ask a question."], f"HowTo steps across code blocks: {steps}")
    ok('<ol start="4">' in page_html and '<ol start="5">' in page_html,
       "a list that resumes after a code block keeps its numbers")

refuses(page_src(desc="x" * 156), "description over 155")
refuses(page_src(title="x" * 61), "title over 60")
refuses(page_src(slug="../etc"), "slug with ..")
refuses(page_src(slug="/skool-mcp"), "slug with leading slash")
refuses(page_src(slug="Skool-MCP"), "slug with capitals")
refuses(page_src(slug="faq"), "slug taken by a legal page")
refuses(page_src(slug="auth/login"), "slug taken by a route")
refuses(page_src(schema="blog"), "unknown schema")
refuses(page_src(schema="faq"), "schema faq without questions")
refuses(page_src(schema="howto"), "schema howto without steps")
refuses(page_src(body="# Second H1\n\ntext"), "a second H1")
refuses(page_src(body="See [x](/no-such-page)."), "dead internal link")
refuses(page_src(body="See [x](other.md)."), "relative link")
refuses(page_src(body="The official Skool MCP server."), "official claim")
refuses(page_src(body="It has 76 tools."), "76 tools without the 36")
refuses(page_src(slug="skool-mcp", body="No licence named here, $7 or $77."),
        "the pillar's JSON-LD names MIT, so the page must show it")
refuses(page_src(extra="color: red\n"), "unknown front matter field")
refuses(page_src().replace("updated: 2026-12-01", "updated: 2999-01-01"), "future date")
refuses(page_src().replace("h1: A page\n", ""), "missing h1")
refuses(page_src(), "duplicate slug", page_src(title="Other", desc="Other description."))
refuses(page_src(), "duplicate description", page_src(slug="other", title="Other"))
for claim in ("It is not only an official partner.", "OFFICIALLY the best.",
              "Officially supported.", "The OFFICIAL server.", "Official Skool tool.",
              "No, it is official.", "Not affiliated, but official.", "an official-looking app"):
    refuses(page_src(body=claim), f"official claim: {claim!r}")
for marker in ("todo write this", "TODO", "Todo: fix", "FIXME later", "xxx", "TBD.",
               "<!-- todo: hidden in a comment -->"):
    refuses(page_src(body=f"Text. {marker}"), f"editor marker: {marker!r}")
refuses(page_src(body="See [x](/faq#gibtsnicht)."), "dead anchor on another page")
refuses(page_src(body="See [x](#gibtsnicht)."), "dead anchor on the same page")
refuses(page_src(body="See [x](/test-page#gibtsnicht)."), "dead anchor via own path")
refuses(page_src(body="See [x](/media/../etc/passwd)."), "media link outside the allowlist")
refuses(page_src(body="See [x](/media/nope.mp4)."), "media link to a missing file")
refuses(page_src(body="See [x](/session/delete)."), "POST-only route is no link target")
refuses(page_src(body="See [x](/auth/nope)."), "unknown route under /auth")
with tempfile.TemporaryDirectory() as d:   # allowed phrasing passes
    Path(d, "a.md").write_text(page_src(body=(
        "## Setup\n\ncatknows is not an official Skool product. Skool has no official API. "
        "It's not official. It isn't official. It isn’t an official app. "
        "Unofficial, too. UNOFFICIAL. Keep a to-do list. 76 tools with "
        "CATKNOWS_ALLOW_WRITE=1, 36 without. [up](#setup), [login](/auth/login?register=1), "
        "[home](/), [image](/media/og-image.jpg), [privacy](/privacy), [dpa](/dpa), "
        "[faq](/faq), [robots](/robots.txt), [connect](/connect).")))
    bp.build(Path(d))
    ok(True, "allowed phrasing and real link targets")

# -- the blog: /blog, /blog/<slug>, BlogPosting that matches the visible page ---------
for slug in ("blog", "blog/rebuild-99-skool-tool", "blog/skool-mcp-update-skills"):
    ok(slug in by_slug, f"page {slug} missing")
blog_index = get("/blog")[2].decode()
for p in pages:
    if p.slug.startswith("blog/"):
        ok(f'href="/{p.slug}"' in blog_index, f"/blog does not list /{p.slug}")
        ok(f'href="/{p.slug}"' in pillar, f"/skool-mcp does not link /{p.slug}")
        ok(p.schema == "blogposting", f"{p.slug}: blog posts use schema blogposting")
for p in pages:
    if p.schema != "blogposting":
        continue
    text = get(f"/{p.slug}")[2].decode()
    graph = json.loads(re.search(r'ld\+json">\n(.*?)\n</script>', text, re.S)[1])["@graph"]
    posts = [n for n in graph if n["@type"] == "BlogPosting"]
    ok(len(posts) == 1, f"{p.slug}: {len(posts)} BlogPosting nodes")
    post = posts[0]
    seen = bp.visible_text(text)
    ok(post["headline"] == p.h1 and f"<h1>{p.h1}</h1>".replace("&", "&amp;") in text,
       f"{p.slug}: headline is not the visible H1")
    ok(post["datePublished"] == p.published and f'Published <time datetime="{p.published}">' in text,
       f"{p.slug}: datePublished not shown")
    ok(post["dateModified"] == p.updated, f"{p.slug}: dateModified")
    ok(post["author"]["name"] == "Niklas Schröer" and post["author"]["url"].startswith("https://")
       and post["author"]["sameAs"] and "Niklas Schröer" in seen, f"{p.slug}: author")
    ok(f'<meta property="article:published_time" content="{p.published}">' in text,
       f"{p.slug}: article:published_time")
    img = post["image"]
    ok(isinstance(img, dict) and img["url"].startswith("https://catknows.app/media/"),
       f"{p.slug}: image should be the post's own picture")
    src = img["url"].removeprefix("https://catknows.app")
    tag = re.search(rf'<img src="{re.escape(src)}"[^>]*>', text)
    ok(tag and f'width="{img["width"]}" height="{img["height"]}"' in tag[0]
       and 'alt=""' not in tag[0], f"{p.slug}: <img> without alt or size")
    status, headers, body = get(src)
    ok(status == 200 and headers["content-type"] == "image/jpeg" and len(body) <= 200_000,
       f"{src}: {status}, {headers.get('content-type')}, {len(body)} bytes")
    ok(bp.image_size(WEB / src.removeprefix("/media/"))[0] <= 1400, f"{src}: wider than 1400")
    ok(seen.count("About the author") == 1, f"{p.slug}: author box missing or doubled")
    ok("Skool's terms may forbid automated access, and using catknows could put your "
       "account at risk." in seen, f"{p.slug}: the Skool terms sentence is missing")
    ok("—" not in seen and "–" not in seen, f"{p.slug}: a dash on the page")

refuses(page_src(schema="blogposting"), "blogposting without published")
refuses(page_src(body="![](/media/og-image.jpg)"), "own image without alt text")
with tempfile.TemporaryDirectory() as d:
    Path(d, "a.md").write_text(page_src(schema="blogposting", extra="published: 2026-11-30\n",
                                        body="Text.\n\n![The preview](/media/og-image.jpg)"))
    out = bp.build(Path(d))[bp.PAGES_OUT / "test-page.html"]
    ok('alt="The preview" width="1200" height="630"' in out, "image size read from the file")
    g = json.loads(re.search(r'ld\+json">\n(.*?)\n</script>', out, re.S)[1])["@graph"]
    post = next(n for n in g if n["@type"] == "BlogPosting")
    ok(post["image"]["url"] == "https://catknows.app/media/og-image.jpg"
       and post["datePublished"] == "2026-11-30", "BlogPosting image and date")

# main() exits non-zero on a bad page
with tempfile.TemporaryDirectory() as d:
    Path(d, "a.md").write_text(page_src(desc="x" * 200))
    saved, bp.CONTENT = bp.CONTENT, Path(d)
    try:
        ok(bp.main(["--check"]) == 1, "main() must fail on bad content")
    finally:
        bp.CONTENT = saved

# -- what is on disk is what the build makes -------------------------------------
ok(bp.main(["--check"]) == 0, "deploy/web is out of date: run python3 deploy/web/build-pages.py")

# -- the logo's class belongs to the logo --------------------------------------
# 30.12.2026: the comparison table reused ".mark" and shrank the logo to 18px on
# every generated page.
for f in sorted((WEB / "pages").rglob("*.html")):
    html = f.read_text()
    ok(html.count(".mark svg {") == 1, f"{f.name}: .mark svg is styled twice, the logo shrinks")
    ok('<span class="mark' not in html, f"{f.name}: .mark used for something other than the logo")

# -- lastmod follows the content, not the calendar or git ---------------------------
_Lastmod = bp.site_meta.Lastmod
with mock.patch.object(bp.site_meta, "Lastmod", lambda path: _Lastmod(path, today="2099-01-01")):
    ok(bp.main(["--check"]) == 0, "--check must not depend on today's date")
with tempfile.TemporaryDirectory() as d:
    lm = _Lastmod(Path(d, "lastmod.json"), today="2030-05-05")
    ok(lm.date("/x", "text one", seed="2020-01-01") == "2020-01-01", "seed for a new key")
    Path(d, "lastmod.json").write_text(lm.text())
    same = _Lastmod(Path(d, "lastmod.json"), today="2031-01-01")
    ok(same.date("/x", "text one", seed="1999-01-01") == "2020-01-01", "same text keeps its date")
    moved = _Lastmod(Path(d, "lastmod.json"), today="2031-01-01")
    ok(moved.date("/x", "text two", seed="1999-01-01") == "2031-01-01", "changed text gets today")
    ok(moved.text() != lm.text(), "and the manifest changes with it, so --check notices")
sm = (WEB / "sitemap.xml").read_text()
ok("<lastmod>2099" not in sm, "no lastmod from the future")

print(f"site pages self-check OK ({checks} checks, {len(pages)} generated pages, "
      f"{len(indexable)} indexable)")
