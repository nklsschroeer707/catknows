"""Self-check: 25 free requests a month for every Skool account on the hosted server.

Decided 2026-12-21 (E4b): anyone signs up, connects Skool and uses the hosted
tools without community membership. A tool call the paid check would refuse
first spends one of 25 free requests per Skool account and calendar month
(UTC). After that the refusal comes back, with the plan picker link and the
upgrade card. Payers, founders and gift exceptions are never counted.

What must hold:
* payers never counted or limited, also with a broken counter file;
* free 1..25 go through, the 26th is refused with the plans link;
* a new month starts at zero; two catknows accounts on one Skool account share;
* parallel calls (threads and processes) never let a 26th through;
* a broken counter file counts in memory, still capped at 25;
* from the 20th request on the result carries "x of 25 free requests left",
  appended as its own text block, structured output untouched;
* one tool call is one request, however often it asks for a client;
* failures and refusals give their request back, drafts without a Skool call
  take none; a draft that read Skool keeps it (refusal or not) and a real
  draft makes its confirm free;
* show_upgrade is an MCP Apps tool whose card is valid HTML without any
  external resource; it costs no request;
* the dashboard shows "x of 25" and the stored data is id, month and count only.

Run: python test_free_requests.py    (no network, no pytest)
"""

import asyncio
import base64
import json
import multiprocessing
import os
import re
import sqlite3
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

from cryptography.fernet import Fernet

tmp = tempfile.TemporaryDirectory()
os.environ["CATKNOWS_SESSION_DIR"] = str(Path(tmp.name, "sessions"))
os.environ["CATKNOWS_SESSION_KEY"] = Fernet.generate_key().decode()
os.environ["CATKNOWS_BILLING_DIR"] = str(Path(tmp.name, "billing"))
os.environ["CATKNOWS_QUOTA_DB"] = str(Path(tmp.name, "free-requests.sqlite"))
os.environ.pop("CATKNOWS_KASSE_AB", None)

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from catknows import billing, quota, upgrade_app  # noqa: E402

DEC = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)


def _db(name: str) -> None:
    os.environ["CATKNOWS_QUOTA_DB"] = str(Path(tmp.name, name))
    quota._mem.clear()
    quota._seen.clear()


def _rows() -> list:
    con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
    try:
        return con.execute("SELECT * FROM free_requests ORDER BY skool_id, month").fetchall()
    finally:
        con.close()


# -- the counter --------------------------------------------------------------

def counter():
    _db("unit.sqlite")
    uses = [quota.consume("u-free", DEC) for _ in range(26)]
    assert all(u.allowed for u in uses[:25]) and [u.used for u in uses[:25]] == list(range(1, 26))
    assert not uses[25].allowed and uses[25].used == 25 and uses[25].left == 0, uses[25]
    assert not any(u.degraded for u in uses), "the file works, nothing may fall back to memory"
    assert uses[0].resets.isoformat() == "2027-01-01" and quota.say_date(uses[0].resets) == "January 1, 2027"

    # New month, new 25 (calendar month UTC: 23:59 on Dec 31 is still December).
    assert not quota.consume("u-free", datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)).allowed
    jan = quota.consume("u-free", datetime(2027, 1, 1, 0, 0, 1, tzinfo=timezone.utc))
    assert jan.allowed and jan.used == 1, jan

    # Only id, month and count are stored; old months go away (current + 2 before).
    con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
    cols = [r[1] for r in con.execute("PRAGMA table_info(free_requests)")]
    assert cols == ["skool_id", "month", "n"], cols
    con.execute("INSERT INTO free_requests VALUES ('u-old', '2026-09', 3), ('u-old', '2026-10', 4)")
    con.commit()
    con.close()
    quota.consume("u-other", datetime(2027, 1, 5, tzinfo=timezone.utc))
    months = {m for _, m, _ in _rows()}
    assert "2026-09" not in months and "2026-10" not in months and "2026-12" in months, months
    assert ("u-free", "2026-12", 25) in _rows()

    # peek never takes one; unknown ids and bad ids are handled.
    assert quota.peek("u-free", DEC).used == 25 and quota.peek("u-free", DEC).used == 25
    assert quota.peek("u-nobody", DEC).used == 0
    assert quota.peek("../x", DEC) is None and not quota.consume("../x", DEC).allowed
    assert not quota.consume("", DEC).allowed
    _db("never-made.sqlite")
    assert quota.peek("u-free", DEC).used == 0 and not Path(os.environ["CATKNOWS_QUOTA_DB"]).exists(), \
        "the dashboard reading must not create the file"
    # The file is the service user's alone.
    quota.consume("u-free", DEC)
    assert Path(os.environ["CATKNOWS_QUOTA_DB"]).stat().st_mode & 0o077 == 0, "file must be 0600"


def _threads():
    _db("threads.sqlite")
    got = []
    lock = threading.Lock()

    def one():
        u = quota.consume("u-par", DEC)
        with lock:
            got.append(u.allowed)

    ts = [threading.Thread(target=one) for _ in range(60)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert got.count(True) == 25 and got.count(False) == 35, got.count(True)
    assert _rows() == [("u-par", "2026-12", 25)]


def _worker(path, n, q):
    os.environ["CATKNOWS_QUOTA_DB"] = path
    from catknows import quota as qq
    q.put(sum(qq.consume("u-proc", DEC).allowed for _ in range(n)))


def _processes():
    _db("procs.sqlite")
    ctx = multiprocessing.get_context("spawn")
    q = ctx.Queue()
    ps = [ctx.Process(target=_worker, args=(os.environ["CATKNOWS_QUOTA_DB"], 12, q)) for _ in range(4)]
    for p in ps:
        p.start()
    total = sum(q.get(timeout=120) for _ in ps)
    for p in ps:
        p.join(60)
    assert total == 25, f"4 processes x 12 calls let {total} through, must be exactly 25"
    assert _rows() == [("u-proc", "2026-12", 25)]


class _WalBusy:
    """A connection whose switch to WAL fails like SQLite's deadlock guard does
    when two connections convert a fresh file at once ("database is locked",
    returned at once, without the busy handler)."""

    def __init__(self, con):
        self._con = con

    def execute(self, sql, *a):
        if sql.replace(" ", "").upper() == "PRAGMAJOURNAL_MODE=WAL":
            raise sqlite3.OperationalError("database is locked")
        return self._con.execute(sql, *a)

    def __getattr__(self, name):
        return getattr(self._con, name)


def wal_switch_race():
    """Regression (2026-12-21): 40 parallel calls on a fresh file let 26 through.
    Two connections switching a new file to WAL at once: one got "database is
    locked", consume() fell back to memory (starting at 0) while the file went
    on to 25. A failed WAL switch must not take the count off the file."""
    _db("wal-race.sqlite")
    real_connect = quota._connect
    quota._connect = lambda path: _WalBusy(real_connect(path))
    try:
        uses = [quota.consume("u-wal", DEC) for _ in range(26)]
    finally:
        quota._connect = real_connect
    assert not any(u.degraded for u in uses), "a failed WAL switch fell back to memory"
    assert [u.allowed for u in uses] == [True] * 25 + [False]
    assert _rows() == [("u-wal", "2026-12", 25)]

    # The race itself: many rounds of 40 threads on a fresh file, all released at once.
    for r in range(60):
        _db(f"race-{r}.sqlite")
        got, lock, go = [], threading.Lock(), threading.Event()

        def one():
            go.wait()
            u = quota.consume("u-race", DEC)
            with lock:
                got.append(u)

        ts = [threading.Thread(target=one) for _ in range(40)]
        for t in ts:
            t.start()
        go.set()
        for t in ts:
            t.join()
        assert sum(u.allowed for u in got) == 25 and not any(u.degraded for u in got), \
            (r, sum(u.allowed for u in got), sum(u.degraded for u in got))
        os.remove(os.environ["CATKNOWS_QUOTA_DB"])


def broken_file():
    _db("broken.sqlite")
    Path(os.environ["CATKNOWS_QUOTA_DB"]).write_bytes(b"this is not a database" * 100)
    uses = [quota.consume("u-b", DEC) for _ in range(26)]
    assert all(u.allowed and u.degraded for u in uses[:25]), "a broken file falls back to memory"
    assert not uses[25].allowed, "the memory fallback is capped at 25 too"
    assert quota.peek("u-b", DEC).used == 25, "the dashboard sees the memory count"
    # A file that breaks mid-month: memory starts from the count the file had.
    _db("breaks-later.sqlite")
    quota._seen.clear()
    for _ in range(20):
        assert quota.consume("u-mid", DEC).allowed
    Path(os.environ["CATKNOWS_QUOTA_DB"]).write_bytes(b"broken now" * 100)
    later = [quota.consume("u-mid", DEC) for _ in range(6)]
    assert [u.allowed for u in later] == [True] * 5 + [False] and all(u.degraded for u in later), \
        "memory must continue at 20, not start again at 0"
    # A directory that cannot hold the file behaves the same.
    os.environ["CATKNOWS_QUOTA_DB"] = str(Path(tmp.name, "no-such-dir", "x.sqlite"))
    quota._mem.clear()
    assert quota.consume("u-c", DEC).degraded


# -- the gate in the MCP server -----------------------------------------------

def _cookie(uid):
    enc = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731
    return f"auth_token={enc(b'{}')}.{enc(json.dumps({'user_id': uid}).encode())}.s; aws-waf-token=w"


now = datetime.now(timezone.utc)
bdir = Path(os.environ["CATKNOWS_BILLING_DIR"])
bdir.mkdir()
(bdir / "payers.json").write_text(json.dumps({
    "list_time": (now - timedelta(hours=1)).isoformat(), "trusted": True,
    "payers": {"u-pay": {"state": "active"}}, "exceptions": [{"account": "acc-gift", "until": "2099-01-01"}]}))
(bdir / "founders.txt").write_text("acc-founder\n")

from catknows import dashboard, mcp_server, sessions  # noqa: E402

for sub, uid in (("acc-pay", "u-pay"), ("acc-free", "u-free"), ("acc-founder", "u-f"), ("acc-gift", "u-g"),
                 ("acc-twin-a", "u-twin"), ("acc-twin-b", "u-twin"), ("acc-noid", "")):
    sessions.save(sub, _cookie(uid) if uid else "auth_token=a.b.c; aws-waf-token=w")
mcp_server._refresh_session_cookie = lambda subject: None  # no Chromium in a test


from pydantic import BaseModel  # noqa: E402


class _Probe(BaseModel):
    members: int
    ok: bool


@mcp_server.mcp.tool()
def _probe_dict() -> _Probe:
    """Test-only tool: asks for a client twice, returns structured data (output schema)."""
    mcp_server._get_client()
    mcp_server._get_client()
    return _Probe(members=3, ok=True)


@mcp_server.mcp.tool()
def _probe_read(fail: bool = False) -> dict:
    """Test-only read tool: asks Skool, or fails the way a Skool error does."""
    mcp_server._get_client()
    if fail:
        raise RuntimeError("Skool answered 500")
    return {"posts": 2}


@mcp_server.mcp.tool()
def _probe_write(text: str, reads_skool: bool = False, outcome: str = "", confirm: bool = False) -> dict:
    """Test-only write tool behind the real draft gate.

    reads_skool: the draft looks something up on Skool (like a reply's target).
    outcome on confirm: "" writes, "refuse", "stop", "unchanged" or "raise" write nothing.
    """
    if reads_skool:
        mcp_server._get_client()
    if not confirm:
        if outcome == "draft_refuse":
            return {"status": "REFUSED — not allowed; nothing was changed."}
        return {"status": "DRAFT — nothing was written", "would_write": text}
    mcp_server._get_client()
    if outcome == "raise":
        raise RuntimeError("Skool answered 500")
    if outcome == "refuse":
        return {"status": "REFUSED — no; nothing was changed."}
    if outcome == "posted":
        return {"status": "already_posted", "your_reply": "same text"}
    if outcome == "stop":
        return {"status": "already_answered", "your_reply": "earlier"}
    if outcome == "unchanged":
        return {"status": "unchanged — already so"}
    WRITES.append(text)
    return {"status": "written", "id": "w1"}


WRITES: list = []


def _call_as(subject, fn=None):
    mcp_server._subject = lambda: subject
    try:
        (fn or mcp_server._with_audit_context(lambda: mcp_server._get_client()))()
        return ""
    except RuntimeError as e:
        return str(e)


def gate():
    _db("gate.sqlite")
    # Dry run: nobody refused, nobody counted.
    for _ in range(30):
        assert _call_as("acc-free") == ""
    assert not Path(os.environ["CATKNOWS_QUOTA_DB"]).exists(), "dry run counts nothing"

    os.environ["CATKNOWS_KASSE_AB"] = "1"
    for sub in ("acc-pay", "acc-founder", "acc-gift"):
        for _ in range(40):
            assert _call_as(sub) == "", sub
    assert not Path(os.environ["CATKNOWS_QUOTA_DB"]).exists(), "payers, founders, gifts are never counted"

    for i in range(25):
        assert _call_as("acc-free") == "", f"free request {i + 1} must go through"
    msg = _call_as("acc-free")
    assert quota.PLANS_URL in msg and "25 free catknows requests" in msg, msg
    assert "Nothing got deleted" in msg and "show_upgrade" in msg, "card is on here, the AI is told to show it"
    assert "—" not in msg and "–" not in msg and " - " not in msg, "no dashes in Niklas' voice"
    assert sessions.load("acc-free"), "a refusal must not touch the stored session"
    assert _call_as("acc-pay") == "", "a payer is untouched by someone else's limit"

    # Two catknows accounts on one Skool account share the 25.
    for _ in range(10):
        assert _call_as("acc-twin-a") == ""
    for _ in range(15):
        assert _call_as("acc-twin-b") == ""
    assert quota.PLANS_URL in _call_as("acc-twin-a") and quota.PLANS_URL in _call_as("acc-twin-b")

    # Unreadable Skool id: refused as before, never counted.
    assert _call_as("acc-noid") == quota.NO_ID
    assert "No Skool session stored" in _call_as("acc-nobody"), "not connected: the old message"

    # A payer stays untouched when the counter file is broken.
    _db("gate-broken.sqlite")
    Path(os.environ["CATKNOWS_QUOTA_DB"]).write_bytes(b"garbage" * 300)
    assert _call_as("acc-pay") == "" and _call_as("acc-free") == "", "broken file: payer fine, free counts in memory"
    os.environ.pop("CATKNOWS_KASSE_AB", None)


async def _wire():
    from mcp import Client

    _db("wire.sqlite")
    os.environ["CATKNOWS_KASSE_AB"] = "1"
    async with Client(mcp_server.mcp) as client:
        caps = client.server_capabilities
        assert caps.extensions and "io.modelcontextprotocol/ui" in caps.extensions, caps.extensions
        tools = {t.name: t for t in (await client.list_tools()).tools}
        up = tools["show_upgrade"]
        meta = up.meta or {}
        assert meta.get("ui", {}).get("resourceUri") == upgrade_app.RESOURCE_URI, meta
        assert up.annotations.read_only_hint is True and up.annotations.open_world_hint is False

        res = await client.read_resource(upgrade_app.RESOURCE_URI)
        (content,) = res.contents
        assert content.mime_type == "text/html;profile=mcp-app", content.mime_type
        _check_card(content.text)

        mcp_server._subject = lambda: "acc-free"
        # One tool call that asks for a client twice is one request.
        for i in range(1, 26):
            r = await client.call_tool("_probe_dict", {})
            assert not r.is_error, r
            assert r.structured_content == {"members": 3, "ok": True}, ("structured output untouched", r)
            extra = [c.text for c in r.content if "free requests" in getattr(c, "text", "")]
            if i < quota.NOTICE_FROM:
                assert not extra, (i, extra)
            else:
                (line,) = extra
                left = 25 - i
                want = f"{left} of 25 free requests left" if left else "that was the last of your 25"
                assert want in line and quota.PLANS_URL in line, (i, line)
                assert json.loads(r.content[0].text) == {"members": 3, "ok": True}, "the tool's own block comes first"
        assert quota.peek("u-free").used == 25, "two client lookups per call, 25 calls, 25 counted"

        r = await client.call_tool("_probe_dict", {})
        assert r.is_error and quota.PLANS_URL in r.content[0].text and "show_upgrade" in r.content[0].text
        assert not [c for c in r.content[1:]], "no notice line on the refusal itself"

        # show_upgrade costs nothing and knows the count.
        s = (await client.call_tool("show_upgrade", {})).structured_content
        assert s["used"] == 25 and s["limit"] == 25 and s["plans_url"] == quota.PLANS_URL and not s["unlimited"], s
        assert quota.peek("u-free").used == 25
        # Buying Premium after the limit: the next list frees the account at once, uncounted.
        p = bdir / "payers.json"
        good = p.read_text()
        doc = json.loads(good)
        doc["payers"]["u-free"] = {"state": "active"}
        p.write_text(json.dumps(doc))
        r = await client.call_tool("_probe_dict", {})
        assert not r.is_error and len(r.content) == 1 and quota.peek("u-free").used == 25, r
        assert (await client.call_tool("show_upgrade", {})).structured_content["unlimited"] is True
        p.write_text(good)

        # Parallel calls over the wire on one account: exactly 25 go through.
        _db("wire-parallel.sqlite")
        rs = await asyncio.gather(*[client.call_tool("_probe_dict", {}) for _ in range(40)])
        assert sum(not r.is_error for r in rs) == 25, sum(not r.is_error for r in rs)
        assert quota.peek("u-free").used == 25

        mcp_server._subject = lambda: "acc-pay"
        s = (await client.call_tool("show_upgrade", {})).structured_content
        assert s["unlimited"] is True, s
        # A payer's results never carry the line, however many calls.
        for _ in range(30):
            r = await client.call_tool("_probe_dict", {})
            assert len(r.content) == 1, r.content
        assert quota.peek("u-pay").used == 0
    os.environ.pop("CATKNOWS_KASSE_AB", None)


async def _fair():
    """Only reads that return data and confirmed writes take a free request.

    Failures (a Skool error, a bad argument, a refusal, a confirm the checks
    stopped) give it back; a draft without a Skool call never takes one. A
    draft that read Skool keeps its request (no free read channel), and its
    confirm is then free, so one write never costs more than one request.
    """
    from mcp import Client

    _db("fair.sqlite")
    os.environ["CATKNOWS_KASSE_AB"] = "1"
    mcp_server._DRAFTS.clear()
    mcp_server._PREPAID.clear()
    used = lambda: quota.peek("u-free").used  # noqa: E731

    def _status(r):
        assert not r.is_error, r
        return json.loads(r.content[0].text)["status"]
    async with Client(mcp_server.mcp) as client:
        mcp_server._subject = lambda: "acc-free"
        call = client.call_tool

        assert not (await call("_probe_read", {})).is_error and used() == 1, "a read with data counts"
        r = await call("_probe_read", {"fail": True})
        assert r.is_error and used() == 1, "a failing read gives its request back"
        r = await call("_probe_read", {"fail": {"no": "bool"}})
        assert r.is_error and used() == 1, "a bad argument never takes one"

        # Draft without Skool: free. Early confirm turned into a draft: free.
        r = await call("_probe_write", {"text": "a"})
        assert _status(r).startswith("DRAFT") and used() == 1, (r, used())
        r = await call("_probe_write", {"text": "b", "confirm": True})
        assert _status(r).startswith("DRAFT") and used() == 1, "early confirm = draft, free"
        r = await call("_probe_write", {"text": "a", "confirm": True})
        assert _status(r) == "written" and used() == 2, "a confirmed write counts"

        # Confirms that wrote nothing give the request back; the draft stays for a retry.
        for outcome in ("refuse", "stop", "posted", "unchanged", "raise"):
            await call("_probe_write", {"text": "c", "outcome": outcome})
            r = await call("_probe_write", {"text": "c", "outcome": outcome, "confirm": True})
            assert used() == 2, (outcome, used(), r)
        r = await call("_probe_write", {"text": "c", "outcome": "draft_refuse"})
        assert used() == 2, "a draft refused before any Skool call is free"
        # A draft that read Skool keeps its request, refusal or not: drafting is no
        # free read channel (a refusal can carry what it read).
        r = await call("_probe_write", {"text": "c", "outcome": "draft_refuse", "reads_skool": True})
        assert _status(r).startswith("REFUSED") and used() == 3, used()
        r = await call("_probe_write", {"text": "c", "outcome": "draft_refuse", "reads_skool": True,
                                        "confirm": True})
        assert _status(r) == "written" and used() == 4, "a refused draft prepays nothing: its confirm counts"
        for i in range(3):
            await call("_probe_write", {"text": "d", "reads_skool": True})
            assert used() == 5 + i, (i, used())
        # ... and its confirm is free, even when the month is used up by then.
        con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
        con.execute("UPDATE free_requests SET n = 25 WHERE skool_id = 'u-free'")
        con.commit()
        con.close()
        r = await call("_probe_write", {"text": "d", "reads_skool": True, "confirm": True})
        assert not r.is_error and _status(r) == "written", r
        assert used() == 25 and WRITES[-1] == "d", "the draft paid for its confirm"
        r = await call("_probe_write", {"text": "d", "reads_skool": True, "confirm": True})
        assert r.is_error and quota.PLANS_URL in r.content[0].text and WRITES.count("d") == 1, \
            "the draft is used up: a second confirm is a new draft, and that one needs a request"
        # A prepaid confirm is free once: refused, "unchanged" or failed, the draft
        # stays for a retry, but every retry counts, even when it writes nothing
        # (no free re-runs of a Skool-heavy confirm, bot protection).
        con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
        con.execute("UPDATE free_requests SET n = 10 WHERE skool_id = 'u-free'")
        con.commit()
        con.close()
        for outcome in ("refuse", "unchanged", "raise"):
            await call("_probe_write", {"text": "p", "reads_skool": True, "outcome": outcome})
            assert used() == 11, (outcome, used())
            r = await call("_probe_write", {"text": "p", "reads_skool": True, "outcome": outcome,
                                            "confirm": True})
            assert used() == 11, (outcome, "the first confirm is prepaid", used())
            r = await call("_probe_write", {"text": "p", "reads_skool": True, "outcome": outcome,
                                            "confirm": True})
            assert used() == 12, (outcome, "the retry counts, also when it writes nothing again", used())
            r = await call("_probe_write", {"text": "p", "reads_skool": True, "outcome": outcome,
                                            "confirm": True})
            assert used() == 13, (outcome, "every further retry counts", used())
            assert not mcp_server._PREPAID, (outcome, "prepaid is used up after one confirm")
            mcp_server._DRAFTS.clear()
            con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
            con.execute("UPDATE free_requests SET n = 10 WHERE skool_id = 'u-free'")
            con.commit()
            con.close()
        # ... and a retry at the limit is refused: no endless free confirms.
        await call("_probe_write", {"text": "q", "reads_skool": True, "outcome": "refuse"})
        await call("_probe_write", {"text": "q", "reads_skool": True, "outcome": "refuse", "confirm": True})
        con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
        con.execute("UPDATE free_requests SET n = 25 WHERE skool_id = 'u-free'")
        con.commit()
        con.close()
        r = await call("_probe_write", {"text": "q", "reads_skool": True, "outcome": "refuse", "confirm": True})
        assert r.is_error and quota.PLANS_URL in r.content[0].text, "retry of a used prepaid confirm at the limit"

        # At the limit a draft that reads Skool is refused, one without Skool still drafts.
        r = await call("_probe_write", {"text": "e", "reads_skool": True})
        assert r.is_error and quota.PLANS_URL in r.content[0].text
        r = await call("_probe_write", {"text": "e"})
        assert not r.is_error and _status(r).startswith("DRAFT")
        r = await call("_probe_read", {})
        assert r.is_error and quota.PLANS_URL in r.content[0].text and used() == 25

        # A refund near the limit: the notice line shows the count after it.
        con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
        con.execute("UPDATE free_requests SET n = 21 WHERE skool_id = 'u-free'")
        con.commit()
        con.close()
        await call("_probe_write", {"text": "f", "outcome": "refuse"})
        r = await call("_probe_write", {"text": "f", "outcome": "refuse", "confirm": True})
        assert _status(r).startswith("REFUSED"), r
        assert used() == 21, used()
        notes = [c.text for c in r.content if "free requests" in getattr(c, "text", "")]
        assert notes and "4 of 25 free requests left" in notes[0], notes

        # Drafts are per user: another account's confirm of the same arguments writes nothing.
        await call("_probe_write", {"text": "g"})
        mcp_server._subject = lambda: "acc-pay"
        n = len(WRITES)
        r = await call("_probe_write", {"text": "g", "confirm": True})
        assert _status(r).startswith("DRAFT") and len(WRITES) == n, "someone else's draft"
        # A payer: never counted, drafts and confirms as before.
        r = await call("_probe_write", {"text": "g", "confirm": True})
        assert _status(r) == "written" and quota.peek("u-pay").used == 0

    # The counter itself: refund counts down in the month it was taken, never below 0.
    _db("refund.sqlite")
    u = quota.consume("u-r", DEC)
    assert quota.refund("u-r", u).used == 0 and quota.peek("u-r", DEC).used == 0
    assert quota.refund("u-r", u).used == 0, "never below 0"
    assert quota.refund("u-r", quota.Use(False, 25, u.resets, month=u.month)) is None, "a refused use has nothing to give back"
    u = quota.consume("u-r", datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc))
    quota.consume("u-r", datetime(2027, 1, 1, 0, 1, tzinfo=timezone.utc))
    quota.refund("u-r", u)
    assert quota.peek("u-r", DEC).used == 0 and quota.peek("u-r", datetime(2027, 1, 2, tzinfo=timezone.utc)).used == 1
    mem = quota.Use(True, 3, u.resets, degraded=True, month="2026-12")
    quota._mem[("u-m", "2026-12")] = 3
    assert quota.refund("u-m", mem).used == 2 and quota._mem[("u-m", "2026-12")] == 2
    os.environ.pop("CATKNOWS_KASSE_AB", None)


class _Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.open = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for k, v in attrs:
            if k in ("src", "href", "action", "srcset", "data", "poster") and v:
                self.urls.append(v)
        if tag not in ("meta", "br", "img", "input", "link", "path", "rect"):
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag)

    def handle_endtag(self, tag):
        if tag in ("path", "rect"):
            return
        assert self.open and self.open[-1] == tag, f"unbalanced </{tag}>, open: {self.open[-3:]}"
        self.open.pop()


def _check_card(html: str):
    p = _Tags()
    p.feed(html)
    p.close()
    assert not p.open, f"unclosed tags: {p.open}"
    assert html.lstrip().lower().startswith("<!doctype html>")
    assert "script" in p.tags and "svg" in p.tags and "a" in p.tags
    assert p.urls == [quota.PLANS_URL], f"the only link is the plan picker, got {p.urls}"
    assert not re.search(r"<script[^>]+src=|<link\b|<iframe\b|@import|url\(", html, re.I), "no external resource"
    no_ns = html.replace("http://www.w3.org/2000/svg", "")
    assert set(re.findall(r"https?://[^\s\"'<>)]+", no_ns)) == {quota.PLANS_URL}, "no other address in the card"
    assert "fetch(" not in html and "XMLHttpRequest" not in html and "WebSocket" not in html, "no tracking, no requests"
    body = re.sub(r"<script>.*?</script>", "", html, flags=re.S)
    assert "Get unlimited catknows with Premium on Skool" in body and "used your" not in body, \
        "without a count from the host the card must not say the requests are used up"
    for m in ("ui/initialize", "ui/notifications/initialized", "ui/open-link", "ui/notifications/tool-result"):
        assert m in html, f"card misses {m}"
    favicon = (ROOT / "deploy" / "web" / "favicon.svg").read_text()
    assert upgrade_app.LOGO_SVG.strip() == favicon.strip(), "logo drifted from deploy/web/favicon.svg"
    assert "—" not in html and "–" not in html


def texts():
    from datetime import date

    u = quota.Use(True, 20, date(2027, 1, 1))
    assert quota.notice(u) == ("catknows: 5 of 25 free requests left this month (they reset on January 1, 2027). "
                               "Premium in my Skool community makes it unlimited: " + quota.PLANS_URL)
    assert quota.PLANS_URL == billing.PLANS_URL, "one plan picker address"
    plain = quota.limit_reached(quota.Use(False, 25, date(2027, 1, 1)))
    assert "show_upgrade" not in plain and quota.PLANS_URL in plain, "no card: the link alone"
    for t in (plain, quota.notice(u), quota.notice(quota.Use(True, 25, date(2027, 1, 1))), quota.NO_ID,
              billing.REFUSAL, billing.MAIL_BODY, upgrade_app.SHOW_UPGRADE_DOC):
        assert "—" not in t and "–" not in t, t
    assert billing.PLANS_URL in billing.REFUSAL and "25 free requests a month" in billing.MAIL_BODY


def dashboard_view():
    _db("dash.sqlite")

    class Req:
        def __init__(self, sid=None):
            self.cookies = {dashboard.COOKIE: sid} if sid else {}
            self.query_params = {}

    def status(subject):
        sid = dashboard._new_session(subject, f"{subject}@x.y")
        return json.loads(asyncio.run(dashboard.status(Req(sid))).body)

    os.environ["CATKNOWS_KASSE_AB"] = "1"
    for _ in range(7):
        quota.consume("u-free")
    st = status("acc-free")
    assert st["paused"] is False and st["free"]["used"] == 7 and st["free"]["limit"] == 25, st
    assert status("acc-pay")["free"] is None and status("acc-pay")["paused"] is False
    html = dashboard._page_connect("a@b.c", True, "Ada", True, free=st["free"])
    assert "7 of 25" in html and quota.PLANS_URL in html and 'class="dot on"' in html, html
    for _ in range(30):
        quota.consume("u-free")
    st = status("acc-free")
    assert st["paused"] is True and st["free"]["left"] == 0, st
    html = dashboard._page_connect("a@b.c", True, "Ada", True, paused=True, free=st["free"])
    assert "25 free requests for this month are used" in html and 'class="dot on"' not in html
    os.environ.pop("CATKNOWS_KASSE_AB", None)
    assert status("acc-free")["free"] is None, "dry run: no count shown"


def cleanup():
    """Old rows go on every count (also at the limit), by purge_if_due, and per account."""
    _db("cleanup.sqlite")
    for _ in range(25):
        quota.consume("u-full", DEC)
    con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
    con.execute("INSERT INTO free_requests VALUES ('u-old', '2026-09', 3)")
    con.commit()
    con.close()
    assert not quota.consume("u-full", DEC).allowed
    assert ("u-old", "2026-09", 3) not in _rows(), "the refused path cleans up too"
    con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
    con.execute("INSERT INTO free_requests VALUES ('u-old', '2026-08', 3)")
    con.commit()
    con.close()
    quota._last_purge["at"] = None
    quota.purge_if_due(DEC)
    assert all(m >= "2026-10" for _, m, _ in _rows()), "purge_if_due without any free request"
    quota.purge_if_due(datetime(2027, 6, 1, tzinfo=timezone.utc))
    assert _rows(), "at most once a day: the second call does nothing"
    assert quota.forget("u-full") == 1 and not [r for r in _rows() if r[0] == "u-full"]
    assert quota.forget("../x") == 0
    # A file moved aside comes back in WAL.
    os.remove(os.environ["CATKNOWS_QUOTA_DB"])
    quota.consume("u-new", DEC)
    con = sqlite3.connect(os.environ["CATKNOWS_QUOTA_DB"])
    assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    con.close()


def _connect():
    """What a connect/status call does (login_to_skool locally): never a free request."""
    mcp_server._get_client(free_request=False)


def connect_and_lists():
    """Connecting never counts; untrusted lists; reconnect with another Skool account."""
    _db("connect.sqlite")
    os.environ["CATKNOWS_KASSE_AB"] = "1"
    for _ in range(30):
        assert _call_as("acc-free", _connect) == "", "connecting never stops at the limit"
    assert quota.peek("u-free").used == 0, "connecting spends no free request"
    for _ in range(25):
        _call_as("acc-free")
    assert quota.PLANS_URL in _call_as("acc-free")
    assert _call_as("acc-free", _connect) == "", "reconnecting works after the limit"

    # Untrusted or old list: a free account not refused before is neither counted nor refused
    # (the existing fail-open rule); one refused under the last good list is counted.
    p = bdir / "payers.json"
    good = p.read_text()
    (bdir / "blocked.json").write_text(json.dumps({"blocked": {"acc-twin-a": {"since": "x"}}}))
    for doc in ({**json.loads(good), "trusted": False},
                {**json.loads(good), "list_time": (now - timedelta(hours=37)).isoformat()}):
        _db(f"untrusted-{doc.get('trusted')}.sqlite")
        p.write_text(json.dumps(doc))
        for _ in range(30):
            assert _call_as("acc-free") == ""
        assert quota.peek("u-free").used == 0, "untrusted list: not refused, so not counted"
        assert _call_as("acc-twin-a") == "" and quota.peek("u-twin").used == 1, "blocked before: counted"
    p.write_text(good)
    (bdir / "blocked.json").unlink()

    # Reconnect with a different Skool account while the client is cached (4 h):
    # the next call counts against, and is freed by, the account connected now.
    _db("reconnect.sqlite")
    assert _call_as("acc-free") == "" and quota.peek("u-free").used == 1
    sessions.save("acc-free", _cookie("u-pay"))  # the dashboard, another process
    assert _call_as("acc-free") == "" and quota.peek("u-free").used == 1, "payer account now: not counted"
    assert mcp_server._skool_ids["acc-free"] == "u-pay"
    sessions.save("acc-free", _cookie("u-new2"))
    # The cached client still acts as the paying Skool account, so nothing is counted
    # until it is rebuilt (as before 2026-12-21); then the new account counts.
    assert _call_as("acc-free") == "" and quota.peek("u-new2").used == 0
    mcp_server._client_built["acc-free"] = -1e12
    assert _call_as("acc-free") == "" and quota.peek("u-new2").used == 1, "counted against the new account"
    sessions.delete("acc-free")
    assert "No Skool session stored" in _call_as("acc-free"), "disconnected: the session message"
    sessions.save("acc-free", _cookie("u-free"))
    os.environ.pop("CATKNOWS_KASSE_AB", None)


def hosted_self_check():
    """python -m catknows.mcp_server --self-check on the hosted setup (show_upgrade, forget_skool_session)."""
    import subprocess

    env = dict(os.environ, PYTHONPATH=str(ROOT))
    for flag in ("0", "1"):
        env["CATKNOWS_ALLOW_WRITE"] = flag
        r = subprocess.run([sys.executable, "-m", "catknows.mcp_server", "--self-check"], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=180)
        assert r.returncode == 0 and "self-check OK" in r.stdout, (flag, r.stdout[-300:], r.stderr[-800:])


def without_apps():
    """An SDK without MCP Apps (1.x): no card, no show_upgrade in the text, counting unchanged."""
    import builtins
    from datetime import date

    real = builtins.__import__

    def no_apps(name, *a, **k):
        if name == "mcp.server.apps":
            raise ImportError(name)
        return real(name, *a, **k)

    builtins.__import__ = no_apps
    try:
        assert upgrade_app.extension(lambda: {}) is None
    finally:
        builtins.__import__ = real
    assert "show_upgrade" not in quota.limit_reached(quota.Use(False, 25, date(2027, 1, 1)), card=False)


if __name__ == "__main__":
    counter()
    cleanup()
    _threads()
    wal_switch_race()
    _processes()
    broken_file()
    texts()
    gate()
    connect_and_lists()
    asyncio.run(_wire())
    asyncio.run(_fair())
    dashboard_view()
    hosted_self_check()
    without_apps()
    tmp.cleanup()
    print("free requests OK (payers never counted, 25 then refusal with plans link, month reset, shared Skool id, "
          "threads + processes, WAL switch race, broken file (also mid-month), cleanup, connecting free, untrusted list, reconnect, notice from 20, "
          "one call = one request, failures and Skool-free drafts free, Skool-reading drafts count and pay their confirm, parallel wire calls, purchase, card, dashboard, hosted self-check, no Apps)")
