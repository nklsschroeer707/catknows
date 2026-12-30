---
slug: skool-api
title: "Skool API: does Skool have one, and how to get a key"
description: "Skool has no public API. Here is what exists, how to get the Zapier API key, and how to reach your Skool data from Claude, ChatGPT or Python instead."
h1: "Does Skool have an API?"
label: Skool API
updated: 2026-12-30
schema: article
faq:
  - q: "Does Skool have an API?"
    a: "Skool has no public API for reading your community data. Its website runs on a private, undocumented API. catknows uses that API through your own Skool login, so your AI or your own code can read your data."
  - q: "How do I get a Skool API key?"
    a: "As of November 2026, the API key Skool gives you belongs to its Zapier plugin. As an admin, open your community settings, go to Plugins and open Zapier integration. Skool creates the key the first time you open it. The plugin needs the Pro plan."
  - q: "What can the Skool Zapier API key do?"
    a: "Skool lists four uses: send paying members to your CRM, send membership questions and answers, invite a member, and unlock a course for a member."
  - q: "Does Skool have webhooks?"
    a: "As of November 2026, Skool has a Webhook plugin on the Pro plan. It gives you a URL that invites a person when you add their email to the end of it."
  - q: "Is there Skool API documentation?"
    a: "Not from Skool. I documented the private endpoints catknows uses, with headers and JSON fields, in docs/API.md on GitHub."
  - q: "Do I need an API key for catknows?"
    a: "No. catknows uses your normal Skool login. You log in once on Skool's own login page."
---

No, Skool has no public API for reading your community data. Its website runs on a private, undocumented API, and the one API key Skool gives you belongs to its Zapier plugin. I built catknows, an open-source tool and Python library that uses your own Skool login, so Claude, ChatGPT or your own code can read your members, posts, comments and DMs. <!-- Quelle: werkzeuge/catknows docs/API.md Kopf + README.md (origin/main e7c761c), 20.12.2026; Zapier-Schlüssel: skool-re-funktionskarte-community-settings-2026-11-12.md Abschnitt 1.9 -->

## Does Skool have an API?

Only a private one. When you click around skool.com, the page loads its data from that API. Skool doesn't document it for outside developers, and it sits behind a firewall that blocks requests which don't look like a real browser. <!-- Quelle: docs/API.md Abschnitt 0.2 (origin/main e7c761c), 20.12.2026 -->

So a normal script with an API key won't get you far. You'd need a logged-in session, the right headers and a browser-like connection. catknows sends the cookies, the headers and a real browser fingerprint for you.

I wrote down everything I found about those endpoints, with headers and JSON fields, in [docs/API.md](https://github.com/nklsschroeer707/catknows/blob/main/docs/API.md). You can hand that file to Claude or Codex and have it build a client in any language.

## How to get a Skool API key

If you need the key from Skool's own Zapier plugin, this is the way, as I read it from Skool's settings in November 2026: <!-- Quelle: skool-re-funktionskarte-community-settings-2026-11-12.md, Abschnitte 1.1 und 1.9 (aus Skools Seitencode), 12.11.2026 -->

1. Open your community's settings. You need to be an admin.
2. Go to the Plugins tab.
3. Open Zapier integration. Skool creates the key the first time you open it.

The Zapier plugin has a Pro badge, so it needs Skool's Pro plan. On Hobby, Skool shows you the upgrade window instead. If you click "Generate new API key", the old key stops working.

Skool lists four things the key is for:

- Send paying members (name and email) to your CRM.
- Send membership questions and answers.
- Invite a member.
- Unlock a course for a member.

There is also a Webhook plugin on Pro. It gives you a URL that invites a person when you append their email, like `yourwebhookurl?email=bob@gmail.com`.

None of those four jobs reads posts, comments, DMs, your Discovery rank or your growth numbers. For that you need something else.

## Do you need an API key for catknows?

No. catknows uses your normal Skool login. On the hosted version you type your password on Skool's own login page, in a browser on my server. It passes through my server and is never stored. Self-hosted, a browser window opens once on your own computer. How the login and your data are handled is on the [Skool MCP page](/skool-mcp#is-a-skool-mcp-safe).

## What catknows does instead

catknows has 76 tools: 36 only read and are on by default, 40 write and appear only when you switch writing on. The hosted version leaves out the vault export, the login and the update tool, and has two tools of its own: one makes it forget your Skool login, one shows the upgrade card. The full list is on the [Skool MCP page](/skool-mcp#which-tools-does-the-skool-mcp-have). <!-- Quelle: werkzeuge/catknows catknows/mcp_server.py (main 658fb0b, 0.3.0), list_tools gezählt 22.12.2026: 35 ohne, 75 mit Schreib-Schalter; hosted 34/74 (test_hosted_catalog.py) -->

You can use it four ways:

- As an MCP server in your AI. Hosted at `https://mcp.catknows.app/mcp`, or on your computer with `pip install skool-mcp-server`. Steps for Claude are on [Skool MCP for Claude](/skool-mcp/claude), the free install on [Free Skool MCP](/skool-mcp/free-open-source).
- As a Python library, if you want to write your own code:

```python
from catknows import SkoolClient, login
from catknows import normalize

client = SkoolClient(login())          # opens a browser the first time, reuses after

for user in client.members("my-community"):
    m = normalize.member(user)
    print(m["name"], m["role"], m["points"])
```

- From the command line, to pull a community into an Obsidian vault with one Markdown note per member and post:

```bash
python -m catknows pull your-community-slug --vault ./MyVault
```

- As raw JSON. Every library method returns Skool's raw JSON, and `normalize` turns it into flat records.

## What can you build with it?

### Skool analytics

Your AI can read your admin metrics, your growth chart, your Discovery rank and the leaderboards. It can also read the global revenue leaderboard, which lists the top 100 communities with their monthly recurring revenue. <!-- Quelle: werkzeuge/catknows README.md Abschnitt „What can it pull?“ (origin/main e7c761c), 20.12.2026 --> You can ask for a dashboard. I haven't tested every setup.

Self-hosted, `python -m catknows.snapshot` writes your community's numbers to a file every time it runs. Put it on a schedule, and you get one file per run and can chart the growth yourself.

### Skool as a CRM

Skool keeps your members, their join answers, their course progress and their invoices on different pages. catknows reads all of it, so your AI can sort members by how active they are, read join answers for buyers, and draft a check-in DM. Through your AI's other connectors, it can put the result into Notion or wherever you keep notes.

### n8n and Zapier

Skool's own Zapier plugin covers the four jobs above. For everything else, catknows speaks MCP and comes as a Python library. If your automation tool can call an MCP server or run Python, it may work with catknows; I haven't tried. If you build a recipe, show it in [the catknows community](https://www.skool.com/cat-knows-1423/about) and I'll add it here.

## Is it allowed?

catknows is independent and unofficial, not affiliated with Skool. It drives your own logged-in session and pauses between requests. Besides your own communities it reads only what Skool shows everyone, like Discovery and the leaderboards. Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md).

## Price

Self-hosted is free forever. Hosted gives every Skool account 25 free requests a month, and unlimited costs $7 a month or $77 a year, paid as Premium in the catknows community. <!-- Quelle: deploy/web/faq.html (origin/hosted-mcp c007683), 20.12.2026 --> As of December 2026, hosted Skool tools with MCP access cost anywhere from about $15 to $299 a month. <!-- Quelle: raw/catknows-seo/2026-12-20/j-konkurrenz-komplett-funktionsluecken.md Zeilen Nr. 3, 4, 8 ($15 bis $299/Monat), 20.12.2026; Gegenprüfung Punkt 1 --> More on prices and accounts is in the [FAQ](/faq).

## About the author

I'm Niklas Schröer. I build catknows on my own and run its Skool community [catknows](https://www.skool.com/cat-knows-1423/about), where I use it every day. If you build something with the library, show me there, I love seeing that :) You find me on [GitHub](https://github.com/nklsschroeer707), on [Skool](https://www.skool.com/@niklas) and on [https://catknows.app](/).

[Create my account](/auth/login?register=1)

[Join catknows on Skool](https://www.skool.com/cat-knows-1423/about)
