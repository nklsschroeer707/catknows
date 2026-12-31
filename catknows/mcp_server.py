"""MCP server: plug your Skool data into any AI (Claude, Codex, Cursor, ...).

    catknows-mcp        # or: python -m catknows.mcp_server

Exposes the SkoolClient endpoints as MCP tools over stdio. Register once, e.g.:

    claude mcp add catknows -- python -m catknows.mcp_server

The first tool call triggers the browser login (a window opens once); the
session persists in ~/.catknows/skool-profile so every later call runs
silently. Set CATKNOWS_COOKIE to a raw Cookie header to skip the browser
entirely (headless machines), or CATKNOWS_PROFILE_DIR to move the profile.

Speed knobs: reads are cached in-process for CATKNOWS_CACHE_TTL seconds
(default 600, 0 disables; chat channels and notifications never cached,
writes clear it), and
CATKNOWS_PAGE_DELAY tunes the politeness pause between paginated requests
(default 0.8 s — lowering it is your 403 risk).

ᓚᘏᗢ
"""

from __future__ import annotations

import mimetypes
import functools
import inspect
import json
import logging
import os
import re
import sys
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from typing import Any

try:  # MCP SDK 2.x
    from mcp.server.mcpserver import MCPServer
except ImportError:  # MCP SDK 1.x called the same thing FastMCP
    from mcp.server.fastmcp import FastMCP as MCPServer

from . import audit, billing, dm_limit, normalize, quota, sessions, upgrade_app, vault

try:  # MCP SDK 2.x
    from mcp.server.mcpserver.exceptions import ToolError as _ToolError
except ImportError:  # 1.x
    from mcp.server.fastmcp.exceptions import ToolError as _ToolError


class ToolRefusal(_ToolError, RuntimeError):
    """A refusal written for the person, passed to the client word for word.

    SDK 2.x hands any other exception from a tool to the client only as
    "Error executing tool X" (measured with mcp 2.2.0 on 2026-12-21): the
    free-requests text and its plans link would never arrive. A ToolError
    keeps its message. Still a RuntimeError, so callers catching that see no
    change.
    """


def _auth_kwargs() -> dict[str, Any]:
    """OAuth wiring, or nothing at all when CATKNOWS_OAUTH_ISSUER is unset.

    Off by default so `claude mcp add catknows -- python -m catknows.mcp_server`
    keeps working: over stdio the client is already the user. It's the hosted
    HTTP endpoint that needs to ask who's calling.
    """
    from .auth_oauth import verifier_from_env

    verifier = verifier_from_env()
    if verifier is None:
        return {}

    from mcp.server.auth.settings import AuthSettings

    return {
        "token_verifier": verifier,
        # Serves the 401 discovery document (RFC 9728) that tells a client
        # where to authenticate — without it clients get a bare 401 and no
        # way to find the authorization server.
        "auth": AuthSettings(
            issuer_url=verifier.issuer,
            resource_server_url=verifier.audience,
            required_scopes=[verifier.required_scope] if verifier.required_scope else [],
        ),
    }


def _extensions() -> dict:
    """The skills catknows hands to the client (see skills_ext), where the SDK can.

    On the hosted server (per-user sessions on) also the upgrade card and the
    "free requests left" line (upgrade_app, quota.py).
    """
    try:
        from . import skills_ext
        found = [skills_ext.extension()]
    except ImportError:  # SDK without the extension interface: tools only
        return {}
    if sessions.enabled():
        from . import upgrade_app

        if (apps := upgrade_app.extension(lambda: _upgrade_status())) is not None:
            found.append(apps)
    return {"extensions": found}


# Sent with initialize and server/discover. Some clients show it to the model,
# some ignore it (claude.ai does today), so nothing may depend on it: the skills
# and the drafts carry the rules themselves. The first 512 characters hold the
# essentials, in case a client cuts it; test_server_discover.py holds the bounds.
INSTRUCTIONS = (
    "catknows acts in the user's own Skool account. Use a slug the user gives "
    "(skool.com/<slug>) directly; list_my_communities only when it is unknown. "
    "Writes: confirm=false returns a draft, show the user its exact text, "
    "confirm=true after a clear yes (the server refuses it before the draft). "
    "Posts, comments and DMs in plain words, no markdown bold or headings. One "
    "item at a time, never parallel writes. Read a course with get_course_tree "
    "pages=\"all\" (or a range), then follow next. Use the skill that fits "
    "the request.\n"
    "Skills: moderate-community (what needs me today, posts, DMs, join "
    "requests), community-checkup (numbers, members), build-a-course, "
    "understand-a-course (learn from a course), community-scout (compare "
    "communities, topics, people). Without skill support, read "
    "skill://<name>/SKILL.md."
)

mcp = MCPServer("catknows", instructions=INSTRUCTIONS, **_auth_kwargs(), **_extensions())


@mcp.prompt(name="today", description="What needs me on Skool today? "
            "Who waits for an answer, in one community. Reads only until you ask for drafts.")
def today_prompt(community: str = "") -> str:
    """The rounds "Today" and "Draft them all" for clients that show prompts; the skill holds the text."""
    from . import skills_ext

    where = f" My community: {community.strip()}." if community.strip() else ""
    return (f"What needs me on Skool today?{where}\n\nDo it with the catknows tools, like this:\n\n"
            + "\n\n".join(skills_ext.section("moderate-community", name)
                          for name in ("Today", "Draft them all")))


# The write-audit log (board D8) is written down in http._write_api2, the one
# place every write passes through. That layer knows the URL and the status but
# not which tool ran or which community it aimed at, so the tool boundary hands
# it that context. Wrapping mcp.tool() once covers every tool — including the
# ones somebody adds later, who would otherwise have to remember to do this.
# Read tools set the context too and simply never trigger a line; that costs a
# dict and keeps the rule "no tool is special" true.
_AUDIT_ARGS = {  # tool argument -> audit field
    "community_slug": "community",
    "post_id": "post_id",
    "comment_id": "comment_id",
    "item_id": "course_item_id",
    "course_id": "course_item_id",
    "channel_id": "dm_channel_id",
    "member_id": "member_id",
    "event_id": "calendar_event_id",
    "category_id": "category_id",
    "user_id": "user_id",
    "notification_id": "notification_id",
    "attachment_id": "attachment_id",
}


def _with_audit_context(fn):
    """Wrap one tool function so its call names itself and its target."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        bound = inspect.signature(fn).bind_partial(*args, **kwargs)
        bound.apply_defaults()
        fields = {dest: bound.arguments.get(src, "")
                  for src, dest in _AUDIT_ARGS.items()}
        # One free request per tool call, however often the tool asks for a
        # client (quota.py). The hosted interceptor already opened this call's
        # dict; anywhere else (stdio, tests) the call opens its own.
        token = upgrade_app.CALL.set({}) if upgrade_app.CALL.get() is None else None
        try:
            with audit.context(fn.__name__, **fields):
                return fn(*args, **kwargs)
        finally:
            if token is not None:
                upgrade_app.CALL.reset(token)

    return wrapper


# Draft first, enforced here and not only asked for in every description: a
# tool call that arrives over MCP with confirm=true runs only if the same tool
# returned the draft for the same arguments (confirm and draft_id aside) in
# this process within _DRAFT_WINDOW_S. Otherwise the call answers with that
# draft and writes nothing. A confirm that went through uses its draft up, so
# a repeated call cannot write twice. Python callers (scripts, bridges that
# import these functions) call the module functions, which are not gated:
# they are the program deciding, not a model.
_DRAFT_WINDOW_S = float(os.environ.get("CATKNOWS_DRAFT_WINDOW_S", "1800"))
_DRAFTS: dict[str, float] = {}  # draft key -> monotonic time it was shown
_PREPAID: set[str] = set()  # drafts that took a free request (hosted): their confirm is free
_RETRIED: set[str] = set()  # drafts whose confirm already wrote nothing once: a retry counts
_DRAFTS_MAX = 500
_NOT_IN_KEY = ("confirm", "draft_id")
_NEXT_STEP = "Show this draft to the user; call again with confirm=true once they approve."


def _draft_owner() -> str:
    """Whose draft it is: the verified user on a server with several (hosted), else ""."""
    subject = globals().get("_subject")
    try:
        return str(subject() or "") if callable(subject) else ""
    except Exception:  # noqa: BLE001 - no user on this call: one shared key space
        return ""


def _draft_key(name: str, arguments: dict) -> str:
    shown = {k: v.strip() if isinstance(v, str) else v
             for k, v in arguments.items() if k not in _NOT_IN_KEY}
    return json.dumps([_draft_owner(), name, shown], sort_keys=True, default=str,
                      ensure_ascii=False)


_DRAFTS_LOCK = __import__("threading").Lock()  # sync tools run in worker threads
_IN_FLIGHT: set[str] = set()  # confirms running right now


def _is_draft(out) -> bool:
    status = str(out.get("status", "")) if isinstance(out, dict) else ""
    return status.startswith(("DRAFT", "NOT DELETED"))


def _wrote_nothing(out) -> bool:
    """A confirm that came back as a draft, a refusal or "unchanged": its draft stays."""
    status = str(out.get("status", "")) if isinstance(out, dict) else ""
    return _is_draft(out) or status.startswith(("REFUSED", "unchanged"))


def _draft_gate(name: str, fn):
    """Wrap a write tool for MCP: confirm=true needs the draft shown first."""
    import time

    signature = inspect.signature(fn)

    @functools.wraps(fn)
    def gated(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        arguments = dict(bound.arguments)
        key = _draft_key(name, arguments)
        now = time.monotonic()
        confirm = bool(arguments.get("confirm"))
        # The draft is taken under the lock BEFORE the write, so two confirms
        # arriving together (a client retrying while the first one waits out
        # the write gap) cannot both write.
        with _DRAFTS_LOCK:
            for k, t in list(_DRAFTS.items()):
                if now - t > _DRAFT_WINDOW_S:
                    del _DRAFTS[k]
            _PREPAID.intersection_update(_DRAFTS)
            _RETRIED.intersection_update(_DRAFTS)
            running = confirm and key in _IN_FLIGHT
            shown_at = _DRAFTS.pop(key, None) if confirm and not running else None
            prepaid = shown_at is not None and key in _PREPAID
            retry = shown_at is not None and key in _RETRIED
            if shown_at is not None:
                _PREPAID.discard(key)
                _IN_FLIGHT.add(key)
        if running:
            return {"status": "IN PROGRESS — the same confirm is running right now; "
                              "nothing more was sent. Wait for its answer.",
                    "next_step": "Do not call again: report the first call's result."}
        call = upgrade_app.CALL.get()
        if shown_at is not None:
            put_back = True
            if prepaid and call is not None:
                call["prepaid"] = True  # its draft took the free request (hosted)
            if retry and call is not None:
                call["no_refund"] = True  # the second try at this draft counts
            try:
                out = fn(**arguments)
                put_back = _wrote_nothing(out)  # used up once it wrote
                return out
            finally:
                with _DRAFTS_LOCK:
                    _IN_FLIGHT.discard(key)
                    if put_back:
                        # The draft stays for a retry, its prepayment does not,
                        # and the retry counts even if it writes nothing again
                        # (_RETRIED): a free account cannot re-run a Skool-heavy
                        # confirm (remove_members reads the member list) for
                        # nothing.
                        _DRAFTS.setdefault(key, shown_at)
                        _RETRIED.add(key)
        early = confirm
        if call is not None:
            # Whatever a draft answers, it keeps a request it took: it read
            # Skool, and a refusal can carry what it read (a member's name and
            # tier, the current join questions). No free read channel.
            call["draft_phase"] = True
        out = fn(**{**arguments, "confirm": False})
        with _DRAFTS_LOCK:
            _DRAFTS.pop(key, None)
            _DRAFTS[key] = now
            # Hosted free tier: a draft that needed Skool took a request and
            # showed Skool data, so it keeps it; the confirm is then free. A
            # draft without a Skool call took nothing.
            if _is_draft(out) and _charged():
                _PREPAID.add(key)
            while len(_DRAFTS) > _DRAFTS_MAX:
                _DRAFTS.pop(next(iter(_DRAFTS)))
            _PREPAID.intersection_update(_DRAFTS)
            _RETRIED.intersection_update(_DRAFTS)
        if early and isinstance(out, dict):
            out["next_step"] = (
                "Nothing was written: confirm=true works only after its draft was "
                "shown. " + str(out.get("next_step") or _NEXT_STEP))
        return out

    gated.draft_gated = True
    return gated


try:  # MCP SDK 2.x
    from mcp.server.mcpserver.exceptions import ToolError as _ToolError
except ImportError:  # 1.x
    from mcp.server.fastmcp.exceptions import ToolError as _ToolError
try:
    from mcp.shared.exceptions import MCPError as _ProtocolError  # 2.x
except ImportError:  # 1.x has no protocol error a tool raises
    _ProtocolError = _ToolError

# Exceptions whose text catknows writes itself and keeps free of secrets: the
# HTTP layer's errors (status, path without its query, Skool's reason through
# http._answer_excerpt) and the tools' own refusals. Anything else shows only
# its type: its text was not written for a client.
_SAFE_ERRORS = (ValueError, PermissionError, FileNotFoundError)
_ERROR_TEXT_MAX = 400
# For a 401/403: that text is all catknows' own (http._auth_rejected, nothing of
# Skool's answer, the address shortened there), and what to do now stands at its end.
_REFUSAL_TEXT_MAX = 1000


def _error_text(e: BaseException) -> str:
    """A short, safe text for a failed tool call, for the model and the user."""
    from .http import SkoolHTTPError, _answer_excerpt

    limit = _ERROR_TEXT_MAX
    if isinstance(e, SkoolHTTPError):
        limit = _REFUSAL_TEXT_MAX if e.reason else limit
        status = f"HTTP {e.status}" if e.status else "no answer"
        text = f"Skool refused ({status}): {e}"
    elif isinstance(e, _SAFE_ERRORS):
        text = str(e) or type(e).__name__
    else:
        return (f"Unexpected error ({type(e).__name__}); nothing more is shown here, "
                "the server log has the details.")
    # The same masking every error text of the HTTP layer gets (emails, secret
    # query values), once more, in case a refusal quoted something.
    return _answer_excerpt("", text, limit)


def _tool_errors(fn):
    """A served tool's failures reach the client as ToolError with a readable text.

    MCP SDK 2.x shows the client only "Error executing tool X" for any other
    exception, so "Skool refused (HTTP 400): invalid request body" never reached
    the user (live 2026-12-22). A ToolError passes through unchanged (hosted
    refusals). Python callers call the module function and still get the
    original exception.
    """
    @functools.wraps(fn)
    def call(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (_ToolError, _ProtocolError):
            raise
        except Exception as e:
            from .http import SkoolHTTPError

            if not isinstance(e, (SkoolHTTPError, *_SAFE_ERRORS)):
                # A crash: the SDK logs a ToolError without a traceback, so the
                # server log (stderr, never stdout) gets it here.
                import logging
                logging.getLogger("catknows").error(
                    "tool %s crashed", fn.__name__, exc_info=e)
            raise _ToolError(_error_text(e)) from e

    return call


# Arguments the catalog does not offer. `raw` (Skool's payload, scrubbed)
# stays for Python callers and tests; over MCP the compact answers are the
# product, and a raw page can exceed the tool-result size limit. A saved prompt
# that still sends one gets the compact answer and is told so.
_HIDDEN_ARGS = ("raw",)
_INSTEAD = {"list_members": " The join date is joined_at, the group id group_id."}


def _without_hidden_args(fn):
    """Serve `fn` without _HIDDEN_ARGS, and say so when a call sends one."""

    @functools.wraps(fn)
    def served(*args, **kwargs):
        sent = [a for a in _HIDDEN_ARGS if kwargs.pop(a, None)]
        out = fn(*args, **kwargs)
        if not sent:
            return out
        note = {"ignored_argument": f"{', '.join(sent)} is gone since catknows 0.3.0 and was "
                                    "ignored; this is the normal, compact answer."
                                    + _INSTEAD.get(fn.__name__, "")}
        if isinstance(out, dict):
            return {**out, **note}
        return [*out, note] if isinstance(out, list) else out

    return served


# Field names of an MCP result. A client that finds one on top of a text block's
# JSON can take our answer for the envelope: ChatGPT showed get_post, with its
# `content`, as {} (reported by others too, not confirmed by OpenAI).
_ENVELOPE = {"content": "text", "structuredContent": "structured_content",
             "isError": "is_error", "_meta": "meta"}


def _renamed(row: dict) -> dict:
    return {(k if k not in _ENVELOPE else
             _ENVELOPE[k] if _ENVELOPE[k] not in row else f"{k}_value"): v
            for k, v in row.items()}


def _wire(out, top: bool = True):
    """An answer as MCP sends it: no envelope name on top of any text block.

    The top is the answer itself, or each row of a list (the SDK makes every row
    a block of its own). A post's text is `text` further down too, so it has
    one name in every tool; get_post_comments says `text` already. Anything else
    below the top stays: a draft's `content` is the argument of that name.
    """
    if isinstance(out, list):
        return [_wire(v, top) for v in out]
    if not isinstance(out, dict):
        return out
    row = {k: _wire(v, False) if isinstance(v, (dict, list)) else v for k, v in out.items()}
    return _renamed(row) if top or ("skool_id" in row and "content" in row) else row


def _wire_names(fn):
    """Serve `fn` with its answer passed through `_wire`; Python callers keep theirs."""

    @functools.wraps(fn)
    def served(*args, **kwargs):
        return _wire(fn(*args, **kwargs))

    served.wire_names = True
    return served


def _audited_tool(*d_args, **d_kwargs):
    """`mcp.tool()`, plus the audit context around every call.

    A tool with a `confirm` argument is registered behind the draft gate. The
    module keeps the ungated function, so Python callers are not gated.
    """
    register = _raw_tool(*d_args, **d_kwargs)

    def decorate(fn):
        audited = _with_audit_context(fn)
        params = inspect.signature(fn).parameters
        served = audited
        if set(_HIDDEN_ARGS) & set(params):
            served = _without_hidden_args(audited)
        if "confirm" in params:
            served = _draft_gate(fn.__name__, served)
        # _counted inside _tool_errors: it sees the original failure and gives
        # the free request back before it becomes a ToolError (hosted).
        # _wire_names after everything that adds to the answer.
        register(_tool_errors(_wire_names(_counted(served))))
        return audited

    return decorate


_raw_tool = mcp.tool
mcp.tool = _audited_tool

_client = None  # lazy: log in only when the first tool actually needs Skool
_clients: dict[str, Any] = {}  # per-user clients, keyed by OAuth subject
_client_built: dict[str, float] = {}  # subject -> monotonic build time
_client_stamp: dict[str, Any] = {}  # subject -> sessions.stamp() the client was built from
_skool_ids: dict[str, str] = {}  # subject -> connected Skool user id (paid check, billing.py)

# WAF-token refresh (hosted): a stored session's aws-waf-token ages while the
# year-long login stays valid, and a stale token degrades members.json into
# 202-challenges/403s (measured 2026-08-15, the likely cause of a
# member's 403). Sessions older than this get a silent headless re-visit of
# the user's persisted Chromium profile before a client is built from them.
_REFRESH_AGE_S = float(os.environ.get("CATKNOWS_SESSION_REFRESH_AGE", str(4 * 3600)))
_REFRESH_RETRY_S = 900  # a failed refresh isn't retried for 15 min
_refresh_lock = None  # created lazily — one Chromium at a time on a 4 GB box
_refresh_last_try: dict[str, float] = {}


def _refresh_session_cookie(subject: str) -> str | None:
    """Best-effort fresh cookie header for this subject, or None to keep the
    stored one. Never raises: the stored cookie may still work fine."""
    import threading
    import time as _time

    age = sessions.age(subject)
    if age is None or age < _REFRESH_AGE_S:
        return None
    global _refresh_lock
    if _refresh_lock is None:
        _refresh_lock = threading.Lock()
    with _refresh_lock:
        last = _refresh_last_try.get(subject, float("-inf"))
        if _time.monotonic() - last < _REFRESH_RETRY_S:
            return None
        _refresh_last_try[subject] = _time.monotonic()
        try:
            import asyncio

            from .remote_login import refresh_cookie

            return asyncio.run(asyncio.wait_for(refresh_cookie(subject), 90))
        except Exception:
            return None


def _http_mode() -> bool:
    """True when the server should speak streamable HTTP instead of stdio."""
    return os.environ.get("CATKNOWS_HTTP", "") == "1"


def _profile_dir() -> Path:
    return Path(
        os.environ.get("CATKNOWS_PROFILE_DIR", Path.home() / ".catknows" / "skool-profile")
    )


def _client_from_cookie(cookie_header: str):
    """SkoolClient for one stored cookie header. Raises if it carries no session."""
    from . import SkoolClient, session_from_cookie

    session = session_from_cookie(cookie_header)
    if not session.is_valid:
        raise RuntimeError("That cookie header has no auth_token in it.")
    return SkoolClient(session)


def _subject() -> str:
    """Who is calling, per the verified OAuth token. Empty over stdio."""
    try:
        from mcp.server.auth.middleware.auth_context import get_access_token
    except ImportError:  # SDK without auth support: stdio only anyway
        return ""
    token = get_access_token()
    return (token.subject or "") if token else ""


_NO_SESSION = (
    "No Skool session stored for you yet. Open "
    "https://catknows.app/connect and log in to Skool there. A "
    "browser runs on the server and is streamed to you: you type your "
    "password on Skool's own page, not in this chat, and it is never stored."
)


def _forget_client(subject: str) -> None:
    for d in (_clients, _client_built, _client_stamp, _skool_ids):
        d.pop(subject, None)


def _get_client(free_request: bool = True):
    """Return a logged-in SkoolClient for the *calling user*.

    ``free_request=False`` is for connect/status tools (login_to_skool): they
    neither spend a free request nor stop at the limit, so reconnecting after
    an upgrade always works.

    With per-user sessions on (CATKNOWS_SESSION_DIR), every request is served
    from the session stored under its own OAuth subject — never a shared one.
    Without it, behaviour is the old single-session server: correct for stdio,
    where the client already is the user.

    stdout is the MCP protocol channel — login() prints instructions, so
    everything here runs with stdout redirected to stderr.
    """
    global _client

    if sessions.enabled():
        subject = _subject()
        if not subject:
            # Refusing beats falling back to the shared session: that fallback
            # is exactly the tenancy bug this store exists to close.
            raise RuntimeError(
                "No verified user on this request, so there is no session to use. "
                "The hosted server requires OAuth."
            )
        import time as _time

        # The dashboard is another process. Disconnected there: forget the login
        # here as well. Connected again there: build a new client from it.
        now = sessions.stamp(subject)
        if now is None or (subject in _clients and now != _client_stamp.get(subject)):
            _forget_client(subject)
        if now is None:
            raise ToolRefusal(_NO_SESSION)
        sessions.touch(subject)  # before the refresh below, which is no use by a person

        # Rebuild after _REFRESH_AGE_S so a long-lived process picks up
        # refreshed cookies instead of serving a client built days ago.
        stale = _time.monotonic() - _client_built.get(subject, 0) > _REFRESH_AGE_S
        client = _clients.get(subject)
        if client is None or stale:
            # ponytail: evict-oldest at 50; an LRU matters once concurrent users
            # outnumber that, and each entry holds an open HTTP session.
            if len(_clients) >= 50:
                _clients.pop(next(iter(_clients)))
            cookie = sessions.load(subject)
            if not cookie:
                # Points at the self-service page, not at a shell command: since
                # registration opened, the person reading this usually has no
                # access to the box. There is deliberately no tool that takes a
                # cookie — it is a year-long bearer token for the whole account
                # and must not go through a chat.
                raise ToolRefusal(_NO_SESSION)
            fresh = _refresh_session_cookie(subject)
            if fresh:
                sessions.renew(subject, cookie, fresh)
            # Stamp before cookie: a login in between shows up on the next call.
            # And read again: the refresh takes seconds, the user may have
            # disconnected or connected another account meanwhile.
            _client_stamp[subject] = sessions.stamp(subject)
            cookie = sessions.load(subject)
            if not cookie:
                _forget_client(subject)
                raise ToolRefusal(_NO_SESSION)
            client = _clients[subject] = _client_from_cookie(cookie)
            _client_built[subject] = _time.monotonic()
            _skool_ids[subject] = billing.skool_user_id(cookie)
        # Paid check on every call, not only when the client is built: a churn
        # must reach a long-lived process. A refused account keeps everything —
        # login, dashboard, stored session; only the tools say why they stop.
        # Since 2026-12-21 an account the check refuses first spends its free
        # requests (quota.py); payers never get here.
        quota.purge_if_due()
        if free_request and billing.refusal(subject, _skool_ids.get(subject, "")):
            _recheck_connected_account(subject)
            if billing.refusal(subject, _skool_ids.get(subject, "")):
                _spend_free_request(_skool_ids.get(subject, ""))
        return client

    if _client is None:
        from . import SkoolClient, login, session_from_cookie

        with redirect_stdout(sys.stderr):
            cookie = os.environ.get("CATKNOWS_COOKIE", "")
            if cookie:
                session = session_from_cookie(cookie)
                if not session.is_valid:
                    raise RuntimeError("CATKNOWS_COOKIE has no auth_token in it.")
            else:
                try:
                    # Fast path: persisted profile -> headless, no window.
                    session = login(profile_dir=_profile_dir(), headless=True, timeout_ms=30_000)
                except Exception:
                    if _http_mode():
                        # No display on a server — a visible window would hang
                        # the request instead of asking anyone to log in.
                        raise RuntimeError(
                            "Skool session expired and no browser can be shown in HTTP mode. "
                            "Set CATKNOWS_COOKIE to a raw Cookie header, or refresh "
                            f"{_profile_dir()} by running the stdio server once on a machine "
                            "with a display."
                        ) from None
                    # First run or expired session: visible window, user logs in.
                    session = login(profile_dir=_profile_dir(), headless=False)
        _client = SkoolClient(session)
    return _client


def _recheck_connected_account(subject: str) -> None:
    """Before counting or refusing: which Skool account is connected *now*?

    The client and its Skool id are cached for up to _REFRESH_AGE_S (4 h). The
    dashboard is another process, so someone who upgraded with a different
    Skool account and reconnected would be counted against, or refused for,
    the old account until the rebuild. Reading the stored session again costs
    one small file read and decrypt, and only happens on the free path. Once
    per tool call.
    """
    call = upgrade_app.CALL.get()
    if call is not None:
        if call.get("rechecked"):
            return
        call["rechecked"] = True
    import time as _time

    cookie = sessions.load(subject)
    if not cookie:
        _clients.pop(subject, None)
        _skool_ids.pop(subject, None)
        raise ToolRefusal(_NO_SESSION)
    sid = billing.skool_user_id(cookie)
    if sid != _skool_ids.get(subject):
        _clients[subject] = _client_from_cookie(cookie)
        _client_built[subject] = _time.monotonic()
        _skool_ids[subject] = sid


def _spend_free_request(skool_id: str) -> None:
    """Count this tool call against the Skool account's free requests, or raise the refusal.

    Counted once per tool call (upgrade_app.CALL), not per _get_client(). An
    unreadable Skool id cannot be counted, so it is refused as before.
    """
    call = upgrade_app.CALL.get()
    if call is not None and call.get("prepaid"):
        return  # the confirm of a draft that already took this write's request
    if call is not None and "free" in call:
        use = call["free"]
    else:
        use = quota.consume(skool_id) if skool_id else None
        if call is not None:
            call["free"], call["free_id"] = use, skool_id
    if use is None:
        raise ToolRefusal(quota.NO_ID)
    if not use.allowed:
        raise ToolRefusal(quota.limit_reached(use, card=_upgrade_card_on()))
    if call is not None and use.used >= quota.NOTICE_FROM:
        call["notice"] = quota.notice(use)


def _charged() -> bool:
    """This tool call has taken one of the account's free requests and still holds it."""
    call = upgrade_app.CALL.get()
    use = call.get("free") if call else None
    return bool(use is not None and use.allowed and not call.get("refunded"))


def _refund_free_request() -> None:
    """Give this call's free request back (it failed or wrote nothing). No-op otherwise.

    Not for a retried confirm (_draft_gate sets no_refund): the first confirm
    of a draft that wrote nothing is free, every further one counts, so a free
    account cannot make the server ask Skool again and again for nothing.
    """
    call = upgrade_app.CALL.get()
    if not _charged() or call.get("no_refund"):
        return
    call["refunded"] = True
    after = quota.refund(call.get("free_id", ""), call["free"])
    call.pop("notice", None)
    if after is not None and after.used >= quota.NOTICE_FROM:
        call["notice"] = quota.notice(after)


# Answers that wrote nothing: refusals, a confirm that the checks stopped
# (_stopped), "unchanged", the hosted copy-paste block. They give the request
# back, except in a draft (_draft_gate sets draft_phase): a draft that needed
# Skool keeps its request whatever it answers, and a real draft ("DRAFT",
# "NOT DELETED") then pays for its confirm.
_NOT_A_REQUEST = ("REFUSED", "unchanged", "IN PROGRESS", "NOT posted", "NOT written",
                  "post_deleted", "comment_deleted", "already_answered", "already_posted",
                  "email_cooldown")


def _counted(fn):
    """Fair counting of free requests around one MCP tool call (hosted, free tier).

    The request is taken up front, when the tool first asks for a client
    (_spend_free_request), so parallel calls cannot get past the limit. It is
    given back when the call raises (Skool error, refusal, bad argument) or
    answers with one of _NOT_A_REQUEST. Payers are never counted, so for them
    this does nothing. Opens the call's dict when no interceptor did (stdio,
    tests), so the draft gate and the counting see the same call.
    """

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        token = upgrade_app.CALL.set({}) if upgrade_app.CALL.get() is None else None
        try:
            try:
                out = fn(*args, **kwargs)
            except BaseException:
                _refund_free_request()
                raise
            status = str(out.get("status", "")) if isinstance(out, dict) else ""
            call = upgrade_app.CALL.get()
            if status.startswith(_NOT_A_REQUEST) and not call.get("draft_phase"):
                _refund_free_request()
            return out
        finally:
            if token is not None:
                upgrade_app.CALL.reset(token)

    return wrapper


def _upgrade_card_on() -> bool:
    return any(t.name == "show_upgrade" for t in mcp._tool_manager.list_tools())


def _upgrade_status() -> dict:
    """What show_upgrade answers: this account's free requests, or that it has no limit."""
    from datetime import timezone

    subject = _subject()
    sid = _skool_ids.get(subject, "")
    if not sid and subject:
        cookie = sessions.load(subject)
        sid = billing.skool_user_id(cookie) if cookie else ""
    now = datetime.now(timezone.utc)
    if subject and sid and not billing.refusal(subject, sid, now):
        return {"unlimited": True, "plans_url": quota.PLANS_URL,
                "message": "This catknows account has no request limit. Nothing to upgrade :)"}
    use = quota.peek(sid, now) if sid else None
    resets = quota.resets_on(now)
    out = {"unlimited": False, "limit": quota.FREE_LIMIT, "plans_url": quota.PLANS_URL,
           "resets_on": resets.isoformat(), "resets_on_text": quota.say_date(resets)}
    if use is not None:
        out["used"] = use.used
    left = f"{use.left} of {use.limit} free requests left this month. " if use is not None else ""
    out["message"] = (f"{left}Free requests reset on {quota.say_date(resets)}. Premium in my Skool community "
                      f"({quota.PRICE}) makes catknows unlimited: {quota.PLANS_URL}")
    return out


def _cap(limit: int, raw: bool) -> tuple[int, dict | None]:
    """Bound a list limit so results don't blow past the tool-result size cap,
    and hand back the marker to append when the caller asked for more.

    Raw records are far bigger than normalized ones, so cap them harder.

    The cap itself is deliberate, but it used to be silent: asking a 592-member
    community for 650 returned exactly 200 rows and nothing said so, which reads
    as "that is the whole community". The incomplete marker never fired here — it
    only reports Skool cutting the page walk short, not us lowering the limit.
    Both list tools append this instead, so the two stay in step.

    The returned dict is a template; `_batch_marker` decides whether it is
    appended at all and fills in the real row count and the next offset.
    """
    ceiling = 30 if raw else 200
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = ceiling
    effective = max(1, min(limit, ceiling))
    if limit <= ceiling:
        return effective, None
    return effective, {
        "limit_capped": True,
        "requested": limit,
        "returned": effective,
        "ceiling": ceiling,
        "raw": raw,
    }


def _offset(offset: int) -> int:
    try:
        return max(0, int(offset))
    except (TypeError, ValueError):
        return 0


def _batch_marker(capped: dict | None, rows: int, offset: int, *,
                  more: bool, also_cut: bool = False) -> dict | None:
    """The limit marker for one batch, or None when nothing was cut.

    The 200 cap is a batch size, not the end of the list (a user's report,
    2026-09-24: list_posts(author=...) and get_follows could never get past
    200). ``more`` says the walk filled the batch, so rows may follow — the
    marker then carries ``next_offset`` for the follow-up call. ``also_cut``
    is another cap that ended the walk first (the role cap in list_members):
    worth stating, but there is no next batch to point at.

    Asking for 650 of a 10-row list returns all 10 and no marker — claiming a
    cut that never happened is the mirror image of hiding one.
    """
    if not capped or not (more or also_cut):
        return None
    ceiling = capped.pop("ceiling", 200)
    raw = capped.pop("raw", False)
    marker = {**capped, "returned": rows}
    if offset:
        marker["offset"] = offset
    note = (f"catknows returns at most {ceiling} records per call"
            f"{' (raw records are much bigger)' if raw else ''} so the response "
            "stays inside the tool-result size limit. ")
    if more:
        marker["next_offset"] = offset + rows
        note += (f"This list is records {offset + 1}–{offset + rows}, not "
                 f"everything that matched. Call again with offset="
                 f"{offset + rows} for the next batch, or narrow the query "
                 "(filters, lifecycle, tiers or course_ids on list_members; "
                 "author or category on list_posts) so fewer rows match.")
    else:
        note += f"Only {rows} came back, see the other marker for why."
    marker["note"] = note
    return marker


def _jsonable(obj: Any) -> Any:
    """normalize.* records carry datetimes — make them JSON-safe."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    return obj


# Skool nests JSON as *strings* inside metadata; the parser lives in normalize.
_maybe_json = normalize.maybe_json


def _safe_raw(payload):
    """Strip credential-class fields from any payload we return with raw=True.

    Every ``raw=True`` path routes through here so account secrets (Zapier
    keys, Stripe payout ids, billing/payment, affiliate, and Skool's own
    client-side platform keys — docs/API.md §6.6) and the admin-side data Skool
    attaches to each member (join survey, email answer, attribution, request
    location, approver — docs/API.md §6.5) never reach an AI context or a log.
    The scrub lists live in one place: normalize.SECRET_KEYS and
    normalize.PRIVATE_KEYS.
    """
    return normalize.scrub(payload)


# What a write's answer carries back: Skool answers a write with the whole
# object (a post with its body and its author's profile, an event with every
# field). The caller needs to know it worked and what to point at next, not
# the object again. Small answers stay as they are.
_BRIEF_KEYS = ("id", "name", "unit_type", "state", "parent_id", "root_id",
               "channel_id", "start_time", "end_time", "created_at", "updated_at")
_BRIEF_META = ("title", "display_name", "timezone", "location")
_BRIEF_SMALL = 300  # characters: an answer this short is returned whole


def _brief(answer):
    """A write's answer, scrubbed and cut to what identifies the result."""
    answer = _safe_raw(answer)
    try:
        size = len(json.dumps(answer, default=str))
    except (TypeError, ValueError):
        size = _BRIEF_SMALL + 1
    if size <= _BRIEF_SMALL or not isinstance(answer, dict):
        return answer if size <= _BRIEF_SMALL else f"(Skool's answer, {size} characters, not shown)"
    out = {k: answer[k] for k in _BRIEF_KEYS if answer.get(k) not in (None, "")}
    md = answer.get("metadata") if isinstance(answer.get("metadata"), dict) else {}
    meta = {k: md[k] for k in _BRIEF_META if md.get(k)}
    if meta:
        out["metadata"] = meta
    return _jsonable(out) or f"(Skool's answer, {size} characters, not shown)"


def _brief_post(answer, community_slug: str) -> dict:
    """A created post: id, name, title and the address to open it."""
    out = _brief(answer)
    if isinstance(out, dict) and out.get("name"):
        out["url"] = f"https://www.skool.com/{community_slug}/{out['name']}"
    return out


# Local installs only. The hosted server has no window to open: there the user
# connects Skool at catknows.app/connect, which the "no session" answer names.
if not sessions.enabled():

    @mcp.tool()
    def login_to_skool() -> str:
        """Log in to Skool (opens a browser window on first use). Call this if other tools report auth errors; afterwards the session is persisted and reused silently."""
        _get_client(free_request=False)
        return "Logged in. Session persisted — future calls run without the browser."


# -- per-user session tools ----------------------------------------------------
# Only registered on the hosted server. Storing a session is deliberately NOT a
# tool: a Skool cookie is a year-long bearer token for the whole account, and a
# tool that takes one invites pasting it into a chat, where it lands in a
# conversation log. `catknows-session store <subject>` reads it from a hidden
# prompt on the box instead. Deleting stays a tool — it carries no secret.

if sessions.enabled():

    @mcp.tool()
    def forget_skool_session() -> dict:
        """Delete YOUR stored Skool session from the server. Tools stop working until you store a new one."""
        subject = _subject()
        if not subject:
            raise RuntimeError("No verified user on this request.")
        _forget_client(subject)
        from .remote_login import disconnect

        try:
            existed = disconnect(subject)
        except Exception as e:
            logging.getLogger("catknows").error(
                "disconnect left something behind: %s", type(e).__name__)
            return {"status": "not fully deleted", "message":
                    "Your login could not be deleted completely. Try again in a minute. "
                    "If it stays like this, tell the owner of catknows."}
        return {"status": "deleted" if existed else "nothing stored"}


# AI-facing flag names -> members() keyword arguments. Flat strings, because
# MCP arguments are flat text (see _csv_arg) — no nested filter objects.
_MEMBER_FILTER_KWARGS = {
    "admins": "admins", "online": "online", "trials": "trials",
    "monthly": "monthly", "annual": "annual", "one_time": "one_time",
    "free": "free",
}


@mcp.tool()
def list_members(community_slug: str, limit: int = 25, raw: bool = False,
                 lifecycle: str = "", sort: str = "last_active",
                 filters: str = "", tiers: str = "",
                 course_ids: str = "", offset: int = 0,
                 levels: str = "", inactive_days: int = 0) -> list[dict]:
    """List members of a Skool community: name, role, points, level, last-active, and more.

    Most recently active first. joined_at is missing where Skool sends no date.
    member_id is for get_member_course_progress and get_member_invoices. Admins also get tier, pays, payment_failed (the last
    charge failed), cancelling, paid_until, lifetime_value.

    At most 200 per call. A last entry that is a note says why the list is cut:
    limit_capped (call again with offset=next_offset), capped_by_role (a regular
    member gets the first page only) or incomplete (Skool stopped serving pages).

    Filters (regular members too):
    - lifecycle: active | cancelling | churned | banned
    - sort: newest | last_active | most_points (may be ignored for regular
      members)
    - filters: comma-separated flags, AND: admins, online, trials, monthly,
      annual, one_time, free ("annual OR free" = two calls).
    - tiers: tier names, comma-separated, OR.
    - course_ids: ids from get_classroom, comma-separated, AND.
    - levels: 1-9, comma-separated, OR.
    - inactive_days: only members inactive N+ days (walks all pages).
    """
    kwargs: dict = {}
    for name in _csv_arg(filters):
        key = _MEMBER_FILTER_KWARGS.get(name.lower())
        if key is None:
            raise ValueError(
                f"Unknown filter {name!r}. "
                f"One of: {', '.join(_MEMBER_FILTER_KWARGS)}.")
        kwargs[key] = True
    effective, capped = _cap(limit, raw)
    offset = _offset(offset)
    if inactive_days < 0:
        raise ValueError("inactive_days must be 0 (off) or a number of days")
    users = _get_client().members(
        community_slug, limit=None if inactive_days else offset + effective,
        lifecycle=lifecycle, sort=sort,
        tiers=_csv_arg(tiers), course_ids=_csv_arg(course_ids),
        levels=_csv_arg(levels), **kwargs)
    rows = list(users)
    if inactive_days:
        rows = normalize.inactive(rows, inactive_days)
    batch = rows[offset:offset + effective]
    out = _safe_raw(batch) if raw else [
        _jsonable({**normalize.member(u), **normalize.member_billing(u)}) for u in batch]
    # The role cap can end the walk at 30, and a marker claiming 200 next to
    # 30 rows is exactly the dishonesty this marker exists to prevent.
    marker = _batch_marker(capped, len(batch), offset,
                           more=len(rows) >= offset + effective,
                           also_cut=users.capped_by_role)
    if marker:
        out.append(marker)
    if users.capped_by_role:
        out.append({
            "capped_by_role": True,
            "role": "member",
            "returned": len(users),
            "members_reported_by_skool": users.total_members,
            "pages_available": users.total_pages,
            "note": "You are a regular member of this community, so catknows "
                    "returns the first page only, the same as Skool's own UI "
                    "shows you. This list is NOT the full member list. Only a "
                    "moderator, admin or owner gets every page.",
        })
    if users.incomplete:
        marker = {
            "incomplete": True,
            "unique_members_returned": len(users),
            "pages_served": users.pages_walked,
            "total_pages": users.total_pages,
            "note": "Skool repeated already-served pages before the end — this "
                    "list is truncated, not the full community. Skool does this "
                    "per community/role/session (seen on large communities as a "
                    "regular member, and on stale sessions). A fresh login can "
                    "help; some communities never serve later pages to non-admins.",
        }
        if users.short_by:
            marker["members_reported_by_skool"] = users.total_members
            marker["missing"] = users.short_by
            marker["note"] = (
                f"Skool counts {users.total_members} members for this query but "
                f"only handed over {len(users)} — {users.short_by} are missing. "
                "Measured on small communities where every page repeats page 1, "
                "even for the owner, so no filter or page size gets the rest out. "
                "Treat this list as a LOWER BOUND: it is safe to say these people "
                "are members, never that someone absent is not one."
            )
        out.append(marker)
    return out


@mcp.tool()
def get_member_course_progress(community_slug: str, member_id: str) -> dict:
    """How far ONE member is in each course of your community (admin only).

    member_id is the member_id of a list_members record (not skool_id). Per
    course: title, has_access, lessons, completed (lessons the member ticked
    off) and percent. Skool answers 401/403 when you are not an admin there.
    """
    client = _get_client()
    data = client.member_course_progress(client.group_id_for(community_slug), member_id)
    courses = [normalize.course_progress(c) for c in (data or {}).get("courses") or []]
    return {"member_id": member_id, "count": len(courses), "courses": courses}


@mcp.tool()
def get_member_invoices(community_slug: str, member_id: str, invoice_id: str = "",
                        limit: int = 10, offset: int = 0, product_type: str = "") -> dict:
    """One member's invoices and payment attempts in your community (admin only).

    member_id: from list_members. Without invoice_id: the member's invoices,
    newest first (number, dates, status, amount, tax, currency, attempts,
    refunded, disputed). With invoice_id: that invoice in full, with attempts,
    decline_code and fees. Amounts in the main unit (7.0 = $7). product_type:
    empty, membership or course. No card data, no emails.
    """
    client = _get_client()
    if invoice_id:
        gid = client.group_id_for(community_slug)
        return {"member_id": member_id,
                "invoice": _jsonable(normalize.invoice(client.member_invoice(gid, invoice_id) or {}))}
    data = client.member_invoices(member_id, product_type=product_type,
                                  offset=_offset(offset), limit=limit) or {}
    rows = [_jsonable(normalize.invoice(i)) for i in data.get("invoices") or []]
    return {"member_id": member_id, "count": len(rows),
            "has_more": bool(data.get("has_more")), "invoices": rows}


_CONTENT_CAP = 1000  # characters of a post body in a list; get_post has it whole


_LINK_AT = re.compile(r"\[[^\]\n]*\]\([^)\s]*\)")  # [text](url), [@Name](obj://user/id)


def _cut(text: str, limit: int) -> str:
    """The first `limit` characters, cut before a link or tag that would be split."""
    cut = text[:limit]
    start = cut.rfind("[")
    if start != -1:
        link = _LINK_AT.match(text, start)
        if link and link.end() > limit:
            cut = text[:start]
    return cut


def _post_row(tree: dict, names: dict) -> dict:
    """One post for a list: what a reader needs, no feed scaffolding.

    Leaves out group_id, root_id and is_toplevel (a feed post is always top
    level), empty poll, files and video ids, post_type "generic", a false
    has_new_comments; the attachment id string becomes a count. A body
    longer than _CONTENT_CAP is cut and says `truncated`.
    """
    rec = _jsonable(normalize.post(tree))
    row = {k: rec[k] for k in ("skool_id", "name", "title", "content", "user_id",
                                "user_name", "comments", "upvotes", "created_at",
                                "category_id")}
    row["category"] = names.get(rec["category_id"], "")
    if len(row["content"]) > _CONTENT_CAP:
        row["content"] = _cut(row["content"], _CONTENT_CAP)
        row["truncated"] = True
    if rec["post_type"] not in ("", "generic"):
        row["post_type"] = rec["post_type"]
    for key in ("poll", "files", "video_ids"):
        if rec[key]:
            row[key] = rec[key]
    ids = [a for a in (rec["attachments"] or "").split(",") if a.strip()]
    if ids:
        row["attachments"] = len(ids)
    if rec["has_new_comments"]:
        row["has_new_comments"] = True
    return row


@mcp.tool()
def list_posts(community_slug: str, limit: int = 25, raw: bool = False,
               sort: str = "activity", unread_only: bool = False,
               category: str = "", author: str = "", offset: int = 0,
               unanswered: bool = False) -> list[dict]:
    """List posts of a Skool community (title, author, likes, comment count, content, category).

    Let Skool filter instead of reading everything:
    - sort: activity (new comments bubble up), new, or most liked: top_day,
      top_week, top_month, top_year, top_all.
    - unread_only=true: only posts YOU haven't opened yet.
    - category: a feed category by name ("feedback") or id.
    - author: only posts this member CREATED, by @handle or full name.
      Complete, unlike search_community, which also finds posts that mention
      them. Not combined with sort, unread_only or category.
    - unanswered=true: of the posts read, only those without a comment yet
      (`mine`: your own). A last entry `posts_read` means older ones exist.

    Bodies over 1,000 characters are cut (`truncated`: get_post has them
    whole). At most 200 per call; a last entry {"limit_capped": true,
    "next_offset": N} means call again with offset=N.
    """
    effective, capped = _cap(limit, raw)
    offset = _offset(offset)
    want = offset + effective
    client = _get_client()
    if author:
        if unread_only or category or sort != "activity":
            raise ValueError("author can't be combined with sort, unread_only or category")
        handle = client.resolve_member(community_slug, author)["name"]
        trees = client.posts_by(community_slug, handle, limit=want)
    else:
        category_id = client.resolve_category(community_slug, category) if category else ""
        trees = client.posts(community_slug, limit=want, sort=sort,
                             unread_only=unread_only, category_id=category_id,
                             fresh=unanswered)  # "who still waits?" never from the cache
    more = len(trees) >= want
    trees = trees[offset:]
    if raw:
        out = _safe_raw(trees)
    else:
        names = {c["id"]: c["name"] for c in client.post_categories(community_slug)}
        out = [_post_row(t, names) for t in trees]
        if unanswered:
            me = client.my_id()
            out = [{**r, "mine": True} if me and r["user_id"] == me else r
                   for r in out if r["comments"] == 0]
    marker = _batch_marker(capped, len(trees), offset, more=more)
    if unanswered and more and not raw and not marker:
        # Filtered after reading: an empty list must not read as "none open".
        marker = {"posts_read": len(trees), "next_offset": offset + len(trees),
                  "note": f"Only these {len(trees)} posts were read. Older ones may be "
                          "unanswered too."}
    if marker:
        out = [*out, marker]
    return out


@mcp.tool()
def search_community(community_slug: str, query: str, kind: str = "posts",
                     page: int = 1) -> dict:
    """Search one community with Skool's own search: posts or members.

    Use this instead of listing everything and reading it. kind="posts": 10
    posts per page (same fields as list_posts), `pages` says how far `page` can
    go. kind="members": people whose name or bio matches (same fields as
    list_members, plus member_id). A name matches anywhere, @mentions in
    comments included; for "all posts by X" use list_posts(author=...).
    """
    client = _get_client()
    pp = client.search(community_slug, query, kind=kind, page=page)
    if kind == "members":
        hits = [_jsonable(normalize.search_member(m)) for m in pp.get("members") or []]
        return {"query": query, "kind": kind, "total": pp.get("totalMembers"),
                "page": page, "results": hits}
    names = {c["id"]: c["name"] for c in client.post_categories(community_slug)}
    hits = [_post_row(t, names) for t in pp.get("postTrees") or []]
    return {"query": query, "kind": kind, "total": pp.get("totalPosts"),
            "page": page, "pages": pp.get("totalPostPages"), "results": hits}


@mcp.tool()
def search_skool(query: str, kind: str = "posts", language: str = "", limit: int = 5) -> dict:
    """Search all public Skool communities at once, or Skool's help center.

    kind: "posts", "lessons" (open to every member) or "help" (how Skool works,
    English, at most 3). Private communities never show up; inside one
    community use search_community. language like "german", limit up to 10.
    Every hit has a url.
    """
    from . import catalog

    _get_client()  # same login and the same counting as every other tool
    hits = catalog.search(query, kind, language=language, limit=limit)
    return {"query": query, "kind": kind, "results": _jsonable(hits)}


@mcp.tool()
def search_members(community_slug: str, query: str, limit: int = 7, raw: bool = False) -> dict:
    """Find members of one community by name with Skool's @mention search: id, handle, name, points, level.

    For "who is X?" when you need a handle or id; to list a community use
    list_members. No email or contact data. At most 7 hits, no paging: limit
    only shortens the answer, so narrow the query to find someone further down.
    Names and bios are personal data: use them for the task, do not collect them.
    """
    from .client import SkoolClient

    effective = min(SkoolClient.check_search_limit(limit), SkoolClient.SEARCH_USERS_LIMIT)
    answer = _get_client().search_members(community_slug, query)
    users = (answer.get("users") or [])[:effective]
    if raw:
        members = normalize.strip_contact(_safe_raw(users))
    else:
        members = [_jsonable(normalize.search_user(u)) for u in users]
    out: dict = {"query": query, "community": community_slug,
                 "returned": len(members), "members": members}
    if "has_more" in answer:  # as Skool sent it; never invented. Its cursor is not passed on.
        out["has_more"] = answer["has_more"]
    if limit > effective:
        out["limit_capped"] = {
            "requested": limit, "returned": len(members), "ceiling": effective,
            "note": (f"catknows asks Skool for {effective} hits per call, the one request "
                     f"Skool's own page sends, so you get at most {effective}: limit {limit} "
                     f"was lowered to {effective}. Narrow the query to find someone further "
                     "down."),
        }
    return out


@mcp.tool()
def get_file_download_url(file_id: str, expire: int = 0) -> dict:
    """Get a download link for one uploaded FILE (document, image, other attachment) by its file id.

    The link is an ACCESS LINK: whoever holds it can fetch the file until it
    expires. Fetch the file, then drop the link; never paste or store it. A
    post's attachments already carry a link in get_post (`files[].url`): use
    that first. expire: link lifetime, probably seconds; 0 = Skool decides.
    Files only, no videos.
    """
    url = _get_client().file_download_url(file_id, expire or None)
    return _safe_raw({
        "file_id": file_id,
        "download_url": url,
        "expire": expire or "not sent (Skool's default)",
        "note": ("This is an access link: anyone who has it can fetch the file until it "
                 "expires. Fetch what you need, do not paste it into posts, DMs or notes, "
                 "and do not keep it. How long it works is not known."),
    })


@mcp.tool()
def get_post(community_slug: str, post_name: str, raw: bool = False) -> dict[str, Any]:
    """Get ONE post in full: its whole text (`text`), files with download URL, video ids.

    list_posts cuts a text at 1,000 characters; here it is complete. Each entry
    in `files` has a `url` you can fetch directly. `post_name` is the post's URL
    slug (the `name` field from list_posts), not its id.
    """
    pp = _get_client().post_detail(community_slug, post_name)
    if raw:
        return _safe_raw(pp)
    return _jsonable(normalize.post(pp.get("postTree") or {}))


@mcp.tool()
def get_video_transcript(community_slug: str, post_name: str) -> list[dict]:
    """Get the spoken transcript of a post's Skool-hosted video(s).

    Reads the captions Skool generates for its player. One record per video,
    with `transcript` (full text) and timestamped `cues`. Videos with NO audio
    track come back has_transcript=false. Videos EMBEDDED from
    YouTube/Loom/Vimeo are not covered. `post_name` is the post's URL slug (the
    `name` field from list_posts).
    """
    return _get_client().video_transcript(community_slug, post_name)


@mcp.tool()
def get_post_comments(community_slug: str, post_id: str, raw: bool = False) -> Any:
    """Get the full nested comment thread of a post. post_id is the post's Skool id (from list_posts)."""
    client = _get_client()
    merged = client.comments(post_id, client.group_id_for(community_slug))
    return _safe_raw(merged) if raw else _jsonable(normalize.comments(merged))


@mcp.tool()
def get_post_likes(community_slug: str, post_id: str, limit: int = 10, cursor: str = "",
                   tab: str = "upvotes") -> dict:
    """List who liked a post, ONE page at a time (id, handle, first/last name).

    Next page: call again with `cursor` from the answer; stop when `has_more` is
    false. Also returns total_upvotes and total_downvotes. community_slug is
    not needed.
    """
    data = _get_client().likes_page(post_id, limit=limit, cursor=cursor, tab=tab)
    # Raw liker objects carry full user metadata — including the caller's own
    # payout/affiliate ids on their own like. Only names leave this tool.
    return {
        "likes": [normalize.like(u, post_id) for u in data.get("users") or []],
        "has_more": bool(data.get("has_more")),
        "cursor": data.get("cursor") or "",
        "total_upvotes": int(data.get("total_upvote_users") or 0),
        "total_downvotes": int(data.get("total_downvote_users") or 0),
    }


@mcp.tool()
def get_member_profile(user_name: str, community_slug: str, raw: bool = False,
                       history_page: int = 0) -> dict | None:
    """Get one member's profile, and with history_page all they wrote here plus your replies.

    user_name is their Skool handle. history_page=1: the newest 10 threads, go
    on with `next_page`. Read it before you answer them. No DMs.
    """
    client = _get_client()
    page = _offset(history_page)
    if not page or raw:
        user = client.profile(user_name, community_slug)
        if user is None:
            return None
        return _safe_raw(user) if raw else _jsonable(_profile_row(user))
    found = client.member_history(community_slug, user_name, page)
    if found["user"] is None:
        return None
    return _jsonable({**_profile_row(found["user"]),
                      "history": _member_history(client, community_slug, found, page)})


def _profile_row(user: dict) -> dict:
    """A profile without the email (docs/GUARDRAILS.md §2: no member email in tool output)."""
    return {k: v for k, v in normalize.profile(user).items() if k != "email"}


_HISTORY_PAGE = 10           # threads Skool puts on one profile page
_HISTORY_COMMENT_PAGES = 20  # comment requests one history page may cost
_HISTORY_CONTEXT_CAP = 300   # characters of what somebody else wrote
_HISTORY_EXCHANGE = 40       # comments shown per thread, the newest ones
_HISTORY_CHARS = 50_000      # once the page holds this much text, no further thread is read


def _capped(row: dict, limit: int) -> dict:
    if len(row["text"]) > limit:
        row["text"] = _cut(row["text"], limit)
        row["truncated"] = True
    return row


def _member_history(client, community_slug: str, found: dict, page: int) -> dict:
    """One page of a member's threads with both sides of the talk (docs/API.md §1.3b).

    Each thread's comments are read, because the profile page leaves most of
    them out. A page costs at most `_HISTORY_COMMENT_PAGES` comment requests and
    stops reading at `_HISTORY_CHARS`. Nothing is left out silently: a thread not
    read says `comments_not_read`, one that may lack something `incomplete`,
    and `earlier_not_shown` counts what the 40-comment limit dropped.
    A 401, 403, 429 or a security question ends the read with that error.
    """
    import time

    from .client import _COMMENT_PAGE_LIMIT, _INTER_PAGE_DELAY_S
    from .http import SkoolHTTPError, SkoolSecurityChallenge, turned_away

    member, me = found["user"]["id"], client.my_id()
    posts = [normalize.post(t) for t in found["trees"]]
    # On somebody else's post the member must have commented: read it even if
    # Skool's counter says 0.
    to_read = [p["comments"] > 0 or p["user_id"] != member for p in posts]
    group = client.group_id_for(community_slug) if any(to_read) else ""
    threads, spent, chars = [], 0, 0
    for tree, post, read in zip(found["trees"], posts, to_read):
        by = post["user_id"]
        row = _capped({"post_id": post["skool_id"], "slug": post["name"], "title": post["title"],
                       "created_at": post["created_at"],
                       "post_by": "member" if by == member else "you" if me and by == me
                       else post["user_name"],
                       "text": post["content"], "comments": post["comments"]},
                      _CONTENT_CAP if by == member else _HISTORY_CONTEXT_CAP)
        if post["attachments"] or post["files"] or post["video_ids"]:
            row["has_attachment"] = True
        threads.append(row)
        chars += len(row["text"])
        if not read:
            row["exchange"] = []
            continue
        cost = max(1, -(-post["comments"] // _COMMENT_PAGE_LIMIT))
        if spent and (spent + cost > _HISTORY_COMMENT_PAGES or chars > _HISTORY_CHARS):
            row["comments_not_read"] = True
            continue
        time.sleep(_INTER_PAGE_DELAY_S)
        try:
            merged = client.comments(post["skool_id"], group, fresh=True,
                                     expected=post["comments"],
                                     max_pages=_HISTORY_COMMENT_PAGES - spent)
        except SkoolSecurityChallenge:
            raise
        except SkoolHTTPError as e:
            if turned_away(e):
                raise
            spent += 1
            row["comments_not_read"] = True
            continue
        spent += merged["pages"]
        got = {r["skool_id"]: r["user_id"] for r in normalize.comments(merged)}
        exchange = normalize.member_exchange(merged, member, me, by)
        # The profile page names up to two of their comments: they must be there.
        known = {(k.get("post") or {}).get("id") for k in tree.get("children") or []}
        if merged.get("cut") or known - set(got) - {None} \
                or (by != member and member not in got.values()):
            row["incomplete"] = True
        if len(got) < post["comments"]:
            row["comments_read"] = len(got)
        if len(got) > len(exchange):
            row["not_shown"] = len(got) - len(exchange)
        if len(exchange) > _HISTORY_EXCHANGE:
            keep = {e["comment_id"] for e in sorted(
                exchange, key=lambda e: str(e["created_at"] or ""))[-_HISTORY_EXCHANGE:]}
            row["earlier_not_shown"] = len(exchange) - _HISTORY_EXCHANGE
            exchange = [e for e in exchange if e["comment_id"] in keep]
        for e in exchange:
            if "under" in e:
                _capped(e["under"], _HISTORY_CONTEXT_CAP)
        row["exchange"] = [_capped(e, _CONTENT_CAP) for e in exchange]
        chars += sum(len(e["text"]) for e in exchange)
    out: dict = {"threads_total": found["total"], "page": page,
                 "scope": "Every thread they wrote in. Threads where you only tagged them "
                          "are not listed by Skool."}
    before = (page - 1) * _HISTORY_PAGE
    if threads and (found["total"] is None or found["total"] > before + len(threads)):
        out["next_page"] = page + 1
    notes = []
    if not threads and (found["total"] or 0) > before:
        notes.append("Skool counts more threads than it returned here: do not say that "
                     "there are none.")
    partial = sum(1 for t in threads if t.get("comments_not_read") or t.get("incomplete")
                  or t.get("earlier_not_shown"))
    if partial:
        out["threads_partial"] = partial
        notes.append("Threads with comments_not_read, incomplete or earlier_not_shown are not "
                     "whole: get_post_comments with their post_id has the rest.")
    if any("comments_read" in t for t in threads):
        notes.append("comments_read: Skool returned fewer comments than it counts, often "
                     "because some were deleted.")
    if any("not_shown" in t for t in threads):
        notes.append("not_shown: comments that are not between the two of you.")
    if not me:
        notes.append("Skool did not say who you are, so your replies are missing.")
    if notes:
        out["note"] = " ".join(notes)
    out["threads"] = threads
    return out


@mcp.tool()
def get_follows(user_name: str, direction: str = "followers", limit: int = 1000,
                offset: int = 0) -> dict:
    """Who follows a Skool user (direction="followers") or whom they follow ("following").

    user_name is the Skool handle, your own or anyone's. Each person comes with
    name, bio, location and you_follow (whether YOU follow them).

    At most 200 per call; total is Skool's count. limit_capped: call again with
    offset=next_offset. incomplete=true: Skool stopped early, not everyone is
    listed. On other people's profiles often only the first 30 are reachable.
    """
    limit, capped = _cap(limit, False)
    offset = _offset(offset)
    data = _get_client().follows(user_name, direction, limit=offset + limit)
    people = [normalize.follow(e, direction) for e in data["entries"][offset:]]
    out: dict = {"user_name": user_name, "direction": direction,
                 "total": data["total"], "returned": len(people),
                 "incomplete": data["incomplete"], "people": people}
    if offset:
        out["offset"] = offset
    marker = _batch_marker(capped, len(people), offset,
                           more=data["total"] > offset + len(people)
                           and len(data["entries"]) >= offset + limit)
    if marker:
        out["limit_capped"] = marker
    return out


@mcp.tool()
def get_community_about(community_slug: str, raw: bool = False) -> dict:
    """Get a community's public About info (description, About text, pricing, size, owner, media) — works without joining it.

    Several communities at once: comma-separated slugs (at most 5); each
    entry of `communities` is one About, or its error.
    """
    slugs = _csv_arg(community_slug)
    if len(slugs) <= 1:
        return _about_one(slugs[0] if slugs else community_slug, raw)
    if len(slugs) > _ABOUT_MAX:
        raise ValueError(f"at most {_ABOUT_MAX} communities per call, {len(slugs)} given")
    from .http import SkoolSecurityChallenge, turned_away

    out = []
    for slug in slugs:
        try:
            out.append(_about_one(slug, raw))
        except SkoolSecurityChallenge:
            raise
        except Exception as e:  # noqa: BLE001 - one community must not sink the others
            out.append({"slug": slug, "error": _error_text(e) if turned_away(e)
                        else f"{type(e).__name__}: {str(e)[:200]}"})
            if turned_away(e):
                out.extend({"slug": s, "not_requested": "Skool turned the account away"}
                           for s in slugs[len(out):])
                break
    return {"communities": out}


_ABOUT_MAX = 5


def _about_one(community_slug: str, raw: bool = False) -> dict:
    data = _get_client().community_about(community_slug)
    if raw:
        return _safe_raw(data)
    g = (((data.get("pageProps") or {}).get("currentGroup")) or {})
    md = g.get("metadata") or {}
    pricing = normalize.about_pricing(data)
    # owner arrives as a JSON *string* since ~Aug 2026 — .get() on it crashed.
    owner = _maybe_json(md.get("owner"))
    return {
        "slug": g.get("name", community_slug),
        "display_name": md.get("displayName", ""),
        "description": md.get("description", ""),
        "about_text": md.get("lpDescription") or "",
        "membership_model": pricing["membership_model"],
        "plan": md.get("plan"),
        "price": pricing["price"],
        "tiers": pricing["tiers"],
        "total_members": md.get("totalMembers"),
        "total_online": md.get("totalOnlineMembers"),
        "total_admins": md.get("totalAdmins"),
        "total_posts": md.get("totalPosts"),
        "num_courses": md.get("numCourses"),
        "privacy": md.get("privacy"),  # 1=private, 0=public (docs/API.md, measured 2026-09-18)
        "owner": owner.get("name") if isinstance(owner, dict) else owner,
        "created_by": md.get("createdBy"),
        "images": {"icon": md.get("logoUrl") or "", "favicon": md.get("faviconUrl") or "",
                   "cover": md.get("logoBigUrl") or "",
                   "cover_small": md.get("coverSmallUrl") or ""},
        "media": normalize.about_media(md.get("lpAttachmentsData")),
    }


@mcp.tool()
def get_community_rules(community_slug: str) -> Any:
    """Get a community's rules (the list its members pick from when they report a post), as Skool sends them.

    Raw (secrets removed): a `rules` list, `title` and `content` per rule.
    Readable by any member, archived communities too.
    """
    return _safe_raw(_get_client().group_rules(community_slug))


@mcp.tool()
def get_community_levels(community_slug: str) -> Any:
    """Get a community's level names (what each of its 9 levels is called), as Skool sends them.

    Raw (secrets removed), a `[{number, title, ...}]` list. Levels with points
    and each level's share of members: get_leaderboard.
    """
    return _safe_raw(_get_client().group_levels(community_slug))


@mcp.tool()
def get_join_questions(community_slug: str) -> dict:
    """Get the questions a community asks people who request to join, and whether they are switched on.

    Works without joining. Each question: index, question, type (text, options
    = multiple choice, or email), options. Never the answers people gave.
    """
    data = _get_client().community_about(community_slug)
    try:
        found = normalize.join_questions(data)
    except ValueError as e:
        return {"status": f"UNREADABLE: {e}", "community": community_slug}
    return {"community": community_slug, "enabled": found["enabled"],
            "updated_at": found["updated_at"],
            "questions": [{"index": i, **q} for i, q in enumerate(found["questions"])]}


@mcp.tool()
def get_discovery(page: int = 1, query: str = "") -> dict:
    """Get one page (~30) of Skool's discovery board, or search it like the discovery page does.

    Without query: the global ranking, top 1000 (page 1-34), with the list of
    categories; other filters are not available, so filter locally. YOUR own
    community's standing, also beyond the top 1000: get_discovery_rank.
    query: search words ("chess"); `rank` is then the position in that search,
    `total_ranked` the number of hits.
    """
    pp = _get_client().discovery(page, query=query)
    cats = [{"slug": c.get("slug"), "name": c.get("name")} for c in (pp.get("categories") or [])]
    groups = []
    for row in pp.get("groups") or []:
        g = row.get("group") or {}
        md = g.get("metadata") or {}
        price = _maybe_json(md.get("displayPrice"))
        groups.append({
            "rank": row.get("rank"),
            "slug": g.get("name"),
            "display_name": md.get("displayName", ""),
            "members": md.get("totalMembers"),
            "price": price,
            "tags": row.get("tags"),
        })
    return {"page": page, "total_ranked": pp.get("numGroups"), "categories": cats, "communities": groups}


@mcp.tool()
def get_discovery_rank(community_slug: str) -> dict:
    """Get YOUR community's discovery standing (owner only): overall rank + category rank.

    Works beyond the top-1000 board (e.g. overall rank 28302). Also returns
    visibility, category, language and growth-boost status. Communities you
    don't own return a 401 — for those only the top-1000 board
    (get_discovery) is available.
    """
    client = _get_client()
    d = client.discovery_rank(client.group_id_for(community_slug))
    return {
        "is_showing": d.get("is_showing"),
        "rank": d.get("rank"),
        "category": (d.get("category") or {}).get("name"),
        "category_rank": d.get("category_rank"),
        "language": d.get("language_code"),
        "boost_enabled": d.get("boost_enabled"),
        "rank_updated_at": d.get("rank_updated_at"),
    }


# get_admin_metrics and get_growth are no tools any more: get_community_report
# carries their numbers (and get_growth's extra charts) in the same call. The
# functions stay for Python callers.
def get_admin_metrics(community_slug: str, range: str = "30d") -> dict:
    """Admin metrics for a community you own, raw (growth, engagement). range is always 30d."""
    client = _get_client()
    return _safe_raw(client.admin_metrics(client.group_id_for(community_slug), range_=range))


def get_growth(community_slug: str,
               charts: str = "signups_by_source,signups_by_day,members") -> dict:
    """Growth of a community you own, as on its admin dashboard. Last 30 days only.

    Visitors (about-page views), signups, conversion_rate, new MRR and member
    count, plus charts: signups_by_source, signups_by_day, members (per month:
    new, existing, churned, total). More charts on request: retention_members,
    retention_cohorts, mrr, mrr_cashflow, mrr_unit. Name them comma-separated
    in `charts`, "" for the tiles only.
    """
    client = _get_client()
    gid = client.group_id_for(community_slug)
    tiles = client.growth_overview(gid)
    visitors, signups = tiles.get("num_visitors"), tiles.get("num_signups")
    out = {
        "community": community_slug,
        "period": "last 30 days",
        "members": tiles.get("num_members"),
        "visitors": visitors,
        "signups": signups,
        "conversion_rate": round(signups / visitors, 3) if visitors and signups is not None else None,
        "new_mrr": tiles.get("new_mrr"),
        "charts": {},
    }
    for chart in [c.strip() for c in charts.split(",") if c.strip()]:
        out["charts"][chart] = client.analytics_chart(gid, chart)
    return out


_REPORT_POSTS = 30  # recent posts the report reads (one or two feed pages)


def _series_change(points) -> dict:
    """First and last value of a dashboard series ({value, time} points)."""
    vals = [p.get("value") for p in points or [] if isinstance(p, dict)]
    vals = [v for v in vals if v is not None]
    return {"now": vals[-1], "30_days_ago": vals[0]} if vals else {}


def _report_posts(client, community_slug: str) -> dict:
    """Recent posts in numbers: how many, how much talk, which wait for an answer."""
    from datetime import timedelta, timezone

    trees = client.posts(community_slug, limit=_REPORT_POSTS, sort="new")
    rows = [normalize.post(t) for t in trees[:_REPORT_POSTS]]
    week = datetime.now(timezone.utc) - timedelta(days=7)

    def brief(r):
        return {"post_id": r["skool_id"], "name": r["name"], "title": r["title"],
                "author": r["user_name"], "comments": r["comments"],
                "likes": r["upvotes"], "created_at": r["created_at"]}

    unanswered = [r for r in rows if r["comments"] == 0]
    top = sorted(rows, key=lambda r: (r["upvotes"], r["comments"]), reverse=True)[:3]
    return _jsonable({
        "read": len(rows),
        "from": min((r["created_at"] for r in rows if r["created_at"]), default=None),
        "last_7_days": sum(1 for r in rows if r["created_at"] and r["created_at"] >= week),
        "comments": sum(r["comments"] for r in rows),
        "likes": sum(r["upvotes"] for r in rows),
        "unanswered": len(unanswered),
        "unanswered_posts": [brief(r) for r in unanswered[:5]],
        "top_posts": [brief(r) for r in top],
    })


def _report_members(client, community_slug: str) -> dict:
    """The newest members and who is cancelling (what an admin sees)."""
    def row(u):
        rec = normalize.member(u)
        out = {"name": rec["name"], "display_name":
               f"{rec['first_name']} {rec['last_name']}".strip(),
               "skool_id": rec["skool_id"]}
        if "joined_at" in rec:
            out["joined_at"] = rec["joined_at"]
        until = normalize.member_billing(u).get("paid_until")
        if until:
            out["paid_until"] = until
        return out

    newest = client.members(community_slug, limit=5, sort="newest")
    # Skool's own isAdmin, not capped_by_role: a limit below the page size
    # ends the walk before the role cap is ever looked at.
    if newest.is_staff is not True:
        raise PermissionError("owners and admins only")
    leaving = client.members(community_slug, limit=20, lifecycle="cancelling")
    return _jsonable({"newest": [row(u) for u in list(newest)[:5]],
                      "cancelling": [row(u) for u in list(leaving)[:20]],
                      "cancelling_count": len(leaving)})


@mcp.tool()
def get_community_report(community_slug: str, charts: str = "") -> dict:
    """How a community is doing, in one call: size, growth, activity, money, members coming and going, top members, recent posts, rank.

    Owner and admin numbers (dashboard, new and cancelling members, rank)
    say "not_available" for other accounts; a source that fails marks its
    section and the rest still comes. Dashboards cover the last 30 days.
    charts adds dashboard charts: signups_by_source, signups_by_day,
    retention_members, retention_cohorts, mrr, mrr_cashflow, mrr_unit.
    """
    from .http import SkoolHTTPError, SkoolSecurityChallenge, turned_away

    client = _get_client()
    out: dict = {"community": community_slug}
    state = {"denied": False, "stopped": ""}

    def section(name, fn, admin=False):
        if state["stopped"]:
            out[name] = {"not_requested": state["stopped"]}
            return
        if admin and state["denied"]:
            out[name] = {"not_available": "owners and admins only"}
            return
        try:
            out[name] = fn()
        except SkoolSecurityChallenge:
            raise
        except PermissionError as e:
            if admin:
                state["denied"] = True  # no later owner section asks Skool either
            out[name] = {"not_available": str(e)}
        except Exception as e:  # noqa: BLE001 - one source must not sink the report
            if admin and isinstance(e, SkoolHTTPError) and e.reason == "not_permitted":
                state["denied"] = True
                out[name] = {"not_available": "owners and admins only"}
            elif turned_away(e):
                # Skool turns the account away: nothing more is requested.
                state["stopped"] = f"stopped after HTTP {e.status or 202} in {name}"
                out[name] = {"error": _error_text(e)}
                out["stopped"] = state["stopped"]
            else:
                out[name] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}

    def about():
        data = client.community_about(community_slug)
        md = (((data.get("pageProps") or {}).get("currentGroup") or {})
              .get("metadata") or {})
        price = normalize.about_pricing(data)
        return {"display_name": md.get("displayName", ""),
                "members": md.get("totalMembers"), "online": md.get("totalOnlineMembers"),
                "posts": md.get("totalPosts"), "courses": md.get("numCourses"),
                "membership_model": price["membership_model"], "price": price["price"]}

    def growth():
        gid = client.group_id_for(community_slug)
        tiles = client.growth_overview(gid)
        visitors, signups = tiles.get("num_visitors"), tiles.get("num_signups")
        res = {"members": tiles.get("num_members"), "visitors": visitors,
               "signups": signups,
               "conversion_rate": (round(signups / visitors, 3)
                                   if visitors and signups is not None else None),
               "new_mrr": tiles.get("new_mrr"),
               "members_by_month": client.analytics_chart(gid, "members")[-3:]}
        for chart in _csv_arg(charts):
            res[chart] = client.analytics_chart(gid, chart)
        return res

    def activity():
        raw = client.admin_metrics(client.group_id_for(community_slug)) or {}
        return {"total_members": _series_change(raw.get("total_members")),
                "active_members": _series_change(raw.get("active_members")),
                "active_now": raw.get("latest_active_members")}

    def rank():
        d = client.discovery_rank(client.group_id_for(community_slug)) or {}
        return {"rank": d.get("rank"), "category": (d.get("category") or {}).get("name"),
                "category_rank": d.get("category_rank"), "is_showing": d.get("is_showing")}

    def leaderboard():
        board = normalize.leaderboard(client.leaderboards(community_slug), "30d")
        return {"top_30_days": board["rows"][:5], "me": board["me"]}

    section("about", about)
    # Members first: page 1 of members.json (which a member may read) carries
    # Skool's own isAdmin, so a member's report never calls an admin endpoint.
    section("members", lambda: _report_members(client, community_slug), admin=True)
    section("growth", growth, admin=True)
    section("activity", activity, admin=True)
    section("rank", rank, admin=True)
    section("leaderboard", leaderboard)
    section("posts", lambda: _report_posts(client, community_slug))
    return _jsonable(out)


def _join_queue(community_slug: str, *, max_pages: int = 10) -> list[dict]:
    """The whole join queue, flattened (at most ``max_pages`` × 30).

    Email answers are masked, always: this feeds the draft of
    ``review_join_request``, and deciding on a person never needs the address.
    """
    client = _get_client()
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        pp = client.join_requests(community_slug, page=page)
        users = pp.get("users") or []
        out.extend(_jsonable(normalize.join_request(u, reveal_email=False)) for u in users)
        if not users or page >= int(pp.get("totalPages") or 1):
            break
    return out


@mcp.tool()
def list_join_requests(community_slug: str, query: str = "", page: int = 1,
                       reveal_email: bool = False) -> dict:
    """Pending join requests of a community you own or moderate.

    Each: name, bio, when, location, source, Skool's spam flag (risk_flag) and
    the answered join questions; member_id is what review_join_request needs.
    query narrows to requests whose name, bio or answers contain it. 30 per
    page. Emails come out masked (a***@example.com); reveal_email=True only
    when the owner asked for the addresses.
    """
    pp = _get_client().join_requests(community_slug, page=page)
    reqs = [_jsonable(normalize.join_request(u, reveal_email=reveal_email))
            for u in pp.get("users") or []]
    if query:
        q = query.lower()
        reqs = [r for r in reqs if q in " ".join(
            [r["name"], r["first_name"], r["last_name"], r["bio"], r["email_answer"]]
            + [str(a["answer"]) for a in r["answers"]]).lower()]
    return {"community": community_slug, "total": pp.get("total"), "page": page,
            "pages": pp.get("totalPages"), "count": len(reqs), "requests": reqs}


@mcp.tool()
def get_leaderboard(community_slug: str, period: str = "all") -> dict:
    """A community's leaderboard: who has the most points.

    period: all, 30d or 7d; Skool shows the top 10 per period. Rows: rank,
    handle, name, points, level. `me`: your rank and points (null when Skool
    doesn't rank you, e.g. as owner), level and points to the next level.
    `levels`: level names, each one's share of members and what it unlocks.
    """
    if period not in normalize.LEADERBOARD_PERIODS:
        raise ValueError(f"period must be one of: {', '.join(normalize.LEADERBOARD_PERIODS)}")
    out = normalize.leaderboard(_get_client().leaderboards(community_slug), period)
    return {"community": community_slug, "shown": "top 10 (all Skool shows)", **out}


@mcp.tool()
def get_revenue_leaderboard(category: str = "", limit: int = 100) -> dict:
    """Skool's top-earning communities — the "games" leaderboard in the Skoolers community.

    Overall: the top 100 across Skool. category (name like "hobbies", or its id)
    gives that category's top 50; nothing beyond that exists. Rows: ranks,
    community, owner, mrr_usd and mrr_growth_usd (monthly, whole dollars),
    traffic. `me`: your own community's standing, when Skool sends one. Needs
    membership in Skoolers; otherwise status "not available".
    """
    from .client import _plain
    from .http import SkoolHTTPError

    client = _get_client()
    category_id, name = "", ""
    try:
        first = client.revenue_leaderboard()
    except SkoolHTTPError as e:
        if e.status != 307:
            raise
        return {"status": "not available",
                "reason": "Skool sent this account to the Skoolers About page instead "
                          "of the leaderboard: it is not a member of Skoolers "
                          "(skool.com/skoolers). Join there first. Nothing is wrong "
                          "with your login.",
                "rows": []}
    if category:
        cats = first.get("categories") or []
        want = _plain(category)
        hit = next((c for c in cats if category == c.get("id")
                    or want == _plain(c.get("name", ""))), None)
        if hit is None:
            raise ValueError(f"no category '{category}'; there are: "
                             + ", ".join(c.get("name", "") for c in cats))
        category_id, name = hit["id"], hit.get("name", "")
    pp = client.revenue_leaderboard(category_id=category_id) if category_id else first
    rows = pp.get("rows") or []
    limit = max(1, min(int(limit), 100))
    mine = pp.get("authStatus") or {}
    me = {"global_rank": mine.get("rank"), "category_rank": mine.get("categoryRank"),
          "mrr_usd": round((mine.get("mrr") or 0) / 100)} if mine else None
    return {
        "category": name or "all categories",
        "me": me,
        "available": len(rows),
        "count": min(limit, len(rows)),
        "categories": [c.get("name", "") for c in pp.get("categories") or []],
        "rows": [normalize.revenue_row(r) for r in rows[:limit]],
    }


@mcp.tool()
def get_calendar(community_slug: str, cal_date: int = 0, raw: bool = False) -> dict:
    """Get the community calendar: a compact list of events (title, start/end, description, location, cover).

    event_id is what update_calendar_event and delete_calendar_event take;
    occurrence_id (set for an event of a series) is their from_occurrence_id.

    cal_date is a unix timestamp inside another month (0 = current month).
    """
    data = _get_client().calendar(community_slug, cal_date=cal_date)
    if raw:
        return _safe_raw(data)
    events = []
    for ev in ((data.get("pageProps") or {}).get("events")) or []:
        md = ev.get("metadata") or {}
        desc = (md.get("description") or "").strip()
        events.append({
            "title": md.get("title", ""),
            "start": ev.get("startTime"),
            "end": ev.get("endTime"),
            "timezone": md.get("timezone", ""),
            "description": desc[:300] + ("…" if len(desc) > 300 else ""),
            "location": _maybe_json(md.get("location")),
            "cover_image": md.get("coverImage") or "",
            "event_id": ev.get("id", ""),
            "occurrence_id": ev.get("occurrenceId") or "",
        })
    return {"num_events": len(events), "events": events}


# About 57,000 characters when every description is full: the size of one
# get_course_tree reading (_READ_CHARS).
_COURSES_PER_ANSWER = 100


@mcp.tool()
def get_classroom(community_slug: str, raw: bool = False, offset: int = 0) -> dict:
    """Get the community classroom: the course list with titles, descriptions, module counts and access flags.

    num_courses counts all courses. At most 100 per answer: with next_offset,
    call again with offset=next_offset. incomplete: there may be more courses.
    `access` says who can open a course (min_level, min_tier: the gate).
    has_access: the connected account, not the members.
    """
    data = _get_client().classroom(community_slug)
    if raw:
        return _safe_raw(data)
    listed = ((data.get("pageProps") or {}).get("allCourses")) or []
    offset = _offset(offset)
    end = offset + _COURSES_PER_ANSWER
    courses = []
    for c in listed[offset:end]:
        md = c.get("metadata") or {}
        desc = (md.get("desc") or "").strip()
        courses.append(
            {
                "id": c.get("id"),  # what get_course_tree / the write tools need
                "title": md.get("title", ""),
                "description": desc[:300] + ("…" if len(desc) > 300 else ""),
                "num_modules": md.get("numModules"),
                "has_access": bool(md.get("hasAccess")),  # the connected account
                "privacy": md.get("privacy"),  # 0=open, 1=private/tier, 2=level, 3=purchase, 4=time
                **normalize.course_access(md),
                "is_draft": c.get("state") == 1,
            }
        )
    out = {"num_courses": len(listed), "courses": courses}
    notes = []
    if end < len(listed):
        out["next_offset"] = end
        notes.append(f"These are courses {offset + 1}-{end} of {len(listed)}. Call again "
                     f"with offset={end} for the next ones.")
    if getattr(listed, "incomplete", False):
        out["incomplete"] = True
        why = {"cap": "catknows stops there",
               "repeated": "then Skool repeated a page it had already served",
               "missing": "Skool did not serve the page after them"}[listed.stopped]
        notes.append(f"There are at least {len(listed)} courses; {why}, so there may be more. "
                     "The Classroom tab on Skool shows them all.")
    if notes:
        out["note"] = " ".join(notes)
    return out


# The two doors to a course disagree on spelling: the API answers snake_case,
# the page camelCase. Same tree, so read both rather than compacting twice.
def _f(md: dict, *names, default=None):
    for n in names:
        if md.get(n) not in (None, ""):
            return md[n]
    return default


# Reading a course (get_course_tree with `pages`): what one answer may hold.
# Text and transcripts count together; a page is never split, so the first
# page of a slice always comes back, however long. The video cap bounds the
# time one call takes: each uploaded video costs one page read plus its Mux
# requests.
_READ_CHARS = 60_000
_READ_VIDEOS = 8


def _page_slice(spec: str, pages: list[tuple[dict, str]]) -> tuple[int, int]:
    """`pages` = "all", "7", "3-12", "3-" or a folder id -> 0-based [start, stop)."""
    spec = spec.strip().lower()
    if spec == "all":
        return 0, len(pages)
    if re.fullmatch(r"[0-9a-f]{32}", spec):
        hits = [i for i, (_, folder_id) in enumerate(pages) if folder_id == spec]
        if not hits:
            raise ValueError(f"no page sits in folder {spec}; folder ids come from get_course_tree")
        return hits[0], hits[-1] + 1
    m = re.fullmatch(r"(\d+)(?:\s*(-)\s*(\d*))?", spec)
    if not m or int(m.group(1)) < 1:
        raise ValueError('pages takes "all", a page number, a range like "3-12" or a folder id')
    first = int(m.group(1))
    last = int(m.group(3)) if m.group(3) else (len(pages) if m.group(2) else first)
    if last < first:
        raise ValueError(f'pages "{spec}" runs backwards; write the lower number first')
    if first > len(pages):
        raise ValueError(f"the course has {len(pages)} pages")
    return first - 1, max(first, min(last, len(pages)))


def _read_course(client, data: dict, spec: str, community_slug: str) -> dict:
    """The reading form of a course: pages in display order, bodies as plain text."""
    from .http import SkoolSecurityChallenge, turned_away

    root = data.get("course") or {}
    pages: list[tuple[dict, str]] = []  # (page unit, id of its folder or "")
    folders: dict[str, str] = {}

    def walk(node, folder_id=""):
        unit = node.get("course") or {}
        kind = _f(unit, "unit_type", "unitType")
        if kind == "set":
            folders[unit.get("id", "")] = (unit.get("metadata") or {}).get("title", "")
            folder_id = unit.get("id", "")
        elif kind == "module":
            pages.append((unit, folder_id))
        for ch in node.get("children") or []:
            walk(ch, folder_id)

    walk(data)
    out = {"course": (root.get("metadata") or {}).get("title", ""),
           "pages_total": len(pages)}
    if not pages:
        return {**out, "pages": []}
    start, stop = _page_slice(spec, pages)
    course_name = root.get("name") or ""
    if not course_name and community_slug:
        listed = client.classroom(community_slug, until=lambda c: c.get("id") == root.get("id"))
        for c in (listed.get("pageProps") or {}).get("allCourses") or []:
            if c.get("id") == root.get("id"):
                course_name = c.get("name") or ""
    chars = videos = 0
    rows = []
    i = start
    while i < stop:
        unit, folder_id = pages[i]
        md = unit.get("metadata") or {}
        uploaded = _f(md, "video_id", "videoId")
        given = md.get("transcript")
        typed = isinstance(given, str) and given.strip()
        fetch = bool(uploaded and not typed and community_slug and course_name)
        if rows and fetch and videos >= _READ_VIDEOS:
            break
        row = {"n": i + 1, "id": unit.get("id", ""), "title": md.get("title", "")}
        if folder_id:
            row["folder"] = folders.get(folder_id, "")
        if unit.get("state") == 1:
            row["draft"] = True
        access = _f(md, "has_access", "hasAccess")
        if access is not None and not access:
            row["locked"] = True
        else:
            row["text"] = normalize.tiptap_text(md.get("desc") or "")
            if rows and chars + len(row["text"]) > _READ_CHARS:
                break  # full already: no transcript is fetched only to be dropped
            link = _f(md, "video_link", "videoLink")
            if link:
                row["video"] = link
            elif uploaded:
                row["video"] = "skool"
                if typed:
                    row["transcript"] = typed
                elif not fetch:
                    row["transcript_missing"] = "pass community_slug to read it"
                else:
                    videos += 1
                    try:
                        rec = client.lesson_transcript(community_slug, course_name, row["id"])
                    except Exception as e:  # noqa: BLE001 - one video must not sink the read
                        # Skool's own page answered: 401/403/429 stop the read.
                        # Mux errors never get here (lesson_transcript marks them).
                        if isinstance(e, SkoolSecurityChallenge) or turned_away(e):
                            raise
                        rec, row["transcript_missing"] = None, f"error: {type(e).__name__}"
                    if rec and rec.get("video_error"):
                        row["transcript_missing"] = f"video host error ({rec['video_error']})"
                    elif rec and rec.get("has_transcript"):
                        row["transcript"] = rec["transcript"]
                    elif "transcript_missing" not in row:
                        row["transcript_missing"] = "no captions (no audio track)" if rec else "no video found on the page"
        size = len(row.get("text", "")) + len(row.get("transcript", ""))
        if rows and chars + size > _READ_CHARS:
            break
        chars += size
        rows.append(row)
        i += 1
    out["pages"] = rows
    if i < stop:
        out["next"] = f"{i + 1}-{stop}"
    return out


def _course_by_title(client, course: str, community_slug: str) -> tuple[str, str]:
    """(course id, "") as given, or the id of the course with this title.

    Reads the classroom up to the page with the exact title; a part of a title
    needs every page, since a later course may carry it exactly.
    The second value names the course a partial title matched, "" otherwise:
    the answer has to say which course was read when the user's words were not
    its exact title.
    """
    course = (course or "").strip()
    if re.fullmatch(r"[0-9a-fA-F]{32}", course):
        return course.lower(), ""
    if not community_slug:
        raise ValueError("A course title needs community_slug; or pass the id from get_classroom.")
    want = course.casefold()

    def row(c):
        return c.get("id", ""), (c.get("metadata") or {}).get("title", ""), c.get("name", "")

    def exact(title, name):
        return title.casefold() == want or name.casefold() == want

    data = client.classroom(community_slug, until=lambda c: exact(*row(c)[1:]))
    listed = (data.get("pageProps") or {}).get("allCourses") or []
    courses = [row(c) for c in listed]
    for partial, test in ((False, exact),
                          (True, lambda t, n: want in t.casefold())):
        hits = [(cid, title) for cid, title, name in courses if test(title, name)]
        if len(hits) == 1:
            return hits[0][0], hits[0][1] if partial else ""
        if hits:
            break
    titles = "; ".join(title for _, title, _ in courses) or "none"
    partly = (" (not every course was read, there may be more; pass the course id)"
              if getattr(listed, "incomplete", False) else "")
    raise ValueError(f"No single course matches {course!r} in {community_slug}{partly}. "
                     f"Courses: {titles}")


@mcp.tool()
def get_course_tree(course_id: str, community_slug: str = "", raw: bool = False,
                    pages: str = "") -> dict:
    """Read one course's full structure: folders and pages with ids, titles, order and draft state.

    course_id: from get_classroom, or the course's title (with community_slug).
    Page bodies live here as "[v2]" TipTap, the form update_course_item takes
    back. Child order is the display order.

    pages="all", "1-10" or a folder id reads the texts instead: pages in order
    as plain text, Skool-hosted lesson videos with their transcript. One answer
    holds about 60,000 characters; `next` names the pages that follow.

    Pass community_slug for courses in communities you have NOT joined (else
    401) and for transcripts.
    """
    client = _get_client()
    course_id, matched = _course_by_title(client, course_id, community_slug)
    data = client.course_tree(course_id, community_slug)
    if raw:
        return _safe_raw(data)
    if pages:
        out = _read_course(client, data, pages, community_slug)
        return {"matched_course": matched, **out} if matched else out

    def _compact(node):
        unit = node.get("course") or {}
        md = unit.get("metadata") or {}
        kind = _f(unit, "unit_type", "unitType")
        out = {
            "id": unit.get("id"),
            "type": kind,  # course | set (folder) | module (page)
            "title": md.get("title", ""),
            "is_draft": unit.get("state") == 1,
        }
        if kind == "module":
            out["content"] = md.get("desc", "")
            video = _f(md, "video_link", "videoLink")
            if video:
                out["video_link"] = video
        children = [_compact(ch) for ch in node.get("children") or []]
        if children:
            out["children"] = children
        return out

    out = _compact(data)
    return {"matched_course": matched, **out} if matched else out


@mcp.tool()
def list_chat_channels(offset: int = 0, limit: int = 30, unread_only: bool = False) -> dict:
    """List your Skool DM/chat channels (ids, participants, last message). Channel ids are what send_dm needs.

    unread_only=true: only channels with unread messages. Each channel: who,
    the last message (first 200 characters; read_dms for more),
    `unread_for_me`, and `read_receipt` (who wrote last, whether the other
    side has read it).
    """
    # Channel objects embed the other participant's full profile (and, on your
    # own entries, afl/payout secrets): only the listed fields leave here.
    data = _get_client().chat_channels(offset=offset, limit=limit, unread_only=unread_only)
    rest = _safe_raw({k: v for k, v in data.items() if k != "channels"})
    return {**rest, "channels": [_channel_row(ch) for ch in data.get("channels") or []]}


_DM_PREVIEW = 200  # characters of a channel's last message; read_dms has it whole


def _channel_row(ch: dict) -> dict:
    """One chat channel for a list: who, the last message in short, unread, receipt."""
    u = ch.get("user") or {}
    md = (ch.get("last_message") or {}).get("metadata") or {}
    text = md.get("content") or ""
    row = {"id": ch.get("id", ""),
           "with": {"user_id": u.get("id", ""), "handle": u.get("name", ""),
                    "name": f"{u.get('firstName', '')} {u.get('lastName', '')}".strip()},
           "last_message": {"text": text[:_DM_PREVIEW] + ("…" if len(text) > _DM_PREVIEW else ""),
                            "at": ch.get("last_message_at") or ""},
           "read_receipt": normalize.chat_read_receipt(ch)}
    if ch.get("group_id"):
        row["group_id"] = ch["group_id"]  # the community the chat belongs to
    if md.get("attachments"):
        row["last_message"]["has_attachments"] = True
    me = [i for i in ch.get("user_ids") or [] if i != u.get("id")]
    if len(me) == 1:
        row["unread_for_me"] = me[0] in (ch.get("unread_user_ids") or [])
    return row


@mcp.tool()
def read_dms(channel_id: str, count: int = 30, raw: bool = False) -> dict:
    """Read the messages of one DM channel (ids via list_chat_channels), newest last.

    count is how many of the most recent messages to return — there is no page
    to walk, so ask for the window you want in one call.
    """
    data = _get_client().chat_messages(channel_id, count=count)
    if raw:
        return _safe_raw(data)
    out = [_jsonable(normalize.chat_message(m)) for m in data.get("messages") or []]
    return {
        "channel_id": channel_id,
        "count": len(out),
        "has_more": bool(data.get("has_more_before")),
        "messages": out,
    }


@mcp.tool()
def get_notifications(limit: int = 30, category: str = "", community_slug: str = "",
                      cursor: str = "") -> dict:
    """Your Skool notifications (the bell), newest first.

    `target` says what one points at: read the post with get_post(community,
    target.post_name), the thread with get_post_comments(community,
    target.post_id); target.comment_id is the comment in that thread.

    Reading marks nothing as read. limit 1..30; pass the returned cursor to go
    further back. category: mentions, comments, following, requests, new_posts
    or recordings; community_slug: one community.
    """
    data = _get_client().notifications(limit=limit, category=category,
                                       community_slug=community_slug, cursor=cursor)
    items = [_jsonable(normalize.notification(m)) for m in data.get("messages") or []]
    return {
        "count": len(items),
        "unread": sum(1 for n in items if n["unread"]),
        "has_more": bool(data.get("has_more")),
        "cursor": data.get("cursor") or "",
        "notifications": items,
    }


@mcp.tool()
def get_notification_settings() -> dict:
    """Get the logged-in account's notification switches (chat-emails, new-follower, global-likes), each "on" or "off".

    Change one with set_notification_setting. Per-community switches are not
    covered.
    """
    data = _get_client().notification_settings()
    rows = data.get("prefs") if isinstance(data, dict) else data
    if isinstance(rows, list):
        return {"settings": {r.get("key"): r.get("value") for r in rows if isinstance(r, dict)}}
    return {"settings": _safe_raw(rows if rows is not None else data)}


@mcp.tool()
def get_sidebar_links(community_slug: str) -> dict:
    """Get a community's sidebar links (the "Links" box next to the feed) in order.

    Each link has `position` (from 1, what edit_sidebar_link takes; it shifts
    when a link before it is deleted), `label` and `url`.
    """
    links = _get_client().sidebar_links(community_slug)
    return {"links": [{"position": i, "label": l.get("label", ""), "url": l.get("url", "")}
                      for i, l in enumerate(links, 1) if isinstance(l, dict)]}


@mcp.tool()
def list_my_communities(raw: bool = False) -> list[dict]:
    """List every Skool community YOUR account is in, with your role (owner/admin/moderator/member).

    Start here for cross-community questions ("which communities do I own?"):
    every other tool needs a community_slug, and this is where the slugs come
    from.

    `archived: true` means the community is read-only: you can still list its
    posts and members, but the write tools refuse it.
    """
    client = _get_client()
    groups = client.self_groups()
    if raw:
        return _safe_raw(groups)
    my_id = (client.self_user() or {}).get("id", "")
    return [_jsonable(normalize.my_community(g, my_id)) for g in groups]


# Local installs only. On the hosted server every signed-in user could make the
# shared install fetch and reinstall itself (/opt/catknows); updates there go
# through the deploy, not through a tool call.
if not sessions.enabled():

    @mcp.tool()
    def update_catknows(confirm: bool = False) -> dict:
        """Update the local catknows install (git checkout: pull + reinstall; pip install: upgrade from PyPI).

        confirm=false reports the version and what's new. After installing, the AI
        client must reconnect: this running server keeps the old code until restarted.
        """
        from . import update as _update

        if not confirm:
            state = _update.check()
            state["next_step"] = ("Nothing changed. Call again with confirm=true "
                                  "to install what's listed in new_commits.")
            return state
        return _update.update()


# Writes member data to local files, so it only makes sense where the caller
# owns the filesystem. On the hosted server it would write other people's
# personal data onto my disk, where the user can't reach it anyway — and the
# processing agreement (deploy/DPA.md §3) promises member data is never
# persisted. Not registering it is what keeps that promise true.
if not sessions.enabled():

    @mcp.tool()
    def pull_to_vault(
        community_slug: str, vault_dir: str = "./vault", include_comments: bool = True
    ) -> dict:
        """Pull the whole community (members, posts, comments) into an Obsidian vault of Markdown notes with YAML frontmatter. Returns counts and the vault path.

        A post whose comments fail to load is counted in `comments_failed` and the
        pull goes on. On HTTP 401, 403 or 429, a repeated 202, or Skool's security
        question the pull stops with an error and requests nothing more. The notes
        already written stay. Do not start it again right away: tell the user.
        """
        return _pull_to_vault(community_slug, vault_dir, include_comments)


def _pull_to_vault(community_slug: str, vault_dir: str, include_comments: bool) -> dict:
    import time

    from .client import _INTER_PAGE_DELAY_S
    from .http import SkoolHTTPError, SkoolSecurityChallenge, turned_away

    client = _get_client()
    out = Path(vault_dir).expanduser().resolve()
    vault.ensure_scaffold(out)

    members = client.members(community_slug)
    for u in members:
        vault.write_member(out, community_slug, normalize.member(u))

    trees = client.posts(community_slug)
    group_id = next(
        (t["post"]["groupId"] for t in trees if (t.get("post") or {}).get("groupId")), ""
    )
    posts_written = comments_failed = 0
    fetched_comments = 0
    for tree in trees:
        prec = normalize.post(tree)
        comment_recs = None
        if include_comments and group_id and prec["comments"] > 0:
            # Pace the comment fetches. `client.comments` only sleeps BETWEEN
            # pages of one post, and almost every post has a single page, so a
            # 700-post pull used to fire ~4.5 requests/s and got CloudFront-
            # blocked after ~165 of them (comments_failed: 543 on hoomans).
            # Measured 2026-08-17: the cut-off lands at the same call count at
            # half that rate, so it is a refilling budget, not a rate — 0.8s
            # apart (the existing page delay) carried 200/200, 0.35s did not.
            if fetched_comments:
                time.sleep(_INTER_PAGE_DELAY_S)
            fetched_comments += 1
            try:
                comment_recs = normalize.comments(client.comments(prec["skool_id"], group_id))
            except SkoolSecurityChallenge as e:
                # Not "one bad post": after Skool's security question every further
                # request would be an automaton ignoring it. Stop the whole pull
                # with an error, not a partial result that looks like success.
                raise SkoolSecurityChallenge(
                    e.code, e.method, e.path,
                    stopped=(f"pull_to_vault stopped after {posts_written} of {len(trees)} "
                             "posts: Skool asked a security question while the comments "
                             "were read, so nothing more was requested. The notes already "
                             "written stay in the vault; the rest was not pulled."),
                ) from e
            except Exception as e:  # one bad post shouldn't kill the pull
                if turned_away(e):
                    # 401/403/429 or a repeated 202: the account is being turned
                    # away. Same stop as for the security question, the status
                    # (0 for the repeated 202) and its mark stay on the error.
                    stop = SkoolHTTPError(
                        f"pull_to_vault stopped after {posts_written} of {len(trees)} "
                        f"posts: Skool answered HTTP {e.status or 202} while the comments "
                        "were read, so nothing more was requested. The notes already "
                        f"written stay in the vault; the rest was not pulled. {e}",
                        e.status, e.reason,
                    )
                    stop.repeated_202 = getattr(e, "repeated_202", False)
                    raise stop from e
                comments_failed += 1
        vault.write_post(out, community_slug, prec, comment_recs)
        posts_written += 1

    result = {
        "vault": str(out),
        "members": len(members),
        "posts": posts_written,
        "comments_failed": comments_failed,
    }
    if getattr(members, "incomplete", False):
        result["members_incomplete"] = True  # truncated walk — not the whole community
    # Same honesty as the list tool: a vault holding the first page of a
    # community you are only a member of must not read as the full roster.
    # Files on disk outlive the call that wrote them, so an unflagged partial
    # pull is the version that gets trusted months later.
    if getattr(members, "capped_by_role", False):
        result["members_capped_by_role"] = True
        result["members_reported_by_skool"] = members.total_members
        result["note"] = (
            "You are a regular member of this community, so only the first page "
            "of members was pulled, the same as Skool's UI shows you. The member "
            "notes in the vault are a partial roster, not the full community. "
            "Posts and comments are unaffected."
        )
    return result


# -- write tools (opt-in) ------------------------------------------------------
# Only registered when CATKNOWS_ALLOW_WRITE=1 is set in the server's env.
# Without the flag these tools don't exist at all from the AI's point of view.

def _csv_arg(value: str) -> list[str]:
    """Split a comma-separated tool argument, honouring ``\\,`` as a literal comma.

    MCP arguments are flat strings, so multi-value parameters are comma-joined.
    That silently breaks on values which legitimately contain a comma — a poll
    option like "Yes, the cat has served me" became two options and posted that
    way, because three options are still inside the valid 2-10 range. Escaping
    is the fix that keeps every existing call working: no separator changes, and
    "a,b" splits exactly as before.
    """
    out, buf, esc = [], [], False
    for ch in value:
        if esc:
            # Only \, is an escape; anything else keeps its backslash, so a
            # Windows path like C:\new stays intact.
            buf.append(ch if ch == "," else "\\" + ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ",":
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if esc:  # trailing lone backslash
        buf.append("\\")
    out.append("".join(buf))
    return [s.strip() for s in out if s.strip()]


if os.environ.get("CATKNOWS_ALLOW_WRITE", "") == "1":

    # Post/comment emergency switch. Off since 2026-11-14: the 2026-08-22
    # un-listing (API-written comments left the thread, GET still 200) came from
    # replies at the third level, fixed in 4c0d317. When set, posts and comments
    # come back as a copy-paste block the user pastes in Skool's own editor, so
    # no post/comment is written. DMs, edits, deletes and course tools are
    # unaffected.
    #   CATKNOWS_WRITE_MODE=draft_only   turns the switch on (in /etc/catknows/env).
    #   CATKNOWS_WRITE_ALLOW_SLUGS=a,b   communities exempt from it.
    # Env-gated, not tied to _http_mode(): it is a brake for the box, set by
    # hand; a local stdio install leaves the var unset and keeps posting.
    _WRITE_DRAFT_ONLY = os.environ.get("CATKNOWS_WRITE_MODE", "") == "draft_only"
    _WRITE_ALLOW_SLUGS = frozenset(
        s.strip() for s in os.environ.get("CATKNOWS_WRITE_ALLOW_SLUGS", "").split(",") if s.strip()
    )

    def _post_write_locked(community_slug: str) -> bool:
        """True when a post/comment write must fall back to a copy-paste block.

        Logs the refusal on the way out (board D8). A returned block is NOT a
        write and must never be counted as one, so it gets its own status —
        but that somebody wanted to post is worth knowing, and this is the one
        function all three locked paths (paste, poll, attachment) run through.
        """
        locked = _WRITE_DRAFT_ONLY and community_slug not in _WRITE_ALLOW_SLUGS
        if locked:
            ctx = audit.current_tool()
            audit.record_blocked(ctx, community_slug, "BLOCKED_draft_only")
        return locked

    _COPY_PASTE_REASON = (
        "Posting and commenting through catknows is paused on the hosted server. "
        "Skool removes API-written comments from the thread shortly after they post, "
        "so catknows hands you the finished text to paste into Skool's own editor "
        "instead. Open the post in Skool, paste, and publish — that is a normal "
        "human post and is safe. Direct messages still send normally."
    )

    def _copy_paste(kind: str, community_slug: str, content: str, extra: dict) -> dict:
        """The hosted fallback: return the text to paste, write nothing."""
        return {
            "status": f"NOT {kind} — hosted posting is paused, paste this yourself",
            "why": _COPY_PASTE_REASON,
            "community": community_slug,
            "copy_paste_text": content,
            "before_you_show_this": _HUMANIZE,
            "next_step": (
                "Show the user copy_paste_text and tell them to paste it into the "
                "Skool editor themselves. Do NOT call again with confirm=true — the "
                "server will not post it."
            ),
            **extra,
        }

    # The actions behind the merged tools (mark_read, edit_sidebar_link,
    # edit_about_media, edit_category): plain functions with the audit
    # context, not registered. The audit line names the action that wrote.
    _action = _with_audit_context

    # Every draft that carries prose to a human carries this too. The server
    # cannot rewrite anything itself (no model here), so it asks the client's
    # model to do the pass before the user ever sees the text. Patterns from
    # Wikipedia's "Signs of AI writing" via github.com/blader/humanizer (MIT).
    _HUMANIZE = (
        "Before showing it, make it read as the user's own: plain words, no em "
        "dashes, no **bold**, no # headings, no stock AI words (delve, crucial, "
        "vibrant), no announcing openers. Keep every fact, number and name. "
        "Exactly one ask, at the end."
    )

    def _stopped(checks: dict) -> dict:
        """A confirm the checks stopped: nothing was written, here is why."""
        return {"status": checks["stop"],
                **{k: checks[k] for k in ("why", "your_reply", "email_allowed_again_at")
                   if k in checks}}

    def _tag_report(checks: dict) -> dict:
        """Who got a real tag, and which plain @names stayed text (and why)."""
        return {k: checks[k] for k in ("tagged", "not_tagged") if checks.get(k)}

    def _will_tag(content: str) -> dict:
        """Draft note: the plain @names that are looked up and tagged on confirm."""
        from .formatting import plain_mentions

        names = plain_mentions(content)
        if not names:
            return {}
        out: dict = {"will_try_to_tag": [f"@{n}" for n in names]}
        # "@Anna Danke" is looked up as the full name "Anna Danke" only, so a
        # capitalised word after a first name quietly costs the tag.
        two = [n for n in names if " " in n]
        if two:
            first = two[0].split(" ", 1)[0]
            out["tag_note"] = (
                f"{', '.join('@' + n for n in two)}: tried only as a full name. "
                f'If only the first name is meant, write "@{first}, ..." with a comma.')
        return out

    def _draft(status: str, key: str, body: dict, *, prose: bool = True,
               not_verified: str = "") -> dict:
        """A draft reply: nothing written yet, here is what would be.

        `prose` is False for drafts a human never reads as text (a move, a
        delete, a course's metadata) — nothing to humanize there.
        `not_verified` is a fixed text for an action with a side effect nobody
        has checked: a warning that lives only in a docstring is not seen by the
        human who confirms, so it travels in the draft itself.
        """
        out = {
            "status": status,
            key: body,
            "next_step": _NEXT_STEP,
        }
        if not_verified:
            out["not_verified"] = not_verified
        if prose:
            out["before_you_show_this"] = _HUMANIZE
            voice = _voice()
            if voice:
                out["write_as_the_user"] = voice
        return out

    def _voice() -> dict | None:
        """The account owner's voice guide for prose drafts, if one is configured.

        CATKNOWS_VOICE_FILE names a Markdown file describing how the person
        behind the Skool account writes (length, language, emojis, words they
        never use). Read fresh on every draft, so an edit to the guide takes
        effect without a restart. A configured file that can't be read is
        reported in the draft: a silent fallback would post in a voice the user
        explicitly asked us not to use.
        """
        path = os.environ.get("CATKNOWS_VOICE_FILE", "").strip()
        if not path:
            return None
        try:
            text = Path(path).expanduser().read_text(encoding="utf-8")
        except OSError as e:
            return {"instruction": (
                f"The user's voice guide ({path}) could not be read: {e}. STOP: "
                "tell the user, and do not write this text without the guide.")}
        if text.startswith("---"):
            parts = text.split("---", 2)
            text = parts[2] if len(parts) == 3 else text
        return {
            "instruction": (
                "This text goes out under the user's own name, so it must read as "
                "if they wrote it. First run the humanizer skill on it if you have "
                "one (embedded mode), using voice_guide as the writing sample; "
                "without that skill, apply before_you_show_this. Then rewrite the "
                "draft to match voice_guide: language, length, openings, emojis, "
                "punctuation, words. Keep every fact. Show the user the final "
                "text exactly as it will be sent, and send only that text."
            ),
            "voice_guide": text.strip(),
        }

    def _refuse_local_file(what: str = "File attachments") -> None:
        """Stop on the hosted server, before the disk is touched.

        A path argument is read off the disk of whoever runs this server.
        Locally that is the user's own machine. On the hosted server (per-user
        sessions on) it is MY disk, with everybody's sessions on it. A remote
        user has no files here anyway, so the hosted service takes no path at
        all, and does not even say whether a file exists. Every tool argument
        that names a file goes through here first (test_hosted_paths.py).
        """
        if sessions.enabled():
            raise ValueError(
                f"{what} are not available on the hosted service. "
                "Send the text without them, or add the file in Skool yourself."
            )

    def _local_paths(paths: str) -> list[str]:
        """The attachment paths, refused outright on the hosted server."""
        items = _csv_arg(paths)
        if items:
            _refuse_local_file()
        return items

    def _attachment_preview(paths: str) -> list[dict]:
        """Describe local files for the draft, without uploading anything yet.

        The draft has to show what will be attached BEFORE it is sent, so this
        only stats the files. A missing file must fail here, at preview time —
        not halfway through a confirmed post.
        """
        out = []
        for p in _local_paths(paths):
            f = Path(p)
            if not f.is_file():
                raise ValueError(f"Attachment not found: {p}")
            out.append({
                "file": f.name,
                "type": mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                "size_bytes": f.stat().st_size,
                "path": str(f),
            })
        return out

    def _upload_all(community_slug: str, paths: str) -> str:
        """Upload each local file, return the comma-joined ids Skool expects."""
        client = _get_client()
        ids = [
            client.upload_file(community_slug, p)["id"]
            for p in _local_paths(paths)
        ]
        return ",".join(ids)

    @mcp.tool()
    def create_post(
        community_slug: str,
        title: str,
        content: str,
        labels: str = "",
        video_links: str = "",
        attachments: str = "",
        poll_options: str = "",
        notify_members: bool = False,
        confirm: bool = False,
    ) -> dict:
        """Create a REAL post in the community, visible to all members.

        labels: the post's category, by name or id (required).
        attachments: comma-separated LOCAL FILE PATHS (images, PDFs, ...); not on
        the hosted service, where media is added in Skool's editor.
        poll_options: 2–10 comma-separated answers (e.g. "Yes,No") make it a poll;
        escape a comma inside an answer as \\,. Check the options in the draft.
        notify_members=true EMAILS EVERY MEMBER (max once per 72 h): only if the
        user explicitly asked.
        """
        from .formatting import link_bare_urls

        content = link_bare_urls(content)
        if not labels.strip():
            return {"status": "REFUSED — a post needs a category; nothing was posted",
                    "next_step": "Ask the user which category, then call again with "
                                 "labels=<category name or id>. A name Skool doesn't "
                                 "know is answered with the list of categories."}
        options = _csv_arg(poll_options)
        if options and not 2 <= len(options) <= 10:
            raise ValueError(
                f"A poll needs 2–10 options, got {len(options)}: {options}. "
                "A comma inside an option splits it — escape it as \\,"
            )
        draft = {
            "community": community_slug,
            "title": title,
            "content": content,
            "labels": labels,
            "video_links": video_links,
            "attachments": _attachment_preview(attachments),
            "poll_options": options,
            "notify_members (emails everyone!)": notify_members,
            **_will_tag(content),
        }
        if _post_write_locked(community_slug):
            if options or attachments or video_links:
                # A poll/attachment/video can't be reproduced by pasting text.
                return {
                    "status": "NOT posted — hosted posting is paused",
                    "why": _COPY_PASTE_REASON,
                    "note": "This post uses a poll, attachment or video, which a "
                            "paste can't reproduce. Create it in Skool directly.",
                    "would_post": draft,
                }
            return _copy_paste("posted", community_slug,
                               f"{title}\n\n{content}" if title else content,
                               {"title": title})
        if not confirm:
            return _draft("DRAFT — nothing was posted", "would_post", draft)
        client = _get_client()
        checks = client.post_checks(community_slug, content, labels=labels,
                                    notify_members=notify_members)
        if checks["stop"]:
            return _stopped(checks)
        poll_id = client.create_poll(community_slug, options)["poll_id"] if options else ""
        created = client.create_post(
            community_slug,
            title,
            checks["content"],
            labels=checks["labels"],
            video_links=video_links,
            attachments=_upload_all(community_slug, attachments),
            poll=poll_id,
            notify_members=notify_members,
        )
        return {"status": "posted", "post": _brief_post(created, community_slug),
                **_tag_report(checks)}

    @mcp.tool()
    def create_comment(
        community_slug: str,
        post_id: str,
        content: str,
        parent_comment_id: str = "",
        attachments: str = "",
        confirm: bool = False,
    ) -> dict:
        """Write a REAL comment under a post, or a reply under a comment.

        post_id is always the post the thread belongs to. parent_comment_id empty =
        comment on the post; a comment's id (from get_post_comments) = reply to it.
        Skool threads are two levels deep: a reply to a REPLY goes under its
        top-level comment with an @-mention, as the draft shows.
        attachments: comma-separated LOCAL FILE PATHS (not on the hosted service).
        """
        from .client import with_mention
        from .formatting import link_bare_urls

        content = link_bare_urls(content)
        # Only a reply needs Skool to look up where it may hang.
        target = (_get_client().reply_target(community_slug, post_id, parent_comment_id)
                  if parent_comment_id else {"flattened": False, "mention": ""})
        draft = {
            "community": community_slug,
            "post_id": post_id,
            "content": with_mention(target["mention"], content),
            "replying_to_comment": parent_comment_id or "(none — top-level comment on the post)",
            "attachments": _attachment_preview(attachments),
            **_will_tag(content),
        }
        if parent_comment_id and not target["flattened"]:
            draft["also_tags"] = "the author of that comment, unless it is you"
        if target["flattened"]:
            draft["threading"] = (
                f"{parent_comment_id} is a reply, and Skool threads are two levels "
                f"deep — this goes under its top-level comment {target['parent_id']} "
                "with an @-mention, like Skool's own reply button does.")
        if _post_write_locked(community_slug):
            if attachments:
                return {
                    "status": "NOT written — hosted posting is paused",
                    "why": _COPY_PASTE_REASON,
                    "note": "This comment has an attachment, which a paste can't "
                            "reproduce. Add it in Skool directly.",
                    "would_comment": draft,
                }
            return _copy_paste("written", community_slug, content,
                               {"post_id": post_id,
                                "replying_to_comment": parent_comment_id or "(top-level)"})
        if not confirm:
            return _draft("DRAFT — nothing was written", "would_comment", draft)
        client = _get_client()
        checks = client.comment_checks(community_slug, post_id, content, parent_comment_id)
        if checks["stop"]:
            return _stopped(checks)
        created = client.create_comment(
            community_slug, post_id, checks["content"],
            parent_comment_id=parent_comment_id,
            attachments=_upload_all(community_slug, attachments),
        )
        return {"status": "commented", "comment": _brief(created), **_tag_report(checks)}

    def _edit_draft(post_id: str, title: str, content: str) -> dict:
        """Old -> new for one post/comment, without writing anything.

        Shared by edit_post and edit_comment: a comment IS a post on Skool, so
        the draft, the lookup and the write are the same in both directions.
        """
        current = _get_client().post_by_id(post_id, fresh=True) or {}
        meta = current.get("metadata") or {}
        change: dict = {}
        if title is not None:
            change["title"] = {"from": meta.get("title", ""), "to": title}
        if content is not None:
            change["content"] = {"from": meta.get("content", ""), "to": content}
        return {"post_id": post_id, "changes": change or "(nothing would change)",
                **_will_tag(content or "")}

    def _edit_text(content: str) -> str | None:
        """Edited text with bare addresses linked; empty means "unchanged"."""
        from .formatting import link_bare_urls

        return link_bare_urls(content) if content else None

    @mcp.tool()
    def edit_post(community_slug: str, post_id: str, title: str = "",
                  content: str = "", confirm: bool = False) -> dict:
        """Edit the title and/or body of an EXISTING post.

        Empty title or content keeps the current value (it does not blank it).
        Category and attachments are kept.
        """
        new_title = title or None
        new_content = _edit_text(content)
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_edit",
                          _edit_draft(post_id, new_title, new_content))
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        checks = client.resolve_mentions(community_slug, new_content) if new_content else {}
        updated = client.update_post(post_id, title=new_title,
                                     content=checks.get("content", new_content))
        return {"status": "edited", "post": _brief(updated), **_tag_report(checks)}

    @mcp.tool()
    def edit_comment(community_slug: str, comment_id: str, content: str = "",
                     confirm: bool = False) -> dict:
        """Edit the text of an EXISTING comment or reply (comment_id from get_post_comments)."""
        new_content = _edit_text(content)
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_edit",
                          _edit_draft(comment_id, None, new_content))
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        checks = client.resolve_mentions(community_slug, new_content) if new_content else {}
        updated = client.update_post(comment_id, content=checks.get("content", new_content))
        return {"status": "edited", "comment": _brief(updated), **_tag_report(checks)}

    def _delete_draft(post_id: str, kind: str) -> dict:
        """What exactly would be deleted — id alone is not reviewable."""
        current = _get_client().post_by_id(post_id, fresh=True) or {}
        meta = current.get("metadata") or {}
        return {
            f"{kind}_id": post_id,
            "title": meta.get("title", ""),
            "content": (meta.get("content", "") or "")[:300],
            "created_at": current.get("created_at", ""),
        }

    @mcp.tool()
    def delete_post(community_slug: str, post_id: str, confirm: bool = False) -> dict:
        """PERMANENTLY delete a post. This cannot be undone.

        Deleting somebody else's post needs moderator rights (untested).
        """
        if not confirm:
            return {
                "status": "NOT DELETED — confirmation required",
                "would_delete": _delete_draft(post_id, "post"),
                "next_step": "Show this to the user; call again with confirm=true "
                             "only after they explicitly approved deleting it.",
            }
        _get_client().delete_post(post_id)
        return {"status": "deleted", "post_id": post_id}

    @mcp.tool()
    def delete_comment(community_slug: str, comment_id: str,
                       confirm: bool = False) -> dict:
        """PERMANENTLY delete a comment or reply. This cannot be undone."""
        if not confirm:
            return {
                "status": "NOT DELETED — confirmation required",
                "would_delete": _delete_draft(comment_id, "comment"),
                "next_step": "Show this to the user; call again with confirm=true "
                             "only after they explicitly approved deleting it.",
            }
        _get_client().delete_post(comment_id)
        return {"status": "deleted", "comment_id": comment_id}

    @mcp.tool()
    def review_join_request(community_slug: str, member_id: str, decision: str,
                            confirm: bool = False) -> dict:
        """Approve or decline ONE pending join request (member_id from list_join_requests).

        decision: approve or decline. Ids not in the join queue right now are
        refused.
        """
        if decision not in ("approve", "decline"):
            return {"status": "REFUSED — decision must be 'approve' or 'decline'"}
        match = next((r for r in _join_queue(community_slug)
                      if r["member_id"] == member_id), None)
        if match is None:
            return {"status": "REFUSED — this member_id is not in the join queue of "
                              f"{community_slug}; nothing was changed. Re-read "
                              "list_join_requests; it may have been handled already."}
        if not confirm:
            return _draft("DRAFT — nothing was changed", f"would_{decision}",
                          match, prose=False)
        _get_client().decide_join_request(member_id, decision)
        return {"status": "approved" if decision == "approve" else "declined",
                "member_id": member_id, "name": match["name"]}

    def _member_for_tier(community_slug: str, member_id: str) -> tuple[dict | None, str]:
        """One member of the community by user id or membership id, raw, plus a refusal.

        Walks the member list, the only place where Skool shows who pays
        (docs/API.md §6.5a). The refusal is empty when the member was found.
        """
        users = _get_client().members(community_slug)
        user = next((u for u in users if member_id in
                     (u.get("id"), (u.get("member") or {}).get("id"))), None)
        if user is not None:
            return user, ""
        if users.capped_by_role:
            return None, ("you are a regular member of this community; only its "
                          "admins can set a tier")
        if users.incomplete:
            return None, ("Skool did not hand over the whole member list, so this "
                          "member could not be looked up; try again later")
        return None, f"this id is not a member of {community_slug}"

    @mcp.tool()
    def set_member_tier(community_slug: str, member_id: str, tier: str,
                        confirm: bool = False) -> dict:
        """Put ONE member on a tier for free (admin): standard, premium or vip.

        member_id is the member's skool_id from list_members (the member_id
        from search_community works too). No payment is taken; "standard"
        takes a gifted tier back. A member who pays is refused: change their
        plan in Skool. One member per call.
        """
        from .client import SkoolClient

        if tier not in SkoolClient.MEMBER_TIERS:
            return {"status": "REFUSED — tier must be one of: "
                              f"{', '.join(SkoolClient.MEMBER_TIERS)}"}
        user, refusal = _member_for_tier(community_slug, member_id)
        if user is None:
            return {"status": f"REFUSED — {refusal}; nothing was changed."}
        now = normalize.member_tier(user)
        who = {"member_id": user["member"]["id"], "name": user.get("name", ""),
               "first_name": user.get("firstName", ""),
               "last_name": user.get("lastName", ""),
               "tier_now": now["tier"], "tier_new": tier}
        if now["pays"]:
            return {"status": "REFUSED — this member pays for their tier; change a "
                              "paid plan in Skool itself. Nothing was changed.", **who}
        if now["tier"] == tier:
            return {"status": "unchanged — the member is on this tier already", **who}
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_set_tier", who,
                          prose=False,
                          not_verified="Whether Skool tells the member (email or "
                                       "notification) is not known.")
        _get_client().override_member_tier(who["member_id"], tier)
        # Read it back: the write emptied the read cache, so this is Skool's
        # own state, not the answer we hoped for.
        after, _ = _member_for_tier(community_slug, who["member_id"])
        seen = normalize.member_tier(after)["tier"] if after else None
        return {"status": "tier set" if seen == tier else
                          "SENT, NOT CONFIRMED — Skool's member list does not show the new tier (yet)",
                **who, "tier_read_back": seen}

    REMOVE_MAX = 10  # per call: each write waits 15 s, so 10 is ~2.5 minutes

    def _removal_refusal(user: dict, my_id: str) -> str:
        """Why this member must not be removed; empty when they may be."""
        m = user.get("member") or {}
        if user.get("id") == my_id:
            return "this is you"
        if m.get("role") != "member":
            return f"role is {normalize._role(m.get('role', '')) or 'unknown'}, only plain members are removed"
        if normalize.member_tier(user)["pays"] or (m.get("metadata") or {}).get("msbs"):
            return "pays (a subscription would end at once); handle it in Skool itself"
        return ""

    @mcp.tool()
    def remove_members(community_slug: str, member_ids: str,
                       confirm: bool = False) -> dict:
        """Remove members (admin; not a ban). member_ids: comma-separated
        skool_ids from list_members, max 10. Never: staff, payers, you.
        """
        from .http import REJECTED_STATUSES, SkoolHTTPError, SkoolSecurityChallenge

        ids = list(dict.fromkeys(_csv_arg(member_ids)))
        if not ids:
            return {"status": "REFUSED — no member_ids given; nothing was changed."}
        if len(ids) > REMOVE_MAX:
            return {"status": f"REFUSED — at most {REMOVE_MAX} members per call "
                              f"({len(ids)} given); nothing was changed."}
        client = _get_client()
        users = client.members(community_slug)
        if users.capped_by_role:
            return {"status": "REFUSED — you are a regular member of this community; "
                              "only its admins can remove members. Nothing was changed."}
        if users.incomplete:
            return {"status": "REFUSED — Skool did not hand over the whole member list, "
                              "so these members could not be checked; try again later. "
                              "Nothing was changed."}
        my_id = (client.self_user() or {}).get("id", "")
        me = next((u for u in users if u.get("id") == my_id), None)
        if not me or (me.get("member") or {}).get("role") != "group-admin":
            return {"status": "REFUSED — only an admin or the owner of this community "
                              "can remove members. Nothing was changed."}
        by_id = {}
        for u in users:
            by_id[u.get("id")] = u
            by_id[(u.get("member") or {}).get("id")] = u
        remove, refused = [], []
        for i in ids:
            user = by_id.get(i)
            if user is None:
                refused.append({"id": i, "reason": f"not a member of {community_slug}"})
                continue
            rec = normalize.member(user)
            who = {"member_id": user["member"]["id"], "skool_id": user.get("id", ""),
                   "name": rec["name"], "first_name": rec.get("first_name", ""),
                   "last_name": rec.get("last_name", ""),
                   "last_active": rec["last_active"]}
            reason = _removal_refusal(user, my_id)
            if reason:
                refused.append({**who, "reason": reason})
            elif all(r["member_id"] != who["member_id"] for r in remove):
                remove.append(who)
        if not remove:
            return _jsonable({"status": "REFUSED — none of these members can be removed; "
                                        "nothing was changed.", "refused": refused})
        if not confirm:
            out = _draft(f"DRAFT — nothing was changed; {len(remove)} would be removed",
                         "would_remove", remove, prose=False,
                         not_verified="Whether Skool emails the removed member is "
                                      "not known.")
            out["refused"] = refused
            return _jsonable(out)
        sent, failed = [], []
        for who in remove:
            try:
                client.remove_member(who["member_id"])
            except SkoolSecurityChallenge:
                raise
            except SkoolHTTPError as e:
                if e.status in REJECTED_STATUSES or not e.status:
                    raise  # Skool turned us away: nothing more may go out
                failed.append({**who, "error": f"HTTP {e.status}"})
                continue
            sent.append(who)
        # Read back: the write emptied the read cache, so this is Skool's state.
        after = client.members(community_slug)
        still = {u.get("id") for u in after}
        removed = [w for w in sent if w["skool_id"] not in still]
        unconfirmed = [w for w in sent if w["skool_id"] in still]
        if after.incomplete:
            unconfirmed, removed = sent, []
        status = (f"removed {len(removed)}" if not unconfirmed and not failed else
                  f"removed {len(removed)}; SENT, NOT CONFIRMED {len(unconfirmed)}; "
                  f"failed {len(failed)}")
        return _jsonable({"status": status, "removed": removed,
                          "sent_not_confirmed": unconfirmed, "failed": failed,
                          "refused": refused})

    @mcp.tool()
    def send_dm(
        channel_id: str, content: str, attachments: str = "", confirm: bool = False
    ) -> dict:
        """Send a REAL direct message into an existing chat channel (ids via list_chat_channels).

        attachments: comma-separated LOCAL FILE PATHS (images, PDFs, GIFs, ...).
        """
        from .formatting import link_bare_urls

        content = link_bare_urls(content)
        if not confirm:
            return _draft("DRAFT — nothing was sent", "would_send", {
                "channel_id": channel_id,
                "content": content,
                "attachments": _attachment_preview(attachments),
            })
        client = _get_client()
        dm_limit.precheck(client)  # before an attachment is uploaded
        ids: list[str] = []
        if _local_paths(attachments):
            # A DM has no community slug — the file is owned by the group the
            # channel belongs to, so read that off the channel itself. The
            # messages endpoint returns the channel object in one call; listing
            # /self/chat-channels instead cannot work: Skool refuses limit > 30
            # there, and accounts have hundreds of channels.
            from .http import REJECTED_STATUSES, SkoolHTTPError, SkoolSecurityChallenge

            try:
                gid = (client.chat_messages(channel_id, count=1)
                       .get("channel") or {}).get("group_id") or ""
            except SkoolSecurityChallenge:
                raise  # not an "unknown channel": Skool asked a security question
            except SkoolHTTPError as e:
                # 401/403/429 or a network error: not an "unknown channel" either,
                # and nothing more may go out after them.
                if e.status in REJECTED_STATUSES or not e.status:
                    raise
                gid = ""
            if not gid:
                raise ValueError(f"Unknown channel {channel_id} — cannot attach files.")
            ids = [
                client.upload_file(gid, p)["id"]
                for p in _local_paths(attachments)
            ]
        sent = client.send_dm(channel_id, content, attachments=ids)
        return {"status": "sent", "message": _brief(sent)}

    # -- classroom writes (docs/API.md §7) ------------------------------------

    @mcp.tool()
    def create_course(
        community_slug: str,
        title: str,
        description: str = "",
        privacy: int = 0,
        min_access_level: int = 0,
        min_tier: int = 0,
        draft: bool = True,
        confirm: bool = False,
    ) -> dict:
        """Create a classroom course (a top-level tile) in the community.

        description is plain text. privacy: 0 open to all members, 1 private
        (with min_tier: from that tier up, 2 = Premium), 2 unlocks at
        gamification level min_access_level (1-9).
        draft=true (default) keeps it INVISIBLE to members until publish_course.
        """
        would = {"community": community_slug, "title": title,
                 "description": description, "privacy": privacy,
                 "min_access_level": min_access_level, "min_tier": min_tier,
                 "created_as_invisible_draft": draft}
        if not confirm:
            return _draft("DRAFT — nothing was created", "would_create", would)
        created = _get_client().create_course(
            community_slug, title, desc=description, privacy=privacy,
            min_access_level=min_access_level, min_tier=min_tier, draft=draft)
        return {"status": "created", "course": _brief(created)}

    @mcp.tool()
    def create_course_item(
        course_id: str,
        title: str,
        parent_id: str = "",
        folder: bool = False,
        content: str = "",
        video_link: str = "",
        draft: bool = False,
        confirm: bool = False,
    ) -> dict:
        """Add a folder (folder=true) or a page to a course (ids via get_course_tree).

        parent_id: empty = directly in the course, or a folder's id. content is
        the page body — plain text works (it is converted to Skool's rich-text
        format), or pass a ready "[v2]…" TipTap string. video_link embeds a
        YouTube/Loom/Vimeo video on the page.
        """
        would = {"course_id": course_id, "title": title,
                 "parent_folder": parent_id or "(course root)",
                 "kind": "folder" if folder else "page",
                 "content": content[:500], "video_link": video_link, "draft": draft}
        if not confirm:
            return _draft("DRAFT — nothing was created", "would_create", would)
        created = _get_client().create_course_item(
            course_id, title, parent_id=parent_id, folder=folder,
            content=content, video_link=video_link, draft=draft)
        return {"status": "created", "item": _brief(created)}

    # What an edit does not touch. The draft does not contact Skool, so it
    # names the fields rather than their values.
    _KEPT_ON_CONFIRM = (
        "everything not passed here: a course's settings; a page's title, text, "
        "uploaded video, outside video link and typed transcript (read fresh "
        "from its course on confirm and sent along); its attachments, which "
        "Skool keeps when they are not sent")

    @mcp.tool()
    def update_course_item(
        item_id: str,
        title: str = "",
        content: str = "",
        privacy: int = -1,
        min_access_level: int = -1,
        min_tier: int = -1,
        confirm: bool = False,
    ) -> dict:
        """Rename or rewrite a course, folder or page (ids via get_course_tree).

        Only what you pass changes; the rest (a course's settings, a page's
        title, text, video, transcript and attachments) is kept. A page or folder needs its course read with
        get_course_tree first. content: plain text or "[v2]…" TipTap. privacy:
        0 open, 1 private (+ min_tier), 2 unlocks at level (+ min_access_level).
        """
        fields: dict = {}
        if title:
            fields["title"] = title
        if content:
            fields["desc"] = content
        if privacy >= 0:
            fields["privacy"] = privacy
        if min_access_level >= 0:
            fields["min_access_level"] = min_access_level
        if min_tier >= 0:
            fields["min_tier"] = min_tier
        if not fields:
            raise ValueError("Nothing to update — pass title, content or a setting.")
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_update",
                          {"item_id": item_id, **fields,
                           "kept_on_confirm": _KEPT_ON_CONFIRM},
                          prose="desc" in fields or "title" in fields)
        updated = _get_client().update_course_item(item_id, fields)
        return {"status": "updated", "item": _brief(updated)}

    @mcp.tool()
    def publish_course(course_id: str, published: bool = True, confirm: bool = False) -> dict:
        """Publish a course (visible to all members!) or pull it back to an invisible draft."""
        if not confirm:
            return {"status": "DRAFT — nothing was changed",
                    "would_set": {"course_id": course_id,
                                  "state": "published (VISIBLE to members)" if published else "draft (hidden)"},
                    "next_step": "Show this to the user; call again with confirm=true once they approve."}
        _get_client().set_course_state(course_id, published)
        return {"status": "published" if published else "unpublished", "course_id": course_id}

    @mcp.tool()
    def move_course_item(item_id: str, position: int, confirm: bool = False) -> dict:
        """Reorder a course/folder/page among its siblings (position = 0-based target index).

        This does not change the parent. To move a page into a folder or out of
        one, use move_course_to_folder (read from Skool's page code, not run live
        yet); until that has been tried, recreating the page in the target folder
        is the proven way.
        """
        if not confirm:
            return {"status": "DRAFT — nothing was moved",
                    "would_move": {"item_id": item_id, "to_position": position},
                    "next_step": "Call again with confirm=true to move it."}
        _get_client().move_course_item(item_id, position)
        return {"status": "moved", "item_id": item_id, "position": position}

    @mcp.tool()
    def delete_course_item(item_id: str, client_id: str = "", confirm: bool = False) -> dict:
        """DELETE a course, folder or page. Cannot be undone.

        Deleting a COURSE deletes everything in it and additionally needs
        client_id: a 32-hex id that passed Skool's email-code check
        (docs/API.md §7.6) — without it Skool answers "invalid client ID".
        Deleting a FOLDER does NOT delete its pages — they move to the course
        root. Delete the pages first if they should go too.
        """
        if not confirm:
            return {"status": "DRAFT — nothing was deleted",
                    "would_delete": {"item_id": item_id},
                    "next_step": "Show this to the user; call again with confirm=true once they approve."}
        _get_client().delete_course_item(item_id, client_id=client_id)
        return {"status": "deleted", "item_id": item_id}

    # -- course settings: drip, folder, share key, import (docs/API.md §7.8) ------
    # Read from Skool's page code, not run live by catknows. Each draft sends
    # nothing and does not contact Skool, and carries a fixed `not_verified` text.
    # No community slug on three of them (like publish_course): the ids name the
    # target. The share key is a credential: `import_course` never shows it back,
    # `create_course_share_key` hands it to its caller and nothing else.

    _NV_DRIP = (
        "Not verified: who the server lets switch drip (the web client shows it in a "
        "page's menu); whether a course or folder id works as well as a page id; and "
        "what drip does to members who already have access. The server wants days "
        "1-999 in both directions, so switching off sends 1 when no days are given. "
        "The current setting is not read first, so the draft cannot show it."
    )
    _NV_MOVE_TO_FOLDER = (
        "Run live on 2026-12-19: a page moves into a folder of its course, and Skool "
        "refuses a folder as course_id (HTTP 400, a folder cannot go into a folder). "
        "Not verified: where the page lands among the new folder's pages (the call "
        "sets the parent only; `move_course_item` reorders afterwards), and a parent "
        "in another course."
    )
    _NV_SHARE_KEY = (
        "Not verified, not run: what Skool answers besides `code`, and whether a second "
        "call gives the same key or a new one. The key is an ACCESS CODE: anybody who "
        "holds it can duplicate the whole course into any community (Skool's own warning "
        "in the dialog), so hand it only to the person the user names and never post or "
        "store it. The web client offers it to the owner of the community only (read from "
        "its code). catknows keeps the key out of its audit log (only a short fingerprint "
        "of the answer is logged) and out of error messages; this tool's answer is the "
        "one place it appears."
    )
    _NV_IMPORT = (
        "Not verified, not run: what Skool answers (the web client then only says 'Import "
        "in progress' and waits for a notice, only 1 course at a time), whether the copy "
        "arrives as a draft or already PUBLISHED and visible to members, where it lands in "
        "the classroom, and whether importing needs a paid plan. Check get_classroom "
        "afterwards, and unpublish the copy with publish_course if it is visible and "
        "should not be. catknows keeps the key out of its audit log and error messages, "
        "and this draft does not show it; it still sits in this conversation, so do not "
        "paste it anywhere else."
    )

    @mcp.tool()
    def set_course_drip(course_id: str, enabled: bool, days: int = 0,
                        confirm: bool = False) -> dict:
        """Switch drip (timed release) on or off for ONE page, and set after how many days it opens.

        With drip on, a member sees the page `days` days after they join. course_id
        is a PAGE's id (from get_course_tree). enabled=true needs days from 1 to
        999; enabled=false needs none. There is no default direction: say which one
        you mean.
        """
        from .client import SkoolClient

        days = SkoolClient.check_course_drip(enabled, days)
        SkoolClient.course_action_path(course_id, "update-drip")  # refuse a bad id up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was changed", "would_set_drip",
                {"course_id": course_id, "enabled": enabled, "days": days,
                 "does": (f"release the page {days} days after a member joins" if enabled
                          else "switch drip off for the page")},
                prose=False, not_verified=_NV_DRIP)
        answer = _get_client().set_course_drip(course_id, enabled, days)
        return {"status": "drip_set", "course_id": course_id, "enabled": enabled,
                "days": days, "answer": _brief(answer)}

    @mcp.tool()
    def move_course_to_folder(course_id: str, parent_id: str, confirm: bool = False) -> dict:
        """Move a page into a folder, or back out to the course root (ids via get_course_tree).

        course_id is the page's id. parent_id is the folder's id (type `set` in
        get_course_tree), or the id of the course itself to take the page out of its
        folder. Only the parent changes; reorder with move_course_item afterwards.
        Pages only, never a folder into a folder.
        """
        from .client import SkoolClient

        SkoolClient.course_parent_path(course_id, parent_id)  # bad or equal ids up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was moved", "would_move",
                {"course_id": course_id, "parent_id": parent_id,
                 "does": ("make parent_id the new parent of course_id (a folder, or the "
                          "course itself for 'no folder')")},
                prose=False, not_verified=_NV_MOVE_TO_FOLDER)
        answer = _get_client().move_course_to_folder(course_id, parent_id)
        return {"status": "moved", "course_id": course_id, "parent_id": parent_id,
                "answer": _brief(answer)}

    @mcp.tool()
    def create_course_share_key(course_id: str, confirm: bool = False) -> dict:
        """Get the SHARE KEY of one of your courses: an access code that lets whoever holds it duplicate the course into any community.

        Owner only. THE KEY IS A CREDENTIAL: give it only to the person the user
        names, never post, store or log it. The other side imports it with
        import_course. course_id is the course's id (get_classroom).
        """
        from .client import SkoolClient

        SkoolClient.course_action_path(course_id, "clone-code")  # refuse a bad id up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was requested", "would_create_share_key",
                {"course_id": course_id,
                 "does": ("ask Skool for this course's share key; whoever holds the key can "
                          "duplicate the whole course into any community")},
                prose=False, not_verified=_NV_SHARE_KEY)
        answer = _get_client().create_course_share_key(course_id)
        code = answer.get("code") if isinstance(answer, dict) else None
        if not isinstance(code, str) or not code:
            from .http import SkoolHTTPError
            raise SkoolHTTPError(
                "Skool answered the share-key request without a `code` (the answer is not "
                "shown: it may hold the key). The request was sent, so a key may exist.")
        return {"status": "share_key_created", "course_id": course_id, "code": code,
                "warning": ("This key is an access code: whoever holds it can duplicate the "
                            "whole course into any community. Hand it only to the person the "
                            "user names; do not post, store or paste it anywhere else.")}

    @mcp.tool()
    def import_course(course_id: str, community_slug: str, clone_code: str,
                      confirm: bool = False) -> dict:
        """Import (duplicate) a course INTO this community with a share key its owner gave you.

        clone_code is the 64-character share key (from the owner's
        create_course_share_key). course_id is the SOURCE course: the first 32
        characters of the key, and it must match. The copy runs on Skool's side and
        can take a while; only 1 course may be imported at a time. Check
        get_classroom afterwards to see whether it arrived as a draft or visible to
        members. Use a key only if its owner gave it to the user for this.
        """
        from .client import SkoolClient

        SkoolClient.check_import_course(course_id, clone_code)  # refuse bad input up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was imported", "would_import",
                {"community": community_slug, "course_id": course_id,
                 "clone_code": f"{len(clone_code)} characters (not shown)",
                 "does": "copy the whole course this key belongs to into the community"},
                prose=False, not_verified=_NV_IMPORT)
        answer = _get_client().import_course(course_id, community_slug, clone_code)
        return {"status": "import_started", "community": community_slug,
                "course_id": course_id, "answer": _brief(answer)}

    # -- calendar events ---------------------------------------------------------
    # Read from Skool's page code; create, read, update, delete run live on 2026-12-10
    # (docs/API.md §5.11). The web client shows the buttons to community admins
    # only; whether the server enforces the same is not verified.

    def _calendar_event_object(
        title: str, description: str, start_time: str, end_time: str, timezone: str,
        reminder_disabled: int, location_type: int, location_info: str,
        privacy: str, recurrence: str, cover_image: str = "",
    ) -> dict:
        """Skool's event object from the flat tool arguments.

        Whatever was not given (empty text, 0, -1) is left out, not sent as blank.
        Times and timezone go through as given, nothing is converted.
        `cover_image` is a local path: it is checked here and the event gets a
        placeholder, which `_with_cover` swaps for the address on confirm.
        """
        meta: dict = {}
        if title:
            meta["title"] = title
        if description:
            meta["description"] = description
        if timezone:
            meta["timezone"] = timezone
        if reminder_disabled >= 0:
            meta["reminder_disabled"] = reminder_disabled
        if cover_image:
            _refuse_local_file("Cover pictures from a file")
            from .client import SkoolClient
            SkoolClient.check_calendar_cover(cover_image)
            meta["cover_image"] = _COVER_ON_CONFIRM
        if location_type:
            loc: dict = {"location_type": location_type}
            if location_info:
                loc["location_info"] = location_info
            # JSON text, as Skool's form sends it (no spaces, like JSON.stringify).
            meta["location"] = json.dumps(loc, separators=(",", ":"), ensure_ascii=False)
        elif location_info:
            raise ValueError("location_info needs a location_type.")
        if privacy:
            meta["privacy"] = privacy
        event: dict = {}
        if start_time:
            event["start_time"] = start_time
        if end_time:
            event["end_time"] = end_time
        if meta:
            event["metadata"] = meta
        if recurrence:
            try:
                event["recurrence"] = json.loads(recurrence)
            except ValueError:
                raise ValueError("recurrence must be JSON text of an object.") from None
            if not isinstance(event["recurrence"], dict):
                raise ValueError("recurrence must be JSON text of an object.")
        from .client import SkoolClient
        SkoolClient.check_calendar_event(event)  # a draft must not promise what would fail
        return event

    # Fixed texts for the drafts: what only a live run can settle travels with the
    # draft, because a docstring is not seen by the human who confirms.
    # A draft does not contact Skool, so it cannot know the community's id. The
    # body it shows is built by the same call as the one that is sent
    # (`SkoolClient.calendar_event_body`), with this text in place of the id.
    _GROUP_ID_ON_CONFIRM = "(the community's id, looked up from community_slug on confirm)"
    _COVER_ON_CONFIRM = "(the cover picture's address, set when it is uploaded on confirm)"
    _NV_CALENDAR_COVER = (
        " cover_image is a placeholder too: the picture is uploaded only on confirm "
        "and goes up as it is (Skool's own form crops to 1460 x 752 first)."
    )

    def _cover_preview(cover_image: str) -> dict:
        """The cover file for the draft (name, type, size); nothing is uploaded."""
        if not cover_image:
            return {}
        f = Path(cover_image)
        return {"cover_image_file": {
            "file": f.name,
            "type": mimetypes.guess_type(f.name)[0] or "application/octet-stream",
            "size_bytes": f.stat().st_size,
            "path": str(f),
        }}

    def _with_cover(client, community_slug: str, event: dict, cover_image: str) -> dict:
        """The event with its cover uploaded: the placeholder becomes the address."""
        if not cover_image:
            return event
        url = client.upload_calendar_cover(community_slug, cover_image)
        return {**event, "metadata": {**event["metadata"], "cover_image": url}}

    _NV_CALENDAR_GROUP_ID = (
        " `event` is the request body as it goes out, except group_id: that is the "
        "community's id, which catknows looks up from community_slug only on confirm, "
        "so the draft shows a placeholder for it."
    )
    _NV_CALENDAR_CREATE = (
        "start_time, end_time and timezone go out exactly as shown, nothing is "
        "converted. Run live: 2027-12-30T10:00:00+01:00 with Europe/Berlin; Skool "
        "requires start_time, end_time, title and timezone."
        + _NV_CALENDAR_GROUP_ID
    )
    _NV_CALENDAR_UPDATE = (
        "`event` holds only the new values. Skool resets every field an update "
        "leaves out, so on confirm catknows reads the current event and sends it "
        "whole with these values on top: what is not shown here stays as it is. A "
        "draft does not contact Skool, so it cannot show the current event; group_id "
        "is a placeholder for the community's id, looked up on confirm. With "
        "from_occurrence_id Skool splits the series: that occurrence and the later "
        "ones become a new event with a new id, and a count in the series rule "
        "counts from there again."
    )
    _NV_CALENDAR_DELETE = (
        "This draft cannot show the event's title. Make sure the user knows which "
        "event belongs to this id before they confirm."
    )

    def _calendar_scope(from_occurrence_id: str) -> str:
        if from_occurrence_id:
            return "this occurrence and all following ones of the series"
        return "the whole event (every occurrence)"

    @mcp.tool()
    def create_calendar_event(
        community_slug: str,
        title: str = "",
        start_time: str = "",
        end_time: str = "",
        description: str = "",
        timezone: str = "",
        reminder_disabled: int = -1,
        location_type: int = 0,
        location_info: str = "",
        privacy: str = "",
        recurrence: str = "",
        cover_image: str = "",
        confirm: bool = False,
    ) -> dict:
        """Create a calendar event in the community.

        title max 30 characters, description max 300. Empty / 0 / -1 = not
        sent. Skool requires title, start_time, end_time and timezone, sent
        as given (e.g. 2027-01-30T18:00:00+01:00 and Europe/Berlin).
        reminder_disabled: 0 = reminder email 1 day before, 1 = none.
        location_type: 1 Zoom, 2 Meet, 3 Address, 4 Link (location_info = the link
        or address), 5 Skool call, 6 Skool webinar (5, 6: NO location_info).
        privacy: JSON text, {"privacy_type": 0} all members, 1 on/above a level (+
        "min_access_level" 1-9), 2 a course (+ "access_course"), 3 on/above a tier
        (+ "min_tier" 1-3).
        recurrence: JSON text of {"frequency": "daily" | "weekly" | "monthly" |
        "yearly", "interval", "days", "month_day", "position", "until", "count"}.
        cover_image: ONE local picture file, not on the hosted service (max 20 MB,
        best 1460 x 752 px, not cropped).
        """
        event = _calendar_event_object(title, description, start_time, end_time, timezone,
                                       reminder_disabled, location_type, location_info,
                                       privacy, recurrence, cover_image)
        if not confirm:
            from .client import SkoolClient
            return _draft("DRAFT — nothing was created", "would_create",
                          {"community": community_slug,
                           "event": SkoolClient.calendar_event_body(
                               _GROUP_ID_ON_CONFIRM, event),
                           **_cover_preview(cover_image)},
                          not_verified=_NV_CALENDAR_CREATE
                          + (_NV_CALENDAR_COVER if cover_image else ""))
        client = _get_client()
        created = client.create_calendar_event(
            community_slug, _with_cover(client, community_slug, event, cover_image))
        return {"status": "created", "event": _brief(created)}

    @mcp.tool()
    def update_calendar_event(
        community_slug: str,
        event_id: str,
        title: str = "",
        start_time: str = "",
        end_time: str = "",
        description: str = "",
        timezone: str = "",
        reminder_disabled: int = -1,
        location_type: int = 0,
        location_info: str = "",
        privacy: str = "",
        recurrence: str = "",
        cover_image: str = "",
        from_occurrence_id: str = "",
        confirm: bool = False,
    ) -> dict:
        """Change an EXISTING calendar event.

        Same fields and limits as create_calendar_event. Pass only what changes:
        the rest of the event is read on confirm and kept; a field cannot be
        emptied. event_id and occurrence_id come from get_calendar.
        from_occurrence_id empty = the whole event; set = that occurrence and all
        following ones (Skool splits the series: they get a new event id).
        """
        event = _calendar_event_object(title, description, start_time, end_time, timezone,
                                       reminder_disabled, location_type, location_info,
                                       privacy, recurrence, cover_image)
        if not event:
            raise ValueError("Nothing to update: pass at least one field.")
        from .client import SkoolClient
        SkoolClient.calendar_event_path(event_id, from_occurrence_id)  # refuse a bad id up front
        if not confirm:
            meta = event.get("metadata", {})
            return _draft("DRAFT — nothing was changed", "would_update",
                          {"community": community_slug, "event_id": event_id,
                           "from_occurrence_id": from_occurrence_id,
                           "applies_to": _calendar_scope(from_occurrence_id),
                           "event": SkoolClient.calendar_event_body(
                               _GROUP_ID_ON_CONFIRM, event),
                           **_cover_preview(cover_image)},
                          prose="title" in meta or "description" in meta,
                          not_verified=_NV_CALENDAR_UPDATE
                          + (_NV_CALENDAR_COVER if cover_image else ""))
        client = _get_client()
        group_id = client.group_id_for(community_slug, for_write=True)  # archived guard
        current = client.get_calendar_event(event_id, from_occurrence_id)
        if current.get("group_id") != group_id:
            raise ValueError("That event does not belong to this community.")
        if from_occurrence_id and "recurrence" not in current:
            # One occurrence comes back with its own times and without the
            # series rule (measured 2026-12-10); the rule is on the event.
            rule = client.get_calendar_event(event_id).get("recurrence")
            if rule:
                current = {**current, "recurrence": rule}
        # Read first, upload second: a failed read must not leave a picture behind.
        event = SkoolClient.merged_calendar_event(
            current, _with_cover(client, community_slug, event, cover_image))
        updated = client.update_calendar_event(
            event_id, SkoolClient.calendar_event_body(group_id, event),
            from_occurrence_id=from_occurrence_id)
        return {"status": "updated", "event": _brief(updated)}

    @mcp.tool()
    def delete_calendar_event(community_slug: str, event_id: str,
                              from_occurrence_id: str = "", confirm: bool = False) -> dict:
        """PERMANENTLY delete a calendar event. This cannot be undone.

        from_occurrence_id empty = the whole event, every occurrence; set = that
        occurrence and all following ones of the series. The draft shows the
        id, not the title: make sure the user knows which event it is.
        """
        from .client import SkoolClient
        SkoolClient.calendar_event_path(event_id, from_occurrence_id)  # refuse a bad id up front
        if not confirm:
            return _draft("DRAFT — nothing was deleted", "would_delete",
                          {"community": community_slug, "event_id": event_id,
                           "from_occurrence_id": from_occurrence_id,
                           "applies_to": _calendar_scope(from_occurrence_id)},
                          prose=False, not_verified=_NV_CALENDAR_DELETE)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        client.delete_calendar_event(event_id, from_occurrence_id=from_occurrence_id)
        return {"status": "deleted", "event_id": event_id,
                "from_occurrence_id": from_occurrence_id}

    # -- small post actions ------------------------------------------------------
    # Read from Skool's page code, not run live by catknows (docs/API.md §5.12).
    # Skool calls a category a "label". A tool takes the community slug for the
    # archived-community guard and the audit line; the id of the post, comment
    # or category is what names the target. Each draft sends nothing and does
    # not contact Skool; actions with an unchecked side effect carry a fixed
    # `not_verified` text in the draft.

    def _skool():
        """The SkoolClient class, imported on use (its HTTP stack is not needed to list tools)."""
        from .client import SkoolClient
        return SkoolClient

    _NV_VOTE = (
        "Not verified: what Skool does when `old` is not the vote it has stored for "
        "this account (the call sends exactly the old and new you passed). Skool "
        "answers a quick series of likes with 429 'Liking too fast'."
    )
    _NV_PIN_POST = (
        "Not verified: catknows sends an empty object {} here, as the autopilot does, "
        "while Skool's own client sends no body. The autopilot got HTTP 400 once in 8 "
        "days, cause unclear. The web client offers pinning to group admins only; the "
        "server rule is not verified."
    )
    _NV_CREATE_CATEGORY = (
        "Not verified: Skool's category form stops at 10 categories (the server's "
        "limit is not known) and catknows does not count them, so whether Skool refuses "
        "one more shows only in its answer. No description is sent. The draft shows "
        "the values flat; what is sent is {group_id, metadata}."
    )
    _NV_RENAME_CATEGORY = (
        "Not verified: only display_name is sent, and Skool's own form always sends "
        "name, sort and write role together, so a name-only update is not something "
        "the web client does. Whether Skool then keeps the category's sort and write "
        "role is not checked live. The current name is not read back."
    )
    _NV_DELETE_CATEGORY = (
        "Not verified: what Skool answers when the category still has posts and no "
        "migrate_to is given (its web client does not offer that), and what happens "
        "to the last category of a community. Skool's client reads the category "
        "first and then deletes; catknows sends the delete alone. The name is not "
        "read back. Deleting cannot be undone."
    )
    _NV_ABOUT = (
        "Not verified: which format Skool wants for the About text (plain text or "
        '"[v2]" TipTap): it goes out exactly as shown. This REPLACES the whole About '
        "description. Skool's editor allows 1000 plain characters; a longer text is "
        "probably refused."
    )
    _NV_BENEFITS_FREE = (
        "Not verified live: the free tier's lines go through Skool's general group "
        "update. catknows sends only the lines, then compares name, description, "
        "pricing model, privacy, prices and products before and after, and says "
        "SENT, CHECK GROUP if anything else changed. This REPLACES every free line."
    )
    _NV_JOIN_QUESTIONS = (
        "Not verified live: the calls come from Skool's page code. catknows sends one "
        "call per change, at least 15 s apart, stops at the first error and reads the "
        "questions back. With several calls this takes up to about a minute: do not "
        "call again while it runs. While the questions stay switched on, applicants "
        "may see the in-between states. It never touches answers people already gave."
    )

    def _join_draft_id(now: dict, calls: list) -> str:
        """A short fingerprint of Skool's list and the planned calls, for the confirm."""
        import hashlib

        blob = json.dumps({"enabled": now["enabled"], "questions": now["questions"],
                           "calls": calls}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]
    _NV_COMMENTS = (
        "Not verified: who the server lets switch comments (the web client offers it to "
        "admins and moderators) and whether existing comments stay visible while "
        "comments are off. Skool's page code handles a 409 ('Comments have been "
        "disabled') for a new comment on such a post (read from the code, not run)."
    )
    _NV_PIN_COMMENT = (
        "Not verified: the web client allows one pinned comment per post; whether a "
        "second pin is refused or replaces the first is the server's rule. post_id is "
        "the post the comment sits under, comment_id the comment's own id."
    )

    @mcp.tool()
    def vote_post(community_slug: str, post_id: str, old: str = "", new: str = "up",
                  confirm: bool = False) -> dict:
        """Like a post, or take your like back.

        Like: old="" new="up". Take it back: old="up" new="". No other values (no
        downvote).
        """
        _skool().check_post_vote(old, new)
        _skool().post_action_path(post_id, "vote")  # refuse a bad id up front
        if not confirm:
            liking = new == "up"
            return _draft(
                "DRAFT — nothing was voted", "would_vote" if liking else "would_unvote",
                {"community": community_slug, "post_id": post_id, "old": old, "new": new,
                 "does": "like the post" if liking else "take the like back"},
                prose=False, not_verified=_NV_VOTE)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        answer = client.vote_post(post_id, old, new)
        return {"status": "voted" if new == "up" else "vote_taken_back", "post_id": post_id,
                "answer": _brief(answer)}

    @mcp.tool()
    def pin_post(community_slug: str, post_id: str, pinned: bool = True,
                 confirm: bool = False) -> dict:
        """Pin a post to the top of the community feed (pinned=true), or unpin it (pinned=false).

        Group admins only. Pinning to a course page is not available here.
        """
        _skool().check_flag(pinned, "pinned")
        _skool().post_action_path(post_id, "pin" if pinned else "unpin")  # bad id up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was pinned" if pinned else "DRAFT — nothing was unpinned",
                "would_pin" if pinned else "would_unpin",
                {"community": community_slug, "post_id": post_id,
                 "does": "pin the post to the feed" if pinned else "unpin the post from the feed"},
                prose=False, not_verified=_NV_PIN_POST)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        answer = client.pin_post(post_id, pinned=pinned)
        return {"status": "pinned" if pinned else "unpinned", "post_id": post_id,
                "answer": _brief(answer)}

    @_action
    def create_category(community_slug: str, display_name: str, default_sort: str,
                        post_write_role: int, confirm: bool = False) -> dict:
        """Create a feed category (Skool calls it a label) in the community, as the logged-in user.

        display_name: at most 30 characters, public. default_sort: newest-cm (shown
        as "Default", latest activity), newest ("New"), best-1w ("Top (week)") or
        best-1m ("Top (month)"). post_write_role: 4 = members and admins may post in
        it, 3 = admins only. There are no defaults: choose the values with the user.
        Skool's form stops at 10 categories. The answer carries the new category's
        id.
        """
        _skool().check_category_name(display_name)
        _skool().check_category_options(default_sort, post_write_role)
        if not confirm:
            return _draft(
                "DRAFT — nothing was created", "would_create",
                {"community": community_slug, "display_name": display_name,
                 "default_sort": default_sort, "post_write_role": post_write_role,
                 "who_may_post": "admins only" if post_write_role == 3 else "members and admins"},
                not_verified=_NV_CREATE_CATEGORY)
        created = _get_client().create_category(
            community_slug, display_name, default_sort=default_sort,
            post_write_role=post_write_role)
        return {"status": "created", "category": _brief(created)}

    @_action
    def rename_category(community_slug: str, category_id: str, display_name: str,
                        confirm: bool = False) -> dict:
        """Rename an EXISTING feed category (Skool calls it a label), as the logged-in user.

        category_id is the `category_id` of a post from list_posts. display_name: at
        most 30 characters, public. Only the name changes.
        """
        _skool().check_category_name(display_name)
        _skool().category_path(category_id)  # refuse a bad id up front
        if not confirm:
            return _draft("DRAFT — nothing was renamed", "would_rename",
                          {"community": community_slug, "category_id": category_id,
                           "display_name": display_name},
                          not_verified=_NV_RENAME_CATEGORY)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        updated = client.rename_category(category_id, display_name)
        return {"status": "renamed", "category": _brief(updated)}

    @_action
    def delete_category(community_slug: str, category_id: str, migrate_to: str = "",
                        confirm: bool = False) -> dict:
        """PERMANENTLY delete a feed category (Skool calls it a label). This cannot be undone.

        category_id is the `category_id` of a post from list_posts, or the id
        create_category answered. migrate_to is the id of ANOTHER category: every
        post of the deleted one moves there first. Leave it empty only for a
        category without posts. At least 1 category must remain.
        """
        _skool().category_delete_path(category_id, migrate_to)  # refuse bad ids up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was deleted", "would_delete",
                {"community": community_slug, "category_id": category_id,
                 "migrate_to": migrate_to or "(none: the category must have no posts)",
                 "does": ("move every post of this category into the other one, then "
                          "delete the category" if migrate_to else "delete the category")},
                prose=False, not_verified=_NV_DELETE_CATEGORY)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        answer = client.delete_category(category_id, migrate_to=migrate_to)
        return {"status": "deleted", "category_id": category_id, "migrate_to": migrate_to,
                "answer": _brief(answer)}

    @mcp.tool()
    def update_about_description(community_slug: str, description: str,
                                 confirm: bool = False) -> dict:
        """REPLACE the description on the community's public About page (admins).

        description is the whole new text, sent as given (Skool's editor allows
        1000 plain characters). Show the user the current text (about_text of
        get_community_about) next to the new one.
        """
        _skool().check_about_description(description)
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_update",
                          {"community": community_slug, "description": description},
                          not_verified=_NV_ABOUT)
        answer = _get_client().update_about_description(community_slug, description)
        return {"status": "updated", "answer": _brief(answer)}

    @mcp.tool()
    def set_tier_benefits(community_slug: str, tier: str, benefits: list[str],
                          confirm: bool = False) -> dict:
        """REPLACE the benefit lines one tier shows on the community's pricing cards (admin): free, standard, premium or vip.

        benefits is the whole new list, one line each: at most 6 lines of at
        most 88 characters (an emoji counts 2). A line ending in two newlines
        keeps the empty line after it, as get_community_about shows. Prices
        and members stay as they are. The answer says whether Skool shows
        them after.
        """
        skool = _skool()
        if tier not in skool.BENEFIT_TIERS:
            return {"status": f"REFUSED — tier must be one of: {', '.join(skool.BENEFIT_TIERS)}"}
        try:
            lines = skool.check_tier_benefits(benefits)
        except ValueError as e:
            return {"status": f"REFUSED — {e} Nothing was changed."}
        from .http import SkoolSecurityChallenge

        client = _get_client()
        before = client.community_about(community_slug)
        try:
            now = normalize.tier_benefits(before, tier)
        except ValueError as e:
            return {"status": f"REFUSED — {e}; nothing was changed."}
        shown = {"community": community_slug, "tier": tier,
                 "benefits_now": now["benefits"], "benefits_new": lines}
        if now["benefits"] == lines:
            return {"status": "unchanged — the tier shows these lines already", **shown}
        if not confirm:
            # The paid call is verified live (2026-12-20), the free one is not.
            return _draft("DRAFT — nothing was changed", "would_set_benefits", shown,
                          not_verified=_NV_BENEFITS_FREE if tier == "free" else "")
        client.set_tier_benefits(community_slug, tier, lines, product_id=now["product_id"])
        # The write is out. From here nothing raises except Skool's security
        # question: a failed read-back is reported, not thrown. The write emptied
        # the read cache, so this is Skool's own state.
        after, seen = None, None
        try:
            after = client.community_about(community_slug)
            seen = normalize.tier_benefits(after, tier)["benefits"]
            why = "Skool's About page shows other lines"
        except SkoolSecurityChallenge:
            raise
        except Exception as e:  # noqa: BLE001 — the write already went out
            why = f"reading back failed ({type(e).__name__}: {e})"
        # The free tier goes through Skool's general group update: everything
        # else about the community must look exactly as before.
        changed = normalize.group_changes(before, after) if after is not None else {}
        if changed:
            status = ("SENT, CHECK GROUP — other settings of the community look different "
                      "after the write; see group_changes and fix them in Skool")
        elif seen == lines:
            status = "benefits set"
        elif seen and [s.rstrip("\n") for s in seen] == [s.rstrip("\n") for s in lines]:
            status = "benefits set, but Skool keeps other line endings; compare benefits_read_back"
        else:
            status = f"SENT, NOT CONFIRMED — {why}; compare benefits_read_back"
        out = {"status": status, **shown, "benefits_read_back": seen}
        if changed:
            out["group_changes"] = changed
        return out

    @mcp.tool()
    def set_join_questions(community_slug: str, questions: list[dict] | None = None,
                           enabled: bool | None = None, confirm: bool = False,
                           draft_id: str = "") -> dict:
        """REPLACE the questions people answer when they request to join (admin), and/or switch them on or off.

        questions: the whole new list in order (omit = keep), at most 3 of
        {question, type, options}. type: text, options (2 to 4 options, only this
        type takes them) or email (one per community). Question max 150 chars,
        option max 100 (emoji counts 2), one line each. enabled omitted keeps it;
        removing every question while on needs enabled=false too. Confirm with
        the draft's draft_id; if Skool's list changed meanwhile, a new draft comes
        back. Calls go 15 s apart (applicants may see in-between states):
        don't call again meanwhile.
        """
        from .http import SkoolSecurityChallenge, _write_gap_s, turned_away

        skool = _skool()
        if questions is None and enabled is None:
            return {"status": "REFUSED — give questions, enabled or both; nothing was changed."}
        try:
            new = skool.check_join_questions(questions) if questions is not None else None
        except ValueError as e:
            return {"status": f"REFUSED — {e} Nothing was changed."}
        client = _get_client()
        # Fresh, not from the read cache: the calls go by index, so they must be
        # planned on Skool's list as it is now (draft and confirm alike).
        try:
            now = normalize.join_questions(client.community_about(community_slug, fresh=True))
        except ValueError as e:
            return {"status": f"REFUSED — {e}; nothing was changed."}
        new = now["questions"] if new is None else new
        on = now["enabled"] if enabled is None else bool(enabled)
        if enabled is True and not now["enabled"] and not new:
            return {"status": "REFUSED — switching on needs at least one question; "
                              "nothing was changed."}
        if on and not new and now["questions"]:
            return {"status": "REFUSED — the questions are switched on: to remove all of "
                              "them, pass enabled=false too (an empty list stays off); "
                              "nothing was changed."}
        calls = skool.plan_join_questions(now["questions"], new,
                                          enabled_now=now["enabled"], enabled_new=on)
        shown = {"community": community_slug,
                 "enabled_now": now["enabled"], "enabled_new": on,
                 "questions_now": now["questions"], "questions_new": new, "calls": calls}
        if not calls:
            return {"status": "unchanged — Skool shows these questions already", **shown}
        shown["takes_about_seconds"] = round(len(calls) * _write_gap_s())
        shown["draft_id"] = _join_draft_id(now, calls)
        if not confirm or draft_id != shown["draft_id"]:
            status = "DRAFT — nothing was changed"
            if confirm:
                status += (": Skool's questions are not what the approved draft showed"
                           if draft_id else ": confirm=true needs the draft_id of this draft")
                status += ". Show this draft and confirm again with its draft_id"
            out = _draft(status, "would_set_join_questions", shown,
                         prose=any(c["call"] in ("add", "update") for c in calls),
                         not_verified=_NV_JOIN_QUESTIONS)
            out["next_step"] = ("Show this draft to the user; once they approve, call again "
                                "with the same arguments, confirm=true and draft_id.")
            return out
        sent: list = []
        failed = None
        try:
            client.send_join_question_calls(community_slug, calls, sent=sent)
        except SkoolSecurityChallenge as e:
            if not sent:
                raise
            raise SkoolSecurityChallenge(
                e.code, e.method, e.path,
                stopped=f"set_join_questions stopped after {len(sent)} of {len(calls)} "
                        "calls; check the questions in Skool.") from e
        except Exception as e:  # noqa: BLE001 — some calls may be out already
            if isinstance(e, ValueError) and not sent:
                raise  # refused before anything went out (an archived community)
            failed = e
        if failed is not None and turned_away(failed):
            return {"status": f"STOPPED after {len(sent)} of {len(calls)} calls: Skool turned "
                              f"the account away ({failed}). Nothing more was sent or read; "
                              "check the questions in Skool before trying again.",
                    **shown, "calls_sent": len(sent), "read_back": None}
        # From here nothing raises except Skool's security question: the calls
        # that went out emptied the read cache, so this is Skool's own state.
        seen, why = None, ""
        try:
            seen = normalize.join_questions(client.community_about(community_slug, fresh=True))
        except SkoolSecurityChallenge:
            raise
        except Exception as e:  # noqa: BLE001 — the writes already went out
            why = f"reading back failed ({type(e).__name__}: {e})"
        if failed is not None:
            status = (f"STOPPED after {len(sent)} of {len(calls)} calls: call "
                      f"{len(sent) + 1} ({calls[len(sent)]['call']}) failed "
                      f"({type(failed).__name__}: {failed}). Nothing more was sent; "
                      + ("read_back shows where the questions stand now."
                         if seen is not None else why + "."))
        elif seen is None:
            status = f"SENT, NOT CONFIRMED — {why}; check the questions in Skool"
        elif seen["questions"] == new and seen["enabled"] == on:
            status = "join questions set"
        else:
            status = "SENT, NOT CONFIRMED — Skool shows other questions; compare read_back"
        return {"status": status, **shown, "calls_sent": len(sent), "read_back": seen}

    @mcp.tool()
    def set_post_comments(community_slug: str, post_id: str, enabled: bool,
                          confirm: bool = False) -> dict:
        """Turn comments OFF (enabled=false) or back ON (enabled=true) for one post.

        Skool offers this to admins and moderators. post_id comes from list_posts.
        There is no default: say which direction you mean.
        """
        _skool().check_flag(enabled, "enabled")
        _skool().post_action_path(post_id, "enable-comments" if enabled else "disable-comments")
        if not confirm:
            return _draft(
                "DRAFT — nothing was changed",
                "would_enable_comments" if enabled else "would_disable_comments",
                {"community": community_slug, "post_id": post_id,
                 "does": "turn comments on" if enabled else "turn comments off"},
                prose=False, not_verified=_NV_COMMENTS)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        answer = client.set_post_comments(post_id, enabled=enabled)
        return {"status": "comments_enabled" if enabled else "comments_disabled",
                "post_id": post_id, "answer": _brief(answer)}

    @mcp.tool()
    def pin_comment(community_slug: str, post_id: str, comment_id: str, pinned: bool = True,
                    confirm: bool = False) -> dict:
        """Pin one comment to the top of its post (pinned=true), or unpin it (pinned=false).

        post_id is the post the comment sits under, comment_id the comment's own id
        (both from get_post_comments / list_posts). Skool offers this to admins and
        moderators; one pinned comment per post.
        """
        _skool().check_flag(pinned, "pinned")
        _skool().comment_pin_path(post_id, comment_id, pinned=pinned)  # bad ids up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was pinned" if pinned else "DRAFT — nothing was unpinned",
                "would_pin_comment" if pinned else "would_unpin_comment",
                {"community": community_slug, "post_id": post_id, "comment_id": comment_id,
                 "does": "pin the comment" if pinned else "unpin the comment"},
                prose=False, not_verified=_NV_PIN_COMMENT)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        answer = client.pin_comment(post_id, comment_id, pinned=pinned)
        return {"status": "comment_pinned" if pinned else "comment_unpinned",
                "post_id": post_id, "comment_id": comment_id, "answer": _brief(answer)}

    @mcp.tool()
    def follow_post(community_slug: str, post_id: str, follow: bool = True,
                    confirm: bool = False) -> dict:
        """Follow a post (follow=true, the bell on the post) or stop following it (follow=false).

        post_id comes from list_posts.
        """
        _skool().check_flag(follow, "follow")
        _skool().post_action_path(post_id, "follow" if follow else "unfollow")  # bad id up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was changed", "would_follow" if follow else "would_unfollow",
                {"community": community_slug, "post_id": post_id,
                 "does": "follow the post" if follow else "stop following the post"},
                prose=False)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived guard
        answer = client.follow_post(post_id, follow=follow)
        return {"status": "followed" if follow else "unfollowed", "post_id": post_id,
                "answer": _brief(answer)}

    # -- chat read marks (docs/API.md §5.13) ------------------------------------
    # Both change the unread state of the account, nothing else. No slug and no
    # archived guard: a chat belongs to no single community. The draft does not
    # contact Skool.

    _NV_MARK_READ = (
        "Not verified: what `last` does on the server. Skool's page sends the id of the "
        "chat message that just came into view, and no `last` when the newest message is "
        "in view or when a chat is marked read from the channel list; catknows sends "
        "exactly the text you passed. Also not verified: whether the other person can see "
        "that you read the chat. Anything that looks for unread chats "
        "(list_chat_channels with unread_only, a poller) stops seeing this one as unread."
    )
    _NV_MARK_ALL_READ = (
        "Not verified: what Skool answers, and whether the other people can see that you "
        "read their chats. This marks EVERY chat of the account as read at once, and "
        "there is no way back for all of them in one call: anything that looks for unread "
        "chats (list_chat_channels with unread_only, a poller) sees none afterwards."
    )

    @_action
    def mark_chat_read(channel_id: str, last: str = "", confirm: bool = False) -> dict:
        """Mark ONE chat (DM channel) as read for the logged-in account, so its unread counter drops.

        channel_id comes from list_chat_channels. `last` is optional: the id of a
        chat message, sent exactly as given (its effect is not verified); leave it
        empty to mark the whole chat.

        This changes what looks unread.
        """
        _skool().chat_read_path(channel_id, last or None)  # bad ids up front
        if not confirm:
            return _draft(
                "DRAFT — nothing was marked as read", "would_mark_read",
                {"channel_id": channel_id,
                 "last": last or "(none: the whole chat)",
                 "does": (f"mark this chat as read, sending last={last} (a chat message id; "
                          "what Skool does with it is not verified)" if last
                          else "mark the whole chat as read")},
                prose=False, not_verified=_NV_MARK_READ)
        answer = _get_client().mark_chat_read(channel_id, last or None)
        return {"status": "marked_read", "channel_id": channel_id,
                "answer": _brief(answer)}

    @_action
    def mark_all_chats_read(confirm: bool = False) -> dict:
        """Mark ALL chats of the logged-in account as read at once: every chat in every community, not one.

        For one chat use mark_chat_read. Afterwards nothing looks unread
        (list_chat_channels with unread_only finds none).

        Tell the user plainly that it is every chat of the account.
        """
        if not confirm:
            return _draft(
                "DRAFT — nothing was marked as read", "would_mark_all_read",
                {"scope": "ALL chats of the logged-in Skool account",
                 "does": ("mark EVERY chat of this account as read: all channels in all "
                          "communities, not just one")},
                prose=False, not_verified=_NV_MARK_ALL_READ)
        answer = _get_client().mark_all_chats_read()
        return {"status": "all_chats_marked_read", "answer": _brief(answer)}


    # -- the write gaps closed on 2026-12-19 (docs/API.md §5.14) -----------------
    # First contact by DM, notification marks and switches, the unread mark of a
    # chat, community pictures, About media, the own profile, duplicating in the
    # classroom, category order and sidebar links. All were run live against a
    # test community on 2026-12-19 unless the tool's `not_verified` says otherwise.

    _NV_START_DM = (
        "Not verified: a FIRST contact. Run live only against a chat that already "
        "existed (Skool then returns that chat and creates nothing). Writing to "
        "somebody for the first time is the riskiest thing an account can do on "
        "Skool: it allows 10 new chats per week (HTTP 429 after that), and accounts "
        "that open many get flagged. One at a time, each approved by the user."
    )
    _NV_MARK_ALL_NOTIFICATIONS = (
        "Not verified, never run by catknows: the call is read from Skool's page code "
        "(the bell's \"Mark all as read\"). It CANNOT be taken back: there is no call "
        "that marks them unread again in one go, and which ones were unread is lost."
    )
    _NV_PROFILE = (
        "Not verified: every field except bio (bio was run live; location, the links "
        "and myers_briggs are read from Skool's page code and go out the same way). "
        "The profile is public on every community of the account."
    )
    _NV_ABOUT_MOVE = (
        "Not verified: move=1 (one place back) is read from Skool's page code; "
        "move=-1 was run live."
    )

    @mcp.tool()
    def start_dm(community_slug: str, user_id: str, content: str,
                 confirm: bool = False) -> dict:
        """Send a REAL direct message to a member you may have NO chat with yet (opens the chat first).

        user_id is the member's `id` from list_members or search_members; the
        community is one you share with them. If a chat exists, the message goes
        there and `new_conversation` is false; send_dm does the same with a
        channel_id. FIRST CONTACT IS THE RISKIEST ACTION ON SKOOL: never in
        bulk. Skool allows 10 new chats a week. If that limit is reached the tool
        says so: stop, do not retry.
        """
        _skool().chat_request_path(user_id, "g")  # a bad id up front
        if not isinstance(content, str) or not content.strip():
            raise ValueError("content is required: the message text.")
        if not confirm:
            return _draft("DRAFT — nothing was sent", "would_send", {
                "community": community_slug, "user_id": user_id, "content": content,
                "does": ("open the chat with this member if there is none yet, then send "
                         "the message"),
            }, not_verified=_NV_START_DM)
        from .http import SkoolHTTPError

        client = _get_client()
        dm_limit.precheck(client, new_chat=True)
        gid = client.group_id_for(community_slug, for_write=True)
        try:
            opened = client.open_chat(user_id, gid)
        except SkoolHTTPError as e:
            if e.status == 429:
                # "10 per week" is Skool's own page text for this answer (its page
                # code); neither the 429 nor existing chats going on was seen live.
                raise SkoolHTTPError(
                    "Skool's limit for new chats is reached: it allows 10 new chats per week. "
                    "Nothing was sent. Chats you already have still work, use send_dm there. "
                    "Do not retry a new chat now, with this member or any other.",
                    429) from e
            raise
        channel_id = ((opened or {}).get("channel") or {}).get("id") or ""
        if not channel_id:
            raise SkoolHTTPError("Skool opened no chat (no channel id in its answer); "
                                 "nothing was sent.")
        sent = client.send_dm(channel_id, content)
        return {"status": "sent", "channel_id": channel_id,
                "new_conversation": bool((opened or {}).get("created")),
                "message": _brief(sent)}

    @_action
    def mark_chat_unread(channel_id: str, confirm: bool = False) -> dict:
        """Mark ONE chat (DM channel) as unread for the logged-in account, to come back to it later.

        channel_id comes from list_chat_channels. The counterpart of
        mark_chat_read, which takes the mark away again. The other person sees
        nothing of it.
        """
        _skool().chat_read_path(channel_id)  # a bad id up front
        if not confirm:
            return _draft("DRAFT — nothing was marked as unread", "would_mark_unread",
                          {"channel_id": channel_id, "does": "mark this chat as unread"},
                          prose=False)
        answer = _get_client().mark_chat_unread(channel_id)
        return {"status": "marked_unread", "channel_id": channel_id,
                "answer": _brief(answer)}

    @_action
    def mark_notification_read(notification_id: str, read: bool = True,
                               confirm: bool = False) -> dict:
        """Mark ONE notification as read, or as unread again with read=false.

        notification_id is the `id` of a get_notifications row. The notification
        must be among the newest 150 of the account.
        """
        from .client import _id_segment

        _id_segment(notification_id, "notification_id")
        _skool().check_flag(read, "read")
        if not confirm:
            return _draft(
                "DRAFT — nothing was marked", "would_mark",
                {"notification_id": notification_id,
                 "does": f"mark this notification as {'read' if read else 'unread'}"},
                prose=False)
        client = _get_client()
        msg = client.find_notification(notification_id)
        if not msg:
            raise ValueError("No notification with that id among the newest 150 of this "
                             "account; nothing was marked.")
        answer = client.mark_notification(notification_id, msg.get("created_at"), read=read)
        return {"status": "marked_read" if read else "marked_unread",
                "notification_id": notification_id, "answer": _brief(answer)}

    @_action
    def mark_all_notifications_read(community_slug: str = "", category: str = "",
                                    confirm: bool = False) -> dict:
        """Mark ALL notifications as read at once: of the whole account, or of one community. NOT reversible.

        Without community_slug it is every notification of the account. category
        narrows it (mentions, comments, following, requests, new_posts,
        recordings). For a single one use mark_notification_read.

        Tell the user plainly that this cannot be undone.
        """
        if category and category not in _skool().NOTIFICATION_CATEGORIES:
            raise ValueError("category must be one of "
                             f"{', '.join(_skool().NOTIFICATION_CATEGORIES)}")
        if not confirm:
            scope = (f"all notifications of the community {community_slug}" if community_slug
                     else "ALL notifications of the logged-in Skool account")
            return _draft(
                "DRAFT — nothing was marked as read", "would_mark_all_read",
                {"scope": scope + (f", category {category}" if category else ""),
                 "does": "mark every one of them as read. THIS CANNOT BE UNDONE."},
                prose=False, not_verified=_NV_MARK_ALL_NOTIFICATIONS)
        answer = _get_client().mark_all_notifications_read(
            community_slug=community_slug, category=category)
        return {"status": "all_notifications_marked_read", "answer": _brief(answer)}

    @mcp.tool()
    def set_notification_setting(key: str, enabled: bool, confirm: bool = False) -> dict:
        """Switch one notification setting of the account on or off: chat-emails, new-follower or global-likes."""
        if key not in _skool().NOTIFICATION_SETTINGS:
            raise ValueError(f"key must be one of {', '.join(_skool().NOTIFICATION_SETTINGS)}")
        _skool().check_flag(enabled, "enabled")
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_set",
                          {"key": key, "value": "on" if enabled else "off"}, prose=False)
        answer = _get_client().set_notification_setting(key, enabled)
        return {"status": "set", "key": key, "value": "on" if enabled else "off",
                "answer": _brief(answer)}

    def _picture_source(value: str, name: str) -> dict:
        """A picture argument as the draft shows it: an address, or a local file."""
        if value.startswith("https://"):
            return {"address": value}
        if value.lower().startswith("http://"):
            raise ValueError(f"{name}: a picture address must start with https://")
        return _attachment_preview(value)[0]

    @mcp.tool()
    def set_community_images(community_slug: str, icon: str = "", cover: str = "",
                             favicon: str = "", cover_small: str = "",
                             confirm: bool = False) -> dict:
        """Replace a community's icon (the small square logo) and/or its cover picture. Admins only.

        icon and cover are each a LOCAL FILE PATH of a picture (uploaded on
        confirm), or a picture address (https://...) to put an earlier picture
        back. favicon and cover_small take addresses only and are for putting
        back exactly: pass the four values of `previous`. Left out, they follow
        icon and cover. Removing a picture is not built.

        The draft shows the addresses now as `current`: keep them, they are the
        only way back.
        """
        if not icon and not cover:
            raise ValueError("Nothing to set: give icon, cover or both.")
        for name, value in (("favicon", favicon), ("cover_small", cover_small)):
            if value and not value.startswith("https://"):
                raise ValueError(f"{name} takes a picture address (https://...) only.")
        if (favicon and not icon) or (cover_small and not cover):
            raise ValueError("favicon goes with icon, cover_small with cover.")
        shown = {name: _picture_source(value, name)
                 for name, value in (("icon", icon), ("cover", cover)) if value}
        client = _get_client()
        current = client.community_images(community_slug)
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_set",
                          {"community": community_slug, **shown,
                           **({"favicon": favicon} if favicon else {}),
                           **({"cover_small": cover_small} if cover_small else {}),
                           "current": current}, prose=False)
        client.group_id_for(community_slug, for_write=True)  # archived: stop before uploading
        addresses = {"favicon": favicon, "cover_small": cover_small}
        for name, value in (("icon", icon), ("cover", cover)):
            if not value:
                continue
            if value.startswith("https://"):
                addresses[name] = value
                continue
            urls = client.file_urls(client.upload_file(community_slug, value))
            addresses[name] = urls["original"]
            if name == "cover" and not cover_small:
                addresses["cover_small"] = urls["medium"]
        sent = client.set_community_images(
            community_slug, icon=addresses.get("icon", ""), favicon=addresses["favicon"],
            cover=addresses.get("cover", ""), cover_small=addresses["cover_small"])
        return {"status": "updated", "previous": current, "sent": sent}

    @_action
    def add_about_media(community_slug: str, image: str, confirm: bool = False) -> dict:
        """Add a picture to the community's public About page (appended at the end). Admins only.

        image is ONE local file path of a picture, uploaded on confirm. Videos
        are not built. The pictures on the page and their ids: `media` of
        get_community_about. Reorder with move_about_media.
        """
        paths = _csv_arg(image)
        if len(paths) != 1:
            raise ValueError("image must be exactly one local file path.")
        preview = _attachment_preview(image)[0]
        if not confirm:
            return _draft("DRAFT — nothing was added", "would_add",
                          {"community": community_slug, "image": preview}, prose=False)
        client = _get_client()
        client.group_id_for(community_slug, for_write=True)  # archived: stop before uploading
        file_obj = client.upload_file(community_slug, paths[0])
        answer = client.add_about_image(community_slug, file_obj["id"],
                                        client.file_urls(file_obj))
        return {"status": "added", "file_id": file_obj["id"], "answer": _brief(answer)}

    @_action
    def move_about_media(community_slug: str, attachment_id: str, move: int = -1,
                         confirm: bool = False) -> dict:
        """Move one picture or video of the About page one place: move=-1 forward, move=1 back.

        attachment_id is the `attachment_id` in `media` of get_community_about.
        One place per call.
        """
        from .client import _id_segment

        _id_segment(attachment_id, "attachment_id")
        if isinstance(move, bool) or move not in _skool().ABOUT_MEDIA_MOVES:
            raise ValueError("move must be -1 (one place forward) or 1 (one place back).")
        if not confirm:
            return _draft(
                "DRAFT — nothing was moved", "would_move",
                {"community": community_slug, "attachment_id": attachment_id,
                 "does": "move it one place " + ("forward" if move < 0 else "back")},
                prose=False, not_verified=_NV_ABOUT_MOVE if move > 0 else "")
        answer = _get_client().move_about_media(community_slug, attachment_id, move)
        return {"status": "moved", "attachment_id": attachment_id, "move": move,
                "answer": _brief(answer)}

    @_action
    def remove_about_media(community_slug: str, attachment_id: str,
                           confirm: bool = False) -> dict:
        """Remove one picture or video from the community's About page. Admins only.

        attachment_id is the `attachment_id` in `media` of get_community_about;
        note its address first if the user may want it back (the file itself may
        be gone afterwards).
        """
        from .client import _id_segment

        _id_segment(attachment_id, "attachment_id")
        if not confirm:
            return _draft("DRAFT — nothing was removed", "would_remove",
                          {"community": community_slug, "attachment_id": attachment_id},
                          prose=False)
        answer = _get_client().remove_about_media(community_slug, attachment_id)
        return {"status": "removed", "attachment_id": attachment_id,
                "answer": _brief(answer)}

    def _own_profile_fields(client) -> dict:
        """The editable fields of the own profile as they are now ("" = empty)."""
        user = client.own_profile() or {}
        user = user.get("user") if isinstance(user.get("user"), dict) else user
        md = user.get("metadata") or {}
        def camel(key: str) -> str:
            head, *rest = key.split("_")
            return head + "".join(part.title() for part in rest)

        return {k: md.get(k) or md.get(camel(k)) or "" for k in _skool().PROFILE_FIELDS}

    @mcp.tool()
    def update_my_profile(bio: str = "", location: str = "", website: str = "",
                          instagram: str = "", facebook: str = "", linkedin: str = "",
                          twitter: str = "", youtube: str = "", tiktok: str = "",
                          myers_briggs: str = "", confirm: bool = False) -> dict:
        """Change the logged-in user's OWN public profile: bio, location, links. Never anyone else's.

        Only what you pass changes (emptying a field is not built). bio at most
        150 characters; links are full https:// addresses. Name, e-mail,
        password, picture and payment are out of reach. The result carries the
        old values as `previous`.
        """
        given = {"bio": bio, "location": location, "link_website": website,
                 "link_instagram": instagram, "link_facebook": facebook,
                 "link_linkedin": linkedin, "link_twitter": twitter,
                 "link_youtube": youtube, "link_tiktok": tiktok,
                 "myers_briggs": myers_briggs}
        fields = _skool().check_profile_fields({k: v for k, v in given.items() if v})
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_update", fields,
                          not_verified=_NV_PROFILE)
        client = _get_client()
        previous = _own_profile_fields(client)
        answer = client.update_own_profile(fields)
        return {"status": "updated", "changed": sorted(fields),
                "previous": {k: previous.get(k, "") for k in fields},
                "answer": _brief(answer)}

    @mcp.tool()
    def duplicate_course_item(item_id: str, confirm: bool = False) -> dict:
        """Duplicate a classroom page or folder (ids via get_course_tree). The copy is a draft named "(Copy) ...".

        The copy lands next to the original; a folder's copy takes its pages
        along. Move it with move_course_to_folder / move_course_item, rename and
        publish it with update_course_item. Do not pass a whole course's id: a
        course copy can only be deleted on skool.com with an e-mail confirmation.
        """
        _skool().course_action_path(item_id, "duplicate")  # a bad id up front
        if not confirm:
            return _draft("DRAFT — nothing was duplicated", "would_duplicate",
                          {"item_id": item_id,
                           "does": "create a draft copy of this page or folder next to it"},
                          prose=False)
        answer = _get_client().duplicate_course_item(item_id)
        return {"status": "duplicated", "item_id": item_id,
                "next_step": "get_course_tree shows the copy and its id.",
                "answer": _brief(answer)}

    @_action
    def move_category(community_slug: str, category_id: str, position: int,
                      confirm: bool = False) -> dict:
        """Move a post category to another place in the community's category list. Admins only.

        category_id is the `category_id` of a list_posts row; position is the new
        place, counted from 1. The other categories shift. Skool moves one place per
        request, so a move over several places takes that many requests (about 15
        seconds each).
        """
        _skool().category_path(category_id)  # a bad id up front
        if isinstance(position, bool) or not isinstance(position, int) or position < 1:
            raise ValueError("position must be the new place in the list, counted from 1.")
        client = _get_client()
        old, count = client.category_place(community_slug, category_id)
        if position > count:
            raise ValueError(f"position must be 1..{count}: the community has {count} categories.")
        if position == old:
            raise ValueError(f"The category already is at place {old}: nothing to move.")
        if not confirm:
            return _draft("DRAFT — nothing was moved", "would_move",
                          {"community": community_slug, "category_id": category_id,
                           "from_place": old, "to_place": position, "of": count,
                           "requests": abs(position - old)},
                          prose=False)
        answer = client.move_category(community_slug, old, position)
        return {"status": "moved", "category_id": category_id, "from_place": old,
                "to_place": position, "answer": _brief(answer)}

    @_action
    def create_sidebar_link(community_slug: str, url: str, label: str,
                            confirm: bool = False) -> dict:
        """Add a link to the community's sidebar (the "Links" box), at the end. Admins only.

        url is a full address (https://...), label the text members see.
        """
        _skool().check_sidebar_link(url, label)
        if not confirm:
            return _draft("DRAFT — nothing was added", "would_add",
                          {"community": community_slug, "url": url, "label": label},
                          prose=False)
        answer = _get_client().create_sidebar_link(community_slug, url, label)
        return {"status": "added", "answer": _brief(answer)}

    def _link_at(community_slug: str, position: int) -> dict:
        """The sidebar link at `position` as it is now, or a refusal that names how many there are."""
        _skool().check_link_position(position)
        links = _get_client().sidebar_links(community_slug)
        if position > len(links):
            raise ValueError(f"position must be 1..{len(links)}: the community has "
                             f"{len(links)} sidebar links.")
        link = links[position - 1] or {}
        return {"label": link.get("label") or "", "url": link.get("url") or ""}

    @_action
    def update_sidebar_link(community_slug: str, position: int, url: str, label: str,
                            confirm: bool = False) -> dict:
        """Replace one sidebar link of a community: both its address and its label. Admins only.

        position is the link's place from get_sidebar_links (counted from 1).
        Read the links first: url and label are both sent, so pass the old value
        for the one that stays.

        The draft shows the link now as `current`.
        """
        _skool().check_sidebar_link(url, label)
        current = _link_at(community_slug, position)
        if not confirm:
            return _draft("DRAFT — nothing was changed", "would_update",
                          {"community": community_slug, "position": position,
                           "url": url, "label": label, "current": current}, prose=False)
        answer = _get_client().update_sidebar_link(community_slug, position, url, label)
        return {"status": "updated", "position": position, "previous": current,
                "answer": _brief(answer)}

    @_action
    def delete_sidebar_link(community_slug: str, position: int,
                            confirm: bool = False) -> dict:
        """Delete one sidebar link of a community. Admins only.

        position is the link's place from get_sidebar_links (counted from 1).
        Read the links right before: the places shift with every delete, so
        never delete two in a row from one reading.

        The draft shows which link would go.
        """
        link = _link_at(community_slug, position)
        if not confirm:
            return _draft("DRAFT — nothing was deleted", "would_delete",
                          {"community": community_slug, "position": position, **link},
                          prose=False)
        answer = _get_client().delete_sidebar_link(community_slug, position)
        return {"status": "deleted", "position": position, "deleted": link,
                "answer": _brief(answer)}

    # -- merged tools: one entry in the catalog for a family of rare actions -----
    # Each dispatches to the actions above, which keep their checks, drafts and
    # not_verified texts unchanged.

    def _pick(action: str, takes: dict[str, tuple[str, ...]], **given) -> str:
        """The action, checked; an argument the action does not use is refused."""
        action = (action or "").strip().lower()
        if action not in takes:
            raise ValueError(f"action must be one of: {', '.join(takes)}.")
        extra = [k for k, v in given.items() if v and k not in takes[action]]
        if extra:
            raise ValueError(f"{', '.join(extra)} does not go with action={action}; "
                             "nothing was sent.")
        return action

    @mcp.tool()
    def mark_read(kind: str, id: str = "", unread: bool = False, community_slug: str = "",
                  category: str = "", confirm: bool = False) -> dict:
        """Mark chats or notifications as read, or one of them unread again.

        kind: chat or notification. id: one channel_id (list_chat_channels) or
        notification id (get_notifications). Without id: ALL chats of the
        account, or all notifications (community_slug and category, e.g.
        mentions, narrow them); that cannot be undone, tell the user plainly.
        unread=true marks the one id unread.
        """
        kind = _pick(kind, {"chat": (), "notification": ()})
        scoped = community_slug or category
        if unread and not id:
            raise ValueError("unread=true needs one id: only a single chat or "
                             "notification can be marked unread.")
        if scoped and (id or kind == "chat"):
            raise ValueError("community_slug and category only narrow ALL notifications "
                             "(kind=notification without id).")
        if kind == "chat":
            if not id:
                return mark_all_chats_read(confirm=confirm)
            if unread:
                return mark_chat_unread(id, confirm=confirm)
            return mark_chat_read(id, confirm=confirm)
        if not id:
            return mark_all_notifications_read(community_slug, category, confirm=confirm)
        return mark_notification_read(id, read=not unread, confirm=confirm)

    @mcp.tool()
    def edit_sidebar_link(community_slug: str, action: str, position: int = 0, url: str = "",
                          label: str = "", confirm: bool = False) -> dict:
        """Add, replace or delete a link in the community's sidebar (the "Links" box). Admins only.

        action: add (at the end), update or delete. position: the link's place
        in get_sidebar_links, from 1; read the links right before, places shift
        after a delete. url (https://...) and label (the text members see):
        update sends both, so pass the old value of the one that stays.
        """
        action = _pick(action, {"add": ("url", "label"),
                                "update": ("position", "url", "label"),
                                "delete": ("position",)},
                       position=position, url=url, label=label)
        if action == "add":
            return create_sidebar_link(community_slug, url, label, confirm=confirm)
        if action == "update":
            return update_sidebar_link(community_slug, position, url, label, confirm=confirm)
        return delete_sidebar_link(community_slug, position, confirm=confirm)

    @mcp.tool()
    def edit_about_media(community_slug: str, action: str, image: str = "",
                         attachment_id: str = "", move: int = -1,
                         confirm: bool = False) -> dict:
        """Add, move or remove a picture or video on the community's public About page. Admins only.

        action: add (image = ONE local picture file, appended at the end; videos
        are not built), move (one place: move=-1 forward, 1 back) or remove
        (note its address first if it may come back). attachment_id: from
        `media` of get_community_about.
        """
        action = _pick(action, {"add": ("image",),
                                "move": ("attachment_id", "move"),
                                "remove": ("attachment_id",)},
                       image=image, attachment_id=attachment_id, move=move != -1)
        if action == "add":
            return add_about_media(community_slug, image, confirm=confirm)
        if action == "move":
            return move_about_media(community_slug, attachment_id, move, confirm=confirm)
        return remove_about_media(community_slug, attachment_id, confirm=confirm)

    @mcp.tool()
    def edit_category(community_slug: str, action: str, category_id: str = "",
                      display_name: str = "", default_sort: str = "",
                      post_write_role: int = 0, position: int = 0, migrate_to: str = "",
                      confirm: bool = False) -> dict:
        """Create, rename, move or delete a feed category (Skool calls it a label). Admins only.

        action: create, rename, move or delete. category_id: the `category_id`
        of a list_posts row. display_name: at most 30 characters, public.
        create also needs default_sort (newest-cm = Default, newest, best-1w,
        best-1m) and post_write_role (4 members and admins post, 3 admins
        only): no defaults, choose them with the user. move: position = the new
        place, from 1 (one request per place). delete is PERMANENT: migrate_to
        = another category that gets its posts, empty only for one without.
        """
        action = _pick(action, {
            "create": ("display_name", "default_sort", "post_write_role"),
            "rename": ("category_id", "display_name"),
            "move": ("category_id", "position"),
            "delete": ("category_id", "migrate_to")},
            category_id=category_id, display_name=display_name, default_sort=default_sort,
            post_write_role=post_write_role, position=position, migrate_to=migrate_to)
        if action == "create":
            return create_category(community_slug, display_name, default_sort,
                                   post_write_role, confirm=confirm)
        if action == "rename":
            return rename_category(community_slug, category_id, display_name,
                                   confirm=confirm)
        if action == "move":
            return move_category(community_slug, category_id, position, confirm=confirm)
        return delete_category(community_slug, category_id, migrate_to, confirm=confirm)


# -- tool annotations ----------------------------------------------------------
# Clients (and the Anthropic connector directory) read these hints to decide
# what needs a confirmation prompt. Everything here talks to Skool, so all tools
# are open-world; the only question per tool is whether it changes anything.
#
# Set in one place rather than as a decorator argument on every tool: the safe
# default is "not read-only", so a tool added later is treated as a writer until
# someone lists it here on purpose. Failing closed beats a forgotten annotation.

_READ_ONLY = {
    "get_member_course_progress", "get_member_invoices",
    "get_notification_settings", "get_sidebar_links",
    "list_members", "list_posts", "get_post_comments", "get_post_likes",
    "get_member_profile", "get_follows", "get_community_about", "get_discovery",
    "get_discovery_rank", "get_community_report", "get_calendar", "get_classroom",
    "get_course_tree", "list_chat_channels", "read_dms", "list_my_communities",
    "get_post", "get_video_transcript", "get_notifications", "search_community", "search_skool", "list_join_requests", "get_revenue_leaderboard", "get_leaderboard",
    "search_members", "get_file_download_url", "get_community_rules", "get_community_levels",
    "get_join_questions",
}
# Acts as the user, visible to real members, can't be taken back.
_DESTRUCTIVE = {
    "create_post", "create_comment", "send_dm",
    "edit_post", "edit_comment", "delete_post", "delete_comment",
    "create_course", "create_course_item", "update_course_item",
    "publish_course", "move_course_item", "delete_course_item", "review_join_request",
    "set_member_tier", "remove_members",
    "create_calendar_event", "update_calendar_event", "delete_calendar_event",
    "vote_post", "pin_post", "edit_category",
    "update_about_description", "set_post_comments", "pin_comment", "follow_post",
    "mark_read",
    "set_course_drip", "move_course_to_folder", "create_course_share_key", "import_course",
    "start_dm", "set_notification_setting", "set_community_images", "edit_about_media",
    "update_my_profile", "duplicate_course_item", "edit_sidebar_link",
    "set_tier_benefits", "set_join_questions",
}

# Hosted-only tools that never talk to Skool: show_upgrade (upgrade_app.py)
# only reads this account's free-request count on the box.
_LOCAL_READ = {"show_upgrade"}


def _annotate_tools() -> None:
    # mcp._tool_manager is private SDK API — the decorator takes annotations
    # per tool, but that means repeating the same block on every tool. The
    # self-check asserts the annotations actually land, so an SDK rename
    # fails loudly instead of silently shipping unannotated tools.
    from mcp.types import ToolAnnotations

    for tool in mcp._tool_manager.list_tools():
        read_only = tool.name in _READ_ONLY or tool.name in _LOCAL_READ
        tool.annotations = ToolAnnotations(
            read_only_hint=read_only,
            # Only meaningful when read_only is false; writers that merely add
            # (a post, a DM) are not destructive in the "deletes data" sense,
            # but they are irreversible and public — flag them.
            destructive_hint=tool.name in _DESTRUCTIVE,
            # Reads hit a live community, so repeating one can return something
            # different; it just doesn't *change* anything.
            idempotent_hint=False,
            open_world_hint=tool.name not in _LOCAL_READ,
        )


_annotate_tools()


# -- a lean catalog --------------------------------------------------------------
# A client that loads every tool up front pays for the whole catalog on every
# request. Two things in it say nothing: the indentation a docstring has in the
# source, and the `title` pydantic derives from each argument's name ("Community
# Slug" for community_slug). Both go here, once, for every tool; no description
# loses a word. `test_catalog_lean.py` holds the line.

_SCHEMA_DATA = {"default", "const", "enum", "examples"}  # values, not schema


def _without_titles(node):
    """A JSON schema without its generated `title` strings."""
    if isinstance(node, dict):
        return {key: value if key in _SCHEMA_DATA else _without_titles(value)
                for key, value in node.items()
                if not (key == "title" and isinstance(value, str))}
    if isinstance(node, list):
        return [_without_titles(value) for value in node]
    return node


# The one word every write tool shares, said once per tool in its schema. The
# server enforces the rest (_draft_gate), so no description repeats it.
_CONFIRM_SAYS = "false = draft only"


def _lean_catalog() -> None:
    for tool in mcp._tool_manager.list_tools():
        tool.description = inspect.cleandoc(tool.description or "")
        tool.parameters = _without_titles(tool.parameters)
        for arg in _HIDDEN_ARGS:
            tool.parameters.get("properties", {}).pop(arg, None)
        confirm = tool.parameters.get("properties", {}).get("confirm")
        if confirm is not None:
            confirm["description"] = _CONFIRM_SAYS


_lean_catalog()


def main() -> None:
    if not _http_mode():
        mcp.run()  # stdio transport (default)
        return
    if sessions.enabled():
        quota.purge_if_due()  # old free-request rows go at start too, not only when someone counts
    # Streamable HTTP for remote/hosted use. Binds loopback by default: this
    # transport carries no auth yet, so a reverse proxy (Caddy) terminates TLS
    # and fronts it. CATKNOWS_HOST=0.0.0.0 has to be a deliberate choice.
    kwargs: dict[str, Any] = {
        "transport": "streamable-http",
        "host": os.environ.get("CATKNOWS_HOST", "127.0.0.1"),
        "port": int(os.environ.get("CATKNOWS_PORT", "8000")),
    }
    # The SDK's DNS-rebinding guard only accepts Host headers it knows, so
    # behind a proxy every request arrives as the *public* name and is
    # rejected with "Invalid Host header". Name the domain to let it through
    # — keep the guard on, don't disable it.
    domain = os.environ.get("CATKNOWS_DOMAIN", "").strip()
    if domain:
        from mcp.server.transport_security import TransportSecuritySettings

        kwargs["transport_security"] = TransportSecuritySettings(
            allowed_hosts=[domain, f"{domain}:443", "127.0.0.1", "localhost"],
            allowed_origins=[f"https://{domain}"],
        )
    mcp.run(**kwargs)


def _self_check() -> None:
    """Transport switch: python -m catknows.mcp_server --self-check

    Records what main() would run instead of actually serving.
    """
    calls: list[tuple] = []
    real_run, mcp.run = mcp.run, lambda *a, **kw: calls.append((a, kw))
    real_env = dict(os.environ)
    try:
        for var in ("CATKNOWS_HTTP", "CATKNOWS_HOST", "CATKNOWS_PORT"):
            os.environ.pop(var, None)
        main()
        assert calls == [((), {})], f"default must stay stdio, got {calls}"

        calls.clear()
        os.environ["CATKNOWS_HTTP"] = "1"
        main()
        (_, kw), = calls
        assert kw["transport"] == "streamable-http", kw
        assert kw["host"] == "127.0.0.1", f"must bind loopback unless asked, got {kw['host']}"
        assert kw["port"] == 8000, kw

        calls.clear()
        os.environ.update(CATKNOWS_HOST="0.0.0.0", CATKNOWS_PORT="9000")
        main()
        (_, kw), = calls
        assert (kw["host"], kw["port"]) == ("0.0.0.0", 9000), kw

        calls.clear()
        os.environ["CATKNOWS_HTTP"] = "0"  # only "1" flips it
        main()
        assert calls == [((), {})], f"CATKNOWS_HTTP=0 must stay stdio, got {calls}"

        # Behind a proxy the Host header is the public name; without the
        # domain in allowed_hosts the SDK answers "Invalid Host header".
        calls.clear()
        os.environ.update(CATKNOWS_HTTP="1", CATKNOWS_DOMAIN="mcp.example.app")
        main()
        (_, kw), = calls
        sec = kw["transport_security"]
        assert sec.enable_dns_rebinding_protection, "guard must stay on"
        assert "mcp.example.app" in sec.allowed_hosts, sec.allowed_hosts
        assert "https://mcp.example.app" in sec.allowed_origins, sec.allowed_origins

        calls.clear()
        os.environ.pop("CATKNOWS_DOMAIN")
        main()
        (_, kw), = calls
        assert "transport_security" not in kw, "no domain -> SDK defaults, not ours"
    finally:
        mcp.run = real_run
        os.environ.clear()
        os.environ.update(real_env)

    # Annotations: every tool carries them (catches an SDK rename of the
    # private manager), and nothing that writes claims to be read-only.
    tools = {t.name: t.annotations for t in mcp._tool_manager.list_tools()}
    assert tools, "no tools registered — did the tool manager move?"
    unannotated = [n for n, a in tools.items() if a is None]
    assert not unannotated, f"tools without annotations: {unannotated}"

    # forget_skool_session (hosted only) deletes the stored session: a writer.
    writers = {"login_to_skool", "update_catknows", "pull_to_vault", "forget_skool_session"} | _DESTRUCTIVE
    for name, ann in tools.items():
        expected = name in _READ_ONLY or name in _LOCAL_READ
        assert ann.read_only_hint is expected, f"{name}: read_only_hint={ann.read_only_hint}"
        assert ann.open_world_hint is (name not in _LOCAL_READ), \
            f"{name}: open_world_hint={ann.open_world_hint} (Skool tools are open-world, _LOCAL_READ is not)"
        if name in writers:
            assert not ann.read_only_hint, f"{name} writes — must not be read-only"
        assert ann.destructive_hint is (name in _DESTRUCTIVE), name
    assert not ((_READ_ONLY | _LOCAL_READ) & writers), "a tool cannot be both read-only and a writer"
    # A new tool in NEITHER set is annotated a writer by default. That fails
    # closed, but silently: a read tool then asks for confirmation forever and
    # nobody notices. Name it here on purpose, either way.
    unclassified = set(tools) - _READ_ONLY - _LOCAL_READ - writers
    assert not unclassified, (
        f"tools in neither _READ_ONLY nor _DESTRUCTIVE: {sorted(unclassified)} — "
        "add each one (see AGENTS.md)"
    )
    # The write tools only exist with CATKNOWS_ALLOW_WRITE=1; when they do, they
    # must be the destructive ones — a silent rename would drop the flag.
    # Registering them here is what lets one --self-check cover both modes.
    if os.environ.get("CATKNOWS_ALLOW_WRITE", "") == "1":
        assert _DESTRUCTIVE <= set(tools), f"write tools missing from registry: {tools.keys()}"
        # Posting is open again on hosted (the removals were replies on a third
        # level, fixed by reply_target), so no title says "paused" any more: the
        # client shows the tool name, as on the local server. What the model
        # reads must still say plainly that these write to the live community.
        for name, real in (("create_post", "Create a REAL post"),
                           ("create_comment", "Write a REAL comment")):
            assert tools[name].title is None, f"{name}: stale title {tools[name].title!r}"
            doc = mcp._tool_manager.get_tool(name).description or ""
            assert doc.startswith(real), f"{name} no longer says it writes for real"
        # The draft must describe the attachments before anything is uploaded,
        # and a bad path must fail at preview time, not mid-post.
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "report.pdf"
            pdf.write_bytes(b"%PDF-1.4 fake")
            if sessions.enabled():
                # The hosted server takes no path attachments at all (_local_paths).
                try:
                    _attachment_preview(str(pdf))
                    raise AssertionError("hosted must refuse path attachments")
                except ValueError as e:
                    assert "not available on the hosted service" in str(e), e
            else:
                (prev,) = _attachment_preview(str(pdf))
                assert prev["file"] == "report.pdf" and prev["type"] == "application/pdf", prev
                assert prev["size_bytes"] == 13, prev
                assert _attachment_preview("") == [], "no attachments -> empty preview"
                try:
                    _attachment_preview(str(Path(tmp) / "nope.pdf"))
                    raise AssertionError("missing attachment must raise at preview time")
                except ValueError:
                    pass
    else:
        assert not (_DESTRUCTIVE & set(tools)), "write tools must stay gated"

    # The write-audit log (D8) hangs off the tool wrapper. If a future SDK
    # bypasses mcp.tool (or somebody registers a tool the raw way), writes still
    # get logged — but with no tool name and no community, which is most of the
    # line's value. Catch that here rather than in the incident review.
    # Wrap without registering: a probe tool in the real catalog would ship to
    # users and trip the "every tool is documented" check in test_mcp_tools_doc.
    probe: dict = {}

    def _audit_probe(community_slug: str = "probe-slug", post_id: str = "probe-post") -> dict:
        probe.update(tool=audit.current_tool(), ctx=dict(audit._CONTEXT.get()))
        return {}

    wrapped = _with_audit_context(_audit_probe)
    wrapped()
    assert probe.get("tool") == "_audit_probe", (
        f"tool calls no longer carry an audit context (got {probe.get('tool')!r}) — "
        "the write log would lose the tool name (see catknows/audit.py)"
    )
    assert probe["ctx"].get("community") == "probe-slug", probe["ctx"]
    assert probe["ctx"].get("post_id") == "probe-post", probe["ctx"]
    # The wrapper must not eat the name or signature the SDK registers a tool by.
    assert wrapped.__name__ == "_audit_probe", wrapped.__name__
    assert "community_slug" in inspect.signature(wrapped).parameters, "signature lost"
    # Every registered tool went through the wrapper, so a raw registration
    # slipping past it (an SDK that stops calling mcp.tool) shows up here.
    assert all(t.name != "wrapper" for t in mcp._tool_manager.list_tools()), \
        "a tool registered under the wrapper's own name — functools.wraps was lost"

    # Comma-separated arguments: plain splitting posted a poll option as two
    # options ("Yes, the cat has served me" -> 3 options, still inside the valid
    # 2-10 range, so nothing complained). Escaping keeps old calls identical.
    assert _csv_arg("a,b") == ["a", "b"], "plain split must not change"
    assert _csv_arg(" a , b ") == ["a", "b"], "values are trimmed"
    assert _csv_arg("") == [], "empty argument -> no values"
    assert _csv_arg("a,,b") == ["a", "b"], "empty slots are dropped"
    assert _csv_arg("Yes\\, the cat has served me,Not yet") == [
        "Yes, the cat has served me", "Not yet"
    ], "an escaped comma stays inside its option"
    # Windows paths must survive: only \, is an escape, \n stays two chars.
    assert _csv_arg("C:\\new\\file.pdf") == ["C:\\new\\file.pdf"], "backslash kept"
    assert _csv_arg("one\\") == ["one\\"], "trailing backslash kept"

    print(f"mcp_server self-check OK ({len(tools)} tools annotated)")


if __name__ == "__main__":
    if "--self-check" in sys.argv:
        _self_check()
    else:
        main()
