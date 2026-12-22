"""Self-check: editing a page's text keeps its video, transcript and attachments.

Skool may drop a page field the PUT leaves out (docs/API.md §7.4). So on
confirm `update_course_item` reads the page's course tree fresh and repeats
what the page has (title, body, uploaded video, outside video link, typed
transcript, attachments) unless the caller sets it. The course comes from an
earlier tree read; a page no tree read has shown is refused before anything
is sent. The draft stays off Skool.

Run: python test_page_edit_keeps_media.py    (no network, no pytest)
"""

import json
import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402
from catknows.client import SkoolClient  # noqa: E402

COURSE = "c" * 32
PAGE_MD = {"title": "Pre launch", "desc": '[v2][{"type":"paragraph"}]',
           "video_id": "v" * 32, "video_len_ms": 179560, "transcript": "typed words",
           "resources": '[{"title":"Sheet","link":"https://example.com"}]'}


def _tree():
    return {"course": {"id": COURSE, "unit_type": "course", "metadata": {"title": "C", "privacy": 2}},
            "children": [
                {"course": {"id": "f1", "unit_type": "set", "metadata": {"title": "Folder"}},
                 "children": [{"course": {"id": "p1", "unit_type": "module",
                                          "metadata": dict(PAGE_MD)}}]},
                {"course": {"id": "p2", "unit_type": "module",
                            "metadata": {"title": "Link page", "desc": "[v2][]",
                                         "video_link": "https://youtu.be/x", "transcript": None}}},
            ]}


class _Http:
    def __init__(self):
        self.calls, self.puts, self.uncached = [], [], []

    def get_api2(self, path):
        self.calls.append(("GET", path))
        if path == f"/courses/{COURSE}":
            return _tree()
        raise AssertionError(f"unexpected read {path}")

    def put_api2(self, path, fields):
        self.calls.append(("PUT", path))
        self.puts.append(fields)
        return fields

    def uncache(self, path):
        self.uncached.append(path)
        return 1


def _client():
    c = SkoolClient.__new__(SkoolClient)
    c.http = _Http()
    c.course_tree(COURSE)  # what get_course_tree does before an edit
    c.http.calls.clear()
    return c


def test_text_edit_keeps_the_video():
    c = _client()
    c.update_course_item("p1", {"desc": "New text"})
    sent = c.http.puts[0]
    assert sent["video_id"] == PAGE_MD["video_id"], sent
    assert sent["transcript"] == "typed words" and sent["resources"] == json.loads(PAGE_MD["resources"]), sent
    assert sent["title"] == "Pre launch", "a body-only edit keeps the title"
    assert sent["desc"].startswith("[v2]") and "New text" in sent["desc"], sent
    assert "video_len_ms" not in sent, "server-filled fields are not sent back"
    assert c.http.calls == [("GET", f"/courses/{COURSE}"), ("PUT", "/courses/p1")], \
        "one fresh tree read instead of the old probe, then the PUT"
    assert c.http.uncached == [f"/courses/{COURSE}"], "the read must see Skool now, not the cache"


def test_explicit_fields_win_and_links_are_kept():
    c = _client()
    c.update_course_item("p1", {"title": "Renamed", "desc": "[v2][]", "transcript": "new words"})
    sent = c.http.puts[0]
    assert sent["title"] == "Renamed" and sent["desc"] == "[v2][]" and sent["transcript"] == "new words", sent
    assert sent["video_id"] == PAGE_MD["video_id"], sent
    c = _client()
    c.update_course_item("p2", {"title": "T"})
    sent = c.http.puts[0]
    assert sent["video_link"] == "https://youtu.be/x" and "transcript" not in sent, sent


def test_attachments_go_out_as_a_list_never_as_a_string():
    # Measured live 2026-12-22: the PUT refuses resources as the string "[]"
    # (400 invalid request body) and takes a list; a GET gives a string.
    c = _client()
    c.update_course_item("p1", {"desc": "New"})
    assert c.http.puts[0]["resources"] == [{"title": "Sheet", "link": "https://example.com"}], \
        c.http.puts[0]
    # A page whose list is empty ("[]", what create_course_item sets): left out,
    # Skool keeps it.
    c = _client()
    tree = _tree()
    tree["children"][1]["course"]["metadata"]["resources"] = "[]"
    c.http.get_api2 = lambda path: (c.http.calls.append(("GET", path)), tree)[1]
    c.update_course_item("p2", {"desc": "New"})
    assert "resources" not in c.http.puts[0], c.http.puts[0]
    # From the caller: a string becomes a list, an empty one keeps the page's own.
    c = _client()
    c.update_course_item("p1", {"desc": "New", "resources": '[{"title":"B","link":"https://b.example"}]'})
    assert c.http.puts[0]["resources"] == [{"title": "B", "link": "https://b.example"}]
    c = _client()
    c.update_course_item("p1", {"desc": "New", "resources": " [] "})
    assert c.http.puts[0]["resources"] == [{"title": "Sheet", "link": "https://example.com"}]
    for put in c.http.puts:
        assert not isinstance(put.get("resources"), str), put
    assert set(c.http.puts[0]) <= set(SkoolClient._PAGE_KEEP), "only the one list is carried"


def test_folder_rename_and_course_unchanged():
    c = _client()
    c.update_course_item("f1", {"title": "New folder"})
    assert c.http.puts == [{"title": "New folder"}], c.http.puts
    c = _client()
    c.update_course_item(COURSE, {"title": "New course"})
    sent = c.http.puts[0]
    assert sent["title"] == "New course" and sent["privacy"] == 2, "courses keep the old path"


def test_unknown_page_is_refused_unsent():
    c = SkoolClient.__new__(SkoolClient)

    class _NoCourse(_Http):
        def get_api2(self, path):
            self.calls.append(("GET", path))
            from catknows.http import SkoolHTTPError
            raise SkoolHTTPError("HTTP 400", 400)

    c.http = _NoCourse()
    try:
        c.update_course_item("p9", {"desc": "x"})
    except ValueError as e:
        assert "get_course_tree" in str(e) and "Nothing was changed" in str(e), e
    else:
        raise AssertionError("a page without a known course must not be sent")
    assert c.http.puts == [], c.http.puts


def test_draft_stays_off_skool():
    def no_client():
        raise AssertionError("a draft must not reach Skool")

    tool = m.update_course_item
    fn = tool.fn if hasattr(tool, "fn") else tool
    real = m._get_client
    m._get_client = no_client
    try:
        d = fn("p1", content="New text")
    finally:
        m._get_client = real
    assert d["status"].startswith("DRAFT"), d
    kept = d["would_update"]["kept_on_confirm"]
    for field in ("video", "transcript", "attachments"):
        assert field in kept, f"the draft must say the page keeps its {field}: {kept}"


def test_a_new_page_can_be_edited_at_once():
    c = _client()

    class _Post(_Http):
        def post_api2(self, path, body):
            self.calls.append(("POST", path))
            return {"id": "p7", "unit_type": body["unit_type"], "metadata": body["metadata"]}

    c.http.__class__ = _Post
    c.create_course_item(COURSE, "New page", content="hi")
    assert c._units()["p7"] == (COURSE, "module"), "a page made here needs no tree read to be edited"


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok: a page edit keeps video, transcript and attachments; unknown pages are refused")


if __name__ == "__main__":
    main()
