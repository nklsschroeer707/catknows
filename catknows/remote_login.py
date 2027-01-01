"""Streamed remote login: a server-side browser, driven from the user's screen.

Skool's ``auth_token`` is httpOnly and its WAF challenge only solves in a real
browser, so there is no OAuth redirect to borrow (plan §2a). Instead the server
opens Skool's *own* login page in a real Chromium here, streams it to the user,
and takes the cookie out of the jar afterwards. The user types their password
into Skool's page (Google/Apple SSO works for the same reason). The keystrokes
do pass through this process on their way there. They are never stored or logged.

The transport is CDP screencast over a WebSocket: Chromium already encodes JPEG
frames for us (``Page.startScreencast``) and already accepts synthetic input
(``Input.dispatchMouseEvent``). That is the whole protocol. No WebRTC stack, no
TURN server, no second service to run — Playwright and Chromium are already
dependencies, and Xvfb is already installed.

ponytail: ~15 fps JPEG, not WebRTC/H.264. Right for a 30-second login; swap in
Neko or a real WebRTC pipeline if this ever has to carry a long session.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import sessions
from .auth import SKOOL_HOME_URL, SKOOL_LOGIN_URL, _cookies_to_session
from .safe_proxy import SafeProxy

log = logging.getLogger("catknows")

# The box runs 4 GB with no swap and Keycloak already holds ~600 MB, so a burst
# of logins must be refused rather than OOM-killed halfway through someone's
# password entry. Chromium measures ~300-400 MB per instance here.
MAX_SESSIONS = int(os.environ.get("CATKNOWS_LOGIN_MAX_SESSIONS", "2"))

# A login is seconds of work. This long without a gesture is an abandoned tab.
SESSION_TTL = float(os.environ.get("CATKNOWS_LOGIN_TTL", "300"))

# And no login may hold one of the few slots longer than this, however active.
MAX_AGE = float(os.environ.get("CATKNOWS_LOGIN_MAX_AGE", "900"))

# How long a disconnect waits for a browser on that profile to close: a refresh
# ends within seconds, an open login within one (connect_ws looks every second).
WAIT_FOR_PROFILE = 45.0

SCALE = 2  # phones have dense screens: at 1 the picture is blurred there
VIEWPORT = {"width": 420, "height": 640}  # phone-shaped: §2a wants mobile to work


class LoginError(RuntimeError):
    """Something the user should be told, verbatim."""


@dataclass
class LoginSession:
    """One user's in-flight browser login."""

    subject: str
    playwright: Any
    context: Any
    page: Any
    cdp: Any
    started: float = field(default_factory=time.monotonic)
    frames: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=2))
    done: bool = False
    touched: float | None = None  # last valid gesture
    ticket: str = ""  # sessions.open_login()
    lock: Any = None  # held while this browser uses the profile

    @property
    def idle(self) -> float:
        return time.monotonic() - (self.touched or self.started)

    @property
    def time_left(self) -> float:
        return min(SESSION_TTL - self.idle, self.started + MAX_AGE - time.monotonic())

    @property
    def online(self) -> bool:
        """Is the browser's one way out still there? Without it it has none."""
        return self.context.safe_proxy.running

    async def close(self) -> None:
        # Each step is independent: a dead browser must not leave Playwright
        # running, so failures here are swallowed one at a time.
        for shut in (
            lambda: self.cdp.detach(),
            lambda: _close_browser(self.context),
            lambda: self.playwright.stop(),
        ):
            with contextlib.suppress(Exception):
                await shut()
        _release(self)


class _Boot:
    """A slot whose browser is still starting. Falsy: there is no session yet."""

    def __init__(self) -> None:
        self.context: Any = None
        self.ticket = ""
        self.lock: Any = None
        self.aborted = False
        self.over = asyncio.Event()

    def __bool__(self) -> bool:
        return False

    async def abort(self) -> None:
        # Not a task cancel: that would leave Playwright half shut and Chromium
        # running. Closing the context makes the pending page load fail instead.
        self.aborted = True
        if self.context is not None:
            with contextlib.suppress(Exception):
                await _close_browser(self.context)
        await self.over.wait()


class LoginManager:
    """Owns the live browser sessions, one per OAuth subject."""

    def __init__(self) -> None:
        self._sessions: dict[str, LoginSession] = {}
        self._lock = asyncio.Lock()

    def profile_dir(self, subject: str) -> Path:
        """Per-user Chromium profile, so a refresh later runs headless (§2a).

        Named after a hash of the subject for the same reason the session store
        is: no user id in a path, and no way to escape the base directory.
        """
        return self.profiles_root() / sessions.hashed(subject)

    @staticmethod
    def profiles_root() -> Path:
        return Path(os.environ.get("CATKNOWS_PROFILE_DIR", "/var/lib/catknows/skool-profile"))

    async def _reap(self) -> None:
        """Drop sessions past their TTL. Called before every admission check.

        Skips falsy entries: those are slots reserved by a start() that is
        still booting its browser, and reaping one would let a third login in
        past the cap.
        """
        for subject, s in list(self._sessions.items()):
            if not s:
                continue
            if s.done or s.time_left <= 0:
                await s.close()
                self._sessions.pop(subject, None)
                await _clean_up(subject, s.ticket)

    async def start(self, subject: str) -> LoginSession:
        """Open Skool's login page for this user and begin streaming it."""
        if not subject:
            raise LoginError("No verified user on this request.")

        async with self._lock:
            await self._reap()

            # Restarting replaces the old session rather than stacking a second
            # browser: a user who reloads the page must not consume two slots.
            old = self._sessions.get(subject)
            if isinstance(old, _Boot):
                await old.abort()
            elif old:
                old.done = True
                await old.close()
            self._sessions.pop(subject, None)

            if len(self._sessions) >= MAX_SESSIONS:
                raise LoginError(
                    "Too many logins in progress right now. Try again in a minute — "
                    "this server keeps only a couple of browsers open at once."
                )
            # Reserve the slot while we boot, so two parallel starts can't both
            # pass the check above.
            boot = _Boot()
            if sessions.enabled():
                boot.ticket = sessions.open_login(subject)
            self._sessions[subject] = boot  # type: ignore[assignment]

        # No lock from here on: abort() waits for `over` while holding it.
        try:
            session = await self._launch(subject, boot)
            self._sessions[subject] = session
            return session
        except BaseException:
            if self._sessions.get(subject) is boot:
                await _clean_up(subject, boot.ticket)
                self._sessions.pop(subject, None)
            raise
        finally:
            boot.over.set()

    async def _launch(self, subject: str, boot: _Boot) -> LoginSession:
        from playwright.async_api import async_playwright

        profile = self.profile_dir(subject)
        profile.parent.mkdir(parents=True, exist_ok=True)
        lock = sessions.locked(_profile_lock(profile), 20)
        try:
            await asyncio.to_thread(lock.__enter__)
        except TimeoutError:
            raise LoginError("Your Skool login is in use right now. Try again in a minute.") from None
        boot.lock = lock

        pw = await async_playwright().start()
        try:
            ctx = boot.context = await _open_profile(pw, profile)
            if boot.aborted:
                raise LoginError("Login stopped.")
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()

            # A persisted profile may still be logged in — then there is nothing
            # to stream and we can hand back the cookie immediately.
            await page.goto(SKOOL_HOME_URL, wait_until="domcontentloaded")
            kept = _cookies_to_session(await ctx.cookies())
            if kept.is_valid and await _ended_by_skool(kept):
                # The cookie looks fine but is dead. Only this one goes: what else
                # is in the profile helps the new login past the WAF.
                await ctx.clear_cookies(name="auth_token")
                kept = _cookies_to_session(await ctx.cookies())
            if not kept.is_valid:
                await page.goto(SKOOL_LOGIN_URL, wait_until="domcontentloaded")

            cdp = await ctx.new_cdp_session(page)
            session = LoginSession(
                subject=subject, playwright=pw, context=ctx, page=page, cdp=cdp,
                ticket=boot.ticket, lock=boot.lock,
            )

            def on_frame(event: dict) -> None:
                # Ack first: Chromium throttles the stream until we do, and an
                # un-acked frame stalls the whole screencast.
                sid = event.get("sessionId")
                if sid is not None:
                    asyncio.ensure_future(
                        _suppress(cdp.send("Page.screencastFrameAck", {"sessionId": sid}))
                    )
                # Drop frames instead of queueing them: a slow phone should see
                # the newest picture, not a backlog of stale ones.
                if session.frames.full():
                    with contextlib.suppress(asyncio.QueueEmpty):
                        session.frames.get_nowait()
                with contextlib.suppress(asyncio.QueueFull):
                    session.frames.put_nowait(event.get("data", ""))

            cdp.on("Page.screencastFrame", on_frame)
            await cdp.send(
                "Page.startScreencast",
                {"format": "jpeg", "quality": 60, "maxWidth": VIEWPORT["width"] * SCALE,
                 "maxHeight": VIEWPORT["height"] * SCALE, "everyNthFrame": 1},
            )
            if boot.aborted:
                raise LoginError("Login stopped.")
            return session
        except BaseException:
            for shut in (lambda: _close_browser(boot.context), pw.stop):
                with contextlib.suppress(Exception):
                    await shut()
            _release(boot)
            if "ERR_PROXY_CONNECTION_FAILED" in str(sys.exc_info()[1]):
                raise LoginError(NO_SAFE_WAY_OUT) from None
            raise

    def get(self, subject: str) -> LoginSession | None:
        s = self._sessions.get(subject)
        return s if s and not s.done else None

    async def input(self, subject: str, msg: dict) -> None:
        """Forward one user gesture into the browser."""
        s = self.get(subject)
        if s is None:
            raise LoginError("No login in progress.")
        kind = msg.get("type")

        if kind in ("mousePressed", "mouseReleased", "mouseMoved"):
            await s.cdp.send("Input.dispatchMouseEvent", {
                "type": kind,
                "x": float(msg.get("x", 0)), "y": float(msg.get("y", 0)),
                "button": msg.get("button", "left"),
                "clickCount": 1 if kind == "mousePressed" else 0,
            })
        elif kind == "insertText":
            # What a touchscreen keyboard produces. It reports finished text via
            # `input` events, not per-key codes, so there is no keyCode to
            # forward — and autocorrect or an IME can deliver several characters
            # at once. insertText takes them verbatim.
            await s.cdp.send("Input.insertText", {"text": str(msg.get("text", ""))})
        elif kind in ("keyDown", "keyUp", "char"):
            # `text` is what actually types a character; `key`/`code` drive
            # Enter, Tab and friends. Passing both covers either case.
            await s.cdp.send("Input.dispatchKeyEvent", {
                "type": kind,
                # Without the carriage return Enter never sends a form.
                "text": "\r" if kind == "keyDown" and msg.get("key") == "Enter" else msg.get("text", ""),
                "key": msg.get("key", ""),
                "code": msg.get("code", ""),
                "windowsVirtualKeyCode": int(msg.get("keyCode", 0) or 0),
                "modifiers": int(msg.get("modifiers", 0) or 0) & 15,  # Shift+Tab goes back
            })
        elif kind == "scroll":
            await s.cdp.send("Input.dispatchMouseEvent", {
                "type": "mouseWheel",
                "x": float(msg.get("x", 0)), "y": float(msg.get("y", 0)),
                "deltaX": float(msg.get("deltaX", 0)),
                "deltaY": float(msg.get("deltaY", 0)),
            })
        else:
            raise LoginError(f"Unknown input type: {kind!r}")
        s.touched = time.monotonic()

    async def check_login(self, subject: str) -> str | None:
        """Return the finished cookie header, or None while still logging in.

        Mirrors auth.py's completion test: the cookie is there *and* we have
        left the login page. Then a revisit lets the WAF challenge write a
        fresh aws-waf-token, without which the paginated endpoints 403.
        """
        s = self.get(subject)
        if s is None:
            return None
        cookies = await s.context.cookies()
        names = {c["name"] for c in cookies}
        if "auth_token" not in names or "/login" in s.page.url:
            return None

        await s.page.goto(SKOOL_HOME_URL, wait_until="domcontentloaded")
        await s.page.wait_for_timeout(2500)  # let the WAF JS run
        session = _cookies_to_session(await s.page.context.cookies())
        return session.cookie_header if session.is_valid else None

    async def whoami(self, subject: str) -> dict:
        """Who just logged in, read out of Skool's own page state.

        Plan §2a wants the connected Skool account checked against the catknows
        account, so nobody parks a foreign session in their own tenant. Skool's
        auth_token carries only an opaque user_id — no email — so the identity
        has to come from the logged-in page while the browser is still open.

        Returns whatever it can find; callers must treat every field as
        optional. Skool's Next.js payload is not an API contract, and a layout
        change must degrade the check, never break the login.
        """
        s = self.get(subject)
        if s is None:
            return {}
        with contextlib.suppress(Exception):
            found = await s.page.evaluate(
                """() => {
                    const walk = (o, d) => {
                      if (!o || d > 6) return null;
                      if (typeof o === 'object') {
                        if (o.email && (o.name || o.id)) return o;
                        for (const k of Object.keys(o)) {
                          const hit = walk(o[k], d + 1);
                          if (hit) return hit;
                        }
                      }
                      return null;
                    };
                    const d = window.__NEXT_DATA__;
                    const u = d ? walk(d.props, 0) : null;
                    return u ? {email: u.email, name: u.name || '', id: u.id || ''} : {};
                }"""
            )
            if isinstance(found, dict):
                return {k: v for k, v in found.items() if v}
        return {}

    async def finish(self, subject: str, only: LoginSession | None = None) -> None:
        """Tear down after a completed or abandoned login.

        ``only``: just this one. A tab closing late must not end the login the
        same user has started again since.
        """
        async with self._lock:
            s = self._sessions.get(subject)
            if only is not None and s is not only:
                return
            if isinstance(s, _Boot):
                await s.abort()  # its start() cleans up
            elif s:
                s.done = True
                await s.close()
                self._sessions.pop(subject, None)
                await _clean_up(subject, s.ticket)

    def cut_off(self, subject: str) -> bool:
        """Did the user disconnect, here or in another process, while this
        login is open?"""
        s = self._sessions.get(subject)
        return bool(s is not None and s.ticket and not sessions.login_open(subject, s.ticket))

    async def shutdown(self) -> None:
        for subject in list(self._sessions):
            await self.finish(subject)

    @property
    def active(self) -> int:
        return sum(1 for s in self._sessions.values() if s)


async def _ended_by_skool(session: Any) -> bool:
    """Has Skool ended the login this profile still holds? One read, as the tools send it.

    The pages still load with a dead cookie, only api2 says so (410). Taking such
    a login over stored it anew, however often the user connected (seen
    2026-12-29). Only that clear answer counts: on any other, or none in time,
    the login is taken over as before.
    """
    from .http import SkoolHTTP, SkoolHTTPError

    def ask() -> None:
        SkoolHTTP(session).get_api2("/self/groups?offset=0&limit=30&prefs=false&members=true")

    try:
        await asyncio.wait_for(asyncio.to_thread(ask), 15)
    except SkoolHTTPError as e:
        return e.reason == "signed_out"
    except Exception:
        return False
    return False


async def _suppress(awaitable: Any) -> None:
    with contextlib.suppress(Exception):
        await awaitable


manager = LoginManager()


NO_SAFE_WAY_OUT = ("The login window has no safe connection right now, so I closed it. "
                   "Try again in a minute. If it stays like this, write me.")


async def _open_profile(pw: Any, profile: Path) -> Any:
    """Chromium on this profile, told to remember nothing that is typed, and
    with no way to the network but the proxy to public addresses (safe_proxy.py).
    The one place where the hosted server starts a browser.

    The headless build has no password manager; a full Chromium does, and these
    settings switch it and form filling off there. The folder is private to the
    service user: whoever reads it is signed in as this person.
    """
    prefs_file = profile / "Default" / "Preferences"
    prefs_file.parent.mkdir(parents=True, exist_ok=True)
    profile.chmod(0o700)
    try:
        prefs = json.loads(prefs_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prefs = {}
    prefs["credentials_enable_service"] = False
    prefs["credentials_enable_autosignin"] = False
    prefs.setdefault("profile", {})["password_manager_enabled"] = False
    prefs.setdefault("autofill", {}).update(profile_enabled=False, credit_card_enabled=False)
    prefs_file.write_text(json.dumps(prefs), encoding="utf-8")
    try:
        proxy = await SafeProxy().start()
    except Exception as e:
        log.error("no safe way out for the login browser: %s", type(e).__name__)
        raise LoginError(NO_SAFE_WAY_OUT) from None
    try:
        ctx = await pw.chromium.launch_persistent_context(
            user_data_dir=str(profile),
            headless=True,  # Xvfb is there, but headless screencasts fine
            viewport=VIEWPORT,
            device_scale_factor=SCALE,
            args=["--disable-blink-features=AutomationControlled",
                  # device_scale_factor alone leaves the streamed picture at 1x
                  f"--force-device-scale-factor={SCALE}",
                  *proxy.args],
        )
    except BaseException:
        proxy.close()
        raise
    ctx.on("close", proxy.close)
    # Without Playwright's driver nobody steers the browser any more, and no
    # "close" comes. Not a public name: should it change, the proxy still ends
    # in _close_browser(), only the login window notices later.
    with contextlib.suppress(AttributeError):
        pw._impl_obj._connection._transport.on_error_future.add_done_callback(proxy.close)
    ctx.safe_proxy = proxy
    return ctx


async def _close_browser(ctx: Any) -> None:
    """The browser and its proxy, whatever becomes of the browser's own closing."""
    if ctx is None:
        return
    try:
        await ctx.close()
    finally:
        ctx.safe_proxy.close()


# -- taking it all back ---------------------------------------------------------


def _profile_lock(profile: Path) -> Path:
    return profile.with_name(profile.name + ".lock")


def _delete_folder(profile: Path) -> None:
    """The deleting itself. Whoever calls this holds the profile's lock."""
    if profile.is_symlink():
        raise OSError("the login profile is a link, not a folder")
    for left in range(5, 0, -1):
        try:
            shutil.rmtree(profile)  # unlinks links inside, never follows them
            break
        except FileNotFoundError:
            break
        except OSError:
            # A Chromium that is just closing can still drop a file in.
            if left == 1:
                raise
            time.sleep(0.2)
    if os.path.lexists(profile):
        raise OSError("the login profile is still there")


def forget_profile(subject: str) -> bool:
    """Delete this user's Chromium profile. True if there was one.

    The profile is signed in at Skool, so it goes with the session. Raises when
    it could not be deleted: nobody may be told "deleted" then. Never follows a
    link, and touches nothing but this one folder. Waits until no browser uses
    the folder any more, or it would be written again behind our back.
    """
    profile = manager.profile_dir(subject)
    if not os.path.lexists(profile):
        return False
    # A login in the dashboard may be using it: it notices that its ticket is
    # gone and closes. A refresh in the MCP server runs to its end and then
    # deletes the folder itself.
    with sessions.locked(_profile_lock(profile), WAIT_FOR_PROFILE):
        _delete_folder(profile)
    return True


def disconnect(subject: str) -> bool:
    """Everything we hold of this user's Skool login: the encrypted session and
    the browser profile. Every way to disconnect goes through here. True if
    there was anything. Raises when something is left."""
    # The session first: a refresh or a login running right now, in whatever
    # process, checks for it and stops, and can store nothing once it is gone.
    session = sessions.delete(subject)
    return forget_profile(subject) or session


# Refuse to act when the batch is implausibly large, like the account cleanup
# (deploy/keycloak/prune_unverified.py): a bug should stop here.
MAX_UNUSED = int(os.environ.get("CATKNOWS_UNUSED_MAX", "100"))


# A wrong clock makes everybody look unused. So nothing goes before the cleanup
# has run on for this many days, without a gap of more than a week and without
# a day going backwards. That is the time to notice a jump.
QUIET_DAYS = 14


def _runs_file() -> Path:
    """Two days, nobody's: since when the runs follow each other, and the last one."""
    return sessions.store_dir() / "cleanup-runs"


def _clock_is_steady(today: date) -> bool:
    """Notes this run, and says whether the days before it fit."""
    p = _runs_file()
    try:
        since, last = (date.fromisoformat(d) for d in p.read_text(encoding="utf-8").split())
        if not (since <= last <= today <= last + timedelta(days=7)):
            since = today
    except (OSError, ValueError, OverflowError):
        since = today
    tmp = p.with_suffix(".tmp")
    tmp.write_text(f"{since} {today}", encoding="utf-8")
    os.replace(tmp, p)
    return today - since >= timedelta(days=QUIET_DAYS)


def _due(used: date | None, today: date) -> bool:
    """More than 12 calendar months ago. The anniversary itself still counts as
    within them: only the day is noted, not the hour. No value is never due."""
    return used is not None and (used.year + 1, used.month, used.day) < (today.year, today.month, today.day)


def _file_newer(name: sessions.Stored, today: date) -> bool:
    """The session file is younger than 12 months, so the note cannot be right:
    the file is only written on a login or on a call by the person. For the
    same reason it keeps nobody who is really gone. A day in the future says
    nothing (the clock was ahead) and must not keep a login forever."""
    saved = sessions.saved_on(name)
    return saved is not None and saved <= today and not _due(saved, today)


# A profile without a session is left from a disconnect that was cut off. Nobody
# can use it any more, but it is signed in at Skool. A week is far more than any
# login or refresh takes.
LEFT_OVER_DAYS = 7


def _left_over_profiles() -> list[sessions.Stored]:
    """Profile folders without a session in which nothing was written for a week."""
    root = manager.profiles_root()
    names = [sessions.Stored(p.name) for p in sorted(root.glob("*"))
             if re.fullmatch(r"[0-9a-f]{32}", p.name)] if root.is_dir() else []
    return [n for n in names if sessions.stamp(n) is None and _untouched(manager.profile_dir(n))]


def _untouched(profile: Path) -> bool:
    """Chromium writes deep inside, so the folder's own date is not enough."""
    limit = time.time() - LEFT_OVER_DAYS * 86400
    try:
        return profile.lstat().st_mtime < limit and all(
            os.lstat(os.path.join(at, f)).st_mtime < limit
            for at, dirs, files in os.walk(profile) for f in dirs + files)
    except OSError:
        return False  # something is changing in there right now


def forget_unused(delete: bool = False) -> int:
    """Skool logins nobody has used for 12 months (PRIVACY.md §5): cookie and
    browser profile. Without ``delete`` it only counts and writes nothing.
    Refuses to delete while the last use is not noted (sessions.notes_last_use).
    Returns the exit code. Prints counts, never who.

    A session without a readable day (stored before the day was noted, broken
    file, a day in the future) starts its 12 months with the first deleting run.
    Profiles without a session go as well (_left_over_profiles).
    """
    today = sessions.today()
    names = sessions.stored()
    # A day in the future is as good as none: it would never come due.
    used = {n: d if (d := sessions.used_on(n)) and d <= today else None for n in names}
    old = [n for n in names if _due(used[n], today)]
    due = [n for n in old if not _file_newer(n, today)]
    undated = [n for n in names if used[n] is None]
    left_over = _left_over_profiles()
    recent = sum(1 for d in used.values() if d and d >= today - timedelta(days=30))
    print(f"sessions={len(names)} used_last_30d={recent} no_date={len(undated)} "
          f"unused_12_months={len(due)} but_file_newer={len(old) - len(due)} "
          f"profiles_left_over={len(left_over)}")
    if len(old) > len(due):
        print("but_file_newer: the last use is over 12 months ago, but the session was written since. "
              "Kept. The server may have stopped noting the last use, look at its journal", file=sys.stderr)
    if not delete:
        print("dry run, nothing deleted")
    if not sessions.notes_last_use():
        # Whoever is active right now would look unused.
        print(("refusing: " if delete else "") + "CATKNOWS_NOTE_LAST_USE is not 1, so the last use is "
              "not noted and nothing may be deleted by it", file=sys.stderr)
        return 2 if delete else 0
    if not delete:
        return 0
    steady = bool(names) and _clock_is_steady(today)
    if len(left_over) > len(names):
        print("refusing: more profiles without a session than sessions. "
              "Is CATKNOWS_SESSION_DIR the right folder?", file=sys.stderr)
        return 2
    if (most := max(len(due), len(left_over))) > MAX_UNUSED:
        print(f"refusing: {most} is above CATKNOWS_UNUSED_MAX={MAX_UNUSED}", file=sys.stderr)
        return 2
    if due and not recent:
        # A clock that jumped, or a server that stopped noting the last use.
        print("refusing: no session was used in the last 30 days, so the dates cannot be right",
              file=sys.stderr)
        return 2
    if due and not steady:
        print(f"refusing: this cleanup has not yet run {QUIET_DAYS} days in a row, or the clock moved. "
              "Check the clock; it goes on by itself", file=sys.stderr)
        return 2

    n = dict.fromkeys(("deleted", "dated", "skipped", "failed", "profiles"), 0)
    for name in due + undated + left_over:
        try:
            with sessions.locked(sessions._path(name).with_suffix(".lock"), 10):
                n[_forget_left_over(name) if name in left_over
                  else _forget_if_unused(name, today, steady)] += 1
        except TimeoutError:
            n["skipped"] += 1  # a browser is on that profile: next night
        except OSError as e:
            n["failed"] += 1
            print(f"one login could not be handled: {type(e).__name__}", file=sys.stderr)
    print(" ".join(f"{k}={v}" for k, v in n.items()))
    return 1 if n["failed"] else 0


def _forget_if_unused(name: sessions.Stored, today: date, steady: bool) -> str:
    """One login, under its session's lock. Looks again first: the person may
    have come back since the list was made."""
    used = sessions.used_on(name)
    if sessions.login_running(name) or sessions.stamp(name) is None:
        return "skipped"
    if used is not None and used > today and not steady:
        return "skipped"  # which of the two days is wrong shows in two weeks
    if used is None or used > today:
        sessions._mark_used(name)
        return "dated"
    if not steady or not _due(used, today) or _file_newer(name, today):
        return "skipped"
    # Unlike disconnect() the profile first: if that fails, the session is still
    # listed and the next night tries again. No waiting here, so no deadlock
    # with a login that holds the profile and wants the session.
    profile = manager.profile_dir(name)
    if os.path.lexists(profile):
        with sessions.locked(_profile_lock(profile), 0):
            _delete_folder(profile)
    sessions.remove_files(name)
    return "deleted"


def _forget_left_over(name: sessions.Stored) -> str:
    """One profile without a session, under the session's lock. Looks again first."""
    profile = manager.profile_dir(name)
    if sessions.login_running(name) or sessions.stamp(name) is not None:
        return "skipped"
    with sessions.locked(_profile_lock(profile), 0):
        if not _untouched(profile):
            return "skipped"
        _delete_folder(profile)
    sessions.remove_files(name)
    return "profiles"


def _release(holder: Any) -> None:
    lock, holder.lock = holder.lock, None
    if lock is not None:
        with contextlib.suppress(Exception):
            lock.__exit__(None, None, None)


async def _clean_up(subject: str, ticket: str) -> None:
    """After a login. Cancelled, timed out or failed: the profile goes too.
    Whoever is connected keeps it: their session needs it for the refresh."""
    try:
        if ticket:
            sessions.close_login(subject, ticket)
        if sessions.enabled() and sessions.load(subject) is not None:
            return
        await asyncio.to_thread(forget_profile, subject)
    except Exception as e:
        log.warning("profile of an unfinished login could not be deleted: %s", type(e).__name__)


async def refresh_cookie(subject: str) -> str | None:
    """Headless re-visit of this user's persisted Chromium profile, so Skool's
    WAF JS writes a fresh ``aws-waf-token`` into the jar.

    The stored session's WAF token ages while the year-long login stays valid,
    and a stale token degrades exactly the paginated/filtered endpoints first
    (measured 2026-08-15: members.json turns into 202-challenges/403s). The
    profile that the streamed login left behind is still logged in, so a
    silent revisit is all it takes — no streaming, no user input.

    Returns the fresh cookie header, or None when this user has no usable
    profile: sessions stored via ``catknows-session store`` never had a
    browser here, and a profile whose Skool login expired can't heal itself.
    """
    profile = manager.profile_dir(subject)
    if not profile.is_dir():
        return None  # no browser profile on this box — nothing to refresh from
    try:
        # Held until the browser is closed. Busy means: being deleted.
        with sessions.locked(_profile_lock(profile), 0):
            if not profile.is_dir() or not any(profile.iterdir()):
                return None
            if sessions.load(subject) is None:
                return None  # disconnected: never open that login again
            try:
                fresh = await _refresh(profile)
                return fresh if sessions.load(subject) is not None else None
            finally:
                # Disconnected while this browser was open: whoever asked may
                # have given up waiting for the folder, so it goes here.
                if sessions.stamp(subject) is None:
                    await asyncio.to_thread(_delete_folder, profile)
    except TimeoutError:
        return None


async def _refresh(profile: Path) -> str | None:
    from playwright.async_api import async_playwright

    pw = await async_playwright().start()
    try:
        ctx = await _open_profile(pw, profile)
        try:
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await page.goto(SKOOL_HOME_URL, wait_until="domcontentloaded")
            await page.wait_for_timeout(2500)  # let the WAF JS run
            session = _cookies_to_session(await ctx.cookies())
            return session.cookie_header if session.is_valid else None
        finally:
            await _close_browser(ctx)
    finally:
        with contextlib.suppress(Exception):
            await pw.stop()


def _self_check() -> None:
    """python -m catknows.remote_login — the parts that don't need a browser."""
    import hashlib

    m = LoginManager()

    # Profiles are per-subject, hashed, and cannot escape the base directory.
    os.environ["CATKNOWS_PROFILE_DIR"] = "/tmp/ck-test"
    a, b = m.profile_dir("alice"), m.profile_dir("bob")
    assert a != b, "each subject needs its own profile"
    assert "alice" not in str(a), "the subject must not appear in the path"
    assert a.name == hashlib.sha256(b"alice").hexdigest()[:32]
    assert m.profile_dir("../../etc").parent == Path("/tmp/ck-test"), "no traversal"

    async def checks() -> None:
        # An empty subject is refused before anything is launched.
        try:
            await m.start("")
            raise AssertionError("empty subject must be refused")
        except LoginError as e:
            assert "No verified user" in str(e)

        # Input and completion checks on an unknown subject don't explode.
        assert m.get("nobody") is None
        assert await m.check_login("nobody") is None

        # A refresh without a browser profile answers None fast — before any
        # Playwright import. Manual-cookie users must not cost a Chromium.
        assert await refresh_cookie("nobody-has-this-profile") is None
        try:
            await m.input("nobody", {"type": "mousePressed"})
            raise AssertionError("input without a session must be refused")
        except LoginError as e:
            assert "No login in progress" in str(e)

        # The admission gate: a full manager refuses rather than over-committing
        # RAM on a box with no swap. Slots are the reserved-but-still-booting
        # kind (None), which is what a burst of parallel starts actually looks
        # like — and what _reap must not quietly free.
        m._sessions = {f"u{i}": None for i in range(MAX_SESSIONS)}  # type: ignore
        try:
            await m.start("one-too-many")
            raise AssertionError("must refuse past MAX_SESSIONS")
        except LoginError as e:
            assert "Too many logins" in str(e), e
        assert "one-too-many" not in m._sessions, "a refused start must not hold a slot"
        assert len(m._sessions) == MAX_SESSIONS, "reaping must not free a booting slot"

        # An expired real session IS reaped, so the cap can't wedge shut.
        stale = LoginSession(
            subject="stale", playwright=None, context=None, page=None, cdp=None,
            started=time.monotonic() - SESSION_TTL - 1,
        )
        m._sessions = {"stale": stale}
        await m._reap()
        assert not m._sessions, "a session past its TTL must be dropped"

        # Frame queue drops the oldest rather than growing without bound.
        q: asyncio.Queue = asyncio.Queue(maxsize=2)
        for x in ("a", "b"):
            q.put_nowait(x)
        assert q.full()
        q.get_nowait(); q.put_nowait("c")
        assert q.qsize() == 2

    asyncio.run(checks())
    print(f"remote_login self-check OK (max {MAX_SESSIONS} sessions, TTL {SESSION_TTL}s)")


if __name__ == "__main__":
    _self_check()
