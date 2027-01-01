# Guardrails for the hosted server (hosted-mcp only)

Everything in [GUARDRAILS.md](GUARDRAILS.md) holds here too. This file adds
the rules that exist only on this branch: the server behind catknows.app with
HTTP transport, OAuth, per-user sessions and free requests. The code is the
truth; [HOSTED_MCP_PLAN.md](HOSTED_MCP_PLAN.md) is the August plan it grew
from, not a status report.

## Catalog

- **With per-user sessions on, the server registers none of
  `login_to_skool`, `pull_to_vault`, `update_catknows`** (no window to open,
  no shared install to update, no member data on its disk) and adds
  `forget_skool_session` and `show_upgrade`: 34 tools, 74 with writing.
  `test_hosted_catalog.py`. A local process on this branch (no sessions)
  serves the same 35/75 as main, which is what `test_mcp_tools_doc.py` counts.
- **Annotations:** `_annotate_tools()` tags every tool with
  `readOnlyHint`/`destructiveHint` from `_READ_ONLY` / `_DESTRUCTIVE`.
  Adding a read tool? Add its name to `_READ_ONLY`: the default is "not
  read-only", so an unlisted tool is treated as a writer (fail closed: an
  extra confirmation prompt, never a silent write). Writes stay in
  `_DESTRUCTIVE`. Then run `python -m catknows.mcp_server --self-check`.
- **No tool argument reaches this server's disk.** Whatever names a local file
  goes through `_refuse_local_file()` first, before the file is even looked up.
  `test_hosted_paths.py` walks every text argument of every tool; a new path
  argument also belongs in its `PATHS`.
- **`_LOCAL_READ`** holds hosted tools that never talk to Skool
  (`show_upgrade` reads this account's free-request count on the box): read
  only, and the one place `open_world_hint` is false.
- **Titles:** leave tool titles unset so clients fall back to the tool name.
  The "paused on hosted, single use only" titles (`_TITLES`) and the "NEVER
  run this on a schedule" warning on `create_post`/`create_comment` were
  removed on 2026-12-23: the removals were third-level replies, fixed in
  4c0d317; posting on hosted is live since 2026-11-14.
- **Emergency switch:** `CATKNOWS_WRITE_MODE=draft_only` (and
  `CATKNOWS_WRITE_ALLOW_SLUGS`) in `/etc/catknows/env` turns posts and
  comments into copy-paste blocks; the real guard stays server-side. Off since
  2026-11-14 (cause found: third-level replies, fixed in 4c0d317).
- **The /tools pages of catknows.app are built from the code**
  (`deploy/web/build-tools.py`, `--check` fails when they are out of date;
  `test_tool_pages.py`). A new tool needs its group there. docs/TOOLS.md is
  main's file and describes the open-source server; it is not checked here.

## 25 free requests a month

`catknows/quota.py`, `catknows/upgrade_app.py`, `test_free_requests.py`.

- An account the paid check (`billing.py`) would refuse first spends one free
  request per tool call, counted per Skool account and calendar month in
  SQLite. Payers never reach the counter.
- The request is taken when the call first asks for a client and given back
  (`quota.refund`, `mcp_server._counted`) when the call raises or answers with
  a refusal, a stopped confirm, "unchanged" or the copy-paste block
  (`_NOT_A_REQUEST`).
- A draft without a Skool call takes none; a draft that read Skool keeps its
  request whatever it answers (no free read channel), and a real draft makes
  its confirm free once. Only the first confirm of a draft that writes
  nothing is given back; retries count (`_RETRIED`), so a free account cannot
  make the server re-ask Skool for nothing (`_PREPAID` in the draft gate).
- The server registers `show_upgrade` (MCP Apps card, `_LOCAL_READ`) and
  appends "x of 25 free requests left" to results from the 20th on.
- A refusal meant for the person is raised as `ToolRefusal`: SDK 2.x masks
  any other exception as "Error executing tool X".
- Connect/status calls use `_get_client(free_request=False)`: they never
  count and never stop at the limit.
- `--self-check` must pass with the hosted environment too
  (`test_free_requests.py` runs it).

## Transport and auth

- **stdio by default; `CATKNOWS_HTTP=1` serves streamable HTTP at `/mcp`**
  (`CATKNOWS_HOST`/`CATKNOWS_PORT`, default `127.0.0.1:8000`). SSE is
  deprecated: don't add it. The switch lives in `main()` and hands the work
  to the SDK's `run(transport=...)`; no ASGI scaffolding of our own.
  `CATKNOWS_DOMAIN` adds the public name to the DNS-rebinding guard; keep the
  guard on. Verify with `python -m catknows.mcp_server --self-check` (no port
  bound) and the MCP Inspector.
- **Loopback is load-bearing.** The transport itself carries no identity: a
  reverse proxy (Caddy) terminates TLS in front of it, and `0.0.0.0` would
  expose live Skool sessions. `CATKNOWS_HOST=0.0.0.0` has to be a deliberate
  choice.
- **Auth is OAuth through Keycloak**, on only when
  `CATKNOWS_OAUTH_ISSUER` is set (`catknows/auth_oauth.py`, `_auth_kwargs()`;
  self-check `python -m catknows.auth_oauth`). Every request carries a JWT
  our realm signed for this server. Local stdio runs are unaffected.
- **A dashboard login ends in the browser it started in.** `/auth/login` sets a
  short-lived cookie, `/auth/callback` compares it before it uses up the state
  or redeems the code (`test_login_binding.py`). Anybody else gets a page with
  a way to sign in. Everything that changes something on the dashboard also
  refuses other origins.
- **Per-user sessions** (`catknows/sessions.py`) are stored encrypted, one
  file per OAuth subject, only with `CATKNOWS_SESSION_DIR` and
  `CATKNOWS_SESSION_KEY` set. Users log in through the streamed Skool page
  (`catknows/remote_login.py`). Their password passes through that code as key
  input: never store or log it.
- **The browser profile is a login too.** The streamed login leaves one per
  user in `CATKNOWS_PROFILE_DIR`. It stays logged in to Skool, catknows does
  not encrypt it, and `refresh_cookie` uses it. Disconnecting has to delete
  the cookie and the profile; the public texts say so.
- **A kept login is checked before it is taken over** (`_ended_by_skool`):
  a cookie in the profile does not prove that Skool still accepts it. Only
  Skool's 410 "invalidated token" throws it away. `test_ended_login.py`.
- **The login browser has one way out: `catknows/safe_proxy.py`.** The proxy
  looks names up itself and connects to public addresses only; nothing on this
  machine or in its private networks is reachable from a page. `_open_profile`
  is the only place on the hosted server that starts a browser: keep it so, and
  never start one without `proxy.args`. Tests let their local site through with
  `login_test_site.point_at()`; there is no setting for it, and there must not
  be one. `test_login_network.py`.
- **Logins unused for 12 months can be deleted** (`forget_unused` in
  `remote_login.py`, nightly timer, PRIVACY §5), only with
  `CATKNOWS_NOTE_LAST_USE=1`. The switch is off as delivered: no day of last
  use may be stored before the privacy policy names it, so
  `sessions._mark_used` stays the only writer and checks it itself. Only a tool
  call or a login notes a use (`sessions.touch`), never the server's own
  refresh. Drop that note and active people lose their login a year later.
- **No login window in HTTP mode.** A server has no display: an expired
  session raises instead, pointing at `CATKNOWS_COOKIE` or a pre-seeded
  profile. Don't "fix" that by re-enabling the window.

## Contracts

- **The secret scrub is contractually load-bearing here.** The GDPR
  processing agreement for the hosted server (`deploy/DPA.md`) declares that
  no payment data is processed, which holds only because the scrub removes
  the Stripe/payout fields Skool embeds. Removing it would make a signed
  contract inaccurate.
- **No content in the write log**: the published privacy policy
  (`deploy/PRIVACY.md`) says so (GUARDRAILS §1).
- **Hosted-only files** are the ones that name `catknows.app` or this
  server's own structure (`deploy/`, `quota.py`, `billing.py`, `sessions.py`,
  `auth_oauth.py`, ...). Everything generic is built on `main` and merged here.
- **Measured but not built:** an endpoint measured live but not wired up
  stays documented in `docs/API.md` and is never described to users as
  existing.
