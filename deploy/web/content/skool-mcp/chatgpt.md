---
slug: skool-mcp/chatgpt
title: "Skool MCP for ChatGPT: add Skool as a custom MCP server"
description: "Connect Skool to ChatGPT by hand: which plans can add a custom MCP server, the exact clicks, the @ mention trick, and why the free plan gets stuck."
h1: "Skool MCP for ChatGPT: connect Skool by hand"
label: ChatGPT
updated: 2026-12-30
schema: howto
faq:
  - q: "Can I use a Skool MCP with ChatGPT?"
    a: "Yes. Add https://mcp.catknows.app/mcp in ChatGPT as a custom MCP server, log in with your catknows account, then mention it with @ in a chat."
  - q: "Which ChatGPT plan do I need for a custom MCP server?"
    a: "Business, Enterprise, Edu or Pro. OpenAI's help page lists Business and Enterprise/Edu, and a member of my Skool community connected catknows with Pro in December 2026. Plus is unconfirmed, and a member wrote in October 2026 that the free plan didn't let them. To check, go to chatgpt.com/plugins and click the plus button: if you see Add custom MCP server, your plan can do it."
  - q: "Can I add the Skool connector from the ChatGPT phone app?"
    a: "No. OpenAI says custom MCP servers are web only. Set it up in a browser on your computer."
  - q: "Does the free self-hosted catknows work in ChatGPT?"
    a: "Not directly. ChatGPT only connects to MCP servers on the internet, and the free version runs on your own computer. Use the hosted address, or use the free version with Claude Desktop, Claude Code or an editor."
---

ChatGPT can read your Skool community once you add catknows as a custom MCP server. catknows is my open-source Skool MCP server, and in ChatGPT you plug in the hosted one: `https://mcp.catknows.app/mcp`. Background and prices are on the [Skool MCP overview](/skool-mcp).

catknows won't show up in ChatGPT's plugin directory. OpenAI doesn't approve plugins that mainly work as unofficial connectors to someone else's service, and Skool isn't mine. <!-- Quelle: raw/catknows-seo/2026-12-20/l-claude-chatgpt-verzeichnis.md, Richtlinie 3.5b „Unofficial connectors“, developers.openai.com/apps-sdk/app-submission-guidelines, gelesen 20.12.2026 --> Adding it by hand is allowed, and that's what this page is for.

## Check your plan first

Your plan decides whether this works at all, so check before you click:

- OpenAI's help page lists custom MCP connections for ChatGPT Business and Enterprise/Edu. <!-- Quelle: help.openai.com/en/articles/12584461 „Connecting custom MCP servers in ChatGPT“, Abschnitt Availability, gelesen 30.12.2026 -->
- Pro works too. A member of my Skool community connected catknows with ChatGPT Pro in December 2026 and uses it. <!-- Quelle: Rückmeldung eines zahlenden Mitglieds, verbunden am 28.12.2026 mit ChatGPT Pro und in Benutzung -->
- Web only. The ChatGPT phone app can't add one. <!-- Quelle: wie oben, „No - web only.“ -->
- On Business, only admins and owners can create apps for the whole workspace. On Enterprise and Edu, an admin hands out the permission. <!-- Quelle: wie oben, Abschnitt „Check workspace permissions“ -->
- In October 2026 a member of my Skool community wrote that the free ChatGPT plan didn't let them add custom connectors at all. <!-- Quelle: daten/catknows-autopilot/skool.sqlite, Kommentar 1b1b1563315d4dcf9ea4118f02a18f89, 13.10.2026 -->

Plus is unconfirmed: OpenAI's help page doesn't name it. <!-- Quelle: help.openai.com/en/articles/12584461 (Free, Go, Plus und Pro nicht erwähnt), gelesen 30.12.2026 --> ChatGPT itself shows you. Go to [chatgpt.com/plugins](https://chatgpt.com/plugins) and click the plus button. If you see "Add custom MCP server", your plan can do it.

## Add catknows to ChatGPT

You need a catknows account with Skool connected. Do that on [https://catknows.app](/) first. Then, in a desktop browser:

1. Go to [chatgpt.com/plugins](https://chatgpt.com/plugins).
2. Click the plus button, then "Add custom MCP server". <!-- Quelle: help.openai.com/en/articles/12584461, „Configure the server connection“; developers.openai.com/api/docs/guides/developer-mode, gelesen 20.12.2026 -->
3. Name: `catknows`. Under "Connection", paste the server URL:

```text
https://mcp.catknows.app/mcp
```

4. Authentication: "OAuth". <!-- Quelle: developers.openai.com/api/docs/guides/developer-mode (Optionen OAuth / No authentication / OAuth or no authentication); catknows-OAuth: l-claude-chatgpt-verzeichnis.md, 401 + resource_metadata 20.12.2026 -->
5. Tick "I understand and want to continue", then "Create as a plugin". <!-- Quelle: wie oben -->
6. When ChatGPT asks you to sign in, log in with your catknows account. Your Skool password never goes to ChatGPT. <!-- Quelle: developers.openai.com/api/docs/guides/developer-mode (OAuth-Anmeldung); genaue Knöpfe nach Schritt 5 stehen nicht in den abgerufenen Texten (Gegenprüfung B5 Punkt 9) -->

You don't have to switch on Developer Mode first anymore. <!-- Quelle: help.openai.com/en/articles/12584461 („You don't need to turn on Developer Mode first.“) --> Older accounts may still show the previous path: Settings, Apps, Create. <!-- Quelle: wie oben, „Legacy custom app configuration“ („from user settings, go to Apps > Create“) -->

## The @ part everyone misses

ChatGPT doesn't use catknows on its own. In the prompt box type `@`, pick catknows, then ask. That choice counts for one message only, so mention it again when a follow-up needs fresh Skool data. <!-- Quelle: help.openai.com/en/articles/12584461, „Use the new app in chats“, gelesen 20.12.2026 -->

```text
@catknows Summarize my unread Skool DMs and draft replies to the urgent ones.
```

That's one of the questions I steal from my own FAQ. <!-- Quelle: deploy/web/faq.html „Questions worth stealing“, origin/hosted-mcp c007683 --> ChatGPT reads your DMs through catknows and writes the drafts. You read them and tell it which ones to send.

## What ChatGPT asks before it acts

ChatGPT treats every tool without a read-only label as a write and asks before it runs it. <!-- Quelle: developers.openai.com/api/docs/guides/developer-mode („Tools without the readOnlyHint annotation are treated as write actions“, „Write actions by default require confirmation“), gelesen 20.12.2026 --> Every catknows tool carries that label, so ChatGPT can tell a read from a post or a DM. <!-- Quelle: l-claude-chatgpt-verzeichnis.md, Messung list_tools hosted 20.12.2026: readOnlyHint 83/83, destructiveHint 83/83; Code damals: hosted 83 = 35 + 48 (forget_skool_session statt pull_to_vault); Code nach Merge tier-benefits 20.12.2026: hosted 84 = 35 + 49, set_tier_benefits annotiert wie alle -->

Hosted, catknows has the same tools as your own install with writing on, minus the vault export. It adds two tools of its own: one makes it forget your Skool login, one shows the upgrade card. What each one does, and how many there are, is on the [tools page](/tools). <!-- Quelle: catknows/mcp_server.py (seo-website nach Merge tier-benefits, 20.12.2026): forget_skool_session nur bei sessions.enabled(), pull_to_vault nur ohne, 35 lesen + 49 schreiben -->

On top of that, catknows itself is draft first. The server refuses to send before a draft exists. ChatGPT is what asks you, so keep its approval prompt on. Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). <!-- Quelle: LEGAL.md („could put your account at risk“) -->

You can switch single tools off on the plugin's details page. Handy if you want ChatGPT to only ever read. <!-- Quelle: help.openai.com/en/articles/12584461 / developers.openai.com developer-mode („toggle tools on or off“), gelesen 20.12.2026 -->

## When it doesn't work

### No "Add custom MCP server" button

Your plan or workspace doesn't allow it. On a company workspace ask your admin. On a personal plan, use Claude instead: its custom connectors work on every plan, Free included. Here's the [Claude guide](/skool-mcp/claude). <!-- Quelle: support.claude.com/en/articles/11175166 (Free: ein Custom Connector), gelesen 20.12.2026 -->

### "Just use the free version then?"

That's what I told the member above, and I was too quick. ChatGPT only talks to MCP servers on the internet, and the free version runs on your own computer. <!-- Quelle: help.openai.com/en/articles/12584461 (ChatGPT verbindet sich mit Remote-MCP-Servern; lokale nur über Secure MCP Tunnel); eigener Kommentar Niklas 13.10.2026 in skool.sqlite --> The free version is great with Claude Desktop, Claude Code or an editor. In ChatGPT you want the hosted address.

### "You've used all 25 free catknows requests for this month"

The 25 free requests come back on the 1st of next month. For unlimited, get Premium in [the catknows community](https://www.skool.com/cat-knows-1423/plans) with the same Skool account you connected. Then it works again within the hour. <!-- Quelle: deploy/web/index.html „Your tools are paused“, origin/hosted-mcp c007683 -->

### ChatGPT answers but clearly didn't look

You forgot the `@catknows` in that message. Add it and ask again.

### New tools don't show up after a catknows update

Refresh the plugin on its details page, under Settings, Plugins. ChatGPT then pulls the new tool list. <!-- Quelle: developers.openai.com/api/docs/guides/developer-mode („refresh apps to pull new tools…“); help.openai.com („Settings > Plugins“), gelesen 20.12.2026 -->

## Is it safe to plug Skool into ChatGPT?

OpenAI warns to only connect servers you trust. <!-- Quelle: developers.openai.com/api/docs/guides/developer-mode („Only connect to MCP servers you trust.“) --> Fair. catknows' code is public on [GitHub](https://github.com/nklsschroeer707/catknows), the hosted server runs that code, and it sees only what your own Skool login sees. What you fetch ends up in your ChatGPT chat, so OpenAI's terms apply to that part. <!-- Quelle: wiki/arbeit/catknows/catknows-hosted/interessenten-fragen-robin-2026-12-17.md, Antwort Schutz der Inhalte (deploy/PRIVACY.md §2.3) --> More answers are in the [FAQ](/faq).

Want to run catknows for free on your own computer instead? That works with Claude Desktop, Claude Code or an editor, see the [free open-source guide](/skool-mcp/free-open-source).

You type your Skool password on Skool's own login page, in a browser on my server. It passes through my server and is never stored. <!-- Quelle: catknows/remote_login.py (Login im Browser auf dem Server, Tasten nur durchgereicht), gelesen 30.12.2026 -->

[Create my account](/auth/login?register=1)
