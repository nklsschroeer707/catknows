---
slug: skool-mcp/free-open-source
title: "Free Skool MCP: open source, MIT, runs on your computer"
description: "Install the free Skool MCP server with pip, test it without any AI, see what stays on your machine, and when hosted is worth $7."
h1: "Free Skool MCP: install catknows on your own computer"
label: Free and open source
updated: 2026-12-20
schema: howto
faq:
  - q: "Is there a free Skool MCP?"
    a: "Yes. catknows is open source under the MIT License. Installed on your own computer with pip install skool-mcp-server, it costs $0 today and I have no plans to charge for it."
  - q: "What's the difference between skool-mcp-server and catknows on PyPI?"
    a: "Same thing. skool-mcp-server is a short name that installs catknows with the MCP part. pip install \"catknows[mcp]\" gives you exactly the same."
  - q: "Does the free version have fewer features than hosted?"
    a: "No. The free version can export a vault to your disk, hosted can't. Hosted swaps that for one tool that makes it forget your Skool login."
  - q: "Does my Skool data go to catknows when I run it myself?"
    a: "No. It runs on your machine with your login. There is no catknows server in between."
---

*By [Niklas Schröer](https://github.com/nklsschroeer707), who builds catknows. Last updated 20 December 2026.*

The free Skool MCP is catknows on your own computer. It installs with one pip line. It costs $0 today and I have no plans to charge for it. <!-- Quelle: werkzeuge/catknows LICENSE + README.md „Why it's free“, origin/main e7c761c --> It's open source under the MIT License, so the code is public and anyone can keep a copy, change it and run it. No account with me, no server of mine in between. The hosted version and the full picture are on the [Skool MCP overview](/skool-mcp).

Some paid Skool tools charge a monthly fee to hand back data that was yours already. I didn't feel like paying for that, so I built the bridge and gave it away.

## Is it really free?

Yes, and here's what "free" means in this case:

- MIT License. Use it, change it, fork it, ship it in your own product. <!-- Quelle: LICENSE (MIT License, „Copyright (c) 2026 catknows contributors“), /home/nkls/catknows-seo + origin/main e7c761c -->
- No trial, no seat limit, no locked endpoints. The free version can write a vault to your disk. Hosted can't. <!-- Quelle: README.md „Why it's free“ + „What about the hosted service?“; mcp_server.py pull_to_vault nur ohne sessions.enabled() -->
- On PyPI as `skool-mcp-server` and `catknows`, version 0.2.1. <!-- Quelle: plan-skool-mcp-nummer-1-2026-12-20.md, Key Takeaways (PyPI live 20.12.2026, 0.2.1); pyproject.toml version 0.2.1 -->
- Listed in the MCP Registry at registry.modelcontextprotocol.io as `io.github.nklsschroeer707/catknows`. <!-- Quelle: plan-skool-mcp-nummer-1-2026-12-20.md, Key Takeaways; README.md Zeile 1 mcp-name -->

The code is on [GitHub](https://github.com/nklsschroeer707/catknows). Read it before you trust it, that's the point.

## What you need

- Python 3.10 or newer. macOS, Linux and Windows all work. <!-- Quelle: README.md Quick start; pyproject requires-python >=3.10 -->
- A terminal, or an AI that can drive one. Claude Code can do the whole install for you.
- Your computer switched on whenever your AI should reach Skool.

## Install it

1. Open a terminal in the folder where catknows should live.
2. Paste the lines for your system. They make a venv, install catknows and fetch the browser it uses for the Skool login.

macOS or Linux:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install skool-mcp-server
playwright install chromium          # on Linux: playwright install --with-deps chromium
```

Windows (PowerShell):

```powershell
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install skool-mcp-server
playwright install chromium
```

<!-- Quelle: README.md „The short way: pip“, origin/main e7c761c -->

3. Keep that terminal open with the venv switched on and run the test in the next section.

The venv isn't me being fussy. Recent macOS and Linux refuse a bare `pip install` into the system Python, and the venv is the clean way round it. <!-- Quelle: README.md „Why the venv?“ (PEP 668), peps.python.org/pep-0668 -->

## Test it before any AI is involved

```bash
python -m catknows pull your-community-slug --vault ./MyVault
```

A browser opens, you log in to Skool, it closes by itself. Then `./MyVault/your-community-slug/` has one Markdown note per member and per post. <!-- Quelle: README.md Quick start + „What you get“ --> If that works, the install is fine and anything that breaks later is the AI side. The slug is the part after `skool.com/` in your community's address.

Then plug it into your AI. Each one has its own page: [Claude Desktop and Claude Code](/skool-mcp/claude), [Cursor](/skool-mcp/cursor), [OpenClaw](/skool-mcp/openclaw).

## What stays on your computer

- Your Skool session. The MCP server keeps the browser profile in `~/.catknows/skool-profile`. <!-- Quelle: catknows/mcp_server.py _profile_dir(), origin/main e7c761c --> No copy anywhere else.
- Your vault, if you pull one. Plain Markdown files with frontmatter, readable in Obsidian or any editor.
- Secrets never reach your AI. Skool's data carries things like Zapier keys, card and billing details and payout IDs. catknows strips them out before anything is handed on. <!-- Quelle: catknows/normalize.py SECRET_KEYS (apiKeys, paymentCard, billingEmail, payoutAccountId …), origin/main e7c761c -->

What does leave your machine: whatever catknows fetches goes into your AI chat, so your AI provider's terms apply to that part.

catknows is polite to Skool on purpose. It pauses 0.8 seconds between pages and keeps answers for 10 minutes, so the same question doesn't ask Skool twice. <!-- Quelle: catknows/mcp_server.py Docstring (CATKNOWS_PAGE_DELAY default 0.8 s, CATKNOWS_CACHE_TTL default 600), origin/main e7c761c -->

## The honest limits

- It's unofficial. It uses the private endpoints skool.com's own site uses, and it can break when Skool changes its site. <!-- Quelle: README.md Warnhinweis „Unofficial & unstable“ -->
- Writing is off. You get 35 reading tools. The 48 for posts, comments, DMs and courses appear only with `CATKNOWS_ALLOW_WRITE=1` in your MCP config. Every tool is listed on the [tools page](/tools). <!-- Quelle: catknows/mcp_server.py, @mcp.tool gezählt 20.12.2026: 35 + 48 -->
- Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). <!-- Quelle: LEGAL.md („could put your account at risk“) -->
- Not in the ChatGPT app. ChatGPT only connects to servers on the internet. <!-- Quelle: help.openai.com/en/articles/12584461, gelesen 20.12.2026 --> Details in the [ChatGPT guide](/skool-mcp/chatgpt).
- Your computer has to be on. Your phone can't reach it.

## When hosted is worth it

Hosted runs the same code on my server in Germany, for $7 a month or $77 a year. <!-- Quelle: deploy/web/faq.html „What does it cost?“, origin/hosted-mcp c007683 --> It's worth it if you want Skool in ChatGPT, in the Claude phone app, or without ever opening a terminal. If you're happy at your desk, stay on the free one.

## When the install fails

### `error: externally-managed-environment`

You ran pip outside the venv. Activate it (the `source` or `Activate.ps1` line above) and run pip again. <!-- Quelle: README.md „Why the venv?“ (PEP 668: „externally managed“ Python verweigert bare pip install) -->

### Windows says running scripts is disabled

Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, answer `Y`, and try `Activate.ps1` again. <!-- Quelle: README.md „Windows note“ -->

### The browser can't start on Linux

Chromium needs system libraries. Run `playwright install --with-deps chromium`, or `sudo playwright install-deps` once. <!-- Quelle: README.md Quick start + „Why the venv?“ -->

### No screen at all (server, SSH)

Copy your Cookie header from the browser's DevTools and pass it with `--cookie`, or set `CATKNOWS_COOKIE` for the MCP server. <!-- Quelle: README.md „No-browser mode“ -->

## Keep it fresh

Tell your AI "update catknows", or run `pip install -U skool-mcp-server`. Reconnect your AI once afterwards, a running server keeps the old code. <!-- Quelle: README.md „Keeping it updated“ -->

## A first question

```text
Who was active in June but has gone quiet since?
```

Swap June for any month. catknows reads last-active dates and posts, your AI does the comparing. <!-- Quelle: deploy/web/faq.html „Questions worth stealing“ --> More questions like this are in the [FAQ](/faq).

Built something on top? Show it in [catnose](https://www.skool.com/cat-knows-1423/about), my Skool community. Most of catknows got built because someone there said what was broken. <!-- Quelle: catnose-Post „How to activate catknows in your AI (MUST READ)“ („Something breaks? Post it. That's how most of this got built.“), skool.sqlite b83be489… -->
