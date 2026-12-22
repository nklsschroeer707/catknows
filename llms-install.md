# catknows: install guide for AI agents (Cline)

catknows is an open source MCP server for Skool communities (MIT license, not affiliated with Skool). It runs on the user's own computer as a local stdio server and logs in to Skool with the user's own account. Package name on PyPI: `skool-mcp-server`. Command: `skool-mcp-server`. Python 3.10 or newer is needed.

Do the steps in order. Stop and ask the user only where a step says so.

## 1. Pick a folder and make a virtual environment

Use one fixed folder, for example `~/catknows` (Windows: `%USERPROFILE%\catknows`). The MCP config in step 4 needs the absolute path of the command inside this environment, so do not delete or move the folder later.

macOS and Linux:

```bash
mkdir -p ~/catknows && cd ~/catknows
python3 -m venv .venv
source .venv/bin/activate
pip install skool-mcp-server
playwright install chromium
```

On Linux, if Chromium reports missing system libraries, run `playwright install --with-deps chromium` instead (it may ask for sudo).

Windows (PowerShell):

```powershell
mkdir $env:USERPROFILE\catknows; cd $env:USERPROFILE\catknows
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install skool-mcp-server
playwright install chromium
```

If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

Why the venv: current macOS and Linux Python refuses a bare `pip install` (PEP 668). Do not use `--break-system-packages`.

## 2. Check that the server starts

The command must exist at:

- macOS and Linux: `~/catknows/.venv/bin/skool-mcp-server`
- Windows: `%USERPROFILE%\catknows\.venv\Scripts\skool-mcp-server.exe`

Starting it by hand waits silently for MCP messages on stdin. That is normal. Stop it with Ctrl+C. No login happens at this point.

## 3. Find the absolute path

Print the absolute path of the command and use it in step 4:

```bash
echo ~/catknows/.venv/bin/skool-mcp-server
```

Windows: `echo $env:USERPROFILE\catknows\.venv\Scripts\skool-mcp-server.exe`

A bare `skool-mcp-server` does not work in the MCP config. The client does not activate the venv, so always use the full path.

## 4. Add the server to the MCP settings

Open Cline's MCP settings file (`cline_mcp_settings.json`, via "Configure MCP Servers") and add this entry. Replace the path with the one from step 3.

```json
{
  "mcpServers": {
    "catknows": {
      "command": "/absolute/path/to/catknows/.venv/bin/skool-mcp-server",
      "args": [],
      "disabled": false
    }
  }
}
```

By default the server only has 35 tools, and none of them change anything on Skool: no posting, commenting or messaging. Leave it like this unless the user asks for more.

## 5. Skool login

The user logs in to Skool once with their own account. No API key exists. On the first tool call a Chromium window opens on the user's screen. Tell the user to log in to Skool there (email, Google or Apple). The window closes by itself after the login, and the session is remembered for the next runs.

Ask the user for nothing else. Never ask the user to paste a password into the chat.

If the machine has no screen (SSH, server, container): the user copies the `Cookie` header from a logged-in skool.com tab (browser DevTools, Network tab, any request, Request Headers, `cookie`) and puts it into the config as an environment variable. Only do this if the user agrees, and treat the value as a secret:

```json
"env": { "CATKNOWS_COOKIE": "<the user's Cookie header>" }
```

An entry can only have one `env` block. If the user needs this and the write switch from step 6, put both values into the same `env` object, for example `"env": { "CATKNOWS_COOKIE": "...", "CATKNOWS_ALLOW_WRITE": "1" }`.

## 6. Optional: switch writing on

Only when the user explicitly wants Cline to write (posts, comments, direct messages, classroom edits, and so on), add this to the same entry:

```json
"env": { "CATKNOWS_ALLOW_WRITE": "1" }
```

If the entry already has an `env` block (for example the cookie from step 5), do not add a second one. Add `"CATKNOWS_ALLOW_WRITE": "1"` to the existing block.

Then the server has 75 tools. The write tools are draft-first: Cline must show the user the draft and call again with `confirm=true` after the user agrees. Test in a private community first, because writes are posted as the user.

## 7. Test

Ask the user for the slug of one of their Skool communities (the part in `skool.com/<slug>`). Then call `list_my_communities`, and after that `get_community_about` with that slug as `community_slug`. A result with the community name and description means the setup works.

## Update

```bash
~/catknows/.venv/bin/pip install -U skool-mcp-server
```

Restart the MCP server in Cline afterwards.

## Good to know

- Not affiliated with Skool. catknows talks to Skool's undocumented endpoints with the user's own login and can break when Skool changes its site.
- Everything runs on the user's computer. Secrets in Skool's responses are scrubbed before they reach the AI.
- Source: https://github.com/nklsschroeer707/catknows
- Website: https://catknows.app (a hosted version exists, $7 a month or $77 a year; not needed for this local setup)
