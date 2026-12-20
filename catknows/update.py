"""One-command update for a local catknows install.

    python -m catknows.update

From a git checkout it pulls the latest from GitHub (main), reinstalls so
new dependencies land, and runs the offline self-check. Installed with pip
(no `.git` next to the package) it asks PyPI for the newest version and
upgrades with pip instead. Tool-agnostic sibling of the Claude Code
/catknows-update skill — and the engine behind the `update_catknows` MCP
tool, so ChatGPT & friends can update too. Refuses to touch a dirty
working tree and only fast-forwards; it never discards local work.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from importlib import metadata
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PYPI_JSON = "https://pypi.org/pypi/catknows/json"
RESTART = ("Reconnect/restart your AI client — a running MCP server keeps the "
           "old code loaded until it restarts.")


def _run(*cmd: str, timeout: int = 300) -> tuple[int, str]:
    p = subprocess.run(
        cmd, cwd=REPO, capture_output=True, text=True, timeout=timeout
    )
    return p.returncode, (p.stdout + p.stderr).strip()


def check() -> dict:
    """What would an update do? Makes no changes."""
    if not (REPO / ".git").exists():
        return _pip_check()
    _, head = _run("git", "rev-parse", "--short", "HEAD")
    rc, dirty = _run("git", "status", "--short")
    _run("git", "fetch", "origin")
    _, new = _run("git", "log", "--oneline", "HEAD..origin/main")
    return {
        "current": head,
        "dirty": dirty or None,
        "new_commits": new.splitlines() if new else [],
    }


def _pip_check() -> dict:
    """pip install: compare the installed version with the newest on PyPI."""
    current = metadata.version("catknows")
    try:
        with urllib.request.urlopen(PYPI_JSON, timeout=15) as r:
            latest = json.load(r)["info"]["version"]
    except Exception as e:  # offline, PyPI down
        return {"install": "pip", "current": current,
                "error": f"Could not reach PyPI: {e}"}
    return {
        "install": "pip",
        "current": current,
        "latest": latest,
        "new_commits": [f"catknows {latest} on PyPI"] if latest != current else [],
    }


def _pip_update(result: dict) -> dict:
    if result["new_commits"]:
        pkgs = ["catknows[mcp]"]
        try:  # installed under the short name? keep both in step
            metadata.version("skool-mcp-server")
            pkgs.append("skool-mcp-server")
        except metadata.PackageNotFoundError:
            pass
        rc, out = _run(sys.executable, "-m", "pip", "install", "-U", *pkgs,
                       timeout=600)
        if rc != 0:
            result["error"] = f"Upgrade failed: {out[-500:]}"
            return result
    rc, out = _run(sys.executable, "-m", "catknows.normalize")
    result["health"] = out if rc == 0 else f"SELF-CHECK FAILED: {out[-300:]}"
    result["now_at"] = result["latest"]
    result["restart_reminder"] = RESTART
    return result


def update() -> dict:
    """Fast-forward to origin/main, reinstall, self-check. Safe by refusal:
    dirty tree or diverged history -> error out, change nothing."""
    result = check()
    if result.get("error"):
        return result
    if result.get("install") == "pip":
        return _pip_update(result)
    if result["dirty"]:
        result["error"] = ("Local changes present — commit or stash them first. "
                          "Nothing was touched.")
        return result

    if result["new_commits"]:
        rc, out = _run("git", "pull", "--ff-only", "origin", "main")
        if rc != 0:
            result["error"] = f"Pull failed (diverged history?): {out[-300:]}"
            return result
        rc, out = _run(sys.executable, "-m", "pip", "install", "-e", ".[mcp]",
                       timeout=600)
        if rc != 0:
            result["error"] = f"Reinstall failed: {out[-500:]}"
            return result

    # Self-check runs in a fresh process so it exercises the NEW code.
    rc, out = _run(sys.executable, "-m", "catknows.normalize")
    result["health"] = out if rc == 0 else f"SELF-CHECK FAILED: {out[-300:]}"
    _, result["now_at"] = _run("git", "rev-parse", "--short", "HEAD")
    result["restart_reminder"] = RESTART
    return result


def main() -> int:
    result = update()
    print(json.dumps(result, indent=2))
    return 1 if result.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
