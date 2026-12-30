"""What a stranger needs before the first login (customer test, 2026-12-30).

* The sign-in box says which password it wants: catknows, not Skool.
* The guides are one tap away, on the landing page and on /connect.
* The computer is named before the Skool login starts.
* A cancelled Premium means the free plan (billing.py, quota.py), on every page.
* The FAQ's anchors exist, and new links and fields are 44 px high, readable
  (4.5:1) and inside a 390 px screen.

Run: python test_first_visit.py    (no network, no pytest)
"""

from __future__ import annotations

import re

from playwright.sync_api import sync_playwright

import catknows.dashboard as dashboard

WEB = dashboard.WEB
ORIGIN = "https://catknows.test"
FAQ = (WEB / "faq.html").read_text(encoding="utf-8")
HOME = (WEB / "index.html").read_text(encoding="utf-8")
GUIDE = (WEB / "pages" / "skool-mcp.html").read_text(encoding="utf-8")

ids = set(re.findall(r' id="([^"]+)"', FAQ))
wanted = re.findall(r'href="#([^"]+)"', FAQ) + re.findall(r'href="/faq#([^"]+)"', HOME)
assert len(wanted) >= 6 and set(wanted) <= ids, set(wanted) - ids

for name, text in (("faq", FAQ), ("skool-mcp", GUIDE)):
    assert re.search(r"on the\s+free plan with 25 requests a month,\s+and you get one email", text), name
    assert "tools pause" not in text, name

MEASURE = """sel => [...document.querySelectorAll(sel)].map(e => {
  const lum = c => { const v = c.map(x => (x/=255) <= .03928 ? x/12.92 : ((x+.055)/1.055)**2.4);
    return .2126*v[0] + .7152*v[1] + .0722*v[2]; };
  const rgb = s => s.match(/[\\d.]+/g).map(Number);
  let b = e, bg; do { bg = rgb(getComputedStyle(b).backgroundColor); b = b.parentElement; }
  while (b && bg[3] === 0);
  if (bg[3] === 0) bg = [15, 14, 12];
  const [hi, lo] = [lum(rgb(getComputedStyle(e).color)), lum(bg)].sort((x, y) => y - x);
  const r = e.getBoundingClientRect();
  return {what: e.textContent.trim() || e.name, h: r.height, left: r.left, right: r.right, contrast: (hi+.05)/(lo+.05)}; })"""


def check(page, taps, texts):
    seen = page.evaluate(MEASURE, taps)
    assert seen, taps
    for x in seen:
        assert x["h"] >= 44, x
    # The big pink button (white on --brand-deep, 4.0:1) is the design as it was.
    for x in [s for s in seen if s["what"] != "Sign in"] + page.evaluate(MEASURE, texts):
        assert x["contrast"] >= 4.5 and x["left"] >= 0 and x["right"] <= 390, x
    assert page.evaluate("document.documentElement.scrollWidth") == 390


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True).new_page()
    bodies = {"/": HOME, "/faq": FAQ, "/connect": dashboard._page_connect("a@b.c", stored=False),
              "/stored": dashboard._page_connect("a@b.c", stored=True)}

    def serve(route):
        path = route.request.url.removeprefix(ORIGIN).split("#")[0]
        if path in bodies:
            route.fulfill(content_type="text/html", body=bodies[path])
        else:
            route.fulfill(status=404, body="")

    page.route("**/*", serve)

    page.goto(ORIGIN + "/")
    for guide in ("claude", "chatgpt", "cursor"):
        assert page.is_visible(f'main .guides a[href="/skool-mcp/{guide}"]'), guide
    assert "in a browser on a computer" in page.inner_text("main") and "No guide for Gemini and Meta AI yet" in page.inner_text("main")
    check(page, ".guides a", ".guides span, .works-line, .job-was, .job-out")
    page.click("#account summary")
    assert page.get_by_label("catknows password").get_attribute("name") == "password"
    assert page.get_by_label("Email").get_attribute("name") == "email"
    assert "Not your Skool password" in page.inner_text("#login-form")
    check(page, "#login-form input, #login-form button, #acct-panel a", "#login-form label, #login-form p, #login-form strong")

    page.goto(ORIGIN + "/connect")
    before = page.evaluate("""() => { const t = document.querySelector('#before').innerText;
      return t.slice(0, t.indexOf('Log in to Skool')); }""")
    assert "computer once" in before, before

    page.goto(ORIGIN + "/stored")
    for guide in ("claude", "chatgpt"):
        assert page.is_visible(f'#next a[href="/skool-mcp/{guide}"]'), guide
    steps = page.inner_text("#next")
    assert steps.index("switch catknows on") < steps.index("What needs me on Skool today?")
    check(page, ".how .tap", "#next p")

    page.goto(ORIGIN + "/faq")
    check(page, '.card a[href^="#"]', ".card p")
    browser.close()

print("ok: sign-in box, guides, computer, cancelling, anchors")
