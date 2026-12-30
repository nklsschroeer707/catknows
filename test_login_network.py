"""The login browser reaches public addresses only. Real Chromium, local servers.

One local site plays the outside world: it is let through, by address and port,
the way login_test_site.point_at() does it for the other login tests. A second
one plays an internal service on the same machine. It counts every connection
and every UDP packet, on IPv4 and IPv6, and must count none.

What must hold:
* no page gets there: opened directly, by redirect, popup, frame, form, fetch,
  WebSocket, service worker, WebRTC, WebTransport, or by a name that leads there;
* the check and the connection use the same address, whatever the name says next;
* the same pages do get there in a browser without the protection, or this test
  would prove nothing;
* encrypted traffic goes through byte for byte;
* the proxy serves this user's processes only, and ends with its browser;
* without the proxy there is no login window and no network, and people are told;
* the exception for tests cannot be switched on by a setting.

Run: python test_login_network.py    (no network, needs Chromium)
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import ipaddress
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from catknows import remote_login, safe_proxy
from login_test_site import ROOT, env_for, run_all

SW = """self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('message', e => e.waitUntil(fetch(e.data, {mode: 'no-cors'})
  .then(() => e.source.postMessage('in'), () => e.source.postMessage('failed'))));"""


class Outside(BaseHTTPRequestHandler):
    """The site that is let through."""

    protocol_version = "HTTP/1.1"
    asked: list[str] = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        Outside.asked.append(self.path)
        path, _, to = self.path.partition("?to=")
        body = (SW if path == "/sw.js" else f"<!doctype html><title>outside</title>{path}").encode()
        with contextlib.suppress(OSError):
            self.send_response(302 if path == "/away" else 200)
            if path == "/away":
                self.send_header("Location", to)
            self.send_header("Content-Type", "text/javascript" if path == "/sw.js" else "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    do_POST = do_GET


class Inside:
    """The internal service: one port, TCP and UDP, IPv4 and IPv6."""

    def __init__(self):
        self.seen: list[str] = []
        self.socks = [socket.create_server(("127.0.0.1", 0))]
        self.port = self.socks[0].getsockname()[1]
        with contextlib.suppress(OSError):
            self.socks.append(socket.create_server(("::1", self.port), family=socket.AF_INET6))
        for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
            with contextlib.suppress(OSError):
                s = socket.socket(family, socket.SOCK_DGRAM)
                s.bind((host, self.port))
                self.socks.append(s)
        for s in self.socks:
            threading.Thread(target=self._listen, args=(s,), daemon=True).start()

    def _listen(self, s):
        with contextlib.suppress(OSError):
            while True:
                if s.type == socket.SOCK_DGRAM:
                    if not s.recvfrom(4096)[0]:
                        return  # closed
                    self.seen.append("udp")
                    continue
                c, _ = s.accept()
                self.seen.append("tcp")
                threading.Thread(target=self._answer, args=(c,), daemon=True).start()

    @staticmethod
    def _answer(c):
        with contextlib.suppress(OSError), c:
            c.settimeout(3)
            c.recv(4096)
            c.sendall(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\nContent-Length: 6\r\n"
                      b"Connection: close\r\n\r\ninside")

    def close(self):
        for s in self.socks:
            with contextlib.suppress(OSError):
                s.shutdown(socket.SHUT_RDWR)
            s.close()


@contextlib.contextmanager
def world(allow=True):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Outside)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    inside, Outside.asked = Inside(), []
    out = f"http://127.0.0.1:{srv.server_port}"
    # Names, as a DNS server under somebody else's control would answer them.
    real = asyncio.base_events.BaseEventLoop.getaddrinfo

    async def lookup(self, host, port, **kw):
        return await real(self, "127.0.0.1" if str(host).endswith(".example") else host, port, **kw)

    allowed = frozenset({("127.0.0.1", srv.server_port)}) if allow else frozenset()
    try:
        with patch.object(safe_proxy, "TEST_ONLY_ALLOWED", allowed), \
                patch.object(asyncio.base_events.BaseEventLoop, "getaddrinfo", lookup), \
                patch.object(remote_login, "SKOOL_HOME_URL", out + "/"), \
                patch.object(remote_login, "SKOOL_LOGIN_URL", out + "/login"):
            yield out, inside
    finally:
        srv.shutdown()
        srv.server_close()
        inside.close()


# Each way in, run on a page of the outside site. {in}: host:port of the
# internal service. They end by themselves or are cut off after four seconds.
WAYS = {
    "redirect in a fetch": "fetch('/away?to=http://{in}/', {mode: 'no-cors'})",
    "fetch": "fetch('http://{in}/', {mode: 'no-cors'})",
    "picture": "new Promise(r => { const i = new Image(); i.onload = i.onerror = r; i.src = 'http://{in}/i.png'; })",
    "frame": "new Promise(r => { const f = document.createElement('iframe'); f.onload = r;"
             " f.src = 'http://{in}/'; document.body.append(f); })",
    "frame by redirect": "new Promise(r => { const f = document.createElement('iframe'); f.onload = r;"
                         " f.src = '/away?to=http://{in}/'; document.body.append(f); })",
    "websocket": "new Promise(r => { const w = new WebSocket('ws://{in}/'); w.onopen = w.onclose = w.onerror = r; })",
    "beacon": "navigator.sendBeacon('http://{in}/', 'x')",
    "popup": "new Promise(r => { window.open('http://{in}/'); setTimeout(r, 1500); })",
    "popup by redirect": "new Promise(r => { window.open('/away?to=http://{in}/'); setTimeout(r, 1500); })",
    "form in a popup": "new Promise(r => { const f = document.createElement('form'); f.action = 'http://{in}/';"
                       " f.method = 'post'; f.target = '_blank'; document.body.append(f); f.submit(); setTimeout(r, 1500); })",
    "service worker": "navigator.serviceWorker.register('/sw.js').then(() => navigator.serviceWorker.ready)"
                      ".then(g => new Promise(r => { navigator.serviceWorker.onmessage = r;"
                      " g.active.postMessage('http://{in}/'); }))",
    "webrtc over udp": "(async () => { const p = new RTCPeerConnection({iceServers: [{urls: 'stun:{in}'}]});"
                       " p.createDataChannel('x'); await p.setLocalDescription(); await new Promise(r => setTimeout(r, 2500)); p.close(); })()",
    "webrtc over tcp": "(async () => { const p = new RTCPeerConnection({iceServers: [{urls: 'turn:{in}?transport=tcp',"
                       " username: 'u', credential: 'c'}]});"
                       " p.createDataChannel('x'); await p.setLocalDescription(); await new Promise(r => setTimeout(r, 2500)); p.close(); })()",
    "webtransport": "(async () => { const t = new WebTransport('https://{in}/'); await t.ready; })()",
}
# How the internal service can be written.
SPELLINGS = ("127.0.0.1", "localhost", "[::1]", "[::ffff:127.0.0.1]", "0.0.0.0", "2130706433", "127.1",
             "inside.example")


async def _try_all(ctx, page, out, inside) -> dict[str, int]:
    """way -> how often the internal service was reached by it."""
    hits = {}

    async def one(name, doing):
        before = len(inside.seen)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(doing(), 5)
        await asyncio.sleep(0.3)
        hits[name] = len(inside.seen) - before
        for extra in ctx.pages:
            if extra != page:
                await extra.close()

    for host in SPELLINGS:
        await one(f"direct: {host}", lambda: page.goto(f"http://{host}:{inside.port}/", timeout=4000))
    await one("redirect", lambda: page.goto(f"{out}/away?to=http://127.0.0.1:{inside.port}/", timeout=4000))
    for name, js in WAYS.items():
        await page.goto(out + "/page")
        await one(name, lambda: page.evaluate(js.replace("{in}", f"127.0.0.1:{inside.port}")))
    return hits


@contextlib.contextmanager
def _env():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, patch.dict(os.environ, env_for(d)):
        yield Path(d)


def test_the_login_browser_never_reaches_the_inside():
    async def go():
        m = remote_login.LoginManager()
        with world() as (out, inside), patch.object(remote_login, "manager", m):
            s = await m.start("u1")
            try:
                assert Outside.asked[:2] == ["/", "/login"], Outside.asked
                hits = await _try_all(s.context, s.page, out, inside)
                await s.page.goto(out + "/still-works")
                assert Outside.asked[-1] == "/still-works"
                port = s.context.safe_proxy.port
            finally:
                await m.finish("u1")
            assert inside.seen == [], {k: v for k, v in hits.items() if v}
            assert "/sw.js" in Outside.asked, "the service worker never ran"
            with contextlib.suppress(ConnectionRefusedError):
                socket.create_connection(("127.0.0.1", port), 1).close()
                raise AssertionError("the proxy outlived its browser")

    with _env():
        asyncio.run(go())


def test_the_same_pages_get_there_without_the_protection():
    async def go():
        from playwright.async_api import async_playwright

        with world() as (out, inside):
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(args=[
                    "--host-resolver-rules=MAP *.example 127.0.0.1"])
                ctx = await browser.new_context()
                hits = await _try_all(ctx, await ctx.new_page(), out, inside)
                await browser.close()
            missing = {k for k, v in hits.items() if not v}
            print(f"    unprotected: {len(hits) - len(missing)} of {len(hits)} ways reach the inside")
            assert not missing, f"these prove nothing here: {missing}"

    asyncio.run(go())


def test_the_silent_refresh_goes_the_same_way():
    async def go():
        with world() as (out, inside), _env() as d, \
                patch.object(remote_login, "SKOOL_HOME_URL", f"{out}/away?to=http://127.0.0.1:{inside.port}/"):
            with contextlib.suppress(Exception):
                assert await remote_login._refresh(d / "p") is None
            assert Outside.asked and inside.seen == [], (Outside.asked, inside.seen)

    asyncio.run(go())


def test_which_addresses_are_public():
    for no in ("127.0.0.1", "127.9.9.9", "0.0.0.0", "0.1.2.3", "10.0.0.1", "172.17.0.1", "172.18.0.2",
               "192.168.1.1", "100.64.0.1", "169.254.169.254", "224.0.0.1", "239.1.1.1", "240.0.0.1",
               "255.255.255.255", "192.0.0.1", "192.0.2.1", "198.18.0.1", "203.0.113.5",
               "::", "::1", "::7f00:1", "::ffff:127.0.0.1", "::ffff:10.0.0.1", "64:ff9b::7f00:1",
               "64:ff9b:1::1", "fc00::1", "fd12::1", "fe80::1", "fe80::1%lo", "fec0::1", "ff02::1",
               "2001::1", "2001:db8::1", "2002:7f00:1::", "100::1", "", "localhost", "1.2.3"):
        assert not safe_proxy.is_public(no), no
    for yes in ("1.1.1.1", "8.8.8.8", "::ffff:8.8.8.8", "2606:4700:4700::1111", "2a01:4f8::1"):
        assert safe_proxy.is_public(yes), yes
    # The server's own public address: the kernel would answer with it as sender.
    # The server's own public addresses, second ones too: what can be bound is ours.
    mine = {"8.8.8.8", "8.8.4.4", "2600::1"}

    def bind(_, address):
        if address[0] == "9.9.9.9":
            raise OSError(errno.EACCES, "no clear answer")
        if address[0] not in mine:
            raise OSError(errno.EADDRNOTAVAIL, "not here")

    with patch.object(safe_proxy.socket.socket, "bind", bind):
        for no in (*mine, "9.9.9.9"):
            assert not safe_proxy.is_public(no), no
        assert safe_proxy.is_public("1.1.1.1") and safe_proxy.is_public("2606:4700::1111")
    assert safe_proxy._is_this_machine(ipaddress.ip_address("127.0.0.1"))


def test_the_address_checked_is_the_address_used():
    answers = [["10.0.0.1"], ["8.8.8.8", "127.0.0.1"], ["127.0.0.1"]]
    looked, used = [], []

    async def lookup(self, host, port, **kw):
        looked.append(host)
        return [(2, 1, 6, "", (a, port)) for a in answers[len(looked) - 1]]

    async def connect(host, port, **kw):
        used.append(host)
        return "r", "w"

    async def go():
        for expect in (safe_proxy.Refused, None):
            try:
                await safe_proxy._connect("changing.example", 443)
                assert expect is None
            except safe_proxy.Refused:
                assert expect

    with patch.object(asyncio.base_events.BaseEventLoop, "getaddrinfo", lookup), \
            patch.object(safe_proxy.asyncio, "open_connection", connect):
        asyncio.run(go())
    assert len(looked) == 2, "one lookup per connection"
    assert used == ["8.8.8.8"], used


async def _ask(proxy, data: bytes) -> bytes:
    r, w = await asyncio.open_connection("127.0.0.1", proxy.port)
    w.write(data)
    try:
        return await asyncio.wait_for(r.read(4096), 5)
    except ConnectionResetError:
        return b""
    finally:
        w.close()


def test_a_tunnel_changes_no_byte():
    sent = b"\x16\x03\x01" + os.urandom(200_000)

    async def go():
        got = bytearray()

        async def echo(r, w):
            while data := await r.read(65536):
                got.extend(data)
                w.write(data)
                await w.drain()
            w.close()

        srv = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = srv.sockets[0].getsockname()[1]
        with patch.object(safe_proxy, "TEST_ONLY_ALLOWED", frozenset({("127.0.0.1", port)})):
            proxy = await safe_proxy.SafeProxy().start()
            r, w = await asyncio.open_connection("127.0.0.1", proxy.port)
            w.write(f"CONNECT localhost:{port} HTTP/1.1\r\nHost: localhost:{port}\r\n\r\n".encode())
            assert (await r.readuntil(b"\r\n\r\n")).startswith(b"HTTP/1.1 200 ")
            w.write(sent)
            w.write_eof()
            back = await asyncio.wait_for(r.read(-1), 10)
            w.close()
            proxy.close()
        srv.close()
        assert bytes(got) == sent == back

    asyncio.run(go())


def test_the_proxy_answers_nobody_else():
    async def go():
        proxy = await safe_proxy.SafeProxy().start()
        ask = b"CONNECT 127.0.0.1:1 HTTP/1.1\r\n\r\n"
        assert proxy._server.sockets[0].getsockname()[0] == "127.0.0.1"
        assert (await _ask(proxy, ask)).startswith(b"HTTP/1.1 403 ")
        for odd in (b"GET / HTTP/1.1\r\n\r\n", b"GET ftp://a/ HTTP/1.1\r\n\r\n", b"CONNECT :1 HTTP/1.1\r\n\r\n",
                    b"nonsense\r\n\r\n", b"CONNECT a:99999 HTTP/1.1\r\n\r\n", b"CONNECT [::1 HTTP/1.1\r\n\r\n"):
            assert b" 200 " not in await _ask(proxy, odd), odd
        if Path("/proc/net/tcp").exists():
            me = os.getuid()
            with patch.object(safe_proxy.os, "getuid", lambda: me + 1):
                assert await _ask(proxy, ask) == b"", "answered another user's process"
        proxy.close()

    asyncio.run(go())


def test_without_the_proxy_there_is_no_login_window():
    async def go():
        m = remote_login.LoginManager()
        started = []

        async def broken(self):
            raise OSError("no port")

        with world() as (out, inside), patch.object(remote_login, "manager", m):
            from playwright.async_api import BrowserType

            real = BrowserType.launch_persistent_context

            async def launch(self, *a, **kw):
                started.append(1)
                return await real(self, *a, **kw)

            with patch.object(BrowserType, "launch_persistent_context", launch):
                with patch.object(safe_proxy.SafeProxy, "start", broken):
                    await _refused(m)
                assert not started and not Outside.asked, "a browser without the proxy"

                # It stops while the browser starts: no page, and the same words.
                async def launch_then_stop(self, *a, **kw):
                    ctx = await launch(self, *a, **kw)
                    for p in proxies:
                        p.close()
                    return ctx

                proxies = []
                start = safe_proxy.SafeProxy.start

                async def remember(self):
                    proxies.append(self)
                    return await start(self)

                with patch.object(BrowserType, "launch_persistent_context", launch_then_stop), \
                        patch.object(safe_proxy.SafeProxy, "start", remember):
                    await _refused(m)
                assert started and not Outside.asked, Outside.asked

                # It stops during the login: no network, and the window notices.
                s = await m.start("u1")
                assert s.online
                asked = len(Outside.asked)
                s.context.safe_proxy.close()
                assert not s.online
                with contextlib.suppress(Exception):
                    await s.page.goto(out + "/later", timeout=4000)
                    raise SystemExit("a page opened without the proxy")
                assert len(Outside.asked) == asked and not inside.seen
                await m.finish("u1")

    async def _refused(m):
        try:
            await m.start("u1")
        except remote_login.LoginError as e:
            assert str(e) == remote_login.NO_SAFE_WAY_OUT, e
        else:
            raise AssertionError("the login window opened")
        assert not m._sessions, "the slot must be free again"

    with _env():
        asyncio.run(go())


def test_people_are_told_when_the_proxy_stops_during_a_login():
    from catknows import dashboard

    class Socket:
        cookies, headers = {dashboard.COOKIE: "sid"}, {}

        def __init__(self, m):
            self.m, self.said = m, []

        async def accept(self):
            pass

        async def close(self, code=1000):
            pass

        async def receive_json(self):
            await asyncio.sleep(60)

        async def send_json(self, msg):
            self.said.append(msg)
            if msg["type"] == "ready":
                self.m.get("u1").context.safe_proxy.close()

    async def go():
        m = remote_login.LoginManager()
        me = {"sid": {"subject": "u1", "email": "a@b.c", "cleared": True, "exp": 9e12}}
        with world() as (out, inside), patch.object(remote_login, "manager", m), \
                patch.object(dashboard, "_logins", me):
            ws = Socket(m)
            await asyncio.wait_for(dashboard.connect_ws(ws), 30)
            assert ws.said[-1] == {"type": "error", "message": remote_login.NO_SAFE_WAY_OUT}, ws.said[-1]
            assert not m._sessions

    with _env():
        asyncio.run(go())


def test_the_exception_is_for_tests_alone():
    code = "from catknows import dashboard, mcp_server, remote_login, safe_proxy as s; print(s.TEST_ONLY_ALLOWED)"
    env = {**os.environ, "PYTHONPATH": str(ROOT), "TEST_ONLY_ALLOWED": "127.0.0.1:1",
           "CATKNOWS_TEST_ONLY_ALLOWED": "127.0.0.1:1"}
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "frozenset()", out.stdout
    used = {(f.name, line.strip()) for f in (ROOT / "catknows").glob("*.py")
            for line in f.read_text().splitlines() if "TEST_ONLY_ALLOWED" in line}
    assert used == {
        ("safe_proxy.py", "TEST_ONLY_ALLOWED: frozenset[tuple[str, int]] = frozenset()"),
        ("safe_proxy.py", "good = [a for a in addresses if is_public(a) or (a, port) in TEST_ONLY_ALLOWED]"),
    }, used
    assert not re.search(r"os\.environ|getenv", (ROOT / "catknows" / "safe_proxy.py").read_text())


def test_no_other_place_starts_a_browser():
    """auth.login() opens a window on the user's own computer; with per-user
    sessions on, nothing calls it."""
    found = {f.name: len(n) for f in (ROOT / "catknows").glob("*.py")
             if (n := re.findall(r"\.(?:launch|launch_persistent_context|connect_over_cdp|launch_server)\(",
                                 f.read_text()))}
    assert found == {"auth.py": 1, "remote_login.py": 1}, found
    import catknows
    from catknows import mcp_server

    def window(*a, **kw):
        raise SystemExit("the hosted server opened a login window")

    with _env(), patch.object(catknows, "login", window):
        for subject in ("", "somebody"):
            with patch.object(mcp_server, "_subject", lambda: subject):
                try:
                    mcp_server._get_client()
                except Exception:
                    continue
                raise AssertionError("a client without a stored login")


if __name__ == "__main__":
    run_all(globals())
