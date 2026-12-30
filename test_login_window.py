"""The two Skool login windows: the one on the landing page and /connect.

Both show the same live picture and must behave the same. What broke before
(found 2026-12-30): on the landing page the picture sat letterboxed in a wider
box, so a click on x = 60 reached Skool as x = 152; pasting sent the letter "v";
phones got no keyboard there; a click beside the window threw the login away;
on /connect the keyboard could not leave the picture; and "Connected" vanished
after 1.4 seconds with "Get Premium" as the only big button left.

Real pages in a real browser, the socket stubbed. The server side of the same
window is in test_login_server.py.

Run: python test_login_window.py
"""

from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

import catknows.dashboard as dashboard

SIZES = [(1440, 900), (1366, 650), (768, 1024), (390, 664), (390, 844)]
W, H = 420, 640  # what remote_login streams
ADDRESS = "https://mcp.catknows.app/mcp"
QUESTION = "What needs me on Skool today?"
PRIMARY = "rgb(224, 69, 112)"  # --brand-deep, the ground of a big button
ORIGIN = "https://catknows.test"

HARNESS = """
window.__sent = [];
window.WebSocket = function(){
  this.readyState = 1; window.__ws = this; var self = this;
  var wait = setInterval(function(){
    if(!self.onmessage) return;
    clearInterval(wait);
    self.onmessage({data: JSON.stringify({type:'ready', width:%d, height:%d})});
  }, 5);
};
window.WebSocket.prototype.send = function(m){ window.__sent.push(JSON.parse(m)); };
window.WebSocket.prototype.close = function(){
  if (this.readyState === 3) return;
  this.readyState = 3; window.__closed = true;
  if (this.onclose) this.onclose({code: 1000});
};
""" % (W, H)

# The names of the same parts in each window.
WINDOWS = {
    "home": dict(img="#sscreen", kbd="#skbd", leave="#skool-close",
                 msg="#smsg", start="#sstart", stage="#sstage"),
    "connect": dict(img="#screen", kbd="#kbd", leave="#leave",
                    msg="#msg", start="#go", stage="#stage"),
}


@contextlib.contextmanager
def window(name, size=(1280, 800), touch=False, status=None, stored=False, opened=True, **connect):
    status = status or {"signed_in": True, "email": "a@b.c", "skool_connected": stored,
                        "paused": False, "free": None}
    state = {"connect": dict(stored=stored, **connect)}

    def serve(route):
        path = route.request.url.removeprefix(ORIGIN).split("?")[0].split("#")[0]
        if path == "/":
            route.fulfill(content_type="text/html", body=(dashboard.WEB / "index.html").read_text())
        elif path == "/connect":
            route.fulfill(content_type="text/html",
                          body=dashboard._page_connect("a@b.c", **state["connect"]))
        elif path == "/auth/status":
            route.fulfill(content_type="application/json", body=json.dumps(status))
        else:
            route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(viewport={"width": size[0], "height": size[1]},
                                      has_touch=touch, is_mobile=touch)
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=ORIGIN)
            ctx.add_init_script(HARNESS)
            ctx.route("**/*", serve)
            page = ctx.new_page()
            page.state = state
            page.goto(ORIGIN + ("/" if name == "home" else "/connect"))
            w = WINDOWS[name]
            if opened:
                if name == "home":
                    page.click('main a.cta:has-text("Connect Skool")')
                page.click(w["start"])
                page.wait_for_selector(w["stage"], state="visible")
            yield page, w
        finally:
            browser.close()


def sent(page, *kinds):
    return [m for m in page.evaluate("window.__sent") if not kinds or m["type"] in kinds]


def focused(page):
    return "#" + (page.evaluate("document.activeElement && document.activeElement.id") or "")


def is_open(page, w):
    return page.is_visible(w["img"]) and not page.evaluate("window.__closed === true")


# -- 1. a click lands where the picture shows it --------------------------------

DOTS = [(60, 100), (210, 320), (400, 600)]

PAINT = """([w,h,x,y]) => { const c=document.createElement('canvas'); c.width=w; c.height=h;
  const g=c.getContext('2d'); g.fillStyle='#000'; g.fillRect(0,0,w,h);
  g.fillStyle='#0f0'; g.fillRect(x-6,y-6,12,12); return c.toDataURL('image/png').split(',')[1]; }"""

FIND = """async b64 => { const i=new Image(); i.src='data:image/png;base64,'+b64; await i.decode();
  const c=document.createElement('canvas'); c.width=i.width; c.height=i.height;
  const g=c.getContext('2d'); g.drawImage(i,0,0); const d=g.getImageData(0,0,i.width,i.height).data;
  let n=0,sx=0,sy=0; for(let p=0;p<d.length;p+=4){ if(d[p+1]>120&&d[p]<40&&d[p+2]<40){
    const w=d[p+1]/255, k=p/4; n+=w; sx+=w*(k%i.width+.5); sy+=w*(Math.floor(k/i.width)+.5);} }
  return n>4?[sx/n,sy/n]:null; }"""


def _check_clicks(name):
    """Finds green dots on screenshots, the way an eye does, and clicks them.

    The dots tell where the picture really is on the screen. A mouse sits on
    whole pixels, so what counts is the spot of the picture under the middle of
    the pixel clicked."""
    import base64

    worst = 0.0
    for size in SIZES:
        with window(name, size=size, touch=size[0] < 500) as (page, w):
            seen = []
            for x, y in DOTS:
                data = page.evaluate(PAINT, [W, H, x, y])
                page.evaluate("d => window.__ws.onmessage({data: JSON.stringify({type:'frame', data:d})})", data)
                page.wait_for_timeout(120)
                spot = page.evaluate(FIND, base64.b64encode(page.screenshot(scale="css")).decode())
                assert spot, f"{name} {size}: the dot at {x},{y} is not on the screen"
                seen.append(spot)
            for i, dot in enumerate(DOTS):
                pixel = [int(v) for v in seen[i]]
                page.evaluate("window.__sent.length = 0")
                page.mouse.click(*pixel)
                hit = sent(page, "mousePressed")[0]
                for axis, key in enumerate("xy"):
                    a, b = DOTS[0][axis], DOTS[-1][axis]
                    left, right = seen[0][axis], seen[-1][axis]
                    want = a + (pixel[axis] + 0.5 - left) / (right - left) * (b - a)
                    worst = max(worst, abs(hit[key] - want))
                    assert abs(hit[key] - want) <= 1, \
                        f"{name} {size}: click on {dot} arrives at {hit['x']:.1f},{hit['y']:.1f}"
    print(f"    {name}: largest miss {worst:.2f} px")


def test_click_lands_on_the_same_pixel_home():
    _check_clicks("home")


def test_click_lands_on_the_same_pixel_connect():
    _check_clicks("connect")


# -- 2. + 3. typing and pasting --------------------------------------------------

def test_tap_focuses_a_real_input():
    for name in WINDOWS:
        with window(name, size=(390, 844), touch=True) as (page, w):
            page.tap(w["kbd"])
            assert focused(page) == w["kbd"], f"{name}: focus on {focused(page)}, no phone keyboard there"
            assert page.evaluate("document.activeElement.tagName") == "INPUT"
            assert page.get_attribute(w["kbd"], "aria-hidden") is None, "a focusable field must not be hidden"
            page.keyboard.type("hunter2")
            assert "".join(m["text"] for m in sent(page, "insertText")) == "hunter2", name
            assert page.input_value(w["kbd"]) == "", f"{name}: the field kept the text"


def test_paste_by_keyboard():
    for name in WINDOWS:
        with window(name) as (page, w):
            page.evaluate("navigator.clipboard.writeText('geheim1 Ä$')")
            page.click(w["kbd"])
            page.keyboard.press("Control+V")
            page.wait_for_timeout(50)
            assert [m["text"] for m in sent(page, "insertText")] == ["geheim1 Ä$"], name
            assert not sent(page, "keyDown"), f"{name}: a stray key goes along: {sent(page, 'keyDown')}"


def test_no_paste_button():
    """Niklas, 2026-12-30: the phone's own paste menu does it."""
    for name in WINDOWS:
        with window(name, size=(390, 844), touch=True) as (page, w):
            assert page.locator("button:visible", has_text="Paste").count() == 0, name
            page.tap(w["kbd"])
            page.evaluate("""s => { const k=document.querySelector(s); k.value='geheim1';
              k.dispatchEvent(new InputEvent('input',{inputType:'insertFromPaste',bubbles:true})); }""", w["kbd"])
            assert [m["text"] for m in sent(page, "insertText")] == ["geheim1"], name


def test_finger_lands_on_a_real_field():
    """An iPhone opens its keyboard for a field the finger itself landed on, not
    for one a script focused. So: scripts may not focus here, and it must work."""
    for name in WINDOWS:
        with window(name, size=(390, 664), touch=True) as (page, w):
            page.evaluate("HTMLElement.prototype.focus = function () { window.__scripted = true; }; 0")
            b = page.locator(w["img"]).bounding_box()
            for x, y in DOTS:
                at = [b["x"] + x / W * b["width"], b["y"] + y / H * b["height"]]
                under = page.evaluate("p => '#' + document.elementFromPoint(...p).id", at)
                assert under == w["kbd"], f"{name}: the finger lands on {under}"
                page.evaluate("window.__sent.length = 0; document.activeElement.blur()")
                page.touchscreen.tap(*at)
                page.wait_for_timeout(60)
                assert focused(page) == w["kbd"], f"{name}: focus on {focused(page)}"
                assert [m["type"] for m in sent(page)] == ["mousePressed", "mouseReleased"], sent(page)
                hit = sent(page)[0]
                assert abs(hit["x"] - x) <= 2 and abs(hit["y"] - y) <= 2, f"{name}: {hit} for {x},{y}"
            assert not page.evaluate("window.__scripted"), f"{name}: a script moved the focus"


TOUCH = """([s, steps]) => { const k=document.querySelector(s), b=k.getBoundingClientRect();
  for (const [type,x,y] of steps) k.dispatchEvent(new PointerEvent(type,{pointerType:'touch',
    bubbles:true, buttons:1, clientX:b.x+x, clientY:b.y+y})); }"""


def test_finger_moving_the_page_presses_nothing():
    for name in WINDOWS:
        with window(name, size=(390, 664), touch=True) as (page, w):
            page.evaluate(TOUCH, [w["kbd"], [["pointerdown", 90, 90], ["pointermove", 91, 80], ["pointercancel", 0, 0]]])
            page.wait_for_timeout(450)
            assert not sent(page), f"{name}: {sent(page)}"
            page.evaluate(TOUCH, [w["kbd"], [["pointerdown", 90, 90]]])
            page.wait_for_timeout(450)  # a long press picks the Skool field, then the paste menu comes
            page.evaluate(TOUCH, [w["kbd"], [["pointercancel", 90, 90]]])
            assert [m["type"] for m in sent(page)] == ["mousePressed", "mouseReleased"], name


def test_phone_shows_skool_large():
    for name in WINDOWS:
        with window(name, size=(390, 664), touch=True) as (page, w):
            assert page.locator(w["img"]).bounding_box()["width"] >= 370, name
            assert not page.locator(".login-bar").is_visible(), f"{name}: no Esc key on a phone"
            assert page.locator(w["leave"]).is_visible() and page.locator(w["msg"]).is_visible(), name


def test_altgr_characters_and_accents_arrive_once():
    """German keyboards type @ with AltGr, which Windows reports as Ctrl+Alt."""
    for name in WINDOWS:
        with window(name) as (page, w):
            page.click(w["kbd"])
            stopped = page.evaluate("""s => { const k=document.querySelector(s);
              const go=o=>!k.dispatchEvent(new KeyboardEvent('keydown',Object.assign({bubbles:true,cancelable:true},o)));
              return [go({key:'@',ctrlKey:true,altKey:true}), go({key:'Dead'}), go({key:'F5'}), go({key:'Shift'})]; }""", w["kbd"])
            assert stopped == [False] * 4, f"{name}: the page swallows @, accents, F5 or Shift: {stopped}"
            assert not sent(page, "keyDown"), name


def test_shift_tab_goes_backwards_in_skool():
    for name in WINDOWS:
        with window(name) as (page, w):
            page.click(w["kbd"])
            page.keyboard.press("Shift+Tab")
            tab = [m for m in sent(page, "keyDown") if m["key"] == "Tab"]
            assert tab and tab[0].get("modifiers") == 8, f"{name}: {tab}"


# -- 4. only X or Esc outside the picture close it -------------------------------

def test_click_beside_the_window_keeps_it():
    for name in WINDOWS:
        with window(name) as (page, w):
            page.mouse.click(5, 400)
            page.mouse.click(1275, 795)
            assert is_open(page, w), f"{name}: a click beside it ended the login"
            assert not sent(page, "bye")


def test_x_ends_the_login_and_returns_focus():
    for name in WINDOWS:
        with window(name) as (page, w):
            page.click(w["kbd"])
            page.click(w["leave"])
            page.wait_for_timeout(100)
            assert not page.is_visible(w["img"]), name
            assert sent(page)[-1]["type"] == "bye", f"{name}: the server is not told"
            assert page.evaluate("window.__closed"), name
            back = page.evaluate("document.activeElement.textContent")
            assert re.search("Connect Skool|Log in to Skool", back), f"{name}: focus is on {back!r}"
            assert page.evaluate("document.activeElement.getClientRects().length > 0"), name


def test_login_can_start_again_after_x():
    for name in WINDOWS:
        with window(name) as (page, w):
            page.click(w["leave"])
            page.wait_for_timeout(100)
            page.evaluate("window.__closed = false")
            if name == "home":
                page.click('main a.cta:has-text("Connect Skool")')
            page.click(w["start"])
            page.wait_for_selector(w["stage"], state="visible")
            assert is_open(page, w), name


# -- 5. no keyboard trap ----------------------------------------------------------

def test_keyboard_gets_out_and_back_in():
    for name in WINDOWS:
        with window(name) as (page, w):
            assert focused(page) == w["kbd"], f"{name}: the login starts focused"
            page.keyboard.press("Escape")
            assert focused(page) == w["leave"], f"{name}: Esc leads to {focused(page)}"
            assert is_open(page, w), f"{name}: Esc inside the picture must not end the login"
            assert not [m for m in sent(page, "keyDown") if m["key"] == "Escape"]
            seen = []
            for _ in range(4):
                page.keyboard.press("Tab")
                seen.append(focused(page))
                if seen[-1] == w["kbd"]:
                    break
            assert seen[-1] == w["kbd"], f"{name}: no way back into the picture: {seen}"
            page.keyboard.press("Escape")
            page.keyboard.press("Escape")
            page.wait_for_timeout(100)
            assert not page.is_visible(w["img"]) and sent(page)[-1]["type"] == "bye", name


def test_the_way_out_is_written_down():
    for name in WINDOWS:
        with window(name) as (page, w):
            text = page.inner_text(".modal-card" if name == "home" else ".card:has(#stage)")
            assert "Esc" in text, name
            assert page.get_attribute(w["leave"], "aria-label"), name


def test_focus_stays_in_the_landing_page_window():
    with window("home") as (page, w):
        page.keyboard.press("Escape")
        for step in ("Shift+Tab",) * 4:
            page.keyboard.press(step)
            where = page.evaluate("""() => { const a=document.activeElement;
              return a===document.body || !!a.closest('#skool-modal'); }""")
            assert where, "focus left the open window for the page behind it"
            if focused(page) == w["kbd"]:
                page.keyboard.press("Escape")


def test_status_line_speaks():
    for name in WINDOWS:
        with window(name) as (page, w):
            assert page.get_attribute(w["msg"], "role") == "status", name


def test_picture_fits_the_screen():
    for name in WINDOWS:
        for size in SIZES:
            with window(name, size=size, touch=size[0] < 500) as (page, w):
                b = page.locator(w["img"]).bounding_box()
                assert b["y"] >= 0 and b["y"] + b["height"] <= size[1] + 0.5, f"{name} {size}: {b}"
                assert abs(b["width"] / b["height"] - W / H) < 0.01, f"{name} {size}: distorted {b}"
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{name} {size}"


# -- 6. + 7. after the login -------------------------------------------------------

def big_buttons(page):
    page.wait_for_timeout(300)  # the colour fades over 0.2 s
    return page.evaluate("""c => [...document.querySelectorAll('button,a')]
      .filter(e => e.getClientRects().length && getComputedStyle(e).backgroundColor === c)
      .map(e => e.textContent.trim())""", PRIMARY)


def test_done_leads_to_the_next_step_and_reload_keeps_it():
    for name in WINDOWS:
        with window(name) as (page, w):
            page.state["connect"].update(stored=True, skool="Ada L.")
            page.evaluate("""window.__ws.onmessage({data: JSON.stringify(
                {type:'done', skool:'Ada L.', mismatch:true})})""")
            page.wait_for_selector("#copy-address", timeout=5000)
            for _ in range(2):  # just connected, then after a reload
                assert page.url == ORIGIN + "/connect", page.url
                assert page.inner_text("#connected") == "\u2713 Connected as Ada L.", name
                assert big_buttons(page) == ["Copy the address"], f"{name}: {big_buttons(page)}"
                assert ADDRESS in page.inner_text(".shell") and QUESTION in page.inner_text(".shell")
                assert "Premium" not in page.inner_text(".shell"), "buying is not the next step"
                page.reload()


def test_copy_address_then_question():
    with window("connect", stored=True, opened=False, skool="Ada L.") as (page, w):
        page.click("#copy-address")
        page.wait_for_timeout(50)
        assert page.evaluate("navigator.clipboard.readText()") == ADDRESS
        assert big_buttons(page) == ["Copy the question"], big_buttons(page)
        page.reload()
        assert big_buttons(page) == ["Copy the question"], "a reload must keep the step"
        page.click("#copy-question")
        page.wait_for_timeout(50)
        assert page.evaluate("navigator.clipboard.readText()") == QUESTION


def test_ai_already_used_goes_straight_to_the_question():
    free = {"used": 7, "limit": 25, "resets_on_text": "January 1", "used_up": False}
    with window("connect", stored=True, opened=False, free=free) as (page, w):
        assert big_buttons(page) == ["Copy the question"], big_buttons(page)
        assert "7 of 25" in page.inner_text(".shell")


def test_delete_keeps_its_distance():
    for size in SIZES:
        with window("connect", size=size, stored=True, opened=False) as (page, w):
            d = page.locator("#del").bounding_box()
            for sel in ("#copy-address", "#copy-question", "#go"):
                b = page.locator(sel).bounding_box()
                gap = max(d["y"] - b["y"] - b["height"], d["x"] - b["x"] - b["width"])
                assert gap >= 32, f"{size}: {gap:.0f} px between {sel} and delete"


def test_landing_page_points_connected_people_to_the_next_step():
    with window("home", stored=True, opened=False) as (page, w):
        page.wait_for_selector('main a.cta[href="/connect"]')
        assert "Connected" in page.inner_text("main") or "connected" in page.inner_text("main")
        assert not [b for b in big_buttons(page) if "Premium" in b], big_buttons(page)
    status = {"signed_in": False, "skool_connected": False, "paused": False}
    with window("home", status=status, opened=False) as (page, w):
        assert "Get Premium on Skool" in big_buttons(page), "strangers see the page as before"


def test_chatgpt_condition_stands_before_the_click():
    with window("home", opened=False, status={"signed_in": False}) as (page, w):
        for must in ("Business", "Enterprise", "Edu", "Pro", "Plus is unconfirmed", "browser"):
            assert must in page.inner_text("main .works-line"), must
    with window("connect", opened=False) as (page, w):
        text = page.inner_text(".card:has(#go)")
        assert all(m in text for m in ("Business", "Enterprise", "Edu", "Pro", "Plus is unconfirmed", "browser")), text


# -- 8. true sentences, no film ----------------------------------------------------

def test_landing_page_has_no_film():
    raw = (dashboard.WEB / "index.html").read_text()
    for gone in ("<video", "header-loop", "header-poster", "bg-veil", "bgv-"):
        assert gone not in raw, gone


def test_password_and_yes_sentences_are_true():
    home = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", (dashboard.WEB / "index.html").read_text())).replace("&rsquo;", "'")
    page = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", dashboard._page_connect("a@b.c", stored=False)))
    for text in (home, page):
        assert "passes through my server and is never stored" in text
        assert "I keep the login session, so your AI stays connected. Disconnect deletes it." in text
        for wrong in ("stays with Skool", "goes only to Skool", "nowhere else", "I keep only"):
            assert wrong not in text, wrong
    assert "the server refuses to send before a draft exists" in home
    assert "keep its approval prompt on" in home
    assert not re.search(r"waits for your yes|without your explicit yes", home)


def test_address_is_always_shown_with_https():
    for name in WINDOWS:
        for stored in (False, True):
            with window(name, size=(390, 844), touch=True, stored=stored, opened=False) as (page, w):
                page.wait_for_timeout(100)
                bare = re.findall(r"(?<![/.@\w])(?:mcp\.)?catknows\.app\S*", page.inner_text("body"))
                assert not bare, f"{name}: {bare}"
                spot = "#copy-mcp" if name == "home" else "#address" if stored else None
                if not spot:
                    continue
                assert ADDRESS in page.inner_text(spot)
                assert page.evaluate("""s => { const e=document.querySelector(s), r=e.getBoundingClientRect();
                  return e.scrollWidth<=e.clientWidth+1 && r.left>=0 && r.right<=innerWidth
                    && document.documentElement.scrollWidth<=innerWidth; }""", spot), f"{name}: cut off at 390 px"
                if name == "home":
                    page.tap(spot)
                    page.wait_for_timeout(50)
                    assert page.evaluate("navigator.clipboard.readText()") == ADDRESS


def test_both_windows_run_the_same_code():
    """Two pages, one behaviour: the block is a copy, so it must stay one."""
    cut = lambda t: re.sub(r"\n\s*", "\n", re.search(  # noqa: E731
        r"/\* login-window:begin.*?login-window:end \*/", t, re.S)[0])
    assert cut((dashboard.WEB / "index.html").read_text()) == cut(
        Path(dashboard.__file__).read_text()), "change both copies"


if __name__ == "__main__":
    from login_test_site import run_all

    run_all(globals())
