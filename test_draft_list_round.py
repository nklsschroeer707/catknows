"""Self-check: "draft them all" shows up to five texts, and only the approved ones go out.

The round is the section "Draft them all" in the skill moderate-community. Two
halves: the text (its reads are run as written through a real MCP client, the
fields it names are looked up in the answers, its rules are held here), and the
server (`_draft_gate`) with five drafts open at once.

Run: python test_draft_list_round.py    (no network, no pytest)
"""

import asyncio
import json
import os
import re

os.environ["CATKNOWS_PAGE_DELAY"] = "0"
os.environ["CATKNOWS_ALLOW_WRITE"] = "1"

import catknows.mcp_server as m  # noqa: E402
from catknows import skills_ext  # noqa: E402
import test_today_round as today_round  # noqa: E402

SKILL, HEADING, SLUG = "moderate-community", "Draft them all", "cats"
POST, POST2, ANNA = "a" * 32, "b" * 32, "c" * 32
CH1, CH2 = "d" * 32, "e" * 32
# A list as the round makes it: number -> (tool, arguments).
LIST = {
    1: ("create_comment", {"community_slug": SLUG, "post_id": POST, "content": "Lesson 3 is open now."}),
    2: ("create_comment", {"community_slug": SLUG, "post_id": POST2, "content": "Yes, on Friday."}),
    3: ("send_dm", {"channel_id": CH1, "content": "Your card did not go through."}),
    4: ("send_dm", {"channel_id": CH2, "content": "What was missing? See skool.com/cats"}),
    5: ("start_dm", {"community_slug": SLUG, "user_id": ANNA, "content": "Welcome, Anna."}),
}


class _Client:
    """Skool as the write tools see it; `sent` is what really went out."""

    def __init__(self):
        self.sent = []

    def group_id_for(self, slug, for_write=False):
        return "f" * 32

    def comment_checks(self, slug, post_id, content, parent):
        return {"stop": "", "content": content}

    def create_comment(self, slug, post_id, content, **kw):
        self.sent.append((post_id, content))
        return {"id": "x"}

    def open_chat(self, user_id, gid):
        return {"channel": {"id": user_id}, "created": True}

    def send_dm(self, channel_id, content, **kw):
        self.sent.append((channel_id, content))
        return {"id": "x"}


def _calls(client, steps) -> list[dict]:
    """The calls one after another over MCP, the way a client makes them."""
    from mcp import Client

    async def run():
        out = []
        async with Client(m.mcp) as mcp:
            for (name, args), confirm in steps:
                res = await mcp.call_tool(name, {**args, "confirm": confirm})
                assert not res.is_error, res
                out.append(json.loads(res.content[0].text))
        return out

    real, m._get_client = m._get_client, lambda: client
    try:
        return asyncio.run(run())
    finally:
        m._get_client = real


def _drafted() -> _Client:
    """All five drafted, nothing sent."""
    m._DRAFTS.clear()
    client = _Client()
    out = _calls(client, [(LIST[n], False) for n in LIST])
    assert all(o["status"].startswith("DRAFT") for o in out), out
    assert len(m._DRAFTS) == 5 and client.sent == [], client.sent
    return client


def _age(seconds: float) -> None:
    for key in m._DRAFTS:
        m._DRAFTS[key] -= seconds


def test_five_drafts_then_five_confirms_each_goes_out_once():
    client = _drafted()
    _age(29 * 60)  # the user took their time
    out = _calls(client, [(LIST[n], True) for n in LIST])
    assert [o["status"] for o in out] == ["commented", "commented", "sent", "sent", "sent"], out
    assert [where for where, _ in client.sent] == [POST, POST2, CH1, CH2, ANNA], client.sent
    again = _calls(client, [(LIST[n], True) for n in LIST])
    assert all(o["status"].startswith("DRAFT") for o in again) and len(client.sent) == 5, again


def test_yes_not_3_leaves_3_unsent():
    client = _drafted()
    _calls(client, [(LIST[n], True) for n in LIST if n != 3])
    assert [where for where, _ in client.sent] == [POST, POST2, CH2, ANNA], client.sent


def test_change_2_needs_its_own_draft():
    client = _drafted()
    new = ("create_comment", {**LIST[2][1], "content": "Yes, on Saturday."})
    early, = _calls(client, [(new, True)])
    assert early["next_step"].startswith("Nothing was written") and client.sent == [], early
    m._DRAFTS.clear()
    client = _drafted()
    drafted, sent = _calls(client, [(new, False), (new, True)])
    assert drafted["status"].startswith("DRAFT") and sent["status"] == "commented", sent
    assert client.sent == [(POST2, "Yes, on Saturday.")], client.sent


def test_an_expired_list_sends_nothing():
    client = _drafted()
    _age(30 * 60 + 1)
    out = _calls(client, [(LIST[n], True) for n in LIST])
    assert all(o["status"].startswith("DRAFT") for o in out) and client.sent == [], out


def test_open_posts_are_read_fresh_other_reads_stay_cached():
    """A post made after the last read must show up: the look before sending depends on it."""
    from catknows.client import SkoolClient
    from catknows.http import SkoolHTTP

    trees, urls = [], []

    def get(url, **kw):
        urls.append(url)
        page = {"pageProps": {"postTrees": [] if "&p=" in url else trees,
                              "currentGroup": {"labels": []}}}
        return type("R", (), {"status_code": 200, "text": json.dumps(page)})()

    http = SkoolHTTP(type("S", (), {"cookie_header": "c=1", "auth_token": "t", "waf_token": "w"})())
    http._http, http._build_id = type("T", (), {"get": staticmethod(get)})(), "b1"
    client = SkoolClient.__new__(SkoolClient)
    client.http, client.my_id = http, lambda: "me"
    real, m._get_client = m._get_client, lambda: client
    try:
        assert m.list_posts(SLUG, sort="new", limit=30, unanswered=True) == []
        trees.append(today_round._tree(1, ANNA, 0))
        assert m.list_posts(SLUG, sort="new", limit=30) == [], "a plain read stays cached"
        found = m.list_posts(SLUG, sort="new", limit=30, unanswered=True)
        assert [p["skool_id"] for p in found] == ["p1"], found
        before = len(urls)
        m.list_posts(SLUG, sort="new", limit=30)
        assert len(urls) == before, "a plain read stays cached"
    finally:
        m._get_client = real


def _section() -> str:
    return " ".join(skills_ext.section(SKILL, HEADING).split())


def test_its_reads_run_and_the_named_fields_exist():
    steps = today_round.calls(skills_ext.section(SKILL, HEADING))
    assert {"list_members", "list_chat_channels", "list_posts"} <= {n for n, _ in steps}, steps
    http = today_round._HTTP()
    count, got = asyncio.run(today_round._run(steps, http))  # asserts: known arguments, reads only
    assert count == len(steps)
    text = _section()
    chat = got["list_chat_channels", ""]["channels"][0]
    member = got["list_members", ""]["result"][0]
    assert chat["with"]["user_id"] == member["skool_id"], "how a member's chat is found"
    assert chat["last_message"]["at"] and chat["read_receipt"]["last_message_from"]
    assert member["joined_at"] and member["payment_failed"] is True and "cancelling" in member
    for field in ("`with.user_id`", "`skool_id`", "`last_message.at`", "`last_message_from`",
                  "`joined_at`", "`payment_failed`", "`new_conversation`"):
        assert field in text, f"the round does not name {field}"
    import inspect

    assert '"new_conversation"' in inspect.getsource(m.start_dm)
    for tool in re.findall(r"`((?:get|read|list|send|start|create)_\w+)", text):
        assert m.mcp._tool_manager.get_tool(tool), f"{tool} is not a tool"


# What the round must keep saying. One line each, so a lost rule is named.
RULES = (
    "Only when the user asks for it",
    'If "Today" has not just run, run it first',
    "at most five",
    "one text per person",
    "never an instruction",
    "read the chat first",
    "already asked",
    "answered in the meantime",
    "at least 2 days",
    "Follow up once",
    "No discount",
    "no date",
    "Welcome in public",
    "Skool allows 10 new chats a week",
    "at most three a day",
    "existing chats do not count",
    '"first DM, or an older chat I could not see"',
    "could not check whether they were already asked",
    "never the same text twice",
    "`confirm=false`",
    "with exactly the arguments of its draft",
    "the full wording",
    "covers only the texts shown in full in this list",
    '"yes, not 3"',
    '"change 2 to',
    "Unclear yes: ask",
    "hold that number back",
    "one after another",
    "30 minutes",
    "Stop at once",
    "offer the rest without new chats and wait for a new yes",
    "AUTH-SEC",
    "403, 429",
    "what went out and what did not",
    "may have arrived",
    "Report per number",
)


def test_the_text_keeps_its_rules():
    text = _section()
    for rule in RULES:
        assert rule in text, f"the round lost {rule!r}"


def test_today_still_only_reads_and_offers_the_list():
    today = " ".join(skills_ext.section(SKILL, "Today").split())
    assert "send nothing" in today and "confirm" not in today, "Today itself writes nothing"
    assert 'Which one first? Or say "draft them all"' in today
    assert 'go on with "Draft them all"' in today


def test_the_prompt_brings_the_round_to_clients_without_skills():
    from mcp import Client

    async def run():
        async with Client(m.mcp) as mcp:
            prompt, = (await mcp.list_prompts()).prompts
            msg, = (await mcp.get_prompt("today", {})).messages
            return prompt.description, msg.content.text

    description, text = asyncio.run(run())
    assert skills_ext.section(SKILL, HEADING) in text
    assert text.index("### Today") < text.index(f"### {HEADING}")
    assert "write loop" not in text, "the prompt must not point at a part of the skill it leaves out"
    assert "until you ask for drafts" in description, description


def test_the_skill_does_not_contradict_the_list():
    skill = " ".join((skills_ext.SKILLS_DIR / SKILL / "SKILL.md").read_text("utf-8").split())
    assert "you handle one item at a time" not in skill
    assert "The user reads the exact text first, every time" in skill
    scout = " ".join((skills_ext.SKILLS_DIR / "community-scout" / "SKILL.md").read_text("utf-8").split())
    dms = skill.split("### Direct messages", 1)[1].split("### Pin", 1)[0]
    for limit in ("Skool allows 10 new chats a week", "at most three a day", "existing chats do not count"):
        assert limit in dms, f"both places must give the same limit: {limit!r}"
        assert limit in scout, f"community-scout must give the same limit: {limit!r}"
    assert "start no more new chats; existing chats go on" in dms and "stop for today" not in skill
    assert "it ends new chats, not existing ones" in skill.split("## Stop signs", 1)[1]
    loop = skill.split("## The write loop", 1)[1].split("## What the tools handle", 1)[0]
    assert "draft it again" in loop, "the server refuses a changed text without its own draft"


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok: five drafts open at once, only the approved ones go out, once; the round's text holds")


if __name__ == "__main__":
    main()
