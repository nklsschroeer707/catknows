"""The optional DM limits: per Skool account, rolling windows, off by default.

CATKNOWS_DM_PER_DAY caps the sent DMs of 24 hours (send_dm and start_dm together),
CATKNOWS_NEW_CHATS_PER_WEEK the newly opened chats of 7 days. At the limit nothing goes to
Skool and the error says from when it works again. Offline: transport and both
clocks are faked.

    .venv/bin/python test_dm_limit.py
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import io
import json
import os
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the DM tools only exist with this
_tmp = tempfile.TemporaryDirectory()
os.environ["CATKNOWS_AUDIT_LOG"] = str(Path(_tmp.name) / "w.jsonl")

import catknows.mcp_server as m  # noqa: E402
from catknows import dm_limit, quota, upgrade_app  # noqa: E402
from catknows import http as http_mod  # noqa: E402
from catknows.auth import Session  # noqa: E402
from catknows.client import SkoolClient  # noqa: E402
from catknows.http import SkoolHTTPError, SkoolSecurityChallenge  # noqa: E402

DMS, CHATS = "CATKNOWS_DM_PER_DAY", "CATKNOWS_NEW_CHATS_PER_WEEK"
ANNA, BEN = "a" * 32, "b" * 32
START = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc).timestamp()
HOUR = 3600
DAY = 24 * HOUR
_now = [START]
dm_limit._now = lambda: _now[0]
http_mod._clock = lambda: _now[0]
http_mod._sleep = lambda s: None  # the write gap has its own test


class _Resp:
    def __init__(self, code, text):
        self.status_code, self.text = code, text


class _Skool:
    """The faked transport. `known`: members who already have a chat with this account."""

    def __init__(self):
        self.sent, self.opened, self.gets, self.known = [], [], [], set()
        self.answer = None  # a (code, text) or an exception for the next message
        self.delay = 0

    def post(self, url, **kw):
        path = url.split("api2.skool.com")[1]
        if "/chat-request" in path:
            user = path.split("/")[2]
            self.opened.append(user)
            return _Resp(200, json.dumps({"channel": {"id": "ch-" + user},
                                          "created": user not in self.known}))
        if "/messages?" in path:
            if self.delay:
                time.sleep(self.delay)
            answer, self.answer = self.answer, None
            if isinstance(answer, Exception):
                raise answer
            if answer:
                return _Resp(*answer)
            self.sent.append(path.split("/")[2])
        return _Resp(200, '{"id": "x"}')

    def get(self, url, **kw):
        self.gets.append(url)
        return _Resp(200, '{"channel": {"group_id": "g"}, "messages": []}')


def _token(user, login=1):
    body = base64.urlsafe_b64encode(json.dumps({"user_id": user, "iat": login}).encode())
    return f"h.{body.decode().rstrip('=')}.s{login}"


def _client(user=ANNA, login=1, skool=None):
    token = _token(user, login)
    c = SkoolClient(Session(f"auth_token={token}", token, "w"))
    c.http._http = skool or _Skool()
    c.group_id_for = lambda slug, for_write=False: "g"
    return c, c.http._http


@contextlib.contextmanager
def _limits(dms=None, chats=None):
    dm_limit._used.clear()
    dm_limit._told.clear()
    http_mod._last_write_at.clear()
    _now[0] = START
    for name, value in ((DMS, dms), (CHATS, chats)):
        os.environ.pop(name, None)
        if value is not None:
            os.environ[name] = str(value)
    try:
        yield
    finally:
        os.environ.pop(DMS, None)
        os.environ.pop(CHATS, None)


def _refused(fn) -> str:
    try:
        fn()
    except dm_limit.DmLimitReached as e:
        return str(e)
    raise AssertionError("the limit did not stop this call")


def _start(c, user, text="hello"):
    real, m._get_client = m._get_client, lambda: c
    try:
        return m.start_dm("my-community", user, text, confirm=True)
    finally:
        m._get_client = real


# -- off ------------------------------------------------------------------------


def test_without_the_variables_nothing_is_limited_or_counted():
    with _limits():
        c, skool = _client()
        for i in range(40):
            c.send_dm("ch", "hi")
            _start(c, f"u{i}")
        assert len(skool.sent) == 80 and len(skool.opened) == 40
        assert not dm_limit._used, "off keeps nothing in memory"


def test_an_unreadable_value_is_off_and_says_so_once():
    for bad in ("many", "-3", "0", "2.5"):
        err = io.StringIO()
        with _limits(dms=bad), contextlib.redirect_stderr(err):
            c, skool = _client()
            for _ in range(5):
                c.send_dm("ch", "hi")
        assert len(skool.sent) == 5, bad
        lines = err.getvalue().splitlines()
        assert len(lines) == 1 and DMS in lines[0] and "off" in lines[0], (bad, lines)


# -- the two limits -------------------------------------------------------------


def test_the_dm_limit_stops_before_skool_and_says_from_when():
    with _limits(dms=2):
        c, skool = _client()
        c.send_dm("ch", "one")
        _now[0] += HOUR
        c.send_dm("ch", "two")
        text = _refused(lambda: c.send_dm("ch", "three"))
        assert skool.sent == ["ch", "ch"], "nothing may go to Skool"
        assert text == (
            "This Skool account has reached the catknows limit of 2 direct messages in 24 hours, "
            "so nothing was sent. The next one can go out from 10:00 UTC on January 1, 2027 "
            "(in about 23 h). Do not retry before then."), text


def test_both_dm_tools_share_the_dm_limit_even_in_an_existing_chat():
    with _limits(dms=2):
        c, skool = _client()
        skool.known = {"u1", "u2"}
        c.send_dm("ch", "hi")
        assert _start(c, "u1")["new_conversation"] is False
        _refused(lambda: _start(c, "u2"))
        assert len(skool.sent) == 2


def test_the_new_chat_limit_counts_only_new_chats():
    with _limits(chats=1):
        c, skool = _client()
        skool.known = {"old1", "old2"}
        _start(c, "old1")
        _start(c, "old2")
        _start(c, "new1")
        text = _refused(lambda: _start(c, "new2"))
        assert skool.opened == ["old1", "old2", "new1"], "the stopped one never reached Skool"
        assert text == (
            "This Skool account has reached the catknows limit of 1 newly opened chat in 7 days, "
            "so nothing was sent. The next new chat can be opened from 10:00 UTC on January 7, "
            "2027 (in about 7 days). Do not retry before then. People you already have a chat "
            "with can still be reached with send_dm."), text
        c.send_dm("ch-new1", "still fine")
        assert len(skool.sent) == 4


def test_with_both_limits_reached_the_later_time_is_named():
    with _limits(dms=1, chats=1):
        c, skool = _client()
        c.open_chat("u1", "g")  # a chat, no message
        _now[0] += HOUR
        c.send_dm("ch", "hi")
        text = _refused(lambda: _start(c, "u2"))
        assert "from 10:00 UTC on January 7, 2027 (in about 6 days 23 h)" in text, text
        assert "send_dm" not in text, "with the DM limit full send_dm is no way out"
        _now[0] = START + 6.5 * DAY
        c.send_dm("ch", "hi")
        text = _refused(lambda: _start(c, "u2"))
        assert "1 direct message in 24 hours" in text and "on January 7" in text, text


def test_new_chats_are_counted_over_seven_days():
    with _limits(dms=50, chats=1):
        c, skool = _client()
        _start(c, "u1")
        _now[0] = START + 7 * DAY - 1
        _refused(lambda: _start(c, "u2"))
        _now[0] = START + 7 * DAY
        _start(c, "u2")
        assert skool.opened == ["u1", "u2"]


def test_the_waiting_time_is_readable():
    said = {1: "1 min", 60: "1 h", 125: "2 h 5 min", 23 * 60: "23 h", 1440: "1 day",
            1441: "1 day 1 h", 6 * 1440 + 90: "6 days 2 h", 7 * 1440 - 1: "7 days"}
    assert {k: dm_limit._duration(k) for k in said} == said


def test_the_window_is_rolling():
    with _limits(dms=2):
        c, skool = _client()
        c.send_dm("ch", "one")
        _now[0] += HOUR
        c.send_dm("ch", "two")
        _now[0] = START + 24 * HOUR - 1
        _refused(lambda: c.send_dm("ch", "too early"))
        _now[0] = START + 24 * HOUR
        c.send_dm("ch", "three")  # only the first one has aged out
        _refused(lambda: c.send_dm("ch", "four"))
        assert len(skool.sent) == 3


# -- whose limit ----------------------------------------------------------------


def test_two_accounts_have_their_own_limits():
    with _limits(dms=1):
        a, _ = _client(ANNA)
        b, skool_b = _client(BEN)
        a.send_dm("ch", "hi")
        _refused(lambda: a.send_dm("ch", "hi"))
        b.send_dm("ch", "hi")
        assert skool_b.sent == ["ch"]


def test_a_new_login_of_the_same_account_keeps_counting():
    with _limits(dms=1):
        _client(ANNA, login=1)[0].send_dm("ch", "hi")
        again, skool = _client(ANNA, login=2)
        _refused(lambda: again.send_dm("ch", "hi"))
        assert skool.sent == []


# -- what counts ----------------------------------------------------------------


def test_a_failed_message_uses_nothing_up():
    from curl_cffi.requests.exceptions import RequestException

    with _limits(dms=1):
        c, skool = _client()
        for answer, error in (((500, "no"), SkoolHTTPError), ((403, "no"), SkoolHTTPError),
                              (RequestException("down"), SkoolHTTPError),
                              ((200, '{"code": "AUTH-SEC-501"}'), SkoolSecurityChallenge)):
            skool.answer = answer
            try:
                c.send_dm("ch", "hi")
            except error:
                pass
            else:
                raise AssertionError(answer)
        c.send_dm("ch", "hi")
        assert skool.sent == ["ch"]


def test_an_accepted_message_with_an_unreadable_answer_counts():
    with _limits(dms=1):
        c, skool = _client()
        skool.answer = (200, "<html>")
        try:
            c.send_dm("ch", "hi")
        except SkoolHTTPError:
            pass
        _refused(lambda: c.send_dm("ch", "again"))


def test_other_writes_and_reads_of_a_chat_do_not_count():
    with _limits(dms=1, chats=1):
        c, _ = _client()
        c.mark_chat_unread("ch")
        c.http.post_api2("/messages", {"cmd": "read"})
        c.http.post_api2("/channels/ch/read", None)
        c.chat_messages("ch", count=1)
        assert not dm_limit._used


# -- at the same time -----------------------------------------------------------


def test_parallel_messages_do_not_overrun_the_limit():
    """Two logins of one account: the write gap's lock (per token) does not help here."""
    with _limits(dms=5):
        skool = _Skool()
        skool.delay = 0.01
        clients = [_client(ANNA, login=i, skool=skool)[0] for i in range(20)]
        stopped = []

        def one(c):
            try:
                c.send_dm("ch", "hi")
            except dm_limit.DmLimitReached:
                stopped.append(1)

        threads = [threading.Thread(target=one, args=(c,)) for c in clients]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(skool.sent) == 5 and len(stopped) == 15, (len(skool.sent), len(stopped))


def test_start_dm_opens_no_chat_when_the_dm_limit_is_full():
    with _limits(dms=1):
        c, skool = _client()
        c.group_id_for = lambda *a, **k: skool.gets.append("group") or "g"
        c.send_dm("ch", "hi")
        _refused(lambda: _start(c, "u1"))
        assert skool.opened == [] and skool.gets == [], "not even a read goes to Skool"
        _refused(lambda: c.open_chat("u1", "g"))  # Python callers: the same
        assert skool.opened == []


def test_an_opened_chat_keeps_its_place_for_its_message():
    """Another DM between "open" and "send" must not leave an empty chat behind."""
    with _limits(dms=1):
        c, skool = _client()
        c.open_chat("u1", "g")
        _refused(lambda: c.send_dm("other", "squeezing in"))
        c.send_dm("ch-u1", "hello")
        assert skool.sent == ["ch-u1"]
        _refused(lambda: c.send_dm("ch-u1", "one more"))


def test_a_chat_opened_without_a_message_gives_its_place_back():
    with _limits(dms=1):
        c, skool = _client()
        c.open_chat("u1", "g")
        _now[0] += dm_limit.HOLD_S
        c.send_dm("other", "hi")
        assert skool.sent == ["other"]


def test_a_failed_first_message_uses_no_dm_up():
    with _limits(dms=1):
        c, skool = _client()
        skool.answer = (500, "no")
        try:
            _start(c, "u1")
        except SkoolHTTPError:
            pass
        c.send_dm("other", "hi")
        assert skool.sent == ["other"]


def test_an_attachment_is_not_uploaded_when_the_limit_is_full():
    with _limits(dms=1):
        c, skool = _client()
        uploads = []
        c.upload_file = lambda gid, p: uploads.append(p) or {"id": "f"}
        c.send_dm("ch", "hi")
        real, m._get_client = m._get_client, lambda: c
        try:
            _refused(lambda: m.send_dm("ch", "with file", attachments="x.png", confirm=True))
        finally:
            m._get_client = real
        assert uploads == [] and skool.gets == []


# -- memory, and the way to the client ------------------------------------------


def test_old_entries_are_dropped_for_every_account():
    with _limits(dms=3, chats=3):
        for i in range(30):
            _start(_client(f"{i:032x}")[0], "u1")
        assert len(dm_limit._used) == 60
        _now[0] += 7 * DAY
        _client(BEN)[0].send_dm("ch", "hi")
        assert list(dm_limit._used) == [("dm", BEN)], dm_limit._used


def test_the_refusal_is_readable_over_mcp_and_the_draft_stays():
    from mcp import Client

    c, skool = _client()

    async def run(confirm):
        async with Client(m.mcp) as client:
            return await client.call_tool("send_dm", {"channel_id": "ch", "content": "hi",
                                                      "confirm": confirm})

    real, m._get_client = m._get_client, lambda: c
    m._DRAFTS.clear()
    try:
        with _limits(dms=1):
            c.send_dm("ch", "the only one")
            asyncio.run(run(False))
            res = asyncio.run(run(True))
            text = res.content[0].text
            assert res.is_error and "limit of 1 direct message in 24 hours" in text, res
            assert text.rstrip().endswith("Do not retry before then."), "cut short: " + text
            assert "Skool refused" not in text, "it is catknows that stops here"
            assert len(m._DRAFTS) == 1 and not m._IN_FLIGHT, "the draft is not used up"
            _now[0] += 24 * HOUR
            assert not asyncio.run(run(True)).is_error and len(skool.sent) == 2
    finally:
        m._get_client = real


def test_the_free_request_comes_back():
    c, _ = _client()
    use = quota.Use(True, 5, datetime(2027, 1, 1).date(), month="2026-12")

    def get_client():  # what _spend_free_request does on the hosted server
        upgrade_app.CALL.get().update(free=use, free_id=ANNA)
        return c

    given_back = []
    real, m._get_client = m._get_client, get_client
    refund, quota.refund = quota.refund, lambda sid, u: given_back.append(sid)
    try:
        with _limits(dms=1):
            c.send_dm("ch", "hi")
            for name, args in (("send_dm", {"channel_id": "ch"}),
                               ("start_dm", {"community_slug": "s", "user_id": "u1"})):
                tool = m.mcp._tool_manager.get_tool(name).fn
                tool(**args, content="more", confirm=False)
                try:
                    tool(**args, content="more", confirm=True)
                except Exception as e:
                    assert "limit of 1 direct message" in str(e), e
                else:
                    raise AssertionError("not stopped")
        assert given_back == [ANNA, ANNA], given_back
    finally:
        m._get_client, quota.refund = real, refund


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("all green")
