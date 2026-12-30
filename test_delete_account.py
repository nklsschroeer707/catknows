"""Deleting an account by hand takes the whole Skool login along, not just the
free-request rows (PRIVACY.md §6). Made-up users only.

Run: python test_delete_account.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from unittest.mock import patch

from catknows import billing, quota, remote_login, sessions
from login_test_site import env_for, run_all


def _user(subject):
    sessions.save(subject, "auth_token=a.b.c")
    sessions.save_label(subject, "Ada")
    profile = remote_login.manager.profile_dir(subject)
    profile.mkdir(parents=True)
    (profile / "Cookies").write_text("signed in")
    return profile


def test_everything_of_this_account_goes_and_nothing_else():
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, env_for(d)), \
            patch.object(billing, "skool_user_id", lambda cookie: "skool-1"):
        gone, stays = _user("ada"), _user("ben")
        quota.consume("skool-1")
        quota.consume("skool-2")
        assert quota.main(["forget-account", "ada"]) == 0
        assert sessions.load("ada") is None and sessions.label("ada") == "" and not gone.exists()
        assert sessions.load("ben") and (stays / "Cookies").exists()
        assert quota.forget("skool-1") == 0, "the row is gone already"
        assert quota.forget("skool-2") == 1, "someone else's row stays"


def test_profile_goes_even_when_the_skool_account_is_unknown():
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, env_for(d)), \
            patch.object(billing, "skool_user_id", lambda cookie: ""):
        profile = _user("ada")
        assert quota.main(["forget-account", "ada"]) == 1, "says that no row could be matched"
        assert sessions.load("ada") is None and not profile.exists()


def test_a_failed_delete_is_not_reported_as_done():
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, env_for(d)), \
            patch.object(billing, "skool_user_id", lambda cookie: "skool-1"), \
            patch.object(remote_login, "_delete_folder", side_effect=OSError("busy")):
        _user("ada")
        try:
            code = quota.main(["forget-account", "ada"])
        except Exception:
            return
        assert code != 0


if __name__ == "__main__":
    sys.exit(run_all(globals()))
