"""Self-check: fifteen rare actions behind four tools, each unchanged.

`mark_read`, `edit_sidebar_link`, `edit_about_media` and `edit_category`
replace fifteen tools that every client paid catalog space for on every
request. The actions behind them stay plain functions with their own
checks, drafts and `not_verified` texts. This test holds that:

- every action of a merged tool returns exactly what the action itself
  returns (draft and write), and reaches the same Skool call;
- a wrong action or a mix that means nothing is refused before anything
  is read or sent;
- the old names are no longer tools, the new ones are flagged destructive;
- over MCP the draft gate covers them like any write tool.

Run: python test_merged_tools.py    (no network, no pytest)
"""

import asyncio
import json
import os
import tempfile

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402

SLUG = "my-community"
OLD = ("mark_notification_read", "mark_all_notifications_read", "mark_chat_read",
       "mark_chat_unread", "mark_all_chats_read", "create_sidebar_link",
       "update_sidebar_link", "delete_sidebar_link", "add_about_media",
       "move_about_media", "remove_about_media", "create_category", "rename_category",
       "move_category", "delete_category")
NEW = ("mark_read", "edit_sidebar_link", "edit_about_media", "edit_category")


class _Client:
    """Records every call; answers the few reads the actions make."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append(name)
            return {
                "sidebar_links": [{"label": "A", "url": "https://a.example"},
                                  {"label": "B", "url": "https://b.example"}],
                "category_place": (1, 3),
                "find_notification": {"created_at": "2026-12-22T10:00:00Z"},
                "upload_file": {"id": "f1"},
                "file_urls": {"original": "https://o.example", "medium": "https://m.example"},
                "group_id_for": "g" * 32,
            }.get(name, {})
        return call


def _with(c, fn):
    real = m._get_client
    m._get_client = lambda: c
    try:
        return fn()
    finally:
        m._get_client = real


def _pairs(image: str):
    """(merged call, direct action call) for every action, confirm left to the caller."""
    return [
        (lambda k: m.mark_read("chat", "ch1", **k), lambda k: m.mark_chat_read("ch1", **k)),
        (lambda k: m.mark_read("chat", **k), lambda k: m.mark_all_chats_read(**k)),
        (lambda k: m.mark_read("chat", "ch1", unread=True, **k),
         lambda k: m.mark_chat_unread("ch1", **k)),
        (lambda k: m.mark_read("notification", "n1", **k),
         lambda k: m.mark_notification_read("n1", **k)),
        (lambda k: m.mark_read("notification", "n1", unread=True, **k),
         lambda k: m.mark_notification_read("n1", read=False, **k)),
        (lambda k: m.mark_read("notification", community_slug=SLUG, category="mentions", **k),
         lambda k: m.mark_all_notifications_read(SLUG, "mentions", **k)),
        (lambda k: m.edit_sidebar_link(SLUG, "add", url="https://c.example", label="C", **k),
         lambda k: m.create_sidebar_link(SLUG, "https://c.example", "C", **k)),
        (lambda k: m.edit_sidebar_link(SLUG, "update", 2, "https://c.example", "C", **k),
         lambda k: m.update_sidebar_link(SLUG, 2, "https://c.example", "C", **k)),
        (lambda k: m.edit_sidebar_link(SLUG, "delete", 1, **k),
         lambda k: m.delete_sidebar_link(SLUG, 1, **k)),
        (lambda k: m.edit_about_media(SLUG, "add", image=image, **k),
         lambda k: m.add_about_media(SLUG, image, **k)),
        (lambda k: m.edit_about_media(SLUG, "move", attachment_id="att1", move=1, **k),
         lambda k: m.move_about_media(SLUG, "att1", 1, **k)),
        (lambda k: m.edit_about_media(SLUG, "remove", attachment_id="att1", **k),
         lambda k: m.remove_about_media(SLUG, "att1", **k)),
        (lambda k: m.edit_category(SLUG, "create", display_name="Questions",
                                   default_sort="newest-cm", post_write_role=4, **k),
         lambda k: m.create_category(SLUG, "Questions", "newest-cm", 4, **k)),
        (lambda k: m.edit_category(SLUG, "rename", "lb1", display_name="New", **k),
         lambda k: m.rename_category(SLUG, "lb1", "New", **k)),
        (lambda k: m.edit_category(SLUG, "move", "lb1", position=3, **k),
         lambda k: m.move_category(SLUG, "lb1", 3, **k)),
        (lambda k: m.edit_category(SLUG, "delete", "lb1", migrate_to="lb2", **k),
         lambda k: m.delete_category(SLUG, "lb1", "lb2", **k)),
    ]


def test_every_action_answers_and_calls_as_before():
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        f.write(b"\x89PNG\r\n")
        f.flush()
        for i, (merged, direct) in enumerate(_pairs(f.name)):
            for confirm in (False, True):
                a, b = _Client(), _Client()
                got = _with(a, lambda: merged({"confirm": confirm}))
                want = _with(b, lambda: direct({"confirm": confirm}))
                assert got == want, (i, confirm, got, want)
                assert a.calls == b.calls, (i, confirm, a.calls, b.calls)
                if not confirm:
                    assert got["status"].startswith("DRAFT"), (i, got)


def test_nonsense_is_refused_before_anything_is_read():
    for call in (lambda: m.mark_read("dm", "ch1"),
                 lambda: m.mark_read("chat", unread=True),
                 lambda: m.mark_read("notification", unread=True),
                 lambda: m.mark_read("chat", community_slug=SLUG),
                 lambda: m.mark_read("notification", "n1", category="mentions"),
                 lambda: m.edit_sidebar_link(SLUG, "move", 1),
                 lambda: m.edit_about_media(SLUG, "replace"),
                 lambda: m.edit_category(SLUG, "sort", "lb1"),
                 lambda: m.edit_category(SLUG, "create", display_name="X"),
                 lambda: m.edit_category(SLUG, "move", "lb1"),
                 lambda: m.edit_sidebar_link(SLUG, "delete", 1, url="https://x.example"),
                 lambda: m.edit_sidebar_link(SLUG, "add", 2, "https://x.example", "X"),
                 lambda: m.edit_about_media(SLUG, "remove", image="a.png", attachment_id="att1"),
                 lambda: m.edit_about_media(SLUG, "add", image="a.png", move=1),
                 lambda: m.edit_category(SLUG, "rename", "lb1", "New", migrate_to="lb2"),
                 lambda: m.edit_category(SLUG, "delete", "lb1", position=2)):
        c = _Client()
        try:
            _with(c, call)
        except ValueError:
            assert c.calls in ([], ["category_place"]), c.calls
            continue
        raise AssertionError("must be refused")


def test_old_names_are_actions_the_new_ones_tools():
    served = {t.name: t for t in m.mcp._tool_manager.list_tools()}
    for name in OLD:
        assert name not in served and callable(getattr(m, name)), name
        assert name not in m._DESTRUCTIVE | m._READ_ONLY, name
    for name in NEW:
        assert name in served and name in m._DESTRUCTIVE, name
        hints = served[name].annotations
        assert hints.destructive_hint is True and hints.read_only_hint is False, name
        first = served[name].description.split("\n", 1)[0]
        assert len(first) < 110, f"{name}: the first line names what it does, short"


def test_no_description_names_a_tool_that_is_gone():
    import re

    for tool in m.mcp._tool_manager.list_tools():
        named = set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", tool.description)) & set(OLD)
        assert not named, f"{tool.name} still names {sorted(named)}"


def test_the_gate_covers_a_merged_tool():
    from mcp import Client

    c = _Client()
    args = {"community_slug": SLUG, "action": "rename", "category_id": "lb1",
            "display_name": "New"}

    async def run():
        async with Client(m.mcp) as client:
            out = []
            for confirm in (True, False, True):
                res = await client.call_tool("edit_category", {**args, "confirm": confirm})
                assert not res.is_error, res
                out.append(res.structured_content or json.loads(res.content[0].text))
            return out

    m._DRAFTS.clear()
    early, draft, done = _with(c, lambda: asyncio.run(run()))
    assert early["status"].startswith("DRAFT") and "Nothing was written" in early["next_step"]
    assert draft["status"].startswith("DRAFT"), draft
    assert done["status"] == "renamed" and c.calls.count("rename_category") == 1, (done, c.calls)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print(f"ok: {len(OLD)} actions behind {len(NEW)} tools, each as before; gate and flags hold")


if __name__ == "__main__":
    main()
