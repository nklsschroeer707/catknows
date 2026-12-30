"""Self-check: a member list says when each member joined, or says nothing.

`joined_at` comes from `member.approvedAt` (docs/API.md §1.1, §1.6), the field
Skool sorts "newest" by. Without it there is no `joined_at`: the account's own
`createdAt` and the time of the join request are other dates.

Run: python test_joined_at.py    (no network, no pytest)
"""

import catknows.mcp_server as m
from catknows import normalize
from catknows.client import MemberList

JOINED = "2026-12-20T10:00:00Z"


def _user(i, **member):
    return {"id": f"u{i}", "name": f"handle{i}", "createdAt": "2019-05-05T00:00:00Z",
            "metadata": {}, "member": {"id": f"m{i}", "role": "member",
                                       "createdAt": "2026-12-01T00:00:00Z", **member}}


class _Client:
    def members(self, slug, **kw):
        out = MemberList([
            _user(1, approvedAt=JOINED),
            _user(2, approvedAt=1797760800000000000),  # nanoseconds
            _user(3),
            _user(4, approvedAt=None),
            _user(5, approvedAt="0001-01-01T00:00:00Z"),  # Go's empty time
            _user(6, approvedAt="soon"),
        ])
        out.is_staff = True
        return out


def main() -> None:
    real = m._get_client
    m._get_client = lambda: _Client()
    try:
        rows = m.list_members("cats", sort="newest")
        report = m._report_members(_Client(), "cats")
    finally:
        m._get_client = real
    assert rows[0]["joined_at"] == "2026-12-20T10:00:00+00:00", rows[0]
    assert rows[1]["joined_at"].startswith("2026-12-20T"), rows[1]
    for row in rows[2:]:
        assert "joined_at" not in row, f"no date from Skool, none made up: {row}"
    assert [r.get("joined_at") for r in report["newest"]] == [r.get("joined_at") for r in rows[:5]], \
        "the report reads the same field"
    hit = normalize.search_member({"id": "m1", "approvedAt": JOINED, "user": {"id": "u1"}})
    assert hit["joined_at"].day == 20, "a search hit carries the date on the membership itself"
    assert "joined_at" in (m.list_members.__doc__ or ""), "the description names the field"
    print("ok: joined_at from approvedAt, left out where Skool sends none")


if __name__ == "__main__":
    main()
