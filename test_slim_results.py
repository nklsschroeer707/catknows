"""Self-check: list and write results carry what a reader needs, not Skool's scaffolding.

- `list_posts` / `search_community` rows: no group_id, root_id, is_toplevel,
  empty poll, files or video ids; bodies over 1,000 characters are cut and
  say `truncated`; `unanswered=true` keeps posts without a comment.
- `list_chat_channels`: per channel who, the last message in short, unread,
  the read receipt; never the participant's profile.
- A write's answer: id, name, title (and a post's address), not the whole
  object Skool sends back. What the vault and Skool Cat bridges read from a
  confirmed post (post.id, post.name, post.metadata.title) stays.

Run: python test_slim_results.py    (no network, no pytest)
"""

import json
import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402

SLUG = "cats"
ME, OTHER = "a" * 32, "b" * 32
PROFILE = {"bio": "b" * 400, "pictureProfile": "https://p.example/x.png", "spData": "{}",
           "affiliateCode": "secret"}


def _tree(i, comments=0, body="Hello"):
    return {"post": {"id": f"p{i}", "name": f"post-{i}", "postType": "generic",
                     "groupId": "g" * 32, "userId": OTHER, "rootId": f"p{i}",
                     "createdAt": "2026-12-20T10:00:00Z", "labelId": "lab1",
                     "user": {"name": "anna", "metadata": PROFILE},
                     "metadata": {"title": f"Post {i}", "content": body, "comments": comments,
                                  "upvotes": 2, "attachments": "", "videoIds": ""}}}


class _Client:
    def __init__(self, trees=()):
        self.trees = list(trees)

    def posts(self, slug, limit=None, sort="activity", unread_only=False, category_id="",
              fresh=False):
        return self.trees[:limit]

    def post_categories(self, slug):
        return [{"id": "lab1", "name": "General"}]

    def search(self, slug, query, kind="posts", page=1):
        return {"postTrees": self.trees, "totalPosts": len(self.trees), "totalPostPages": 1}

    def chat_channels(self, offset=0, limit=30, unread_only=False):
        return {"channels": [{
            "id": "ch1", "user_ids": [ME, OTHER], "unread_user_ids": [ME],
            "user": {"id": OTHER, "name": "anna", "firstName": "Anna", "lastName": "Berg",
                     "metadata": PROFILE},
            "last_message_at": "2026-12-21T09:00:00Z", "updated_at": "2026-12-21T09:00:00Z",
            "last_message": {"id": "msg1", "metadata": {"src": OTHER, "content": "x" * 500}},
            "metadata": {"last_read": "z"}}], "has_more": False}

    # writes
    def post_checks(self, slug, content, labels, notify_members):
        return {"stop": "", "content": content, "labels": labels}

    def create_post(self, *a, **k):
        return {"id": "p9", "name": "my-new-post", "group_id": "g" * 32,
                "metadata": {"title": "New", "content": "y" * 3000, "labels": "lab1"},
                "user": {"metadata": PROFILE}}

    def group_id_for(self, slug, for_write=False):
        return "g" * 32

    def follow_post(self, post_id, follow=True):
        return {"ok": True}

    def my_id(self):
        return ME


def _with(c, fn):
    real = m._get_client
    m._get_client = lambda: c
    try:
        return fn()
    finally:
        m._get_client = real


def test_post_rows_drop_scaffolding_and_cut_long_bodies():
    c = _Client([_tree(1, comments=3), _tree(2, body="z" * 1500)])
    rows = _with(c, lambda: m.list_posts(SLUG))
    for row in rows:
        for gone in ("group_id", "root_id", "is_toplevel", "poll", "files", "video_ids",
                     "post_type", "has_new_comments", "attachments"):
            assert gone not in row, (gone, row)
        assert row["category"] == "General" and row["title"].startswith("Post"), row
    assert "truncated" not in rows[0]
    assert rows[1]["truncated"] is True and len(rows[1]["content"]) == m._CONTENT_CAP
    hits = _with(c, lambda: m.search_community(SLUG, "x"))["results"]
    assert hits == rows, "search hits look like list rows"


def test_unanswered_keeps_posts_without_a_comment():
    c = _Client([_tree(1, comments=3), _tree(2), _tree(3, comments=1), _tree(4)])
    rows = _with(c, lambda: m.list_posts(SLUG, unanswered=True))
    assert [r["skool_id"] for r in rows] == ["p2", "p4"], rows
    # All read ones answered, older ones exist: never a bare empty list.
    c = _Client([_tree(1, comments=3), _tree(2, comments=1)])
    rows = _with(c, lambda: m.list_posts(SLUG, unanswered=True, limit=2))
    assert len(rows) == 1 and rows[0]["posts_read"] == 2 and rows[0]["next_offset"] == 2, rows


def test_chat_channels_are_compact():
    out = _with(_Client(), lambda: m.list_chat_channels())
    ch = out["channels"][0]
    assert ch["id"] == "ch1" and ch["with"] == {"user_id": OTHER, "handle": "anna",
                                                 "name": "Anna Berg"}, ch
    assert ch["unread_for_me"] is True and ch["read_receipt"]["last_message_from"] == "them"
    assert len(ch["last_message"]["text"]) == m._DM_PREVIEW + 1  # with the ellipsis
    text = json.dumps(out)
    assert "secret" not in text and "bio" not in text and "pictureProfile" not in text, text
    assert out["has_more"] is False


def test_a_confirmed_post_answers_short_and_keeps_what_bridges_read():
    out = _with(_Client(), lambda: m.create_post(SLUG, "New", "Body", labels="lab1", confirm=True))
    post = out["post"]
    assert post == {"id": "p9", "name": "my-new-post", "metadata": {"title": "New"},
                    "url": "https://www.skool.com/cats/my-new-post"}, post
    assert out["status"] == "posted"


def test_small_answers_stay_whole_and_big_ones_are_cut():
    assert m._brief({"ok": True}) == {"ok": True}
    big = {"id": "e1", "start_time": "2027-01-01T10:00:00Z", "group_id": "g",
           "metadata": {"title": "Call", "description": "d" * 500, "timezone": "Europe/Berlin"}}
    assert m._brief(big) == {"id": "e1", "start_time": "2027-01-01T10:00:00Z",
                             "metadata": {"title": "Call", "timezone": "Europe/Berlin"}}
    assert m._brief(["x" * 400]).startswith("(Skool's answer")
    assert "secret" not in json.dumps(m._brief({"id": "u", "affiliateCode": "secret",
                                                "pad": "p" * 400}))


def test_several_communities_in_one_about_call():
    from catknows.http import SkoolHTTPError

    class _About(_Client):
        def __init__(self, fail=(), turn_away=()):
            self.fail, self.turn_away, self.asked = fail, turn_away, []

        def community_about(self, slug):
            self.asked.append(slug)
            if slug in self.turn_away:
                raise SkoolHTTPError("HTTP 429", 429)
            if slug in self.fail:
                raise SkoolHTTPError("HTTP 404", 404)
            return {"pageProps": {"currentGroup": {"name": slug, "metadata": {
                "displayName": slug.title(), "totalMembers": 10}}}}

    one = _with(_About(), lambda: m.get_community_about("alpha"))
    assert one["slug"] == "alpha" and "communities" not in one, "one slug: the answer as before"
    out = _with(_About(fail={"beta"}), lambda: m.get_community_about("alpha, beta,gamma"))
    rows = out["communities"]
    assert [r["slug"] for r in rows] == ["alpha", "beta", "gamma"], rows
    assert "error" in rows[1] and rows[2]["total_members"] == 10, rows
    c = _About(turn_away={"beta"})
    out = _with(c, lambda: m.get_community_about("alpha,beta,gamma"))
    assert c.asked == ["alpha", "beta"] and "not_requested" in out["communities"][2], out
    try:
        m.get_community_about("a,b,c,d,e,f")
    except ValueError:
        pass
    else:
        raise AssertionError("more than 5 must be refused")


def test_an_event_answer_keeps_its_place():
    big = {"id": "e1", "start_time": "2027-01-01T10:00:00Z",
           "metadata": {"title": "Call", "description": "d" * 500,
                        "location": '{"location_type":4,"location_info":"https://zoom.us/j/1"}'}}
    assert "zoom.us" in m._brief(big)["metadata"]["location"]


def test_a_long_body_is_not_cut_inside_a_link_or_tag():
    tag = "[@Anna Berg](obj://user/" + "u" * 32 + ")"
    text = "a" * 990 + tag + " and more " * 50
    cut = m._cut(text, m._CONTENT_CAP)
    assert cut == "a" * 990, cut[-20:]
    text = "a" * 900 + "[x](https://e.com) " + "b" * 200
    assert m._cut(text, m._CONTENT_CAP) == text[:m._CONTENT_CAP], "a whole link before the cut stays"
    c = _Client([_tree(1, body=text.replace("[x](https://e.com)", "a" * 18)[:850] + tag * 10)])
    row = _with(c, lambda: m.list_posts(SLUG))[0]
    assert row["truncated"] and row["content"].count("[") == row["content"].count(")"), row["content"][-60:]


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok: compact post rows, chat channels and write answers")


if __name__ == "__main__":
    main()
