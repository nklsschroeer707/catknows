"""Self-check: a course can be read cheaply, text and lesson videos included.

- `normalize.tiptap_text` turns a `[v2]` page body into compact plain text
  (paragraphs, headings, lists, quotes, links, image markers) and leaves
  anything else alone.
- `get_course_tree(pages=...)` returns pages in display order as plain text,
  numbered, with their folder; a slice by range or folder id; `next` when one
  answer is full (characters or videos); the default structure form keeps the
  `[v2]` bodies that update_course_item takes back.
- Uploaded lesson videos get their transcript through the classroom page
  (`SkoolClient.lesson_transcript`, `pageProps.video` -> Mux); a transcript
  the creator typed in is used without any request; external embeds stay
  marked, not read.

Run: python test_course_reading.py    (no network, no pytest)
"""

import json

import catknows.mcp_server as m
from catknows import normalize
from catknows.client import SkoolClient
from catknows.http import SkoolHTTPError, SkoolSecurityChallenge


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _t(text, *marks):
    node = {"type": "text", "text": text}
    if marks:
        node["marks"] = list(marks)
    return node


def _p(*inline):
    return {"type": "paragraph", "content": list(inline)}


# A lesson the way Skool's editor stores it: the node types of docs/API.md §7.3
# and the classroom editor (heading, marks, lists, quote, code, rule, image).
LESSON = "[v2]" + json.dumps([
    {"type": "heading", "attrs": {"level": 2}, "content": [_t("Pre-launch")]},
    _p(_t("The pre-launch is when your "), _t("waitlist", {"type": "bold"}),
       _t(" turns into paying members.")),
    _p(),
    _p(_t("What matters most in this video")),
    {"type": "bulletList", "content": [
        {"type": "listItem", "content": [_p(_t("Waitlist first, community second."))]},
        {"type": "listItem", "content": [_p(
            _t("Send the "), _t("launch message", {"type": "link", "attrs": {
                "href": "https://example.com/launch", "target": "_blank", "rel": "noopener"}}),
            _t(" to everyone on it."))]},
    ]},
    {"type": "orderedList", "attrs": {"start": 1}, "content": [
        {"type": "listItem", "content": [_p(_t("Open the doors"))]},
        {"type": "listItem", "content": [_p(_t("Thank the founders")),
                                         {"type": "bulletList", "content": [
                                             {"type": "listItem", "content": [_p(_t("by name"))]}]}]},
    ]},
    {"type": "blockquote", "content": [_p(_t("Start when enough people say yes."))]},
    {"type": "horizontalRule"},
    {"type": "codeBlock", "content": [_t("price = 9\nseats = 50")]},
    _p(_t("Line one"), {"type": "hardBreak"}, _t("line two")),
    {"type": "image", "attrs": {"src": "https://assets.skool.com/f/x.png", "alt": None}},
], separators=(",", ":"), ensure_ascii=False)

LESSON_TEXT = """Pre-launch
The pre-launch is when your waitlist turns into paying members.
What matters most in this video
- Waitlist first, community second.
- Send the [launch message](https://example.com/launch) to everyone on it.
1. Open the doors
2. Thank the founders
   - by name
> Start when enough people say yes.
---
price = 9
seats = 50
Line one
line two
[image: https://assets.skool.com/f/x.png]"""


def test_tiptap_text():
    assert normalize.tiptap_text(LESSON) == LESSON_TEXT, normalize.tiptap_text(LESSON)
    assert len(LESSON_TEXT) * 2 < len(LESSON), "plain text must cost far less than the JSON"
    assert normalize.tiptap_text("A plain course description") == "A plain course description"
    assert normalize.tiptap_text("[v2]not json") == "[v2]not json", "unparsable stays readable"
    assert normalize.tiptap_text("[v2][]") == ""
    assert normalize.tiptap_text('[v2][{"type":"paragraph"}]') == ""
    assert normalize.tiptap_text(None) == ""
    doc = '[v2]{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"hi"}]}]}'
    assert normalize.tiptap_text(doc) == "hi"
    embed = '[v2][{"type":"youtube","attrs":{"src":"https://youtu.be/x"}},{"type":"mystery"}]'
    assert normalize.tiptap_text(embed) == "[youtube: https://youtu.be/x]"
    inline = "[v2]" + json.dumps([
        _p(_t("Ask "), {"type": "mention", "attrs": {"id": "u1", "label": "Anna Berg"}},
           _t(" "), {"type": "emoji", "attrs": {"name": "wave", "emoji": "\U0001f44b"}}),
        _p({"type": "emoji", "attrs": {"name": "fire"}}),
        _t("loose "), _t("text"), {"type": "hardBreak"}, _t("next line"),
        {"type": "horizontalRule"}, _t("after"),
    ])
    assert normalize.tiptap_text(inline) == (
        "Ask @Anna Berg \U0001f44b\n:fire:\nloose text\nnext line\n---\nafter"), \
        normalize.tiptap_text(inline)


# ---- reading form -----------------------------------------------------------

def _unit(uid, kind, title, state=2, **md):
    return {"course": {"id": uid, "unit_type": kind, "state": state,
                       "metadata": {"title": title, **md}}}


def _tree():
    pages_a = [
        {**_unit("p1", "module", "Welcome", desc=LESSON)},
        {**_unit("p2", "module", "Pre launch", desc="[v2][]", video_id="v2id")},
    ]
    pages_b = [
        {**_unit("p3", "module", "Interview", desc="[v2][]", video_link="https://youtu.be/abc")},
        {**_unit("p4", "module", "Typed", desc="[v2][]", video_id="v4id",
                 transcript="  Words the creator typed.  ")},
        {**_unit("p5", "module", "Locked", desc=LESSON, has_access=0)},
    ]
    return {"course": {"id": "c" * 32, "name": "the-course", "unit_type": "course",
                       "metadata": {"title": "The Course"}},
            "children": [
                {**_unit("a" * 32, "set", "Start"), "children": pages_a},
                {**_unit("b" * 32, "set", "Deep"), "children": pages_b},
                _unit("p6", "module", "Draft page", state=1, desc="[v2][]"),
            ]}


class _Client:
    def __init__(self, video_error=None):
        self.video_error, self.asked = video_error, []

    def course_tree(self, course_id, slug=""):
        return _tree()

    def classroom(self, slug, *, until=None):
        raise AssertionError("the tree root names the course; no classroom read")

    def lesson_transcript(self, slug, course_name, module_id):
        self.asked.append((slug, course_name, module_id))
        if self.video_error:
            raise self.video_error
        return {"has_transcript": True, "transcript": f"spoken in {module_id}"}


def _read(client, **kw):
    real = m._get_client
    m._get_client = lambda: client
    try:
        return _fn(m.get_course_tree)("c" * 32, **kw)
    finally:
        m._get_client = real


def test_reading_form():
    c = _Client()
    out = _read(c, community_slug="s", pages="all")
    assert out["course"] == "The Course" and out["pages_total"] == 6 and "next" not in out, out
    rows = {r["n"]: r for r in out["pages"]}
    assert [r["n"] for r in out["pages"]] == [1, 2, 3, 4, 5, 6]
    assert rows[1] == {"n": 1, "id": "p1", "title": "Welcome", "folder": "Start",
                       "text": LESSON_TEXT}, rows[1]
    assert rows[2]["video"] == "skool" and rows[2]["transcript"] == "spoken in p2", rows[2]
    assert rows[3]["video"] == "https://youtu.be/abc" and "transcript" not in rows[3], rows[3]
    assert rows[4]["transcript"] == "Words the creator typed.", rows[4]
    assert rows[5] == {"n": 5, "id": "p5", "title": "Locked", "folder": "Deep", "locked": True}, rows[5]
    assert rows[6]["draft"] is True and "folder" not in rows[6], rows[6]
    assert c.asked == [("s", "the-course", "p2")], "one Skool page read per uploaded video, typed ones none"


def test_slices():
    c = _Client()
    out = _read(c, community_slug="s", pages="3-4")
    assert [r["n"] for r in out["pages"]] == [3, 4] and "next" not in out, out
    out = _read(c, community_slug="s", pages="b" * 32)
    assert [r["n"] for r in out["pages"]] == [3, 4, 5], out
    assert [r["n"] for r in _read(c, community_slug="s", pages="5-")["pages"]] == [5, 6]
    assert [r["n"] for r in _read(c, community_slug="s", pages="2")["pages"]] == [2]
    assert [r["n"] for r in _read(c, community_slug="s", pages="4-99")["pages"]] == [4, 5, 6]
    for bad in ("0", "x", "9", "d" * 32, "1-2-3", "5-3"):
        try:
            _read(c, community_slug="s", pages=bad)
        except ValueError:
            continue
        raise AssertionError(f"pages={bad!r} must be refused")


def test_one_answer_stays_bounded():
    c = _Client()
    real = m._READ_CHARS
    m._READ_CHARS = len(LESSON_TEXT) + 5
    try:
        out = _read(c, community_slug="s", pages="all")
    finally:
        m._READ_CHARS = real
    assert [r["n"] for r in out["pages"]] == [1] and out["next"] == "2-6", out
    m._READ_CHARS = 10
    try:
        out = _read(c, community_slug="s", pages="1")
    finally:
        m._READ_CHARS = real
    assert [r["n"] for r in out["pages"]] == [1], "the first page always comes, however long"

    real_v = m._READ_VIDEOS
    m._READ_VIDEOS = 0
    try:
        out = _read(_Client(), community_slug="s", pages="1-6")
        alone = _read(_Client(), community_slug="s", pages="2-6")
    finally:
        m._READ_VIDEOS = real_v
    assert [r["n"] for r in out["pages"]] == [1] and out["next"] == "2-6", \
        "a video beyond the cap waits for the next call"
    assert [r["n"] for r in alone["pages"]] == [2, 3, 4, 5, 6], \
        "the first page still comes; a typed transcript or a link costs no request"

    # Full before a video page: its transcript is not fetched only to be dropped.
    def _long(**md):
        return _unit("p", "module", "T", desc="[v2]" + json.dumps([_p(_t("x" * 50))]), **md)

    tree = {"course": {"id": "c" * 32, "name": "n", "unit_type": "course", "metadata": {}},
            "children": [_long(), {**_long(video_id="v")}]}
    c = _Client()
    c.course_tree = lambda course_id, slug="": tree
    m._READ_CHARS = 60
    try:
        out = _read(c, community_slug="s", pages="all")
    finally:
        m._READ_CHARS = real
    assert [r["n"] for r in out["pages"]] == [1] and out["next"] == "2-2", out
    assert c.asked == [], "no transcript fetched for a page that does not fit"


def test_transcript_needs_slug_and_survives_errors():
    c = _Client()
    out = _read(c, pages="2")
    assert out["pages"][0]["transcript_missing"].startswith("pass community_slug"), out
    assert c.asked == []
    out = _read(_Client(SkoolHTTPError("boom", status=500)), community_slug="s", pages="2")
    assert out["pages"][0]["transcript_missing"] == "error: SkoolHTTPError", out
    # Mux, not Skool: an expired playback key (403) marks the page, the read goes on.
    mux = _client({"selectedModule": "p2", "video": {"id": "v", "playbackId": "pb",
                                                      "playbackToken": "tok"}})
    mux.http.mux_error = SkoolHTTPError("HTTP 403 from Mux", status=403)
    rec = mux.lesson_transcript("s", "the-course", "p2")
    assert rec["has_transcript"] is False and rec["video_error"] == "HTTP 403", rec
    c = _Client()
    c.lesson_transcript = lambda slug, name, mid: rec
    out = _read(c, community_slug="s", pages="1-3")
    assert [r["n"] for r in out["pages"]] == [1, 2, 3], out
    assert out["pages"][1]["transcript_missing"] == "video host error (HTTP 403)", out
    for stop in (SkoolHTTPError("slow down", status=429),
                 SkoolSecurityChallenge("AUTH-SEC-501", "GET", "/x")):
        try:
            _read(_Client(stop), community_slug="s", pages="2")
        except SkoolHTTPError:
            continue
        raise AssertionError(f"{stop!r} must stop the read, not become a note")


def test_structure_form_unchanged():
    out = _read(_Client(), community_slug="s")
    page = out["children"][0]["children"][0]
    assert page["content"] == LESSON, "editing reads [v2] here and sends it back"
    assert out["children"][1]["children"][0]["video_link"] == "https://youtu.be/abc"


def test_a_course_can_be_named_by_its_title():
    class _Named(_Client):
        def __init__(self):
            super().__init__()
            self.trees = []

        def classroom(self, slug, *, until=None):
            return {"pageProps": {"allCourses": [
                {"id": "c" * 32, "name": "the-course", "metadata": {"title": "The Course"}},
                {"id": "d" * 32, "name": "other", "metadata": {"title": "Another Course"}}]}}

        def course_tree(self, course_id, slug=""):
            self.trees.append(course_id)
            return _tree()

    for name in ("the course", "The Course", "the-course", "the c"):
        c = _Named()
        real = m._get_client
        m._get_client = lambda: c
        try:
            out = _fn(m.get_course_tree)(name, community_slug="s", pages="1")
        finally:
            m._get_client = real
        assert c.trees == ["c" * 32] and out["course"] == "The Course", (name, c.trees)
        partial = name == "the c"
        assert out.get("matched_course") == ("The Course" if partial else None), out.get("matched_course")
    c = _Named()
    real = m._get_client
    m._get_client = lambda: c
    try:
        _fn(m.get_course_tree)("C" * 32)
    finally:
        m._get_client = real
    assert c.trees == ["c" * 32], "an id in capitals is an id, not a title"
    for bad, slug in (("course", "s"), ("nothing like it", "s"), ("The Course", "")):
        c = _Named()
        real = m._get_client
        m._get_client = lambda: c
        try:
            _fn(m.get_course_tree)(bad, community_slug=slug)
        except ValueError as e:
            assert c.trees == [], "nothing is read for an unclear name"
            assert slug == "" or "The Course" in str(e), e
            continue
        finally:
            m._get_client = real
        raise AssertionError(f"{bad!r} must be refused")


# ---- the client's lesson route ------------------------------------------------

class _Http:
    def __init__(self, page):
        self.page, self.urls = page, []

    def get_next(self, path, slug=""):
        self.urls.append(path)
        return {"pageProps": self.page}

    mux_error = None

    def get_mux(self, url):
        self.urls.append(url)
        if self.mux_error:
            raise self.mux_error
        if url.startswith("https://stream.mux.com/"):
            return '#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,NAME="English CC",URI="https://m/subs.m3u8"\n'
        if url == "https://m/subs.m3u8":
            return "#EXTM3U\nhttps://m/seg0.vtt\n"
        return "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nHello there\n"


def _client(page):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _Http(page)
    return c


def test_lesson_transcript_route():
    video = {"id": "v", "playbackId": "pb", "playbackToken": "tok", "duration": 2000}
    c = _client({"selectedModule": "p2", "video": video, "course": {}})
    rec = c.lesson_transcript("my-slug", "the course", "p2")
    assert rec["has_transcript"] and rec["transcript"] == "Hello there", rec
    first = c.http.urls[0]
    assert first == "/my-slug/classroom/the%20course.json?group=my-slug&md=p2", first
    assert c.http.urls[1] == "https://stream.mux.com/pb.m3u8?token=tok"

    assert _client({"selectedModule": "other", "video": video}).lesson_transcript("s", "n", "p2") is None
    assert _client({"selectedModule": "p2"}).lesson_transcript("s", "n", "p2") is None


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    before, after = len(LESSON), len(LESSON_TEXT)
    print(f"ok: course reading (fixture lesson {before} -> {after} characters)")


if __name__ == "__main__":
    main()
