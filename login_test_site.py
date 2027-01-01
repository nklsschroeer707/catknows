"""For the login tests: a made-up Skool and the real dashboard, all on this machine.

A tiny local site plays Skool (login page, cookie, home page). The dashboard
runs in its own process, with the log settings of production. Test helper only,
nothing in catknows/ imports it.
"""

from __future__ import annotations

import base64
import asyncio
import contextlib
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
SECRET = "geheim1-Pa$$w0rt-Xq"
MAIL = "ada-login-test@example.com"

LOGIN = """<!doctype html><title>Login</title><style>body{margin:0}
input{position:absolute;left:20px;width:380px;height:50px;font-size:18px}</style>
<form method=post action=/login><input name=email autocomplete=username style="top:100px">
<input name=password type=password autocomplete=current-password style="top:200px">
<button style="position:absolute;top:300px;left:20px">LOG IN</button></form>"""
HOME = """<!doctype html><p>made-up home</p><script>window.__NEXT_DATA__ =
{"props":{"self":{"id":"1","email":"other@example.com","name":"Ada L."}}}</script>"""


class Skool(BaseHTTPRequestHandler):
    slow = 0.0  # seconds the home page takes
    got: list[dict] = []  # submitted login forms
    token = "a.b.c"  # what the next login gets
    ended: set[str] = set()  # logins Skool has ended: api2 says 410, pages still load
    api_down = False
    asked: list[str] = []  # tokens api2 was asked with

    def log_message(self, *a):
        pass

    def _page(self, body, code=200, **head):
        with contextlib.suppress(OSError):
            self.send_response(code)
            self.send_header("content-type", "text/html")
            for k, v in head.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            self.wfile.write(body.encode())

    def do_GET(self):
        if self.path.startswith("/self/"):
            token = self.headers.get("authorization", "").removeprefix("Bearer ")
            Skool.asked.append(token)
            if Skool.api_down:
                return self._page("down", 500)
            if token in Skool.ended:
                return self._page("invalidated token", 410)
            return self._page('{"groups": []}')
        if self.path == "/":
            time.sleep(Skool.slow)
        self._page(LOGIN if self.path == "/login" else HOME)

    def do_POST(self):
        form = urllib.parse.parse_qs(self.rfile.read(int(self.headers["content-length"])).decode())
        Skool.got.append({k: v[0] for k, v in form.items()})
        self._page("", 303, location="/",
                   set_cookie=f"auth_token={Skool.token}; HttpOnly; Path=/; Max-Age=9999")


@contextlib.contextmanager
def made_up_skool():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Skool)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Skool.slow, Skool.got = 0.0, []
    Skool.token, Skool.ended, Skool.api_down, Skool.asked = "a.b.c", set(), False, []
    try:
        yield f"http://127.0.0.1:{srv.server_port}"
    finally:
        srv.shutdown()


def point_at(skool: str) -> None:
    """Send this process's login browsers to the made-up Skool."""
    from catknows import http, remote_login, safe_proxy

    # The login browser may reach public addresses only. This one, on this port,
    # is let through for the tests; there is no setting that could do it.
    at = urllib.parse.urlsplit(skool)
    safe_proxy.TEST_ONLY_ALLOWED = frozenset({(at.hostname, at.port)})
    http.SKOOL_API2 = skool
    remote_login.SKOOL_HOME_URL, remote_login.SKOOL_LOGIN_URL = skool + "/", skool + "/login"


def env_for(d: str) -> dict:
    from cryptography.fernet import Fernet

    return {"CATKNOWS_SESSION_DIR": f"{d}/sessions", "CATKNOWS_PROFILE_DIR": f"{d}/profiles",
            "CATKNOWS_SESSION_KEY": Fernet.generate_key().decode(),
            "CATKNOWS_BILLING_DIR": f"{d}/billing", "CATKNOWS_QUOTA_DB": f"{d}/q.sqlite"}


class TinyWebSocket(asyncio.Protocol):
    """Just enough RFC 6455 for uvicorn's ws= slot: production uses wsproto,
    which is not installed everywhere the tests run."""

    def __init__(self, config, server_state, app_state):
        self.app, self.queue, self.buf = config.loaded_app, asyncio.Queue(), b""
        self.state, self.text, self.open = app_state, b"", False

    def connection_made(self, transport):
        self.transport = transport

    def connection_lost(self, exc):
        self.queue.put_nowait({"type": "websocket.disconnect", "code": 1006})

    def data_received(self, data):
        self.buf += data
        if not self.open:
            head, sep, self.buf = self.buf.partition(b"\r\n\r\n")
            if not sep:
                self.buf = head
                return
            self.open = True
            first, *rest = head.decode().split("\r\n")
            headers = [(k.lower().encode(), v.strip().encode()) for k, v in
                       (line.split(":", 1) for line in rest)]
            key = dict(headers)[b"sec-websocket-key"]
            self.accept = base64.b64encode(hashlib.sha1(
                key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()).decode()
            scope = {"type": "websocket", "path": first.split()[1], "raw_path": b"", "root_path": "",
                     "query_string": b"", "headers": headers, "subprotocols": [], "scheme": "ws",
                     "asgi": {"version": "3.0"}, "http_version": "1.1", "client": ("127.0.0.1", 1),
                     "server": ("127.0.0.1", 1), "state": self.state}
            self.queue.put_nowait({"type": "websocket.connect"})
            self.task = asyncio.ensure_future(self.app(scope, self.queue.get, self.send))
        while len(self.buf) >= 6:
            fin, n, at = self.buf[0] & 0x80, self.buf[1] & 0x7F, 2
            if n == 126:
                n, at = struct.unpack(">H", self.buf[2:4])[0], 4
            elif n == 127:
                n, at = struct.unpack(">Q", self.buf[2:10])[0], 10
            if len(self.buf) < at + 4 + n:
                return
            mask, body, op = self.buf[at:at + 4], self.buf[at + 4:at + 4 + n], self.buf[0] & 15
            self.buf = self.buf[at + 4 + n:]
            body = bytes(b ^ mask[i % 4] for i, b in enumerate(body))
            if op == 8:
                self.queue.put_nowait({"type": "websocket.disconnect", "code": 1000})
                self.transport.close()
            elif op in (0, 1):
                self.text += body
                if fin:
                    self.queue.put_nowait({"type": "websocket.receive", "text": self.text.decode()})
                    self.text = b""

    async def send(self, m):
        if self.transport.is_closing():
            raise OSError("closed")
        if m["type"] == "websocket.accept":
            self.transport.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                                  f"Connection: Upgrade\r\nSec-WebSocket-Accept: {self.accept}\r\n\r\n").encode())
        elif m["type"] == "websocket.close":
            self.transport.write(b"\x88\x02" + struct.pack(">H", m.get("code", 1000)))
            self.transport.close()
        else:
            b = m["text"].encode()
            n = (bytes([len(b)]) if len(b) < 126 else b"\x7e" + struct.pack(">H", len(b))
                 if len(b) < 65536 else b"\x7f" + struct.pack(">Q", len(b)))
            self.transport.write(b"\x81" + n + b)


def serve(skool: str, port: int) -> None:
    """The dashboard process: main()'s settings, three people signed in."""
    import uvicorn

    from catknows import dashboard

    point_at(skool)
    for sub in ("u1", "u2", "u3"):
        dashboard._logins["sid-" + sub] = {"subject": sub, "email": MAIL, "cleared": True, "exp": 9e12}
    uvicorn.run(dashboard.app, host="127.0.0.1", port=port, ws=TinyWebSocket,
                log_config=dashboard.access_log_config())


class Site:
    def __init__(self, tmp: Path, url: str, skool: str, env: dict):
        self.tmp, self.url, self.skool, self.env = tmp, url, skool, env
        self.log = tmp / "server.log"

    def browsers(self) -> int:
        """Login browsers alive on the server, counted from outside."""
        return browsers(self.tmp / "profiles")

    def wait_browsers(self, want: int, within: float) -> float:
        t = time.monotonic()
        while self.browsers() != want:
            assert time.monotonic() - t < within, f"{self.browsers()} browsers after {within} s, wanted {want}"
            time.sleep(0.05)
        return time.monotonic() - t

    def profiles(self) -> int:
        """Browser profiles left on disk."""
        d = self.tmp / "profiles"
        return sum(p.is_dir() for p in d.iterdir()) if d.exists() else 0

    def wait_profiles(self, want: int, within: float = 5) -> None:
        t = time.monotonic()
        while self.profiles() != want:
            assert time.monotonic() - t < within, f"{self.profiles()} profiles on disk, wanted {want}"
            time.sleep(0.05)


def browsers(profiles: Path) -> int:
    n = 0
    for p in Path("/proc").glob("[0-9]*/cmdline"):
        with contextlib.suppress(OSError):
            cmd = p.read_bytes().decode(errors="replace")
            n += f"--user-data-dir={profiles}" in cmd and "--type=" not in cmd
    return n


@contextlib.contextmanager
def site(**extra):
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with made_up_skool() as skool, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        s = Site(Path(d), f"http://localhost:{port}", skool, env_for(d))
        env = {**os.environ, **s.env, "PYTHONPATH": str(ROOT), "CATKNOWS_DASHBOARD_URL": s.url, **extra}
        with s.log.open("wb") as out:
            proc = subprocess.Popen([sys.executable, __file__, skool, str(port)],
                                    env=env, stdout=out, stderr=out)
        try:
            for _ in range(400):
                if "startup complete" in s.log.read_text():
                    break
                time.sleep(0.05)
            yield s
        finally:
            proc.terminate()
            proc.wait(20)


@contextlib.contextmanager
def visitor(s: Site, user="u1", size=(1280, 900), **ctx):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            yield new_visitor(browser, s, user, size, **ctx)
        finally:
            browser.close()


def new_visitor(browser, s: Site, user, size=(1280, 900), **kw):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, **kw)
    ctx.add_cookies([{"name": "catknows_session", "value": f"sid-{user}", "url": s.url}])
    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=s.url)
    return ctx.new_page()


def run_all(names: dict) -> None:
    """What `python test_x.py` does: every test, one line each, red at the end."""
    red = 0
    for name, fn in list(names.items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok  {name}")
            except Exception as e:  # noqa: BLE001 - report every one, then fail
                red += 1
                why = (str(e) or "assertion").splitlines()[0][:240]
                print(f"RED {name}: {type(e).__name__} line {_line(e)}: {why}")
    if red:
        raise SystemExit(f"{red} red")
    print("all green")


def _line(e):
    tb = e.__traceback__
    while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == tb.tb_frame.f_code.co_filename or tb.tb_frame.f_code.co_name == "run_all":
        tb = tb.tb_next
    return tb.tb_lineno


if __name__ == "__main__":
    serve(sys.argv[1], int(sys.argv[2]))
