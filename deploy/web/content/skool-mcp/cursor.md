---
slug: skool-mcp/cursor
title: "Skool MCP for Cursor: mcp.json setup (now Grok Build)"
description: "Put Skool into Cursor's mcp.json: global or per project, read-only or with writing, and pull a whole community into Markdown files in your repo."
h1: "Skool MCP for Cursor: one entry in mcp.json"
label: Cursor
updated: 2026-12-20
schema: howto
faq:
  - q: "Where does the Skool MCP go in Cursor?"
    a: "In ~/.cursor/mcp.json for every project, or in .cursor/mcp.json inside one project. Add a catknows entry under mcpServers with the absolute path to skool-mcp-server in your venv."
  - q: "Cursor is called Grok Build now. Does this still work?"
    a: "The app was renamed on 30 November 2026. As of December 2026, its MCP docs still use the same .cursor/mcp.json files and the same mcpServers format. I haven't tested catknows in the new Grok Build window myself yet."
  - q: "Can Cursor use the hosted catknows address?"
    a: "Cursor's config takes remote servers by url, but I haven't seen a single Cursor connection on my hosted server yet. The local setup on this page is the tested way."
---

*By [Niklas Schröer](https://github.com/nklsschroeer707), who builds catknows. Last updated 20 December 2026.*

Cursor talks to Skool through one entry in `mcp.json`. catknows is my open-source Skool MCP server, and in an editor it's most useful: free, on your machine, and it can drop your whole community into your repo as Markdown. The big picture is on the [Skool MCP overview](/skool-mcp).

Heads up on names: Cursor's desktop app has been called Grok Build since 30 November 2026. <!-- Quelle: thenextweb.com/news/grok-build-cursor-rename-spacexsi-agents-window; en.wikipedia.org/wiki/Cursor_(company), gelesen 20.12.2026 --> cursor.com/docs/mcp now forwards to the Grok Build docs, and those still use `.cursor/mcp.json`. <!-- Quelle: cursor.com/docs/mcp → 308 → docs.grok.com/build/agents-window/mcp, abgerufen 20.12.2026 --> I'll keep saying Cursor, everybody still does.

## What you need

- catknows installed with pip in a venv. The [free open-source guide](/skool-mcp/free-open-source) has the three lines for macOS, Linux and Windows.
- The absolute path to the command inside that venv. With the venv active, `which skool-mcp-server` prints it on macOS and Linux, `where.exe skool-mcp-server` on Windows.

## Add catknows to mcp.json

1. Choose the file. `~/.cursor/mcp.json` gives you Skool in every project. `.cursor/mcp.json` inside one project keeps it there. <!-- Quelle: docs.grok.com/build/agents-window/mcp (Projekt- und globale Datei), gelesen 20.12.2026 -->
2. Paste this, with your own path:

```json
{
  "mcpServers": {
    "catknows": {
      "command": "/absolute/path/to/.venv/bin/skool-mcp-server"
    }
  }
}
```

On Windows: `"C:\\path\\to\\.venv\\Scripts\\skool-mcp-server.exe"`. <!-- Quelle: werkzeuge/catknows README.md, MCP-Abschnitt, origin/main e7c761c -->

3. Save and restart Cursor. <!-- Quelle: docs.grok.com/build/agents-window/mcp, FAQ („For custom servers, update your local files and restart Grok Build.“), gelesen 20.12.2026 -->
4. Open "Customize" in the sidebar. catknows should be there with a toggle. Switched off, it doesn't load at all. <!-- Quelle: docs.grok.com/build/agents-window/mcp, gelesen 20.12.2026 --> That menu comes from the docs for the new window. I haven't tested it there, so the classic editor may look a bit different. <!-- Gegenprüfung B5 Punkt 10: Customize nur für Agents Window belegt -->
5. Ask in the agent chat. Cursor asks before every MCP tool call by default, and the arrow next to the tool name shows what it's about to send. <!-- Quelle: wie oben („asks for approval before using MCP tools“) -->

The first call opens a browser window for the Skool login. Log in like always. After that the session sits in `~/.catknows/skool-profile` and later calls run without a window. <!-- Quelle: catknows/mcp_server.py Docstring + _profile_dir(), origin/main e7c761c -->

## Project file or global file?

Put catknows in the project file when the project is about your community: a dashboard, a member export, a script. Anyone who opens the repo sees the entry and your path. If that bothers you, keep the file out of git.

Never put a Skool cookie into a project `mcp.json` that you commit. If you need `CATKNOWS_COOKIE` (on a machine without a screen), use the global file. <!-- Quelle: README.md („Headless machine? Set the CATKNOWS_COOKIE env var“) -->

## Writing from Cursor

Reading is on, writing is off. To let the agent post, comment or DM, add an `env` block:

```json
{
  "mcpServers": {
    "catknows": {
      "command": "/absolute/path/to/.venv/bin/skool-mcp-server",
      "env": { "CATKNOWS_ALLOW_WRITE": "1" }
    }
  }
}
```

Without the switch Cursor sees 35 tools, with it 83. <!-- Quelle: catknows/mcp_server.py origin/main e7c761c, @mcp.tool gezählt 20.12.2026: 35 + 48 im Block CATKNOWS_ALLOW_WRITE --> Every write is a draft first, then a second call with your yes. Try it in a private community, these posts go out as you. Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). <!-- Quelle: LEGAL.md („could put your account at risk“) --> Every tool, read and write, is listed on the [tools page](/tools).

## The editor trick: your community as files

This is why I like catknows in an editor. Ask, with a full path so the files land where you want them:

```text
Pull my Skool community my-slug into a vault at /path/to/my-project/skool
```

catknows writes one Markdown note per member and per post, comments inline, with YAML frontmatter. <!-- Quelle: README.md „What you get“; Werkzeug pull_to_vault in mcp_server.py --> Now the agent can grep your community like code, and you can build on top of it in the same window. The hosted version can't do this, it isn't allowed to write to your disk. <!-- Quelle: README.md „What about the hosted service?“ („no vault export“) -->

If something fails mid-pull, the notes already written stay. On a block from Skool the pull stops and asks nothing more. Don't hammer it, wait a bit. <!-- Quelle: mcp_server.py, Docstring pull_to_vault (401/403/429 stoppt) -->

## When it doesn't work

### catknows is missing or shows an error

Open the Output panel with Cmd+Shift+U (Windows/Linux: Ctrl+Shift+U) and pick "MCP Logs" in the dropdown. <!-- Quelle: docs.grok.com/build/agents-window/mcp, Troubleshooting --> The usual suspect is the command itself. Cursor doesn't activate your venv, so a bare `skool-mcp-server` fails there. Use the full path. <!-- Quelle: README.md („A bare skool-mcp-server only works while the venv is active, and your AI client doesn't activate it for you“) -->

### The browser window never opens

You're on a box without a screen. Set `CATKNOWS_COOKIE` in the `env` block instead, as above. <!-- Quelle: README.md, MCP-Abschnitt + No-browser mode -->

### Tools are there but old

After `pip install -U skool-mcp-server`, restart Cursor. A running server keeps the old code until it restarts. <!-- Quelle: README.md „Keeping it updated“; docs.grok.com FAQ Update eigener Server -->

## Hosted address in Cursor?

Cursor's config takes a remote server by `url`. <!-- Quelle: docs.grok.com/build/agents-window/mcp („url“, „headers“) --> I haven't seen one Cursor connection on my hosted server yet, so I can't tell you it works. <!-- Quelle: skool-mirror/trends/hosted-catknows.jsonl, Feld clients 06.10. bis 19.12.2026: kein Cursor-/Grok-Build-Client --> If you try `https://mcp.catknows.app/mcp` in Cursor, tell me in [catnose](https://www.skool.com/cat-knows-1423/about) how it went.

Working in Claude Code instead? It's one command there, see the [Claude guide](/skool-mcp/claude). Running an agent on its own box? The [OpenClaw guide](/skool-mcp/openclaw) is for that. Other questions are answered in the [FAQ](/faq).
