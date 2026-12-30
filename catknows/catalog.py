"""Skool's public catalog (docs/API.md §6.7): search across all public communities.

Skool runs its own read-only MCP server at catalog.skool.com for AI assistants:
no account, no key, only what a signed-out visitor sees. catknows asks it for
the three searches a logged-in session does not have: posts and lessons across
public communities, and the help center.

This request is deliberately NOT made through ``http.SkoolHTTP``: no cookie, no
Bearer, no browser headers. It says honestly who is asking. Without a
User-Agent the server answers 403 (measured 2026-12-30). A refusal is passed on
as it is; nothing here retries or works around it.
"""

from __future__ import annotations

import json

from curl_cffi import requests
from curl_cffi.requests.exceptions import RequestException

from . import __version__
from .http import SkoolHTTPError

CATALOG_URL = "https://catalog.skool.com/mcp"
TIMEOUT_S = 20
# kind -> (tool on Skool's server, key of the result list, most hits it gives)
KINDS = {"posts": ("search_posts", "posts", 10),
         "lessons": ("search_lessons", "lessons", 10),
         "help": ("search_help", "articles", 3)}
MAX_WORDS = 200


def _post(body: dict):
    """One request, its own connection: nothing of the user's session goes along."""
    return requests.post(CATALOG_URL, json=body, timeout=TIMEOUT_S, headers={
        "User-Agent": f"catknows/{__version__}",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    })


def search(query: str, kind: str = "posts", *, language: str = "", limit: int = 5) -> list[dict]:
    """The hits as Skool sends them. Raises ValueError for arguments it would refuse."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    words = str(query or "").strip()
    if not words or len(words) > MAX_WORDS:
        raise ValueError(f"query needs 1 to {MAX_WORDS} characters")
    tool, key, most = KINDS[kind]
    args: dict = {"words": words}
    if kind != "help":  # the help center is English and always answers at most 3
        args["limit"] = max(1, min(int(limit), most))
        if str(language or "").strip():
            args["language"] = str(language).strip().lower()
    failed = ""
    try:
        r = _post({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": tool, "arguments": args}})
    except RequestException as e:
        failed = type(e).__name__
    if failed:
        raise SkoolHTTPError(f"Network error on Skool's public search ({failed}). Try again later.")
    # status stays 0: a refusal here says nothing about the user's Skool login.
    if r.status_code != 200:
        raise SkoolHTTPError(
            f"Skool's public search answered HTTP {r.status_code}. Your Skool login is not "
            "the problem. Do not retry right away.")
    try:
        answer = json.loads(r.text)
        result = answer.get("result") or {}
        if answer.get("error") or result.get("isError"):
            said = (answer.get("error") or {}).get("message") or next(
                (c.get("text", "") for c in result.get("content") or []), "")
            raise SkoolHTTPError(f"Skool's public search refused the question: {str(said)[:200]}")
        hits = result["structuredContent"][key]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise SkoolHTTPError("Skool's public search sent an answer catknows can't read.") from None
    return [h for h in hits if isinstance(h, dict)]
