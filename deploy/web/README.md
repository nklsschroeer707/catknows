# The catknows.app pages

Standalone HTML, no dependencies, no build tooling on the host. Upload and done.

| File | Publish at | Source |
|---|---|---|
| `index.html` | `catknows.app/` | hand-written one-pager |
| `faq.html` | `catknows.app/faq` | `../FAQ.md` |
| `privacy.html` | `catknows.app/privacy` | `../PRIVACY.md` |
| `dpa.html` | `catknows.app/dpa` | `../DPA.md` |
| `legal.html` | `catknows.app/legal` | `../../LEGAL.md` |
| `impressum.html` | `catknows.app/impressum` | hand-written (German, §5 DDG) |
| `header-loop.mp4` | `catknows.app/media/…` | rendered clip, 1920×960 |
| `header-loop-mobile.mp4` | `catknows.app/media/…` | same clip, 1280×640 |
| `header-poster.jpg` | `catknows.app/media/…` | its first frame |
| `pages/<slug>.html` | `catknows.app/<slug>` | `content/**/*.md` via `build-pages.py` |
| `content/tools.md`, `content/tools/*.md` | `catknows.app/tools[/<tool>]` | `../../catknows/mcp_server.py` + `tool-notes/*.md` via `build-tools.py` |
| `sitemap.xml`, `llms.txt` | `catknows.app/…` | `build-pages.py` (never by hand) |
| `lastmod.json`, `content/tools/lastmod.json` | not served | `build-pages.py`, `build-tools.py`: content hash and date per page |
| `robots.txt` | `catknows.app/robots.txt` | hand-written |
| `favicon.ico/.svg`, `apple-touch-icon.png`, `icon-512.png` | `catknows.app/…` | `build-assets.py` |
| `og-image.jpg` | `catknows.app/media/og-image.jpg` | `build-assets.py og`, from `og-image.html` (not served) |

`index.html` is the landing page: the hero is one screen (the `.fold` wrapper
pins it to `100dvh`), with the clip running full-bleed behind the copy; below
it, on opaque ground, the "What can you ask it?" section with copyable example
questions. Fonts are embedded as `data:` URIs — no CDN,
and `font-src 'self' data:` in the Caddyfile is what lets them load at all.

**The clip loops across two stacked `<video>` elements**, not with the `loop`
attribute. It brightens ~17% from first frame to last, so it has no frame that
matches its own start: a plain loop jumped visibly (PSNR 20.5 dB against 44 dB
for an ordinary frame step), and playing it forward-then-reversed read as
exactly that. The idle copy starts underneath and the pair swap opacity over the
last 0.9s. Replacing the clip means re-checking that, not just dropping in a
file.

Media files are served by their own route (`/media/<name>`), an allowlist in
`dashboard.py` — the page route next to it only publishes the legal pages.
A new asset therefore needs an entry in `LANDING_MEDIA`, or it 404s.

The four generated pages (FAQ, privacy, DPA, legal) come from the Markdown,
which stays the source of truth. After editing any of it:

```bash
python3 deploy/web/build-legal.py
```

Then upload. Editing the HTML directly means the two drift, and a privacy policy
that contradicts its own source is worse than none.

`impressum.html` is written by hand: it is German-language boilerplate with no
Markdown counterpart, and its content is legally prescribed rather than derived.
That makes it the page every shared change has to be applied to twice — the cat
mark in the topbar lives in `MARK` in the generator and again, verbatim, here.

Two more assertions guard the generated pages, both from bugs that shipped: no
internal link may carry `.html`, and no entity may be double-escaped. The second
one is the subtler failure — a subtitle written as `&mdash;` gets escaped on the
way out and reaches the reader as the literal text `&mdash;`, which greps clean
and only shows up in a screenshot. Write literal characters in `PAGES`.

## Content pages (`content/` → `pages/`)

Guides, the `/skool-mcp` pillar and anything else with its own address are
Markdown files under `content/`, turned into static HTML by:

```bash
python3 deploy/web/build-pages.py           # writes pages/, sitemap.xml, llms.txt,
                                            # and the <head> block of index.html + impressum.html
python3 deploy/web/build-pages.py --check   # fails if anything on disk is out of date
```

Dates follow the text, not the calendar: `<lastmod>` of the hand-written and
legal pages and `updated:` of the generated tool pages come from
`lastmod.json` files, which keep a hash of each page's text and the day that
text first appeared (`site_meta.Lastmod`). Unchanged text keeps its date
whatever day it is, so `--check` on a tree that was built and committed
together never reports a difference; changed text gets today's date and
the changed `lastmod.json` makes `--check` ask for a rebuild. Commit the
`lastmod.json` files with the pages.

No dependencies, Python 3.10+. The build **refuses** a file that breaks the
contract below and names file and rule; nothing is half-written. Run
`build-legal.py` first when the legal Markdown changed, then `build-pages.py`.

### The contract for a content file

```markdown
---
slug: skool-mcp/claude          # address: catknows.app/skool-mcp/claude
title: "Connect Skool to Claude with MCP | catknows"   # <title>, max 60 chars
description: "…"                # meta description, max 155 chars, unique
h1: Connect Skool to Claude     # the page's only H1
updated: 2026-12-20             # YYYY-MM-DD: "Last updated", dateModified, <lastmod>
schema: howto                   # article | blogposting | howto | software | faq | none
label: Claude                   # optional: short name in breadcrumbs (default: h1)
published: 2026-12-20           # optional: datePublished (required for blogposting)
noindex: true                   # optional: not in sitemap/llms.txt, robots noindex
faq:                            # optional; required for schema: faq
  - q: Does it work on the free Claude plan?
    a: "Answer, plain text or inline Markdown."
---

Body in Markdown. Start at `##`; the H1 comes from `h1`.
```

- **slug**: lowercase words joined by `-`, segments by `/`; no leading or
  trailing slash, no dots, max 90 characters, unique. The first segment may not
  be a route that exists already (`faq`, `privacy`, `dpa`, `legal`,
  `impressum`, `auth`, `connect`, `media`, `session`, `index`, …). The file name
  does not matter, the slug does. A slug `a/b` gets `a` as a breadcrumb parent
  if a page with slug `a` exists.
- **title / description**: unique across all pages; the description may not
  repeat the title. Values with `:` or `#` need quotes.
- **schema**: `article` → TechArticle; `howto` → TechArticle + HowTo, whose
  steps are the first numbered list in the body (required); `blogposting` →
  BlogPosting with headline, datePublished (shown as "Published …" in the
  header), dateModified, the author spelled out (name, url, sameAs) and as
  image the post's first own picture (else the link-preview image); `software` → the
  SoftwareApplication from `site_meta.py`; `faq` → FAQPage from the `faq:`
  list; `none` → only the base graph. Every page also gets Organization,
  Person (Niklas Schröer as author), WebSite, WebPage with `dateModified` and a
  BreadcrumbList.
- **Body**: `##`–`######` headings (they get ids for `#anchors`), paragraphs,
  lists (nest by indenting), tables with a `|---|` row, fenced code blocks,
  `>` quotes, `---` rules, `[links](…)`, `![images](/media/…)`, `**bold**`,
  `*italic*`, `` `code` ``. Raw HTML is shown as text, never rendered.
  An own picture (`/media/…`) needs alt text; its width and height are read
  from the file, and the file needs an entry in `LANDING_MEDIA` like any
  other asset (JPEG, at most 1400 px wide and 200 KB, like the blog pictures).
  `<!-- comments -->` are dropped (notes for editors).
- **Links** are absolute (`/skool-mcp`, `/skool-mcp#setup`, `https://…`) or
  anchors (`#setup`). The build fails on an internal link to a page that does
  not exist, on an `#anchor` that is no `id` on the target page (generated
  pages as built, the hand-written and legal ones as on disk), and on a
  `/media/…` link the server does not serve (`LANDING_MEDIA`). Links to server
  routes (`/auth/login?register=1`, `/connect`, `/robots.txt`) are valid
  because `build-pages.py` reads the GET routes out of `catknows/dashboard.py`,
  not from a list of its own.
- **House rules the build checks** (on the source, comments included):
  "official" only plainly negated right in front of it ("not official", "no
  official", "not an official", "isn't official") or as "unofficial";
  "officially", "Official", "OFFICIAL" and "not only an official …" fail.
  "76 tools" only together with the 36 that are on without
  `CATKNOWS_ALLOW_WRITE`. No editor markers `TODO`, `FIXME`, `XXX`, `TBD` as
  whole words in any case, so prose writes "to-do". It cannot check
  competitor names or made-up numbers; that stays a review job.

Every generated page carries: title, description, canonical
`https://catknows.app/<slug>`, Open Graph and Twitter card (`og-image.jpg`),
JSON-LD, visible breadcrumbs, "Last updated … by Niklas Schröer", links to
`/` and `/skool-mcp`, and the legal footer. The shared head and JSON-LD live
in `site_meta.py`; the legal pages and the landing use the same module, so a
fact (price, licence) changes in one place.

`index.html` and `impressum.html` are still written by hand. `build-pages.py`
only rewrites the block between `<!-- seo:begin … -->` and `<!-- seo:end -->`
in their `<head>`, taking title and description from the page itself, so a new
landing title means: edit `index.html`, re-run the build.

## Tool pages (`/tools`, `/tools/<tool>`)

```bash
python3 deploy/web/build-tools.py           # writes content/tools.md + content/tools/*.md, prints the quality table
python3 deploy/web/build-tools.py --check   # fails if those files are out of date
python3 deploy/web/build-pages.py           # then as always
```

`build-tools.py` reads `catknows/mcp_server.py` with `ast` (no import, no
network): every `@mcp.tool()`, its parameters, whether it sits behind
`CATKNOWS_ALLOW_WRITE`, and the first sentence of its docstring. `/tools` lists
all of them in the groups of `GROUPS` in the script; a new tool that is in no
group fails the build, so the overview cannot fall behind the code.

A tool gets its own page only when `tool-notes/<tool_name>.md` exists. The note
is the page's own text, written by hand: `## params` (one line per parameter,
must match the code), `## why`, `## ask`, `## example` (made-up names, marked
as examples), `## limits`, `## faq` (2 or 3 `Q:`/`A:`), and front matter
`title`, `description`, `h1`, `related` (2 to 4 tools that have a page). Type,
default, read/write, write switch and "draft first" come from the code. Write
tools get the Skool terms line with the LEGAL.md link automatically.

The build refuses a page with fewer than 300 hand-written words, or whose text
shares 40 % or more of its 5-word shingles with the other tool pages (template
text and FAQ count), titles or descriptions that share a scaffold, and any
dash (— or –) in a note. Tools without a note get no page at all, not a
`noindex` one: /tools already serves readers, and a page with nothing but a
docstring is the thin page search engines punish. More pages = more notes,
one batch at a time.

Numbers a note states that the code decides (7 search hits, 30/300 calendar
characters, 200 rows, the 0.8 s pause in a pull, …) are listed in `CODE_FACTS`
in `build-tools.py`; the build fails when a note and the code disagree. Notes
kept back from publishing (too thin for now) sit in `tool-notes/held/`, which
the build does not read.

`test_tool_pages.py` compares /tools and every parameter table with what the
running server registers, and checks the quality bar and the refusals.

## Why HTML pages and not just the Markdown in the repo

Both the GDPR (art. 12(1): "easily accessible") and §5 DDG want these reachable
without effort. A file in a git directory is not that. The linking rule of thumb:
every page of the site carries a footer link to `/impressum` and `/privacy`,
reachable in one click from anywhere.

## Before publishing

The generator strips HTML comments, which is where the operator TODOs live, and
asserts no `TODO` survives into the output. That keeps a "fill in your address"
note off a live page — but it also means **an unresolved TODO becomes an invisible
omission** rather than a visible marker. Check the Markdown for open TODOs before
you upload, not the HTML:

```bash
grep -rn "TODO" deploy/PRIVACY.md deploy/DPA.md
```

At the time of writing, one is open: verifying the sub-processor agreements
(netcup signature, Scaleway acceptance) actually exist. The privacy policy claims
they do — make that true before the page goes up.

## How these are actually served

Not by a file server. Caddy proxies `catknows.app` to the dashboard app, and
`dashboard.py` publishes them by name from an allowlist: `/faq`, `/privacy`,
`/dpa`, `/legal`, `/impressum` — **extensionless**. `/privacy.html` is a 404.

That bit once: `build-legal.py` wrote `privacy.html` into every cross-reference,
so each link between the legal pages dead-ended on the live site while working
fine when opened from disk. The generator now asserts that no internal link
carries `.html` and that every page links home, so it cannot come back quietly.

Generated pages need no allowlist entry: `static_page` serves
`pages/<slug>.html` for any path matching the slug pattern (lowercase, `-`,
`/`, no dots), after checking the resolved file sits inside `pages/`. A path
with a trailing slash redirects (301) to the one without. `robots.txt`,
`sitemap.xml`, `llms.txt` and the icons are served by exact name from
`MACHINE_FILES`. The IndexNow key file `/<key>.txt` answers only when
`CATKNOWS_INDEXNOW_KEY` is set in `/etc/catknows/env` (8–128 of `a-zA-Z0-9-`);
the key never goes into the repo.

Two consequences when adding a page:

- a new *legal* page needs its name in `LEGAL_PAGES` in `dashboard.py`, a new
  machine file its name in `MACHINE_FILES`, and a new asset its filename in
  `LANDING_MEDIA` — otherwise it 404s; a new content page needs nothing but the
  build;
- `catknows/*.py` changes need `systemctl restart catknows-dashboard` on the
  box. Changing only files in this directory needs just a `git pull`.

The CSP lives in `deploy/Caddyfile`, and it is not incidental: the landing
embeds its fonts as `data:` URIs, which `font-src 'self' data:` is what permits.
Editing that file means copying it to `/etc/caddy/`, `caddy validate`, and
`systemctl reload caddy` — a `git pull` alone changes nothing.
