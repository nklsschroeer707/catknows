"""Self-check: saved prompts people run name tools, arguments and fields that exist.

People paste a prompt once and keep it. When 0.3.0 dropped `raw`, such a prompt
kept asking for it and looked for a join date that was no longer there, and
nothing here turned red. RECIPE holds the lines of the "desk" prompt that name
a call or a field; `problems` compares them with the served catalog and with
real answers. OUTDATED is what the prompt said before: it has to be found.

A whole prompt, or a change list for one, can be checked from outside:
    python test_recipe_calls.py FILE            a text to check as it is
    python test_recipe_calls.py COURSE.json CHANGES.md
        page 1 of a course reading with every "Old"/"New" pair applied

Run: python test_recipe_calls.py    (no network, no pytest)
"""

import asyncio
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("CATKNOWS_ALLOW_WRITE", "1")

import catknows.mcp_server as m  # noqa: E402
from catknows import normalize  # noqa: E402
from catknows.client import MemberList  # noqa: E402

RECIPE = """
list_members, sort newest, limit 15. The join date is joined_at. group_id is my group id.
list_chat_channels, limit 20. Use only chats where group_id is my group id.
read_receipt.last_message_from says who wrote last: "me" or "them". last_message.at says when.
last_message.text ends with "…": read_dms, count 1. The person is with.handle.
list_members with lifecycle cancelling, limit 30. list_members with lifecycle churned, limit 30.
The handle is the field "name".
get_post_comments. The writer of a comment is user_name.
Check with list_posts. Do not call send_dm, create_comment or create_post before I say yes.
Call the tool with confirm false, then the same call with confirm true.
read_dms, count 3.
"""

OUTDATED = {
    "list_members, sort newest, raw true, limit 15.": "raw",
    "The join date is member.approvedAt.": "approvedAt",
    "member.groupId is my group id.": "groupId",
    "last_message.metadata.src is the user id of the person who wrote last.": "metadata",
    "the id that is in the user_ids of all chats": "user_ids",
    "Ignore members with blocked true.": "blocked",
    "You cannot open a new chat.": "start_dm",
    "My yes is the approval. Send with confirm true.": "confirm false",
}


def _keys(node) -> set:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def _answers() -> list:
    """What the tools of the prompt answer, from made-up data."""
    class _C:
        def members(self, slug, **kw):
            assert kw["lifecycle"] in ("", "cancelling", "churned"), kw
            out = MemberList([{"id": "u1", "name": "anna", "metadata": {}, "member": {
                "id": "m1", "groupId": "g1", "approvedAt": "2026-12-20T10:00:00Z",
                "billingDeclined": True, "metadata": {"mbscpe": "1800271609"}}}])
            out.is_staff = True
            return out

        def chat_channels(self, **kw):
            return {"channels": [{"id": "c1", "group_id": "g1", "user": {"id": "u1", "name": "anna"},
                                  "user_ids": ["me", "u1"], "last_message_at": "2026-12-28T10:00:00Z",
                                  "last_message": {"metadata": {"src": "u1", "content": "Hi"}}}]}

    real, m._get_client = m._get_client, lambda: _C()
    try:
        return [m.list_members("cats", sort="newest", limit=15), m.list_chat_channels(limit=20),
                m.list_members("cats", lifecycle="cancelling", limit=30),
                m.list_members("cats", lifecycle="churned", limit=30),
                normalize.comments({"post_tree": {"children": [{"post": {"id": "k1"}}]}}),
                normalize.chat_message({}), normalize.post({"post": {"id": "p1"}})]
    finally:
        m._get_client = real


async def _catalog() -> dict:
    from mcp import Client

    async with Client(m.mcp) as client:
        return {t.name: set(t.input_schema.get("properties", {}))
                for t in (await client.list_tools()).tools}


def problems(text: str, tools: dict, fields: set) -> list[str]:
    """What the text names that catknows does not have."""
    text = re.sub(r"https?://\S+", "", text)
    known = set(tools) | set().union(*tools.values()) | fields
    names = set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", text))
    names |= set(re.findall(r"\b[a-z]+[A-Z][A-Za-z]*\b", text))
    names |= {part for path in re.findall(r"\b[a-z_]+(?:\.[A-Za-z_]+)+\b", text)
              if not path.endswith((".com", ".md", ".ai", ".app", ".py", ".csv", ".log")) for part in path.split(".")}
    names |= set(re.findall(r"\b([a-z]+) true\b", text)) - {"not", "is", "with"}
    out = [f"{n}: no tool, argument or field" for n in sorted(names - known)]
    if re.search(r"cannot open a new chat", text) and "start_dm" in tools:
        out.append("start_dm can open a new chat")
    if "confirm true" in text and not re.search(r"confirm false|as a draft", text):
        out.append("confirm true needs a draft with confirm false first")
    return out


def changed(course: Path, changes: Path) -> str:
    """Page 1 of the course with every Old/New pair of the change list applied."""
    text = json.loads(course.read_text(encoding="utf-8"))["pages"][0]["text"]
    pairs = re.findall(r"^(?:Alt|Old):\n+```text\n(.*?)\n```\n+(?:Neu|New):\n+```text\n(.*?)\n?```",
                       changes.read_text(encoding="utf-8"), re.M | re.S)
    assert pairs, "no Old/New pair found"
    for old, new in pairs:
        assert text.count(old) == 1, f"found {text.count(old)} times, not once: {old!r}"
        text = text.replace(old, new)
    print(f"{len(pairs)} changes applied, each old text found exactly once")
    return text


def main() -> None:
    tools = asyncio.run(_catalog())
    fields = set().union(*(_keys(a) for a in _answers()))
    if len(sys.argv) > 1:
        paths = [Path(a) for a in sys.argv[1:]]
        text = changed(*paths) if len(paths) == 2 else paths[0].read_text(encoding="utf-8")
        found = problems(text, tools, fields)
        assert not found, "\n".join(found)
        print("ok: every tool, argument and field in the file exists")
        return
    assert not problems(RECIPE, tools, fields), problems(RECIPE, tools, fields)
    for old, word in OUTDATED.items():
        assert any(word in p for p in problems(old, tools, fields)), f"not noticed: {old!r}"
    print(f"ok: the desk prompt matches the tools, {len(OUTDATED)} outdated lines are noticed")


if __name__ == "__main__":
    main()
