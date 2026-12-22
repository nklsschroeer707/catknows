<!-- mcp-name: io.github.nklsschroeer707/catknows -->
<div align="center">

<img src="https://raw.githubusercontent.com/nklsschroeer707/catknows/main/docs/assets/Logo%20Square.png" alt="catknows" width="280">

# `catknows.` The Skool MCP server

### ▸ Your Skool data, in your AI ◂

```text
Skool has no API. catknows is the one.
  members · posts · comments · likes · DMs · leaderboards
  → straight into Claude, ChatGPT, Cursor — or a vault, or raw JSON
  now you can finally talk to your own data.
  no subscription · no middleman · you own it.
  ᓚᘏᗢ
```

`#skool` &nbsp;·&nbsp; `#mcp` &nbsp;·&nbsp; `#open-source` &nbsp;·&nbsp; `#free-forever` &nbsp;·&nbsp; `#own-your-data`

[![License: MIT](https://img.shields.io/badge/License-MIT-22c55e.svg?style=flat-square)](https://github.com/nklsschroeer707/catknows/blob/main/LICENSE)
[![Price](https://img.shields.io/badge/price-%240%20forever-22c55e.svg?style=flat-square)](#why-its-free)
[![Python](https://img.shields.io/badge/python-3.10+-3776AB.svg?style=flat-square&logo=python&logoColor=white)](https://github.com/nklsschroeer707/catknows/blob/main/pyproject.toml)
[![Playwright](https://img.shields.io/badge/playwright-driven-2EAD33.svg?style=flat-square&logo=playwright&logoColor=white)](https://playwright.dev)
[![Platform](https://img.shields.io/badge/macOS%20·%20Linux%20·%20Windows-lightgrey.svg?style=flat-square)](#quick-start)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-ff69b4.svg?style=flat-square)](#contributing)
[![Skool community](https://img.shields.io/badge/Skool-visit%20us%20here-DF1A1A.svg?style=flat-square)](https://www.skool.com/cat-knows-1423/about)

**Stop paying to read your own Skool data. catknows is the bridge between Skool and every AI tool — pull your members, posts, comments, DMs and the discovery leaderboard straight into Claude, ChatGPT or Cursor, into a clean Obsidian vault or raw JSON — and let your AI route it on to Notion & friends. Now you can finally talk to your own data. Free, open source, yours.**

<br>

New here? The [step-by-step guide](https://catknows.app/skool-mcp) gets you set up, and the [full tool list](https://catknows.app/tools) shows everything your AI can do.

### ▸ [**Join the community → skool.com/cat-knows-1423**](https://www.skool.com/cat-knows-1423/about) ◂

*You're not a customer here — you're a co-builder. Ask, request features, show what you built.* 🐈

</div>

## 🐈 catknows, explained like you're 5

You have a clubhouse on Skool. 🏠 Lots of friends, lots of talking, lots of stuff happening every day.

But looking through all of it yourself? Boring. Slow. Too much.

So you get a **cat.** 🐈 The cat has a *super* good nose.

You say: *"Cat, who came to my clubhouse today?"* The cat runs in, sniffs everything, runs back — and tells your robot friend (Claude, ChatGPT, Notion…) the answer. Fast. 🐾

**Three things. That's it:**

1. 🔌 **Plug the cat in.** One time. Your robot friend can help you do it.
2. 🗣️ **Ask the cat stuff.** Normal words — *"Who's new?" "What did everyone like?" "Who's fading?"*
3. 📎 **The cat serves it back.** Neat and tidy — with your secret stuff (money things, passwords) hidden so no one bad ever sees it. 🛡️

Give the cat a notebook (a vault 📓) and it also **remembers** everything it fetched — ready for next time.

It costs **nothing.** 🆓 Only *you* see your things. The cat works for you, in your own house, forever.

*ᓚᘏᗢ*

<br>

*(Want the grown-up version? Keep reading. 👇)*

You're running a Skool community and you want your data — who's engaged, who's
fading, what's happening. So the pitch goes: pay **Skoot, Skooly, Panda,
SkoolKit, Wingman** (or whatever's next) a monthly fee, just to have someone else
pull and hand **your own data** back to you.

catknows says: don't. Skool has no public API, but its site talks to a private
one — the same endpoints skool.com uses. **catknows is the bridge to exactly
those endpoints.** Log in with your normal Skool account, and it hands your data
to whatever you already use: through [MCP](#plug-it-into-your-ai-mcp) it plugs
straight into **Claude, ChatGPT, Cursor** and any other MCP-capable AI (Notion
& co. via your AI's connectors), so you
can *talk* to your community data — or dump it into a clean Obsidian vault or raw
JSON for anything else. **No subscription. No middleman. You own it.**

catknows is the **foundation, not a finished product** — the reports,
automations, and dashboards you'd normally rent are now things *you* build on
top of it. And because it's open source, where catknows goes next is decided by
the people who use it, not a pricing page.

- 🧠 **Talk to your own data in the AI you already use.** MCP server for Claude, ChatGPT, Notion, Cursor & co. — [plug it in](#plug-it-into-your-ai-mcp).
- 🤖 **21 ready-made agent jobs.** [`workspaces/`](https://github.com/nklsschroeer707/catknows/blob/main/workspaces/START-HERE.md) — every job is a folder your AI can run: member lists, digests, fan rankings, classroom research, backups, one big report. Acting jobs (posting, DMs, issues) never fire without your explicit approval.
- 🆓 **Free forever, open source (MIT).** No trial, no seat limits, no locked endpoints. See [Why it's free](#why-its-free).
- 🔒 **Runs on your machine, with your login.** Your data never leaves your house — there's no "us" server in the loop.
- ☁️ **Or skip the setup entirely.** [catknows.app](https://catknows.app) is the same bridge, hosted — no Python, no terminal. Hosted starts free with 25 requests a month, unlimited is $7 a month or $77 a year; the code here stays free forever either way.
- 🛡️ **Secrets never leak into your AI.** Skool's payloads secretly carry credential-class fields — Zapier keys, Stripe payout ids, billing details. catknows scrubs every one of them out before any data reaches your AI or your disk. The same goes for what Skool shows only admins about each member (join answers, signup location, who approved them), and applicants' email addresses come out masked unless you ask for them.
- 🗂️ **Or take the raw data anywhere** — clean Obsidian vault, raw JSON, a CSV, a spreadsheet, your own tooling.
- 📖 **[Full API reference →](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md)** — every endpoint, header, and JSON field documented. Hand it to Claude/Codex and it builds a client in any language.
- 📜 **[Changelog →](https://github.com/nklsschroeer707/catknows/blob/main/CHANGELOG.md)** — what shipped, in plain words.

> ⚠️ **Unofficial & unstable.** This talks to Skool's undocumented endpoints by
> driving your own logged-in browser session. It is not affiliated with Skool
> and can break when they change their site. Use it on communities you have
> access to, and respect [Skool's ToS](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md).

---

## Quick start

Needs **Python 3.10+**. Works on macOS, Linux, and Windows.

### The short way: pip

**macOS / Linux**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install skool-mcp-server
playwright install chromium          # on Linux: playwright install --with-deps chromium
```

**Windows (PowerShell)**

```powershell
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install skool-mcp-server
playwright install chromium
```

That one line installs the `catknows` library, the CLI and the MCP server.
`pip install "catknows[mcp]"` gets you the exact same thing under our own name,
and `pip install catknows` skips the MCP part if you only want the library.

### From source: git

Clone it instead if you want the [workspaces](https://github.com/nklsschroeer707/catknows/blob/main/workspaces/START-HERE.md),
the built-in updater, or you plan to change the code. Needs **git**.

**macOS / Linux**

```bash
git clone https://github.com/nklsschroeer707/catknows.git
cd catknows
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
playwright install chromium          # on Linux: playwright install --with-deps chromium
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/nklsschroeer707/catknows.git
cd catknows
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e .
playwright install chromium
```

> **Windows note:** if `Activate.ps1` is blocked ("running scripts is
> disabled"), run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once,
> answer `Y`, and retry.

> **Why the venv?** Recent macOS (Homebrew) and Linux (Debian/Ubuntu/Fedora)
> ship an "externally managed" Python that refuses a bare `pip install`
> ([PEP 668](https://peps.python.org/pep-0668/)). The virtual environment above
> is the portable fix and keeps this tool's deps off your system Python.
> On Linux, `--with-deps` also pulls the OS libraries Chromium needs (otherwise
> run `sudo playwright install-deps` once).

Then pull a community into a vault (with the venv active):

```bash
python -m catknows pull your-community-slug --vault ./MyVault
```

A browser window opens **the first time** — log in to Skool normally (email or
Google/Apple). The window closes itself once you're signed in, and your session
is remembered for next time. Output lands in `./MyVault/your-community-slug/`.

The slug is the bit in the URL: `skool.com/`**`your-community-slug`**.

> **No display (SSH / headless server / CI)?** The first-run browser login needs
> a screen. On a headless box, skip it with [No-browser mode](#no-browser-mode)
> below — paste a `Cookie` header and pass `--cookie`.

### For an AI agent (Claude / Codex)

Point it at this repo and say:

> "Read `docs/API.md` and `AGENTS.md`, then pull my Skool community `<slug>`
> into `./vault` using this library."

Everything it needs — endpoints, auth, quirks, the runnable CLI — is in the docs.

---

## Use it as a library

```python
from catknows import SkoolClient, login
from catknows import normalize

client = SkoolClient(login())          # opens browser first time, reuses after

for user in client.members("my-community"):
    m = normalize.member(user)         # flat, clean record with real datetimes
    print(m["name"], m["role"], m["points"])

posts = client.posts("my-community")
gid   = client.group_id_for("my-community")
tree  = client.comments(posts[0]["post"]["id"], gid)
```

Every method returns the **raw Skool JSON** (nothing hidden), and `normalize.*`
flattens it into tidy records. See [`examples/quickstart.py`](https://github.com/nklsschroeer707/catknows/blob/main/examples/quickstart.py).

---

## Plug it into your AI (MCP)

catknows ships an [MCP](https://modelcontextprotocol.io) server — the standard
that lets Claude Desktop, Claude Code, Cursor & co. use external tools. One
registration, and your AI can query members, posts, comments, DMs, leaderboards,
or pull the whole vault — you just ask in plain language.

```bash
pip install skool-mcp-server   # in the venv from Quick start (from source: pip install -e ".[mcp]")
claude mcp add catknows -- /absolute/path/to/.venv/bin/skool-mcp-server   # Claude Code
```

For other MCP clients, register catknows as a stdio server (in Claude Desktop:
Settings → Developer → Edit Config). **Point it at the command inside your
venv**, with the absolute path: `.venv/bin/skool-mcp-server` (Windows:
`.venv\Scripts\skool-mcp-server.exe`). A bare `skool-mcp-server` only works
while the venv is active, and your AI client doesn't activate it for you:

```json
"catknows": {
  "command": "/absolute/path/to/.venv/bin/skool-mcp-server"
}
```

Installed from source? The command is called `catknows-mcp` there, in the same
folder. `/absolute/path/to/catknows/.venv/bin/python -m catknows.mcp_server`
keeps working too.

On the first tool call a browser window opens once for the Skool login; after
that the session is reused silently. Headless machine? Set the `CATKNOWS_COOKIE`
env var to your Cookie header instead.

Then just talk to your AI:

> "Pull my community `my-slug` into a vault" · "Who are my 10 most active
> members?" · "Send this week's new posts to my Notion" (via your Notion
> connector — your AI is the router, catknows is the data tap.)

**Writing (posts, comments & DMs) is off by default.** The server only registers
the write tools — creating, editing and deleting posts and comments
(`create_post`, `create_comment`, `edit_post`, `edit_comment`, `delete_post`,
`delete_comment`), `send_dm`, join-request decisions (`review_join_request`),
gifted tiers (`set_member_tier`), removing members (`remove_members`), the lines on the pricing cards
(`set_tier_benefits`), the questions people answer when they ask to join
(`set_join_questions`),
the classroom writers (courses, pages, drip, folders, share key, import),
calendar events, small post actions (likes, pins, categories, the About text,
the comments switch, follows, category order, sidebar links), chat and
notification marks, a first DM to a member (`start_dm`), the community's
pictures and About media and your own profile text — when you opt in with an
env var in the MCP config:

```json
"catknows": {
  "command": "/absolute/path/to/.venv/bin/skool-mcp-server",
  "env": { "CATKNOWS_ALLOW_WRITE": "1" }
}
```

Without the flag the server has **35 tools** and your AI can't even see the
write tools; with it, **75 tools**. With the flag, three guards remain: your
MCP client asks permission before every tool call, the tools are draft-first
(the AI must show you the draft, then call again with `confirm=true`; the
server refuses a `confirm=true` that comes before its draft), and
emailing all members (`notify_members`) is a separate explicit switch. Test in
a private community first — these post as *you*.

#### One thing to know before you automate posting

Skool sometimes removes posts and comments that were written through the API.
Not immediately, and not visibly: the object survives (fetching it by id still
returns it), it just disappears from the thread, and nobody is told. Three cases
on more than a hundred writes, so it is the exception, not the rule.

What the one documented case looked like: a scheduled task posted a reply every
two hours. The first two rounds stayed up. The third was removed, and the
community's Discovery rank dropped. Same server, same account, same code path
as the two that survived, which is why the current suspicion is the **repetition
on a fixed interval**, not the fact that a program did the writing. That is a
suspicion, not a finding: a control experiment (the same text posted by hand,
locally and hosted) is still running, and until it is done nobody should claim
to know the trigger.

What follows from it:

- **A post or comment you asked for, one at a time, is ordinary use.** That is
  what the tools are for.
- **Do not put them on a schedule or in a loop.** No "comment on every new post",
  no hourly engagement task. Skool's own policy calls that bot behaviour, and the
  one measured removal followed exactly that pattern.
- **On the hosted server (`mcp.catknows.app`) posting and commenting are
  currently paused**: those two tools hand you the finished text to paste into
  Skool's editor yourself. Direct messages, edits, deletes and the classroom
  tools work normally there.
- **If you want to write regularly, run catknows locally**, the way this section
  describes. It goes out over your own connection instead of a data centre, and
  no local removal has been observed. Note the honest limit of that sentence: no
  one has systematically tested it either, and if the trigger really is the
  repetition, a local task on a two-hour cycle would look the same to Skool.
  Local means you carry your own risk knowingly, not that the risk is gone.

### Skills that come with it

catknows also hands your AI five short how-to guides (skills), one per role.
Clients that support skills from MCP servers (Claude Code, the Claude apps
with skills support) load them by themselves and pick the right one from your
request; nothing to install. Other clients get the same files as resources
(`skill://<name>/SKILL.md`) and a short note on connect.

| For | Skill | What it covers |
|---|---|---|
| Owners and moderators | `moderate-community` | posts, replies, DMs with you approving each text; join requests, members waiting for an answer, welcomes, pinning and cleanup |
| | `community-checkup` | growth, activity, money, rank; who is active, new, leaving |
| | `build-a-course` | build, edit, copy and publish classroom courses |
| Any member | `understand-a-course` | read a course you have access to, then a summary, answers, a quiz or a study plan |
| | `community-scout` | compare communities, recurring topics, people worth knowing (read-only) |

Some rules hold in code, whatever the AI does: bare web addresses become
links; a plain `@Name` becomes a real tag on confirm when exactly one member
fits; a reply tags the person it answers; a post needs a category; nothing is
sent under a deleted post or comment; no second reply when you already
answered in that thread; the email to all members goes out at most once every
72 hours.

### Running it over HTTP (self-hosting)

Same server, remote transport — for running catknows on your own machine or box
instead of spawning it per client:

```bash
CATKNOWS_HTTP=1 python -m catknows.mcp_server     # http://127.0.0.1:8000/mcp
```

`CATKNOWS_PORT` moves the port, `CATKNOWS_HOST` the bind address. Inspect it
with `npx @modelcontextprotocol/inspector`, transport *Streamable HTTP*, URL
`http://127.0.0.1:8000/mcp`.

**It binds loopback on purpose: there is no authentication yet.** Anyone who can
reach the port has your Skool session. Keep it on `127.0.0.1` and put a reverse
proxy with TLS and auth in front before it leaves the machine — don't set
`CATKNOWS_HOST=0.0.0.0` on a public box. And since no browser window can open on
a server, an expired session errors out instead of hanging: pre-seed the profile
by running the stdio server once locally, or set `CATKNOWS_COOKIE`.

---

## Keeping it updated

Three doors, one engine — pick whichever fits your setup:

- **Any AI, no terminal:** tell your connected AI *"update catknows"* — the
  `update_catknows` MCP tool first shows what's new (nothing changes), and
  installs only when you confirm.
- **Claude Code:** `/catknows-update`.
- **Terminal:** `python -m catknows.update`.

Installed with pip, they upgrade from PyPI (same as `pip install -U
skool-mcp-server` by hand). From source, they refuse to touch local changes and
only fast-forward. **Either way, afterwards
reconnect your AI client once** — a running MCP server keeps the old code
loaded until it restarts.

---

## No-browser mode

Don't want Playwright? Copy your `Cookie` header from DevTools (logged-in
skool.com → Network tab → any request → Request Headers → `cookie`) and:

```bash
python -m catknows pull my-community --vault ./MyVault --cookie "auth_token=...; aws-waf-token=..."
```

You'll re-copy it whenever the session expires. The browser flow is smoother for
regular use because it refreshes the WAF token automatically.

---

## What you get

```
MyVault/
└── your-community-slug/
    ├── members/
    │   ├── Ada Lovelace.md      # frontmatter: role, points, last_active, ...
    │   └── ...
    └── posts/
        ├── Welcome to the community.md   # post + its comments inline
        └── ...
```

Each note has YAML frontmatter so Obsidian Dataview (or your own tooling) can
query it. Every new vault also gets a `CLAUDE.md` with librarian rules baked
in — open the vault with any AI and it knows how to file, link, and grow your
knowledge (research notes in `research/`, never touching the mirror). And
`python -m catknows.snapshot --vault ./MyVault my-slug` appends your
community's numbers to `trends/*.jsonl` — run it on a schedule and your
growth curves build themselves.

---

## What can it pull?

Members (and a name search) · posts · comments (full nested threads) ·
likes/upvoters · single-member profiles · community About, rules, level names,
join questions ·
leaderboards · calendar · classroom · discovery · admin metrics (owner only) ·
chat channels & messages · download links for uploaded files · your communities
& roles · pending join requests (with the applicants' survey answers, emails
masked). Full list and JSON shapes in **[docs/API.md](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md)**.

**Market research from the discovery pages** ([docs/API.md §6](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md#6-discovery-the-global-leaderboard--scraping-any-community)):
the global **revenue leaderboard** (top 100 communities with real monthly
recurring revenue), the top-1000 board, and — for *any* community without
joining — its price, plan, size, active plugins, and owner. Plus any member's
public profile stats.

The reference also documents Skool's **write** endpoints — creating posts (with
GIFs, images, videos, polls, attachments, category labels, and email broadcast),
commenting, and sending DMs — in [docs/API.md §5](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md#5-writing-to-skool-posts-polls-gifs-images-videos-dms).
The client implements the everyday ones: `create_post`, `create_comment` (one
tool for both a comment and a reply) and `send_dm` — all three with optional
file **attachments**: pass local paths and they are uploaded for you
(`upload_file` does the register → S3 two-step). The rest of the lifecycle is
covered too: `edit_post` / `edit_comment` (draft-first, showing old versus new,
replacing only the fields you pass) and `delete_post` / `delete_comment`
(explicit confirm). Category labels, video
links and native **polls** (`create_poll` / the `poll_options` parameter) are
supported too; GIF and video attachments stay documented for you to build on.
The newest writers (likes, pins, categories, the About text,
comment switches, course drip, folders, share key and import, chat read marks)
are built from Skool's own page code and tested against stand-ins, **not yet
tried against Skool**: test them in a private community first. **Write
carefully** — these act as *you*, visible to real members; see the MCP section
for the safety switch.

---

## Why it's free

Paid Skool tools charge you a monthly fee to hand back data that was already
yours. catknows removes the fee and the middleman — it just gives you the access:

- **$0, forever.** No trial that expires, no seat limits, no "premium" endpoints
  held back. Everything in this repo is MIT-licensed and free to use, fork, and
  ship.
- **Your data stays yours.** It runs on *your* machine with *your* login. Nothing
  is sent to us — there's no "us" server in the loop at all.
- **You decide where it goes.** Today it pulls your data into a vault. Whether it
  grows churn reports, outreach drafts, dashboards — or stays a clean data tap —
  is up to the people who use it. File an issue, open a PR, or say what you need
  in the [Skool community](https://www.skool.com/cat-knows-1423/about). No pricing page
  decides for you.

If catknows saves you a subscription and you *want* to buy me a
coffee (or a bagel 🥯), the door's open — but it is never required. Use it free,
no strings.

### What about the hosted service?

[catknows.app](https://catknows.app) runs this same code on a server in Germany
for people who don't want to install anything. **That one is a different deal:**
a server costs money every month, so hosted gives every Skool account 25 free
requests a month, and unlimited is paid: $7 a month or $77 a year, as Premium in
the [catknows community](https://www.skool.com/cat-knows-1423/about) on Skool.
Accounts made before 18 November 2026, 9am Berlin time, keep it free and unlimited.

**What you're reading here never changes.** The code in this repo is MIT and
free forever: the tool is free, running it on someone else's machine is what
costs. Nothing is held back from the self-hosted version — the hosted service
has *fewer* features, not more (no vault export: it isn't allowed to write to
your disk).

---

## How it works (30 seconds)

1. **Login** — a real browser (Playwright) so we can read the `httpOnly`
   `auth_token` cookie and let the AWS-WAF challenge solve itself.
2. **Discover** — grab the Next.js `buildId` from the community page; the group
   UUID falls out of the first posts response.
3. **Fetch** — call the documented endpoints with browser-faithful headers so
   AWS-WAF lets us through; walk pagination cursors for members/posts/comments.
4. **Normalize** — flatten the nested JSON, fix the nanosecond/microsecond
   timestamps and snake/camelCase mismatches.
5. **Write** — one Markdown note per member/post with frontmatter.

Details, including why a browser instead of a raw HTTP client, are in
[docs/API.md §0](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md#0-the-two-things-that-make-it-work).

---

## Contributing

PRs welcome — new endpoints, other output targets (Notion, CSV, a CRM),
other languages ported from [docs/API.md](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md). The API reference is the
source of truth; keep it in sync with the code.

## Community

catknows is built in the open, and where it goes next is decided by the people
who use it. The Skool community is the workshop: ask questions, request features,
show what you built on top of your data, or help shape the roadmap. You're not a
customer here — you're a co-builder.

### ▸ [**Visit us here → skool.com/cat-knows-1423**](https://www.skool.com/cat-knows-1423/about) ◂

## Glama

[![catknows MCP server](https://glama.ai/mcp/servers/nklsschroeer707/catknows/badges/score.svg)](https://glama.ai/mcp/servers/nklsschroeer707/catknows)

catknows is listed on Glama. There you can browse the tools, see the quality score, and try the server with MCP Inspector.

## License

MIT. See [LICENSE](https://github.com/nklsschroeer707/catknows/blob/main/LICENSE) and [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md) for the ToS caveats.

<div align="center">

*ᓚᘏᗢ*

</div>
