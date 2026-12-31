"""Self-check: a classroom with more than 30 courses is read whole.

Skool's classroom page carries at most 30 courses; `&p=2` has the next 30
(docs/API.md §7.1). Until 2026-12-31 only the first page was read:
`get_classroom` said `num_courses: 30`, and no course from number 31 on could
be found by title or id.

- the walk: one request up to 29 courses, two at exactly 30, page after page
  with the pause of the member list, a fixed ceiling, an end at an empty or
  repeated page, a full stop when Skool blocks;
- the answer: a true `num_courses`, 100 courses per answer with `next_offset`,
  `incomplete` when the end was not reached;
- the search by title or id stops on the page that has the course.

Run: python test_classroom_paging.py    (no network, no pytest)
"""

import json
import re

import catknows.client as cl
import catknows.mcp_server as m
from catknows.client import SkoolClient
from catknows.http import SkoolHTTPError

S = "my-slug"
FIRST = f"/{S}/classroom.json?group={S}"


def _id(n):
    return f"{n:032x}"


def _course(n, desc="About it"):
    return {"id": _id(n), "name": f"short{n:04d}", "state": 1 if n % 10 == 0 else 2,
            "metadata": {"title": f"Course No {n:04d}", "desc": desc, "numModules": 3,
                         "hasAccess": 1, "privacy": 0}}


class _Http:
    """Skool's classroom: 30 tiles per page. `beyond` = what a later page answers."""

    def __init__(self, count, beyond=None, fail=None, desc="About it"):
        self.courses = [_course(n, desc) for n in range(1, count + 1)]
        self.beyond, self.fail, self.urls = beyond, fail or {}, []

    def get_next(self, q, slug=""):
        self.urls.append(q)
        if "/classroom/" in q:
            return {"pageProps": {"course": {"course": {"id": "tree"}, "children": []}}}
        page = int((re.search(r"&p=(\d+)$", q) or [0, 1])[1])
        if page in self.fail:
            raise SkoolHTTPError(f"HTTP {self.fail[page]}", self.fail[page])
        rows = self.courses[(page - 1) * 30:page * 30]
        if self.beyond and page > 1:
            rows = self.beyond(page, self.courses)
        return {"pageProps": {"allCourses": rows, "page": page}}

    def get_api2(self, path):
        raise SkoolHTTPError("HTTP 401 action not permitted", 401, "not_permitted")


def _client(*a, **kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _Http(*a, **kw)
    return c


def _pages(n):
    return [FIRST] + [f"{FIRST}&p={p}" for p in range(2, n + 1)]


def _with(client, tool, *a, **kw):
    real = m._get_client
    m._get_client = lambda: client
    try:
        return getattr(tool, "fn", tool)(*a, **kw)
    finally:
        m._get_client = real


def _sleeps(call):
    slept, real = [], cl.time.sleep
    cl.time.sleep = slept.append
    try:
        return call(), slept
    finally:
        cl.time.sleep = real


def test_more_than_thirty():
    c = _client(72)
    out, slept = _sleeps(lambda: _with(c, m.get_classroom, S))
    assert out["num_courses"] == 72 and set(out) == {"num_courses", "courses"}, out.keys()
    assert [x["id"] for x in out["courses"]] == [_id(n) for n in range(1, 73)]
    assert sum(x["is_draft"] for x in out["courses"]) == 7 and out["courses"][71]["has_access"]
    assert c.http.urls == _pages(3), c.http.urls
    assert slept == [cl._INTER_PAGE_DELAY_S] * 2, slept


def test_thirty_or_fewer():
    for count, requests in ((0, 1), (1, 1), (29, 1), (30, 2), (31, 2), (60, 3)):
        c = _client(count)
        out, _ = _sleeps(lambda c=c: _with(c, m.get_classroom, S))
        assert out["num_courses"] == len(out["courses"]) == count, (count, out["num_courses"])
        assert "incomplete" not in out, count
        assert c.http.urls == _pages(requests), (count, c.http.urls)


def test_a_repeated_page_ends_the_walk_and_is_said():
    c = _client(72, beyond=lambda page, all_: all_[:30])
    out, _ = _sleeps(lambda: _with(c, m.get_classroom, S))
    assert c.http.urls == _pages(2), c.http.urls
    assert out["num_courses"] == len(out["courses"]) == 30
    assert out["incomplete"] is True and "at least 30" in out["note"], out


def test_a_later_page_skool_does_not_know_keeps_the_first():
    """What Skool answers past the last page is not measured: 30 courses must still come."""
    for kw in ({"fail": {2: 404}}, {"beyond": lambda page, all_: None}):
        c = _client(30, **kw)
        out, _ = _sleeps(lambda c=c: _with(c, m.get_classroom, S))
        assert out["num_courses"] == 30 and out["incomplete"] is True, out
        assert c.http.urls == _pages(2), c.http.urls


def test_a_block_stops_at_once():
    for status in (401, 403, 429, 307, 500):
        c = _client(106, fail={3: status})
        for call in (lambda c=c: _with(c, m.get_classroom, S),
                     lambda c=c: _with(c, m.get_course_tree, "Course No 0099", community_slug=S),
                     lambda c=c: c.course_tree(_id(99), S)):
            c.http.urls.clear()
            try:
                _sleeps(call)
            except SkoolHTTPError as e:
                assert e.status == status, e
            else:
                raise AssertionError(f"{status} on page 3 must end the call")
            assert c.http.urls == _pages(3), (status, c.http.urls)
    try:
        _client(30, fail={1: 404}).classroom(S)
    except SkoolHTTPError as e:
        assert e.status == 404
    else:
        raise AssertionError("a 404 on the first page is an error, not an empty classroom")


def test_the_ceiling():
    top = cl._MAX_COURSE_PAGES
    c = _client(top * 30 + 5)
    out, _ = _sleeps(lambda: _with(c, m.get_classroom, S, offset=top * 30 - 10))
    assert c.http.urls == _pages(top), len(c.http.urls)
    assert out["num_courses"] == top * 30 and len(out["courses"]) == 10
    assert out["incomplete"] is True and f"at least {top * 30}" in out["note"], out["note"]
    assert "next_offset" not in out, "there is no next batch to point at"


def test_one_answer_stays_bounded_and_names_the_rest():
    c = _client(106, desc="x" * 900)
    first, _ = _sleeps(lambda: _with(c, m.get_classroom, S))
    assert first["num_courses"] == 106 and len(first["courses"]) == 100
    assert first["next_offset"] == 100 and "offset=100" in first["note"], first["note"]
    assert "incomplete" not in first
    assert len(json.dumps(first)) < m._READ_CHARS, len(json.dumps(first))
    rest, _ = _sleeps(lambda: _with(c, m.get_classroom, S, offset=first["next_offset"]))
    assert rest["num_courses"] == 106 and "next_offset" not in rest
    ids = [x["id"] for x in first["courses"] + rest["courses"]]
    assert ids == [_id(n) for n in range(1, 107)]


def test_a_course_on_page_three_is_found_and_the_walk_stops_there():
    for name in ("course no 0072", "SHORT0072"):
        c = _client(106)
        c.course_tree = lambda cid, slug="": {"course": {"id": cid, "metadata": {"title": "T"}}}
        out, _ = _sleeps(lambda: _with(c, m.get_course_tree, name, community_slug=S))
        assert out["id"] == _id(72) and "matched_course" not in out, out
        assert c.http.urls == _pages(3), (name, c.http.urls)
    # A part of a title could still be the exact title of a later course.
    c = _client(106)
    c.course_tree = lambda cid, slug="": {"course": {"id": cid, "metadata": {"title": "T"}}}
    out, _ = _sleeps(lambda: _with(c, m.get_course_tree, "0072", community_slug=S))
    assert out["id"] == _id(72) and out["matched_course"] == "Course No 0072"
    assert c.http.urls == _pages(4), c.http.urls
    # By id: api2 says "not permitted", the classroom page has it.
    c = _client(106)
    tree, _ = _sleeps(lambda: c.course_tree(_id(72), S))
    assert tree["course"]["id"] == "tree"
    assert c.http.urls == _pages(3) + [f"/{S}/classroom/short0072.json?group={S}"], c.http.urls


def test_transcripts_find_the_course_name_on_page_three():
    c, asked = _client(106), []
    c.course_tree = lambda cid, slug="": {
        "course": {"id": cid, "metadata": {"title": "T"}},  # no name at the root
        "children": [{"course": {"id": "p1", "unit_type": "module",
                                 "metadata": {"title": "L", "video_id": "v"}}}]}
    c.lesson_transcript = lambda slug, name, page: asked.append(name) or {
        "has_transcript": True, "transcript": "spoken"}
    out, _ = _sleeps(lambda: _with(c, m.get_course_tree, _id(72), community_slug=S, pages="all"))
    assert asked == ["short0072"] and out["pages"][0]["transcript"] == "spoken", out
    assert c.http.urls == _pages(3), c.http.urls


def test_not_found_says_when_not_every_course_was_read():
    for kw, partly in (({}, False), ({"beyond": lambda page, all_: all_[:30]}, True)):
        c = _client(72, **kw)
        try:
            _sleeps(lambda c=c: _with(c, m.get_course_tree, "nothing like it", community_slug=S))
        except ValueError as e:
            assert ("not every course was read" in str(e)) is partly, e
        else:
            raise AssertionError("an unknown title must be refused")


if __name__ == "__main__":
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001 - report every case
                failed += 1
                print("FAIL", name, type(e).__name__, str(e)[:160])
    raise SystemExit(f"{failed} failed" if failed else 0)
