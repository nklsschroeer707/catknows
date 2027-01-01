"""A login that Skool has ended must not be taken over as a fresh one.

Seen 2026-12-29: a member logged in again and again and every tool kept saying
HTTP 410 "invalidated token". The browser profile still held the old cookie, so
the login window closed at once and stored the dead login anew.

Made-up Skool, real Chromium (login_test_site.py). Run: python test_ended_login.py
"""

from __future__ import annotations

import os
from unittest.mock import patch

from catknows import sessions
from login_test_site import MAIL, SECRET, Skool, run_all, site, visitor


def _type_login(page):
    page.wait_for_function("document.querySelector('#screen').naturalWidth === 840", timeout=20000)
    for text, y in ((MAIL, 125), (SECRET, 225)):
        b = page.locator("#screen").bounding_box()
        page.mouse.click(b["x"] + 60 / 420 * b["width"], b["y"] + y / 640 * b["height"])
        page.keyboard.type(text)
        page.wait_for_timeout(300)
    page.keyboard.press("Enter")


def _connected(s, page):
    """First login, through the window. Ends on the page of a connected person."""
    page.goto(s.url + "/connect")
    page.click("#go")
    _type_login(page)
    page.wait_for_selector("#copy-address", timeout=20000)
    s.wait_browsers(0, 5)
    page.goto(s.url + "/connect")


def _stored(s) -> str:
    with patch.dict(os.environ, s.env):
        return sessions.load("u1") or ""


def test_an_ended_login_is_asked_for_again_and_replaced():
    with site() as s, visitor(s) as page:
        _connected(s, page)
        assert "auth_token=a.b.c" in _stored(s)
        Skool.ended, Skool.token = {"a.b.c"}, "d.e.f"
        page.click("#go")  # "Log in to Skool again", without disconnecting first
        _type_login(page)
        page.wait_for_function("!document.querySelector('#screen').getAttribute('src')", timeout=20000)
        s.wait_browsers(0, 10)
        assert len(Skool.got) == 2, "the login page never came up"
        assert "auth_token=d.e.f" in _stored(s), "the dead login was stored again"


def _taken_over_without_typing(prepare):
    with site() as s, visitor(s) as page:
        _connected(s, page)
        prepare()
        before = len(Skool.asked)
        page.click("#go")
        s.wait_browsers(1, 10)
        s.wait_browsers(0, 20)
        assert len(Skool.asked) == before + 1, "Skool is asked exactly once"
        assert len(Skool.got) == 1, "nobody had to type again"
        assert "auth_token=a.b.c" in _stored(s)


def test_a_living_login_is_taken_over_as_before():
    _taken_over_without_typing(lambda: None)


def test_no_clear_answer_changes_nothing():
    _taken_over_without_typing(lambda: setattr(Skool, "api_down", True))


def test_a_first_login_asks_skool_nothing_extra():
    with site() as s, visitor(s) as page:
        _connected(s, page)
        assert Skool.asked == []


if __name__ == "__main__":
    run_all(globals())
