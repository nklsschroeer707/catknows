"""Skills over MCP: catknows hands its how-to guides to the client that connects it.

Implements the `io.modelcontextprotocol/skills` extension (SEP-2640): a client
that connects the server discovers the skills in `catknows/skills/` through
`skills/list` and `skills/get` and reads their files through `resources/read`.
Nobody installs anything.

One skill is one directory with a `SKILL.md`; the directory name is the skill's
`name`. To add a skill, add a directory. Every file in it is served and listed.

The host verifies each file against the manifest (SHA-256 and byte size) before
it loads it, and a user's approval is bound to those digests: **any edit to a
skill file revokes every user's approval of that skill.** Don't touch the texts
for cosmetics. `test_skills_ext.py` reads every file back through a real MCP
client and compares.

The official SDK has no skills support released yet (checked up to mcp 2.3.0);
this module plugs into its public extension interface instead and can be
replaced by the SDK's own provider once that ships.
"""

from __future__ import annotations

import hashlib
import mimetypes
import re
from pathlib import Path
from typing import Any

IDENTIFIER = "io.modelcontextprotocol/skills"
SKILLS_DIR = Path(__file__).parent / "skills"
# The skills change only with a release, and they are the same for every user.
_TTL_MS = 300_000
_CACHE = {"resultType": "complete", "ttlMs": _TTL_MS, "cacheScope": "public"}


def parse_frontmatter(text: str) -> dict[str, str]:
    """The YAML frontmatter of a SKILL.md, for the plain `key: value` lines we write.

    The host parses the same block with a real YAML parser and compares the
    result field by field with what we list, so anything this function could
    read differently from YAML (nesting, block scalars, lists) is refused
    instead of guessed. Keeps PyYAML out of the dependencies.
    """
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("SKILL.md must begin with a --- frontmatter block")
    out: dict[str, str] = {}
    for line in lines[1:lines.index("---", 1)]:
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        value = value.strip()
        if not sep or line[0] in " \t-#" or not value or value[0] in "|>[{&*!":
            raise ValueError(f"frontmatter line is not a plain 'key: value': {line!r}")
        if value[0] in "'\"":
            if len(value) < 2 or value[-1] != value[0] or value[0] in value[1:-1] or "\\" in value:
                raise ValueError(f"frontmatter quoting too clever for this parser: {line!r}")
            value = value[1:-1]
        elif ": " in value or " #" in value:
            raise ValueError(f"frontmatter value needs quotes: {line!r}")
        out[key.strip()] = value
    return out


def _files(skill_dir: Path) -> list[Path]:
    return sorted(p for p in skill_dir.rglob("*") if p.is_file())


def _uri(path: Path) -> str:
    return "skill://" + path.relative_to(SKILLS_DIR).as_posix()


def catalog() -> list[dict[str, Any]]:
    """One entry per skill, as `skills/list` returns it: URI, frontmatter, full manifest."""
    entries = []
    for skill_dir in sorted(p for p in SKILLS_DIR.iterdir() if (p / "SKILL.md").is_file()):
        frontmatter = parse_frontmatter((skill_dir / "SKILL.md").read_bytes().decode("utf-8"))
        if frontmatter.get("name") != skill_dir.name or not frontmatter.get("description"):
            raise ValueError(f"{skill_dir.name}/SKILL.md: needs a description and name: {skill_dir.name}")
        manifest = []
        for path in _files(skill_dir):
            raw = path.read_bytes()
            manifest.append({"uri": _uri(path),
                             "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
                             "size": len(raw)})
        entries.append({"uri": _uri(skill_dir / "SKILL.md"),
                        "frontmatter": frontmatter,
                        "resources": manifest})
    return entries


def section(skill: str, heading: str) -> str:
    """One `### heading` section of a SKILL.md, up to the next heading of its level or above."""
    text = (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")
    found = re.search(rf"^### {re.escape(heading)}\n.*?(?=^#{{1,3}} |\Z)", text, re.M | re.S)
    if not found:
        raise ValueError(f"{skill}/SKILL.md has no section {heading!r}")
    return found.group(0).strip()


def extension():
    """The extension object for `MCPServer(extensions=[...])`.

    Built in a function because the import only works on an SDK that has the
    extension interface; the caller falls back to "no skills" on older ones.
    """
    from mcp.server.extension import Extension, MethodBinding, ResourceBinding
    from mcp.server.mcpserver.resources import TextResource
    from mcp.shared.exceptions import MCPError
    from mcp.types import PaginatedRequestParams, RequestParams

    class _GetParams(RequestParams):
        uri: str

    async def _list(ctx, params) -> dict[str, Any]:
        return {**_CACHE, "skills": catalog()}

    async def _get(ctx, params) -> dict[str, Any]:
        for entry in catalog():
            if entry["uri"] == params.uri:
                return {**_CACHE, "skill": entry}
        raise MCPError(code=-32602, message=f"Unknown skill: {params.uri}", data={"uri": params.uri})

    class Skills(Extension):
        identifier = IDENTIFIER

        def resources(self):
            # Text is served as the file's bytes decoded, nothing normalised:
            # what the host hashes must be what catalog() hashed.
            return [
                ResourceBinding(TextResource(
                    uri=_uri(path),
                    name=_uri(path).removeprefix("skill://"),
                    mime_type=("text/markdown" if path.suffix == ".md"
                               else mimetypes.guess_type(path.name)[0] or "text/plain"),
                    text=path.read_bytes().decode("utf-8"),
                ))
                for skill_dir in sorted(SKILLS_DIR.iterdir()) if (skill_dir / "SKILL.md").is_file()
                for path in _files(skill_dir)
            ]

        def methods(self):
            return [
                MethodBinding("skills/list", PaginatedRequestParams, _list),
                MethodBinding("skills/get", _GetParams, _get),
            ]

    return Skills()
