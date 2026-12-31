"""Self-check: get_classroom says in words who can open a course.

`privacy: 2, has_access: true` told nobody anything: 2 means "unlocks at a
level", the level was not there, and has_access is about the connected account.
The numbers and their meaning: docs/API.md §7.7.

Run: python test_course_access.py    (no network, no pytest)
"""

import catknows.mcp_server as m
from catknows.normalize import course_access

CASES = [
    ({"privacy": 0}, {"access": "open to all members"}),
    ({"privacy": 1, "minTier": 1}, {"access": "Standard and up", "min_tier": 1}),
    ({"privacy": 1, "minTier": 2}, {"access": "Premium and up", "min_tier": 2}),
    ({"privacy": 1, "minTier": 3}, {"access": "VIP only", "min_tier": 3}),
    ({"privacy": 1, "min_tier": 2}, {"access": "Premium and up", "min_tier": 2}),
    ({"privacy": 1, "minTier": 7}, {"access": "from tier 7 up (name not known)", "min_tier": 7}),
    ({"privacy": 1}, {"access": "private (Skool names no tier)"}),
    ({"privacy": 1, "minTier": 0}, {"access": "private (Skool names no tier)"}),
    ({"privacy": 2, "minAccessLevel": 3}, {"access": "from level 3", "min_level": 3}),
    ({"privacy": 2, "minAccessLevel": 1},
     {"access": "open to all members (from level 1, where everyone starts)", "min_level": 1}),
    ({"privacy": 2, "min_access_level": 9}, {"access": "from level 9", "min_level": 9}),
    ({"privacy": 2}, {"access": "from a level (Skool did not say which)"}),
    ({"privacy": 3}, {"access": "purchase (not tested by catknows)"}),
    ({"privacy": 4}, {"access": "opens after some time (not tested by catknows)"}),
    ({"privacy": 9}, {"access": "unknown (Skool's privacy value 9)"}),
    ({}, {"access": "unknown (Skool sent no privacy value)"}),
]


def main() -> None:
    for md, want in CASES:
        assert course_access(md) == want, (md, course_access(md))

    class _C:
        def classroom(self, slug):
            return {"pageProps": {"allCourses": [
                {"id": "c1", "state": 2, "metadata": {"title": "A", "hasAccess": 1, **md}}
                for md, _ in CASES]}}

    real, m._get_client = m._get_client, lambda: _C()
    try:
        rows = m.get_classroom("s")["courses"]
    finally:
        m._get_client = real
    for (md, want), row in zip(CASES, rows, strict=True):
        assert {k: row[k] for k in want} == want and row["privacy"] == md.get("privacy"), row
        assert row["has_access"] is True and ("min_level" in row) == ("min_level" in want), row
    says = " ".join(m.mcp._tool_manager.get_tool("get_classroom").description.split())
    assert "`access`" in says and "has_access: the connected account, not the members" in says, says
    print(f"ok: {len(CASES)} kinds of course access in words")


if __name__ == "__main__":
    main()
