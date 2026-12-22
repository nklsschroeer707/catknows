"""Self-check: over MCP, confirm=true writes only after its draft was shown.

The server enforces draft-first instead of asking for it in every tool
description. A write tool called over MCP with confirm=true runs only when
the same tool returned the draft for the same arguments (confirm and
draft_id aside) in this process within the window; otherwise it answers with
that draft and writes nothing. A confirm that went through uses its draft
up. Python callers (scripts, bridges) call the module functions, which are
not gated.

These calls go through a real in-process MCP client, the way a host calls.

Run: python test_draft_gate.py    (no network, no pytest)
"""

import asyncio
import json
import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402

SLUG = "my-community"
POST = "a" * 32


class _Client:
    def __init__(self):
        self.writes = []

    def group_id_for(self, slug, for_write=False):
        return "g" * 32

    def follow_post(self, post_id, follow=True):
        self.writes.append((post_id, follow))
        return {}


def _call(c, name, **args):
    from mcp import Client

    async def run():
        async with Client(m.mcp) as client:
            res = await client.call_tool(name, args)
            assert not res.is_error, res
            return res.structured_content or json.loads(res.content[0].text)

    real = m._get_client
    m._get_client = lambda: c
    try:
        out = asyncio.run(run())
    finally:
        m._get_client = real
    return out.get("result", out) if isinstance(out, dict) and len(out) == 1 else out


def _fresh():
    m._DRAFTS.clear()
    return _Client()


def test_confirm_without_a_draft_returns_the_draft():
    c = _fresh()
    out = _call(c, "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    assert out["status"].startswith("DRAFT"), out
    assert out["next_step"].startswith("Nothing was written"), out
    assert "confirm=true" in out["next_step"], out
    assert c.writes == [], "no write without a draft shown first"


def test_draft_then_confirm_writes_once():
    c = _fresh()
    draft = _call(c, "follow_post", community_slug=SLUG, post_id=POST)
    assert draft["status"].startswith("DRAFT") and c.writes == [], draft
    done = _call(c, "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    assert done["status"] == "followed" and c.writes == [(POST, True)], done
    again = _call(c, "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    assert again["status"].startswith("DRAFT"), "a used draft cannot write twice"
    assert c.writes == [(POST, True)], c.writes


def test_other_arguments_need_their_own_draft():
    c = _fresh()
    _call(c, "follow_post", community_slug=SLUG, post_id=POST)
    out = _call(c, "follow_post", community_slug=SLUG, post_id="b" * 32, confirm=True)
    assert out["status"].startswith("DRAFT") and c.writes == [], out
    out = _call(c, "follow_post", community_slug=SLUG, post_id=POST, follow=False,
                confirm=True)
    assert out["status"].startswith("DRAFT") and c.writes == [], out
    # Whitespace around a value is the same draft.
    out = _call(c, "follow_post", community_slug=f" {SLUG} ", post_id=POST, confirm=True)
    assert out["status"] == "followed", out


def test_an_old_draft_expires():
    c = _fresh()
    real = m._DRAFT_WINDOW_S
    _call(c, "follow_post", community_slug=SLUG, post_id=POST)
    m._DRAFT_WINDOW_S = -1
    try:
        out = _call(c, "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    finally:
        m._DRAFT_WINDOW_S = real
    assert out["status"].startswith("DRAFT") and c.writes == [], out


def test_a_draft_belongs_to_its_user():
    c = _fresh()
    m._subject = lambda: "user-1"
    try:
        _call(c, "follow_post", community_slug=SLUG, post_id=POST)
        m._subject = lambda: "user-2"
        out = _call(c, "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    finally:
        del m._subject
    assert out["status"].startswith("DRAFT") and c.writes == [], \
        "on a server with several users one user's draft must not confirm another's call"


def test_draft_id_and_confirm_are_not_part_of_the_key():
    a = m._draft_key("set_join_questions", {"community_slug": "s", "confirm": True, "draft_id": "x1"})
    b = m._draft_key("set_join_questions", {"community_slug": "s", "confirm": False, "draft_id": ""})
    assert a == b


def test_two_confirms_at_once_write_once():
    """A client retrying while the first confirm waits out the write gap."""
    import threading
    import time

    class _Slow(_Client):
        def follow_post(self, post_id, follow=True):
            time.sleep(0.3)
            return super().follow_post(post_id, follow)

    c = _Slow()
    m._DRAFTS.clear()
    gated = m.mcp._tool_manager.get_tool("follow_post").fn
    real = m._get_client
    m._get_client = lambda: c
    try:
        gated(community_slug=SLUG, post_id=POST, follow=True, confirm=False)
        results = []
        threads = [threading.Thread(target=lambda: results.append(
            gated(community_slug=SLUG, post_id=POST, follow=True, confirm=True)))
            for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        after = gated(community_slug=SLUG, post_id=POST, follow=True, confirm=True)
    finally:
        m._get_client = real
    assert c.writes == [(POST, True)], f"two confirms at once wrote {c.writes}"
    assert sorted(r["status"][:11] for r in results) == ["IN PROGRESS", "followed"], results
    assert after["status"].startswith("DRAFT") and c.writes == [(POST, True)], after


def test_a_failed_or_refused_confirm_keeps_its_draft():
    class _Failing(_Client):
        def follow_post(self, post_id, follow=True):
            raise RuntimeError("network down")

    c = _fresh()
    gated = m.mcp._tool_manager.get_tool("follow_post").fn
    real = m._get_client
    m._get_client = lambda: _Failing()
    try:
        gated(community_slug=SLUG, post_id=POST, confirm=False)
        try:
            gated(community_slug=SLUG, post_id=POST, confirm=True)
        except Exception as e:  # the served tool answers with a ToolError
            assert isinstance(e.__cause__, RuntimeError), e
        else:
            raise AssertionError("the error must reach the caller")
    finally:
        m._get_client = real
    out = _call(c, "follow_post", community_slug=SLUG, post_id=POST, confirm=True)
    assert out["status"] == "followed", "after an error the same draft can be confirmed again"
    assert not m._IN_FLIGHT


def test_python_callers_are_not_gated():
    c = _fresh()
    real = m._get_client
    m._get_client = lambda: c
    try:
        out = m.follow_post(SLUG, POST, confirm=True)
    finally:
        m._get_client = real
    assert out["status"] == "followed" and c.writes == [(POST, True)], out


def test_every_tool_with_confirm_is_gated():
    import inspect

    for tool in m.mcp._tool_manager.list_tools():
        params = inspect.signature(inspect.unwrap(tool.fn)).parameters
        gated = getattr(tool.fn, "draft_gated", False)
        assert gated == ("confirm" in params), f"{tool.name}: gated={gated}"
        if "confirm" in params:
            module_fn = getattr(m, tool.name, None)
            if module_fn is not None:
                assert not getattr(module_fn, "draft_gated", False), \
                    f"{tool.name}: the module function stays ungated for Python callers"


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok: over MCP confirm=true writes only after its draft, once; Python callers ungated")


if __name__ == "__main__":
    main()
