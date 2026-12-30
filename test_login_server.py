"""The server half of the login window, with a real Chromium and a made-up Skool.

A tiny local site plays Skool: a login page, a cookie, a home page. The real
dashboard runs in its own process with the log settings of production, a real
browser clicks through it. No request leaves this machine.

What must hold:
* a pasted password signs in, and is found in no log line and no file;
* leaving the login ends the browser on the server at once and frees the slot,
  also while that browser is still starting;
* leaving and starting again at once does not kill the new login.

Run: python test_login_server.py
"""

from __future__ import annotations

import asyncio

from catknows import dashboard
from login_test_site import MAIL, SECRET, Skool, new_visitor, run_all, site, visitor


def _open(page, s, where):
    page.goto(s.url + where)
    if where == "/":
        page.click('main a.cta:has-text("Connect Skool")')
        page.click("#sstart")
        return "#sscreen"
    page.click("#go")
    return "#screen"


def _live(page, img):
    page.wait_for_function("s => document.querySelector(s).naturalWidth > 0", arg=img, timeout=20000)


def _click(page, img, x, y):
    b = page.locator(img).bounding_box()
    page.mouse.click(b["x"] + x / 420 * b["width"], b["y"] + y / 640 * b["height"])


def _sign_in(where):
    with site() as s, visitor(s) as page:
        img = _open(page, s, where)
        _live(page, img)
        page.wait_for_function("s => document.querySelector(s).naturalWidth === 840", arg=img, timeout=5000)  # sharp on phones
        for text, y in ((MAIL, 125), (SECRET, 225)):
            page.evaluate("t => navigator.clipboard.writeText(t)", text)
            _click(page, img, 60, y)
            page.keyboard.press("Control+V")
            page.wait_for_timeout(300)
        page.keyboard.press("Enter")
        page.wait_for_selector("#copy-address", timeout=20000)
        assert "Connected as Ada L." in page.inner_text(".shell")
        assert Skool.got == [{"email": MAIL, "password": SECRET}], Skool.got
        s.wait_browsers(0, 5)
        log = s.log.read_text(errors="replace")
        assert "GET /connect" in log, "the log itself must be there, or this proves nothing"
        assert SECRET not in log and MAIL not in log, "typed text reached the log"
        for f in s.tmp.rglob("*"):
            if f.is_file():
                raw = f.read_bytes()
                assert SECRET.encode() not in raw and SECRET.encode("utf-16-le") not in raw, f"password in {f}"
        page.reload()
        assert page.is_visible("#copy-address"), "a reload keeps the next step"


def test_pasted_password_signs_in_and_is_written_nowhere_connect():
    _sign_in("/connect")


def test_pasted_password_signs_in_and_is_written_nowhere_home():
    _sign_in("/")


def test_only_our_own_pages_may_disconnect_or_start_a_login():
    class Conn:
        def __init__(self, origin=None):
            self.headers = {"origin": origin} if origin else {}

    assert dashboard._foreign_origin(Conn("https://evil.example"))
    assert dashboard._foreign_origin(Conn("https://other.catknows.app"))
    assert dashboard._foreign_origin(Conn("null"))
    assert not dashboard._foreign_origin(Conn(dashboard._base_url()))
    assert not dashboard._foreign_origin(Conn())
    answer = asyncio.run(dashboard.delete_session(Conn("https://evil.example")))
    assert answer.status_code == 403


def test_leaving_ends_the_browser_at_once():
    for where, x in (("/connect", "#leave"), ("/", "#skool-close")):
        with site() as s, visitor(s) as page:
            _live(page, _open(page, s, where))
            assert s.browsers() == 1
            page.click(x)
            print(f"    {where}: browser gone after {s.wait_browsers(0, 2):.1f} s")


def test_leaving_while_it_still_starts():
    with site() as s, visitor(s) as page:
        Skool.slow = 8
        _open(page, s, "/connect")
        s.wait_browsers(1, 10)
        page.wait_for_timeout(500)
        page.click("#leave")
        print(f"    browser gone after {s.wait_browsers(0, 2.5):.1f} s")


def test_two_slots_are_free_again_after_leaving():
    with site() as s, visitor(s, "u1") as page:
        p2, p3 = (new_visitor(page.context.browser, s, u) for u in ("u2", "u3"))
        _live(page, _open(page, s, "/connect"))
        _live(p2, _open(p2, s, "/connect"))
        page.click("#leave")
        s.wait_browsers(1, 2)
        _live(p3, _open(p3, s, "/connect"))
        assert s.browsers() == 2


def test_leave_and_start_again_at_once():
    with site() as s, visitor(s) as page:
        for _ in range(3):
            img = _open(page, s, "/connect") if page.url == "about:blank" else "#screen"
            _live(page, img)
            page.click("#leave")
            page.evaluate("document.querySelector('#screen').removeAttribute('src')")
            page.click("#go")
        _live(page, "#screen")
        page.wait_for_timeout(1500)
        assert s.browsers() == 1, s.browsers()
        assert page.is_visible("#screen"), page.inner_text("#msg")


if __name__ == "__main__":
    run_all(globals())
