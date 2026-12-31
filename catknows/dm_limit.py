"""Optional limits for direct messages, per Skool account (off by default).

    CATKNOWS_DM_PER_DAY           sent DMs, send_dm and start_dm together
    CATKNOWS_NEW_CHATS_PER_WEEK   newly opened chats (start_dm to somebody new)

Whole numbers from 1. Unset means no limit; anything else also means no limit,
with one line on stderr. The windows are the last 24 hours and the last 7 days,
not a calendar day or week. A week for new chats because Skool counts them so:
"You get 10 new chat conversations per week" (its page code, not seen live).

Enforced in `http._write_api2`, which every write passes, so tools, CLI and
Python callers cannot get around it. `precheck` only says no earlier, before a
tool reads or uploads something for a message that could not go out.

The key is the Skool user id inside the session token, so a new login of the
same account keeps counting. Without a readable id it is the token itself, and
then a new login starts at zero.

The count lives in this process's memory and nowhere else: no new stored user
data. The price: **a restart sets every count back to zero**, and two processes
(the server and a script next to it) count apart. It is a brake, not a ledger.
For new chats that matters most: any restart within the week forgets the chats
opened before it. Then only Skool's own limit stops the account, with HTTP 429,
and `start_dm` says so in plain words.

What counts is what Skool accepted. A refusal, a security question and a network
error use nothing up; after a network error Skool may still have the message, so
the count can be one too low there. A place is taken before the request and given
back when it fails, so parallel calls cannot overrun the limit.
"""

from __future__ import annotations

import math
import os
import re
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone

from .auth import token_user_id

_WINDOW_S = {"dm": 24 * 3600, "chat": 7 * 24 * 3600}
# An opened chat keeps a DM place for its first message, so that no other message
# takes the last one in between and an empty chat stays behind. start_dm sends
# right after opening; a caller that opens and never sends blocks it this long.
HOLD_S = 60

_ENV = {"dm": "CATKNOWS_DM_PER_DAY", "chat": "CATKNOWS_NEW_CHATS_PER_WEEK"}
_DM_PATH = re.compile(r"/channels/([^/?#]+)/messages(?:\?.*)?")
_OPEN_PATH = re.compile(r"/users/[^/?#]+/chat-request(?:\?.*)?")

_now = time.time  # wall clock: the refusal names a time. Swapped out by test_dm_limit.py
_lock = threading.Lock()
_used: dict[tuple[str, str], list[_Place]] = {}  # (kind, account) -> places taken
_told: set[tuple[str, str]] = set()  # unreadable values already reported


class DmLimitReached(ValueError):
    """The limit set for this account is reached; nothing was sent to Skool."""


class _Place:
    """One place in a window: taken until `until`, held for `channel` if that is set."""

    __slots__ = ("until", "channel")

    def __init__(self, until: float):
        self.until, self.channel = until, ""


def _limit(kind: str) -> int:
    """The configured limit, 0 for none."""
    raw = os.environ.get(_ENV[kind], "").strip()
    if not raw:
        return 0
    try:
        n = int(raw)
    except ValueError:
        n = 0
    if n >= 1:
        return n
    if (kind, raw) not in _told:
        _told.add((kind, raw))
        print(f"catknows: {_ENV[kind]}={raw[:40]!r} is not a whole number from 1, "
              "so this limit is off", file=sys.stderr)
    return 0


def _duration(minutes: int) -> str:
    if minutes >= 24 * 60:
        d, h = divmod(math.ceil(minutes / 60), 24)
        return f"{d} day{'' if d == 1 else 's'}" + (f" {h} h" if h else "")
    h, m = divmod(minutes, 60)
    return " ".join(p for p in (f"{h} h" if h else "", f"{m} min" if m or not h else "") if p)


def _refusal(kind: str, limit: int, free_at: float, now: float, dm_free: bool) -> DmLimitReached:
    minute = math.ceil(free_at / 60)  # rounded up: never name a time that is too early
    at = datetime.fromtimestamp(minute * 60, timezone.utc)
    when = (f"{at:%H:%M} UTC on {at:%B} {at.day}, {at.year} "
            f"(in about {_duration(max(1, math.ceil(minute - now / 60)))})")
    s = "" if limit == 1 else "s"
    what, then = ((f"direct message{s} in 24 hours", f"The next one can go out from {when}.")
                  if kind == "dm" else
                  (f"newly opened chat{s} in 7 days", f"The next new chat can be opened from {when}."))
    text = (f"This Skool account has reached the catknows limit of {limit} {what}, "
            f"so nothing was sent. {then} Do not retry before then.")
    if kind == "chat" and dm_free:
        text += " People you already have a chat with can still be reached with send_dm."
    return DmLimitReached(text)


def _check(kinds: dict[str, int], account: str, now: float) -> None:
    """Raise if one of these limits is full. Call with the lock held."""
    for key in list(_used):  # every account: one that never comes back must not stay
        _used[key] = [p for p in _used[key] if p.until > now]
        if not _used[key]:
            del _used[key]
    full = {}
    for kind, limit in kinds.items():
        until = sorted(p.until for p in _used.get((kind, account), ()))
        if len(until) >= limit:
            full[kind] = until[len(until) - limit]
    if full:
        kind = max(full, key=full.__getitem__)  # both full: the one that lasts longer
        raise _refusal(kind, kinds[kind], full[kind], now, "dm" not in full)


def _account(session) -> str:
    return token_user_id(session.auth_token) or session.auth_token or session.cookie_header


def _active(*kinds: str) -> dict[str, int]:
    return {k: n for k in kinds if (n := _limit(k))}


def precheck(client, *, new_chat: bool = False) -> None:
    """Raise `DmLimitReached` if this message could not go out now. Takes no place."""
    kinds = _active("dm", "chat") if new_chat else _active("dm")
    if kinds:
        with _lock:
            _check(kinds, _account(client.http.session), _now())


@contextmanager
def place(method: str, path_and_query: str, session):
    """Around one write: take its place in the limits, or raise `DmLimitReached`.

    Yields the function to call with Skool's answer once Skool accepted the
    write. Without that call the place is given back. Any other write passes.
    """
    message = _DM_PATH.fullmatch(path_and_query) if method == "post" else None
    opening = method == "post" and _OPEN_PATH.fullmatch(path_and_query) is not None
    kinds = _active("dm", "chat") if opening else _active("dm") if message else {}
    if not kinds:
        yield lambda answer: None
        return

    account, now = _account(session), _now()
    taken: dict[str, _Place] = {}
    with _lock:
        held = next((p for p in _used.get(("dm", account), ())
                     if message and p.channel == message[1] and p.until > now), None)
        if held:
            held.channel, held.until = "", now + _WINDOW_S["dm"]
            taken["dm"] = held
        else:
            _check(kinds, account, now)
            for kind in kinds:
                taken[kind] = _Place(now + _WINDOW_S[kind])
                _used.setdefault((kind, account), []).append(taken[kind])

    kept: set[str] = set()

    def accepted(answer) -> None:
        answer = answer if isinstance(answer, dict) else {}
        done = _now()
        with _lock:
            if message:
                taken["dm"].until = done + _WINDOW_S["dm"]
                kept.add("dm")
                return
            if "chat" in taken and answer.get("created") is not False:
                taken["chat"].until = done + _WINDOW_S["chat"]
                kept.add("chat")
            channel = answer.get("channel")
            channel = channel.get("id") if isinstance(channel, dict) else ""
            if "dm" in taken and channel:
                taken["dm"].channel, taken["dm"].until = channel, done + HOLD_S
                kept.add("dm")

    try:
        yield accepted
    finally:
        with _lock:
            for kind, p in taken.items():
                if kind not in kept and p in _used.get((kind, account), ()):
                    _used[(kind, account)].remove(p)
                    if not _used[(kind, account)]:
                        del _used[(kind, account)]
