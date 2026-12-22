# AGENTS.md — for AI agents working in this repo

You're an AI (Claude, Codex, …) asked to pull Skool data or extend this client.
Start here.

## What this repo is

An unofficial Python client for Skool's private API. It logs in via a real
browser (Playwright), calls Skool's undocumented endpoints with WAF-faithful
headers, and writes the results as Obsidian Markdown.

If you were asked to *run a Skool job* (pull members, digest posts, build a
report, …) rather than work on the code: stop here and go to
[workspaces/START-HERE.md](workspaces/START-HERE.md) — the ICM job catalog.

## Read these first, in order

1. **[docs/API.md](docs/API.md)** — the complete endpoint reference. This is the
   source of truth. Every endpoint, header, auth detail, and JSON field is here,
   including the three hard parts (§0): the `httpOnly` auth cookie, the AWS-WAF
   headers, and — the subtle one — the **TLS handshake**. AWS-WAF fingerprints
   TLS (JA3/JA4), so plain `requests` gets a 403 on api2 *even with a valid token
   and perfect headers*; the client uses `curl_cffi` with `impersonate="chrome"`.
   **Headers can't fix a TLS 403.** Do not guess field paths — they're all documented.
2. **[catknows/http.py](catknows/http.py)** — the request layer (Chrome TLS via
   `curl_cffi`, WAF headers, buildId discovery, retries). The working implementation of API.md §0.
3. **[catknows/client.py](catknows/client.py)** — one method per endpoint,
   pagination handled.
4. **[catknows/normalize.py](catknows/normalize.py)** — the quirks (ns/µs
   timestamps, snake/camelCase). Has a runnable self-check: `python -m catknows.normalize`.

## To fulfil "pull my community into a vault"

The whole flow already exists — don't rebuild it:

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e .
playwright install chromium                          # Linux: playwright install --with-deps chromium
python -m catknows pull <slug> --vault ./vault
```

The venv matters: recent macOS/Linux Python is "externally managed" (PEP 668)
and rejects a bare `pip install`. The first run opens a browser for login. If a
browser can't be shown (headless environment / no display), ask the user for
their Skool `Cookie` header and use `--cookie "..."` instead.

## MCP server (plug catknows into any AI)

`catknows/mcp_server.py` exposes the client as an [MCP](https://modelcontextprotocol.io)
server over stdio — this is catknows' primary direction: **the bridge between
Skool and any MCP-capable tool** (Claude, Codex, Cursor, …). It's a thin wrapper
over `SkoolClient`; don't duplicate client logic in it.

- The server registers **35 tools** by default and **75 tools** with
  `CATKNOWS_ALLOW_WRITE=1`. `test_mcp_tools_doc.py` counts both against the
  running server and fails if this file, the README or the `catknows-update`
  skill says another number.
- Read tools (always on, those in `_READ_ONLY`): members, member search,
  community search, posts, video transcripts, comments, likes (one page per
  call), member profile, follows, community about, rules, level names and join questions,
  discovery, leaderboards, the one-call community report
  (`get_community_report`: About numbers, dashboard, members coming and
  going, rank, top members, recent posts; each section fails alone),
  calendar, classroom, course
  tree, chat channels, DMs, notifications, join requests, a file's download
  link and `list_my_communities`. Three more are always on without being read
  tools: `login_to_skool`, `pull_to_vault` and `update_catknows`. The hosted
  server (per-user sessions on) registers none of those three (no window to
  open, no shared install to update, no member data on its disk) and adds
  `forget_skool_session` and `show_upgrade`: 34 tools, 74 with writing
  (`test_hosted_catalog.py`).
- `list_my_communities` is the entry point for cross-community questions —
  every other tool needs a slug, and this is where slugs come from. Skool omits
  `role` for communities you own, so it's derived by comparing
  `metadata.owner` against your own `/self` id (`normalize.my_community`).
- Write tools (those in `_DESTRUCTIVE`): posts and comments (`create_post`,
  `create_comment`, `edit_post`, `edit_comment`, `delete_post`,
  `delete_comment`), `send_dm`, `review_join_request`, `set_member_tier`, `remove_members`, `set_tier_benefits`, `set_join_questions`, the classroom writers
  (`create_course`, `create_course_item`, `update_course_item`,
  `publish_course`, `move_course_item`, `delete_course_item`,
  `set_course_drip`, `move_course_to_folder`, `create_course_share_key`,
  `import_course`), the calendar writers (`create_calendar_event`,
  `update_calendar_event`, `delete_calendar_event`), the small post actions
  (`vote_post`, `pin_post`, `edit_category`, `update_about_description`,
  `set_post_comments`, `pin_comment`, `follow_post`, `edit_sidebar_link`),
  the read marks (`mark_read`) and `set_notification_setting`, first contact
  by DM (`start_dm`), the community's pictures and About media
  (`set_community_images`, `edit_about_media`), the own profile
  (`update_my_profile`) and `duplicate_course_item`: **only registered when
  `CATKNOWS_ALLOW_WRITE=1`**.
- **Rare actions share one tool** (each tool costs every client catalog
  space on every request): `mark_read` (kind chat|notification, id or all,
  unread), `edit_sidebar_link` (add|update|delete), `edit_about_media`
  (add|move|remove), `edit_category` (create|rename|move|delete). The
  actions behind them (`mark_chat_read`, `create_category`, ...) stay plain
  module functions marked `@_action`: audit context, not registered, same
  checks, drafts and `not_verified` texts; the audit line names the action.
  A new rare action joins one of these tools instead of becoming a tool.
  They're draft-first — `confirm=false` returns the draft without writing;
  `confirm=true` actually writes. **The server enforces it** (`_draft_gate`):
  a call over MCP with `confirm=true` runs only if the same tool returned the
  draft for the same arguments (`confirm`, `draft_id` aside; per user on
  hosted via `_subject()`) within `CATKNOWS_DRAFT_WINDOW_S` (1800 s), else it
  returns that draft and writes nothing; a confirm that wrote uses its draft
  up. The draft is taken under a lock before the write (`_DRAFTS_LOCK`,
  `_IN_FLIGHT`): a second identical confirm while the first runs gets "IN
  PROGRESS" and sends nothing; a confirm that raised, was refused or came
  back as a draft keeps its draft. Every tool with a `confirm` argument is gated automatically. The module
  functions stay ungated for Python callers (bridges, scripts), so don't call
  the registered `tool.fn` from Python. Because of the gate, descriptions do
  not repeat "draft first, confirm after approval"; `confirm`'s schema says
  `false = draft only` (`_CONFIRM_SAYS`). `test_draft_gate.py`.
  Deletes show the title and text that would
  disappear, because an id alone is not something a user can review.
  `notify_members` (email broadcast) is a separate explicit flag. Never weaken
  this: writes act as the user, visible to real members.
- **`create_post` and `create_comment` carry an anti-schedule warning in their
  docstring, and their `title` annotation says "paused on hosted, single use
  only".** Both are load-bearing, and `--self-check` asserts them. Reason: Skool
  un-lists API-written posts and comments some time after they post (three cases
  in >100 writes), and the one documented removal followed a task that repeated
  every two hours — rounds one and two survived, round three did not, over the
  same server, account and code path. So the suspicion is the repetition, not
  the channel; the control experiment that would settle it is still open. The
  docstring is what the calling model reads before it offers to schedule
  anything, and the title is what the user reads in the client's action list.
  MCP has **no** "disabled by default" flag — whether an action starts on is the
  client's decision — so `destructive_hint` (which puts it in the write/delete
  group a user must approve) plus these strings are all the protocol gives us.
  The real guard stays server-side: `CATKNOWS_WRITE_MODE=draft_only`.
- Drafts that carry prose (post, comment, DM, course page) also return
  `before_you_show_this`: a short instruction telling the calling model to
  strip AI tells before the user reads the draft. The server has no model, so
  this is the only place the pass can happen. Patterns from Wikipedia's "Signs
  of AI writing" via [humanizer](https://github.com/blader/humanizer) (MIT).
  Settings-only drafts (a privacy flag, a move, a delete) skip it — no prose,
  no pass. Build drafts with `_draft(...)` so this stays in one place.
- `CATKNOWS_VOICE_FILE` (optional) points at a Markdown voice guide of the
  account owner. Every prose draft then also carries `write_as_the_user`:
  the guide (frontmatter stripped, read fresh per draft) and the order to run
  a humanizer skill with it as the writing sample. A configured file that
  can't be read says STOP in the draft instead of falling back silently.
  Unset = no change. `test_voice_guide.py`.
- **Text rules and confirm checks run in code, for every user.** Posts,
  comments, edits and DMs get bare addresses linked in the draft
  (`catknows/formatting.py`, pure). On confirm only, because they read Skool
  (a draft costs a hosted user nothing): `SkoolClient.post_checks` (category
  name -> id, the 72 h email limit, plain @names -> tags) and
  `comment_checks` (deleted post/comment, `already_answered`, the replied-to
  author's tag, @names). A check that stops returns its status and writes
  nothing. docs/API.md §5.1, §5.8; `test_formatting.py`,
  `test_write_rules.py`, `test_draft_rules.py`.
- **A failed call says why.** Every served tool is wrapped in `_tool_errors`:
  an exception becomes a `ToolError` (MCP SDK 2.x shows any other exception
  only as "Error executing tool X"). Skool's errors keep status and reason
  ("Skool refused (HTTP 400): ..."), catknows' own refusals (`ValueError`,
  `PermissionError`, `FileNotFoundError`) their text, anything else only its
  type (the traceback goes to the server log, stderr). All of it passes
  `http._answer_excerpt` (emails and secret query values masked). A
  deliberate `ToolError` passes unchanged. So: refuse with a `ValueError`
  whose text a user can act on, and never put a secret in it; never put a
  Skool answer into an error text (name its keys instead).
  `test_tool_errors.py`.
- Every new tool must be listed in `_READ_ONLY` or `_DESTRUCTIVE` — a tool in
  neither fails the self-check, on purpose.
- **Hosted only: 25 free requests a month** (`catknows/quota.py`,
  `catknows/upgrade_app.py`, `test_free_requests.py`). An account the paid
  check (`billing.py`) would refuse first spends one free request per tool
  call, counted per Skool account and calendar month in SQLite. Payers never
  reach the counter. The request is taken when the call first asks for a
  client and given back (`quota.refund`, `mcp_server._counted`) when the call
  raises or answers with a refusal, a stopped confirm, "unchanged" or the
  copy-paste block (`_NOT_A_REQUEST`). A draft without a Skool call takes
  none; a draft that read Skool keeps its request whatever it answers (no free
  read channel), and a real draft makes its confirm free once. Only the first confirm
  of a draft that writes nothing is given back; retries count (`_RETRIED`),
  so a free account cannot make the server re-ask Skool for nothing (`_PREPAID` in the draft gate). The hosted server also registers `show_upgrade` (MCP Apps
  card, `_LOCAL_READ`) and appends "x of 25 free requests left" to results
  from the 20th on. A refusal meant for the person is raised as `ToolRefusal`:
  SDK 2.x masks any other exception as "Error executing tool X". Connect/status
  calls use `_get_client(free_request=False)`: they never count and never
  stop at the limit. `--self-check` must pass with the hosted
  environment too (`test_free_requests.py` runs it).
- **Every write is logged, and you don't have to do anything for that.**
  `catknows/audit.py` writes one line per write in `http._write_api2` — the one
  function `post_api2`/`put_api2`/`delete_api2` all pass through, so the CLI,
  `pull_to_vault` and doc examples are covered as well as the tools. A new write
  method needs no logging call. What it *may* need is a line in `_AUDIT_ARGS`
  (`mcp_server.py`) if it names its target with an argument not already there —
  that map is how the tool boundary tells the HTTP layer which community and
  which id a write was aimed at. Board decision D8; `--self-check` asserts the
  context still reaches tool calls.
  Two rules that are not style: **no content in the log** (no post text, no DM
  text, no member data — the hosted deployment states this in its published
  privacy policy, so a content field added here would make a public document
  untrue), and **the log never steers** — no queue, no retry hanging off it.
  It also must never break a write: `record()` swallows its own errors on purpose.
  A credential that rides in a **query** (`clone_code`, `client_id`, the one-shot
  `token` of the dashboard numbers) belongs in `audit._SECRET_QUERY_KEYS`
  (every `X-Amz-*` parameter of a signed S3 address is covered already): the
  wire keeps the real value, the log line and every error text of the HTTP layer
  (writes and reads) show `[redacted]` or name the URL without its query, and on
  such a path the error carries no exception chain (docs/API.md §7.8, §7.6, §1.9).
- **At least 15 s between two writes of the same Skool account** (owner's decision
  2026-09-22, replaces the old rule D5 "no throttle"). Enforced in the same
  `http._write_api2`, so every write path waits, failed writes count as sent.
  Keyed by the account's token: a hosted server's users don't wait on each other.
  Fixed value, no jitter, no randomness: tempo hygiene, not disguise.
  `CATKNOWS_WRITE_GAP_S` overrides. Reads are never delayed by it.
  `test_write_gap.py` checks it offline. Don't add random pauses, fake
  fingerprints or anything else that hides automation — what protects the
  account is one approved write at a time, not looking human.
- Writes into an **archived** community refuse up front
  (`group_id_for(for_write=True)`). Archived communities stay readable, so
  reads must keep calling it without the flag.
- Install/run: `pip install -e ".[mcp]"` then `python -m catknows.mcp_server`
  (stdio). Register with `claude mcp add catknows -- python -m catknows.mcp_server`,
  or a project `.mcp.json` (gitignored — holds machine paths).
- **Transports:** stdio by default; `CATKNOWS_HTTP=1` serves streamable HTTP at
  `/mcp` instead (`CATKNOWS_HOST`/`CATKNOWS_PORT`, default `127.0.0.1:8000`).
  SSE is deprecated — don't add it. The switch lives in `main()` and hands the
  work to the SDK's `run(transport=...)`; no ASGI scaffolding of our own until
  auth needs middleware, then `streamable_http_app()` is the hook. Verify with
  `python -m catknows.mcp_server --self-check` (no port bound) and the MCP
  Inspector. **The HTTP transport has no auth yet** — it binds loopback, and
  that default is load-bearing: `0.0.0.0` would expose a live Skool session.
  Auth (OAuth 2.1/PKCE via AuthKit) and multi-tenancy are Phase 2, see
  [docs/HOSTED_MCP_PLAN.md](docs/HOSTED_MCP_PLAN.md).
- Login in HTTP mode can't fall back to a visible browser window (no display on
  a server) — an expired session raises instead, pointing at `CATKNOWS_COOKIE`
  or a pre-seeded profile. Don't "fix" that by re-enabling the window.
- **Annotations:** `_annotate_tools()` tags every tool with
  `readOnlyHint`/`destructiveHint` from the `_READ_ONLY` / `_DESTRUCTIVE` sets.
  **Adding a read tool? Add its name to `_READ_ONLY`** — the default is "not
  read-only", so an unlisted tool is treated as a writer (fail closed: an extra
  confirmation prompt, never a silent write). Writes stay in `_DESTRUCTIVE`.
  `_TITLES` overrides the display name for the two paused tools; leave the rest
  unset so clients fall back to the tool name.
- `stdout` is the protocol channel — `login()`'s prints are redirected to stderr.
  Anything a tool prints to stdout would corrupt the stream.
- **Size cap:** tool results have a max token size. `list_members`/`list_posts`
  hard-cap their `limit` (`_cap()`, raw capped harder) and append a
  `limit_capped` trailer when the caller asked for more, so a capped list can't
  pass for a complete one; `get_community_about` and
  `get_discovery` return compact summaries, not the raw payload. Don't return big
  raw blobs by default — mobile clients have no filesystem fallback. The
  `raw` switch is **not offered over MCP** (`_HIDDEN_ARGS`: left out of the
  schema, forced off if a client sends it); it stays for Python callers and
  tests. What a user needs from a raw payload belongs in the compact answer
  (e.g. `about_text` of `get_community_about`).
- **Lean results.** A list row carries what a reader needs: `_post_row`
  (list_posts, search_community: no feed scaffolding, bodies cut at 1,000
  characters with `truncated`), `_channel_row` (list_chat_channels: who, a
  200-character preview, unread, receipt; never the participant's profile).
  The report runs its `members` section first and its member lists and
  every owner section (growth, activity, rank) only when Skool's own `isAdmin` says so
  (`MemberList.is_staff`, set on page 1 even when a `limit` ends the walk
  there; `capped_by_role` is not set then). A cut body never splits a link
  or tag (`_cut`).
  A confirmed write answers with `_brief` (id, name, title, times, place; a post
  also its `url`), never Skool's whole object; small answers stay whole.
  The vault and Skool Cat bridges read `post.id`, `post.name` and
  `post.metadata.title` of a confirmed post: keep those. Every result costs
  the user context on each call, hosted users a call of their 25 free ones:
  prefer one call that answers the question (`get_community_report`,
  `list_posts(unanswered=true)`, a course title in `get_course_tree`,
  several slugs in `get_community_about`) over a chain.
- **Secret scrubbing (SECURITY — never weaken):** Skool page/api payloads embed
  credential-class fields (cleartext Zapier `apiKeys`, Stripe `payoutAccountId`,
  `paymentCard`, `billingEmail`, affiliate secrets, `pageProps.self`, and Skool's
  own client-side keys in `pageProps.env` — docs/API.md §6.6). These ride along
  in *otherwise innocuous* payloads (about, calendar, classroom, members, posts,
  comments, profile, chat channels) and land on your OWN user object even on
  other people's data. **Every `raw=True` path and anything returning a Skool
  payload verbatim MUST route through `_safe_raw()` (→ `normalize.scrub`).** The
  scrub lists live in one place: `normalize.SECRET_KEYS` (credentials) and
  `normalize.PRIVATE_KEYS` (admin-side data about a member: join survey, email
  answer, attribution, request location, approver, request count, on-PC flag)
  — add a field name there, never a one-off `pop()` at a call site.
  `normalize.scrub` mutates in place; that's safe because the HTTP cache
  stores/returns `copy.deepcopy` (never hand a scrubbed object back into the
  cache). Scrub raw payloads only: a normalizer reads the raw object first and
  its flat output is never scrubbed (`join_request` has its own `num_requests`).
- **No member email in tool output.** `normalize.member()` and the vault note
  carry no `email`; `list_join_requests` and the `review_join_request` draft
  mask email answers (`normalize.mask_email`) unless the operator passes
  `reveal_email=True`. A new reader of the join queue masks too.
- **Points quirk:** member points/level come from `metadata.spData` (a JSON
  string), NOT `member.metadata.points` (always 0). Handled in `normalize.member`.
- **Discovery:** `get_discovery` uses the Next.js `discovery.json` board (global
  top-1000, paged). The api2 `/groups/{gid}/discovery` endpoint is WAF-blocked (403).
- **Gated 404:** member/post data is members-only. If the logged-in account isn't
  in the community, Skool returns `{"notFound":true}` → we raise a clear "not a
  member" error. `about`/`discovery` are public and work without membership.
  **`t=active` on `members.json` is redundant — and Skool flipped it
  server-side.** Measured 2026-08-12: 404 for everyone, owners included.
  Re-measured 2026-08-15: 200 for everyone, returning exactly the unfiltered
  list (it's the default view). Both measurements were real; Skool changed.
  Don't re-add the parameter — it buys nothing and has already flipped once.
  What still 404s is an *unknown* `t=` value; the known lifecycle values
  (`t=cancelling`/`churned`/`banned`) work for regular members too, as do
  `admin=true`, `online=true` and the `sortType` variants. A 404 that appears
  only on *some* queries is a parameter problem, not a permission one.
  **Members pagination can silently degrade:** per community/role/session
  Skool re-serves page 1 for every later page (seen on a 5.5k community as a
  regular member with a fresh session; a 592-member community walked fine).
  `members()` flags this via `MemberList.incomplete` — never treat a
  truncated walk as the whole community.
- Hosting catknows as a product (hosted endpoint, OAuth, multi-tenant, streamed
  Skool login) is the plan in [docs/HOSTED_MCP_PLAN.md](docs/HOSTED_MCP_PLAN.md)
  — it supersedes the older [docs/MOBILE_MCP_PLAN.md](docs/MOBILE_MCP_PLAN.md).
  The transport (Phase 1) is built; everything above it is not.

## Skills (the how-to guides the server hands out)

`catknows/skills/<name>/SKILL.md` is served to every connecting client through
the MCP skills extension (`catknows/skills_ext.py`, `io.modelcontextprotocol/skills`).
To add a skill, add a directory; its name must equal the frontmatter `name`.

- **Editing a skill file revokes every user's approval of it** (approval is
  bound to the file's SHA-256). No cosmetic edits.
- `main` is public: nothing private, no names of other tools, tone per `BRAND.md`.
- Frontmatter is plain `key: value` lines only; the loader refuses the rest.
- `python test_skills_ext.py` reads every file back through a real MCP client.
- Five skills, one per role: owners get `moderate-community`,
  `community-checkup`, `build-a-course`; members get `understand-a-course`
  and `community-scout`. Every name and description is loaded into every
  conversation: keep descriptions short and trigger-precise.
- The server also sends short `instructions` (`INSTRUCTIONS` in
  `mcp_server.py`) on `initialize` and `server/discover`. Some clients ignore
  them, so nothing may depend on them; they name the skills, so a new or
  renamed skill goes there too. `python test_server_discover.py` checks both
  doors (in-process and raw stdio), the 800-character bound and the skill
  catalog budget.

## To add a new endpoint

**Before you build a read tool, check it against the access policy**
([LEGAL.md](LEGAL.md#access-policy-what-catknows-will-read-and-what-it-wont)).
The test is not "is there a route?" but "can the logged-in user see this in
normal use of Skool?". Finding a way past a limit Skool drew on purpose is not
a bugfix task. Read it now, not after the feature.

1. Document it in `docs/API.md` first (URL, shape, JSON fields, quirks) —
   including any credential-class fields it carries (§6.6).
2. Add a method to `SkoolClient` in `client.py` (return raw JSON).
3. If callers want it flat, add a `normalize.*` function and a self-check assert.
4. **If the MCP tool can return the payload raw (a `raw=True` param, or a
   verbatim passthrough), send it through `_safe_raw()` — no exceptions.** New
   secret field names go in `normalize.SECRET_KEYS`, admin-side member data in
   `normalize.PRIVATE_KEYS`.
5. If it's a read-only MCP tool, add its name to `_READ_ONLY` in
   `mcp_server.py` (unlisted = annotated as a writer). Then
   `python -m catknows.mcp_server --self-check`.
6. Keep API.md and the code in sync — the docs are the contract.
7. Add the tool to `workspaces/_shared/references/mcp-tools.md`. That cheatsheet
   is the only place the workspace agents learn what exists, so a tool missing
   there is a tool no agent will ever call. `python test_mcp_tools_doc.py`
   enforces it — it matches on word boundaries, because a plain substring check
   counts `get_post` as documented the moment `get_post_comments` is listed.
   The same test compares the tool counts (the two figures written as
   bold "N tools") in this file, in `README.md` and in the `catknows-update`
   skill with the running server, and checks that every write tool is named in
   this file: when you add a tool, update those three places too.
7. Write the tool's docstring for the agent that calls it: what it does, what
   each argument takes, the limits, the warnings. No build notes ("measured on
   …", "the web client does …"). Every client pays for the catalog on every
   request; `python test_catalog_lean.py` holds a size budget and checks that
   every argument is still in its schema.

If you measured an endpoint but stopped short of wiring it up, don't let the
finding evaporate: add a row to "Verified but unbuilt" below.

## Verified but unbuilt — pick one up

Endpoints we have **measured live** and documented, but deliberately not wired
into the client yet. They are cheap to add and the risky part (does it work, what
does it return) is already done. Not a wishlist: everything here has a verified
section in `docs/API.md`. Move an entry out when you ship it, and into
`CHANGELOG.md` — the changelog stays a record of what exists, so nothing below
belongs there yet.

*Empty right now: the last entry (`delete_post`) shipped 2026-08-17 with the
rest of the edit/delete lifecycle.*

Two rules for this list. Nothing enters it on a hunch — measure it, document it
in API.md, then add the row. And nothing here may be described to users as
existing: an entry is a verified possibility, not a feature.

## Guardrails

- **Don't remove the rate-limit safeguards** (inter-page sleeps, 202 back-off).
  Skool will block aggressive clients and can put the user's account at risk.
- **Never leak account secrets in tool output.** Any Skool payload returned raw
  goes through `_safe_raw()` / `normalize.scrub` first (see the MCP-server
  section). This matters most for the planned Cloud MCP, where output crosses a
  network to a third party — treat scrub as load-bearing, not cosmetic.
  It is also now **contractually** load-bearing: the GDPR processing agreement
  for the hosted server declares that no payment data is processed, which holds
  only because the scrub removes the Stripe/payout fields Skool embeds. Removing
  it would make a signed contract inaccurate.
- **Skool's security question is not an error to swallow.** HTTP 200 with a
  top-level `code` matching `AUTH-SEC-5xx` raises `SkoolSecurityChallenge`
  (a `SkoolHTTPError`): don't catch it with a broad `except`, don't retry it,
  and let a batch job stop on it (docs/API.md §3). The batch jobs
  (`pull_to_vault`, the CLI `pull`, `catknows.snapshot`) stop the same way on
  HTTP 401, 403 and 429 and on a 202 repeated until the retries are used up
  (`http.turned_away`); only other errors count as one failed entry.
- **Never commit `.skool-profile/`** — it holds the user's live session.
- **Pick the branch before you commit, not after.** `main` is the open-source
  side users pull via `update_catknows`; `hosted-mcp` adds HTTP transport, OAuth
  and `deploy/`. Anything generic — client fixes, new endpoints, the MCP server,
  tests, docs — belongs on `main` first and reaches `hosted-mcp` by merge. Only
  files that name `catknows.app` or the server's own structure are hosted-only.
  Committing generic work straight to `hosted-mcp` because that branch happens
  to be checked out means community users never get it; it happened on
  2026-08-17 and cost a cherry-pick plus a merge conflict to undo. Asking once
  before `git commit` is cheaper than repairing the history afterwards.
- This is not an official API; write code defensively (endpoints may 403/change).
- Personal data (member emails/names) is being exported — see [LEGAL.md](LEGAL.md).
- Anything user-facing you write (README copy, posts, About/event texts) follows
  [BRAND.md](BRAND.md) — naming canon, voice registers, the exact signature.
