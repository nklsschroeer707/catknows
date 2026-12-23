# AGENTS.md: routing for AI agents in this repo

catknows is an unofficial Python client for Skool's private API plus an MCP
server over stdio. It logs in through a real browser (Playwright), calls
Skool's undocumented endpoints with Chrome TLS and WAF-faithful headers, and
writes results as Obsidian Markdown. The MCP server is the main door: it
registers **35 tools** by default and **75 tools** with
`CATKNOWS_ALLOW_WRITE=1` (`test_mcp_tools_doc.py` holds these numbers).

Read only what your task needs. Rules first, then code.

## Where to go

| Task | Open |
|---|---|
| Any change at all | [docs/GUARDRAILS.md](docs/GUARDRAILS.md): what must stay true |
| "If I change X, what else?" | [docs/CHANGE_MAP.md](docs/CHANGE_MAP.md) |
| Which tools exist, read or write | [docs/TOOLS.md](docs/TOOLS.md) (generated) |
| An endpoint, header, auth, a JSON field | [docs/API.md](docs/API.md): the contract |
| Requests, TLS, retries, buildId | `catknows/http.py` |
| One method per endpoint, paging | `catknows/client.py` |
| Flattening, timestamps, secret scrub lists | `catknows/normalize.py` |
| Tools, draft gate, results, `INSTRUCTIONS` | `catknows/mcp_server.py` |
| Write log | `catknows/audit.py` |
| Skills the server hands out | `catknows/skills/`, `catknows/skills_ext.py` |
| What catknows will and won't read | [LEGAL.md](LEGAL.md#access-policy-what-catknows-will-read-and-what-it-wont) |
| Wording for users (README, posts) | [BRAND.md](BRAND.md) |
| Setup, venv, running, tests | [GUARDRAILS.md §7](docs/GUARDRAILS.md#7-process) |
| Retired material (old job catalog, mobile plan) | [archive/](archive/README.md): read by nothing |

Skool quirks (`t=active`, gated 404, points, paging, security question) →
[docs/GUARDRAILS.md §6](docs/GUARDRAILS.md#6-skool-quirks).

## Five rules you must not break

1. Writes act as the user: draft first, enforced by `_draft_gate`; write
   tools only with `CATKNOWS_ALLOW_WRITE=1`; 15 s between writes.
2. Every raw Skool payload goes through `_safe_raw()`; no member email, no
   secret, no Skool answer in any output or error text.
3. Every tool sits in `_READ_ONLY` or `_DESTRUCTIVE` (`test_tool_sets.py`).
4. Don't rename module functions or result fields: code outside this repo
   imports them (GUARDRAILS §4).
5. Editing a `SKILL.md` revokes every user's approval of it: bundle edits.

## Branches

- `main` is the open-source side; users pull it via `update_catknows`.
- `hosted-mcp` adds the hosted server (HTTP transport, OAuth, `deploy/`).
- Generic work (client, endpoints, MCP server, tests, docs) goes on `main`
  first and reaches `hosted-mcp` by merge, never the other way. Only files
  that name `catknows.app` or the hosted server's own structure are
  hosted-only. Pick the branch before you commit, not after.

## Done means

All `test_*.py` scripts pass (no pytest:
`for f in test_*.py; do .venv/bin/python "$f" >/dev/null || echo FAIL $f; done`),
and docs/TOOLS.md is regenerated if a tool changed.

## Hosted only

This branch also runs catknows.app: HTTP transport, OAuth, per-user sessions,
25 free requests, `deploy/`. Its own rules (catalog 34/74, `_LOCAL_READ`,
quota, transport, contracts): [docs/GUARDRAILS_HOSTED.md](docs/GUARDRAILS_HOSTED.md).
`python -m catknows.mcp_server --self-check` runs the transport and set checks.
