"""Disconnecting Skool must delete the login browser's profile too.

Found 2026-12-30: every streamed login leaves a Chromium profile that is still
signed in at Skool. Disconnect deleted only the encrypted session file, and a
login nobody finished left its profile as well.

What must hold:
* disconnect (dashboard and the forget_skool_session tool) deletes exactly this
  person's profile, never follows a link, and never says "deleted" when it did
  not work;
* a login that is cancelled, times out or fails leaves no profile, unless this
  person was already connected: then connection and profile stay;
* a refresh running in the other process brings neither profile nor session back;
* a finished login keeps its profile, or refresh_cookie could not work;
* what is typed into the login browser is stored nowhere in the profile.

Made-up Skool, real Chromium (login_test_site.py). Run: python test_disconnect_profile.py
It takes about 130 s on an idle machine: a limit of 120 s kills a green run.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from login_test_site import (MAIL, ROOT, SECRET, Skool, browsers, env_for, made_up_skool,
                             point_at, run_all, site, visitor)

from catknows import remote_login, sessions

COOKIE = "auth_token=a.b.c; aws-waf-token=w"


@contextlib.contextmanager
def store():
    """Empty session and profile folders for this process."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        old = {k: os.environ.get(k) for k in env_for(d)}
        os.environ.update(env_for(d))
        try:
            yield Path(d)
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def profile(sub: str) -> Path:
    p = remote_login.manager.profile_dir(sub)
    (p / "Default").mkdir(parents=True)
    (p / "Default" / "Cookies").write_text("signed in")
    return p


# -- the deletion itself ---------------------------------------------------------

def test_deletes_this_profile_and_no_other():
    with store() as d:
        mine, other = profile("me"), profile("other")
        (mine / "SingletonLock").symlink_to("host-123")  # Chromium leaves dangling links
        assert remote_login.forget_profile("me") is True
        assert not mine.exists() and other.exists()
        assert [p.name for p in (d / "profiles").iterdir()] == [other.name], "nothing of me stays behind"
        assert remote_login.forget_profile("me") is False, "a missing profile is not an error"
        assert remote_login.forget_profile("../../etc") is False


def test_no_profile_folder_at_all():
    with store() as d:
        assert remote_login.forget_profile("me") is False
        assert not (d / "profiles").exists(), "deleting must not create anything"


def test_never_follows_a_link():
    with store() as d:
        away = d / "somewhere-else"
        away.mkdir()
        (away / "keep").write_text("x")
        mine = profile("me")
        (mine / "Default" / "link").symlink_to(away)
        assert remote_login.forget_profile("me") is True
        assert (away / "keep").exists(), "a link inside the profile was followed"
        mine.symlink_to(away)
        try:
            remote_login.forget_profile("me")
            raise SystemExit("a link in place of the profile must be refused")
        except OSError:
            pass
        assert (away / "keep").exists()


def test_a_failed_deletion_is_not_swallowed():
    from catknows import dashboard, mcp_server

    with store() as d:
        sessions.save("me", COOKIE)
        p = profile("me")
        (p / "Default").chmod(0o500)  # its files cannot be removed
        try:
            try:
                remote_login.forget_profile("me")
                raise SystemExit("a failed deletion must raise")
            except OSError:
                pass

            class Req:
                headers = {}
                cookies = {dashboard.COOKIE: dashboard._new_session("me", "a@b.c")}

            r = asyncio.run(dashboard.delete_session(Req()))
            body = json.loads(r.body)
            assert r.status_code == 500 and body["deleted"] is False and body["error"], body
            assert str(d) not in json.dumps(body), "no server path in the answer"

            real, mcp_server._subject = mcp_server._subject, lambda: "me"
            try:
                said = _forget_tool()()
            finally:
                mcp_server._subject = real
            assert "deleted" != said["status"] and "not" in said["status"], said
        finally:
            (p / "Default").chmod(0o700)
        assert sessions.load("me") is None, "the session itself must be gone all the same"


def _forget_tool():
    """The tool exists only on the hosted server, so read it with sessions on."""
    from catknows import mcp_server

    if hasattr(mcp_server, "forget_skool_session"):
        return mcp_server.forget_skool_session
    import importlib

    return importlib.reload(mcp_server).forget_skool_session


def test_both_ways_to_disconnect_delete_session_and_profile():
    from catknows import dashboard, mcp_server

    with store():
        sessions.save("me", COOKIE)
        p = profile("me")

        class Req:
            headers = {}
            cookies = {dashboard.COOKIE: dashboard._new_session("me", "a@b.c")}

        r = asyncio.run(dashboard.delete_session(Req()))
        assert json.loads(r.body) == {"deleted": True} and not p.exists() and sessions.load("me") is None

        tool = _forget_tool()
        real, mcp_server._subject = mcp_server._subject, lambda: "me"
        try:
            sessions.save("me", COOKIE)
            p = profile("me")
            assert tool() == {"status": "deleted"} and not p.exists() and sessions.load("me") is None
            p = profile("me")
            r = asyncio.run(dashboard.delete_session(Req()))
            assert json.loads(r.body) == {"deleted": True} and not p.exists(), "button, without a session file"
            profile("me")
            assert tool() == {"status": "deleted"}, "a profile alone was deleted too"
            assert tool() == {"status": "nothing stored"}
        finally:
            mcp_server._subject = real


def test_command_line_deletes_session_and_profile():
    with store():
        def cli():
            return subprocess.run([sys.executable, "-m", "catknows.sessions", "delete", "me"],
                                  env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True)
        sessions.save("me", COOKIE)
        p = profile("me")
        r = cli()
        assert r.stdout.strip() == "deleted" and not p.exists() and sessions.load("me") is None, r
        p = profile("me")  # an old profile whose session file is long gone
        assert cli().stdout.strip() == "deleted" and not p.exists()
        assert "nothing stored" in cli().stdout
        p = profile("me")
        (p / "Default").chmod(0o500)
        r = cli()
        (p / "Default").chmod(0o700)
        assert r.returncode == 1 and "deleted" != r.stdout.strip(), r


def test_a_late_refresh_cannot_store_after_disconnect():
    with store():
        sessions.save("me", COOKIE)
        remote_login.disconnect("me")
        assert sessions.renew("me", COOKIE, "auth_token=fresh") is None and sessions.load("me") is None
        sessions.save("me", "auth_token=other-account")  # connected again meanwhile
        assert sessions.renew("me", COOKIE, "auth_token=fresh") == "auth_token=other-account"
        assert sessions.load("me") == "auth_token=other-account"


# -- the MCP server is another process: it keeps clients in memory -----------------

ELSEWHERE = "import sys; from catknows import sessions, remote_login; "


def _elsewhere(code, *args, **kw):
    """Run a line in a second process on the same folders, as the dashboard would."""
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    return subprocess.Popen([sys.executable, "-c", ELSEWHERE + code, *args], env=env, **kw)


@contextlib.contextmanager
def mcp_as(sub, refresh=None):
    from catknows import mcp_server as m

    m._clients.clear(), m._client_built.clear(), m._skool_ids.clear()
    old = m._subject, m._refresh_session_cookie
    m._subject = lambda: sub
    if refresh:
        m._refresh_session_cookie = refresh
    try:
        yield m
    finally:
        m._subject, m._refresh_session_cookie = old


def _refused(m):
    try:
        m._get_client(free_request=False)
    except Exception as e:
        return "No Skool session stored" in str(e)
    return False


def test_disconnect_elsewhere_stops_the_running_mcp_server():
    with store(), mcp_as("me") as m:
        sessions.save("me", COOKIE)
        first = m._get_client(free_request=False)
        assert m._get_client(free_request=False) is first, "unchanged session: keep the client"
        assert _elsewhere("remote_login.disconnect('me')").wait(60) == 0
        assert _refused(m), "the server went on with the cookie from memory"
        for d in (m._clients, m._client_built, m._skool_ids):
            assert "me" not in d


def test_reconnect_elsewhere_reaches_the_running_mcp_server():
    with store(), mcp_as("me") as m:
        sessions.save("me", COOKIE)
        first = m._get_client(free_request=False)
        # Same length, at once: neither size nor a coarse clock may hide it.
        assert _elsewhere("sessions.save('me', 'auth_token=x.y.z; aws-waf-token=w')").wait(60) == 0
        second = m._get_client(free_request=False)
        assert second is not first and "x.y.z" in str(vars(second.http.session)), "still the old Skool account"


def test_every_save_changes_the_stamp():
    with store():
        seen = set()
        for _ in range(200):
            sessions.save("me", COOKIE)
            seen.add(sessions.stamp("me"))
        assert len(seen) == 200, f"{200 - len(seen)} saves look like the one before"
        assert sessions.stamp("nobody") is None


def test_unchanged_session_is_not_decrypted_on_every_call():
    with store(), mcp_as("me") as m:
        sessions.save("me", COOKIE)
        m._get_client(free_request=False)
        real, sessions.load = sessions.load, lambda s: 1 / 0
        try:
            m._get_client(free_request=False)
        finally:
            sessions.load = real


def test_disconnect_during_the_refresh_stores_nothing():
    def refresh(sub):
        assert _elsewhere("remote_login.disconnect('me')").wait(60) == 0
        return "auth_token=fresh.b.c"

    with store(), mcp_as("me", refresh) as m:
        sessions.save("me", COOKIE)
        assert _refused(m), "answered with a login the user has just deleted"
        assert sessions.stamp("me") is None, "the refreshed cookie was stored again"


def test_other_login_during_the_refresh_wins():
    def refresh(sub):
        assert _elsewhere("sessions.save('me', 'auth_token=x.y.z')").wait(60) == 0
        return "auth_token=fresh.b.c"

    with store(), mcp_as("me", refresh) as m:
        sessions.save("me", COOKIE)
        assert "x.y.z" in str(vars(m._get_client(free_request=False).http.session))
        assert sessions.load("me") == "auth_token=x.y.z"


def test_check_and_save_wait_for_a_running_deletion():
    """The other process holds the lock, deletes late: the save must not slip in."""
    with store():
        sessions.save("me", COOKIE)
        p = _elsewhere("import time\np = sessions._path('me')\nwith sessions.locked(p.with_suffix('.lock'), 1):\n"
                       "    print('held', flush=True); time.sleep(1); p.unlink()", stdout=subprocess.PIPE)
        assert p.stdout.readline() == b"held\n"
        assert sessions.renew("me", COOKIE, "auth_token=fresh") is None
        assert p.wait(10) == 0 and sessions.load("me") is None


# -- logins, with a real browser ----------------------------------------------------

OPEN = """() => new Promise(done => { window.msgs = []; window.closed_ = false;
  window.ws = new WebSocket('ws://' + location.host + '/connect/ws');
  ws.onclose = () => { closed_ = true; done('closed'); };
  ws.onmessage = e => { const m = JSON.parse(e.data); msgs.push(m); if (m.type !== 'frame') done(m.type); }; })"""


def _connect(s, page, wait=True):
    """A finished login, spoken straight over the socket."""
    page.goto(s.url + "/connect")
    assert page.evaluate(OPEN) == "ready"
    send = lambda m: page.evaluate("m => ws.send(JSON.stringify(m))", m)  # noqa: E731
    page.wait_for_function("msgs.some(m => m.type === 'frame')", timeout=15000)
    for text, y in ((MAIL, 125), (SECRET, 225)):
        send({"type": "mousePressed", "x": 60, "y": y})
        send({"type": "mouseReleased", "x": 60, "y": y})
        send({"type": "insertText", "text": text})
        page.wait_for_timeout(200)
    send({"type": "keyDown", "key": "Enter", "code": "Enter", "keyCode": 13, "text": "\r"})
    if wait:
        page.wait_for_function("msgs.some(m => m.type === 'done')", timeout=20000)


def test_unfinished_logins_leave_no_profile():
    with site() as s, visitor(s) as page:
        page.goto(s.url + "/connect")
        assert page.evaluate(OPEN) == "ready"
        assert s.profiles() == 1 and s.browsers() == 1
        page.evaluate("ws.send(JSON.stringify({type:'bye'}))")  # cancelled
        s.wait_browsers(0, 2)
        s.wait_profiles(0)
        assert page.evaluate(OPEN) == "ready"
        page.goto("about:blank")  # tab closed
        s.wait_browsers(0, 2)
        s.wait_profiles(0)


def test_cancelled_while_the_browser_still_starts():
    with site() as s, visitor(s) as page:
        page.goto(s.url + "/connect")
        Skool.slow = 8
        page.evaluate("() => { window.ws = new WebSocket('ws://' + location.host + '/connect/ws'); }")
        s.wait_browsers(1, 10)
        page.wait_for_timeout(500)
        page.evaluate("ws.close()")
        s.wait_browsers(0, 2.5)
        s.wait_profiles(0)


def test_timed_out_login_ends_by_itself():
    with site(CATKNOWS_LOGIN_TTL="2") as s, visitor(s) as page:
        page.goto(s.url + "/connect")
        assert page.evaluate(OPEN) == "ready"
        s.wait_browsers(0, 6)
        s.wait_profiles(0)
        assert page.evaluate("msgs.at(-1).type") == "error", "say why the picture stops"


def test_a_slot_cannot_be_held_forever():
    """Two slots only: clicking on must not keep one longer than the hard limit."""
    with site(CATKNOWS_LOGIN_TTL="2", CATKNOWS_LOGIN_MAX_AGE="5") as s, visitor(s) as page:
        page.goto(s.url + "/connect")
        assert page.evaluate(OPEN) == "ready"
        t = time.monotonic()
        while s.browsers() and time.monotonic() - t < 12:
            page.evaluate("closed_ || ws.send(JSON.stringify({type:'mouseMoved', x:1, y:1}))")
            time.sleep(0.4)
        took = time.monotonic() - t
        assert 3.5 < took < 8, f"ended after {took:.1f} s: 2 s idle must not end it, 5 s in all must"
        s.wait_profiles(0)
        assert page.evaluate("msgs.at(-1).type") == "error"


def test_only_a_valid_gesture_counts_as_activity():
    class Cdp:
        async def send(self, *a):
            pass

    async def go():
        m = remote_login.LoginManager()
        s = remote_login.LoginSession("me", None, None, None, Cdp())
        m._sessions["me"] = s
        s.started -= 100
        began, idle = s.started, s.idle
        with contextlib.suppress(remote_login.LoginError):
            await m.input("me", {"type": "nonsense"})
        assert s.idle >= idle, "an unknown message counted as activity"
        await m.input("me", {"type": "mouseMoved", "x": 1, "y": 1})
        assert s.idle < 1 and s.started == began, "the start time moves, so the hard limit never comes"
        s.started -= remote_login.MAX_AGE
        await m._reap()
        assert not m._sessions, "past the hard limit the slot is free, active or not"
    with store():
        asyncio.run(go())


def test_disconnect_elsewhere_ends_an_open_login():
    for way in ("remote_login.disconnect('u1')", "sessions._cli(['delete', 'u1'])"):
        with site() as s, visitor(s) as page:
            _connect(s, page)  # connected already, and logging in once more
            s.wait_browsers(0, 5)
            Skool.slow = 4  # the old profile is signed in: stay on the way there
            page.evaluate("o => { eval('(' + o + ')')(); }", OPEN)
            s.wait_browsers(1, 10)
            time.sleep(0.5)
            p = subprocess.Popen([sys.executable, "-c", ELSEWHERE + "r = " + way + "; print(r)"],
                                 env={**os.environ, **s.env, "PYTHONPATH": str(ROOT)}, stdout=subprocess.PIPE)
            said = p.communicate(timeout=60)[0].decode()
            now = s.browsers(), s.profiles(), len(list((s.tmp / "sessions").iterdir()))
            assert "True" in said or "deleted" in said, said
            assert now == (0, 0, 0), f"said deleted with browsers, profiles, files = {now}"
            page.wait_for_function("closed_", timeout=5000)
            assert "disconnected" in page.evaluate("msgs.at(-1).message")
            time.sleep(2)
            assert (s.profiles(), len(list((s.tmp / "sessions").iterdir()))) == (0, 0), "it came back"


def test_disconnect_elsewhere_while_the_login_is_being_saved():
    """After the password Skool's page settles for 2.5 s before the save."""
    for wait in (0.5, 1.5, 2.6, 3.0):
        with site() as s, visitor(s) as page:
            _connect(s, page, wait=False)
            time.sleep(wait)
            env = {**os.environ, **s.env, "PYTHONPATH": str(ROOT)}
            subprocess.run([sys.executable, "-c", ELSEWHERE + "remote_login.disconnect('u1')"], env=env, check=True, timeout=60)
            time.sleep(3.5)
            assert (s.browsers(), s.profiles(), list((s.tmp / "sessions").iterdir())) == (0, 0, []), \
                f"{wait} s after the password: {s.browsers()} browsers, {s.profiles()} profiles, " \
                f"{[p.suffix for p in (s.tmp / 'sessions').iterdir()]}"


def test_login_ticket_is_void_after_disconnect():
    with store() as d:
        t = sessions.open_login("me")
        assert sessions.login_open("me", t)
        assert all("me" not in p.name for p in (d / "sessions").iterdir()), "no readable user id"
        assert _elsewhere("remote_login.disconnect('me')").wait(60) == 0
        assert not sessions.login_open("me", t)
        assert sessions.save_login("me", t, COOKIE, "Ada") is False
        assert not list((d / "sessions").iterdir()), "session, name or mark left behind"
        old, new = sessions.open_login("me"), sessions.open_login("me")
        assert sessions.save_login("me", old, COOKIE) is False, "a replaced login must not save"
        assert sessions.save_login("me", new, COOKIE, "Ada") is True
        assert sessions.load("me") == COOKIE and sessions.label("me") == "Ada"
        assert not list((d / "sessions").glob("*.login"))


def test_never_deleted_while_the_folder_is_in_use():
    with store():
        p = profile("me")
        q = _elsewhere("import time\nwith sessions.locked(remote_login._profile_lock("
                       "remote_login.manager.profile_dir('me')), 1):\n    print('held', flush=True); time.sleep(3)",
                       stdout=subprocess.PIPE)
        assert q.stdout.readline() == b"held\n"
        old, remote_login.WAIT_FOR_PROFILE = remote_login.WAIT_FOR_PROFILE, 0.3
        try:
            with mcp_as("me"):
                assert _forget_tool()()["status"] == "not fully deleted"
        finally:
            remote_login.WAIT_FOR_PROFILE = old
        assert p.exists() and q.wait(10) == 0


def test_failed_start_leaves_no_profile():
    with store() as d, made_up_skool():
        point_at("http://127.0.0.1:1")  # nobody there

        async def go():
            with contextlib.suppress(Exception):
                await remote_login.LoginManager().start("me")
                raise SystemExit("should have failed")
        asyncio.run(go())
        assert not remote_login.manager.profile_dir("me").exists() and browsers(d / "profiles") == 0


def test_connected_stays_connected_when_a_new_login_is_cancelled():
    with site() as s, visitor(s) as page:
        _connect(s, page)
        s.wait_browsers(0, 5)
        assert s.profiles() == 1, "a finished login keeps its profile for the refresh"
        for p in (s.tmp / "profiles").glob("*/Default/Cookies*"):
            p.touch()
        jar = next((s.tmp / "sessions").glob("*.session")).read_bytes()
        Skool.slow = 3  # the old profile is signed in, so cancel before it gets home
        page.evaluate("() => { window.ws = new WebSocket('ws://' + location.host + '/connect/ws'); }")
        s.wait_browsers(1, 10)
        page.evaluate("ws.close()")
        s.wait_browsers(0, 2.5)
        page.wait_for_timeout(500)
        assert s.profiles() == 1 and next((s.tmp / "sessions").glob("*.session")).read_bytes() == jar
        Skool.slow = 0

        # The refresh still works from that profile ...
        out = _refresh(s)
        assert out.communicate(timeout=40)[0].strip() == b"fresh", "refresh_cookie needs the profile"
        # ... and disconnect takes both.
        assert page.evaluate("fetch('/session/delete',{method:'POST'}).then(r=>r.json())") == {"deleted": True}
        assert s.profiles() == 0 and not list((s.tmp / "sessions").glob("*.session"))
        assert _refresh(s).communicate(timeout=40)[0].strip() == b"none"
        assert s.profiles() == 0, "a refresh after the disconnect made a new profile"


REFRESH = """
import asyncio, sys
sys.path.insert(0, sys.argv[2])
from login_test_site import point_at
from catknows import remote_login, sessions
point_at(sys.argv[1])
old = sessions.load("u1")
fresh = asyncio.run(remote_login.refresh_cookie("u1")) if old else None
if fresh:
    sessions.renew("u1", old, fresh)
print("fresh" if fresh else "none")
"""


def _refresh(s):
    """The MCP server's side: another process with the same folders.

    A login lets go of the profile only after its browser is gone (Playwright
    has to stop first; 0.7 to 1.2 s on a machine with 24 busy loops). A refresh
    in that moment answers None and leaves the stored cookie as it is, which is
    right, but not what is asked here. So wait for the lock, not for a time.
    """
    t = time.monotonic()
    while list((s.tmp / "profiles").glob("*.lock")):
        assert time.monotonic() - t < 20, "the login never let go of the profile"
        time.sleep(0.02)
    return subprocess.Popen([sys.executable, "-c", REFRESH, s.skool, str(ROOT)],
                            env={**os.environ, **s.env, "PYTHONPATH": str(ROOT)}, stdout=subprocess.PIPE)


def test_refresh_in_the_other_process_brings_nothing_back():
    with site() as s, visitor(s) as page:
        for wait in (0.3, 1.5, 2.9, 3.4):  # starting, on the page, about to answer
            _connect(s, page)
            s.wait_browsers(0, 5)
            other = _refresh(s)
            s.wait_browsers(1, 15)
            time.sleep(wait)
            said = page.evaluate("fetch('/session/delete',{method:'POST'}).then(r=>r.json())")
            assert said == {"deleted": True}, said
            other.communicate(timeout=60)
            assert s.profiles() == 0, f"profile is back (deleted {wait} s into the refresh)"
            assert not list((s.tmp / "sessions").glob("*.session")), f"session is back ({wait} s)"
            assert s.browsers() == 0


# -- nothing typed is kept -------------------------------------------------------------

def test_refresh_deletes_the_profile_when_the_disconnect_gave_up_waiting():
    """A refresh may take longer than a disconnect waits. The disconnect says
    so honestly, and the refresh takes the folder with it when it ends."""
    with store():
        for ending in ("fresh", None):  # also when the refresh itself fails
            sessions.save("u1", "auth_token=old")
            folder = profile("u1")

            async def slow(_folder):
                with patch.object(remote_login, "WAIT_FOR_PROFILE", 0.1):
                    try:
                        await asyncio.to_thread(remote_login.disconnect, "u1")
                        raise AssertionError("must not report success while the folder is in use")
                    except TimeoutError:
                        pass
                assert folder.exists()
                if ending is None:
                    raise RuntimeError("browser died")
                return "auth_token=new"

            with patch.object(remote_login, "_refresh", slow):
                try:
                    assert asyncio.run(remote_login.refresh_cookie("u1")) is None
                except RuntimeError:
                    assert ending is None
            assert not folder.exists(), "the signed-in profile stayed behind"
            assert sessions.load("u1") is None


def test_typed_text_is_stored_nowhere():
    with site() as s, visitor(s) as page:
        _connect(s, page)
        s.wait_browsers(0, 5)
        assert Skool.got == [{"email": MAIL, "password": SECRET}], Skool.got
        files = [f for f in s.tmp.rglob("*") if f.is_file()]
        assert any("profiles" in f.parts for f in files), "no profile, nothing proven"
        for f in files:
            raw = f.read_bytes()
            for word in (SECRET, MAIL):
                assert word.encode() not in raw and word.encode("utf-16-le") not in raw, f"{word} in {f}"


def test_profile_switches_off_saving():
    """The headless build has no password manager; the full one would, so the
    settings are written before every start and survive Chromium's own writes."""
    from playwright.sync_api import sync_playwright

    with store(), made_up_skool() as skool:
        point_at(skool)
        assert (remote_login.manager.profile_dir("me")).exists() is False

        async def go():
            m = remote_login.LoginManager()
            s = await m.start("me")
            seen = json.loads((m.profile_dir("me") / "Default" / "Preferences").read_text())
            mode = m.profile_dir("me").stat().st_mode & 0o777
            await s.close()
            return m.profile_dir("me"), seen, mode

        path, prefs, mode = asyncio.run(go())
        assert mode == 0o700, f"other users of the machine can read the profile: {mode:o}"
        for dotted in ("credentials_enable_service", "profile.password_manager_enabled",
                       "autofill.profile_enabled", "autofill.credit_card_enabled"):
            node = prefs
            for part in dotted.split("."):
                node = node[part]
            assert node is False, dotted
        # The full Chromium accepts them: it signs in, submits, and saves nothing.
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(str(path), channel="chromium", headless=True)
            page = ctx.new_page()
            page.goto(skool + "/login")
            page.fill("[name=email]", MAIL)
            page.fill("[name=password]", SECRET)
            page.press("[name=password]", "Enter")
            page.wait_for_timeout(1500)
            ctx.close()
        prefs = json.loads((path / "Default" / "Preferences").read_text())
        assert prefs["credentials_enable_service"] is False, "Chromium did not keep the setting"
        for f in path.rglob("*"):
            if f.is_file():
                raw = f.read_bytes()
                assert SECRET.encode() not in raw and SECRET.encode("utf-16-le") not in raw, f"password in {f}"
        import sqlite3

        for db in path.glob("Default/Login Data*"):
            if not db.name.endswith("journal"):
                n = sqlite3.connect(db).execute("select count(*) from logins").fetchone()[0]
                assert n == 0, f"{n} saved passwords in {db.name}"


if __name__ == "__main__":
    # The tool is registered only with sessions on, so that has to be set early.
    with store():
        import catknows.mcp_server  # noqa: F401
    run_all(globals())
