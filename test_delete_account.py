"""Deleting an account by hand takes the whole Skool login along, not just the
free-request rows (PRIVACY.md §6). Made-up users only.

Run: python test_delete_account.py
"""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
from unittest.mock import patch

from catknows import billing, quota, remote_login, sessions
from login_test_site import ROOT, env_for, run_all

ADA = "11111111-1111-4111-8111-111111111111"
BEN = "11111111-1111-4111-8111-111111111112"  # one digit away


@contextlib.contextmanager
def _box(skool_id="skool-1"):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, \
            patch.dict(os.environ, env_for(d)), \
            patch.object(billing, "skool_user_id", lambda cookie: skool_id):
        yield


def _user(subject):
    sessions.save(subject, "auth_token=a.b.c")
    sessions.save_label(subject, "Ada")
    profile = remote_login.manager.profile_dir(subject)
    profile.mkdir(parents=True)
    (profile / "Cookies").write_text("signed in")
    return profile


def _forget(subject):
    """Exit code and everything it said."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = quota.main(["forget-account", subject])
    return code, said.getvalue()


def test_everything_of_this_account_goes_and_nothing_else():
    with _box():
        gone, stays = _user(ADA), _user(BEN)
        quota.consume("skool-1")
        quota.consume("skool-2")
        code, said = _forget(ADA)
        assert code == 0 and "deleted 1 rows, Skool login deleted" in said, said
        assert sessions.load(ADA) is None and sessions.label(ADA) == "" and not gone.exists()
        assert sessions.load(BEN) and sessions.label(BEN) and (stays / "Cookies").exists()
        assert quota.forget("skool-1") == 0, "the row is gone already"
        assert quota.forget("skool-2") == 1, "someone else's row stays"


def test_twice_and_never_connected():
    with _box():
        stays = _user(BEN)
        assert _forget(ADA) == (1, "deleted 0 rows, Skool login was not stored\n")
        _user(ADA)
        assert _forget(ADA)[0] == 0
        assert _forget(ADA) == (1, "deleted 0 rows, Skool login was not stored\n")
        assert sessions.load(BEN) and stays.exists()


def test_something_that_is_no_account_id_is_refused():
    """An email address would hash to nothing and look like "never connected"."""
    with _box():
        profile = _user(ADA)
        for wrong in ("", " ", "ada@example.com", ADA[:-1], ADA + " ", ADA.upper().replace("1", "A"),
                      "../" + ADA, "*"):
            code, said = _forget(wrong)
            assert code == 2 and "nothing deleted" in said, (wrong, code, said)
        assert sessions.load(ADA) and profile.exists()


def test_profile_goes_even_when_the_skool_account_is_unknown():
    with _box(skool_id=""):
        profile = _user(ADA)
        code, said = _forget(ADA)
        assert code == 1 and "did not say which Skool account" in said, said
        assert sessions.load(ADA) is None and not profile.exists()


def test_no_key_or_broken_counter_leaves_the_session_for_the_next_try():
    with _box():
        profile = _user(ADA)
        with patch.dict(os.environ, {"CATKNOWS_SESSION_KEY": ""}):
            code, said = _forget(ADA)
            assert code == 1 and "try again" in said, said
        with patch.object(quota, "forget", side_effect=OSError("disk")):
            assert _forget(ADA)[0] == 1
        assert sessions.load(ADA) and profile.exists(), "without it the row can never be matched again"
        assert _forget(ADA)[0] == 0


def test_a_failed_delete_is_said_and_can_be_repeated():
    with _box():
        profile = _user(ADA)
        with patch.object(remote_login, "_delete_folder", side_effect=OSError("busy")):
            code, said = _forget(ADA)
        assert code == 1 and "NOT fully deleted" in said and "Skool login deleted" not in said, said
        assert profile.exists()
        assert "Skool login deleted" in _forget(ADA)[1] and not profile.exists()


def test_profile_in_use_by_another_process():
    with _box():
        profile = _user(ADA)
        other = subprocess.Popen(
            [sys.executable, "-c", "import sys, time; from catknows import sessions, remote_login as r\n"
             "with sessions.locked(r._profile_lock(r.manager.profile_dir(sys.argv[1])), 1):\n"
             "    print('held', flush=True); time.sleep(2)", ADA],
            env={**os.environ, "PYTHONPATH": str(ROOT)}, stdout=subprocess.PIPE)
        assert other.stdout.readline() == b"held\n"
        with patch.object(remote_login, "WAIT_FOR_PROFILE", 0.2):
            code, said = _forget(ADA)
        assert code == 1 and "NOT fully deleted" in said and profile.exists(), said
        assert "Skool login deleted" in _forget(ADA)[1], "waits for the browser, then deletes"
        assert not profile.exists() and other.wait(10) == 0


def test_a_call_that_counts_meanwhile_leaves_no_row():
    with _box():
        _user(ADA)
        real = remote_login.disconnect

        def slow(subject):
            quota.consume("skool-1")
            return real(subject)

        with patch.object(remote_login, "disconnect", slow):
            assert _forget(ADA)[0] == 0
        assert quota.forget("skool-1") == 0


def test_running_mcp_server_refuses_right_after():
    from catknows import mcp_server as m

    with _box(), patch.object(m, "_subject", lambda: ADA):
        _user(ADA)
        m._get_client(free_request=False)
        assert _forget(ADA)[0] == 0
        try:
            m._get_client(free_request=False)
            raise SystemExit("the server went on with the cookie from memory")
        except m.ToolRefusal as e:
            assert "No Skool session stored" in str(e)
        assert not any(ADA in d for d in (m._clients, m._client_built, m._client_stamp, m._skool_ids))


if __name__ == "__main__":
    sys.exit(run_all(globals()))
