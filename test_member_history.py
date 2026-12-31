"""Self-check: get_member_profile(history_page=N) tells the whole story, or says what is missing.

Measured on cat-knows-1423, 2026-12-31 (docs/API.md §1.3b): the profile page lists
every thread a member takes part in, but carries at most two of their own
comments per thread and never anybody else's. So each thread's comments are read.

Run: python test_member_history.py    (no network, no pytest)
"""

import json

import catknows.client as client_mod
import catknows.mcp_server as m
from catknows.client import SkoolClient
from catknows.http import SkoolHTTPError

client_mod._INTER_PAGE_DELAY_S = 0
SLUG = "some-group"
ANNA = {"id": "u-anna", "name": "anna-1", "firstName": "Anna", "lastName": "A"}
ME, BEN = "u-me", "u-ben"
TAG_ANNA = "[@Anna A](obj://user/u-anna)"
TAG_BEN = "[@Ben B](obj://user/u-ben)"


def _post(pid, uid, comments, text="body"):
    return {"post": {"id": pid, "name": f"slug-{pid}", "userId": uid, "rootId": pid,
                     "user": {"name": uid[2:]}, "createdAt": "2026-12-01T10:00:00Z",
                     "metadata": {"title": f"T {pid}", "content": text, "comments": comments}}}


def _c(cid, uid, text, minute, *kids):
    return {"post": {"id": cid, "user_id": uid, "root_id": "x", "user": {"name": uid[2:]},
                     "created_at": f"2026-12-01T11:{minute:02d}:00Z",
                     "metadata": {"content": text}}, "children": list(kids)}


class _HTTP:
    def __init__(self, pages, threads, total=None, fail=None):
        self.pages, self.threads, self.fail = pages, threads, fail or {}
        self.total = sum(map(len, pages.values())) if total is None else total
        self.gets, self.uncached = [], []

    def uncache(self, q):
        self.uncached.append(q)

    def get_next(self, q, slug):
        self.gets.append(q)
        page = int(q.split("&p=")[1]) if "&p=" in q else 1
        return {"pageProps": {"currentUser": ANNA, "total": self.total, "hasMore": False,
                              "postTrees": self.pages.get(page, [])}}

    def get_api2(self, q):
        self.gets.append(q)
        if q.startswith("/groups/"):
            return {"id": "g1", "group": {"id": "g1"}}
        pid = q.split("/")[2]
        if pid in self.fail:
            raise SkoolHTTPError("refused", status=self.fail[pid])
        cursor = int(q.split("created-gt=")[1].split("&")[0])
        parts = self.threads.get(pid, [])
        if cursor >= len(parts):
            return {"post_tree": {"children": []}, "last": cursor}
        return {"post_tree": {"children": parts[cursor]}, "last": cursor + 1}

    def _no_write(self, *a, **k):
        raise AssertionError("a read sent a write")

    post_api2 = put_api2 = delete_api2 = _no_write


def _run(pages, threads, page=1, me=ME, **kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _HTTP(pages, threads, **kw)
    c.my_id = lambda: me
    c.group_id_for = lambda slug, **k: "g1"
    old = m._get_client
    m._get_client = lambda: c
    try:
        fn = getattr(m.get_member_profile, "fn", m.get_member_profile)
        return fn("anna-1", SLUG, history_page=page), c.http
    finally:
        m._get_client = old


def _ids(thread):
    return [e["comment_id"] for e in thread["exchange"]]


def test_all_their_comments_and_my_replies():
    # Three own comments (the profile page would carry two), my replies in between.
    parts = [[_c("a1", "u-anna", "I am a nurse", 1,
                 _c("m1", ME, "Nice!", 2), _c("b1", BEN, "hi", 3), _c("a2", "u-anna", "thx", 4)),
              _c("b2", BEN, "other talk", 5, _c("m2", ME, "for ben", 6))],
             [_c("a3", "u-anna", "one more", 7)]]
    out, _ = _run({1: [_post("p1", ME, 7)]}, {"p1": parts})
    t = out["history"]["threads"][0]
    assert _ids(t) == ["a1", "m1", "a2", "a3"], _ids(t)
    assert [e["from"] for e in t["exchange"]] == ["member", "you", "member", "member"]
    assert t["exchange"][0]["text"] == "I am a nurse"
    assert t["post_by"] == "you" and t["others_comments"] == 3, t


def test_my_words_to_somebody_else_stay_out():
    parts = [[_c("a1", "u-anna", "q", 1, _c("m1", ME, f"{TAG_BEN} yes", 2),
                 _c("m2", ME, f"{TAG_BEN} {TAG_ANNA} both", 3)),
              _c("m3", ME, f"welcome {TAG_ANNA}", 4), _c("m4", ME, "hello all", 5)]]
    out, _ = _run({1: [_post("p1", BEN, 5)]}, {"p1": parts})
    assert _ids(out["history"]["threads"][0]) == ["a1", "m2", "m3"]


def test_my_comment_under_their_post_counts_as_a_reply():
    out, _ = _run({1: [_post("p1", "u-anna", 2, "My question")]},
                  {"p1": [[_c("m1", ME, "Here is how", 1), _c("b1", BEN, "same", 2)]]})
    t = out["history"]["threads"][0]
    assert t["post_by"] == "member" and t["text"] == "My question" and _ids(t) == ["m1"], t


def test_a_reply_under_somebody_elses_comment_shows_what_it_answered():
    out, _ = _run({1: [_post("p1", ME, 2)]},
                  {"p1": [[_c("b1", BEN, "Which tool do you use?", 1, _c("a1", "u-anna", "Claude", 2))]]})
    e = out["history"]["threads"][0]["exchange"][0]
    assert e["under"] == {"by": "ben", "text": "Which tool do you use?"}, e


def test_pages_and_the_end():
    pages = {1: [_post(f"p{i}", "u-anna", 0) for i in range(10)], 2: [_post("p10", "u-anna", 0)]}
    out, http = _run(pages, {})
    h = out["history"]
    assert (h["threads_total"], h["page"], h["next_page"]) == (11, 1, 2), h
    assert not [q for q in http.gets if "/comments" in q], "no comments, no request"
    out, http = _run(pages, {}, page=2)
    assert "next_page" not in out["history"] and len(out["history"]["threads"]) == 1
    assert len([q for q in http.gets if "&p=2" in q]) == 1
    out, _ = _run(pages, {}, page=3)
    assert out["history"]["threads"] == [] and "next_page" not in out["history"]


def test_one_request_per_short_thread():
    parts = [[_c("a1", "u-anna", "x", 1, _c("m1", ME, "y", 2))]]
    _, http = _run({1: [_post("p1", ME, 2)]}, {"p1": parts})
    assert len([q for q in http.gets if "/comments" in q]) == 1, http.gets


def test_long_threads_are_named_not_hidden():
    big = 25 * m._HISTORY_COMMENT_PAGES
    parts = [[_c("a1", "u-anna", "x", 1)]]
    out, http = _run({1: [_post("p1", ME, big), _post("p2", ME, 30), _post("p3", ME, 0)]},
                     {"p1": parts, "p2": parts})
    t1, t2, t3 = out["history"]["threads"]
    assert _ids(t1) == ["a1"], "the first thread is always read"
    assert t2["comments_not_read"] and "exchange" not in t2 and "others_comments" not in t2, t2
    assert "comments_not_read" not in t3
    assert out["history"]["threads_not_read"] == 1 and "get_post_comments" in out["history"]["note"]
    assert not [q for q in http.gets if "/posts/p2/" in q]


def test_a_failed_thread_does_not_sink_the_rest_a_refusal_stops():
    pages = {1: [_post("p1", ME, 1), _post("p2", ME, 1)]}
    parts = {"p1": [[_c("a1", "u-anna", "x", 1)]], "p2": [[_c("a2", "u-anna", "y", 1)]]}
    out, _ = _run(pages, parts, fail={"p1": 500})
    t1, t2 = out["history"]["threads"]
    assert t1["comments_not_read"] and _ids(t2) == ["a2"]
    for status in (401, 403, 429):
        try:
            _run(pages, parts, fail={"p1": status})
        except SkoolHTTPError:
            continue
        raise AssertionError(f"{status} must stop the read")


def test_long_text_is_cut_and_says_so():
    out, _ = _run({1: [_post("p1", ME, 1, "z" * 5000)]},
                  {"p1": [[_c("a1", "u-anna", "w" * 5000, 1)]]})
    t = out["history"]["threads"][0]
    assert t["truncated"] and t["exchange"][0]["truncated"]
    assert len(t["exchange"][0]["text"]) <= m._CONTENT_CAP


def test_fresh_and_no_top_level_content():
    out, http = _run({1: [_post("p1", ME, 1)]}, {"p1": [[_c("a1", "u-anna", "x", 1)]]})
    assert any("/@anna-1.json" in q for q in http.uncached), "history is read fresh"
    assert any("/posts/p1/comments" in q for q in http.uncached)
    assert "content" not in m._wire(out)
    json.dumps(out)


def test_without_my_id_it_says_so():
    out, _ = _run({1: [_post("p1", BEN, 2)]},
                  {"p1": [[_c("a1", "u-anna", "x", 1, _c("m1", ME, "y", 2))]]}, me="")
    assert _ids(out["history"]["threads"][0]) == ["a1"]
    assert "your replies" in out["history"]["note"]


def test_default_stays_a_plain_profile():
    out, http = _run({1: [_post("p1", ME, 1)]}, {}, page=0)
    assert "history" not in out and len(http.gets) == 1


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            n += 1
    print(f"ok: {n} tests")
