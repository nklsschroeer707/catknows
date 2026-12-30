"""Self-check: the /tools pages of catknows.app stay in step with the MCP server.

What must hold:
* /tools lists exactly the tools the running server registers (names and
  count), plus the hosted-only one, and states the counts the server has
  without and with CATKNOWS_ALLOW_WRITE=1. Compared against the server
  itself (fresh processes, the flag is read at import), not against the AST
  scan build-tools.py uses, so a blind spot in the scan breaks this test.
* Each tool page's parameter table names exactly the parameters the server
  advertises for that tool (its MCP input schema).
* A tool page exists only where a hand-written note exists; every one is
  indexable, in sitemap.xml, linked from /tools, and passes the quality bar
  (>= 300 hand-written words, < 40 % 5-word overlap with the other tool pages).
* Write tool pages carry the Skool terms line with the LEGAL.md link.
* The build refuses a thin note, a note with a dash, a note whose parameters
  differ from the code, and a tool that is in no group of the overview.
* deploy/web/content is what build-tools.py makes (nobody forgot to run it).

Run: python test_tool_pages.py    (no network, no pytest, no Skool login)
"""

from __future__ import annotations

import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "deploy" / "web"

_spec = importlib.util.spec_from_file_location("build_tools", WEB / "build-tools.py")
bt = importlib.util.module_from_spec(_spec)
sys.modules["build_tools"] = bt   # dataclasses look their module up here
_spec.loader.exec_module(bt)

checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    assert cond, msg


_LIST = (
    "import asyncio, json; from catknows import mcp_server as m; "
    "print(json.dumps({t.name: sorted((getattr(t, 'input_schema', None) or getattr(t, 'inputSchema', None) or {}).get('properties', {})) "
    "for t in asyncio.run(m.mcp.list_tools())}))"
)


def served(allow_write: bool) -> dict[str, list[str]]:
    """{tool: [parameter, ...]} as a fresh local server registers them."""
    env = dict(os.environ)
    env["CATKNOWS_ALLOW_WRITE"] = "1" if allow_write else "0"
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH", "")]))
    done = subprocess.run([sys.executable, "-c", _LIST], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, f"could not list the server's tools:\n{done.stderr[-800:]}"
    return json.loads(done.stdout.strip().splitlines()[-1])


with_write = served(True)
without = served(False)
writers = set(with_write) - set(without)
ok(len(with_write) > len(without) > 0, "the write flag should add tools")

# -- the AST scan agrees with the server -------------------------------------------
tools = bt.read_tools()
by_name = {t.name: t for t in tools}
hosted_only = {t.name for t in tools if t.only == "hosted"}
ok(set(by_name) - hosted_only == set(with_write),
   f"AST scan and server differ: {sorted((set(by_name) - hosted_only) ^ set(with_write))}")
ok({t.name for t in tools if t.write} == writers, "AST write flag differs from the server's")
ok(bt.counts(tools) == {"all": len(with_write), "read": len(without), "write": len(writers)},
   f"counts {bt.counts(tools)}")

# -- /tools lists every tool, with the right counts --------------------------------
overview = (WEB / "pages" / "tools.html").read_text(encoding="utf-8")
rows = re.findall(r"<tr><td[^>]*>(?:<a href=\"(/tools/[a-z-]+)\">)?<code>(\w+)</code>", overview)
listed = [name for _, name in rows]
ok(len(listed) == len(set(listed)), "a tool is listed twice on /tools")
ok(set(listed) == set(with_write) | hosted_only,
   f"/tools and the server differ: {sorted(set(listed) ^ (set(with_write) | hosted_only))}")
text = html.unescape(re.sub(r"<[^>]+>", "", overview))
ok(f"catknows gives your AI {len(with_write)} tools for Skool. {len(without)} of them read"
   in text, "/tools states the wrong totals")
ok(f"The other {len(writers)} write" in text, "/tools states the wrong number of write tools")
ok("CATKNOWS_ALLOW_WRITE=1" in text, "/tools must name the write switch")
ok("—" not in text and "–" not in text, "/tools contains a dash")

# -- tool pages: one per note, all indexable and linked ---------------------------
notes = bt.read_notes()
pages_dir = WEB / "pages" / "tools"
built = {p.stem.replace("-", "_") for p in pages_dir.glob("*.html")}
ok(built == set(notes), f"pages without notes or notes without pages: {sorted(built ^ set(notes))}")
linked = {href for href, _ in rows if href}
ok(linked == {f"/{by_name[n].slug}" for n in notes}, "every tool page is linked from /tools, no other")
sitemap = (WEB / "sitemap.xml").read_text(encoding="utf-8")
ok("https://catknows.app/tools<" in sitemap, "/tools missing in sitemap.xml")
for n in notes:
    url = f"https://catknows.app/{by_name[n].slug}"
    page = (pages_dir / f"{by_name[n].slug.split('/')[1]}.html").read_text(encoding="utf-8")
    ok(f"<loc>{url}</loc>" in sitemap, f"{n}: not in sitemap.xml")
    ok('content="noindex"' not in page, f"{n}: tool pages of the first batch are indexable")
    ok('href="/tools"' in page, f"{n}: no link back to /tools")
    table = page.split('id="parameters"', 1)[1].split("</table>", 1)[0]
    params = re.findall(r"<tr><td[^>]*><code>(\w+)</code></td>", table)
    ok(params == [p.name for p in by_name[n].params], f"{n}: parameter table order {params}")
    ok(sorted(params) == with_write[n], f"{n}: parameters {params}, server has {with_write[n]}")
    terms = "Skool&#x27;s terms may forbid automated access" in page or \
        "Skool's terms may forbid automated access" in page
    # Write tools, plus the one bulk reader (pull_to_vault: hundreds of calls).
    risky = n in writers or n == "pull_to_vault"
    ok(terms == risky, f"{n}: Skool terms line {'missing' if risky else 'on a read tool'}")
    if risky:
        ok(bt.LEGAL_URL in page, f"{n}: no LEGAL.md link")
    body = html.unescape(re.sub(r"<[^>]+>", "", page.split("<article", 1)[1]))
    ok("—" not in body and "–" not in body, f"{n}: page contains a dash")

# -- hand-written pages state counts the code has ---------------------------------
# The guides write their numbers by hand ("84 tools: 35 only read, 49 write").
# Every such number must be one the code has, for your own install or for the
# hosted server (which adds show_upgrade and forget_skool_session, drops
# pull_to_vault). Blog posts are dated and keep their numbers.
c, h = bt.counts(tools), bt.hosted_counts(tools)
tool_ok = {c["all"], c["read"], h["all"], h["read"]}
read_ok = {c["read"], h["read"]}
for md in sorted((WEB / "content").rglob("*.md")):
    rel = md.relative_to(WEB / "content").as_posix()
    if rel.startswith(("tools/", "blog/")) or rel == "tools.md":
        continue
    src = re.sub(r"<!--.*?-->", "", md.read_text(encoding="utf-8"), flags=re.S)
    for m in re.finditer(r"\b(\d+) (?:MCP |Skool )?tools\b", src):
        ok(int(m[1]) in tool_ok, f"{rel}: says {m[0]!r}, the code has {sorted(tool_ok)}")
    for m in re.finditer(r"\b(\d+) (?:only )?read(?:ing)?\b", src):
        ok(int(m[1]) in read_ok, f"{rel}: says {m[0]!r}, the code has {sorted(read_ok)} reading tools")
    # The write switch exists only on your own install, so these mean its counts.
    for m in re.finditer(r"\bwith it (?:all )?(\d+)\b", src):
        ok(int(m[1]) == c["all"], f"{rel}: says {m[0]!r}, your own install has {c['all']}")
    for m in re.finditer(r"\b(\d+) writ(?:e|ing)\b", src):
        ok(int(m[1]) == c["write"], f"{rel}: says {m[0]!r}, the code has {c['write']} writing tools")
ok(f"So the hosted server has {h['all']} tools, {h['read']} of them without the write switch." in text,
   "/tools states the wrong hosted count")

# -- quality bar -------------------------------------------------------------------
files, quality = bt.build()
ok(len(quality) == len(notes), "quality rows")
for r in quality:
    ok(r["own_words"] >= bt.QUALITY_MIN_WORDS, f"{r['tool']}: {r['own_words']} own words")
    ok(r["overlap"] < bt.QUALITY_MAX_OVERLAP, f"{r['tool']}: overlap {r['overlap']:.0%}")


def refuses(why: str, *, note_edit=None, server_edit=None):
    with tempfile.TemporaryDirectory() as d:
        nd = Path(d, "notes")
        shutil.copytree(bt.NOTES, nd)
        server = bt.SERVER
        if note_edit:
            note_edit(nd)
        if server_edit:
            server = Path(d, "mcp_server.py")
            server.write_text(server_edit(bt.SERVER.read_text(encoding="utf-8")), encoding="utf-8")
        try:
            bt.build(server=server, notes_dir=nd, content=Path(d, "content"))
        except bt.ToolError:
            ok(True, why)
            return
    ok(False, f"build accepted: {why}")


def _thin(nd: Path):
    """The real front matter and parameters, one line per section."""
    p = nd / "list_members.md"
    head = p.read_text(encoding="utf-8").split("## why", 1)[0]
    p.write_text(head + "## why\nLists members.\n\n## ask\n- \"Who joined?\"\n\n"
                 "## example\nA table.\n\n## limits\n- 200 per call.\n\n"
                 "## faq\nQ: Free?\nA: Yes.\nQ: Emails?\nA: No.\n", encoding="utf-8")


def _copy(nd: Path):
    """A second page that is mostly the first one: same text, other tool."""
    src = (nd / "list_members.md").read_text(encoding="utf-8")
    dst = (nd / "search_members.md").read_text(encoding="utf-8")
    keep = dst.split("## why", 1)[0]
    body = src.split("## why", 1)[1]
    (nd / "search_members.md").write_text(keep + "## why" + body, encoding="utf-8")


refuses("a thin note (< 300 own words)", note_edit=_thin)
refuses("a near copy of another page", note_edit=lambda nd: _copy(nd))
refuses("a dash in a note", note_edit=lambda nd: (nd / "list_posts.md").write_text(
    (nd / "list_posts.md").read_text(encoding="utf-8").replace("slowly.", "slowly — sadly."),
    encoding="utf-8"))
refuses("a parameter the code doesn't have", note_edit=lambda nd: (nd / "read_dms.md").write_text(
    (nd / "read_dms.md").read_text(encoding="utf-8").replace("## why", "- since: made up.\n\n## why"),
    encoding="utf-8"))
refuses("a note for a tool that doesn't exist", note_edit=lambda nd: shutil.copy(
    nd / "read_dms.md", nd / "no_such_tool.md"))
refuses("a new tool in no group", server_edit=lambda src: src + (
    "\n\n@mcp.tool()\ndef brand_new_tool() -> dict:\n    \"\"\"New.\"\"\"\n    return {}\n"))

# -- numbers in the notes are bound to the code -------------------------------------
from types import SimpleNamespace  # noqa: E402
real_notes = bt.read_notes()
bt.check_code_facts(real_notes)
ok(True, "the notes' numbers match the code")
with tempfile.TemporaryDirectory() as d:
    for wrong in ("Never more than 5 hits.", "Title at most 40 characters.",
                  "One call gives at most 500 members.", "catknows waits 0.3 seconds between"):
        f = Path(d, "x.md")
        f.write_text(wrong)
        try:
            bt.check_code_facts({**real_notes, "x": SimpleNamespace(source=f)})
        except bt.ToolError:
            ok(True, f"refuses {wrong!r}")
        else:
            ok(False, f"accepted a number the code does not have: {wrong!r}")
    tree = Path(d, "repo")   # the code changes, the note does not: the build must notice
    (tree / "catknows").mkdir(parents=True)
    for name in ("client.py", "mcp_server.py"):
        (tree / "catknows" / name).write_text((ROOT / "catknows" / name).read_text())
    cp = tree / "catknows" / "client.py"
    cp.write_text(cp.read_text().replace("SEARCH_USERS_LIMIT = 7", "SEARCH_USERS_LIMIT = 5"))
    try:
        bt.check_code_facts(real_notes, repo=tree)
    except bt.ToolError:
        ok(True, "SEARCH_USERS_LIMIT 7 -> 5 breaks the build")
    else:
        ok(False, "SEARCH_USERS_LIMIT changed and the notes still say 7")

# -- what is on disk is what the build makes ---------------------------------------
stale = [str(p) for p, t in files.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
ok(not stale, f"run python3 deploy/web/build-tools.py: {stale}")
ok(bt.main(["--check"]) == 0, "build-tools --check fails")
_Lastmod = bt.site_meta.Lastmod
bt.site_meta.Lastmod = lambda path: _Lastmod(path, today="2099-01-01")
try:
    ok(bt.main(["--check"]) == 0, "build-tools --check must not depend on today's date")
finally:
    bt.site_meta.Lastmod = _Lastmod

print(f"tool pages self-check OK ({checks} checks, {len(listed)} tools on /tools, "
      f"{len(notes)} tool pages)")
print(bt.table(quality))
