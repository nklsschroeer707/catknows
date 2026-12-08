"""Self-check: catknows serves its skills over MCP (io.modelcontextprotocol/skills).

A client that connects catknows gets the skills with it: nothing to install.
The host verifies every file against the manifest (SHA-256 and byte size)
before it loads it, so the one thing that must never drift is "the bytes we
list are the bytes we serve". This test reads them back through a real MCP
client, in-process.

Run: python test_skills_ext.py    (no network, no pytest)
"""

import asyncio
import hashlib
from pathlib import Path

import catknows.mcp_server as m
from catknows import skills_ext

EXT = "io.modelcontextprotocol/skills"
ROOT = Path(skills_ext.__file__).parent / "skills"


def _catalog() -> None:
    entries = skills_ext.catalog()
    assert entries, "at least one skill ships with catknows"
    on_disk = sorted(p.name for p in ROOT.iterdir() if (p / "SKILL.md").is_file())
    assert sorted(e["frontmatter"]["name"] for e in entries) == on_disk
    for e in entries:
        name = e["frontmatter"]["name"]
        assert e["uri"] == f"skill://{name}/SKILL.md", e["uri"]
        assert e["frontmatter"]["description"], f"{name}: a skill without a description is never picked"
        assert len(e["frontmatter"]["description"]) <= 1024, name
        uris = [r["uri"] for r in e["resources"]]
        assert e["uri"] in uris, f"{name}: the manifest must list SKILL.md itself"
        files = sorted(p for p in (ROOT / name).rglob("*") if p.is_file())
        assert len(uris) == len(files), f"{name}: every file of the skill is in the manifest"
        for r in e["resources"]:
            raw = (ROOT / r["uri"].removeprefix("skill://")).read_bytes()
            assert r["size"] == len(raw), r["uri"]
            assert r["digest"] == "sha256:" + hashlib.sha256(raw).hexdigest(), r["uri"]
            assert b"\r" not in raw, f"{r['uri']}: CRLF would change the digest per checkout"


def _frontmatter() -> None:
    parse = skills_ext.parse_frontmatter
    assert parse("---\nname: a-b\ndescription: Does x. Use when y.\n---\n\n# T\n") == {
        "name": "a-b", "description": "Does x. Use when y."}
    assert parse('---\nname: "a"\ndescription: \'b: c\'\n---\n') == {"name": "a", "description": "b: c"}
    for bad in ("# no frontmatter\n", "---\nname: a\n", "---\nname:\n  nested: 1\n---\n",
                "---\ndescription: >\n  folded\n---\n"):
        try:
            parse(bad)
        except ValueError:
            continue
        raise AssertionError(f"must refuse what it cannot pass on unchanged: {bad!r}")


async def _request(client, method: str, params: dict | None = None) -> dict:
    from mcp.types import Request
    from pydantic import TypeAdapter

    return await client.session.send_request(
        Request[dict, str](method=method, params=params or {}), TypeAdapter(dict))


async def _wire() -> None:
    from mcp import Client
    from mcp.shared.exceptions import MCPError

    async with Client(m.mcp) as client:
        caps = client.server_capabilities
        assert caps.resources is not None, "skills ride on resources: the capability must be declared"
        assert caps.extensions and caps.extensions.get(EXT) == {}, caps.extensions

        listed = await _request(client, "skills/list")
        assert listed["resultType"] == "complete" and listed["ttlMs"] > 0, listed
        assert listed["cacheScope"] == "public", "the skills are the same for every user"
        assert listed["skills"] == skills_ext.catalog()

        for entry in listed["skills"]:
            got = await _request(client, "skills/get", {"uri": entry["uri"]})
            assert got["skill"] == entry and got["resultType"] == "complete", got
            for r in entry["resources"]:
                res = await client.read_resource(r["uri"])
                (content,) = res.contents
                raw = content.text.encode("utf-8")
                assert len(raw) == r["size"], r["uri"]
                assert "sha256:" + hashlib.sha256(raw).hexdigest() == r["digest"], \
                    f"{r['uri']}: served bytes differ from the manifest, a host would refuse the skill"
                if r["uri"].endswith(".md"):
                    assert content.mime_type == "text/markdown", content.mime_type

        try:
            await _request(client, "skills/get", {"uri": "skill://nope/SKILL.md"})
        except MCPError as e:
            assert e.error.code == -32602, e.error
        else:
            raise AssertionError("an unknown skill must be -32602, not an empty answer")


def _plugin() -> None:
    # The package directory doubles as the plugin root, so the plugin carries the
    # very files the server hands out: no second copy that could drift.
    import json

    pkg = Path(skills_ext.__file__).parent
    assert json.loads((pkg / ".claude-plugin" / "plugin.json").read_text())["name"] == "catknows"
    (entry,) = json.loads((pkg.parent / ".claude-plugin" / "marketplace.json").read_text())["plugins"]
    assert entry["name"] == "catknows" and (pkg.parent / entry["source"]).resolve() == pkg, entry
    assert ROOT == pkg / "skills", "a plugin's skills are read from skills/ under its root"
    assert not (pkg / "bin").exists(), "a top-level bin/ makes claude.ai refuse the whole plugin"


def main() -> None:
    _frontmatter()
    _catalog()
    _plugin()
    asyncio.run(_wire())
    print(f"ok: {len(skills_ext.catalog())} skill(s) served over MCP, manifest matches the served bytes")


if __name__ == "__main__":
    main()
