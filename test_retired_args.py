"""Self-check: a switch that is gone gets a word, not silence.

0.3.0 took `raw` out of the catalog. A saved prompt that still sends it got
the compact answer and no hint, so it looked for fields that were not there.
Now the answer says so, once, in the shape the tool answers in. Calls without
the switch, and Python callers, see no change.

Run: python test_retired_args.py    (no network, no pytest)
"""

import asyncio
import inspect
import json

import catknows.mcp_server as m
from catknows.client import MemberList


class _Client:
    def members(self, slug, **kw):
        out = MemberList([{"id": "u1", "name": "anna", "metadata": {},
                           "member": {"id": "m1", "approvedAt": "2026-12-20T10:00:00Z"}}])
        out.is_staff = True
        return out

    def chat_messages(self, channel_id, count=30):
        return {"messages": [], "has_more_before": False}

    def profile(self, name, slug):
        return None


async def _call(name, args):
    from mcp import Client

    async with Client(m.mcp) as client:
        res = await client.call_tool(name, args)
        assert not res.is_error, res
        return res.structured_content or json.loads(res.content[0].text)


def _served(name, **args):
    real = m._get_client
    m._get_client = lambda: _Client()
    try:
        return asyncio.run(_call(name, args))
    finally:
        m._get_client = real


def main() -> None:
    rows = _served("list_members", community_slug="cats", raw=True)["result"]
    assert rows[0]["name"] == "anna" and "metadata" not in rows[0], "still the compact answer"
    assert len(rows) == 2 and "raw" in rows[1]["ignored_argument"], rows
    assert "joined_at" in rows[1]["ignored_argument"], "it names what to use instead"

    dms = _served("read_dms", channel_id="c1", raw=True)
    assert "raw" in dms["ignored_argument"] and dms["messages"] == [], dms

    for args in ({}, {"raw": False}):
        assert len(_served("list_members", community_slug="cats", **args)["result"]) == 1, args
        assert "ignored_argument" not in _served("read_dms", channel_id="c1", **args)
    assert _served("get_member_profile", user_name="x", community_slug="cats",
                   raw=True).get("result") is None, "nothing found stays nothing"

    # Every tool that takes a hidden argument answers in a shape that can carry the note.
    for tool in m.mcp._tool_manager.list_tools():
        sig = inspect.signature(inspect.unwrap(tool.fn))
        if set(m._HIDDEN_ARGS) & set(sig.parameters):
            assert any(t in str(sig.return_annotation) for t in ("dict", "list", "Any")), tool.name
    print("ok: raw is answered with a note over MCP, other calls unchanged")


if __name__ == "__main__":
    main()
