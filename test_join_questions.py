"""Self-check: join questions are read before the scrub and replaced call by call.

Skool keeps a community's join questions ("membership questions") as a JSON
string in `currentGroup.metadata.survey` of the public About page, and
`surveyEnabled` says whether they are on (docs/API.md §6.5d). Its settings page
changes them one call at a time: add, update by index, move to a neighbour,
delete by index, enable, disable. `set_join_questions` takes the whole new list,
plans the fewest calls, sends them only after confirm=true, stops at the first
error and reads the questions back. Read from Skool's page code, not run live.

The scrub that drops every `survey` key (members' answers share the name) stays
as it is: only `get_join_questions` and `set_join_questions` read the
community's own list from the raw payload.

Run: python test_join_questions.py    (no network, no pytest)
"""

import copy
import itertools
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tool only exists with this

from catknows import audit, normalize
from catknows.client import SkoolClient

SLUG = "some-group"
GID = "g1"
MAIL = {"question": "💌 Email-Adress ", "type": "email", "options": []}
FOUND = {"question": "👀 How did you find us?", "type": "options",
         "options": ["Friend", "Github", "Skool Discovery", "Others"]}
BOT = {"question": "The Bot Question (don’t klick the ❤️)", "type": "options",
       "options": ["Heart", "❤️", "Love"]}
WHY = {"question": "Why do you want to join?", "type": "text", "options": []}
NOW = [MAIL, FOUND, BOT]
ANSWER = "my-private-answer@example.com"


def _stored(questions):
    """The questions as Skool stores them: no options key for text and email."""
    return [{k: v for k, v in q.items() if k != "options" or q["type"] == "options"}
            for q in questions]


def _about(questions=NOW, enabled=1):
    """An about payload like the live one of 2026-12-21, plus a member's answers
    riding along (they must never come out)."""
    return {"pageProps": {
        "currentGroup": {"id": GID, "name": SLUG, "metadata": {
            "surveyEnabled": enabled, "displayName": "Some Group",
            "survey": json.dumps({"updated_at": "2026-08-06T17:19:25Z",
                                  "survey": _stored(questions)}),
        }},
        "self": {"member": {"metadata": {"survey": json.dumps({"survey": [
            {"question": MAIL["question"], "type": "email", "answer": ANSWER}]})}}},
    }}


class _FakeHTTP:
    """Serves the about page and the group, and changes the questions the way
    Skool's page expects its calls to (move swaps neighbours)."""

    def __init__(self, questions=NOW, enabled=1, *, write_sticks=True, archived=False,
                 fail_at=None, read_back_fails=None):
        self.questions, self.enabled = copy.deepcopy(questions), enabled
        self.write_sticks, self.archived = write_sticks, archived
        self.fail_at, self.read_back_fails = fail_at, read_back_fails
        self.gets, self.writes, self.uncached = [], [], []

    def uncache(self, path):
        self.uncached.append(path)
        return 0

    def get_next(self, q, slug):
        self.gets.append(q)
        if self.writes and self.read_back_fails:
            raise self.read_back_fails
        return _about(self.questions, self.enabled)

    def get_api2(self, q):
        self.gets.append(q)
        return {"id": GID, "archived": self.archived}

    def _write(self, method, path, body):
        self.writes.append((method, path, body))
        if self.fail_at is not None and len(self.writes) - 1 == self.fail_at[0]:
            raise self.fail_at[1]
        if not self.write_sticks:
            return {}
        assert path.startswith(f"/groups/{GID}/"), path
        action, _, query = path[len(f"/groups/{GID}/"):].partition("?")
        args = dict(p.split("=") for p in query.split("&")) if query else {}
        q = None
        if body is not None:
            q = {"question": body["question"], "type": body["type"],
                 "options": body.get("options", [])}
        if action == "add-survey-question":
            self.questions.append(q)
        elif action == "update-survey-question":
            self.questions[int(args["idx"])] = q
        elif action == "delete-survey-question":
            del self.questions[int(args["idx"])]
        elif action == "move-survey-question":
            a, b = int(args["from"]), int(args["to"])
            self.questions[a], self.questions[b] = self.questions[b], self.questions[a]
        elif action in ("enable-survey", "disable-survey"):
            self.enabled = int(action == "enable-survey")
        else:
            raise AssertionError(f"unknown call {path}")
        assert sum(x["type"] == "email" for x in self.questions) <= 1, "two email questions"
        assert len(self.questions) <= 3, "more than three questions"
        return {}

    def post_api2(self, path, body):
        return self._write("post", path, body)

    def delete_api2(self, path, body=None):
        return self._write("delete", path, body)

    put_api2 = None  # never used here


def _client(*args, **kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP(*args, **kw)
    return c


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _tool(name, c, *args, **kw):
    import catknows.mcp_server as m
    old = m._get_client
    m._get_client = lambda: c
    try:
        return _fn(getattr(m, name))(SLUG, *args, **kw)
    finally:
        m._get_client = old


def _set(c, *args, **kw):
    """The tool as an agent uses it: with confirm=true, the draft comes first and
    its draft_id goes along (unless the test passes one itself)."""
    if kw.get("confirm") and "draft_id" not in kw:
        draft = _tool("set_join_questions", c, *args,
                      **{k: v for k, v in kw.items() if k != "confirm"})
        did = (draft.get("would_set_join_questions") or {}).get("draft_id")
        if did:
            kw["draft_id"] = did
    return _tool("set_join_questions", c, *args, **kw)


def _refused(fn):
    try:
        fn()
    except ValueError as e:
        return str(e)
    raise AssertionError("not refused")


def _plan(now, new, on_now=True, on_new=True):
    return SkoolClient.plan_join_questions(now, new, enabled_now=on_now, enabled_new=on_new)


def test_the_list_is_read_before_the_scrub():
    about = _about()
    got = normalize.join_questions(about)
    assert got == {"enabled": True, "updated_at": "2026-08-06T17:19:25Z", "questions": NOW}, got
    assert got["questions"][0]["question"] == "💌 Email-Adress ", "spaces stay as stored"
    out = _tool("get_join_questions", _client())
    assert out["enabled"] is True and out["updated_at"] == "2026-08-06T17:19:25Z", out
    assert out["questions"] == [{"index": i, **q} for i, q in enumerate(NOW)], out
    assert ANSWER not in json.dumps(out, ensure_ascii=False), "a member's answer came out"
    off = _tool("get_join_questions", _client([], 0))
    assert off["enabled"] is False and off["questions"] == [], off
    c = _client()
    c.http.get_next = lambda q, s: {"pageProps": {"currentGroup": {"metadata": {
        "survey": "{not json"}}}}
    bad = _tool("get_join_questions", c)
    assert bad["status"].startswith("UNREADABLE"), bad


def test_the_scrub_still_drops_every_survey():
    import catknows.mcp_server as m
    raw = m._safe_raw(_about())
    blob = json.dumps(raw, ensure_ascii=False)
    assert '"survey"' not in blob and ANSWER not in blob, "the scrub was softened"
    assert FOUND["question"] not in blob, "the question list left through the raw About"
    assert raw["pageProps"]["currentGroup"]["metadata"]["surveyEnabled"] == 1, "only survey goes"
    assert "survey" in normalize.PRIVATE_KEYS
    members = {"users": [{"id": "u1", "member": {"metadata": {"survey": json.dumps(
        {"survey": [{"question": "Why?", "type": "text", "answer": ANSWER}]})}}}]}
    assert ANSWER not in json.dumps(m._safe_raw(members)), "a member's answer survived"
    about = _tool("get_community_about", _client(), raw=True)
    assert '"survey"' not in json.dumps(about) and ANSWER not in json.dumps(about), about


def test_limits_are_skool_s():
    check = SkoolClient.check_join_questions
    assert check(NOW) == NOW
    assert check([]) == [], "no questions at all is allowed"
    assert check([{"index": 0, **WHY}]) == [WHY], "a read can be pasted back"
    assert check([{"question": "Mail?", "type": "email"}]) == [
        {"question": "Mail?", "type": "email", "options": []}]
    assert check([{"question": "Mail?", "type": "email", "options": None}])[0]["options"] == []
    assert check([{"question": "x" * 150, "type": "text"}])[0]["question"] == "x" * 150
    assert check([{"question": "🎓" + "x" * 148, "type": "text"}])
    two = {"question": "Pick", "type": "options", "options": ["a", "b"]}
    assert check([two]) == [two]
    assert check([{**two, "options": ["a", "b", "c", "d"]}])
    assert check([{**two, "options": ["o" * 100, "b"]}])
    cases = {
        "at most 3": [WHY, FOUND, BOT, {"question": "4th", "type": "text"}],
        "type must be one of": [{"question": "Q", "type": "number"}],
        "takes no options": [{"question": "Q", "type": "email", "options": ["a", "b"]}],
        "takes no options ": [{"question": "Q", "type": "text", "options": ["a"]}],
        "2 to 4 options, not 0": [{"question": "Q", "type": "options", "options": []}],
        "2 to 4 options, not 0 ": [{"question": "Q", "type": "options"}],
        "not 1": [{"question": "Q", "type": "options", "options": ["a"]}],
        "not 5": [{"question": "Q", "type": "options", "options": list("abcde")}],
        "151 characters": [{"question": "x" * 151, "type": "text"}],
        "151 characters ": [{"question": "🎓" + "x" * 149, "type": "text"}],
        "101 characters": [{**two, "options": ["o" * 101, "b"]}],
        "is blank": [{"question": "  ", "type": "text"}],
        "option 2 is blank": [{**two, "options": ["a", ""]}],
        "same option twice": [{**two, "options": ["a", "a"]}],
        "asked twice": [WHY, {**WHY, "question": "why do you want to join? "}],
        "one email question": [MAIL, {**MAIL, "question": "Other mail"}],
        "unknown fields": [{**WHY, "answer": "x"}],
        "must be a list": "one question",
        "must be a list ": {"question": "Q", "type": "text"},
        "options must be a list": [{**two, "options": "a,b"}],
    }
    for why, value in cases.items():
        said = _refused(lambda: check(value))
        assert why.strip() in said, (why, said)
    for bad in ("a\nb", "a\tb", "\x1b[31m", "a\u2028b", "a\u2029", "a\x7f", "a\x85", "\ud800"):
        _refused(lambda: check([{"question": bad, "type": "text"}]))
        _refused(lambda: check([{**two, "options": [bad, "b"]}]))


def test_the_planner_takes_the_fewest_calls():
    assert _plan(NOW, NOW) == [], "the same list costs no call"
    # three changed in place: three updates, by index
    new = [{**MAIL, "question": "Mail?"}, {**FOUND, "options": ["A", "B"]}, WHY]
    assert _plan(NOW, new) == [{"call": "update", "index": i, **new[i]} for i in range(3)]
    # 3 -> 2: the last one is deleted, nothing else moves
    assert _plan(NOW, NOW[:2]) == [{"call": "delete", "index": 2}]
    # 3 -> 1: deleted from the back, so no index shifts under a later call
    assert _plan(NOW, NOW[:1]) == [{"call": "delete", "index": 2}, {"call": "delete", "index": 1}]
    # 3 -> 0
    assert [c["index"] for c in _plan(NOW, [])] == [2, 1, 0]
    # 1 -> 3 and 2 -> 3: added at the end
    assert _plan(NOW[:1], NOW) == [{"call": "add", **FOUND}, {"call": "add", **BOT}]
    assert _plan(NOW[:2], [NOW[0], WHY, BOT]) == [
        {"call": "update", "index": 1, **WHY}, {"call": "add", **BOT}]
    # neighbours swapped: one move, not two updates
    assert _plan(NOW, [FOUND, MAIL, BOT]) == [{"call": "move", "from": 0, "to": 1}]
    # a rotation: two moves, not three updates
    assert _plan(NOW, [FOUND, BOT, MAIL]) == [{"call": "move", "from": 0, "to": 1},
                                              {"call": "move", "from": 1, "to": 2}]
    # first and last swapped: two updates beat three moves; the email leaves first
    assert _plan(NOW, [BOT, FOUND, MAIL]) == [{"call": "update", "index": 0, **BOT},
                                              {"call": "update", "index": 2, **MAIL}]
    # switching: off first, on last
    assert _plan(NOW, NOW, True, False) == [{"call": "disable"}]
    assert _plan([], [WHY], False, True) == [{"call": "add", **WHY}, {"call": "enable"}]
    assert _plan(NOW, NOW[:1], True, False)[0] == {"call": "disable"}


def test_every_plan_ends_in_the_new_list():
    """All lists of up to 3 from a small pool, each to each, run on the fake Skool:
    the result is the new list, never two email questions or four questions on
    the way (the fake asserts both), and no plan is longer than needed."""
    pool = [MAIL, FOUND, BOT, WHY, {**MAIL, "question": "Other mail"}]
    lists = [list(p) for n in range(4) for p in itertools.permutations(pool, n)
             if sum(q["type"] == "email" for q in p) <= 1]
    checked = 0
    for now, new in itertools.product(lists, repeat=2):
        c = _client(now)
        calls = _plan(now, new)
        c.send_join_question_calls(SLUG, calls)
        assert c.http.questions == new, (now, new, calls)
        floor = max(len(now), len(new)) if now != new else 0
        assert len(calls) <= floor, (now, new, calls)
        checked += 1
    assert checked > 1000, checked


def test_the_requests_are_skool_s():
    req = SkoolClient.join_question_request
    assert req(GID, {"call": "add", **WHY}) == (
        "post", f"/groups/{GID}/add-survey-question",
        {"question": WHY["question"], "type": "text"}), "no options key for text"
    assert req(GID, {"call": "update", "index": 1, **FOUND}) == (
        "post", f"/groups/{GID}/update-survey-question?idx=1",
        {"question": FOUND["question"], "type": "options", "options": FOUND["options"]})
    assert req(GID, {"call": "delete", "index": 2}) == (
        "delete", f"/groups/{GID}/delete-survey-question?idx=2", None)
    assert req(GID, {"call": "move", "from": 1, "to": 0}) == (
        "post", f"/groups/{GID}/move-survey-question?from=1&to=0", None)
    assert req(GID, {"call": "enable"}) == ("post", f"/groups/{GID}/enable-survey", None)
    assert req(GID, {"call": "disable"}) == ("post", f"/groups/{GID}/disable-survey", None)
    for bad in ({"call": "delete", "index": 3}, {"call": "delete", "index": -1},
                {"call": "delete", "index": True}, {"call": "delete", "index": "0"},
                {"call": "move", "from": 0, "to": 2}, {"call": "rename"}, "add",
                {"call": "add", "question": "x\ny", "type": "text"},
                {"call": "update", "index": 0, "question": "Q", "type": "poll"}):
        _refused(lambda: req(GID, bad))
    _refused(lambda: req("..", {"call": "enable"}))
    # one bad call in a list: nothing goes out, not even the good ones before it
    c = _client()
    _refused(lambda: c.send_join_question_calls(SLUG, [{"call": "enable"}, {"call": "x"}]))
    assert c.http.writes == [], c.http.writes


def test_the_draft_changes_nothing():
    c = _client()
    new = [MAIL, WHY]
    out = _set(c, new)
    assert out["status"].startswith("DRAFT") and c.http.writes == [], out
    would = out["would_set_join_questions"]
    assert would["questions_now"] == NOW and would["questions_new"] == new, would
    assert would["calls"] == [{"call": "delete", "index": 2},
                              {"call": "update", "index": 1, **WHY}], would["calls"]
    assert would["enabled_now"] is True and would["enabled_new"] is True, would
    assert "Not verified live" in out["not_verified"], out
    assert "before_you_show_this" in out, "new public text: the humanizer pass applies"
    assert c.http.questions == NOW, "Skool's list is as it was"
    only_off = _set(c, enabled=False)
    assert only_off["would_set_join_questions"]["calls"] == [{"call": "disable"}], only_off
    assert "before_you_show_this" not in only_off, "a switch carries no text"
    assert c.http.writes == []


def test_confirm_sends_the_calls_in_order_and_reads_back():
    c = _client()
    new = [FOUND, MAIL, WHY]
    out = _set(c, new, confirm=True)
    assert c.http.writes == [
        ("post", f"/groups/{GID}/update-survey-question?idx=0",
         {"question": FOUND["question"], "type": "options", "options": FOUND["options"]}),
        ("post", f"/groups/{GID}/update-survey-question?idx=1",
         {"question": MAIL["question"], "type": "email"}),
        ("post", f"/groups/{GID}/update-survey-question?idx=2",
         {"question": WHY["question"], "type": "text"}),
    ], c.http.writes
    assert out["status"] == "join questions set", out
    assert out["read_back"]["questions"] == new and out["calls_sent"] == 3, out
    assert ANSWER not in json.dumps(out, ensure_ascii=False)
    # read back and sent again unchanged: nothing goes out
    again = _set(c, out["read_back"]["questions"], confirm=True)
    assert again["status"].startswith("unchanged") and len(c.http.writes) == 3, again


def test_switching_on_and_off():
    c = _client(NOW, 0)
    out = _set(c, enabled=True, confirm=True)
    assert c.http.writes == [("post", f"/groups/{GID}/enable-survey", None)], c.http.writes
    assert out["status"] == "join questions set" and out["read_back"]["enabled"] is True, out
    out = _set(c, [], enabled=False, confirm=True)
    assert c.http.writes[1] == ("post", f"/groups/{GID}/disable-survey", None), c.http.writes
    assert out["status"] == "join questions set" and c.http.questions == [], out
    empty = _client([], 0)
    out = _set(empty, enabled=True, confirm=True)
    assert out["status"].startswith("REFUSED") and "at least one question" in out["status"], out
    assert empty.http.writes == []


def test_nothing_is_sent_without_a_reason():
    c = _client()
    out = _set(c, confirm=True)
    assert out["status"].startswith("REFUSED") and c.http.gets == [], out
    for bad in ([WHY, WHY], [MAIL, {**MAIL, "question": "Two"}], [{"question": "Q"}],
                "text", [WHY] * 4):
        out = _set(c, bad, confirm=True)
        assert out["status"].startswith("REFUSED"), out
    assert c.http.gets == [], "a bad list costs no request"
    out = _set(c, NOW, enabled=True, confirm=True)
    assert out["status"].startswith("unchanged") and c.http.writes == [], out
    unreadable = _client()
    unreadable.http.get_next = lambda q, s: {"pageProps": {"currentGroup": {"metadata": {
        "survey": json.dumps({"survey": "not a list"})}}}}
    out = _set(unreadable, [WHY], confirm=True)
    assert out["status"].startswith("REFUSED") and unreadable.http.writes == [], out


def test_a_write_skool_does_not_show_is_not_called_done():
    c = _client(write_sticks=False)
    out = _set(c, [MAIL, WHY], confirm=True)
    assert len(c.http.writes) == 2, c.http.writes
    assert out["status"].startswith("SENT, NOT CONFIRMED"), out
    assert out["read_back"]["questions"] == NOW, out


def test_an_error_halfway_stops_and_reads_where_it_stands():
    from catknows.http import SkoolHTTPError
    c = _client(fail_at=(1, SkoolHTTPError("HTTP 500 on /x: boom", 500)))
    out = _set(c, [FOUND, MAIL, WHY], confirm=True)
    assert len(c.http.writes) == 2, "nothing after the failing call"
    assert out["status"].startswith("STOPPED after 1 of 3 calls"), out
    assert "call 2 (update) failed" in out["status"], out
    assert out["calls_sent"] == 1, out
    assert out["read_back"]["questions"] == [FOUND, FOUND, BOT], out
    # failing at the first call: nothing out, still read back and said so
    c = _client(fail_at=(0, ConnectionError("network down")))
    out = _set(c, [MAIL, WHY], confirm=True)
    assert out["status"].startswith("STOPPED after 0 of 2"), out
    assert out["read_back"]["questions"] == NOW, out


def test_turned_away_asks_nothing_more():
    from catknows.http import SkoolHTTPError
    c = _client(fail_at=(1, SkoolHTTPError("HTTP 429 on /x", 429)))
    out = _set(c, [FOUND, MAIL, WHY], confirm=True)
    assert len(c.http.writes) == 2 and out["status"].startswith("STOPPED after 1 of 3"), out
    assert "turned the account away" in out["status"] and out["read_back"] is None, out
    assert c.http.gets[-1].startswith("/groups/"), "no read after a 429"


def test_the_security_question_stops_everything():
    from catknows.http import SkoolSecurityChallenge
    challenge = SkoolSecurityChallenge("AUTH-SEC-501", "POST", "/groups/g1/add-survey-question")
    for at, said in ((0, ""), (1, "stopped after 1 of 3 calls")):
        c = _client(fail_at=(at, challenge))
        try:
            _set(c, [FOUND, MAIL, WHY], confirm=True)
        except SkoolSecurityChallenge as e:
            assert said in str(e), e
        else:
            raise AssertionError("the security question was swallowed")
        assert len(c.http.writes) == at + 1, c.http.writes
    c = _client(read_back_fails=challenge)
    try:
        _set(c, [MAIL, WHY], confirm=True)
    except SkoolSecurityChallenge:
        pass
    else:
        raise AssertionError("the security question on the read-back was swallowed")


def test_a_failed_read_back_is_reported_not_raised():
    from catknows.http import SkoolHTTPError
    for error in (SkoolHTTPError("HTTP 500 on /about", 500), KeyError("pageProps")):
        c = _client(read_back_fails=error)
        out = _set(c, [MAIL, WHY], confirm=True)
        assert len(c.http.writes) == 2, "the writes went out"
        assert out["status"].startswith("SENT, NOT CONFIRMED — reading back failed"), out
        assert type(error).__name__ in out["status"] and out["read_back"] is None, out


def test_an_archived_community_stops_at_the_tool():
    c = _client(archived=True)
    assert _set(c, [WHY])["status"].startswith("DRAFT"), "archived stays readable"
    try:
        _set(c, [WHY], confirm=True)
    except ValueError as e:
        assert "archived" in str(e), e
    else:
        raise AssertionError("an archived community was written to")
    assert c.http.writes == [], c.http.writes


def test_each_call_leaves_one_audit_line_and_waits_its_turn():
    """Through the real write path: one line per call, no question text in it,
    and the 15 s gap between the calls (the clock is faked, nothing sleeps)."""
    import catknows.http as http_mod
    from catknows.http import SkoolHTTP

    class _Resp:
        status_code, text = 200, ""

    class _Transport:
        def __init__(self):
            self.urls = []

        def _any(self, url, **kw):
            self.urls.append(url)
            return _Resp()

        post = delete = _any

    h = SkoolHTTP.__new__(SkoolHTTP)
    h.session = type("S", (), {"cookie_header": "c", "auth_token": "jq-token",
                               "waf_token": "w"})()
    h._cache, h._http = {}, _Transport()
    h._profile = {"ua": "ua", "lang": "en", "sec_ch_ua": "", "platform": ""}
    fake = _FakeHTTP()
    h.get_next, h.get_api2 = fake.get_next, fake.get_api2
    c = SkoolClient.__new__(SkoolClient)
    c.http = h
    slept, old = [], (http_mod._sleep, http_mod._clock, os.environ.get("CATKNOWS_WRITE_GAP_S"))
    http_mod._sleep, http_mod._clock = slept.append, lambda: 100.0
    os.environ["CATKNOWS_WRITE_GAP_S"] = "15"
    http_mod._last_write_at.pop("jq-token", None)
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CATKNOWS_AUDIT_LOG"] = str(Path(tmp) / "w.jsonl")
        try:
            out = _set(c, [MAIL, WHY], enabled=False, confirm=True)
        finally:
            http_mod._sleep, http_mod._clock = old[0], old[1]
            if old[2] is None:
                os.environ.pop("CATKNOWS_WRITE_GAP_S", None)
            else:
                os.environ["CATKNOWS_WRITE_GAP_S"] = old[2]
        lines = [json.loads(x) for x in Path(audit.log_path()).read_text("utf-8").splitlines()]
    assert out["calls_sent"] == 3, out  # disable, delete 2, update 1 (the fake keeps NOW)
    assert [(x["method"], x["path"]) for x in lines] == [
        ("POST", f"/groups/{GID}/disable-survey"),
        ("DELETE", f"/groups/{GID}/delete-survey-question?idx=2"),
        ("POST", f"/groups/{GID}/update-survey-question?idx=1"),
    ], lines
    assert all(x["tool"] == "set_join_questions" and x["community"] == SLUG for x in lines)
    blob = json.dumps(lines, ensure_ascii=False)
    assert WHY["question"] not in blob and ANSWER not in blob, "content reached the log"
    assert slept == [15.0, 15.0], f"the calls must be 15 s apart: {slept}"


def test_the_tools_are_annotated():
    import catknows.mcp_server as m
    assert "set_join_questions" in m._DESTRUCTIVE and "set_join_questions" not in m._READ_ONLY
    assert "get_join_questions" in m._READ_ONLY and "get_join_questions" not in m._DESTRUCTIVE


def test_without_the_write_switch_only_the_reader_exists():
    env = dict(os.environ, CATKNOWS_ALLOW_WRITE="0")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [os.path.dirname(os.path.abspath(__file__)),
                                                      env.get("PYTHONPATH", "")]))
    code = ("import asyncio; from catknows import mcp_server as m; "
            "names = {t.name for t in asyncio.run(m.mcp.list_tools())}; "
            "print('set_join_questions' in names, 'get_join_questions' in names)")
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]
    assert done.stdout.split() == ["False", "True"], done.stdout


def _serve(c, page):
    c.http.get_next = lambda q, slug: copy.deepcopy(page)


def test_a_page_without_community_data_is_unreadable_not_empty():
    """M1: no currentGroup or metadata is never "no questions, off"."""
    pages = {
        "empty": {}, "pageProps empty": {"pageProps": {}},
        "redirect": {"pageProps": {"__N_REDIRECT": "/x/about", "__N_REDIRECT_STATUS": 307}},
        "group without metadata": {"pageProps": {"currentGroup": {"id": GID}}},
        "metadata None": {"pageProps": {"currentGroup": {"metadata": None}}},
        "metadata text": {"pageProps": {"currentGroup": {"metadata": "{}"}}},
        "group text": {"pageProps": {"currentGroup": "g1"}},
        "not a dict": [],
    }
    for name, page in pages.items():
        _refused(lambda: normalize.join_questions(page))
        c = _client()
        _serve(c, page)
        got = _tool("get_join_questions", c)
        assert got["status"].startswith("UNREADABLE"), (name, got)
        assert "questions" not in got, (name, got)
        out = _set(c, [WHY], confirm=True)
        assert out["status"].startswith("REFUSED") and c.http.writes == [], (name, out)
    # metadata there, no survey key: that, and only that, is "no questions"
    assert normalize.join_questions({"pageProps": {"currentGroup": {"metadata": {}}}}) == {
        "enabled": False, "updated_at": "", "questions": []}


def test_odd_values_in_the_list_are_unreadable():
    """S2: nothing is turned into text or a switch by guessing."""
    def page(survey, enabled=1):
        return {"pageProps": {"currentGroup": {"metadata": {
            "surveyEnabled": enabled, "survey": json.dumps(survey)}}}}

    good = {"question": "Q", "type": "options", "options": ["a", "b"]}
    bad = {
        "options with null": page({"survey": [{**good, "options": [None, "b"]}]}),
        "options with a number": page({"survey": [{**good, "options": ["a", 1]}]}),
        "options a text": page({"survey": [{**good, "options": "a,b"}]}),
        "no question": page({"survey": [{"type": "text"}]}),
        "blank question": page({"survey": [{"question": " ", "type": "text"}]}),
        "question a number": page({"survey": [{"question": 7, "type": "text"}]}),
        "no type": page({"survey": [{"question": "Q"}]}),
        "type a number": page({"survey": [{"question": "Q", "type": 1}]}),
        "enabled '0'": page({"survey": [good]}, "0"),
        "enabled 2": page({"survey": [good]}, 2),
        "enabled a list": page({"survey": [good]}, []),
        "survey not a list": page({"survey": {"q": 1}}),
        "survey false": page({"survey": False}),
        "survey a list": page([good]),
        "updated_at a number": page({"updated_at": 5, "survey": [good]}),
    }
    for name, p in bad.items():
        try:
            normalize.join_questions(p)
        except ValueError:
            continue
        raise AssertionError(f"read as fine: {name}")
    for enabled, want in ((1, True), (0, False), (True, True), (False, False), (None, False)):
        assert normalize.join_questions(page({"survey": [good]}, enabled))["enabled"] is want
    assert normalize.join_questions(page({"survey": None}))["questions"] == []
    assert normalize.join_questions(page({"survey": [{"question": "Q", "type": "text",
                                                       "options": None}]}))["questions"] == [
        {"question": "Q", "type": "text", "options": []}]


def test_confirm_reads_fresh_and_needs_the_draft():
    """S1: the calls go by index, so the confirm plans on Skool's list as it is
    now and only sends what the approved draft showed."""
    path = f"/{SLUG}/about.json?group={SLUG}"
    c = _client()
    draft = _set(c, [MAIL, WHY])
    did = draft["would_set_join_questions"]["draft_id"]
    assert c.http.uncached == [path], "the draft reads Skool's list, not the cache"
    # no draft_id: a draft again, nothing sent
    out = _tool("set_join_questions", c, [MAIL, WHY], confirm=True)
    assert out["status"].startswith("DRAFT") and "needs the draft_id" in out["status"], out
    assert c.http.writes == []
    # someone changed the list in Skool after the draft: nothing sent, new draft
    c.http.questions = [MAIL, BOT, FOUND]
    out = _tool("set_join_questions", c, [MAIL, WHY], confirm=True, draft_id=did)
    assert out["status"].startswith("DRAFT") and "not what the approved draft" in out["status"]
    assert c.http.writes == [], c.http.writes
    assert out["would_set_join_questions"]["questions_now"] == [MAIL, BOT, FOUND], out
    assert out["would_set_join_questions"]["draft_id"] != did
    # the new draft_id goes through, and both reads around the writes were fresh
    c.http.uncached.clear()
    out = _tool("set_join_questions", c, [MAIL, WHY], confirm=True,
                draft_id=out["would_set_join_questions"]["draft_id"])
    assert out["status"] == "join questions set", out
    assert c.http.uncached == [path, path], c.http.uncached


def test_fresh_skips_the_read_cache():
    """S1 on the real HTTP layer: a cached About page is dropped, other entries stay."""
    from catknows.http import SkoolHTTP

    h = SkoolHTTP.__new__(SkoolHTTP)
    url = f"https://www.skool.com/_next/data/b1/{SLUG}/about.json?group={SLUG}"
    other = "https://www.skool.com/_next/data/b1/other/about.json?group=other"
    h._cache = {url: (0.0, {"old": True}), other: (0.0, {})}
    assert h.uncache(f"/{SLUG}/about.json?group={SLUG}") == 1
    assert list(h._cache) == [other], h._cache
    asked = []
    h.get_next = lambda q, slug: asked.append(q) or {}
    c = SkoolClient.__new__(SkoolClient)
    c.http = h
    h._cache[url] = (0.0, {"old": True})
    c.community_about(SLUG)
    assert url in h._cache, "a normal read leaves the cache alone"
    c.community_about(SLUG, fresh=True)
    assert url not in h._cache and len(asked) == 2


def test_emptying_a_list_that_is_on():
    """S3: catknows' own rule, an empty list is never left switched on."""
    c = _client()
    out = _set(c, [], confirm=True)
    assert out["status"].startswith("REFUSED") and "enabled=false" in out["status"], out
    assert c.http.writes == []
    out = _set(c, [], enabled=False, confirm=True)
    assert out["status"] == "join questions set", out
    assert c.http.enabled == 0 and c.http.questions == []
    # already on and empty in Skool: nothing to do is not an error
    on_empty = _client([], 1)
    assert _set(on_empty, [])["status"].startswith("unchanged")
    out = _set(on_empty, enabled=True)
    assert out["status"].startswith("unchanged"), out


def test_the_draft_says_how_long_it_takes():
    """S4 and S8: the draft names the time and the in-between states."""
    c = _client()
    out = _set(c, [WHY], enabled=False)
    would = out["would_set_join_questions"]
    assert len(would["calls"]) == 4 and would["takes_about_seconds"] == 60, would
    assert "about a minute" in out["not_verified"] and "in-between" in out["not_verified"]
    assert "draft_id" in out["next_step"], out


def test_invisible_characters_are_refused():
    """S5: text that hides or turns itself does not go into a join question."""
    check = SkoolClient.check_join_questions
    for bad in ("\u200b", "\u200b\u200b", "\ufeff", " \u2060 ", "a\u200bb", "a\u202eb",
                "\u202ahi", "a\u2066b\u2069", "x\u200f", "\u061cx"):
        _refused(lambda: check([{"question": bad, "type": "text"}]))
        _refused(lambda: check([{"question": "Q", "type": "options", "options": [bad, "b"]}]))
    ok = "\U0001f469\u200d\U0001f4bb What do you build?"
    assert check([{"question": ok, "type": "text"}])[0]["question"] == ok, "emoji with ZWJ"


def test_401_and_403_stop_like_429():
    """S6: the real error of the HTTP layer, and nothing is read after it."""
    from catknows.http import _auth_rejected
    for code in (401, 403):
        c = _client(fail_at=(1, _auth_rejected(code, "https://api2.skool.com/groups/g1/x")))
        out = _set(c, [FOUND, MAIL, WHY], confirm=True)
        assert out["status"].startswith("STOPPED after 1 of 3"), (code, out)
        assert "turned the account away" in out["status"] and out["read_back"] is None, out
        assert len(c.http.writes) == 2 and c.http.gets[-1].startswith("/groups/"), c.http.gets


# The six calls as Skool's page code builds them (static_chunks_pages__app-3bb158a3a976df3b.js,
# Skool's API client, read 2026-11-12): method, path after /groups/{groupID}, query, body.
# Kept here as plain values so a later change of catknows cannot drift unseen.
SKOOL_PAGE_CALLS = {
    "addSurveyQuestion": ("POST", "/add-survey-question", {}, ("question", "type", "options")),
    "editSurveyQuestion": ("POST", "/update-survey-question", {"idx": "n"},
                           ("question", "type", "options")),
    "moveSurveyQuestion": ("POST", "/move-survey-question", {"from": "n", "to": "r"}, None),
    "deleteSurveyQuestion": ("DELETE", "/delete-survey-question", {"idx": "n"}, None),
    "enableSurvey": ("POST", "/enable-survey", {}, None),
    "disableSurvey": ("POST", "/disable-survey", {}, None),
}


def test_the_calls_match_skool_s_page_code():
    """S6: every call catknows builds against the table above."""
    from urllib.parse import parse_qs, urlsplit
    ours = {
        "addSurveyQuestion": {"call": "add", **FOUND},
        "editSurveyQuestion": {"call": "update", "index": 1, **FOUND},
        "moveSurveyQuestion": {"call": "move", "from": 2, "to": 1},
        "deleteSurveyQuestion": {"call": "delete", "index": 0},
        "enableSurvey": {"call": "enable"},
        "disableSurvey": {"call": "disable"},
    }
    assert set(ours) == set(SKOOL_PAGE_CALLS)
    for name, call in ours.items():
        method, path, query, body_keys = SKOOL_PAGE_CALLS[name]
        m, p, body = SkoolClient.join_question_request(GID, call)
        parts = urlsplit(p)
        assert m.upper() == method, (name, m)
        assert parts.path == f"/groups/{GID}{path}", (name, p)
        assert sorted(parse_qs(parts.query)) == sorted(query), (name, p)
        if body_keys is None:
            assert body is None, (name, body)
        else:
            assert set(body) <= set(body_keys) and {"question", "type"} <= set(body), (name, body)
    # options only for multiple choice, as the page sends `options: undefined` otherwise
    for kind in ("text", "email"):
        body = SkoolClient.join_question_request(
            GID, {"call": "add", "question": "Q", "type": kind})[2]
        assert body == {"question": "Q", "type": kind}, body


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("all green")
