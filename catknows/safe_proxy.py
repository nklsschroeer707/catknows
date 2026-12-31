"""The only way out for the login browser: to public addresses, nowhere else.

The streamed login runs a real browser on the server, and pages in it decide
where it connects to. From the server's own position that would include things
the internet cannot see: services on loopback, container networks, the
provider's metadata address. So the browser gets no network of its own. Every
connection goes through this small proxy, which looks the name up itself,
checks the address and connects to exactly the address it checked. A name that
answers differently a second later changes nothing, and it does not matter who
asked: page, frame, popup, redirect, WebSocket or service worker.

Encrypted traffic is passed on byte for byte (CONNECT). TLS and headers stay
the browser's own, so a site sees what it would have seen without the proxy.

One proxy per browser, on 127.0.0.1 and a random port, for this user's own
processes only. When it cannot run, there is no browser; when it stops, the
browser has no network. It never falls back to an open connection.

Names are looked up in threads of the proxy's own, with a limit in number and
time. A page full of names that never answer slows down its own window, not
another login, a disconnect or a refresh.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import ipaddress
import logging
import os
import socket
import struct
import threading
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger("catknows")

HEAD_LIMIT = 64 * 1024
HEAD_TIMEOUT = 60.0
CONNECT_TIMEOUT = 10.0
# A little above 5 s: that is when the system asks again after a lost packet.
LOOKUP_TIMEOUT = 6.0
# Lookups at a time, per proxy. Chromium opens 32 connections to a proxy at
# once, so healthy names do not wait here even when some others hang.
LOOKUPS = 64

# For the tests alone, whose made-up sites live on this machine: exact
# (address, port) pairs. Deliberately no setting and no environment variable.
# Only test code assigns this (test_login_network.py checks that).
TEST_ONLY_ALLOWED: frozenset[tuple[str, int]] = frozenset()

# 2000::/3 is the public part of IPv6. Out of it: Teredo and 6to4, which carry
# an IPv4 address inside.
_V6_PUBLIC = ipaddress.ip_network("2000::/3")
_V6_TUNNELS = (ipaddress.ip_network("2001::/32"), ipaddress.ip_network("2002::/16"))


class Refused(Exception):
    """Not a public address."""


def is_public(address: str) -> bool:
    """May the login browser talk to this address? Anything unclear is a no."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip not in _V6_PUBLIC or any(ip in net for net in _V6_TUNNELS):
            return False
    return (ip.is_global and not ip.is_multicast and not ip.is_reserved
            and not ip.is_unspecified and not _is_this_machine(ip))


def _is_this_machine(ip) -> bool:
    """Any of the server's own addresses: connections to them stay inside, past
    the firewall. Only an address of this machine can be bound, so the kernel
    knows them all, second ones too. No packet is sent. Anything but a clear
    "not mine" counts as mine."""
    family = socket.AF_INET6 if ip.version == 6 else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            s.bind((str(ip), 0))
    except OSError as e:
        return e.errno != errno.EADDRNOTAVAIL
    return True


def _is_own_process(peer: tuple, local: tuple) -> bool:
    """Does the other end of this connection belong to this server's user?

    /proc/net/tcp names the owner of every socket. Without it (macOS) there is
    no answer; the address check above holds for everybody anyway.
    """
    def key(addr):
        return "%08X:%04X" % (struct.unpack("=I", socket.inet_aton(addr[0]))[0], addr[1])

    try:
        lines = Path("/proc/net/tcp").read_text().splitlines()[1:]
    except OSError:
        return True
    want = [key(peer), key(local)]
    return any(f[1:3] == want and int(f[7]) == os.getuid() for f in map(str.split, lines))


async def _pump(reader, writer) -> None:
    with contextlib.suppress(OSError):
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
        writer.write_eof()


class SafeProxy:
    """Start it before the browser, close it after. ``args`` go to Chromium."""

    def __init__(self) -> None:
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task] = set()
        self._said = False
        self._places = asyncio.Semaphore(LOOKUPS)

    async def start(self) -> "SafeProxy":
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0, limit=HEAD_LIMIT)
        return self

    @property
    def running(self) -> bool:
        return self._server is not None and self._server.is_serving()

    @property
    def port(self) -> int:
        assert self._server is not None
        return self._server.sockets[0].getsockname()[1]

    @property
    def args(self) -> list[str]:
        return [
            f"--proxy-server=http://127.0.0.1:{self.port}",
            # Without this Chromium goes to loopback addresses directly.
            "--proxy-bypass-list=<-loopback>",
            # Second lock: the browser itself can look up and reach nothing but
            # the proxy, should anything ever try to go around it.
            "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1",
            # Both speak UDP, which no such proxy can carry.
            "--disable-quic",
            "--webrtc-ip-handling-policy=disable_non_proxied_udp",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        ]

    def close(self, *_) -> None:
        if self._server is not None:
            self._server.close()
        for task in list(self._tasks):
            task.cancel()

    async def _look_up(self, host: str, port: int) -> list:
        """getaddrinfo in a thread of its own. It cannot be interrupted, so when
        nobody waits any more the thread is left to end by itself (the system
        gives up after some seconds) and keeps its place until then. A daemon,
        and not asyncio's shared threads: those are waited for at the end of
        asyncio.run() and of the process."""
        await self._places.acquire()
        loop = asyncio.get_running_loop()
        answer = loop.create_future()

        def done(found, error) -> None:
            self._places.release()
            if answer.done():
                return  # given up
            if error:
                answer.set_exception(error)
            else:
                answer.set_result(found)

        def work() -> None:
            found = error = None
            try:
                found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            except Exception as e:
                error = e
            with contextlib.suppress(RuntimeError):  # the loop is gone, and the proxy with it
                loop.call_soon_threadsafe(done, found, error)

        try:
            threading.Thread(target=work, name="lookup", daemon=True).start()
        except RuntimeError as e:  # no more threads: no lookup, no connection
            self._places.release()
            raise OSError("no thread for a lookup") from e
        return await answer

    async def _connect(self, host: str, port: int):
        """Look up, check, connect to what was checked."""
        found = await asyncio.wait_for(self._look_up(host, port), LOOKUP_TIMEOUT)
        addresses = list(dict.fromkeys(info[4][0] for info in found))
        good = [a for a in addresses if is_public(a) or (a, port) in TEST_ONLY_ALLOWED]
        if not good:
            raise Refused
        for i, address in enumerate(good):
            try:
                return await asyncio.wait_for(
                    asyncio.open_connection(address, port),
                    CONNECT_TIMEOUT if address == good[-1] else CONNECT_TIMEOUT / 3)
            except (OSError, asyncio.TimeoutError):
                if i == len(good) - 1:
                    raise

    async def _serve(self, reader, writer) -> None:
        task = asyncio.current_task()
        self._tasks.add(task)
        try:
            await self._answer(reader, writer)
        except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError,
                asyncio.LimitOverrunError, asyncio.CancelledError):
            pass  # one connection less; the browser shows its own error
        finally:
            self._tasks.discard(task)
            writer.close()

    async def _answer(self, reader, writer) -> None:
        if not _is_own_process(writer.get_extra_info("peername"), writer.get_extra_info("sockname")):
            return
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), HEAD_TIMEOUT)
        first, _, fields = head.decode("latin-1").partition("\r\n")
        method, target, _ = first.split(" ")
        tunnel = method == "CONNECT"
        url = urlsplit("//" + target if tunnel else target)
        if not url.hostname or (not tunnel and url.scheme != "http"):
            return await self._say(writer, "400 Bad Request")
        try:
            up_reader, up_writer = await self._connect(url.hostname, url.port or (443 if tunnel else 80))
        except Refused:
            if not self._said:  # once per browser, without the name
                self._said = True
                log.warning("login browser: refused a connection to an address that is not public")
            return await self._say(writer, "403 Forbidden")
        except (OSError, UnicodeError, asyncio.TimeoutError):
            return await self._say(writer, "502 Bad Gateway")
        try:
            if tunnel:
                writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            else:
                up_writer.write(_plain_request(method, url, fields))
            up = asyncio.ensure_future(_pump(reader, up_writer))
            try:
                await _pump(up_reader, writer)
                if tunnel:
                    await up
            finally:
                up.cancel()
        finally:
            up_writer.close()

    @staticmethod
    async def _say(writer, status: str) -> None:
        text = b"The login window cannot open this address."
        writer.write(f"HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: {len(text)}"
                     "\r\nConnection: close\r\n\r\n".encode() + text)
        await writer.drain()


def _plain_request(method: str, url, fields: str) -> bytes:
    """An unencrypted request as the site itself expects it. One per connection,
    so the next one is checked again."""
    path = (url.path or "/") + (f"?{url.query}" if url.query else "")
    keep = [f for f in fields.split("\r\n") if f and
            f.split(":", 1)[0].strip().lower() not in ("connection", "proxy-connection", "proxy-authorization")]
    return "\r\n".join([f"{method} {path} HTTP/1.1", *keep, "Connection: close", "", ""]).encode("latin-1")
