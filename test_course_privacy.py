"""Self-check: every text that explains a course's `privacy` says what Skool means by it.

Skool's own web client (the `_app` chunk, its course privacy enum) numbers the
values 0 Open, 1 Private, 2 LevelUnlock, 3 Purchase, 4 TimeUnlock. Run live on
2026-12-23: create_course with privacy 1 + min_access_level 3 made a PRIVATE
course; a PUT with privacy 1 + a level answered 400 "cannot set min access
level without unlock by level privacy"; privacy 2 + min_access_level 3
unlocked the course at level 3. A tier gate is privacy 1 + min_tier.

catknows passes the number through unchanged, so a wrong text is the whole
bug: up to 0.3.0 every description had 1 and 2 swapped, and an agent asked for
"unlocks at level 3" built a private course. This test reads the texts an
agent or a developer sees (the served tool descriptions, the client docstring,
the get_classroom comment, the option table in docs/API.md, the course skill)
and fails on a swapped one.

Run: python test_course_privacy.py    (no network, no pytest)
"""

from __future__ import annotations

import asyncio
import inspect
import os
import re
from pathlib import Path

os.environ.setdefault("CATKNOWS_ALLOW_WRITE", "1")  # the write tools only exist with this

import catknows.mcp_server as m  # noqa: E402
from catknows.client import SkoolClient  # noqa: E402

ROOT = Path(__file__).resolve().parent

RIGHT = {
    "1 = private": re.compile(r"\b1\b[\s=:]*private", re.I),
    "2 = unlocks at a level": re.compile(r"\b2\b[\s=:]*(unlocks at|level)", re.I),
}
WRONG = {
    "1 = level": re.compile(r"\b1\b[\s=:]*(unlocks at|level)", re.I),
    "2 = private": re.compile(r"\b2\b[\s=:]*private", re.I),
}


def _check(where: str, text: str) -> None:
    flat = " ".join(text.replace("*", "").replace("`", "").split())
    for label, pattern in WRONG.items():
        hit = pattern.search(flat)
        assert not hit, f"{where}: says {label} ({hit.group(0)!r}); Skool: 1 private, 2 level"
    for label, pattern in RIGHT.items():
        assert pattern.search(flat), f"{where}: does not say {label}"


async def _served() -> dict:
    from mcp import Client

    async with Client(m.mcp) as client:
        return {t.name: t.description or "" for t in (await client.list_tools()).tools}


def _section(text: str, start: str, end: str) -> str:
    i = text.index(start)
    return text[i:text.index(end, i)]


def tool_descriptions() -> None:
    served = asyncio.run(_served())
    _check("create_course description", served["create_course"])
    _check("update_course_item description", served["update_course_item"])


def client_docstring() -> None:
    _check("SkoolClient.create_course docstring", inspect.getdoc(SkoolClient.create_course))


def classroom_comment() -> None:
    src = (ROOT / "catknows" / "mcp_server.py").read_text(encoding="utf-8")
    line = next(l for l in src.splitlines() if '"privacy": md.get("privacy"),  #' in l
                and "open" in l)
    _check("get_classroom comment", line)


def api_option_table() -> None:
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    table = _section(api, "### 7.7 The option matrix", "### 7.8")
    row = next(l for l in table.splitlines() if l.startswith("| `privacy`"))
    _check("docs/API.md §7.7 privacy row", row)
    for value in ("3", "4"):
        assert re.search(rf"\*\*{value}\*\*", row), f"docs/API.md §7.7: value {value} missing"


def course_skill() -> None:
    skill = (ROOT / "catknows" / "skills" / "build-a-course" / "SKILL.md").read_text(encoding="utf-8")
    para = next(p for p in skill.split("\n\n") if "`privacy`" in p)
    _check("skills/build-a-course/SKILL.md", para)


def self_check() -> None:
    _check("right text", "privacy: 0 open, 1 private (min_tier), 2 unlocks at level min_access_level")
    for swapped in ("privacy: 0 open, 1 level-locked, 2 private/tier",
                    "0 open to all members, 1 unlocks at level, 2 private or tied to a tier"):
        try:
            _check("swapped text", swapped)
        except AssertionError:
            continue
        raise AssertionError(f"the check let a swapped text through: {swapped!r}")


TESTS = [self_check, tool_descriptions, client_docstring, classroom_comment,
         api_option_table, course_skill]

if __name__ == "__main__":
    failed = 0
    for test in TESTS:
        try:
            test()
            print(f"ok    {test.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL  {test.__name__}: {e}")
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    raise SystemExit(1 if failed else 0)
