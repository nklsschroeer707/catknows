"""Self-check: a login ends in the browser it started in, and nowhere else.

`state` alone only says that *some* browser asked for this login. A short-lived
cookie, set when the login starts, says it was this one.

What must hold:
* the callback checks the cookie before it uses up the state or redeems the code;
  a call from another browser changes nothing for the browser that started;
* several tabs of one browser can log in side by side, with one cookie for all;
* whoever comes back in another browser or on another device, or too late, gets
  a page that says so and a way on;
* another page cannot sign anybody in or out, disconnect Skool or open the
  login window.

Run: python test_login_binding.py    (no network, no pytest)
"""

import asyncio
import contextlib
import os
import time
import urllib.parse
from unittest.mock import patch

from starlette.requests import Request

import catknows.dashboard as d

HOME = "https://catknows.app"
os.environ["CATKNOWS_OAUTH_ISSUER"] = "https://auth.example.app/realms/t"
os.environ["CATKNOWS_DASHBOARD_URL"] = HOME


def _request(path, query="", cookies=None, method="GET", **headers):
    head = [(k.replace("_", "-").encode(), v.encode()) for k, v in headers.items()]
    if cookies:
        head.append((b"cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()).encode()))
    return Request({"type": "http", "method": method, "path": path,
                    "query_string": query.encode(), "headers": head})


def _set_cookies(resp):
    """name -> (value, attributes) of every cookie the answer sets."""
    out = {}
    for line in resp.headers.getlist("set-cookie"):
        first, *rest = line.split("; ")
        name, value = first.split("=", 1)
        out[name] = (value, {r.lower() for r in rest})
    return out


def _start(jar, query=""):
    """One tab starts a login. The browser's cookies are in ``jar``."""
    resp = asyncio.run(d.login(_request("/auth/login", query, jar)))
    assert resp.status_code == 302
    jar.update({k: v for k, (v, _) in _set_cookies(resp).items()})
    where = resp.headers["location"]
    return urllib.parse.parse_qs(urllib.parse.urlparse(where).query)["state"][0], resp


@contextlib.contextmanager
def _keycloak():
    """The login server's answer without a network. Yields the codes redeemed."""
    redeemed = []

    def token(url, form):
        redeemed.append(form["code"])
        return {"id_token": "i", "access_token": "a"}

    with patch.object(d, "_post_form", token), \
            patch.object(d, "_verify_id_token", lambda t: {"sub": "s", "email": "a@b.c"}), \
            patch.object(d, "_verify_access_token", lambda t: None):
        yield redeemed


def _back(state, jar, code="c"):
    return asyncio.run(d.callback(_request("/auth/callback", f"state={state}&code={code}", jar)))


def test_same_browser_gets_in():
    jar = {}
    with _keycloak() as redeemed:
        state, _ = _start(jar)
        resp = _back(state, jar)
    assert resp.status_code == 302 and resp.headers["location"] == "/"
    assert d.COOKIE in _set_cookies(resp) and redeemed == ["c"]
    assert state not in d._pending, "a state is good for one login"


def test_another_browser_neither_gets_in_nor_spoils_it():
    jar, other = {}, {}
    with _keycloak() as redeemed:
        state, _ = _start(jar)
        _start(other)  # has a cookie of its own
        for foreign in ({}, other, {k: "" for k in jar}, {k: "ä" for k in jar}):
            resp = _back(state, foreign)
            assert resp.status_code == 400 and d.COOKIE not in _set_cookies(resp), foreign
        assert redeemed == [], "the code was redeemed for another browser"
        assert _back(state, jar).status_code == 302, "the browser that started must still get in"


def test_coming_back_elsewhere_or_late_is_no_dead_end():
    jar = {}
    with _keycloak():
        state, _ = _start(jar)
        elsewhere = _back(state, {}).body.decode()
        d._pending[state]["exp"] = time.time() - 1
        late = _back(state, jar)
        unknown = _back("never-issued", jar).body.decode()
    assert late.status_code == 400
    # One page for all of them: it does not tell which states exist.
    assert elsewhere == late.body.decode() == unknown
    assert 'href="/auth/login"' in elsewhere, "offer the sign-in"
    for word in ("another browser", "another device", "Nothing is wrong with your account"):
        assert word in elsewhere, word


def test_already_signed_in_goes_home_and_nothing_else_happens():
    """A tab restored on a used address. Going home is all: no code is redeemed,
    no session made or changed, and an open login of another browser stays."""
    jar = {}
    with _keycloak() as redeemed:
        state, _ = _start(jar)
        jar[d.COOKIE] = _set_cookies(_back(state, jar))[d.COOKIE][0]
        elsewhere, _ = _start({})
        redeemed.clear()
        before = dict(d._logins)
        answers = [_back(s, jar) for s in (state, elsewhere, "never-issued", "")]
        # The same answer for all of them: it does not tell which states exist.
        assert [(r.status_code, r.headers.get("location")) for r in answers] == [(302, "/")] * 4
        assert not any(_set_cookies(r) for r in answers) and redeemed == []
        assert d._logins == before and elsewhere in d._pending
        # A made-up or expired session is no session.
        assert _back(state, {**jar, d.COOKIE: "made-up"}).status_code == 400
        d._logins[jar[d.COOKIE]]["exp"] = time.time() - 1
        assert _back(state, jar).status_code == 400


def test_tabs_side_by_side_share_one_cookie():
    jar = {}
    with _keycloak():
        states = [_start(jar, q)[0] for q in ("", "register=1", "", "", "")]
        assert len(jar) == 1, f"cookies pile up: {list(jar)}"
        for state in reversed(states):
            assert _back(state, jar).status_code == 302, "every tab must be able to finish"


def test_the_cookie_is_short_lived_and_out_of_reach():
    _, resp = _start({})
    (name, (value, attrs)), = _set_cookies(resp).items()
    assert name.startswith("__Host-"), "no other subdomain may set it"
    assert {"httponly", "secure", "samesite=lax", "path=/", "max-age=600"} <= attrs, attrs
    assert not any(a.startswith("domain") for a in attrs)
    assert len(value) >= 43 and value not in resp.headers["location"]
    with patch.dict(os.environ, {"CATKNOWS_DASHBOARD_URL": "http://localhost:8001"}):
        _, resp = _start({})
    (name, (_, attrs)), = _set_cookies(resp).items()
    assert not name.startswith("__Host-") and "secure" not in attrs, "plain http on localhost"


def test_a_made_up_cookie_value_is_replaced():
    jar = {}
    _start(jar)
    (name, good), = jar.items()
    for odd in ("", "x", "a" * 5000):
        bad = {name: odd}
        _start(bad)
        assert bad[name] != odd and len(bad[name]) == len(good)


def test_login_finished_in_another_tab_still_continues():
    expired = "error=temporarily_unavailable&error_description=authentication_expired&state="
    jar = {}
    state, _ = _start(jar)
    resp = asyncio.run(d.callback(_request("/auth/callback", expired + state, jar)))
    assert resp.status_code == 302 and resp.headers["location"] == "/auth/login"
    assert state in d._pending
    # The confirmation mail opened on the phone: no cookie there, same way on.
    resp = asyncio.run(d.callback(_request("/auth/callback", expired + state)))
    assert resp.status_code == 302 and resp.headers["location"] == "/auth/login"


def test_only_our_own_page_signs_out():
    def out(method="GET", **headers):
        sid = d._new_session("s", "a@b.c")
        resp = asyncio.run(d.logout(_request("/auth/logout", cookies={d.COOKIE: sid},
                                             method=method, **headers)))
        assert resp.status_code == 302 and resp.headers["location"] == "/"
        assert (sid not in d._logins) == (d.COOKIE in _set_cookies(resp))
        return sid not in d._logins

    assert out(sec_fetch_site="same-origin")  # the link on our page
    assert out(sec_fetch_site="none")  # typed or bookmarked
    assert out()  # a browser that does not send it
    assert out("POST", origin=HOME)
    assert not out(sec_fetch_site="cross-site")
    assert not out(sec_fetch_site="same-site")
    assert not out("POST", origin="https://other.example")
    assert not out("POST", origin="null")


def test_other_pages_reach_neither_disconnect_nor_the_login_window():
    methods = {r.path: getattr(r, "methods", None) for r in d.app.routes}
    assert methods["/session/delete"] == {"POST"} and methods["/auth/password"] == {"POST"}
    sid = d._new_session("s", "a@b.c")
    for origin in ("https://other.example", "https://auth.catknows.app", "http://catknows.app", "null"):
        for call, path in ((d.delete_session, "/session/delete"), (d.password_login, "/auth/password")):
            resp = asyncio.run(call(_request(path, cookies={d.COOKIE: sid}, method="POST", origin=origin)))
            assert resp.status_code == 403, (path, origin)

        class Socket:
            cookies, headers, closed = {d.COOKIE: sid}, {"origin": origin}, None

            async def close(self, code=1000):
                self.closed = code

            async def accept(self):
                raise AssertionError("accepted a foreign page's socket")

        asyncio.run(d.connect_ws(ws := Socket()))
        assert ws.closed == 4401


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok - a login ends in the browser it started in; other pages change nothing")
