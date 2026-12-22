#!/usr/bin/env python3
"""Write the /tools pages of catknows.app from the MCP server's code.

    python3 deploy/web/build-tools.py           # write content/tools.md + content/tools/*.md
    python3 deploy/web/build-tools.py --check   # fail if those files are out of date
    python3 deploy/web/build-tools.py --table   # print the quality table, write nothing

Then run build-pages.py as usual; it turns the Markdown into HTML.

Two sources, one page each:

* catknows/mcp_server.py, read with `ast` (no import, no network, no Skool
  login): every function under `@mcp.tool()` (plus the hosted-only
  `@apps.tool(...)` functions of catknows/upgrade_app.py), its parameters with type and
  default, whether it sits inside `if os.environ.get("CATKNOWS_ALLOW_WRITE")`
  (a write tool) or behind `sessions.enabled()` (hosted only / local only),
  and the first sentence of its docstring.
* deploy/web/tool-notes/<tool_name>.md, written by hand: why a Skool owner
  wants the tool, what to say to the AI, an example answer with made-up names,
  limits, related tools, questions. That is the page's own text.

`content/tools.md` (the overview at /tools) lists every tool the code has,
grouped. A tool gets its own page only when it has a note. Tools without one
are listed on /tools without a link and get no page at all: a page with only
a name and a docstring is the thin page search engines punish, and noindex
would still leave it in front of readers.

The build refuses, naming the file:
* a tool in the code that is in no group of GROUPS (or a group naming a tool
  that does not exist): the overview must stay in step with the code;
* a note for a tool that does not exist, a note whose parameter list differs
  from the code's signature, a related tool without a page;
* a page under QUALITY_MIN_WORDS hand-written words, or whose text shares
  QUALITY_MAX_OVERLAP or more of its 5-word shingles with the other tool pages.
"""

from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SERVER = REPO / "catknows" / "mcp_server.py"
# Hosted-only tools registered through the MCP Apps extension (`@apps.tool(...)`),
# not through `@mcp.tool()`: show_upgrade.
APPS = REPO / "catknows" / "upgrade_app.py"
NOTES = HERE / "tool-notes"
CONTENT = HERE / "content"
OVERVIEW_OUT = CONTENT / "tools.md"
PAGES_DIR = CONTENT / "tools"

sys.path.insert(0, str(HERE))
import site_meta  # noqa: E402

WRITE_SWITCH = "CATKNOWS_ALLOW_WRITE"
LEGAL_URL = f"{site_meta.REPO_URL}/blob/main/LEGAL.md"
TERMS_LINE = ("Skool's terms may forbid automated access, and using catknows could put "
              f"your account at risk. Read [LEGAL.md]({LEGAL_URL}) before you switch "
              "writing on.")

QUALITY_MIN_WORDS = 300      # hand-written words per page
QUALITY_MAX_OVERLAP = 0.40   # share of 5-word shingles also on another tool page
SHINGLE = 5

# The overview's sections. Every tool of the code must be in exactly one.
GROUPS: list[tuple[str, str, list[str]]] = [
    ("Account and setup", "setup", [
        "login_to_skool", "forget_skool_session", "show_upgrade", "update_catknows", "list_my_communities",
        "pull_to_vault", "update_my_profile"]),
    ("Members", "members", [
        "list_members", "search_members", "get_member_profile", "get_follows",
        "get_member_course_progress", "get_member_invoices", "set_member_tier",
        "remove_members"]),
    ("Join requests", "join-requests", [
        "list_join_requests", "review_join_request", "get_join_questions", "set_join_questions"]),
    ("Posts and comments", "posts", [
        "list_posts", "search_community", "get_post", "get_post_comments", "get_post_likes",
        "get_file_download_url", "create_post", "create_comment", "edit_post", "edit_comment",
        "delete_post", "delete_comment", "vote_post", "pin_post", "pin_comment",
        "set_post_comments", "follow_post"]),
    ("Feed categories", "categories", [
        "edit_category"]),
    ("DMs and chat", "dms", [
        "list_chat_channels", "read_dms", "send_dm", "start_dm", "mark_read"]),
    ("Notifications", "notifications", [
        "get_notifications", "get_notification_settings", "set_notification_setting"]),
    ("Classroom and courses", "classroom", [
        "get_classroom", "get_course_tree", "get_video_transcript", "create_course",
        "create_course_item", "update_course_item", "publish_course", "move_course_item",
        "move_course_to_folder", "duplicate_course_item", "delete_course_item",
        "set_course_drip", "create_course_share_key", "import_course"]),
    ("Calendar", "calendar", [
        "get_calendar", "create_calendar_event", "update_calendar_event",
        "delete_calendar_event"]),
    ("Community page and settings", "community", [
        "get_community_about", "get_community_rules", "get_community_levels",
        "get_sidebar_links", "update_about_description", "set_community_images",
        "edit_about_media", "edit_sidebar_link", "set_tier_benefits"]),
    ("Community report", "metrics", [
        "get_community_report"]),
    ("Discovery and leaderboards", "discovery", [
        "get_discovery", "get_discovery_rank", "get_leaderboard", "get_revenue_leaderboard"]),
]

NOTE_SECTIONS = ("params", "why", "ask", "example", "limits", "faq")
NOTE_FIELDS = ("title", "description", "h1", "related")
HEADINGS = {
    "why": None,   # no heading: the page opens with it
    "ask": "What to ask your AI",
    "example": "What comes back",
    "limits": "Limits and gotchas",
}


class ToolError(ValueError):
    """The code, a note or a page breaks a rule. The message names which."""


# -- the code -----------------------------------------------------------------------

@dataclass
class Param:
    name: str
    type: str
    default: str | None   # source text of the default, None = required


@dataclass
class Tool:
    name: str
    write: bool
    only: str            # "" | "hosted" | "local"
    params: list[Param]
    returns: str
    summary: str         # first sentence of the docstring, cleaned for the web

    @property
    def slug(self) -> str:
        return "tools/" + self.name.replace("_", "-")

    @property
    def draft_first(self) -> bool:
        return any(p.name == "confirm" for p in self.params)


_KEEP_CAPS = {"DM", "DMs", "URL", "MCP", "AI", "MRR", "API", "ID", "HTTP", "YAML", "PDF",
              "GIF", "CC", "JSON", "OR", "AND"}


def web_sentence(doc: str) -> str:
    """The docstring's first sentence, written for people: no dashes, no
    shouting (the docstrings capitalise words for the AI's benefit)."""
    first = (doc or "").strip().split("\n")[0].strip()
    m = re.match(r"(.+?[.!?])(\s|$)", first)
    s = m.group(1) if m else first
    s = s.replace(" — ", ", ").replace("—", ", ")
    s = re.sub(r"(\d)–(\d)", r"\1 to \2", s).replace("–", ", ")
    s = re.sub(r"\b[A-Z]{2,}\b", lambda w: w.group(0) if w.group(0) in _KEEP_CAPS
               else w.group(0).lower(), s)
    s = s[0].upper() + s[1:]
    return s if s.endswith((".", "!", "?")) else s + "."


def _hidden_args(tree: ast.Module) -> set[str]:
    """`_HIDDEN_ARGS` of the server: arguments it does not offer over MCP (raw)."""
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "_HIDDEN_ARGS" for t in n.targets):
            return set(ast.literal_eval(n.value))
    return set()


def read_tools(server: Path = SERVER) -> list[Tool]:
    tree = ast.parse(server.read_text(encoding="utf-8"))
    hidden = _hidden_args(tree)
    tools: list[Tool] = []

    def walk(nodes, conds: list[str]) -> None:
        for n in nodes:
            if isinstance(n, ast.If):
                c = ast.unparse(n.test)
                walk(n.body, conds + [c])
                walk(n.orelse, conds + [f"not ({c})"])
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not any(ast.unparse(d) == "mcp.tool()" for d in n.decorator_list):
                    continue
                a = n.args
                defaults = [None] * (len(a.args) - len(a.defaults)) + list(a.defaults)
                params = [Param(x.arg, ast.unparse(x.annotation) if x.annotation else "",
                                ast.unparse(d) if d is not None else None)
                          for x, d in zip(a.args, defaults) if x.arg not in hidden]
                only = ""
                for c in conds:
                    if c == "sessions.enabled()":
                        only = "hosted"
                    elif c == "not sessions.enabled()":
                        only = "local"
                tools.append(Tool(
                    name=n.name,
                    write=any(WRITE_SWITCH in c for c in conds),
                    only=only, params=params,
                    returns=ast.unparse(n.returns) if n.returns else "",
                    summary=web_sentence(ast.get_docstring(n) or n.name)))

    walk(tree.body, [])
    if not tools:
        raise ToolError(f"{server}: no @mcp.tool() functions found")
    if server == SERVER and APPS.exists():
        tools += read_apps_tools(APPS)
    return tools


def read_apps_tools(path: Path) -> list[Tool]:
    """`@apps.tool(name=..., description=CONST)` functions: hosted only, read only."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    consts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                consts[n.targets[0].id] = ast.literal_eval(n.value)
            except ValueError:
                pass
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for d in n.decorator_list:
            if not (isinstance(d, ast.Call) and ast.unparse(d.func) == "apps.tool"):
                continue
            kw = {k.arg: k.value for k in d.keywords}
            name = ast.literal_eval(kw["name"]) if "name" in kw else n.name
            desc = kw.get("description")
            doc = (consts.get(desc.id) if isinstance(desc, ast.Name) else
                   ast.literal_eval(desc) if desc is not None else ast.get_docstring(n))
            a = n.args
            defaults = [None] * (len(a.args) - len(a.defaults)) + list(a.defaults)
            out.append(Tool(
                name=name, write=False, only="hosted",
                params=[Param(x.arg, ast.unparse(x.annotation) if x.annotation else "",
                              ast.unparse(dv) if dv is not None else None)
                        for x, dv in zip(a.args, defaults)],
                returns=ast.unparse(n.returns) if n.returns else "",
                summary=web_sentence(doc or name)))
    return out


def counts(tools: list[Tool]) -> dict[str, int]:
    """What a local install registers: without and with the write switch."""
    local = [t for t in tools if t.only != "hosted"]
    return {"all": len(local), "read": sum(not t.write for t in local),
            "write": sum(t.write for t in local)}


def hosted_counts(tools: list[Tool]) -> dict[str, int]:
    """What the hosted server registers: with the write switch (always on there) and without."""
    hosted = [t for t in tools if t.only != "local"]
    return {"all": len(hosted), "read": sum(not t.write for t in hosted)}


def check_groups(tools: list[Tool]) -> None:
    names = [t.name for t in tools]
    grouped = [n for _, _, members in GROUPS for n in members]
    dup = sorted({n for n in grouped if grouped.count(n) > 1})
    if dup:
        raise ToolError(f"build-tools.py GROUPS: in more than one group: {dup}")
    missing = sorted(set(names) - set(grouped))
    if missing:
        raise ToolError(f"build-tools.py GROUPS: tools in the code but in no group: {missing} "
                        "(add each to a group so /tools lists it)")
    gone = sorted(set(grouped) - set(names))
    if gone:
        raise ToolError(f"build-tools.py GROUPS: names no tool in the code has: {gone}")


# -- the notes ----------------------------------------------------------------------

@dataclass
class Note:
    tool: str
    source: Path
    title: str
    description: str
    h1: str
    related: list[str]
    params: dict[str, str]
    sections: dict[str, str]
    faq: list[tuple[str, str]] = field(default_factory=list)


def read_note(path: Path) -> Note:
    where = f"tool-notes/{path.name}"
    text = path.read_text(encoding="utf-8")
    for bad in ("—", "–", " -- "):
        if bad in text:
            raise ToolError(f"{where}: contains a dash ({bad.strip()!r}); use a comma, "
                            "colon or full stop")
    m = re.match(r"---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise ToolError(f"{where}: must start with a '---' block")
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if k not in NOTE_FIELDS:
            raise ToolError(f"{where}: unknown field {k!r} (allowed: {', '.join(NOTE_FIELDS)})")
        if len(v) >= 2 and v[0] == v[-1] == '"':
            v = v[1:-1].replace('\\"', '"')
        meta[k] = v
    missing = [k for k in NOTE_FIELDS if not meta.get(k)]
    if missing:
        raise ToolError(f"{where}: missing {', '.join(missing)}")
    sections: dict[str, str] = {}
    for block in re.split(r"(?m)^## ", m.group(2))[1:]:
        key, _, body = block.partition("\n")
        key = key.strip()
        if key not in NOTE_SECTIONS:
            raise ToolError(f"{where}: unknown section '## {key}' "
                            f"(allowed: {', '.join(NOTE_SECTIONS)})")
        if key in sections:
            raise ToolError(f"{where}: section '## {key}' twice")
        sections[key] = body.strip()
    missing = [k for k in NOTE_SECTIONS if not sections.get(k) and k != "params"]
    if missing:
        raise ToolError(f"{where}: missing section(s): {', '.join(missing)}")
    params: dict[str, str] = {}
    for line in sections.pop("params", "").splitlines():
        if not line.strip():
            continue
        pm = re.match(r"^-\s+(\w+):\s+(.+)$", line)
        if not pm:
            raise ToolError(f"{where}: params lines are '- name: what it means', got {line!r}")
        params[pm.group(1)] = pm.group(2).strip()
    faq: list[tuple[str, str]] = []
    for qa in re.split(r"(?m)^Q:\s*", sections.pop("faq"))[1:]:
        q, sep, a = qa.partition("\nA:")
        if not sep or not q.strip() or not a.strip():
            raise ToolError(f"{where}: faq entries are 'Q: ...' then 'A: ...'")
        faq.append((" ".join(q.split()), " ".join(a.split())))
    if not 2 <= len(faq) <= 3:
        raise ToolError(f"{where}: {len(faq)} faq entries, want 2 or 3")
    related = [r.strip() for r in meta["related"].split(",") if r.strip()]
    return Note(tool=path.stem, source=path, title=meta["title"], description=meta["description"],
                h1=meta["h1"], related=related, params=params, sections=sections, faq=faq)


def read_notes(notes_dir: Path = NOTES) -> dict[str, Note]:
    if not notes_dir.exists():
        return {}
    return {n.tool: n for n in (read_note(p) for p in sorted(notes_dir.glob("*.md")))}


# -- writing the Markdown -----------------------------------------------------------

def _yaml(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _type_word(t: str) -> str:
    return {"str": "text", "int": "number", "bool": "true / false"}.get(t, t or "any")


def _default_word(p: Param) -> str:
    if p.default is None:
        return "required"
    if p.default in ("''", '""'):
        return "empty"
    if p.default in ("True", "False"):
        return f"`{p.default.lower()}`"
    return f"`{p.default.strip(chr(39))}`" if p.default.startswith("'") else f"`{p.default}`"


def _returns_word(t: Tool) -> str:
    r = t.returns
    if t.draft_first:
        return "a draft first, the result after you confirm"
    if r.startswith("list"):
        return "a list of records (JSON)"
    if r == "str":
        return "a line of text"
    if r.startswith("dict"):
        return "named fields (JSON)"
    return "Skool's data as JSON"


def page_markdown(tool: Tool, note: Note, by_name: dict[str, Tool], updated: str) -> str:
    where = f"tool-notes/{note.source.name}"
    code_params = [p.name for p in tool.params]
    if set(note.params) != set(code_params):
        raise ToolError(f"{where}: params {sorted(note.params)} differ from the code's "
                        f"{sorted(code_params)} for {tool.name}")
    if not 2 <= len(note.related) <= 4:
        raise ToolError(f"{where}: related needs 2 to 4 tools, has {len(note.related)}")
    for r in note.related:
        if r not in by_name:
            raise ToolError(f"{where}: related tool {r!r} does not exist")
    access = ("writes to Skool" if tool.write else "reads, changes nothing on Skool")
    if tool.name == "pull_to_vault":   # reads Skool, but writes on your disk
        access = "reads, changes nothing on Skool; writes files on your computer"
    switch = (f"only with `{WRITE_SWITCH}=1`" if tool.write else "no, on by default")
    where_runs = {"local": "your own computer only (not on the hosted server)",
                  "hosted": "the hosted server only", "": "self-hosted and hosted"}[tool.only]
    facts = [
        "| At a glance | |", "|---|---|",
        f"| Tool name | `{tool.name}` |",
        f"| Reads or writes | {access} |",
        f"| Needs the write switch | {switch} |",
    ]
    if tool.write:
        facts.append(f"| Draft first | {'yes, nothing happens until you confirm' if tool.draft_first else 'no'} |")
    facts += [f"| Runs on | {where_runs} |", f"| Gives back | {_returns_word(tool)} |"]

    rows = ["| Parameter | Type | Default | What it means |", "|---|---|---|---|"]
    for p in tool.params:
        rows.append(f"| `{p.name}` | {_type_word(p.type)} | {_default_word(p)} | "
                    f"{note.params[p.name]} |")

    out = [
        "---",
        f"slug: {tool.slug}",
        f"title: {_yaml(note.title)}",
        f"description: {_yaml(note.description)}",
        f"h1: {_yaml(note.h1)}",
        f"label: {tool.name}",
        f"updated: {updated}",
        "schema: article",
        "faq:",
    ]
    for q, a in note.faq:
        out += [f"  - q: {_yaml(q)}", f"    a: {_yaml(a)}"]
    out += [
        "---",
        "",
        f"<!-- Generated by deploy/web/build-tools.py from catknows/mcp_server.py and "
        f"deploy/web/tool-notes/{note.source.name}. Edit those, then run the build. -->",
        "",
        note.sections["why"],
        "",
        *facts,
        "",
    ]
    for key in ("ask", "example"):
        out += [f"## {HEADINGS[key]}", "", note.sections[key], ""]
    out += ["## Parameters", "", *rows, ""]
    out += [f"## {HEADINGS['limits']}", "", note.sections["limits"], ""]
    if tool.write:
        out += [f"> {TERMS_LINE}", ""]
    out += ["## Related tools", ""]
    for r in note.related:
        out.append(f"- [`{r}`](/{by_name[r].slug}): {by_name[r].summary}")
    out += ["", f"All tools, grouped: [the catknows tool list](/tools).", ""]
    return "\n".join(out)


OVERVIEW_TITLE = "Every catknows tool for Skool, grouped | catknows"
OVERVIEW_DESC = ("All {all} Skool tools of the catknows MCP server: {read} read, {write} write "
                 "once you switch writing on. Grouped, one line each.")


def overview_markdown(tools: list[Tool], notes: dict[str, Note], updated: str) -> str:
    c = counts(tools)
    by_name = {t.name: t for t in tools}
    hosted_only = [t.name for t in tools if t.only == "hosted"]
    local_only = [t.name for t in tools if t.only == "local"]
    out = [
        "---",
        "slug: tools",
        f"title: {_yaml(OVERVIEW_TITLE)}",
        f"description: {_yaml(OVERVIEW_DESC.format(**c))}",
        "h1: Every catknows tool",
        "label: Tools",
        f"updated: {updated}",
        "schema: article",
        "---",
        "",
        "<!-- Generated by deploy/web/build-tools.py from catknows/mcp_server.py. "
        "Do not edit by hand. -->",
        "",
        f"catknows gives your AI {c['all']} tools for Skool. {c['read']} of them read and "
        f"are on from the start, they change nothing on Skool. The other {c['write']} write (post, send a DM, change a course) "
        f"and they only exist once `{WRITE_SWITCH}=1` is set. In your own install you set it "
        "in your MCP config. On the hosted server I set it for everyone, and posting and "
        "commenting there are paused for now. Until the switch is on, your AI can't even see them.",
        "",
        "You never call these by name. You ask your AI something like \"who joined this week?\" "
        "and it picks the tool. This list is for the curious, and for checking what is possible "
        "before you ask.",
        "",
        "Every write tool is draft first: your AI shows you what it would send, and only "
        f"sends it after you say yes. {TERMS_LINE}",
        "",
    ]
    if hosted_only or local_only:
        h = hosted_counts(tools)
        only_here = lambda names: " ".join(  # noqa: E731
            f"`{n}`: {by_name[n].summary}" for n in names)
        out += [
            "The hosted server and your own install differ a little. Only on your own "
            f"computer: {only_here(local_only)} Only on the hosted server: "
            f"{only_here(hosted_only)} So the hosted server has {h['all']} tools, "
            f"{h['read']} of them without the write switch.",
            "",
        ]
    out += [f"Tools with a link have their own page with examples. "
            f"{len(notes)} have one so far.", ""]
    for title, _, members in GROUPS:
        out += [f"## {title}", "", "| Tool | Switch | What it does |", "|---|---|---|"]
        for n in members:
            t = by_name[n]
            name = f"[`{n}`](/{t.slug})" if n in notes else f"`{n}`"
            kind = "write switch needed" if t.write else "on by default"
            if t.only == "hosted":
                kind += " (hosted only)"
            elif t.only == "local":
                kind += " (own computer only)"
            out.append(f"| {name} | {kind} | {t.summary.replace('|', '/')} |")
        out.append("")
    out += ["Want the setup? Start at the [Skool MCP overview](/skool-mcp) or the "
            "[FAQ](/faq).", ""]
    return "\n".join(out)


# -- quality: own words and overlap ------------------------------------------------

def _plain(md: str) -> str:
    md = re.sub(r"(?s)^---\n.*?\n---\n", "", md)
    md = re.sub(r"<!--.*?-->", " ", md, flags=re.S)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    return md


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_']+", _plain(text).lower())


def note_words(note: Note) -> int:
    parts = list(note.sections.values()) + list(note.params.values()) \
        + [f"{q} {a}" for q, a in note.faq]
    return sum(len(words(p)) for p in parts)


def shingles(text: str) -> set[tuple[str, ...]]:
    w = words(text)
    return {tuple(w[i:i + SHINGLE]) for i in range(len(w) - SHINGLE + 1)}


def quality(pages: dict[str, str], notes: dict[str, Note]) -> list[dict]:
    """Per tool page: hand-written words, total words, and the share of its
    5-word shingles that appear on any other tool page (FAQ included, since it
    is visible). Template text counts, as it should."""
    texts = {n: md + "\n" + "\n".join(f"{q} {a}" for q, a in notes[n].faq)
             for n, md in pages.items()}   # the FAQ sits in the front matter
    sh = {n: shingles(t) for n, t in texts.items()}
    rows = []
    for n, md in texts.items():
        others: set = set().union(*(s for m, s in sh.items() if m != n)) if len(sh) > 1 else set()
        mine = sh[n]
        shared = len(mine & others) / len(mine) if mine else 1.0
        rows.append({"tool": n, "own_words": note_words(notes[n]), "words": len(words(md)),
                     "overlap": shared})
    return rows


# Numbers the notes state that the code decides. Each fact: the code file, a
# pattern whose group is the number in the code, and patterns whose group is
# the same number in a note. The build fails when a note says another number
# than the code, or when no note says it any more (then this list is stale).
CODE_FACTS = [
    ("search hits", "catknows/client.py", r"SEARCH_USERS_LIMIT = (\d+)",
     [r"[Nn]ever (?:sends )?more than (\d+)", r"[Aa]t most (\d+) hits", r"only (\d+) results",
      r"limit: 1 to (\d+)"]),
    ("calendar title", "catknows/client.py", r"CALENDAR_TITLE_MAX = (\d+)",
     [r"[Tt]itle at most (\d+) characters"]),
    ("calendar description", "catknows/client.py", r"CALENDAR_DESCRIPTION_MAX = (\d+)",
     [r"description at most (\d+)"]),
    ("rows per call", "catknows/mcp_server.py", r"ceiling = 30 if raw else (\d+)",
     [r"[Aa]t most (\d+) (?:members|posts) per call", r"gives at most (\d+) members"]),
    ("description cut", "catknows/mcp_server.py", r"desc\[:(\d+)\]",
     [r"[Dd]escriptions are cut at (\d+) characters"]),
    ("pause in a pull", "catknows/client.py", r'CATKNOWS_PAGE_DELAY", "([\d.]+)"',
     [r"waits ([\d.]+) seconds"]),
]


def check_code_facts(notes: dict[str, "Note"], repo: Path = REPO) -> None:
    texts = {n: note.source.read_text(encoding="utf-8") for n, note in notes.items()}
    for name, path, code_re, note_res in CODE_FACTS:
        m = re.search(code_re, (repo / path).read_text(encoding="utf-8"))
        if not m:
            raise ToolError(f"code fact '{name}': {code_re!r} not found in {path}")
        want = m.group(1)
        hits = 0
        for n, text in texts.items():
            for rx in note_res:
                for h in re.finditer(rx, text):
                    hits += 1
                    if h.group(1) != want:
                        raise ToolError(f"tool-notes/{n}.md says {h.group(0)!r}, but {path} "
                                        f"has {want} ({name})")
        if not hits:
            raise ToolError(f"code fact '{name}': no note states it any more; "
                            "update CODE_FACTS in build-tools.py")


def check_quality(rows: list[dict]) -> None:
    bad = [r for r in rows if r["own_words"] < QUALITY_MIN_WORDS
           or r["overlap"] >= QUALITY_MAX_OVERLAP]
    if bad:
        raise ToolError("tool pages below the bar (need >= "
                        f"{QUALITY_MIN_WORDS} own words and < {QUALITY_MAX_OVERLAP:.0%} overlap): "
                        + "; ".join(f"{r['tool']} {r['own_words']} words, {r['overlap']:.0%}"
                                    for r in bad))


def check_titles(notes: dict[str, Note]) -> None:
    """No shared scaffold: no 3 opening or closing words used by more than 3
    titles or descriptions."""
    for kind in ("title", "description"):
        for end in ("start", "end"):
            seen: dict[str, list[str]] = {}
            for n in notes.values():
                w = re.findall(r"[\w']+", getattr(n, kind).lower())
                key = " ".join(w[:3] if end == "start" else w[-3:])
                seen.setdefault(key, []).append(n.tool)
            crowded = {k: v for k, v in seen.items() if len(v) > 3}
            if crowded:
                raise ToolError(f"tool notes: {kind}s share their {end} too often: {crowded}")


def table(rows: list[dict]) -> str:
    lines = [f"{'tool':<28} {'own words':>9} {'words':>6} {'overlap':>8}"]
    for r in sorted(rows, key=lambda r: r["tool"]):
        lines.append(f"{r['tool']:<28} {r['own_words']:>9} {r['words']:>6} {r['overlap']:>8.1%}")
    return "\n".join(lines)


# -- build --------------------------------------------------------------------------

_UPDATED = "updated: @@updated@@"
_UPDATED_RE = re.compile(r"(?m)^updated: (\d{4}-\d{2}-\d{2})$")


def _dated(lm: site_meta.Lastmod, key: str, md: str, out: Path) -> str:
    """Fill in `updated:`: the day this page's text last changed (see
    site_meta.Lastmod), not the day of a commit. The first time, the date
    already on disk is kept if the text is the same."""
    seed = None
    if out.exists():
        old = out.read_text(encoding="utf-8")
        m = _UPDATED_RE.search(old)
        if m and _UPDATED_RE.sub(_UPDATED, old, count=1) == md:
            seed = m.group(1)
    return md.replace(_UPDATED, f"updated: {lm.date(key, md, seed=seed)}", 1)


def build(server: Path = SERVER, notes_dir: Path = NOTES,
          content: Path = CONTENT) -> tuple[dict[Path, str], list[dict]]:
    """Everything this script writes, as {path: text}, and the quality rows."""
    lm = site_meta.Lastmod(content / "tools" / "lastmod.json")
    placeholder = _UPDATED.removeprefix("updated: ")
    tools = read_tools(server)
    check_groups(tools)
    by_name = {t.name: t for t in tools}
    notes = read_notes(notes_dir)
    unknown = sorted(set(notes) - set(by_name))
    if unknown:
        raise ToolError(f"tool-notes for tools the code does not have: {unknown}")
    check_titles(notes)
    if notes_dir == NOTES:
        check_code_facts(notes)
    pages: dict[str, str] = {}
    for n, note in notes.items():
        for r in note.related:
            if r not in notes:
                raise ToolError(f"tool-notes/{n}.md: related tool {r!r} has no page "
                                "(link only to tools with a note)")
        pages[n] = page_markdown(by_name[n], note, by_name, placeholder)
    rows = quality(pages, notes)
    check_quality(rows)
    files = {}
    for n, md in pages.items():
        out = content / f"{by_name[n].slug}.md"
        files[out] = _dated(lm, by_name[n].slug, md, out)
    out = content / "tools.md"
    files[out] = _dated(lm, "tools", overview_markdown(tools, notes, placeholder), out)
    files[lm.path] = lm.text()
    return files, rows


def main(argv: list[str]) -> int:
    try:
        files, rows = build()
    except ToolError as err:
        print(f"build-tools: {err}", file=sys.stderr)
        return 1
    if "--table" in argv:
        print(table(rows))
        return 0
    if "--check" in argv:
        stale = [str(p.relative_to(REPO)) for p, text in files.items()
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        on_disk = set(PAGES_DIR.glob("*.md")) if PAGES_DIR.exists() else set()
        stale += [f"{p.relative_to(REPO)} (no note)" for p in on_disk - set(files)]
        if stale:
            print("build-tools: out of date, run python3 deploy/web/build-tools.py:\n  "
                  + "\n  ".join(stale), file=sys.stderr)
            return 1
        print(f"build-tools: {len(files)} files up to date")
        return 0
    if PAGES_DIR.exists():
        for old in PAGES_DIR.glob("*.md"):
            if old not in files:
                old.unlink()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(table(rows))
    print(f"build-tools: /tools + {len(files) - 2} tool pages; now run build-pages.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
