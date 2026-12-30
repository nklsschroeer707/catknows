"""Free requests on the hosted server: 25 tool calls a month per Skool account.

Decided 2026-12-21: anyone can sign up on catknows.app, connect Skool and use
the hosted tools without paying. Every Skool account gets 25 free requests per
calendar month (UTC). After that the paid check in billing.py refuses as
before, with a pointer to Skool's plan picker for the catknows community.

What counts as a request: one tool call that billing.refusal() would refuse
today, and that returned something. The call takes its request up front (so
parallel calls cannot overrun 25) and gets it back through refund() when it
fails or writes nothing (mcp_server._counted): an error, a refusal, a confirm
that stopped. A draft that needed no Skool call never takes one; a draft that
read Skool keeps it and makes its own confirm free (mcp_server._draft_gate). Payers, founders and gift exceptions never reach this module, so they
are never counted and never limited. The dry run (CATKNOWS_KASSE_AB unset)
refuses no one, so it counts no one either.

Why per Skool account and not per catknows account: the Skool account is what
the tools act as, and it stays the same when someone opens a second catknows
account, or disconnects and reconnects. Those all share one allowance. The
limit is a nudge, not a lock: a new Skool account is free too, and connecting
one gives another 25. That is accepted on purpose; anyone who goes to that
trouble is better off with the free self-hosted version anyway.

Why the calendar month: one number per account and month, a reset date anyone
can say out loud ("January 1"), and nothing else to store. A rolling 30 days
would need a timestamp per request.

What is stored: the Skool user id, the month ("2026-12") and a count. No tool
name, no arguments, no content. Rows older than the current month and the two
before it are deleted on every count (allowed or not) and, independent of
any free request, at most once a day from any hosted tool call and at server
start (purge_if_due), so a row lives about three months at most. Deleting an
account: `python -m catknows.quota forget-account <subject>`, which takes the
stored session and the browser profile along (deploy/README.md). Disconnecting Skool does not delete the row:
that would hand out a fresh 25 for every reconnect.

Where: one SQLite file (CATKNOWS_QUOTA_DB, default
/var/lib/catknows/free-requests.sqlite, the service user's directory). The MCP
server writes it, the dashboard only reads. Every count is one IMMEDIATE
transaction, so threads and processes cannot both take the last request.

When the file cannot be used (disk full, broken file, locked for over 5 s) the
count moves to memory for this process, still capped at 25 per account and
month. Reason: a payer is never affected either way, and a free user keeps
what the website promises; the worst case is up to 25 more free requests per
restart while the file is broken, which the log line makes visible. Refusing
everyone on a broken file would tell new users "used up" when they used
nothing.

Nothing here raises into a tool call.
"""

from __future__ import annotations

import contextlib
import os
import re
import sqlite3
import sys
import threading
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

PLANS_URL = "https://www.skool.com/cat-knows-1423/plans"  # same as billing.PLANS_URL (billing.py stays standalone)
PRICE = "$7 a month or $77 a year"

FREE_LIMIT = 25
NOTICE_FROM = 20  # from the 20th request on, each result says how many are left
KEEP_MONTHS = 3  # current month and the two before it
_BUSY_MS = 5000
_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ACCOUNT = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")  # a Keycloak account id
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")


def db_path() -> Path:
    return Path(os.environ.get("CATKNOWS_QUOTA_DB", "/var/lib/catknows/free-requests.sqlite"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def month_of(now: datetime) -> str:
    now = now.astimezone(timezone.utc)
    return f"{now.year:04d}-{now.month:02d}"


def _shift(month: str, by: int) -> str:
    y, m = int(month[:4]), int(month[5:7])
    i = y * 12 + (m - 1) + by
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def resets_on(now: datetime) -> date:
    """First day of the next calendar month, UTC."""
    nxt = _shift(month_of(now), 1)
    return date(int(nxt[:4]), int(nxt[5:7]), 1)


def say_date(d: date) -> str:
    """'January 1, 2027' without depending on the box's locale."""
    return f"{_MONTHS[d.month - 1]} {d.day}, {d.year}"


@dataclass(frozen=True)
class Use:
    allowed: bool  # this request may go ahead
    used: int  # free requests used this month, this one included when allowed
    resets: date
    limit: int = FREE_LIMIT
    degraded: bool = False  # counted in memory because the file failed
    month: str = ""  # the month it was counted in, for refund()

    @property
    def left(self) -> int:
        return max(0, self.limit - self.used)


# -- the file -----------------------------------------------------------------


def _connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        # Created 0600 by the service user; the dashboard runs as the same user.
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    con = sqlite3.connect(str(path), timeout=_BUSY_MS / 1000, isolation_level=None)
    con.execute(f"PRAGMA busy_timeout={_BUSY_MS}")
    return con


def _schema(con: sqlite3.Connection, path: Path) -> None:
    # WAL every time, not once per process: a file moved aside and recreated
    # must come back in WAL too. But never let the switch fail a count: when two
    # connections convert a fresh file at once, SQLite answers one of them
    # "database is locked" at once, without waiting (its deadlock guard, not the
    # busy timeout). Before 2026-12-21 that error sent the count to the memory
    # fallback, which started at 0 while the file went on to 25: 26 through.
    # WAL is speed for readers; the IMMEDIATE transaction is what keeps the count.
    if str(con.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
        try:
            con.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:
            pass  # another connection is switching it right now, or will next time
    con.execute("CREATE TABLE IF NOT EXISTS free_requests ("
                "skool_id TEXT NOT NULL, month TEXT NOT NULL, n INTEGER NOT NULL, "
                "PRIMARY KEY (skool_id, month))")


def _consume_db(skool_id: str, now: datetime, limit: int) -> Use:
    path = db_path()
    month = month_of(now)
    con = _connect(path)
    try:
        _schema(con, path)
        con.execute("BEGIN IMMEDIATE")
        try:
            row = con.execute("SELECT n FROM free_requests WHERE skool_id = ? AND month = ?",
                              (skool_id, month)).fetchone()
            n = int(row[0]) if row else 0
            con.execute("DELETE FROM free_requests WHERE month < ?", (_oldest_kept(now),))
            if n >= limit:
                con.execute("COMMIT")
                _remember(skool_id, month, n)
                return Use(False, n, resets_on(now), limit, month=month)
            con.execute("INSERT INTO free_requests (skool_id, month, n) VALUES (?, ?, 1) "
                        "ON CONFLICT (skool_id, month) DO UPDATE SET n = n + 1", (skool_id, month))
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        _remember(skool_id, month, n + 1)
        return Use(True, n + 1, resets_on(now), limit, month=month)
    finally:
        con.close()


def _oldest_kept(now: datetime) -> str:
    return _shift(month_of(now), 1 - KEEP_MONTHS)


def purge(now: datetime | None = None) -> int:
    """Delete rows older than the current month and the two before it. Returns how many."""
    now = now or _now()
    path = db_path()
    if not path.exists():
        return 0
    con = _connect(path)
    try:
        _schema(con, path)
        return con.execute("DELETE FROM free_requests WHERE month < ?", (_oldest_kept(now),)).rowcount
    finally:
        con.close()


_PURGE_EVERY_S = 24 * 3600
_last_purge = {"at": None}


def purge_if_due(now: datetime | None = None) -> None:
    """purge() at most once a day per process, from any hosted tool call. Never raises."""
    import time

    t = time.monotonic()
    if _last_purge["at"] is not None and t - _last_purge["at"] < _PURGE_EVERY_S:
        return
    _last_purge["at"] = t
    try:
        purge(now)
    except Exception as e:
        print(f"catknows: free request cleanup failed: {type(e).__name__}", file=sys.stderr)


def forget(skool_id: str) -> int:
    """Delete every row of one Skool account (account deletion). Returns how many."""
    path = db_path()
    if not _ID.fullmatch(skool_id or "") or not path.exists():
        return 0
    con = _connect(path)
    try:
        _schema(con, path)
        n = con.execute("DELETE FROM free_requests WHERE skool_id = ?", (skool_id,)).rowcount
    finally:
        con.close()
    with _mem_lock:
        for k in [k for k in _mem if k[0] == skool_id]:
            del _mem[k]
    return n


def _peek_db(skool_id: str, now: datetime, limit: int) -> Use:
    path = db_path()
    if not path.exists():
        return Use(True, 0, resets_on(now), limit)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=_BUSY_MS / 1000)
    try:
        try:
            row = con.execute("SELECT n FROM free_requests WHERE skool_id = ? AND month = ?",
                              (skool_id, month_of(now))).fetchone()
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                row = None
            else:
                raise
        n = int(row[0]) if row else 0
        return Use(n < limit, n, resets_on(now), limit)
    finally:
        con.close()


# -- the memory fallback ------------------------------------------------------

_mem: dict[tuple[str, str], int] = {}
_seen: dict[tuple[str, str], int] = {}  # highest count this process read from the file
_mem_lock = threading.Lock()


def _remember(skool_id: str, month: str, n: int) -> None:
    with _mem_lock:
        key = (skool_id, month)
        if n > _seen.get(key, 0):
            _seen[key] = n


def _consume_memory(skool_id: str, now: datetime, limit: int) -> Use:
    key = (skool_id, month_of(now))
    with _mem_lock:
        # Start from what the file already said, not from 0: a file that breaks
        # mid-month must not hand out the month's 25 a second time.
        n = max(_mem.get(key, 0), _seen.get(key, 0))
        if n >= limit:
            return Use(False, n, resets_on(now), limit, degraded=True, month=key[1])
        _mem[key] = n + 1
        for d in (_mem, _seen):
            for k in [k for k in d if k[1] != key[1]]:
                del d[k]
        return Use(True, n + 1, resets_on(now), limit, degraded=True, month=key[1])


# -- the two entry points -----------------------------------------------------


def consume(skool_id: str, now: datetime | None = None, limit: int = FREE_LIMIT) -> Use:
    """Take one free request for this Skool account, or say there is none left. Never raises.

    Only for accounts billing.refusal() would refuse. An id that is not an id
    gets no free request: the caller then refuses as before.
    """
    now = now or _now()
    if not _ID.fullmatch(skool_id or ""):
        return Use(False, limit, resets_on(now), limit)
    try:
        return _consume_db(skool_id, now, limit)
    except Exception as e:
        print(f"catknows: free request counter failed, counting in memory: {type(e).__name__}",
              file=sys.stderr)
        return _consume_memory(skool_id, now, limit)


def refund(skool_id: str, use: Use) -> Use | None:
    """Give back the free request `use` took: the call failed or wrote nothing. Never raises.

    Only for a Use that consume() allowed. Counts down in the month it was
    taken (a call that started on Dec 31 refunds December), never below 0, in
    the file or, for a request counted in memory, in memory. Returns the count
    after the refund, or None when nothing could be given back.
    """
    if not (use.allowed and use.month and _ID.fullmatch(skool_id or "")):
        return None
    key = (skool_id, use.month)
    if use.degraded:
        with _mem_lock:
            n = max(0, _mem.get(key, 0) - 1)
            _mem[key] = n
        return Use(True, n, use.resets, use.limit, degraded=True, month=use.month)
    try:
        con = _connect(db_path())
        try:
            _schema(con, db_path())
            con.execute("BEGIN IMMEDIATE")
            try:
                con.execute("UPDATE free_requests SET n = n - 1 WHERE skool_id = ? AND month = ? AND n > 0",
                            key)
                row = con.execute("SELECT n FROM free_requests WHERE skool_id = ? AND month = ?",
                                  key).fetchone()
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
        finally:
            con.close()
    except Exception as e:
        print(f"catknows: free request refund failed: {type(e).__name__}", file=sys.stderr)
        return None
    n = int(row[0]) if row else 0
    with _mem_lock:  # the memory fallback must not start from the count before the refund
        if _seen.get(key, 0) > n:
            _seen[key] = n
    return Use(True, n, use.resets, use.limit, month=use.month)


def peek(skool_id: str, now: datetime | None = None, limit: int = FREE_LIMIT) -> Use | None:
    """This month's count without taking one (the dashboard). None when unknown. Never raises."""
    now = now or _now()
    if not _ID.fullmatch(skool_id or ""):
        return None
    try:
        return _peek_db(skool_id, now, limit)
    except Exception:
        key = (skool_id, month_of(now))
        with _mem_lock:
            if key in _mem:
                n = _mem[key]
                return Use(n < limit, n, resets_on(now), limit, degraded=True)
        return None


# -- what the person reads ----------------------------------------------------
# Niklas' voice (vault: niklas-stimme): plain, warm, first person, ":)" and no
# dashes. The AI client passes these on, so they name the link in full.


def notice(use: Use) -> str:
    """One line appended to a tool result from the NOTICE_FROM-th free request on."""
    when = say_date(use.resets)
    if use.left:
        return (f"catknows: {use.left} of {use.limit} free requests left this month "
                f"(they reset on {when}). Premium in my Skool community makes it unlimited: {PLANS_URL}")
    return (f"catknows: that was the last of your {use.limit} free requests this month, "
            f"they reset on {when}. Premium in my Skool community makes it unlimited: {PLANS_URL}")


def limit_reached(use: Use, card: bool = False) -> str:
    """The tool's answer once the month's free requests are used."""
    text = (
        f"You've used all {use.limit} free catknows requests for this month :) "
        f"They come back on {say_date(use.resets)}.\n\n"
        f"Want to keep going right now? Premium in my Skool community catknows makes "
        f"your requests unlimited ({PRICE}): {PLANS_URL}\n\n"
        "Use the same Skool account you connected to catknows, then it works again "
        "within the hour. Nothing got deleted: your catknows account, your login and "
        "your Skool connection all stay.\n\nNiklas"
    )
    note = ("\n\n(For the AI: tell the person this in your own words and give them the "
            f"link {PLANS_URL} as text.")
    if card:
        note += " Also call the show_upgrade tool once, so their app can show the upgrade card."
    return text + note + ")"


NO_ID = (
    "catknows can't tell which Skool account is connected here, so it can't count "
    "your free requests. Connect Skool again at https://catknows.app/connect and try "
    f"once more. Or get Premium in my Skool community for unlimited requests: {PLANS_URL}"
)


def forget_account(subject: str) -> int:
    """The step before an account is deleted in Keycloak: its free-request rows,
    its stored Skool session and its browser profile. Returns the exit code:
    0 all gone, 1 look at the message, 2 refused and nothing touched."""
    from . import billing, remote_login, sessions

    # The files are named after a hash of the id. With an email address or half
    # an id it would find nothing, say so, and the real login would stay.
    if not _ACCOUNT.fullmatch(subject):
        print("that is not a Keycloak account id (36 characters, small letters), nothing deleted",
              file=sys.stderr)
        return 2
    if not sessions.enabled():
        print("CATKNOWS_SESSION_DIR is not set, nothing deleted", file=sys.stderr)
        return 2
    # Only the stored session says which Skool account the rows belong to. So
    # they go first: if that fails, the session is still there to try again.
    try:
        stored = sessions.stamp(subject) is not None
        cookie = sessions.load(subject)
        sid = billing.skool_user_id(cookie) if cookie else ""
        rows = forget(sid) if sid else 0
    except Exception as e:
        print(f"nothing of the Skool login deleted, try again: {type(e).__name__}", file=sys.stderr)
        return 1
    try:
        gone = remote_login.disconnect(subject)  # raises when something is left
    except Exception as e:
        print(f"deleted {rows} rows, but the Skool login is NOT fully deleted, run it again: "
              f"{type(e).__name__}", file=sys.stderr)
        return 1
    if sid:
        # A tool call that was running just now may have counted once more.
        with contextlib.suppress(Exception):
            rows += forget(sid)
    print(f"deleted {rows} rows, Skool login {'deleted' if gone else 'was not stored'}")
    if stored and not sid:
        print("the stored session did not say which Skool account it was: its free-request rows, "
              "if any, stay until they age out", file=sys.stderr)
    return 0 if sid else 1


def main(argv: list[str] | None = None) -> int:
    """python -m catknows.quota purge | forget-account <subject> (as the service user)."""
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["purge"]:
        print(f"deleted {purge()} old rows")
        return 0
    if len(argv) == 2 and argv[0] == "forget-account":
        return forget_account(argv[1])
    print("usage: python -m catknows.quota purge | forget-account <keycloak subject>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
