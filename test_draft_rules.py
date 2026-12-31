"""Self-check: the write tools apply the text rules in the draft and on confirm.

- A draft that needs no lookup (post, top-level comment, DM) calls Skool not
  at all: on a hosted server every call that reaches Skool counts against the
  user's monthly requests, and a draft is shown many times.
- Bare addresses are linked in the draft, and the confirmed text is the same.
- A post without a category is refused at the draft, before anything else.
- The confirm checks (``post_checks`` / ``comment_checks``) can stop a write:
  then nothing is written and the result says why.
- Plain @names are listed in the draft and the result reports who was tagged.

Run: python test_draft_rules.py    (no network, no pytest)
"""

import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


_NoSkool = None  # _with(None, ...): even asking for the client fails the test


class _Fake:
    def __init__(self, stop=""):
        self.stop, self.sent = stop, []

    def post_checks(self, slug, content, *, labels="", notify_members=False):
        if self.stop:
            return {"stop": self.stop, "why": "w", "email_allowed_again_at": "2026-12-25T21:03+00:00"}
        return {"stop": "", "content": content.replace("@Bea", "[@Bea Berg](obj://user/u1)"),
                "labels": "c" * 32 if labels == "General" else labels,
                "tagged": ["Bea Berg"] if "@Bea" in content else [], "not_tagged": []}

    def comment_checks(self, slug, post_id, content, parent=""):
        if self.stop:
            return {"stop": self.stop, "why": "w",
                    "your_reply": {"comment_id": "mine", "content": "earlier"}}
        return {"stop": "", "content": content, "tagged": [],
                "not_tagged": [{"name": "Zed", "why": "no member"}]}

    def resolve_mentions(self, slug, text):
        return {"content": text, "tagged": [], "not_tagged": []}

    def reply_target(self, slug, post_id, parent):
        return {"parent_id": parent, "flattened": False, "mention": ""}

    def group_id_for(self, slug, for_write=False):
        return "g1"

    def post_by_id(self, pid, *, fresh=False):
        self.fresh = fresh
        return {"metadata": {"content": "old"}}

    def create_poll(self, slug, options):
        raise AssertionError("no poll here")

    def create_post(self, slug, title, content, **kw):
        self.sent.append(("post", content, kw))
        return {"id": "p"}

    def create_comment(self, slug, post_id, content, **kw):
        self.sent.append(("comment", content, kw))
        return {"id": "c"}

    def update_post(self, pid, **kw):
        self.sent.append(("edit", kw))
        return {"id": pid}

    def send_dm(self, channel, content, attachments=()):
        self.sent.append(("dm", content))
        return {"id": "d"}


def _with(client, call):
    def no_client():
        raise AssertionError("a draft must not reach Skool (_get_client was called)")

    real = m._get_client
    m._get_client = (lambda: client) if client is not None else no_client
    try:
        return call()
    finally:
        m._get_client = real


TEXT = "see https://example.com/x. and @Bea"
LINKED = "see [example.com/x](https://example.com/x). and @Bea"


def test_drafts_without_lookup_stay_off_skool():
    d = _with(_NoSkool, lambda: _fn(m.create_post)("s", "T", TEXT, labels="General"))
    assert d["status"].startswith("DRAFT"), d
    assert d["would_post"]["content"] == LINKED, d
    assert d["would_post"]["will_try_to_tag"] == ["@Bea"], d
    d = _with(_NoSkool, lambda: _fn(m.create_comment)("s", "p1", TEXT))
    assert d["would_comment"]["content"] == LINKED, d
    d = _with(_NoSkool, lambda: _fn(m.send_dm)("ch1", "www.example.com"))
    assert d["would_send"]["content"] == "[www.example.com](https://www.example.com)", d


def test_post_without_category_is_refused_in_the_draft():
    for call in (lambda: _fn(m.create_post)("s", "T", "B"),
                 lambda: _fn(m.create_post)("s", "T", "B", labels="  ", confirm=True)):
        out = _with(_NoSkool, call)
        assert out["status"].startswith("REFUSED") and "category" in out["status"], out
        assert "labels=" in out["next_step"], out


def test_confirm_sends_the_draft_text_and_reports_tags():
    c = _Fake()
    out = _with(c, lambda: _fn(m.create_post)("s", "T", TEXT, labels="General", confirm=True))
    kind, content, kw = c.sent[0]
    assert content == LINKED.replace("@Bea", "[@Bea Berg](obj://user/u1)"), content
    assert kw["labels"] == "c" * 32, kw
    assert out["status"] == "posted" and out["tagged"] == ["Bea Berg"], out
    c = _Fake()
    out = _with(c, lambda: _fn(m.create_comment)("s", "p1", TEXT, confirm=True))
    assert c.sent[0][1] == LINKED and out["not_tagged"][0]["name"] == "Zed", out
    c = _Fake()
    _with(c, lambda: _fn(m.send_dm)("ch1", TEXT, confirm=True))
    assert c.sent == [("dm", LINKED)], c.sent


def test_a_stopped_confirm_writes_nothing():
    c = _Fake(stop="email_cooldown")
    out = _with(c, lambda: _fn(m.create_post)("s", "T", "B", labels="General",
                                               notify_members=True, confirm=True))
    assert out["status"] == "email_cooldown" and out["email_allowed_again_at"], out
    assert c.sent == [], c.sent
    for stop in ("already_answered", "post_deleted", "comment_deleted"):
        c = _Fake(stop=stop)
        out = _with(c, lambda: _fn(m.create_comment)("s", "p1", "B", parent_comment_id="t1",
                                                      confirm=True))
        assert out["status"] == stop and c.sent == [], (out, c.sent)
    assert out["your_reply"]["content"] == "earlier", out


def test_reply_draft_says_the_author_gets_tagged():
    d = _with(_Fake(), lambda: _fn(m.create_comment)("s", "p1", "B", parent_comment_id="t1"))
    assert "also_tags" in d["would_comment"], d


def test_edits_link_in_draft_and_confirm():
    c = _Fake()
    d = _with(c, lambda: _fn(m.edit_comment)("s", "c1", content="https://a.io/"))
    assert d["would_edit"]["changes"]["content"]["to"] == "[a.io](https://a.io/)", d
    _with(c, lambda: _fn(m.edit_comment)("s", "c1", content="https://a.io/", confirm=True))
    assert c.sent == [("edit", {"content": "[a.io](https://a.io/)"})], c.sent


def test_edit_and_delete_drafts_show_the_current_text():
    """Read past the cache: the text may have changed by hand in the last ten minutes."""
    for call in (lambda: _fn(m.edit_post)("s", "p1", content="new"),
                 lambda: _fn(m.edit_comment)("s", "c1", content="new"),
                 lambda: _fn(m.delete_post)("s", "p1"),
                 lambda: _fn(m.delete_comment)("s", "c1")):
        c = _Fake()
        _with(c, call)
        assert c.fresh is True and not c.sent


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok: drafts link addresses without calling Skool, a post needs a category, "
          "confirm checks can stop a write")
