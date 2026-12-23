# archive/

Retired material, kept for history. Nothing in the code, the package, the
tests or CI reads these files, and nothing here is maintained.

| Path | What it was | Why it retired |
|---|---|---|
| `workspaces/` | The ICM job catalog (21 agent folders, `START-HERE.md`) and its tool cheatsheet `_shared/references/mcp-tools.md` | A second routing layer next to the MCP skills, kept by hand: every tool change had to be written twice. The skills the server hands out (`catknows/skills/`) and the generated [docs/TOOLS.md](../docs/TOOLS.md) replace it. |
| `MOBILE_MCP_PLAN.md` | The August 2026 plan for using catknows as a connector in the Claude app (self-hosted, streamable HTTP) | Superseded by the hosted server; the open repo serves stdio only. |

Retired on 2026-12-23. Moved with `git mv`, so `git log --follow` shows each
file's history.
