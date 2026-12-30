---
slug: skool-mcp/claude
title: "Skool MCP for Claude: connect Skool by hand"
description: "Add Skool to Claude by hand: a custom connector in the Claude app, a config entry in Claude Desktop, or one command in Claude Code. Plus fixes."
h1: "Skool MCP for Claude: three ways to plug Skool in"
label: Claude
updated: 2026-12-30
schema: howto
faq:
  - q: "Is there a Skool MCP for Claude?"
    a: "Yes. catknows is an open-source Skool MCP server. In Claude you add it by hand as a custom connector with the address https://mcp.catknows.app/mcp, or you run it on your computer and register it in Claude Desktop or Claude Code."
  - q: "Why isn't catknows in Claude's connector directory?"
    a: "catknows isn't listed there. You add it yourself as a custom connector, and that works on every Claude plan that has custom connectors."
  - q: "Does the Skool connector work on Claude's free plan?"
    a: "Yes. As of December 2026, custom connectors are on the Free plan too, limited to one custom connector."
  - q: "Can I use my local catknows in claude.ai?"
    a: "No. claude.ai and the phone apps connect from Anthropic's cloud, so they only reach servers on the internet. The local install works in Claude Desktop and Claude Code."
---

The Skool MCP for Claude is a connector you add yourself. catknows is my open-source Skool MCP server: once it's plugged in, Claude reads your Skool members, posts, comments and DMs and answers you in plain English. What it is and what it costs lives on the [Skool MCP overview](/skool-mcp). This page is only about Claude.

You won't find catknows in Claude's connector directory, so you add it as your own custom connector. <!-- Quelle: raw/catknows-seo/2026-12-20/l-claude-chatgpt-verzeichnis.md (catknows nicht im Verzeichnis); Aufnahmekriterien bewusst nicht wiedergegeben (Gegenprüfung B5 Punkt 7) --> One community owner with 2,600+ members got it done "in a couple of minutes". <!-- Quelle: deploy/web/index.html Zitat 17.08.2026 „Got catknows connected to Claude in a couple of minutes“, origin/hosted-mcp c007683 -->

Pick the Claude you use:

| You use | Way | Runs where |
|---|---|---|
| claude.ai, the Claude phone app | Custom connector | My server (hosted) |
| Claude Desktop | Custom connector, or a line in the config file | My server, or your computer |
| Claude Code | One command | My server, or your computer |

## Way 1: the Claude app (custom connector)

You need a catknows account with Skool connected. Do that on [https://catknows.app](/) first, then:

1. Open [claude.ai/customize/connectors](https://claude.ai/customize/connectors) in a desktop browser.
2. Click "+ Add", then "Add custom connector". <!-- Quelle: support.claude.com/en/articles/11175166 „Get started with custom connectors using remote MCP“, Abschnitt Pro/Max, gelesen 20.12.2026 -->
3. Paste the address and click "Continue":

```text
https://mcp.catknows.app/mcp
```

4. Leave the sign-in method on "OAuth", the one Claude detects. Click "Add". <!-- Quelle: wie oben; OAuth-Erkennung: l-claude-chatgpt-verzeichnis.md, curl mcp.catknows.app/mcp → 401 + resource_metadata, 20.12.2026 -->
5. Click Connect and log in with your catknows account, not your Skool password.

As of December 2026, custom connectors work on Free, Pro, Max, Ultra, Team and Enterprise. Free gets one custom connector. On Team and Enterprise, an Owner adds it under Organization settings, Connectors, and then everyone connects for themselves. <!-- Quelle: support.claude.com/en/articles/11175166, Abschnitte Verfügbarkeit + Team/Enterprise, gelesen 20.12.2026 -->

Now open a new chat, click "+" at the bottom left, then "Connectors", and switch catknows on for that chat. <!-- Quelle: support.claude.com/en/articles/11175166, „Using a connector in a chat“, gelesen 20.12.2026 --> The phone app picks it up too, because Claude talks to my server from Anthropic's cloud, not from your phone. <!-- Quelle: support.claude.com/en/articles/11175166, Netzwerk-Abschnitt („every Claude client … mobile apps“), gelesen 20.12.2026 -->

## Way 2: Claude Desktop with catknows on your computer

This one is free and runs on your machine. Install catknows first, the [free open-source guide](/skool-mcp/free-open-source) walks you through pip. Then:

1. Click the Claude menu in your computer's menu bar (not the settings inside the chat window) and pick "Settings…". <!-- Quelle: modelcontextprotocol.io/docs/2026-07-28/develop/connect-local-servers, Schritt 1, gelesen 20.12.2026 -->
2. Go to the "Developer" tab and click "Edit Config". <!-- Quelle: wie oben, Schritt 2 -->
3. Put catknows into the file. Use the full path to the command inside your venv:

```json
{
  "mcpServers": {
    "catknows": {
      "command": "/absolute/path/to/.venv/bin/skool-mcp-server"
    }
  }
}
```

On Windows the command ends in `.venv\Scripts\skool-mcp-server.exe`, with double backslashes in JSON. <!-- Quelle: werkzeuge/catknows README.md „Plug it into your AI (MCP)“, origin/main e7c761c -->

4. Quit Claude Desktop completely and open it again. Closing the window isn't enough. <!-- Quelle: modelcontextprotocol.io connect-local-servers, Schritt 4, gelesen 20.12.2026 -->
5. Ask your first question. A browser window opens once for the Skool login, then it stays quiet. <!-- Quelle: README.md, Abschnitt MCP („On the first tool call a browser window opens once“) -->

Want Claude to post and DM for you too? Add `"env": { "CATKNOWS_ALLOW_WRITE": "1" }` under `command`. Without it Claude sees the 36 reading tools, with it all 75. <!-- Quelle: werkzeuge/catknows catknows/mcp_server.py (main 658fb0b, 0.3.0), list_tools gezählt 22.12.2026: 35 ohne, 75 mit Schreib-Schalter --> Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). <!-- Quelle: LEGAL.md („could put your account at risk“) -->

## Way 3: Claude Code, one command

Hosted, no install:

```bash
claude mcp add --transport http catknows https://mcp.catknows.app/mcp
```

Then type `/mcp` inside Claude Code and log in in the browser. <!-- Quelle: code.claude.com/docs/en/mcp, Abschnitte „remote HTTP server“ + „Authenticating with OAuth“, gelesen 20.12.2026; Claude Code verbindet sich nachweislich mit hosted: hosted-catknows.jsonl clients „ClaudeCode“ 20.11. bis 19.12.2026 -->

Local, free:

```bash
claude mcp add catknows -- /absolute/path/to/.venv/bin/skool-mcp-server
```

Everything after `--` is the command that starts the server. <!-- Quelle: code.claude.com/docs/en/mcp, stdio-Abschnitt; Befehl aus README.md origin/main e7c761c --> The server lands in the current project only. Add `--scope user` before `catknows` and you have it in every project. <!-- Quelle: code.claude.com/docs/en/mcp, Scopes („local (default)“, „user: available to you across all projects“) -->

## When it doesn't work

### Claude offers to open a website instead of using catknows

In the support case I saw, Claude couldn't reach the connector and fell back to the browser. Check Settings, Connectors: if catknows says connect or reconnect, click it and log in again. Then make sure it's switched on in the "+" menu of that chat. <!-- Quelle: wiki/arbeit/catknows/catknows-hosted/support-seiten-update-und-anmeldung-2026-11-23.md, Nachtrag 13.12., Support-Fall 04.12.2026 -->

### "You've used all 25 free catknows requests for this month"

Hosted gives every Skool account 25 free requests a month, and they come back on the 1st. For unlimited, get Premium in [the catknows community](https://www.skool.com/cat-knows-1423/plans) with the same Skool account you connected: $7 a month or $77 a year. Then it works again within the hour. <!-- Quelle: deploy/web/index.html Hinweis „Your tools are paused“ + faq.html „What does it cost?“, origin/hosted-mcp c007683 -->

### Claude Desktop shows no catknows

Check the two usual suspects: a relative path, and an app that was only closed, not quit. Use the absolute path, quit fully, reopen. Still nothing? The log tells you why: on a Mac it's `~/Library/Logs/Claude/mcp-server-catknows.log`, on Windows `%APPDATA%\Claude\logs`. <!-- Quelle: modelcontextprotocol.io connect-local-servers, Troubleshooting „Getting logs from Claude Desktop“, gelesen 20.12.2026 -->

### `claude mcp list` says "✘ Failed to connect"

Claude Code couldn't start or reach the server. For the local way that's the path again: point it at the command inside the venv, not a bare `skool-mcp-server`. <!-- Quelle: code.claude.com/docs/en/mcp („Failed to connect“); README.md („A bare skool-mcp-server only works while the venv is active“) -->

## Try this first

```text
Who joined my community this month but never posted?
```

Claude grabs the member list and the posts, puts them side by side and hands you the names. No Skool screen shows you that. <!-- Quelle: deploy/web/faq.html „Questions worth stealing“, origin/hosted-mcp c007683 -->

What each tool does is on the [tools page](/tools), and more questions like this are in the [FAQ](/faq).

Using ChatGPT too? The [ChatGPT guide](/skool-mcp/chatgpt) works differently, mostly because of plans. Working in an editor? See [Cursor](/skool-mcp/cursor).

You type your Skool password on Skool's own login page, in a browser on my server. It passes through my server and is never stored. <!-- Quelle: catknows/remote_login.py (Login im Browser auf dem Server, Tasten nur durchgereicht), gelesen 30.12.2026 -->

[Create my account](/auth/login?register=1)
