<!-- mcp-name: io.github.nklsschroeer707/catknows -->
# skool-mcp-server

The Skool MCP server for Claude, ChatGPT, Cursor or any other AI that speaks MCP. Free and open source.

This is the short name for [catknows](https://github.com/nklsschroeer707/catknows). Same code and the same 76 tools, just easier to find :)

Skool has no public API, so I built one. Your AI can read your members, posts, comments, DMs, leaderboards and classroom, and you just ask in plain language. Writing (posts, comments, DMs) stays off until you switch it on with `CATKNOWS_ALLOW_WRITE`.

New here? The [step-by-step guide](https://catknows.app/skool-mcp) gets you set up, and the [full tool list](https://catknows.app/tools) shows everything your AI can do.

## Install

```bash
pip install skool-mcp-server
playwright install chromium     # on Linux: playwright install --with-deps chromium
```

Then register it in your MCP client as a stdio server. In Claude Code:

```bash
claude mcp add skool -- skool-mcp-server
```

On the first tool call a browser window opens once for your Skool login. After that the session is reused. On a machine without a screen, set `CATKNOWS_COOKIE` instead.

Docs, changelog and everything else live in the [catknows repo](https://github.com/nklsschroeer707/catknows).

## Don't want to install anything?

There is a hosted version at [https://catknows.app](https://catknows.app). Questions go to the [community on Skool](https://www.skool.com/cat-knows-1423).

Independent and unofficial. Not affiliated with Skool. Use it on communities you own or have access to.
