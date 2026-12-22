"""Self-check: the tool catalog stays lean, and no tool gets harder to call.

A client that loads every tool up front pays for the whole catalog on every
request. The server drops what says nothing (docstring indentation, the
`title` pydantic generates for each argument) and the descriptions are kept
short. This test reads the catalog the way a client gets it, through a real
MCP client, in-process, and holds three lines:

1. Nothing an agent needs is gone: every argument of every tool is still in
   the schema, with its type, its default and its place in `required`.
2. The dead weight stays out: no indented description, no generated title.
3. The catalog does not quietly grow back: a size budget, in characters.

Run: python test_catalog_lean.py    (no network, no pytest)
"""

import asyncio
import inspect
import json
import os

os.environ.setdefault("CATKNOWS_ALLOW_WRITE", "1")  # the whole catalog, writers included

import catknows.mcp_server as m  # noqa: E402

# Name + description + input schema of all tools, as JSON. Measured 2026-12-08:
# 63,153 before the cleanup, about 46,000 after. Raise it on purpose, with a
# new tool, not by accident with a longer text. Raised on 2026-12-19 for 19
# new tools (4 read, 15 write; 83 in all): 61,835 measured; hosted-mcp carries
# one tool more and measures 63,376. Raised on 2026-12-20 for set_tier_benefits
# (84 in all) to 65,000: 63,200 measured here, 64,341 on hosted-mcp after
# the merge. Raised on 2026-12-21 for get_join_questions and
# set_join_questions (86 in all) to 67,000: 65,226 measured here, hosted-mcp
# about 66,400 after the merge. With remove_members (87 in all) and a shorter
# set_join_questions text on 2026-12-22: 65,591 here, about 66,700 on
# hosted-mcp. Shorten a description before the next raise.
BUDGET_CHARS = 67_000


def _titles(node, path=""):
    """Paths of generated `title` strings left in a schema."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "title" and isinstance(value, str):
                yield path or "/"
            elif key not in m._SCHEMA_DATA:
                yield from _titles(value, f"{path}/{key}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _titles(value, f"{path}/{i}")


def _without_titles_keeps_what_matters() -> None:
    schema = {
        "title": "fooArguments", "type": "object", "required": ["title"],
        "properties": {
            "title": {"title": "Title", "type": "string", "default": ""},
            "mode": {"title": "Mode", "enum": ["title", "body"], "default": "title"},
            "extra": {"title": "Extra", "default": {"title": "kept, it is data"}},
            "either": {"title": "Either", "anyOf": [{"type": "string", "title": "S"}, {"type": "null"}]},
        },
    }
    assert m._without_titles(schema) == {
        "type": "object", "required": ["title"],
        "properties": {
            "title": {"type": "string", "default": ""},
            "mode": {"enum": ["title", "body"], "default": "title"},
            "extra": {"default": {"title": "kept, it is data"}},
            "either": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        },
    }
    assert "title" in schema and "title" in schema["properties"]["mode"], "the input is not changed"


async def _served() -> list:
    from mcp import Client

    async with Client(m.mcp) as client:
        return (await client.list_tools()).tools


def _catalog(tools: list) -> int:
    assert tools, "the server lists no tools"
    size = 0
    for tool in tools:
        name, desc, schema = tool.name, tool.description or "", tool.input_schema
        assert desc.strip(), f"{name}: a tool without a description is never picked"
        assert desc == inspect.cleandoc(desc), f"{name}: the description carries source indentation"
        left = list(_titles(schema))
        assert not left, f"{name}: generated titles are back at {left}"

        # Every argument the function takes is still there for the caller.
        fn = inspect.unwrap(m.mcp._tool_manager.get_tool(name).fn)
        props = schema.get("properties", {})
        for arg, p in inspect.signature(fn).parameters.items():
            if arg in ("ctx", "context"):
                continue
            assert arg in props, f"{name}: argument {arg} fell out of the schema"
            spec = props[arg]
            assert any(k in spec for k in ("type", "anyOf", "$ref", "enum")), \
                f"{name}.{arg}: no type left"
            if p.default is inspect.Parameter.empty:
                assert arg in schema.get("required", []), f"{name}.{arg}: must stay required"
            else:
                assert "default" in spec, f"{name}.{arg}: the default is gone"
        size += len(json.dumps({"name": name, "description": desc, "input_schema": schema}))
    assert size <= BUDGET_CHARS, (
        f"the catalog grew to {size} characters (budget {BUDGET_CHARS}): "
        "shorten a description, or raise the budget on purpose")
    return size


def main() -> None:
    _without_titles_keeps_what_matters()
    tools = asyncio.run(_served())
    size = _catalog(tools)
    print(f"ok: {len(tools)} tools, catalog {size} characters (budget {BUDGET_CHARS}), "
          "every argument still in its schema")


if __name__ == "__main__":
    main()
