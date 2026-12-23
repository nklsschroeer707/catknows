"""The docs must say what the server does. Run: python test_mcp_tools_doc.py

    python test_mcp_tools_doc.py           # check (no network, no pytest)
    python test_mcp_tools_doc.py --write   # regenerate docs/TOOLS.md

Every check reads the real catalog, the way a client gets it (`list_tools()`
over an in-process MCP client), in fresh processes without and with
CATKNOWS_ALLOW_WRITE=1 (the flag is read at import). Nothing is kept by hand.

1. docs/TOOLS.md is exactly what the served catalog generates: one row per
   tool, its kind, its arguments, the first paragraph of its description. A
   tool change without `--write` fails here. The source scan of @mcp.tool()
   and the served catalog must agree, or the check is blind.
2. The tool counts in README.md, AGENTS.md and the catknows-update skill
   (written `**35 tools**` and `**75 tools**`) equal what the server
   registers without and with the write flag; so does every plain "N tools"
   in the package and registry texts (EXTRA_COUNT_DOCS).
3. Every tool that exists only with the flag is a write row in TOOLS.md.

On the hosted-mcp branch (a tree with deploy/) the hosted server has other
tools and descriptions and its own pages (deploy/web/build-tools.py), so
check 1 skips the exact comparison there and `--write` refuses: TOOLS.md
describes the open-source server and is written on main only.
"""
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
TOOLS_MD = ROOT / "docs" / "TOOLS.md"
HOSTED_TREE = (ROOT / "deploy" / "web" / "build-tools.py").is_file()

# Files that state the tool counts, as `**N tools**`: first the number without
# the write flag, then the number with it.
COUNT_DOCS = ("README.md", "AGENTS.md", ".claude/skills/catknows-update/SKILL.md")
COUNT_RE = re.compile(r"\*\*(\d+) tools\*\*")
# Files that state a count in plain words ("75 tools", "35 tools"): every
# such number must be one of the two real counts.
EXTRA_COUNT_DOCS = ("pyproject.toml", "packaging/skool-mcp-server/pyproject.toml",
                    "packaging/skool-mcp-server/README.md", "server.json", "llms-install.md")
PLAIN_COUNT_RE = re.compile(r"\b(\d+) tools\b")

_LIST_TOOLS = r"""
import asyncio, json
from catknows import mcp_server as m
from mcp import Client

async def served():
    async with Client(m.mcp) as client:
        return (await client.list_tools()).tools

out = []
for t in asyncio.run(served()):
    a = t.annotations
    out.append({"name": t.name, "description": t.description or "",
                "schema": t.input_schema,
                "read_only": bool(a and a.read_only_hint)})
print(json.dumps(out))
"""

_CACHE: dict[bool, list[dict]] = {}


def _catalog(allow_write: bool) -> list[dict]:
    """The served catalog from a fresh process (the flag is read at import)."""
    if allow_write not in _CACHE:
        env = dict(os.environ)
        env["CATKNOWS_ALLOW_WRITE"] = "1" if allow_write else "0"
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH", "")]))
        done = subprocess.run([sys.executable, "-c", _LIST_TOOLS], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, f"could not list the server's tools:\n{done.stderr[-800:]}"
        _CACHE[allow_write] = json.loads(done.stdout.strip().splitlines()[-1])
    return _CACHE[allow_write]


def _server_tools(allow_write: bool) -> list[str]:
    return sorted(t["name"] for t in _catalog(allow_write))


# -- docs/TOOLS.md ----------------------------------------------------------------

_ORDER = {"read": 0, "local": 1, "write": 2}


def _kind(tool: dict, default_names: set[str]) -> str:
    if tool["name"] not in default_names:
        return "write"
    return "read" if tool["read_only"] else "local"


def _arguments(schema: dict) -> str:
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    return ", ".join(name if name in required else f"{name}?" for name in props)


def _summary(description: str) -> str:
    """The description's first paragraph (its opening line), on one line."""
    return " ".join(description.strip().split("\n\n")[0].split())


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def render() -> str:
    default = {t["name"] for t in _catalog(allow_write=False)}
    tools = _catalog(allow_write=True)
    rows = sorted(tools, key=lambda t: (_ORDER[_kind(t, default)], t["name"]))
    counts = {k: sum(1 for t in tools if _kind(t, default) == k) for k in _ORDER}
    lines = [
        "# Tools",
        "",
        "Generated from the served MCP catalog by `python test_mcp_tools_doc.py --write`;",
        "do not edit by hand. The full description of each tool is what",
        "`list_tools()` returns; this is the map.",
        "",
        f"{len(default)} tools by default, {len(tools)} with `CATKNOWS_ALLOW_WRITE=1`:",
        f"{counts['read']} read, {counts['local']} local, {counts['write']} write.",
        "",
        "- **read**: always on, only reads Skool (`_READ_ONLY`).",
        "- **local**: always on, acts on this machine (login, vault, update).",
        "- **write**: only with `CATKNOWS_ALLOW_WRITE=1`, acts as the user, draft",
        "  first (`_DESTRUCTIVE`).",
        "",
        "Arguments: `?` = optional.",
        "",
        "| Tool | Kind | Arguments | What it does |",
        "|---|---|---|---|",
    ]
    for t in rows:
        lines.append(f"| `{t['name']}` | {_kind(t, default)} | {_cell(_arguments(t['schema']))} "
                     f"| {_cell(_summary(t['description']))} |")
    return "\n".join(lines) + "\n"


def _rows(doc: str) -> dict[str, str]:
    """Tool name -> kind, from the table in TOOLS.md."""
    return dict(re.findall(r"^\| `(\w+)` \| (\w+) \|", doc, flags=re.M))


def test_tools_md_matches_the_catalog():
    src = (ROOT / "catknows" / "mcp_server.py").read_text(encoding="utf-8")
    tools = re.findall(r"@mcp\.tool\(\)\s*\n\s*def\s+(\w+)", src)
    assert tools, "no tools found — did the @mcp.tool() decorator change?"
    served = _server_tools(allow_write=True)
    # forget_skool_session exists only with per-user sessions on (the hosted
    # server), which this local process does not have.
    assert sorted(set(tools) - {"forget_skool_session"}) == served, (
        f"source scan and server differ: {sorted(set(tools) ^ set(served))}")
    doc = TOOLS_MD.read_text(encoding="utf-8")
    missing = sorted(set(served) - set(_rows(doc)))
    assert not missing, f"tools without a row in docs/TOOLS.md: {missing}"
    if not HOSTED_TREE:
        assert doc == render(), (
            "docs/TOOLS.md is out of date: run `python test_mcp_tools_doc.py --write`")
    return len(served)


def test_tool_counts_match_the_server():
    default = len(_server_tools(allow_write=False))
    with_write = len(_server_tools(allow_write=True))
    assert default < with_write, "the write flag should add tools"
    for rel in COUNT_DOCS:
        text = (ROOT / rel).read_text(encoding="utf-8")
        found = [int(n) for n in COUNT_RE.findall(text)]
        assert found == [default, with_write], (
            f"{rel} says {found} tools (as `**N tools**`), the server has "
            f"{[default, with_write]} (without, with CATKNOWS_ALLOW_WRITE=1)")
    for rel in EXTRA_COUNT_DOCS:
        path = ROOT / rel
        if not path.exists():
            continue
        found = [int(n) for n in PLAIN_COUNT_RE.findall(path.read_text(encoding="utf-8"))]
        assert found, f"{rel} no longer states a tool count — drop it from EXTRA_COUNT_DOCS"
        wrong = [n for n in found if n not in (default, with_write)]
        assert not wrong, (
            f"{rel} says {wrong} tools, the server has {default} without and "
            f"{with_write} with CATKNOWS_ALLOW_WRITE=1")


def test_every_write_tool_is_a_write_row():
    writers = sorted(set(_server_tools(allow_write=True)) - set(_server_tools(allow_write=False)))
    assert writers, "no write tools found — did the write flag change?"
    rows = _rows(TOOLS_MD.read_text(encoding="utf-8"))
    wrong = [t for t in writers if rows.get(t) != "write"]
    assert not wrong, f"write tools not marked write in docs/TOOLS.md: {wrong}"


if __name__ == "__main__":
    if "--write" in sys.argv:
        if HOSTED_TREE:
            sys.exit("docs/TOOLS.md describes the open-source server: write it on main, "
                     "it reaches hosted-mcp by merge")
        TOOLS_MD.write_text(render(), encoding="utf-8")
        print(f"wrote {TOOLS_MD.relative_to(ROOT)} ({len(_server_tools(True))} tools)")
        sys.exit(0)
    n = test_tools_md_matches_the_catalog()
    test_tool_counts_match_the_server()
    test_every_write_tool_is_a_write_row()
    print(f"ok — docs/TOOLS.md lists all {n} tools"
          f"{' (exact match skipped on hosted-mcp)' if HOSTED_TREE else ' and is current'}, "
          "counts match the server, writers marked")
