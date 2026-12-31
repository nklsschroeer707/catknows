"""Self-check: "how is my community doing" in one call, and one bad source sinks nothing.

`get_community_report` gathers what the community checkup needed seven or
eight tool calls for: About numbers, the dashboard (growth, activity),
newest and cancelling members, the discovery rank, the 30-day leaderboard
and the recent posts with the ones nobody answered yet.

- An owner gets every section, compact.
- Another account gets "not_available" for the owner sections after ONE
  refused request, not one per section.
- A source that fails marks its section; the rest still comes.
- When Skool turns the account away (429 and the like) nothing more is
  requested; the security question is raised, never swallowed.

Run: python test_community_report.py    (no network, no pytest)
"""

from datetime import datetime, timedelta, timezone

import catknows.mcp_server as m
from catknows.client import MemberList
from catknows.http import SkoolHTTPError, SkoolSecurityChallenge

NOW = datetime.now(timezone.utc)
GID = "g" * 32


def _tree(i, comments, likes, days_ago):
    created = (NOW - timedelta(days=days_ago)).isoformat()
    return {"post": {"id": f"p{i}", "name": f"post-{i}", "createdAt": created,
                     "user": {"name": f"author{i}"},
                     "metadata": {"title": f"Post {i}", "content": "x" * 50,
                                  "comments": comments, "upvotes": likes}}}


def _user(i, **member):
    return {"id": f"u{i}", "name": f"handle{i}", "firstName": "Ann", "lastName": f"{i}",
            "metadata": {}, "member": {"id": f"m{i}", "role": "member", **member}}


class _Client:
    def __init__(self, refuse=(), fail=(), turn_away=(), challenge=()):
        self.refuse, self.fail, self.turn_away = set(refuse), set(fail), set(turn_away)
        self.challenge, self.asked = set(challenge), []

    def _ask(self, name):
        self.asked.append(name)
        if name in self.challenge:
            raise SkoolSecurityChallenge("AUTH-SEC-501", "GET", "/x")
        if name in self.refuse:
            raise SkoolHTTPError("HTTP 401 on /x", 401, "not_permitted")  # by .reason, not by the text
        if name in self.turn_away:
            # The address can hold the words; they do not decide.
            raise SkoolHTTPError("HTTP 403 on /x?q=not permitted — blocked", 403, "blocked")
        if name in self.fail:
            raise SkoolHTTPError("HTTP 500 on /x", 500)

    def community_about(self, slug):
        self._ask("about")
        return {"pageProps": {"currentGroup": {"metadata": {
            "displayName": "Cats", "totalMembers": 120, "totalOnlineMembers": 3,
            "totalPosts": 400, "numCourses": 2}}}}

    def group_id_for(self, slug, for_write=False):
        return GID

    def growth_overview(self, gid):
        self._ask("growth")
        return {"num_visitors": 200, "num_signups": 10, "new_mrr": 0, "num_members": 120}

    def analytics_chart(self, gid, chart):
        self._ask(f"chart:{chart}")
        return [{"date": f"2026-{n:02d}-01", "new": n, "churned": 1, "total": 100 + n}
                for n in range(1, 7)]

    def admin_metrics(self, gid, range_="30d"):
        self._ask("activity")
        return {"total_members": [{"value": 110, "time": 1}, {"value": 120, "time": 2}],
                "active_members": [{"value": 30, "time": 1}, {"value": 41, "time": 2}],
                "latest_active_members": 41, "daily_activities": [{"x": 1}] * 365}

    def members(self, slug, limit=None, sort="last_active", lifecycle=""):
        self._ask(f"members:{lifecycle or sort}")
        if lifecycle == "cancelling":
            out = MemberList([_user(9, billingCanceled=True)])
        else:
            out = MemberList([_user(i, approvedAt="2026-12-20T10:00:00Z") for i in range(5)])
        out.is_staff = True
        return out

    def discovery_rank(self, gid):
        self._ask("rank")
        return {"rank": 2830, "category": {"name": "Tech"}, "category_rank": 41,
                "is_showing": True, "language_code": "en"}

    def leaderboards(self, slug):
        self._ask("leaderboard")
        users = [{"rank": r, "points": 100 - r, "user": {"name": f"h{r}", "firstName": "A",
                                                          "lastName": str(r), "metadata": {}}}
                 for r in range(1, 11)]
        return {"past30Days": {"users": users}, "self30Days": {}, "self": {"metadata": {}}}

    def posts(self, slug, limit=None, sort="activity"):
        self._ask("posts")
        assert sort == "new" and limit == m._REPORT_POSTS
        return [_tree(i, comments=i % 3, likes=i, days_ago=i) for i in range(30)]


def _report(c, **kw):
    real = m._get_client
    m._get_client = lambda: c
    try:
        return m.get_community_report("cats", **kw)
    finally:
        m._get_client = real


def test_owner_gets_every_section_compact():
    c = _Client()
    out = _report(c, charts="signups_by_source")
    for name in ("about", "growth", "activity", "members", "rank", "leaderboard", "posts"):
        assert name in out and "error" not in out[name] and "not_available" not in out[name], (name, out[name])
    assert out["about"]["members"] == 120
    assert out["growth"]["conversion_rate"] == 0.05 and len(out["growth"]["members_by_month"]) == 3
    assert "signups_by_source" in out["growth"]
    assert out["activity"] == {"total_members": {"now": 120, "30_days_ago": 110},
                               "active_members": {"now": 41, "30_days_ago": 30},
                               "active_now": 41}, out["activity"]
    assert len(out["members"]["newest"]) == 5 and out["members"]["cancelling_count"] == 1
    assert out["members"]["newest"][0]["joined_at"].startswith("2026-12-20")
    assert out["rank"]["rank"] == 2830 and len(out["leaderboard"]["top_30_days"]) == 5
    posts = out["posts"]
    assert posts["read"] == 30 and posts["unanswered"] == 10 and len(posts["unanswered_posts"]) == 5
    assert posts["last_7_days"] == 7, posts["last_7_days"]
    assert posts["top_posts"][0]["post_id"] == "p29"
    import json
    assert len(json.dumps(out)) < 6000, "the report stays compact"


def test_another_account_is_asked_once_for_the_owner_numbers():
    c = _Client(refuse={"growth", "activity", "members:newest", "rank"})
    out = _report(c)
    for name in ("growth", "activity", "members", "rank"):
        assert out[name] == {"not_available": "owners and admins only"}, (name, out[name])
    owner_asks = [a for a in c.asked if a in ("growth", "activity", "rank") or a.startswith("members")]
    assert owner_asks == ["members:newest"], c.asked
    assert "error" not in out["about"] and "error" not in out["posts"] and "error" not in out["leaderboard"]


def test_one_failing_source_marks_only_its_section():
    out = _report(_Client(fail={"leaderboard"}))
    assert out["leaderboard"]["error"].startswith("SkoolHTTPError"), out["leaderboard"]
    assert out["posts"]["read"] == 30 and out["rank"]["rank"] == 2830


def test_turned_away_stops_all_further_requests():
    c = _Client(turn_away={"activity"})
    out = _report(c)
    assert "stopped" in out and "error" in out["activity"]
    for name in ("rank", "leaderboard", "posts"):
        assert "not_requested" in out[name], (name, out[name])
    assert "error" not in out["members"], "members ran before the refusal"
    assert c.asked[-1] == "activity", c.asked


class _MembersPage:
    """members.json as Skool serves it to a regular member: isAdmin false, 5 pages."""

    def __init__(self):
        self.paths = []

    def get_next(self, path, slug=""):
        self.paths.append(path)
        return {"pageProps": {"isAdmin": False, "totalPages": 5, "total": 150,
                              "users": [_user(i) for i in range(30)]}}


def _real_members_client():
    from catknows.client import SkoolClient

    c = SkoolClient.__new__(SkoolClient)
    c.http = _MembersPage()
    return c


def test_a_regular_member_never_gets_the_owner_member_lists():
    # limit=5 ends the walk on page 1, before the role cap is looked at:
    # the gate must use Skool's isAdmin, not capped_by_role.
    c = _real_members_client()
    newest = c.members("cats", limit=5, sort="newest")
    assert newest.is_staff is False and newest.capped_by_role is False
    c.http.paths.clear()
    try:
        m._report_members(c, "cats")
    except PermissionError:
        pass
    else:
        raise AssertionError("a regular member must not get the members section")
    assert len(c.http.paths) == 1 and "cancelling" not in c.http.paths[0], c.http.paths

    # Also when the dashboard sections failed with 500 before (no refusal seen).
    class _Member(_Client):
        def members(self, slug, limit=None, sort="last_active", lifecycle=""):
            self._ask(f"members:{lifecycle or sort}")
            return _real_members_client().members(slug, limit=limit, sort=sort,
                                                  lifecycle=lifecycle)

    c = _Member(fail={"growth", "activity"})
    out = _report(c)
    assert out["members"] == {"not_available": "owners and admins only"}, out["members"]
    assert "members:cancelling" not in c.asked, c.asked
    # Live 22.12.2026 a member's report hit analytics-growth-overview-v2 (401):
    # now Skool's isAdmin on members page 1 keeps every admin endpoint uncalled.
    admin = [a for a in c.asked if a in ("growth", "activity", "rank") or a.startswith("chart:")]
    assert admin == [], f"a member's report called admin endpoints: {admin}"
    for name in ("growth", "activity", "rank"):
        assert out[name] == {"not_available": "owners and admins only"}, (name, out[name])
    assert "error" not in out["posts"] and "error" not in out["about"]


def test_the_security_question_is_raised():
    try:
        _report(_Client(challenge={"posts"}))
    except SkoolSecurityChallenge:
        return
    raise AssertionError("the security question must not become a section note")


def test_the_two_dashboard_tools_are_folded_in():
    served = {t.name for t in m.mcp._tool_manager.list_tools()}
    assert "get_community_report" in served and "get_community_report" in m._READ_ONLY
    assert not {"get_growth", "get_admin_metrics"} & served
    assert callable(m.get_growth) and callable(m.get_admin_metrics), "kept for Python callers"


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok: one-call community report, sections fail alone, refusals asked once")


if __name__ == "__main__":
    main()
