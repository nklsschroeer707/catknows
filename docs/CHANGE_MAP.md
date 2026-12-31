# Change map: if you change X, open Y

What a change touches, in order, and the test that catches a miss. Line
numbers are from 0.3.0 (`catknows/mcp_server.py` = `ms`); search the symbol
if they moved. The rules behind each step: [GUARDRAILS.md](GUARDRAILS.md).
Run every test at the end:
`for f in test_*.py; do .venv/bin/python "$f" >/dev/null || echo FAIL $f; done`

## New tool

1. Access policy first: can the logged-in user see this in normal use of
   Skool? ([LEGAL.md](../LEGAL.md#access-policy-what-catknows-will-read-and-what-it-wont)).
   A rare action joins `mark_read`, `edit_sidebar_link`, `edit_about_media`
   or `edit_category` as an `@_action` instead of becoming a tool.
2. `docs/API.md`: URL, shape, JSON fields, quirks, credential-class fields (§6.6).
3. `catknows/client.py`: one `SkoolClient` method, raw JSON back.
4. `catknows/normalize.py`: a flat normalizer if callers want one, with an
   assert in its self-check (`python -m catknows.normalize`). New secret
   field names go in `SECRET_KEYS` (~1196), admin-side member data in
   `PRIVATE_KEYS` (~1227).
5. `ms`: the tool function under `@mcp.tool()`. A writer goes inside
   `if os.environ.get("CATKNOWS_ALLOW_WRITE", "") == "1":` (~1867), takes
   `confirm: bool = False` (the draft gate picks it up) and builds its draft
   with `_draft(...)`. A raw payload goes through `_safe_raw()`.
6. `ms`: the name into `_READ_ONLY` (~4067) or `_DESTRUCTIVE` (~4079).
   Check: `test_tool_sets.py`.
7. `ms`: `_AUDIT_ARGS` (~83), only if a writer names its target with an
   argument not listed there.
8. Tool counts: `**N tools**` in `README.md`, `AGENTS.md` and
   `.claude/skills/catknows-update/SKILL.md`; the plain "N tools" in
   `pyproject.toml`, `packaging/skool-mcp-server/pyproject.toml`,
   `packaging/skool-mcp-server/README.md`, `server.json`, `llms-install.md`.
   Check: `test_mcp_tools_doc.py`.
9. `docs/TOOLS.md`: regenerate, never edit by hand:
   `.venv/bin/python test_mcp_tools_doc.py --write`. Check: the same test
   without `--write`.
10. Catalog size: `test_catalog_lean.py` (`BUDGET_CHARS` = 51,000, line 43).
    Shorten a description before you raise it; raise it only with a comment
    saying why.
11. A test file `test_<topic>.py` for the new behaviour (offline, no pytest).
12. `CHANGELOG.md`: a user-facing entry.

## Remove an argument

Pydantic drops an unknown argument without a word. Keep it in the signature,
add it to `_HIDDEN_ARGS` (and `_INSTEAD`, what to use now): the answer then
says it was ignored. A saved prompt that names it goes into
`test_recipe_calls.py`. Checks: `test_retired_args.py`, `test_recipe_calls.py`.

## Rename or remove a tool

Outside callers and saved prompts break silently
([GUARDRAILS.md §4](GUARDRAILS.md#4-outside-callers-do-not-rename)).
Prefer keeping the module function under its old name.

- `ms`: the function, `_READ_ONLY`/`_DESTRUCTIVE`, `_AUDIT_ARGS` if an
  argument changes.
- `INSTRUCTIONS` (~58) and every `catknows/skills/*/SKILL.md` that names it
  (see "Skill text" below: bundle the change).
- Counts and `docs/TOOLS.md` as in steps 8 and 9 above.
- Every `docs/API.md` section and `README.md` line that names it (grep).
- `CHANGELOG.md` under "Breaking".
- Checks: `test_mcp_tools_doc.py`, `test_tool_sets.py`,
  `test_server_discover.py`, `test_skills_ext.py`, `test_merged_tools.py`.

## Tool description

- `ms`: the docstring. For the calling agent: what, arguments, limits,
  warnings; no build notes, no "draft first" (the gate says it).
- `docs/TOOLS.md` shows the first line: regenerate (`--write`).
- Checks: `test_catalog_lean.py` (size, no indentation), `test_mcp_tools_doc.py`.

## Tool parameter

- `ms`: the signature and the docstring line for it. A new argument that
  names a write target may need `_AUDIT_ARGS`. `raw` stays hidden
  (`_HIDDEN_ARGS`, ~4150).
- `docs/TOOLS.md`: regenerate (`--write`).
- Checks: `test_catalog_lean.py` (every argument stays in the schema, with
  type, default and `required`), `test_mcp_tools_doc.py`, the tool's own test.

## Skill text

Editing `catknows/skills/<name>/SKILL.md` revokes every user's approval of
that skill (approval is bound to the file's SHA-256).

- Collect all changes to a skill and ship them in one edit, in one release.
- Frontmatter plain `key: value`; directory name = frontmatter `name`; `main`
  is public (nothing private, no names of other tools, tone per `BRAND.md`).
- A new or renamed skill: also `INSTRUCTIONS` (`ms` ~58) and README "Skills
  that come with it".
- The sections "Today" and "Draft them all" of `moderate-community` are also
  the text of the MCP prompt `today`; `test_today_round.py` runs the calls
  written in "Today" (at most 7, reads only), `test_draft_list_round.py` the
  reads and rules of "Draft them all".
- Checks: `test_skills_ext.py` (served bytes, manifest),
  `test_server_discover.py` (skill catalog budget 1,400 characters, 1,316
  used).

## INSTRUCTIONS

- `ms` ~58: at most 800 characters (799 used), the essentials in the
  first 512; nothing may depend on it (some clients ignore it).
- Check: `test_server_discover.py` (both doors, both bounds).

## Version and release

- The version stands in `catknows/__init__.py` (`__version__`),
  `pyproject.toml`, `packaging/skool-mcp-server/pyproject.toml` and
  `server.json` (twice), plus `CATKNOWS_VERSION` in the `Dockerfile` and the
  `catknows[mcp]>=` pin in `packaging/skool-mcp-server/pyproject.toml`; all
  alike.
- `CHANGELOG.md`: a dated section; the community changelog comment follows
  `BRAND.md`, not this file.
- Publishing is `.github/workflows/publish.yml`, started by hand (PyPI
  Trusted Publishing, then the MCP Registry). Only with the owner's go.

## After the merge into hosted-mcp

`main` reaches `hosted-mcp` by merge only, never the other way.

- Run every test in the hosted worktree. The hosted catalog has its own count
  test (`test_hosted_catalog.py`) and budget, and the website's /tools pages
  are built from the code (`deploy/web/build-tools.py --check`).
- A new tool there also needs its place in the hosted sets and pages:
  `docs/GUARDRAILS_HOSTED.md` (on that branch).
- Conflicts land mostly in `AGENTS.md`, `README.md` and
  `test_mcp_tools_doc.py`; keep the hosted-only parts.
