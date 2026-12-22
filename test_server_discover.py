"""Self-check: a client finds catknows' instructions and skills on both doors.

A 2026-07-28 client (claude.ai among them) opens with `server/discover`, an
older one with the `initialize` handshake. Both must get the server
instructions, and both must be able to list the skills. This test asks both
ways: in-process through the SDK client, and over stdio with raw JSON-RPC
lines against a real `python -m catknows.mcp_server`, the way a host does.

Also holds the size of what every conversation pays for: the instructions
(at most 800 characters, the essentials in the first 512) and the skill
names and descriptions.

Run: python test_server_discover.py    (no network, no pytest)
"""

import asyncio
import json
import re
import subprocess
import sys

import catknows.mcp_server as m
from catknows import skills_ext

EXT = "io.modelcontextprotocol/skills"
MODERN = "2026-07-28"
SKILLS = {"moderate-community", "community-checkup", "build-a-course",
          "understand-a-course", "community-scout"}
SKILL_CATALOG_BUDGET = 1_400  # name + description of all skills, in characters


def _instructions() -> None:
    text = m.INSTRUCTIONS
    assert m.mcp.instructions == text, "the instructions must be set on the server"
    assert len(text) <= 800, f"instructions are {len(text)} characters, budget 800"
    head = text[:512]
    for must in ("Skool", "slug", "list_my_communities", "confirm=false", "confirm=true",
                 "refuses", "plain", "One item at a time", "get_course_tree", 'pages="all"',
                 "skill"):
        assert must in head, f"{must!r} belongs in the first 512 characters"
    for word in ("catknows.app", "catnose", "cat-knows"):
        assert word not in text, f"instructions are generic: no {word!r}"
    named = set(re.findall(r"\b[a-z]+(?:-[a-z]+)+\b", text.split("Skills:", 1)[1]))
    on_disk = {e["frontmatter"]["name"] for e in skills_ext.catalog()}
    assert named == on_disk, f"instructions name {sorted(named)}, served are {sorted(on_disk)}"


def _skill_catalog() -> int:
    entries = skills_ext.catalog()
    names = {e["frontmatter"]["name"] for e in entries}
    assert names == SKILLS, sorted(names)
    total = 0
    for e in entries:
        fm = e["frontmatter"]
        assert "Use when" in fm["description"], f"{fm['name']}: the description says when to use it"
        total += len(fm["name"]) + len(fm["description"])
    assert total <= SKILL_CATALOG_BUDGET, f"skill catalog {total} characters, budget {SKILL_CATALOG_BUDGET}"
    return total


async def _skills(session) -> list[str]:
    from mcp.types import Request
    from pydantic import TypeAdapter

    listed = await session.send_request(Request[dict, str](method="skills/list", params={}),
                                        TypeAdapter(dict))
    return sorted(e["frontmatter"]["name"] for e in listed["skills"])


async def _in_process() -> None:
    from mcp import Client

    async with Client(m.mcp) as client:  # mode="auto": probes server/discover
        assert client.protocol_version == MODERN, client.protocol_version
        found = client.session.discover_result
        assert found is not None, "server/discover must answer, not fall back to initialize"
        assert found.instructions == m.INSTRUCTIONS, "instructions missing from server/discover"
        assert (found.capabilities.extensions or {}).get(EXT) == {}, found.capabilities.extensions
        assert await _skills(client.session) == sorted(SKILLS)

    async with Client(m.mcp, mode="legacy") as client:  # the initialize handshake
        assert client.session.discover_result is None
        assert client.session.initialize_result.instructions == m.INSTRUCTIONS
        # On a 2025-11-25 handshake the SDK leaves `extensions` out of the
        # capabilities (that schema has no such field); skills/list answers anyway.
        assert await _skills(client.session) == sorted(SKILLS)


def _stdio(messages: list[dict]) -> list[dict]:
    """Send JSON-RPC lines to a fresh server process, return the answers in order."""
    proc = subprocess.Popen([sys.executable, "-m", "catknows.mcp_server"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    answers = []
    try:
        for msg in messages:
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()
            if "id" in msg:
                answers.append(json.loads(proc.stdout.readline()))
    finally:
        proc.stdin.close()
        proc.wait(timeout=20)
    return answers


def _over_stdio() -> None:
    meta = {"io.modelcontextprotocol/protocolVersion": MODERN,
            "io.modelcontextprotocol/clientCapabilities": {"extensions": {EXT: {}}},
            "io.modelcontextprotocol/clientInfo": {"name": "test", "version": "0"}}
    found, listed = _stdio([
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": meta}},
        {"jsonrpc": "2.0", "id": 2, "method": "skills/list", "params": {"_meta": meta}},
    ])
    res = found["result"]
    assert MODERN in res["supportedVersions"], res
    assert res["instructions"] == m.INSTRUCTIONS, "stdio server/discover lacks the instructions"
    assert res["capabilities"]["extensions"] == {EXT: {}}, res["capabilities"]
    assert sorted(e["frontmatter"]["name"] for e in listed["result"]["skills"]) == sorted(SKILLS)

    init, listed = _stdio([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "skills/list", "params": {}},
    ])
    assert init["result"]["instructions"] == m.INSTRUCTIONS, "stdio initialize lacks the instructions"
    assert sorted(e["frontmatter"]["name"] for e in listed["result"]["skills"]) == sorted(SKILLS)


def main() -> None:
    _instructions()
    total = _skill_catalog()
    asyncio.run(_in_process())
    _over_stdio()
    print(f"ok: instructions {len(m.INSTRUCTIONS)} characters on server/discover and initialize, "
          f"{len(SKILLS)} skills listed both ways, skill catalog {total} characters")


if __name__ == "__main__":
    main()
