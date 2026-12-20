---
slug: skool-mcp/openclaw
title: "Skool MCP for OpenClaw: give your agent Skool"
description: "Add Skool to OpenClaw with one openclaw mcp add command, check it with doctor --probe and keep your agent on read-only Skool tools."
h1: "Skool MCP for OpenClaw: one command, then a probe"
label: OpenClaw
updated: 2026-12-20
schema: howto
noindex: true
faq:
  - q: "How do I add a Skool MCP server to OpenClaw?"
    a: "Install catknows with pip, then run openclaw mcp add catknows --command followed by the absolute path to skool-mcp-server in your venv. Check it with openclaw mcp doctor catknows --probe."
  - q: "Can my OpenClaw agent post on Skool?"
    a: "Not by default. catknows starts with 35 reading tools. Writing needs the CATKNOWS_ALLOW_WRITE switch, and OpenClaw's docs don't show yet how to hand a stdio server that variable."
  - q: "Does OpenClaw work with the hosted catknows?"
    a: "OpenClaw can sign in to remote MCP servers with OAuth, but I haven't tested it with my server. The local setup is the safer bet."
---

*By [Niklas Schröer](https://github.com/nklsschroeer707), who builds catknows. Last updated 20 December 2026.*

OpenClaw gets Skool through one `openclaw mcp add` command. OpenClaw is the open-source AI assistant you run yourself, and catknows is my open-source Skool MCP server. <!-- Quelle: github.com/openclaw/openclaw (MIT, „KI-Assistent für jedes Gerät“), wiki/arbeit/business-wissen/ki-tool-kanaele/werkzeuge-und-repos.md, Stand 14.11.2026 --> Plug one into the other and your agent can read your members, posts and DMs. Everything else about catknows is on the [Skool MCP overview](/skool-mcp).

Fair warning before you start: I built this page from OpenClaw's own docs and the catknows code. I haven't run catknows inside OpenClaw myself. If something below is off, tell me in [catnose](https://www.skool.com/cat-knows-1423/about) and I fix the page.

## Before you add it

- catknows installed with pip on the machine your OpenClaw Gateway runs on. The [free open-source guide](/skool-mcp/free-open-source) has the install.
- The absolute path to `skool-mcp-server` inside that venv. OpenClaw starts the command in the Gateway's environment, which doesn't know about your venv. <!-- Quelle: docs.openclaw.ai/tools/mcp, Troubleshooting („Confirm the command resolves in the Gateway process environment“), gelesen 20.12.2026 -->
- A screen on that machine, once. The first Skool login opens a real browser window. <!-- Quelle: werkzeuge/catknows README.md, MCP-Abschnitt, origin/main e7c761c -->

## Add catknows to OpenClaw

1. Add the server:

```bash
openclaw mcp add catknows --command /absolute/path/to/.venv/bin/skool-mcp-server
```

<!-- Quelle: docs.openclaw.ai/tools/mcp, Beispiel „openclaw mcp add local-tools --command node --arg …“, gelesen 20.12.2026; Befehlsname aus README.md -->

2. Probe it. This checks the saved entry and opens a live connection:

```bash
openclaw mcp doctor catknows --probe
```

<!-- Quelle: docs.openclaw.ai/tools/mcp („validates the saved definition and opens a live connection“) -->

3. Prefer clicking? In the Control UI go to Settings, MCP, and under "Configured servers" pick "Add server". Same result. <!-- Quelle: docs.openclaw.ai/tools/mcp, UI-Pfad, gelesen 20.12.2026 -->
4. Ask your agent something. On the first Skool call a browser window opens on the Gateway machine. Log in to Skool like always. The session is saved in `~/.catknows/skool-profile`, and later calls run without a window. <!-- Quelle: catknows/mcp_server.py, Docstring + _profile_dir(), origin/main e7c761c -->

If your Gateway runs hot reload, the new server is live right away. Otherwise reload or restart the Gateway. <!-- Quelle: docs.openclaw.ai/tools/mcp, Abschnitt Reload („With Gateway hot reload enabled…“) -->

## Keep the agent focused

An agent with 35 Skool tools can wander. OpenClaw lets you pick which tools a server hands over with `--include`. <!-- Quelle: docs.openclaw.ai/tools/mcp, Flag --include / toolFilter.include, gelesen 20.12.2026; 35: catknows/mcp_server.py gezählt 20.12.2026 --> OpenClaw's docs only show `--include` for remote servers added with `--url`. I haven't tried it with a local `--command`, so this one is untested. <!-- Gegenprüfung B5 Punkt 6 --> For a pure reporting agent it would look like this:

```bash
openclaw mcp add catknows --command /absolute/path/to/.venv/bin/skool-mcp-server \
  --include 'list_*,get_*,search_*,read_dms'
```

That should leave the listing, reading and search tools and drop things like the updater and the vault export. Which tool does what is on the [tools page](/tools). <!-- Quelle: Werkzeugnamen aus catknows/mcp_server.py (list_members, get_post, search_community, read_dms, update_catknows, pull_to_vault), origin/main e7c761c --> Tools hidden this way? Check `toolFilter.include` first when the agent says it can't find one. <!-- Quelle: docs.openclaw.ai/tools/mcp, Troubleshooting („Server shows in Settings but no tools: Check toolFilter.include and toolFilter.exclude“) -->

## Writing: off, and staying off for now

catknows only registers its 48 writing tools when the server starts with `CATKNOWS_ALLOW_WRITE=1`. <!-- Quelle: catknows/mcp_server.py Zeile 1264, 48 @mcp.tool im Block, gezählt 20.12.2026 --> OpenClaw's MCP page mentions an environment for stdio servers but shows no example of how to set it. <!-- Quelle: docs.openclaw.ai/tools/mcp + docs.openclaw.ai/gateway/config-extensions (nur command/args dokumentiert), gelesen 20.12.2026 --> I won't guess a field name on a page that posts as you. For now your OpenClaw agent reads, and you post.

For an agent that runs while you're not looking, read-only is the nicer default anyway. And before you ever switch writing on: Skool's terms may forbid automated access, and using catknows could put your account at risk. Whether that's ok is your call. The details are in [LEGAL.md](https://github.com/nklsschroeer707/catknows/blob/main/LEGAL.md). <!-- Quelle: LEGAL.md („could put your account at risk“) -->

## Try this question

```text
Read the last 50 posts in my Skool community. Which questions were asked twice and never answered?
```

The agent reads posts and comments and lists the questions nobody answered. Good material for your next post or call. <!-- Quelle: deploy/web/faq.html „Questions worth stealing“, origin/hosted-mcp c007683 -->

## When it doesn't work

### `doctor --probe` fails right away

The command doesn't resolve. Use the absolute venv path, check the folder exists, and that arguments sit in `args`, not glued into `command`. <!-- Quelle: docs.openclaw.ai/tools/mcp, Troubleshooting „Stdio server won't start“ -->

### You can't see catknows' own error

OpenClaw doesn't log a stdio server's stderr. Look for `bundle-mcp:catknows: stderr output omitted` in the debug logs, then run the command by hand in a terminal to see the message. <!-- Quelle: docs.openclaw.ai/tools/mcp, Troubleshooting (stderr nicht geloggt) -->

### The Skool login hangs

Your Gateway has no screen, so the browser window can't open. catknows has a no-window way with the `CATKNOWS_COOKIE` variable, but it runs into the same unanswered environment question as writing. <!-- Quelle: README.md, MCP-Abschnitt („Headless machine? Set the CATKNOWS_COOKIE env var“) --> Easiest: run the Gateway on a computer with a screen for the first login.

## And the hosted address?

OpenClaw can add remote servers with `--url … --transport streamable-http` and sign in with `openclaw mcp login <name>`. <!-- Quelle: docs.openclaw.ai/tools/mcp + config-extensions (auth: "oauth", openclaw mcp login), gelesen 20.12.2026 --> With my hosted server that's untested. My login server only accepts sign-in callbacks from addresses it knows, and OpenClaw sends you back to your own Gateway's address. <!-- Quelle: wiki/arbeit/catknows/catknows-hosted/prompts/prompt-chatgpt-mcp-fix.md (DCR-Policy „Trusted Hosts“, Liste inkl. localhost), Stand 14.08.2026 --> <!-- Quelle: docs.openclaw.ai/tools/mcp („<gateway.publicOrigin>/oauth/mcp/callback“) --> That may or may not pass. Stick with the local way until someone tries it.

Want Skool in the Claude phone app without running anything? That's what the [Claude guide](/skool-mcp/claude) covers. More answers are in the [FAQ](/faq).
