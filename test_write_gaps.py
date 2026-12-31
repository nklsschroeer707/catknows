"""Self-check: the writes added on 2026-12-19 go out exactly as Skool's own page sends them, and only on purpose.

First contact by DM (`chat-request`), the unread mark of a chat, notification
marks and switches, community pictures, About media, the own profile,
duplicating in the classroom, category order and sidebar links
(docs/API.md §5.14). Each tool: confirm=false sends nothing, confirm=true sends
the one documented request, a bad argument is refused before any request.

Nothing here touches Skool: the client talks to a stand-in that records every
call. The stand-in's answers are made up where the shape was not measured.

Run: python test_write_gaps.py    (no network, no pytest)
"""

from __future__ import annotations

import os
import tempfile
import traceback
from contextlib import contextmanager

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this
os.environ["CATKNOWS_WRITE_GAP_S"] = "0"  # not a test of the write gap
# Keep every run out of the real ~/.catknows/writes.jsonl.
os.environ["CATKNOWS_AUDIT_LOG"] = os.path.join(tempfile.mkdtemp(), "writes.jsonl")

from catknows import audit, normalize
from catknows.client import SkoolClient
from catknows.http import SkoolHTTP, SkoolHTTPError

SLUG = "some-group"
GID = "gid-1"
ME = "me-1"
USER = "0123456789abcdef0123456789abcdef"
CHANNEL = "ch-1"
OLD = {"logoUrl": "https://img/old-logo.png", "faviconUrl": "https://img/old-fav.png",
       "logoBigUrl": "https://img/old-big.png", "coverSmallUrl": "https://img/old-small.png"}


class _FakeHTTP:
    """Records every call of every kind, reads included: 'no call' means none."""

    def __init__(self, answers=None, fail=None):
        self.calls = []
        self.answers = answers or {}
        self.fail = fail or {}
        self.uploads = []

    @property
    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]

    def _answer(self, method, path, default):
        if (method, path) in self.fail:
            raise self.fail[(method, path)]
        return self.answers.get((method, path), default)

    def get_api2(self, path):
        self.calls.append(("GET", path, None))
        if path == f"/groups/{SLUG}":
            return {"id": GID}
        if path == "/self/prefs/nf":
            return self._answer("GET", path, [{"key": "chat-emails", "value": "on"},
                                              {"key": "new-follower", "value": "off"}])
        if path == f"/groups/{GID}/links":
            return {"links": [{"url": "https://a.example", "label": "A"},
                              {"url": "https://b.example", "label": "B"}]}
        if path == f"/groups/{GID}/labels":
            return {"labels": [{"id": "c1"}, {"id": "c2"}, {"id": "c3"}]}
        if path.startswith("/self/notifications"):
            return {"messages": [{"id": "n1", "created_at": 111}, {"id": "n2", "created_at": 222}],
                    "has_more": False}
        if path.startswith("/files?ids="):
            return {"files": [{"id": "f1", "metadata": {
                "read_url": "https://img/new.png", "image_sm_url": "https://img/new-sm.png",
                "image_md_url": "https://img/new-md.png"}}]}
        if path == "/self":
            return {"id": ME}
        if path == f"/users/{ME}":
            return {"id": ME, "email": "me@example.com",
                    "metadata": {"bio": "old bio", "link_website": "https://old.example"}}
        return self._answer("GET", path, {})

    def get_next(self, path, slug=""):
        self.calls.append(("GET", path, None))
        return {"pageProps": {"currentGroup": {"id": GID, "name": SLUG, "metadata": dict(OLD)}}}

    def post_api2(self, path, body):
        self.calls.append(("POST", path, body))
        if path == "/files":
            return {"file": {"id": "f1", "metadata": {}}, "write_url": "https://s3/put"}
        return self._answer("POST", path, {})

    def put_api2(self, path, body):
        self.calls.append(("PUT", path, body))
        return self._answer("PUT", path, {})

    def put_api2_text(self, path, text):
        self.calls.append(("PUT-TEXT", path, text))
        return self._answer("PUT", path, {})

    def delete_api2(self, path, body=None):
        self.calls.append(("DELETE", path, body))
        return self._answer("DELETE", path, {})

    def put_bytes(self, url, data, headers):
        self.uploads.append((url, len(data)))


def _client(**kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP(**kw)
    c.self_user = lambda: {"id": ME}
    return c


@contextmanager
def _served(client):
    from catknows import mcp_server as m

    old = m._get_client
    m._get_client = lambda: client
    try:
        yield m
    finally:
        m._get_client = old


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _refused(call, *needles):
    try:
        call()
    except ValueError as e:
        for n in needles:
            assert n in str(e), (n, str(e))
        return
    raise AssertionError("not refused")


def _picture():
    path = os.path.join(tempfile.mkdtemp(), "zz-test.png")
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    return path


# -- first contact by DM -----------------------------------------------------------


def test_start_dm_draft_sends_nothing_and_warns():
    c = _client()
    with _served(c) as m:
        out = _fn(m.start_dm)(SLUG, USER, "hello")
    assert c.http.calls == [], c.http.calls
    assert out["status"].startswith("DRAFT") and "riskiest" in out["not_verified"], out


def test_start_dm_opens_the_chat_then_sends():
    c = _client(answers={("POST", f"/users/{USER}/chat-request?g={GID}"):
                         {"channel": {"id": CHANNEL, "user": {"email": "x@example.com"}},
                          "created": False}})
    with _served(c) as m:
        out = _fn(m.start_dm)(SLUG, USER, "hello", confirm=True)
    assert c.http.writes == [
        ("POST", f"/users/{USER}/chat-request?g={GID}", {}),
        ("POST", f"/channels/{CHANNEL}/messages?ct=wdm", {"content": "hello", "attachments": []}),
    ], c.http.writes
    assert out["status"] == "sent" and out["channel_id"] == CHANNEL, out
    assert out["new_conversation"] is False and "example.com" not in str(out), out


def test_start_dm_reports_a_new_conversation():
    c = _client(answers={("POST", f"/users/{USER}/chat-request?g={GID}"):
                         {"channel": {"id": CHANNEL}, "created": True}})
    with _served(c) as m:
        assert _fn(m.start_dm)(SLUG, USER, "hi", confirm=True)["new_conversation"] is True


def test_start_dm_names_skools_limit_and_sends_no_message():
    c = _client(fail={("POST", f"/users/{USER}/chat-request?g={GID}"):
                      SkoolHTTPError("HTTP 429 on ...", 429)})
    with _served(c) as m:
        try:
            _fn(m.start_dm)(SLUG, USER, "hello", confirm=True)
        except SkoolHTTPError as e:
            assert e.status == 429, e.status  # callers that stop on 429 still stop
            assert "10 new chats per week" in str(e) and "Nothing was sent" in str(e), str(e)
            assert "send_dm" in str(e), "chats that exist go on, and the text says how"
            assert m._error_text(e).endswith("or any other."), "cut short on the way out"
        else:
            raise AssertionError("429 swallowed")
    assert len(c.http.writes) == 1, c.http.writes  # no message, no second try


def test_start_dm_without_a_channel_sends_no_message():
    c = _client()  # the stand-in answers {} to the chat request
    with _served(c) as m:
        try:
            _fn(m.start_dm)(SLUG, USER, "hello", confirm=True)
        except SkoolHTTPError as e:
            assert "nothing was sent" in str(e)
        else:
            raise AssertionError("sent without a channel")
    assert len(c.http.writes) == 1


def test_start_dm_refuses_bad_arguments_before_any_request():
    c = _client()
    with _served(c) as m:
        _refused(lambda: _fn(m.start_dm)(SLUG, "..", "hello", confirm=True), "user_id")
        _refused(lambda: _fn(m.start_dm)(SLUG, USER, "  ", confirm=True), "content")
    assert c.http.calls == []


# -- chat unread, notifications ------------------------------------------------------


def test_mark_chat_unread():
    c = _client()
    with _served(c) as m:
        assert _fn(m.mark_chat_unread)(CHANNEL)["status"].startswith("DRAFT")
        assert c.http.calls == []
        out = _fn(m.mark_chat_unread)(CHANNEL, confirm=True)
    assert c.http.writes == [("POST", f"/channels/{CHANNEL}/unread", None)], c.http.writes
    assert out["status"] == "marked_unread"


def test_mark_notification_sends_its_own_created_at():
    c = _client()
    with _served(c) as m:
        assert _fn(m.mark_notification_read)("n2")["status"].startswith("DRAFT")
        assert c.http.calls == []
        _fn(m.mark_notification_read)("n2", confirm=True)
        _fn(m.mark_notification_read)("n1", read=False, confirm=True)
    assert c.http.writes == [("POST", "/messages/n2/read", {"created_at": 222}),
                             ("POST", "/messages/n1/unread", {"created_at": 111})], c.http.writes


def test_an_unknown_notification_is_not_marked():
    c = _client()
    with _served(c) as m:
        _refused(lambda: _fn(m.mark_notification_read)("nope", confirm=True), "newest 150")
    assert c.http.writes == []


def test_mark_all_notifications_draft_says_it_cannot_be_undone():
    c = _client()
    with _served(c) as m:
        out = _fn(m.mark_all_notifications_read)()
    assert c.http.calls == []
    assert "CANNOT" in out["not_verified"] and "CANNOT BE UNDONE" in str(out["would_mark_all_read"])


def test_mark_all_notifications_bodies():
    c = _client()
    with _served(c) as m:
        _fn(m.mark_all_notifications_read)(confirm=True)
        _fn(m.mark_all_notifications_read)(SLUG, "mentions", confirm=True)
        _refused(lambda: _fn(m.mark_all_notifications_read)(category="x", confirm=True), "category")
    assert c.http.writes == [
        ("POST", "/messages", {"cmd": "read", "all": True, "group_id": ""}),
        ("POST", "/messages", {"cmd": "read", "all": False, "group_id": GID,
                               "category": "mentions"}),
    ], c.http.writes


def test_notification_settings_read_and_set():
    c = _client()
    with _served(c) as m:
        assert _fn(m.get_notification_settings)() == {
            "settings": {"chat-emails": "on", "new-follower": "off"}}
        assert _fn(m.set_notification_setting)("new-follower", True)["status"].startswith("DRAFT")
        assert c.http.writes == []
        _fn(m.set_notification_setting)("new-follower", True, confirm=True)
        _fn(m.set_notification_setting)("global-likes", False, confirm=True)
        _refused(lambda: _fn(m.set_notification_setting)("digest", True, confirm=True), "key")
    assert c.http.writes == [
        ("POST", "/self/prefs/nf", [{"key": "new-follower", "value": "on"}]),
        ("POST", "/self/prefs/nf", [{"key": "global-likes", "value": "off"}]),
    ], c.http.writes


# -- community pictures, About media ---------------------------------------------


def test_community_images_draft_shows_the_current_addresses():
    c = _client()
    with _served(c) as m:
        out = _fn(m.set_community_images)(SLUG, icon=_picture())
    assert c.http.writes == [] and c.http.uploads == []
    assert out["would_set"]["current"] == {
        "icon": OLD["logoUrl"], "favicon": OLD["faviconUrl"],
        "cover": OLD["logoBigUrl"], "cover_small": OLD["coverSmallUrl"]}, out


def test_community_images_upload_and_set():
    c = _client()
    pic = _picture()
    with _served(c) as m:
        out = _fn(m.set_community_images)(SLUG, icon=pic, cover=pic, confirm=True)
    puts = [w for w in c.http.writes if w[0] == "PUT"]
    assert puts == [
        ("PUT", f"/groups/{GID}", {"remove_logo": False, "remove_logo_big": False,
                                   "logo": "https://img/new.png", "favicon": "https://img/new.png"}),
        ("PUT", f"/groups/{GID}", {"remove_logo": False, "remove_logo_big": False,
                                   "logo_big": "https://img/new.png",
                                   "cover_small": "https://img/new-md.png"}),
    ], puts
    assert len(c.http.uploads) == 2 and out["previous"]["icon"] == OLD["logoUrl"], out


def test_community_images_put_back_by_address_without_upload():
    c = _client()
    with _served(c) as m:
        _fn(m.set_community_images)(SLUG, icon=OLD["logoUrl"], favicon=OLD["faviconUrl"],
                                    cover=OLD["logoBigUrl"], cover_small=OLD["coverSmallUrl"],
                                    confirm=True)
    assert c.http.uploads == []
    assert [w[2] for w in c.http.writes] == [
        {"remove_logo": False, "remove_logo_big": False,
         "logo": OLD["logoUrl"], "favicon": OLD["faviconUrl"]},
        {"remove_logo": False, "remove_logo_big": False,
         "logo_big": OLD["logoBigUrl"], "cover_small": OLD["coverSmallUrl"]}], c.http.writes


def test_community_images_refusals():
    c = _client()
    with _served(c) as m:
        _refused(lambda: _fn(m.set_community_images)(SLUG, confirm=True), "Nothing to set")
        _refused(lambda: _fn(m.set_community_images)(SLUG, favicon="https://x/y.png",
                                                     confirm=True), "Nothing to set")
        _refused(lambda: _fn(m.set_community_images)(SLUG, icon="http://x/y.png", confirm=True),
                 "https://")
    assert c.http.writes == []


def test_about_media_add_move_remove():
    c = _client()
    pic = _picture()
    with _served(c) as m:
        assert _fn(m.add_about_media)(SLUG, pic)["status"].startswith("DRAFT")
        assert c.http.calls == [] and c.http.uploads == []
        _fn(m.add_about_media)(SLUG, pic, confirm=True)
        _fn(m.move_about_media)(SLUG, "att-1", confirm=True)
        _fn(m.remove_about_media)(SLUG, "att-1", confirm=True)
        _refused(lambda: _fn(m.move_about_media)(SLUG, "att-1", move=2, confirm=True), "move")
        _refused(lambda: _fn(m.add_about_media)(SLUG, f"{pic},{pic}", confirm=True), "one")
    writes = [w for w in c.http.writes if w[1] != "/files"]
    assert writes == [
        ("POST", f"/groups/{GID}/add-landing-page-attachment",
         {"landing_page_attachment_type": 1,
          "image": {"file_id": "f1", "original_url": "https://img/new.png",
                    "small_url": "https://img/new-sm.png", "big_url": "https://img/new-md.png"},
          "video": {}}),
        ("POST", f"/groups/{GID}/update-landing-page-attachment-position"
                 "?attachment-id=att-1&move=-1", None),
        ("POST", f"/groups/{GID}/remove-landing-page-attachment?attachment-id=att-1", None),
    ], writes


def test_about_media_is_read_from_the_json_string():
    raw = ('{"attachments_data":[{"id":"a1","landing_page_attachment_type":1,'
           '"image":{"original_url":"https://img/1.png"},"video":{}},'
           '{"id":"a2","landing_page_attachment_type":2,"image":{},'
           '"video":{"video_url":"https://v/2"}}]}')
    assert normalize.about_media(raw) == [
        {"attachment_id": "a1", "kind": "image", "url": "https://img/1.png"},
        {"attachment_id": "a2", "kind": "video", "url": "https://v/2"}]
    assert normalize.about_media(None) == [] and normalize.about_media("not json") == []


# -- own profile -------------------------------------------------------------------


def test_profile_draft_sends_nothing():
    c = _client()
    with _served(c) as m:
        out = _fn(m.update_my_profile)(bio="new bio")
    assert c.http.calls == [] and out["would_update"] == {"bio": "new bio"}, out


def test_profile_sends_bare_text_per_field_to_the_own_user_only():
    c = _client()
    with _served(c) as m:
        out = _fn(m.update_my_profile)(bio="new bio", website="https://new.example", confirm=True)
    assert c.http.writes == [
        ("PUT-TEXT", f"/users/{ME}/metadata/bio?type=string", "new bio"),
        ("PUT-TEXT", f"/users/{ME}/metadata/link_website?type=string", "https://new.example"),
    ], c.http.writes
    assert out["previous"] == {"bio": "old bio", "link_website": "https://old.example"}, out
    assert "example.com" not in str(out), out  # the account's e-mail stays in


def test_profile_refusals():
    c = _client()
    with _served(c) as m:
        _refused(lambda: _fn(m.update_my_profile)(confirm=True), "Nothing to change")
        _refused(lambda: _fn(m.update_my_profile)(bio="x" * 151, confirm=True), "150")
        _refused(lambda: _fn(m.update_my_profile)(website="example.com", confirm=True), "https://")
    _refused(lambda: SkoolClient.check_profile_fields({"email": "a@b.c"}), "not a profile field")
    assert c.http.calls == []


def test_the_text_put_goes_through_the_one_write_path():
    """`put_api2_text` is `_write_api2` with a bare text body: spaced, logged, not JSON."""
    seen = {}

    class _Transport:
        def put(self, url, **kw):
            seen.update(url=url, **kw)

            class _R:
                status_code, text = 200, ""
            return _R()

    http = SkoolHTTP.__new__(SkoolHTTP)

    class _S:
        auth_token, cookie_header, waf_token = "t", "c", ""
    http.session, http._http, http._cache = _S(), _Transport(), {}
    http._api2_headers = lambda: {"Content-Type": "application/json"}
    log = os.path.join(tempfile.mkdtemp(), "w.jsonl")
    old = os.environ["CATKNOWS_AUDIT_LOG"]
    os.environ["CATKNOWS_AUDIT_LOG"] = log
    try:
        with audit.context("update_my_profile"):
            assert http.put_api2_text("/users/me-1/metadata/bio?type=string", "Zeile ä") == {}
    finally:
        os.environ["CATKNOWS_AUDIT_LOG"] = old
    assert seen["data"] == "Zeile ä" and "json" not in seen, seen
    assert seen["headers"]["Content-Type"].startswith("text/plain"), seen["headers"]
    line = open(log, encoding="utf-8").read()
    assert "update_my_profile" in line and "Zeile" not in line, line


# -- classroom, categories, links --------------------------------------------------


def test_duplicate_course_item():
    c = _client(answers={("POST", "/courses/p1/duplicate"): None})
    with _served(c) as m:
        assert _fn(m.duplicate_course_item)("p1")["status"].startswith("DRAFT")
        assert c.http.calls == []
        out = _fn(m.duplicate_course_item)("p1", confirm=True)
        _refused(lambda: _fn(m.duplicate_course_item)("..", confirm=True), "course_id")
    assert c.http.writes == [("POST", "/courses/p1/duplicate", None)], c.http.writes
    assert out["status"] == "duplicated", out


def test_move_category_reads_the_place_and_sends_old_and_new():
    c = _client()
    with _served(c) as m:
        draft = _fn(m.move_category)(SLUG, "c3", 1)
        assert c.http.writes == [] and draft["would_move"]["from_place"] == 3, draft
        _fn(m.move_category)(SLUG, "c3", 1, confirm=True)
        _refused(lambda: _fn(m.move_category)(SLUG, "c3", 4, confirm=True), "1..3")
        _refused(lambda: _fn(m.move_category)(SLUG, "c2", 2, confirm=True), "nothing to move")
        _refused(lambda: _fn(m.move_category)(SLUG, "zz", 1, confirm=True), "no category")
    # Skool takes neighbouring places only (a jump is HTTP 400, measured 2026-12-19).
    assert c.http.writes == [("POST", f"/groups/{GID}/move-label", {"old": 3, "new": 2}),
                             ("POST", f"/groups/{GID}/move-label", {"old": 2, "new": 1})], \
        c.http.writes


def test_a_move_that_fails_half_way_says_where_the_category_stands():
    c = _client()
    sent = []

    def post(path, body):
        sent.append(body)
        if len(sent) == 2:
            raise SkoolHTTPError("HTTP 400 on ...: invalid move", 400)
        return {}

    c.http.post_api2 = post
    try:
        c.move_category(SLUG, 1, 3)
    except SkoolHTTPError as e:
        assert "place 2" in str(e) and e.status == 400, str(e)
    else:
        raise AssertionError("the failure was swallowed")
    assert sent == [{"old": 1, "new": 2}, {"old": 2, "new": 3}], sent


def test_sidebar_links_read_create_update_delete():
    c = _client()
    with _served(c) as m:
        assert _fn(m.get_sidebar_links)(SLUG) == {"links": [
            {"position": 1, "label": "A", "url": "https://a.example"},
            {"position": 2, "label": "B", "url": "https://b.example"}]}
        for draft in (_fn(m.create_sidebar_link)(SLUG, "https://c.example", "C"),
                      _fn(m.update_sidebar_link)(SLUG, 2, "https://c.example", "C"),
                      _fn(m.delete_sidebar_link)(SLUG, 2)):
            assert draft["status"].startswith("DRAFT"), draft
        assert c.http.writes == []
        # a delete shows WHICH link goes, an update the one it replaces
        assert _fn(m.delete_sidebar_link)(SLUG, 2)["would_delete"]["label"] == "B"
        assert _fn(m.update_sidebar_link)(SLUG, 1, "https://c.example", "C")["would_update"][
            "current"] == {"label": "A", "url": "https://a.example"}
        _fn(m.create_sidebar_link)(SLUG, "https://c.example", "C", confirm=True)
        _fn(m.update_sidebar_link)(SLUG, 2, "https://d.example", "D", confirm=True)
        gone = _fn(m.delete_sidebar_link)(SLUG, 2, confirm=True)
        assert gone["deleted"] == {"label": "B", "url": "https://b.example"}, gone
        _refused(lambda: _fn(m.delete_sidebar_link)(SLUG, 3, confirm=True), "1..2")
        _refused(lambda: _fn(m.create_sidebar_link)(SLUG, "c.example", "C", confirm=True), "url")
        _refused(lambda: _fn(m.update_sidebar_link)(SLUG, 0, "https://c.example", "C",
                                                    confirm=True), "position")
        _refused(lambda: _fn(m.delete_sidebar_link)(SLUG, True, confirm=True), "position")
    assert c.http.writes == [
        ("POST", f"/groups/{GID}/links", {"url": "https://c.example", "label": "C"}),
        ("PUT", f"/groups/{GID}/links/2", {"url": "https://d.example", "label": "D"}),
        ("DELETE", f"/groups/{GID}/links/2", None),
    ], c.http.writes


def test_an_archived_community_is_refused_before_any_write():
    c = _client()
    c.http.get_api2 = lambda path, _orig=c.http.get_api2: (
        {"id": GID, "archived": True, "metadata": {"archived": 1}} if path == f"/groups/{SLUG}"
        else _orig(path))
    with _served(c) as m:
        for call in (lambda: _fn(m.create_sidebar_link)(SLUG, "https://c.example", "C", confirm=True),
                     lambda: _fn(m.start_dm)(SLUG, USER, "hello", confirm=True),
                     lambda: _fn(m.add_about_media)(SLUG, _picture(), confirm=True)):
            try:
                call()
            except Exception as e:  # noqa: BLE001
                assert "archiv" in str(e).lower(), str(e)
            else:
                raise AssertionError("an archived community was written to")
    assert c.http.writes == [] and c.http.uploads == [], c.http.writes


def test_every_new_tool_is_annotated():
    from catknows import mcp_server as m

    # The rare marks and edits are actions behind four merged tools.
    writers = {"start_dm", "mark_read", "set_notification_setting",
               "set_community_images", "edit_about_media", "update_my_profile",
               "duplicate_course_item", "edit_category", "edit_sidebar_link"}
    assert writers <= m._DESTRUCTIVE and not writers & m._READ_ONLY
    assert {"get_notification_settings", "get_sidebar_links"} <= m._READ_ONLY


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok  {name}")
            except Exception:  # noqa: BLE001
                failed += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    raise SystemExit(1 if failed else print("all green"))
