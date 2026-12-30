"""Skool logins unused for 12 months go: session and browser profile (PRIVACY.md §5).

What must hold:
* never too early: the anniversary itself stays, no date or a broken one starts
  the 12 months today, a running login or refresh is left alone;
* a refresh by the server is no use by the person, a tool call or a login is;
* without --delete nothing is written, and nothing said names anyone;
* what could not be deleted is tried again the next night;
* all of it only with CATKNOWS_NOTE_LAST_USE=1. Without the switch no day is
  noted anywhere and the cleanup refuses to delete;
* a wrong clock or a server that stopped noting costs nobody their login: the
  session file must be 12 months old too, and the clock must have run on
  quietly for two weeks.

Made-up users; one test drives a real Chromium. Run: python test_unused_sessions.py
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from catknows import remote_login, sessions
from login_test_site import ROOT, env_for, run_all, site, visitor

COOKIE = "auth_token=a.b.c"
TODAY = date(2026, 12, 30)


@contextlib.contextmanager
def store(today=TODAY, switch="1"):
    """Empty folders and a fixed day. "daily" was here yesterday, so the dates look alive."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, \
            patch.dict(os.environ, {**env_for(d), "CATKNOWS_NOTE_LAST_USE": switch}), \
            patch.object(sessions, "today", lambda: today):
        user("daily", str(today - timedelta(days=1)))
        steady(today)
        yield Path(d)


def steady(today):
    """The cleanup has run every night for a month, last time yesterday."""
    remote_login._runs_file().write_text(f"{today - timedelta(days=30)} {today - timedelta(days=1)}")


def saved(sub, day):
    """The session file was last written on this day."""
    at = datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc).timestamp()
    os.utime(sessions._path(sub), (at, at))


def user(sub, used=None):
    sessions.save(sub, COOKIE)
    sessions.save_label(sub, "Ada Lovelace")
    saved(sub, date(2020, 1, 1))
    if used is not None:
        sessions._used_path(sub).write_text(used)
        with contextlib.suppress(ValueError):  # a refresh goes with the last use
            saved(sub, min(date.fromisoformat(used), TODAY))
    p = remote_login.manager.profile_dir(sub)
    (p / "Default").mkdir(parents=True, exist_ok=True)
    (p / "Default" / "Cookies").write_text("signed in")
    return p


def run(*args):
    """The command as the timer calls it: exit code and everything it said."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = sessions._cli(["forget-unused", *args])
    return code, said.getvalue()


def there(sub):
    """Session and profile: both, or neither. Anything else is a mistake."""
    s, p = sessions.stamp(sub) is not None, remote_login.manager.profile_dir(sub).exists()
    assert s == p, f"{sub}: session {s}, profile {p}"
    return s


def files(d):
    return {str(p.relative_to(d)): p.read_bytes() for p in d.rglob("*") if p.is_file()}


# -- the date -------------------------------------------------------------------------

def test_twelve_months_to_the_day():
    with store() as d:
        user("exactly", "2025-12-30")
        user("just-under", "2025-12-31")
        user("over", "2025-12-29")
        user("long-gone", "2020-01-01")
        code, said = run("--delete")
        assert code == 0 and "unused_12_months=2" in said and "deleted=2" in said, said
        assert there("exactly") and there("just-under") and there("daily")
        assert not there("over") and not there("long-gone")
        left = {p.name.split(".")[0] for p in (d / "sessions").glob("*.*")}
        assert left == {sessions.hashed(s) for s in ("exactly", "just-under", "daily")}, "name, note or lock left"
        assert len(list((d / "profiles").iterdir())) == 3


def test_leap_day_and_turn_of_the_year():
    due = remote_login._due
    assert not due(date(2028, 2, 29), date(2029, 2, 28)) and due(date(2028, 2, 29), date(2029, 3, 1))
    assert not due(date(2027, 2, 28), date(2028, 2, 28)) and due(date(2027, 2, 28), date(2028, 2, 29))
    assert not due(date(2025, 12, 31), date(2026, 12, 31)) and due(date(2025, 12, 31), date(2027, 1, 1))
    assert not due(None, date(2099, 1, 1))


def test_no_date_starts_the_clock_and_deletes_nothing():
    with store():
        user("old")
        os.utime(sessions._path("old"), (1, 1))  # the file's own age says nothing
        code, said = run("--delete")
        assert code == 0 and "no_date=1" in said and "deleted=0 dated=1" in said, said
        assert there("old") and sessions.used_on("old") == TODAY
        for day, stays in ((date(2027, 12, 30), True), (date(2027, 12, 31), False)):
            with patch.object(sessions, "today", lambda: day):
                steady(day)
                sessions.touch("daily")
                run("--delete")
                assert there("old") is stays, day


def test_broken_date_counts_as_none():
    with store():
        broken = ("", "garbage", "2025-13-45", "0", "2099-01-01", "\0\0")
        for i, text in enumerate(broken):
            user(f"u{i}", text)
        user("binary")
        sessions._used_path("binary").write_bytes(b"\xff\xfe\x00")
        code, said = run("--delete")
        assert code == 0 and f"dated={len(broken) + 1}" in said and "deleted=0" in said, said
        for sub in [f"u{i}" for i in range(len(broken))] + ["binary"]:
            assert there(sub) and sessions.used_on(sub) == TODAY


def test_broken_session_file_is_no_obstacle():
    """Nothing is decrypted here: the note decides, not the content."""
    with store():
        user("over", "2025-01-01")
        user("fresh", "2026-12-01")
        for sub in ("over", "fresh"):
            sessions._path(sub).write_bytes(b"not a session")
            saved(sub, date(2020, 1, 1))
        with patch.dict(os.environ, {"CATKNOWS_SESSION_KEY": ""}):
            assert run("--delete")[0] == 0
        assert not there("over") and there("fresh")


# -- counting only -----------------------------------------------------------------------

def test_dry_run_writes_nothing():
    with store() as d:
        user("over", "2025-01-01")
        user("undated")
        before = files(d)
        code, said = run()
        assert code == 0 and "sessions=3 used_last_30d=1 no_date=1 unused_12_months=1" in said, said
        assert "dry run" in said and files(d) == before
        for wrong in (["--del"], ["--delete", "x"], ["-delete"], ["all"]):
            assert run(*wrong)[0] == 2 and files(d) == before, wrong


def test_says_nobody():
    with store():
        user("ada@example.com", "2025-01-01")
        user("ben")
        with patch.object(remote_login, "_delete_folder", side_effect=OSError("/secret/path")):
            said = run()[1] + run("--delete")[1]
        for word in ("ada", "Ada", "ben", "secret", sessions.hashed("ada@example.com"), sessions.hashed("ben")):
            assert word not in said, said


def test_empty_or_missing_store():
    with tempfile.TemporaryDirectory() as d, \
            patch.dict(os.environ, {**env_for(d), "CATKNOWS_NOTE_LAST_USE": "1"}):
        assert run("--delete") == (0, "sessions=0 used_last_30d=0 no_date=0 unused_12_months=0 but_file_newer=0 profiles_left_over=0\n"
                                      "deleted=0 dated=0 skipped=0 failed=0 profiles=0\n")
        assert not list(Path(d).iterdir()), "created something"
        with patch.dict(os.environ, {"CATKNOWS_SESSION_DIR": ""}):
            assert run("--delete")[0] == 1


def test_foreign_files_are_left_alone():
    with store() as d:
        for name in ("notes.session", "A" * 32 + ".session", "abc.session"):
            (d / "sessions" / name).write_text("x")
        (d / "profiles" / "Default").mkdir()
        assert "sessions=1 " in run("--delete")[1]
        assert len(list((d / "sessions").glob("*.session"))) == 4 and (d / "profiles" / "Default").exists()


# -- the brakes ----------------------------------------------------------------------------

def test_implausible_batches_are_refused():
    with store():
        user("a", "2025-01-01"), user("b", "2025-01-01")
        with patch.object(remote_login, "MAX_UNUSED", 1):
            code, said = run("--delete")
            assert code == 2 and "refusing" in said and there("a") and there("b")
        # The clock jumped, or the server stopped noting: everybody looks unused.
        with patch.object(sessions, "today", lambda: date(2031, 1, 1)):
            steady(date(2031, 1, 1))
            code, said = run("--delete")
            assert code == 2 and "refusing" in said, said
        assert there("a") and there("b") and there("daily")


FIVE = [f"active{i}" for i in range(5)]


def night(day, *args):
    with patch.object(sessions, "today", lambda: day):
        return run("--delete", *args)


def test_clock_a_run_far_in_the_past_costs_nobody_their_login():
    """Everybody was here today. One run with the clock at 2025, then the right one."""
    with store():
        for sub in FIVE:
            user(sub, str(TODAY))
        saved("active1", date(2020, 1, 1))  # stored by hand, never refreshed: only the note speaks for it
        night(date(2025, 6, 1))
        for later in range(1, 40):
            day = TODAY + timedelta(days=later)
            with patch.object(sessions, "today", lambda: day):
                sessions.touch("active0")
            night(day)
            assert all(there(s) for s in FIVE), later


def test_clock_a_jump_ahead_costs_nobody_their_login():
    """The clock says 2028 and one person calls a tool meanwhile."""
    with store():
        for sub in FIVE:
            user(sub, str(TODAY))
        wrong = date(2028, 12, 30)
        for n in range(3):  # nobody notices for some nights
            with patch.object(sessions, "today", lambda: wrong + timedelta(days=n)):
                sessions.touch("active0")
                saved("active0", wrong)
            code, said = night(wrong + timedelta(days=n))
            assert code == 2 and "refusing" in said and all(there(s) for s in FIVE), said
        for later in range(1, 40):
            day = TODAY + timedelta(days=later)
            with patch.object(sessions, "today", lambda: day):
                sessions.touch("daily")
            assert night(day)[0] == 0 and all(there(s) for s in FIVE), later
        assert sessions.used_on("active0") <= TODAY + timedelta(days=39), "a day in the future stays forever"


def test_the_server_stopped_noting_costs_nobody_their_login():
    """No note for over a year, though everybody's cookie was refreshed on their
    calls. A new login then makes the store look alive."""
    with store():
        for sub in FIVE:
            user(sub, "2025-10-01")
            assert sessions.renew(sub, COOKIE, COOKIE + "; aws-waf-token=new") is not None
            saved(sub, date(2026, 12, 20))
        user("new", str(TODAY))
        code, said = run()
        assert code == 0 and "unused_12_months=0 but_file_newer=5" in said, said
        code, said = run("--delete")
        assert code == 0 and "deleted=0" in said and "but_file_newer=5" in said, said
        assert "stopped noting" in said, "nobody is told that the notes are wrong"
        assert all(there(s) for s in FIVE)


def test_the_file_date_keeps_nobody_forever():
    """The file is written on a login and on a refresh, and a refresh needs a
    call by the person. So it is as old as the last use, and goes with it."""
    with store():
        user("gone", "2025-12-01")
        saved("gone", date(2025, 12, 2))  # refreshed around midnight
        user("ahead", "2025-06-01")
        saved("ahead", date(2031, 1, 1))  # written while the clock was wrong
        assert "deleted=2" in run("--delete")[1] and not there("gone") and not there("ahead")
        user("copied", "2025-06-01")
        saved("copied", date(2026, 3, 1))  # a restore without the old dates
        assert "deleted=0" in run("--delete")[1] and there("copied")
        steady(date(2027, 3, 2))
        with patch.object(sessions, "today", lambda: date(2027, 3, 2)):
            sessions.touch("daily")
        assert "deleted=1" in night(date(2027, 3, 2))[1] and not there("copied"), "12 months later at the latest"


def test_two_quiet_weeks_first():
    with store():
        user("over", "2025-01-01")
        remote_login._runs_file().unlink()
        for n in range(14):
            day = TODAY + timedelta(days=n)
            code, said = night(day)
            assert code == 2 and "refusing" in said and there("over"), (n, said)
        with patch.object(sessions, "today", lambda: TODAY + timedelta(days=14)):
            sessions.touch("daily")
        assert "deleted=1" in night(TODAY + timedelta(days=14))[1] and not there("over")
        for broken in ("", "x", "2026-12-01", "2027-01-01 2026-01-01", "\0", "2026-12-01 2026-12-29 3"):
            user("over", "2025-01-01")
            remote_login._runs_file().write_text(broken)
            assert run("--delete")[0] == 2 and there("over"), broken


# -- profiles without a session ------------------------------------------------------------

def leftover(sub, days):
    """A signed-in profile whose session is gone: a disconnect that was cut off."""
    p = user(sub)
    sessions._path(sub).unlink()
    at = time.time() - days * 86400
    for f in (p / "Default" / "Cookies", p / "Default", p):
        os.utime(f, (at, at))
    return p


def test_a_profile_without_a_session_goes():
    with store() as d:
        user("here", "2026-12-01")
        old, new, used = leftover("old", 40), leftover("new", 2), leftover("just-used", 40)
        os.utime(used / "Default" / "Cookies")  # only a file deep inside is fresh
        before = files(d)
        code, said = run()
        assert code == 0 and "profiles_left_over=1" in said and files(d) == before, said
        os.environ["CATKNOWS_NOTE_LAST_USE"] = ""
        assert run("--delete")[0] == 2 and files(d) == before, "switched off, nothing goes"
        os.environ["CATKNOWS_NOTE_LAST_USE"] = "1"
        code, said = run("--delete")
        assert code == 0 and "profiles=1" in said and "deleted=0" in said, said
        assert not old.exists() and new.exists() and used.exists() and there("here") and there("daily")
        assert not sessions._label_path("old").exists(), "the name stayed"
        assert "profiles_left_over=0" in run("--delete")[1]


def test_a_left_over_profile_in_use_stays():
    with store():
        p = leftover("me", 40)
        ticket = sessions.open_login("me")
        assert "profiles=0" in run("--delete")[1] and p.exists(), "a login window is open"
        sessions.close_login("me", ticket)
        with sessions.locked(remote_login._profile_lock(p), 1):
            code, said = run("--delete")
            assert code == 0 and "skipped=1" in said and p.exists(), said
        real = sessions.locked

        @contextlib.contextmanager
        def connects(path, wait):
            if path.name.startswith(sessions.hashed("me")) and wait == 10:
                sessions.save("me", COOKIE)
            with real(path, wait):
                yield

        with patch.object(sessions, "locked", connects):
            assert "profiles=0" in run("--delete")[1] and p.exists(), "connected since the list was made"


def test_a_wrong_session_folder_does_not_cost_the_profiles():
    """CATKNOWS_SESSION_DIR points elsewhere: every profile looks left over."""
    with store() as d:
        ps = [leftover(f"u{i}", 40) for i in range(3)]
        code, said = run("--delete")
        assert code == 2 and "refusing" in said and all(p.exists() for p in ps), said
        with patch.dict(os.environ, {"CATKNOWS_SESSION_DIR": f"{d}/nowhere"}):
            code, said = run("--delete")
            assert code == 2 and "refusing" in said and all(p.exists() for p in ps), said
        for i in range(2):
            user(f"here{i}", str(TODAY))
        assert "profiles=3" in run("--delete")[1]


# -- somebody is at it -----------------------------------------------------------------------

def test_open_login_is_left_alone_and_an_abandoned_mark_is_not():
    with store():
        user("me", "2025-01-01")
        ticket = sessions.open_login("me")
        assert "deleted=0 dated=0 skipped=1" in run("--delete")[1] and there("me")
        assert sessions.save_login("me", ticket, COOKIE) is True, "the login may still finish"
        assert sessions.used_on("me") == TODAY, "a finished login counts as use"
        assert "unused_12_months=0" in run("--delete")[1] and there("me")
        # The dashboard crashed during a login long ago: its mark protects nobody.
        user("crashed", "2025-01-01")
        sessions.open_login("crashed")
        os.utime(sessions._ticket_path("crashed"), (time.time() - 2 * 86400,) * 2)
        assert "deleted=1" in run("--delete")[1] and not there("crashed")


def test_profile_in_use_by_another_process_waits_for_the_next_night():
    with store():
        user("me", "2025-01-01")
        other = subprocess.Popen(
            [sys.executable, "-c", "import time; from catknows import sessions, remote_login as r\n"
             "with sessions.locked(r._profile_lock(r.manager.profile_dir('me')), 1):\n"
             "    print('held', flush=True); time.sleep(30)"],
            env={**os.environ, "PYTHONPATH": str(ROOT)}, stdout=subprocess.PIPE)
        try:
            assert other.stdout.readline() == b"held\n"
            code, said = run("--delete")
            assert code == 0 and "skipped=1 failed=0" in said and there("me"), said
        finally:
            other.kill(), other.wait()
        assert "deleted=1" in run("--delete")[1] and not there("me")


def test_back_since_the_list_was_made():
    with store():
        user("me", "2025-01-01")
        real = sessions.locked

        @contextlib.contextmanager
        def comes_back(path, wait):
            if path.name.startswith(sessions.hashed("me")) and wait == 10:
                sessions.touch("me")
            with real(path, wait):
                yield

        with patch.object(sessions, "locked", comes_back):
            assert "skipped=1" in run("--delete")[1]
        assert there("me") and sessions.used_on("me") == TODAY


def test_a_failed_deletion_is_tried_again():
    with store():
        user("me", "2025-01-01"), user("other", "2025-01-01")
        real = remote_login._delete_folder

        def stuck(profile):
            if profile.name == sessions.hashed("me"):
                raise OSError("busy")
            real(profile)

        with patch.object(remote_login, "_delete_folder", stuck):
            code, said = run("--delete")
        assert code == 1 and "deleted=1" in said and "failed=1" in said, said
        assert there("me") and not there("other"), "one failure must not stop the rest"
        code, said = run("--delete")
        assert code == 0 and "deleted=1" in said and not there("me"), said


# -- what counts as use ------------------------------------------------------------------------

def test_refresh_is_no_use_and_a_tool_call_is():
    from catknows import mcp_server as m

    with store():
        user("me", "2026-03-01")
        assert sessions.renew("me", COOKIE, "auth_token=new") == "auth_token=new"

        async def fresh(_profile):
            return "auth_token=x.y.z"

        with patch.object(remote_login, "_refresh", fresh):
            assert asyncio.run(remote_login.refresh_cookie("me")) == "auth_token=x.y.z"
        assert sessions.used_on("me") == date(2026, 3, 1), "the server's refresh moved the date"
        with patch.object(m, "_subject", lambda: "me"), \
                patch.object(m, "_refresh_session_cookie", lambda s: None):
            m._get_client(free_request=False)
            assert sessions.used_on("me") == TODAY
            # From memory on the next days too, and one write a day is enough.
            with patch.object(sessions, "today", lambda: date(2027, 1, 5)):
                m._get_client(free_request=False)
                assert sessions.used_on("me") == date(2027, 1, 5)
                with patch.object(sessions, "_mark_used", side_effect=AssertionError("wrote twice")):
                    m._get_client(free_request=False)
        remote_login.disconnect("me")
        assert not sessions._used_path("me").exists(), "disconnect takes the note along"
        sessions.touch("me")
        assert not sessions._used_path("me").exists(), "a late call brings it back"
        m._forget_client("me")


def test_a_note_that_cannot_be_written_fails_no_tool_call():
    with store():
        user("me", "2026-03-01")
        said = io.StringIO()
        with patch.object(sessions, "_mark_used", side_effect=OSError("/disk/full")), \
                contextlib.redirect_stderr(said):
            sessions.touch("me")
        assert "OSError" in said.getvalue() and "/disk" not in said.getvalue()


def test_note_is_private():
    with store():
        user("me")
        sessions.touch("me")
        p = sessions._used_path("me")
        assert p.read_text() == "2026-12-30" and p.stat().st_mode & 0o777 == 0o600


# -- switched off, as the server is delivered ------------------------------------------------------

def notes(d):
    return [p.name for p in Path(d).rglob("*.used")]


def test_off_by_default_and_only_a_clear_yes_switches_it_on():
    with store():
        os.environ.pop("CATKNOWS_NOTE_LAST_USE")
        assert sessions.notes_last_use() is False
        for text, on in (("", False), ("0", False), ("off", False), ("no", False), ("false", False),
                         (" ", False), ("maybe", False), ("1", True), (" On ", True), ("true", True)):
            os.environ["CATKNOWS_NOTE_LAST_USE"] = text
            assert sessions.notes_last_use() is on, text


def test_off_notes_nothing_on_any_way():
    """Tool call, login, refresh, every command: no day anywhere, everything else works."""
    from catknows import mcp_server as m, quota

    me = "11111111-1111-4111-8111-111111111111"
    with store(switch="") as d:
        sessions._used_path("daily").unlink()

        async def fresh(_profile):
            return "auth_token=x.y.z"

        for sub in (me, "new"):
            assert sessions.save_login(sub, sessions.open_login(sub), COOKIE, "Ada") is True
        remote_login.manager.profile_dir(me).mkdir(parents=True)
        (remote_login.manager.profile_dir(me) / "Cookies").write_text("signed in")
        assert not notes(d), "the login noted a day"
        with patch.object(remote_login, "_refresh", fresh), patch.object(m, "_subject", lambda: me), \
                patch.object(m, "_REFRESH_AGE_S", -1.0):
            m._refresh_last_try.clear()
            m._get_client(free_request=False)
            assert sessions.load(me) == "auth_token=x.y.z", "the refresh did not run"
            m._get_client(free_request=False)
        m._forget_client(me)
        assert not notes(d), "a tool call or the refresh noted a day"
        with patch("getpass.getpass", lambda _: COOKIE), contextlib.redirect_stdout(io.StringIO()):
            assert sessions._cli(["store", "by-hand"]) == 0
            assert sessions._cli(["list"]) == 0
        run(), run("--delete")
        assert not notes(d), "a command noted a day"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert sessions._cli(["delete", "by-hand"]) == 0
            quota.main(["forget-account", me])
        assert not notes(d) and sessions.stamp(me) is None


def test_off_the_cleanup_refuses_and_writes_nothing():
    with store() as d:
        user("over", "2025-01-01"), user("undated")
        before = files(d)
        os.environ.pop("CATKNOWS_NOTE_LAST_USE")
        code, said = run("--delete")
        assert code == 2 and "refusing" in said and "CATKNOWS_NOTE_LAST_USE" in said, said
        assert files(d) == before, "it wrote or deleted something"
        code, said = run()
        assert code == 0 and "unused_12_months=1" in said and "CATKNOWS_NOTE_LAST_USE" in said, said
        assert files(d) == before


def test_off_takes_old_notes_along():
    """Noted while the switch was on: gone with the login, and never left to
    grow old beside somebody who is still here."""
    from catknows import quota

    me = "11111111-1111-4111-8111-111111111111"
    with store() as d:
        for sub in ("a", "b", me, "caller", "again"):
            user(sub, "2026-01-01")
        sessions._used_path("daily").unlink()
        os.environ.pop("CATKNOWS_NOTE_LAST_USE")
        assert remote_login.disconnect("a") is True and not sessions._used_path("a").exists()
        assert sessions.delete("b") is True and not sessions._used_path("b").exists()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            quota.main(["forget-account", me])
        assert not sessions._used_path(me).exists()
        sessions.touch("caller")
        sessions.save_login("again", sessions.open_login("again"), COOKIE)
        assert not notes(d), "an outdated day stayed"


# -- for real: another process, a real browser ---------------------------------------------------

def test_real_login_window_survives_the_cleanup():
    from test_disconnect_profile import OPEN, _connect

    def cleanup(s):
        return subprocess.run([sys.executable, "-m", "catknows.sessions", "forget-unused", "--delete"],
                              env={**os.environ, **s.env, "PYTHONPATH": str(ROOT)},
                              capture_output=True, text=True, timeout=60)

    with patch.dict(os.environ, {"CATKNOWS_NOTE_LAST_USE": "1"}), \
            site() as s, visitor(s) as page, patch.dict(os.environ, s.env):
        _connect(s, page)
        s.wait_browsers(0, 5)
        assert sessions.used_on("u1") == sessions.today(), "connecting was not noted"
        steady(sessions.today())
        sessions.save("daily", COOKIE)
        sessions.touch("daily")
        sessions._used_path("u1").write_text("2020-01-01"), saved("u1", date(2020, 1, 1))
        from login_test_site import Skool
        Skool.slow = 4  # its old profile is signed in: stay on the way there
        page.evaluate("o => { eval('(' + o + ')')(); }", OPEN)
        s.wait_browsers(1, 10)
        r = cleanup(s)
        assert r.returncode == 0 and "deleted=0" in r.stdout and "skipped=1" in r.stdout, r
        assert s.browsers() == 1 and s.profiles() == 1
        page.wait_for_function("msgs.some(m => m.type === 'done')", timeout=30000)
        assert sessions.used_on("u1") == sessions.today()
        s.wait_browsers(0, 5)
        sessions._used_path("u1").write_text("2020-01-01"), saved("u1", date(2020, 1, 1))
        r = cleanup(s)
        assert r.returncode == 0 and "deleted=1" in r.stdout, r
        assert s.profiles() == 0 and sessions.load("u1") is None
        page.goto(s.url + "/connect")
        assert page.evaluate("fetch('/auth/status').then(r => r.json())")["skool_connected"] is False


if __name__ == "__main__":
    # The tools for signed-in users register only with sessions on.
    with store():
        import catknows.mcp_server  # noqa: F401
    run_all(globals())
