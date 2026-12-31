# Guardrails

The rules that hold catknows together, with the reason for each and the test
that guards it. [AGENTS.md](../AGENTS.md) routes; this file says what must
stay true. Read the section for the area you touch before you change it.

1. [Writes act as the user](#1-writes-act-as-the-user)
2. [Secrets and personal data](#2-secrets-and-personal-data)
3. [MCP catalog and results](#3-mcp-catalog-and-results)
4. [Outside callers: do not rename](#4-outside-callers-do-not-rename)
5. [Skills and INSTRUCTIONS](#5-skills-and-instructions)
6. [Skool quirks](#6-skool-quirks)
7. [Process](#7-process)

## 1. Writes act as the user

Every write is visible to real members and cannot be taken back. Never weaken
anything in this section.

- **Write tools exist only with `CATKNOWS_ALLOW_WRITE=1`.** Without the flag
  the server does not register them at all (counts in [AGENTS.md](../AGENTS.md),
  list in [TOOLS.md](TOOLS.md)).
- **Draft first, enforced by the server** (`_draft_gate`). `confirm=false`
  returns the draft without writing; `confirm=true` writes. A call over MCP
  with `confirm=true` runs only if the same tool returned the draft for the
  same arguments (`confirm`, `draft_id` aside; per user on hosted via
  `_subject()`) within `CATKNOWS_DRAFT_WINDOW_S` (1800 s), else it returns
  that draft and writes nothing. A confirm that wrote uses its draft up. The
  draft is taken under a lock before the write (`_DRAFTS_LOCK`, `_IN_FLIGHT`):
  a second identical confirm while the first runs gets "IN PROGRESS" and sends
  nothing; a confirm that raised, was refused or came back as a draft keeps
  its draft. Every tool with a `confirm` argument is gated automatically.
  `test_draft_gate.py`.
- **Module functions stay ungated for Python callers** (bridges, scripts: the
  program decides, not a model). So never call the registered `tool.fn` from
  Python.
- **Descriptions do not repeat "draft first, confirm after approval".** The
  gate holds it; `confirm`'s schema says `false = draft only` (`_CONFIRM_SAYS`).
- **Deletes show the title and text that would disappear**: an id alone is
  not something a user can review.
- **`notify_members` (email broadcast) is a separate explicit flag.**
- **Prose drafts carry `before_you_show_this`** (post, comment, DM, course
  page): a short instruction telling the calling model to strip AI tells
  before the user reads the draft. The server has no model, so this is the
  only place the pass can happen. Patterns from Wikipedia's "Signs of AI
  writing" via [humanizer](https://github.com/blader/humanizer) (MIT).
  Settings-only drafts (a privacy flag, a move, a delete) skip it. Build
  drafts with `_draft(...)` so this stays in one place.
- **`CATKNOWS_VOICE_FILE`** (optional) points at a Markdown voice guide of
  the account owner. Every prose draft then also carries `write_as_the_user`:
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
  nothing. docs/API.md §5.1, §5.8; `test_formatting.py`, `test_write_rules.py`,
  `test_draft_rules.py`.
- **At least 15 s between two writes of the same Skool account** (owner's
  decision 2026-09-22, replaces the old rule D5 "no throttle"). Enforced in
  `http._write_api2`, so every write path waits; failed writes count as sent.
  Keyed by the account's token: a hosted server's users don't wait on each
  other. Fixed value, no jitter, no randomness: tempo hygiene, not disguise.
  `CATKNOWS_WRITE_GAP_S` overrides. Reads are never delayed by it.
  `test_write_gap.py`. Don't add random pauses, fake fingerprints or anything
  else that hides automation: what protects the account is one approved write
  at a time, not looking human.
- **Optional DM limits, off by default** (`catknows/dm_limit.py`):
  `CATKNOWS_DM_PER_DAY` caps sent DMs (`send_dm` and `start_dm` together)
  over a rolling 24 h, `CATKNOWS_NEW_CHATS_PER_WEEK` newly opened chats over
  7 days (Skool's own limit is 10 a week), per Skool account (user id from the
  token). Enforced in `http._write_api2`; the
  `precheck` in the two tools only stops earlier, before a read or an upload.
  Counts what Skool accepted, in memory only: a restart resets it,
  then only Skool's own 429 stops new chats. Don't store
  the count without changing the privacy policy first. Raises `DmLimitReached`
  (a `ValueError`). `test_dm_limit.py`.
- **Writes into an archived community refuse up front**
  (`group_id_for(for_write=True)`). Archived communities stay readable, so
  reads keep calling it without the flag.
- **Every write is logged, with no call from you** (board decision D8).
  `catknows/audit.py` writes one line per write in `http._write_api2`, the
  one function `post_api2`/`put_api2`/`delete_api2` all pass through, so the
  CLI, `pull_to_vault` and doc examples are covered as well as the tools. A
  new write needs a line in `_AUDIT_ARGS` (`mcp_server.py`) only if it names
  its target with an argument not already there: that map tells the HTTP
  layer which community and which id a write aimed at. `test_tool_sets.py`
  asserts the context still reaches tool calls. Three rules that are not
  style:
  - **No content in the log** (no post text, no DM text, no member data). The
    hosted deployment states this in its published privacy policy; a content
    field would make a public document untrue.
  - **The log never steers**: no queue, no retry hanging off it.
  - **The log never breaks a write**: `record()` swallows its own errors.

## 2. Secrets and personal data

- **Secret scrubbing (SECURITY, never weaken).** Skool page/api payloads
  embed credential-class fields (cleartext Zapier `apiKeys`, Stripe
  `payoutAccountId`, `paymentCard`, `billingEmail`, affiliate secrets,
  `pageProps.self`, Skool's own client-side keys in `pageProps.env`;
  docs/API.md §6.6). They ride along in otherwise innocuous payloads (about,
  calendar, classroom, members, posts, comments, profile, chat channels) and
  land on your OWN user object even on other people's data. **Every `raw=True`
  path and anything returning a Skool payload verbatim MUST route through
  `_safe_raw()` (-> `normalize.scrub`).** Output of the hosted server crosses
  a network to a third party, so treat scrub as load-bearing, not cosmetic.
- **The scrub lists live in one place:** `normalize.SECRET_KEYS`
  (credentials) and `normalize.PRIVATE_KEYS` (admin-side data about a member:
  join survey, email answer, attribution, request location, approver, request
  count, on-PC flag). Add a field name there, never a one-off `pop()` at a
  call site.
- **`normalize.scrub` mutates in place.** That is safe because the HTTP cache
  stores and returns `copy.deepcopy`; never hand a scrubbed object back into
  the cache. Scrub raw payloads only: a normalizer reads the raw object first
  and its flat output is never scrubbed (`join_request` has its own
  `num_requests`).
- **No member email in tool output.** `normalize.member()` and the vault note
  carry no `email`; `list_join_requests` and the `review_join_request` draft
  mask email answers (`normalize.mask_email`) unless the operator passes
  `reveal_email=True`. A new reader of the join queue masks too.
- **Credentials in a query** (`clone_code`, `client_id`, the one-shot `token`
  of the dashboard numbers) belong in `audit._SECRET_QUERY_KEYS` (every
  `X-Amz-*` parameter of a signed S3 address is covered already). The wire
  keeps the real value; the log line and every error text of the HTTP layer
  (writes and reads) show `[redacted]` or name the URL without its query, and
  on such a path the error carries no exception chain (docs/API.md §7.8,
  §7.6, §1.9).
- **Error texts carry no secrets and no Skool answers** (see §3, "A failed
  call says why"). `test_error_text_privacy.py`, `test_privacy_scrub.py`.
- **Never commit `.skool-profile/`**: it holds the user's live session
  (gitignored, keep it so). `.mcp.json` holds machine paths and is gitignored
  too.
- **Personal data (member emails, names) is being exported**: see
  [LEGAL.md](../LEGAL.md).

## 3. MCP catalog and results

- **The server is a thin wrapper over `SkoolClient`.** Don't duplicate client
  logic in `catknows/mcp_server.py`.
- **Every tool is in exactly one class:** `_READ_ONLY`, `_DESTRUCTIVE`, or
  one of the three always-on tools that act locally (`login_to_skool`,
  `pull_to_vault`, `update_catknows`). `_annotate_tools()` turns the sets into
  `readOnlyHint`/`destructiveHint`; the default is "not read-only", so an
  unlisted read tool fails closed (asks for confirmation forever).
  `test_tool_sets.py` fails on a tool in neither set.
- **Every tool costs every client catalog space on every request.**
  `test_catalog_lean.py` holds a size budget (`BUDGET_CHARS`, 51,000) and
  checks that every argument is still in its schema. Shorten a description
  before raising the budget, and raise it only on purpose.
- **Rare actions share one tool**: `mark_read` (kind chat|notification, id or
  all, unread), `edit_sidebar_link` (add|update|delete), `edit_about_media`
  (add|move|remove), `edit_category` (create|rename|move|delete). The actions
  behind them (`mark_chat_read`, `create_category`, ...) stay plain module
  functions marked `@_action`: audit context, not registered, same checks,
  drafts and `not_verified` texts; the audit line names the action. A new
  rare action joins one of these tools instead of becoming a tool.
- **Write descriptions for the agent that calls the tool:** what it does,
  what each argument takes, the limits, the warnings. No build notes
  ("measured on ...", "the web client does ...").
- **A failed call says why.** Every served tool is wrapped in `_tool_errors`:
  an exception becomes a `ToolError` (MCP SDK 2.x shows any other exception
  only as "Error executing tool X"). Skool's errors keep status and reason
  ("Skool refused (HTTP 400): ..."), catknows' own refusals (`ValueError`,
  `PermissionError`, `FileNotFoundError`) their text, anything else only its
  type (the traceback goes to the server log, stderr). All of it passes
  `http._answer_excerpt` (emails and secret query values masked). A
  deliberate `ToolError` passes unchanged. So: refuse with a `ValueError`
  whose text a user can act on, never put a secret in it, and never put a
  Skool answer into an error text (name its keys instead).
  `test_tool_errors.py`.
- **`stdout` is the protocol channel.** `login()`'s prints go to stderr;
  anything a tool prints to stdout corrupts the stream.
- **Size cap.** Tool results have a max token size. `list_members` and
  `list_posts` hard-cap their `limit` (`_cap()`) and append a `limit_capped`
  trailer when the caller asked for more, so a capped list can't pass for a
  complete one. `get_community_about` and `get_discovery` return compact
  summaries, not the raw payload. Don't return big raw blobs by default:
  mobile clients have no filesystem fallback.
- **`raw` is not offered over MCP** (`_HIDDEN_ARGS`: left out of the schema,
  forced off if a client sends it). It stays for Python callers and tests.
  What a user needs from a raw payload belongs in the compact answer (e.g.
  `about_text` of `get_community_about`).
- **No MCP field name on top of an answer.** A text block whose JSON has
  `content`, `structuredContent`, `isError` or `_meta` at the top can be taken
  for the MCP result itself: ChatGPT showed `get_post` as `{}` (also reported
  for other servers, not confirmed by OpenAI). `_wire_names` renames them on the
  way out of every tool, each row of a list included; a post's `content` is
  `text` over MCP. Python callers keep `content`. `get_post` also sends
  structuredContent (its return type is `dict[str, Any]`; a bare `dict` sends
  none). `test_wire_names.py`.
- **Lean results.** A list row carries what a reader needs: `_post_row`
  (`list_posts`, `search_community`: no feed scaffolding, bodies cut at 1,000
  characters with `truncated`), `_channel_row` (`list_chat_channels`: who, a
  200-character preview, unread, receipt; never the participant's profile).
  A cut body never splits a link or tag (`_cut`). The report
  (`get_community_report`) runs its `members` section first and its member
  lists and every owner section (growth, activity, rank) only when Skool's
  own `isAdmin` says so (`MemberList.is_staff`, set on page 1 even when a
  `limit` ends the walk there; `capped_by_role` is not set then); each
  section fails alone. A confirmed write answers with `_brief` (id, name,
  title, times, place; a post also its `url`), never Skool's whole object;
  small answers stay whole. `test_slim_results.py`.
- **Prefer one call that answers the question over a chain.** Every result
  costs the user context on each call, hosted users a call of their 25 free
  ones: `get_community_report`, `list_posts(unanswered=true)`, a course title
  in `get_course_tree`, several slugs in `get_community_about`.

## 4. Outside callers: do not rename

Python programs outside this repo import catknows directly: the vault and
Skool Cat bridges and other scripts. No test here sees them, so a rename
breaks them silently. Keep these names and signatures stable:

- `catknows.SkoolClient`, `catknows.login`, `catknows.http.SkoolSecurityChallenge`.
- `catknows.audit`: `context()`, `record()`, `log_path()`.
- `catknows.normalize`: the public normalizers (`post`, `comments`,
  `member`, `profile`, `like`, `leaderboard`, `join_request`,
  `notification`, `chat_message`, ...).
- `catknows.mcp_server`: the module functions behind the tools (called
  ungated, see §1) and `_get_client`.
- **The result shape of a confirmed post:** the bridges read `post.id`,
  `post.name` and `post.metadata.title`. Keep those.

Renaming a tool is also a break for every MCP client that saved it in a
prompt or a scheduled task. See [CHANGE_MAP.md](CHANGE_MAP.md#rename-or-remove-a-tool).

## 5. Skills and INSTRUCTIONS

- **Skills are served, not just stored.** `catknows/skills/<name>/SKILL.md`
  goes to every connecting client through the MCP skills extension
  (`catknows/skills_ext.py`, `io.modelcontextprotocol/skills`). To add a
  skill, add a directory; its name must equal the frontmatter `name`.
- **Editing a skill file revokes every user's approval of it** (approval is
  bound to the file's SHA-256). No cosmetic edits; bundle the changes you
  must make.
- **`main` is public:** nothing private in a skill, no names of other tools,
  tone per [BRAND.md](../BRAND.md).
- **Frontmatter is plain `key: value` lines only;** the loader refuses the
  rest.
- **Five skills, one per role:** owners get `moderate-community`,
  `community-checkup`, `build-a-course`; members get `understand-a-course`
  and `community-scout`. Every name and description is loaded into every
  conversation: keep descriptions short and trigger-precise (skill catalog
  budget 1,400 characters).
- **`INSTRUCTIONS`** (`mcp_server.py`) go out on `initialize` and
  `server/discover`, at most 800 characters, the essentials in the first 512.
  Some clients ignore them, so nothing may depend on them. They name the
  skills, so a new or renamed skill goes there too.
- Tests: `test_skills_ext.py` reads every file back through a real MCP
  client; `test_server_discover.py` checks both doors (in-process and raw
  stdio), the 800-character bound and the skill catalog budget.

## 6. Skool quirks

This is not an official API: write code defensively, endpoints may 403 or
change.

- **TLS, not headers.** AWS-WAF fingerprints TLS (JA3/JA4), so plain
  `requests` gets a 403 on api2 even with a valid token and perfect headers.
  `catknows/http.py` uses `curl_cffi` with `impersonate="chrome"`. Headers
  can't fix a TLS 403. docs/API.md §0.
- **Don't guess field paths:** they are all in [docs/API.md](API.md).
- **Don't remove the rate-limit safeguards** (inter-page sleeps, 202
  back-off). Skool blocks aggressive clients and can put the user's account
  at risk.
- **Skool's security question is not an error to swallow.** HTTP 200 with a
  top-level `code` matching `AUTH-SEC-5xx` raises `SkoolSecurityChallenge` (a
  `SkoolHTTPError`): don't catch it with a broad `except`, don't retry it,
  and let a batch job stop on it (docs/API.md §3). The batch jobs
  (`pull_to_vault`, the CLI `pull`, `catknows.snapshot`) stop the same way on
  HTTP 401, 403 and 429 and on a 202 repeated until the retries are used up
  (`http.turned_away`); only other errors count as one failed entry.
  `test_auth_sec.py`, `test_batch_stop.py`.
- **After a 401, 403 or 429 no second address is asked.** One exception:
  `action not permitted` (`SkoolHTTPError.reason == "not_permitted"`). There the
  session is fine, and a public page may still show the thing (`course_tree`,
  `post_categories(via_api=True)`). Decide by `.reason`, never by the text.
  `test_stop_on_rejection.py`.
- **Slugs come from `list_my_communities`.** Every other tool needs a slug.
  Skool omits `role` for communities you own, so it's derived by comparing
  `metadata.owner` against your own `/self` id (`normalize.my_community`).
- **Points:** member points/level come from `metadata.spData` (a JSON
  string), NOT `member.metadata.points` (always 0). Handled in
  `normalize.member`.
- **Timestamps** come in ns or µs and keys in snake or camelCase:
  `catknows/normalize.py`, self-check `python -m catknows.normalize`.
- **Discovery:** `get_discovery` uses the Next.js `discovery.json` board
  (global top-1000, paged). The api2 `/groups/{gid}/discovery` endpoint is
  WAF-blocked (403).
- **Gated 404:** member/post data is members-only. If the logged-in account
  isn't in the community, Skool returns `{"notFound":true}` and we raise a
  clear "not a member" error. `about`/`discovery` are public and work without
  membership.
- **`t=active` on `members.json` is redundant, and Skool flipped it
  server-side.** Measured 2026-08-12: 404 for everyone, owners included.
  Re-measured 2026-08-15: 200 for everyone, returning exactly the unfiltered
  list (it's the default view). Both measurements were real; Skool changed.
  Don't re-add the parameter. What still 404s is an *unknown* `t=` value; the
  known lifecycle values (`t=cancelling`/`churned`/`banned`) work for regular
  members too, as do `admin=true`, `online=true` and the `sortType` variants.
  A 404 that appears only on *some* queries is a parameter problem, not a
  permission one. (The 404 error text of `http.py` and LEGAL.md point here.)
- **Members pagination can silently degrade:** per community/role/session
  Skool re-serves page 1 for every later page (seen on a 5.5k community as a
  regular member with a fresh session; a 592-member community walked fine).
  `members()` flags this via `MemberList.incomplete`; never treat a
  truncated walk as the whole community.

## 7. Process

- **Pick the branch before you commit, not after.** `main` is the
  open-source side users pull via `update_catknows`; `hosted-mcp` adds HTTP
  transport, OAuth and `deploy/`. Anything generic (client fixes, new
  endpoints, the MCP server, tests, docs) belongs on `main` first and reaches
  `hosted-mcp` by merge, never the other way. Only files that name
  `catknows.app` or the hosted server's own structure are hosted-only.
  Committing generic work straight to `hosted-mcp` because that branch
  happens to be checked out means community users never get it; it happened
  on 2026-08-17 and cost a cherry-pick plus a merge conflict to undo. Ask once
  before `git commit`.
- **The open repo serves stdio only.** Streamable HTTP, auth and the
  multi-user server live on `hosted-mcp`.
- **Before you build a read tool, check it against the access policy**
  ([LEGAL.md](../LEGAL.md#access-policy-what-catknows-will-read-and-what-it-wont)).
  The test is not "is there a route?" but "can the logged-in user see this in
  normal use of Skool?". Finding a way past a limit Skool drew on purpose is
  not a bugfix task. Read it before the feature, not after.
- **Docs are the contract.** Document an endpoint in `docs/API.md` first
  (URL, shape, JSON fields, quirks, any credential-class fields per §6.6) and
  keep it in sync with the code. Steps for a new tool: [CHANGE_MAP.md](CHANGE_MAP.md).
- **User-facing text** (README copy, posts, About/event texts) follows
  [BRAND.md](../BRAND.md): naming canon, voice registers, the exact signature.
- **Setup.** Use a venv: recent macOS/Linux Python is "externally managed"
  (PEP 668) and rejects a bare `pip install`.

  ```bash
  python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv; .\.venv\Scripts\Activate.ps1
  pip install -e ".[mcp]"
  playwright install chromium                          # Linux: playwright install --with-deps chromium
  python -m catknows pull <slug> --vault ./vault       # the whole vault flow exists, don't rebuild it
  python -m catknows.mcp_server                        # MCP over stdio
  ```

  The first run opens a browser for login. If no browser can be shown
  (headless, no display), ask the user for their Skool `Cookie` header and use
  `--cookie "..."`. Register the server with
  `claude mcp add catknows -- python -m catknows.mcp_server` or a project
  `.mcp.json` (gitignored).
- **Tests are scripts, no pytest:**
  `for f in test_*.py; do .venv/bin/python "$f" >/dev/null || echo FAIL $f; done`
