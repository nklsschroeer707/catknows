"""Self-check: the checks a post or comment passes right before it is sent.

Lessons from running catknows for real, enforced in code for every user, with
no setting. They read Skool, so they run only when the user confirms (a draft
stays free of Skool calls):

- A plain "@Name" becomes a real tag when exactly one member of the community
  fits; otherwise it stays text and is reported as not tagged.
- A reply to a top-level comment tags that comment's author (not the sender,
  not twice).
- No comment under a deleted post, no reply to a deleted comment.
- No second reply: if the sender already answered in that thread after the
  other person's last comment, nothing is sent and their reply is shown.
- The email to all members goes out at most once per 72 hours.
- A post category given by name is turned into its id.

Run: python test_write_rules.py    (no network, no pytest)
"""

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from catknows.client import SkoolClient
from catknows.http import SkoolHTTPError

ME, ANN, BEA = "me1", "u_ann", "u_bea"
POST, TOP, REPLY, MINE = "post1", "top1", "reply1", "mine1"
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


def _node(pid, uid, first, last, created, content="", children=()):
    return {"post": {"id": pid, "user_id": uid, "created_at": created,
                     "metadata": {"content": content},
                     "user": {"id": uid, "first_name": first, "last_name": last}},
            "children": list(children)}


def _tree(*top_children):
    return {"post_tree": {"children": list(top_children)}}


MEMBERS = [
    {"id": BEA, "firstName": "Bea", "lastName": "Berg", "name": "bea-berg"},
    {"id": "u_bob1", "firstName": "Bob", "lastName": "Hendricks", "name": "bob-h"},
    {"id": "u_bob2", "firstName": "Bob", "lastName": "Miller", "name": "bob-m"},
    {"id": ANN, "firstName": "Ann", "lastName": "Lee", "name": "ann-lee"},
]


class _FakeHTTP:
    def __init__(self, by_id=None, tree=None, group=None, members=MEMBERS, total=None):
        self.by_id = by_id or {}
        self.tree = tree or _tree()
        self.group = group or {"id": "g1", "metadata": {}}
        self.members = members
        self.total = total
        self.log = []

    def get_api2(self, path):
        self.log.append(("GET", path))
        if path == "/self":
            return {"id": ME}
        if path.startswith("/groups/"):
            return self.group
        if path.startswith(f"/posts/{POST}/comments"):
            return self.tree
        pid = path.removeprefix("/posts/")
        if pid not in self.by_id:
            raise SkoolHTTPError("404 post not found", 404)
        return self.by_id[pid]

    def uncache(self, q):
        return 0  # nothing is cached here

    def get_next(self, q, slug):
        self.log.append(("NEXT", q))
        query = parse_qs(urlsplit(q).query)["q"][0].lower()
        words = query.split()
        hits = [u for u in self.members
                if all(w in f"{u['firstName']} {u['lastName']} {u['name']}".lower() for w in words)]
        total = len(hits) if self.total is None else self.total
        return {"pageProps": {"members": [{"id": "m_" + u["id"], "user": u} for u in hits],
                              "totalMembers": total}}


def _client(**kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP(**kw)
    return c


EXISTS = {POST: {"id": POST}, TOP: {"id": TOP, "parent_id": POST, "user_id": ANN},
          REPLY: {"id": REPLY, "parent_id": TOP, "user_id": BEA}}


# -- what a confirm reads is Skool's state now, not the read cache ----------------

def _cached(answers: dict):
    """A client on the real HTTP layer with its cache; `answers` is Skool, and can change."""
    from catknows.http import SkoolHTTP

    def get(url, **kw):
        path = url.split("skool.com", 1)[1].split("?")[0]
        found = answers.get(path)
        return type("R", (), {"status_code": 200 if found is not None else 404,
                              "text": json.dumps(found if found is not None else {"e": 1})})()

    http = SkoolHTTP(type("S", (), {"cookie_header": "c=1", "auth_token": "t", "waf_token": "w"})())
    http._http = type("T", (), {"get": staticmethod(get)})()
    http.writes = []
    http.post_api2 = lambda path, body: http.writes.append(body) or {}
    c = SkoolClient.__new__(SkoolClient)
    c.http = http
    return c


def _skool():
    return {"/self": {"id": ME}, "/groups/s": {"id": "g1", "metadata": {}},
            f"/posts/{POST}": EXISTS[POST], f"/posts/{TOP}": EXISTS[TOP],
            f"/posts/{POST}/comments": _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-22T10:00:00"))}


def test_confirm_sees_a_reply_made_by_hand_after_the_thread_was_read():
    skool = _skool()
    c = _cached(skool)
    c.comments(POST, "g1")
    assert c.comment_checks("s", POST, "Hi", TOP)["stop"] == ""
    skool[f"/posts/{POST}/comments"] = _tree(_node(
        TOP, ANN, "Ann", "Lee", "2026-12-22T10:00:00",
        children=[_node(MINE, ME, "Me", "", "2026-12-22T11:00:00")]))
    top, = c.comments(POST, "g1")["post_tree"]["children"]
    assert top["children"] == [], "a plain read stays cached"
    assert c.comment_checks("s", POST, "Hi", TOP)["stop"] == "already_answered"


def test_confirm_sees_a_post_or_comment_deleted_after_it_was_read():
    for gone, stop in ((POST, "post_deleted"), (TOP, "comment_deleted")):
        skool = _skool()
        c = _cached(skool)
        c.post_by_id(gone)
        del skool[f"/posts/{gone}"]
        assert c.post_by_id(gone)["id"] == gone, "a plain read stays cached"
        assert c.comment_checks("s", POST, "Hi", TOP)["stop"] == stop


def test_confirm_sees_an_email_sent_after_the_group_was_read():
    skool = _skool()
    c = _cached(skool)
    c.http.get_api2("/groups/s")
    skool["/groups/s"] = {"id": "g1", "metadata": {"last_notify_all": "2026-12-22T10:00:00"}}
    out = c.post_checks("s", "Hi", labels="a" * 32, notify_members=True, now=NOW)
    assert out["stop"] == "email_cooldown", out


def test_an_edit_keeps_what_was_changed_by_hand_after_the_read():
    skool = {"/posts/p1": {"id": "p1", "metadata": {"title": "Old", "content": "a"}}}
    c = _cached(skool)
    c.post_by_id("p1")
    skool["/posts/p1"] = {"id": "p1", "metadata": {"title": "New by hand", "content": "a"}}
    c.update_post("p1", content="b")
    body, = c.http.writes
    assert body["title"] == "New by hand" and body["content"] == "b", body


# -- plain @names --------------------------------------------------------------

def test_unique_member_is_tagged():
    out = _client().resolve_mentions("s", "thanks @Bea and @Ann Lee!")
    assert out["content"] == ("thanks [@Bea Berg](obj://user/u_bea) and "
                              "[@Ann Lee](obj://user/u_ann)!"), out
    assert out["tagged"] == ["Bea Berg", "Ann Lee"] and out["not_tagged"] == [], out


def test_ambiguous_and_unknown_stay_text():
    out = _client().resolve_mentions("s", "@Bob and @Zed, hi")
    assert out["content"] == "@Bob and @Zed, hi", out
    names = [n["name"] for n in out["not_tagged"]]
    assert names == ["Bob", "Zed"], out
    assert "several" in out["not_tagged"][0]["why"], out


def test_full_name_settles_a_shared_first_name():
    out = _client().resolve_mentions("s", "@Bob Miller see this")
    assert out["content"] == "[@Bob Miller](obj://user/u_bob2) see this", out


def test_a_capitalised_second_word_is_never_cut_to_the_first():
    # Only one Bea in the community, but "Bea Thanks" may be a surname: no tag.
    out = _client().resolve_mentions("s", "@Bea Thanks a lot")
    assert out["content"] == "@Bea Thanks a lot", out
    assert out["not_tagged"] == [{"name": "Bea Thanks",
                                  "why": "no member named 'Bea Thanks'"}], out
    # Two Bobs exist, neither is Bob Jones: never tag Hendricks or Miller.
    out = _client().resolve_mentions("s", "Thanks @Bob Jones, great")
    assert out["content"] == "Thanks @Bob Jones, great" and out["tagged"] == [], out
    # Only one Bob in the community, still not him for "@Bob Miller".
    only_one = [u for u in MEMBERS if u["id"] != "u_bob2"]
    out = _client(members=only_one).resolve_mentions("s", "Thanks @Bob Miller, great")
    assert out["content"] == "Thanks @Bob Miller, great" and out["tagged"] == [], out


CAT = "u_cat"
MULTI = MEMBERS + [
    {"id": CAT, "firstName": "The Skool", "lastName": "Cat", "name": "the-skool-cat"},
    {"id": "u_mary", "firstName": "Mary Ann", "lastName": "Van Dyke", "name": "mary-vd"},
    {"id": "u_skool", "firstName": "The", "lastName": "Skool", "name": "the-skool"},
]


def test_names_of_three_and_four_words_are_tagged():
    # Live 2026-12-22: "@The Skool Cat" was cut to "@The Skool" and stayed text.
    out = _client(members=MULTI).resolve_mentions("s", "hi @The Skool Cat, welcome")
    assert out["content"] == "hi [@The Skool Cat](obj://user/u_cat), welcome", out
    out = _client(members=MULTI).resolve_mentions("s", "@Mary Ann Van Dyke thanks")
    assert out["content"] == "[@Mary Ann Van Dyke](obj://user/u_mary) thanks", out


def test_the_longest_full_name_wins_and_a_shorter_one_is_taken_when_exact():
    # "The Skool" is a member too: the longer full name still wins.
    out = _client(members=MULTI).resolve_mentions("s", "@The Skool Cat")
    assert out["tagged"] == ["The Skool Cat"], out
    # No "Ann Lee Danke": Ann Lee is an exact full name, "Danke" stays text.
    out = _client().resolve_mentions("s", "@Ann Lee Danke dir")
    assert out["content"] == "[@Ann Lee](obj://user/u_ann) Danke dir", out
    # Never down to one word: "@Bea Thanks Again" tags nobody.
    out = _client().resolve_mentions("s", "@Bea Thanks Again")
    assert out["tagged"] == [] and out["content"] == "@Bea Thanks Again", out


def test_a_lowercase_second_word_is_just_the_sentence():
    out = _client().resolve_mentions("s", "@Bea thanks a lot")
    assert out["content"] == "[@Bea Berg](obj://user/u_bea) thanks a lot", out


def test_tag_at_the_end_before_punctuation_and_before_a_link():
    for text, want in (
        ("Thanks a lot @Bea", "Thanks a lot [@Bea Berg](obj://user/u_bea)"),
        ("Thanks @Bea.", "Thanks [@Bea Berg](obj://user/u_bea)."),
        ("Thanks @Bea!", "Thanks [@Bea Berg](obj://user/u_bea)!"),
        ("see @Bea[x](https://x.io)", "see [@Bea Berg](obj://user/u_bea)[x](https://x.io)"),
    ):
        out = _client().resolve_mentions("s", text)
        assert out["content"] == want and out["tagged"] == ["Bea Berg"], (text, out)


def test_tagged_lists_only_what_landed_in_the_text():
    from catknows.formatting import apply_tags_used
    text, used = apply_tags_used("@Bea, @Ann", {"Bea": ("u1", "Bea B"), "Zed": ("u9", "Zed")})
    assert text == "[@Bea B](obj://user/u1), @Ann" and used == {"Bea"}, (text, used)


def test_naive_times_count_as_utc():
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00", "question?", [
        _node(MINE, ME, "Me", "Self", "2026-12-20T11:00:00", "answer one"),
    ]))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "again", TOP)
    assert out["stop"] == "already_answered", out
    group = {"id": "g1", "metadata": {"last_notify_all": "2026-12-22T10:00:00"}}
    out = _client(group=group).post_checks("s", "b", labels="a" * 32,
                                           notify_members=True, now=NOW)
    assert out["stop"] == "email_cooldown", out


def test_a_cut_off_search_is_not_proof_of_uniqueness():
    out = _client(total=40).resolve_mentions("s", "@Bea hi")
    assert out["content"] == "@Bea hi" and out["not_tagged"][0]["name"] == "Bea", out


def test_no_plain_mention_no_request():
    c = _client()
    out = c.resolve_mentions("s", "[@Bea Berg](obj://user/u_bea) hi, mail a@b.co")
    assert c.http.log == [] and out["tagged"] == [] and out["not_tagged"] == [], c.http.log


def test_lookups_are_capped():
    text = " ".join(f"@Name{chr(97 + i)}" for i in range(14))
    c = _client()
    out = c.resolve_mentions("s", text)
    assert len([x for x in c.http.log if x[0] == "NEXT"]) <= SkoolClient.MENTION_LOOKUPS_MAX
    assert len(out["not_tagged"]) == 14, out


# -- comments: deleted, already answered, author tag ----------------------------

def test_comment_under_a_deleted_post_stops():
    out = _client(by_id={}).comment_checks("s", POST, "hi")
    assert out["stop"] == "post_deleted", out


def test_reply_to_a_deleted_comment_stops():
    out = _client(by_id={POST: {"id": POST}}).comment_checks("s", POST, "hi", TOP)
    assert out["stop"] == "comment_deleted", out


def test_reply_to_a_top_level_comment_tags_its_author():
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z", "question?"))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "good point", TOP)
    assert out["stop"] == "", out
    assert out["content"] == "[@Ann Lee](obj://user/u_ann) good point", out
    assert "Ann Lee" in out["tagged"], out


def test_no_author_tag_when_already_tagged_or_own_comment():
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z"))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "@Ann good point", TOP)
    assert out["content"] == "[@Ann Lee](obj://user/u_ann) good point", out
    own = _tree(_node(TOP, ME, "Me", "Self", "2026-12-20T10:00:00Z"))
    by_id = {**EXISTS, TOP: {"id": TOP, "parent_id": POST, "user_id": ME}}
    out = _client(by_id=by_id, tree=own).comment_checks("s", POST, "more", TOP)
    assert out["content"] == "more", out


def test_top_level_comment_gets_no_author_tag():
    out = _client(by_id=EXISTS).comment_checks("s", POST, "hello all")
    assert out["stop"] == "" and out["content"] == "hello all", out


def test_already_answered_stops_with_the_earlier_reply():
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z", "question?", [
        _node(MINE, ME, "Me", "Self", "2026-12-20T11:00:00Z", "answer one"),
    ]))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "answer two", TOP)
    assert out["stop"] == "already_answered", out
    assert out["your_reply"]["comment_id"] == MINE, out
    assert out["your_reply"]["content"] == "answer one", out


def test_the_same_text_twice_is_refused_even_when_the_thread_reopened():
    # Live 2026-12-22 the same reply went out twice. Their newer comment
    # reopens the thread, but the identical text of ours stops it.
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z", "question?", [
        _node(MINE, ME, "Me", "Self", "2026-12-20T11:00:00Z",
              "[@Ann Lee](obj://user/u_ann)  Answer   one"),
        _node("ann2", ANN, "Ann", "Lee", "2026-12-20T12:00:00Z", "follow-up?"),
    ]))
    c = _client(by_id=EXISTS, tree=tree)
    out = c.comment_checks("s", POST, "answer ONE", TOP)
    assert out["stop"] == "already_posted" and out["your_reply"]["comment_id"] == MINE, out
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "answer two", TOP)
    assert out["stop"] == "", out
    # An earlier untagged "Thanks!" is not the new "@Ann Lee Thanks!".
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z", "question?", [
        _node(MINE, ME, "Me", "Self", "2026-12-20T11:00:00Z", "Thanks!"),
        _node("ann2", ANN, "Ann", "Lee", "2026-12-20T12:00:00Z", "follow-up?"),
    ]))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "Thanks!", TOP)
    assert out["stop"] == "" and out["content"].startswith("[@Ann Lee]"), out


def test_my_id_comes_from_the_session_token_without_a_request():
    import base64
    import json
    from types import SimpleNamespace

    me = "a" * 32
    body = base64.urlsafe_b64encode(json.dumps({"user_id": me}).encode()).decode().rstrip("=")
    c = _client()
    c.http.session = SimpleNamespace(auth_token=f"h.{body}.s")
    assert c.my_id() == me and ("GET", "/self") not in c.http.log
    c.http.session = SimpleNamespace(auth_token="not-a-jwt")
    assert c.my_id() == ME and ("GET", "/self") in c.http.log, "falls back to /self"


def test_a_newer_comment_of_theirs_reopens_the_thread():
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z", "question?", [
        _node(MINE, ME, "Me", "Self", "2026-12-20T11:00:00Z", "answer one"),
        _node("ann2", ANN, "Ann", "Lee", "2026-12-20T12:00:00Z", "follow-up?"),
    ]))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "answer two", TOP)
    assert out["stop"] == "", out


def test_a_reply_of_mine_to_someone_else_does_not_count():
    tree = _tree(_node(TOP, ANN, "Ann", "Lee", "2026-12-20T10:00:00Z", "question?", [
        _node(REPLY, BEA, "Bea", "Berg", "2026-12-20T10:30:00Z", "me too"),
        _node(MINE, ME, "Me", "Self", "2026-12-20T11:00:00Z",
              "[@Bea Berg](obj://user/u_bea) yes"),
    ]))
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "answer", TOP)
    assert out["stop"] == "", out
    # ...but it does count for Bea, whose reply it answered
    out = _client(by_id=EXISTS, tree=tree).comment_checks("s", POST, "again", REPLY)
    assert out["stop"] == "already_answered", out


# -- posts: category, email cooldown -------------------------------------------

def _group(last_ns):
    return {"id": "g1", "metadata": {"last_notify_all": last_ns}}


def _ns(dt):
    return int(dt.timestamp() * 1_000_000_000)


def test_email_inside_72_hours_stops_with_the_next_slot():
    last = NOW - timedelta(hours=20)
    out = _client(group=_group(_ns(last))).post_checks(
        "s", "body", labels="a" * 32, notify_members=True, now=NOW)
    assert out["stop"] == "email_cooldown", out
    assert out["email_allowed_again_at"] == (last + timedelta(hours=72)).isoformat(timespec="minutes"), out


def test_email_after_72_hours_passes_and_without_email_nothing_is_read():
    out = _client(group=_group(_ns(NOW - timedelta(hours=73)))).post_checks(
        "s", "body", labels="a" * 32, notify_members=True, now=NOW)
    assert out["stop"] == "", out
    c = _client(group=_group(_ns(NOW)))
    out = c.post_checks("s", "body", labels="a" * 32, notify_members=False, now=NOW)
    assert out["stop"] == "" and c.http.log == [], c.http.log


def test_email_reads_the_camelcase_spelling_too():
    group = {"id": "g1", "metadata": {"lastNotifyAll": _ns(NOW - timedelta(hours=1))}}
    out = _client(group=group).post_checks("s", "b", labels="a" * 32,
                                           notify_members=True, now=NOW)
    assert out["stop"] == "email_cooldown", out


def test_category_name_becomes_its_id():
    c = _client()
    c.post_categories = lambda slug, **kw: [{"id": "c" * 32, "name": "📮 Feedback"}]
    out = c.post_checks("s", "b", labels="feedback", now=NOW)
    assert out["labels"] == "c" * 32, out
    try:
        c.post_checks("s", "b", labels="nope", now=NOW)
    except ValueError as e:
        assert "Feedback" in str(e), e
    else:
        raise AssertionError("an unknown category must be refused with the list")


def test_category_id_is_taken_as_is_without_a_request():
    c = _client()
    out = c.post_checks("s", "b", labels="d" * 32, now=NOW)
    assert out["labels"] == "d" * 32 and c.http.log == [], c.http.log


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok: confirm-time checks tag members, stop on deleted posts, double replies "
          "and an email inside 72 h, and resolve category names")
