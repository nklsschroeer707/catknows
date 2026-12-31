"""Self-check: no answer sent over MCP can be mistaken for an MCP envelope.

ChatGPT showed `get_post` as `{}` three times although the server answered in
full. Several people report the same for tools whose JSON text has `content` at
the top: it looks like the `content` field of an MCP result (not confirmed by
OpenAI). So the shared way out of every tool (`_wire_names`) lets no such key
through, and get_post also sends structuredContent.

- every registered tool passes that way out, on a local and on a hosted server;
- it holds for dicts, for each row of a list (each is a text block of its own),
  for drafts and for answers with `ignored_argument`;
- a post's text is `text` in get_post, list_posts and search_community, whole;
- Python callers keep `content`.

Run: python test_wire_names.py    (no network, no pytest)
"""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("CATKNOWS_ALLOW_WRITE", "1")

if "--hosted" in sys.argv:
    from cryptography.fernet import Fernet

    _tmp = tempfile.TemporaryDirectory()
    os.environ["CATKNOWS_SESSION_DIR"] = str(Path(_tmp.name, "sessions"))
    os.environ["CATKNOWS_SESSION_KEY"] = Fernet.generate_key().decode()
    os.environ["CATKNOWS_BILLING_DIR"] = str(Path(_tmp.name, "billing"))
    os.environ["CATKNOWS_QUOTA_DB"] = str(Path(_tmp.name, "free.sqlite"))

import catknows.mcp_server as m  # noqa: E402
from catknows import upgrade_app  # noqa: E402

ENVELOPE = {"content", "structuredContent", "isError", "_meta"}
LONG = "Hello there. " * 300  # list_posts cuts at 1,000 characters
TREE = {"post": {"id": "a" * 32, "name": "my-post",
                 "metadata": {"title": "T", "content": LONG}, "user": {"name": "u"}}}


class _Client:
    def post_detail(self, slug, name):
        return {"postTree": TREE}

    def posts(self, slug, **kw):
        return [TREE, TREE]

    def search(self, slug, query, **kw):
        return {"postTrees": [TREE], "totalPosts": 1}

    def post_categories(self, slug, **kw):
        return []

    def chat_messages(self, channel, **kw):
        return {"messages": [{"id": "m1", "metadata": {"content": "hi", "src": "u1"}}]}

    def group_id_for(self, slug, **kw):
        return "g" * 32

    def comments(self, post_id, gid):
        return {"post_tree": {"children": [
            {"post": {"id": "c1", "metadata": {"content": "a comment"}}}]}}

    def post_by_id(self, post_id, *, fresh=False):
        return {"id": post_id, "metadata": {"title": "T", "content": LONG}}


def _blocks(res):
    """The text blocks as a client reads them; every one free of envelope names."""
    out = []
    for block in res.content:
        try:
            data = json.loads(block.text)
        except ValueError:
            continue
        for d in data if isinstance(data, list) else [data]:
            if isinstance(d, dict):
                assert not ENVELOPE & set(d), sorted(ENVELOPE & set(d))
                out.append(d)
    return out


def every_tool_takes_the_shared_way_out():
    own = {"show_upgrade"} if "--hosted" in sys.argv else set()  # registered by the Apps extension
    tools = m.mcp._tool_manager.list_tools()
    assert len(tools) > 70 and own <= {t.name for t in tools}
    for tool in tools:
        fn, found = tool.fn, False
        while fn is not None:
            found = found or getattr(fn, "wire_names", False)
            fn = getattr(fn, "__wrapped__", None)
        assert found or tool.name in own, f"{tool.name} is registered past _wire_names"


def the_rule_itself():
    out = m._wire({"content": "x", "structuredContent": 1, "isError": False, "_meta": {}, "id": 1})
    assert out == {"text": "x", "structured_content": 1, "is_error": False, "meta": {}, "id": 1}, out
    assert m._wire({"text": "a", "content": "b"}) == {"text": "a", "content_value": "b"}, "nothing is lost"
    assert m._wire([{"content": "x"}, "s"]) == [{"text": "x"}, "s"]
    draft = {"status": "DRAFT", "would_post": {"title": "t", "content": "x"}}
    assert m._wire(draft) == draft, "a draft names the arguments of its tool"
    row = {"content": "x"}
    m._wire(row)
    assert row == {"content": "x"}, "the caller's object stays as it was"


async def over_the_wire():
    from mcp import Client

    @m.mcp.tool()
    def _probe_envelope(raw: bool = False) -> dict:
        """Probe."""
        return {"content": "c", "isError": True, "status": "ok"}

    async with Client(m.mcp) as client:
        async def call(name, **args):
            res = await client.call_tool(name, args)
            assert not res.is_error, (name, res.content)
            return res, _blocks(res)

        tools = {t.name: t for t in (await client.list_tools()).tools}
        res, (post,) = await call("get_post", community_slug="s", post_name="my-post")
        assert post["text"] == LONG and post["title"] == "T", "the whole text, under one clear name"
        assert res.structured_content == post, res.structured_content
        assert (tools["get_post"].output_schema or {}).get("type") == "object"
        assert "`text`" in tools["get_post"].description, "the description names the field"

        res, rows = await call("list_posts", community_slug="s")
        assert len(rows) == 2 and rows[0]["truncated"] and rows[0]["text"].startswith("Hello")
        assert res.structured_content["result"] == rows
        _, (found,) = await call("search_community", community_slug="s", query="x")
        assert set(found["results"][0]) == set(rows[0]), "same fields as list_posts"
        _, (note, *_) = await call("get_post_comments", community_slug="s", post_id="a" * 32)
        assert note["text"] == "a comment"
        _, (dms,) = await call("read_dms", channel_id="c")
        assert dms["messages"][0]["content"] == "hi"

        _, (probe,) = await call("_probe_envelope", raw=True)
        assert probe["text"] == "c" and probe["is_error"] is True and "ignored_argument" in probe

        for name, args in (
                ("send_dm", {"channel_id": "c", "content": "hello"}),
                ("create_post", {"community_slug": "s", "title": "t", "content": "hello", "labels": "x"}),
                ("create_comment", {"community_slug": "s", "post_id": "p", "content": "hello"}),
                ("edit_post", {"community_slug": "s", "post_id": "a" * 32, "content": "hello"}),
                ("delete_post", {"community_slug": "s", "post_id": "a" * 32})):
            _, (draft, *_) = await call(name, **args)
            assert "hello" in json.dumps(draft) or "would_delete" in draft, (name, draft)

        if "--hosted" in sys.argv:
            res, (card,) = await call("show_upgrade")
            assert res.structured_content == card, card

            @m.mcp.tool()
            def _probe_notice() -> dict:
                """Probe."""
                upgrade_app.CALL.get()["notice"] = "3 free requests left"
                return {"content": "c"}

            res, (probe,) = await call("_probe_notice")
            assert probe == {"text": "c"} and res.content[-1].text == "3 free requests left"


def python_callers_keep_content():
    assert m.get_post("s", "my-post")["content"] == LONG
    assert all("content" in r and "text" not in r for r in m.list_posts("s"))


if __name__ == "__main__":
    m._get_client = lambda *a, **k: _Client()
    every_tool_takes_the_shared_way_out()
    the_rule_itself()
    python_callers_keep_content()
    asyncio.run(over_the_wire())
    if "--hosted" not in sys.argv:
        done = subprocess.run([sys.executable, __file__, "--hosted"], timeout=120)
        assert done.returncode == 0, "the hosted server fails the same checks"
        print("ok: no MCP field name on top of any answer, local and hosted")
