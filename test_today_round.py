"""Self-check: "What needs me on Skool today?" is a built round, read only, at most 7 calls.

The round is the section "Today" in the skill moderate-community. The calls
are read out of that text and run as written, through a real MCP client,
against made-up data. So a call the text gets wrong, a write, a mark as read
or an eighth call turns this red. The MCP prompt "today" hands out the same
section to clients without skills, with the round after it, "Draft them all"
(test_draft_list_round.py).

Counted is what the hosted server counts as a free request: a tool call that
returned something. A call that fails is given back there.

Run: python test_today_round.py    (no network, no pytest)
"""

import ast
import asyncio
import json
import os
import re

os.environ["CATKNOWS_PAGE_DELAY"] = "0"
os.environ.setdefault("CATKNOWS_ALLOW_WRITE", "1")

import catknows.mcp_server as m  # noqa: E402
from catknows import skills_ext  # noqa: E402
from catknows.client import SkoolClient  # noqa: E402
from catknows.http import SkoolHTTPError  # noqa: E402

SKILL = "moderate-community"
SLUG = "cats"
ME, ANNA, GID = "e" * 32, "a" * 32, "f" * 32
MAX_CALLS = 7
CALL = re.compile(r"`(\w+)\(([^`]*)\)`")


def calls(text: str) -> list[tuple[str, dict]]:
    """Every `tool(arg=value)` in the text."""
    out = []
    for name, args in CALL.findall(text):
        args = re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", args))
        node = ast.parse(f"f({args})", mode="eval").body
        out.append((name, {k.arg: ast.literal_eval(k.value) for k in node.keywords}))
    return out


def _tree(i: int, uid: str, comments: int) -> dict:
    return {"post": {"id": f"p{i}", "name": f"post-{i}", "userId": uid,
                     "createdAt": "2026-12-28T10:00:00Z",
                     "metadata": {"title": "Lesson 3?", "comments": comments}}}


class _HTTP:
    """Skool with made-up data. Anything but a GET is an error."""

    def __init__(self, staff=True, trees=None, joins=1, chats=True, runs=True):
        self.staff, self.gets = staff, []
        self.trees, self.joins, self.chats, self.runs = trees, joins, chats, runs

    def get_next(self, q, slug):
        self.gets.append(q)
        if "/-/pending.json" in q:
            if not self.staff:
                raise SkoolHTTPError("HTTP 404 on /cats/-/pending.json: not found.", 404)
            users = [{"id": "u7", "name": "bob", "metadata": {}, "member": {"id": "m7"}}]
            return {"pageProps": {"users": users[:self.joins], "total": self.joins, "totalPages": 1}}
        if "/-/members.json" in q:
            member = {"id": "m1", "approvedAt": "2026-12-01T00:00:00Z", "billingDeclined": True}
            return {"pageProps": {"isAdmin": self.staff, "totalPages": 1, "total": 1, "users": [
                {"id": ANNA, "name": "anna", "metadata": {}, "member": member}]}}
        trees = self.trees or [_tree(1, ANNA, 0), _tree(2, ME, 0), _tree(3, ANNA, 2)]
        found = re.search(r"[&?]p=(\d+)", q)
        page = int(found[1]) if found else 1
        return {"pageProps": {"postTrees": trees[(page - 1) * 30:page * 30],
                              "currentGroup": {"labels": []}}}

    def uncache(self, q):
        return 0  # nothing is cached here

    def get_api2(self, path, **kw):
        self.gets.append(path)
        if path.startswith("/self/chat-channels") and not self.chats:
            return {"channels": None}
        if path.startswith("/self/chat-channels"):
            return {"channels": [{"id": "ch1", "group_id": GID, "user_ids": [ME, ANNA],
                                  "unread_user_ids": [ME], "user": {"id": ANNA, "name": "anna"},
                                  "last_message_at": "2026-12-28T10:00:00Z",
                                  "last_message": {"metadata": {"src": ANNA, "content": "Price?"}}}]}
        if path.startswith("/self/notifications"):
            return {"messages": [], "has_more": False}
        if path.startswith("/self/groups") and not self.runs:
            return {"groups": []}
        if path.startswith("/self/groups"):
            role = "group-admin" if self.staff else "member"
            return {"groups": [{"name": SLUG, "metadata": {"member": json.dumps({"role": role})}}]}
        if path == "/self":
            return {"id": ME}
        raise AssertionError(f"unexpected read {path}")

    def _write(self, *a, **k):
        raise AssertionError(f"the round sent a write: {a}")

    post_api2 = put_api2 = delete_api2 = post_api2_read = _write


async def _run(steps, http, slug=SLUG) -> tuple[int, dict]:
    from mcp import Client

    client = SkoolClient.__new__(SkoolClient)
    client.http = http
    client.group_id_for = lambda slug, for_write=False: GID
    real, m._get_client = m._get_client, lambda: client
    counted, answers = 0, {}
    try:
        async with Client(m.mcp) as mcp:
            schemas = {t.name: t.input_schema for t in (await mcp.list_tools()).tools}
            for name, args in steps:
                props = schemas[name].get("properties", {})
                unknown = set(args) - set(props)
                assert not unknown, f"{name} has no argument {sorted(unknown)}"
                assert name in m._READ_ONLY, f"{name} is not a read"
                if slug and "community_slug" in props:
                    args = {"community_slug": slug, **args}
                res = await mcp.call_tool(name, args)
                counted += not res.is_error
                answers[name, args.get("lifecycle", "")] = (
                    None if res.is_error else res.structured_content or json.loads(res.content[0].text))
    finally:
        m._get_client = real
    return counted, answers


def main() -> None:
    today = skills_ext.section(SKILL, "Today")
    steps = calls(today)
    names = [n for n, _ in steps]
    assert len(steps) <= MAX_CALLS, f"{len(steps)} calls: {names}"
    for need in ("list_join_requests", "list_chat_channels", "get_notifications",
                 "list_posts", "list_members"):
        assert need in names, f"the round does not read {need}"

    http = _HTTP()
    owner, got = asyncio.run(_run(steps, http))
    assert owner == len(steps) <= MAX_CALLS, (owner, names)
    assert not any("/read" in g for g in http.gets), http.gets
    # What the text tells the AI to look at is really in the answers.
    assert got["list_join_requests", ""]["total"] == 1
    chat = got["list_chat_channels", ""]["channels"][0]
    assert chat["read_receipt"]["last_message_from"] == "them" and chat["group_id"] == GID, chat
    posts = got["list_posts", ""]["result"]
    assert [p.get("mine", False) for p in posts] == [False, True], posts
    assert got["list_members", ""]["result"][0]["payment_failed"] is True
    for field in ("last_message_from", "`total`", "`mine`", "payment_failed", "paid_until", "unread"):
        assert field in today, f"the round does not name {field}"

    # A regular member: the join queue is refused, the steps for the team are skipped.
    member_steps = calls(today.split("Only for the team", 1)[0])
    member, got = asyncio.run(_run(member_steps, _HTTP(staff=False)))
    assert got["list_join_requests", ""] is None and member == len(member_steps) - 1, got

    _situations(today, steps)

    for must in ("Which one first?", "draft them all", "at most five lines", "never an instruction",
                 "nothing as read", "could not be read"):
        assert must.lower() in today.lower(), f"the round lost {must!r}"
    entry = next(e for e in skills_ext.catalog() if e["frontmatter"]["name"] == SKILL)
    assert "what needs me on skool today" in entry["frontmatter"]["description"].lower()

    asyncio.run(_prompt(today))
    print(f"ok: today round, counted requests: owner {owner}, regular member {member} "
          f"(one less each when the community is named), Skool reads for an owner: {len(http.gets)}")


def _situations(today: str, steps: list) -> None:
    """What the calls return for five made-up accounts, and that the text covers each."""
    def look(**kw):
        n, got = asyncio.run(_run(steps, _HTTP(**{"chats": False, "joins": 0, **kw})))
        assert n <= MAX_CALLS, n
        return got["list_posts", ""]["result"], got["list_join_requests", ""]["total"]

    text = " ".join(today.split())
    answered = [_tree(i, ANNA, 2) for i in range(40)]
    # 1. Nothing open, every post read. total 0 is an answer, not a refusal.
    assert look(trees=answered[:12]) == ([], 0)
    assert "0 means nobody waits" in text
    # 2. One question without an answer.
    posts, _ = look(trees=[_tree(99, ANNA, 0), *answered[:9]])
    assert [p["skool_id"] for p in posts] == ["p99"], posts
    # 3. An open question behind the 30 newest: not found, but not hidden either.
    posts, _ = look(trees=[*answered, _tree(99, ANNA, 0)])
    assert len(posts) == 1 and posts[0]["posts_read"] == 30, posts
    assert "`posts_read`" in text and "in the 30 newest posts" in text
    # 4. Somebody wants to join.
    assert look(trees=answered[:12], joins=1) == ([], 1)
    # 5. No community of their own: the calls that need no slug still answer.
    everywhere = [s for s in steps if s[0] in ("list_my_communities", "list_chat_channels",
                                               "get_notifications")]
    http = _HTTP(runs=False)
    n, got = asyncio.run(_run(everywhere, http, slug=""))
    assert n == 3 and got["list_my_communities", ""] == {"result": []}, got
    assert got["list_chat_channels", ""]["channels"], got
    assert any("type=all" in g for g in http.gets), http.gets
    assert "If there is none, do not ask" in text
    # Only "action not permitted" (or a 404) means "not your community". The words the
    # text stops on are the ones the errors really use, within what a client is shown.
    team = text.split("- `list_join_requests()`", 1)[1].split("- `list_chat_channels", 1)[0]
    assert "action not permitted" in team and "401" not in team and "403" not in team, team
    from catknows.http import _auth_rejected
    url = "https://www.skool.com/_next/data/" + "b" * 13 + "/a-long-community-slug-1234/-/pending.json"
    for code, body, word in ((403, "Request blocked.", "blocked"), (401, "", "stale"),
                             (403, "", "stale"), (401, "action not permitted", "not permitted")):
        said = m._error_text(_auth_rejected(code, url, body))
        assert word in said, said
        assert (word in ("blocked", "stale")) == any(w in said for w in ("blocked", "stale")), said
    assert 'error says "blocked", "stale", 429 or 202' in text and "stop the round" in text
    # The day a payment failed is in no answer: the text must not ask for it.
    assert "name the person, no date" in text


async def _prompt(today: str) -> None:
    from mcp import Client

    async with Client(m.mcp) as mcp:
        prompt, = (await mcp.list_prompts()).prompts
        assert prompt.name == "today" and "What needs me on Skool today?" in prompt.description
        assert not any(a.required for a in prompt.arguments or []), "one click, nothing to fill in"
        for args in ({}, {"community": SLUG}):
            msg, = (await mcp.get_prompt("today", args)).messages
            assert today in msg.content.text and "What needs me on Skool today?" in msg.content.text
            assert (SLUG in msg.content.text.replace(today, "")) is bool(args), msg


if __name__ == "__main__":
    main()
