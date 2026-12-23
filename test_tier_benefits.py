"""Self-check: tier benefits are replaced on one active tier, checked and read back.

Skool's pricing form saves the lines of a paid tier with
PUT /groups/{gid}/membership-products/{product_id} {"benefits": ...} and those
of the free tier with PUT /groups/{gid} {"free_benefits": ...} (docs/API.md
§6.5c). The paid call with the lines as a list is verified live (2026-12-20);
the free one is Skool's general group update and not yet verified live, so the
tool compares the community before and after it. `SkoolClient.BENEFITS_WIRE`
switches the line form in one place, and the tool reads the tier back after
the write; a failed read-back is reported, never raised.
Lines travel as Skool stores them: each ends in "\n", some in "\n\n" (an empty
line after it on the card), and that ending must survive a round trip.

Run: python test_tier_benefits.py    (no network, no pytest)
"""

import copy
import json
import os
import subprocess
import sys

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tool only exists with this

from catknows import normalize
from catknows.client import SkoolClient

SLUG = "some-group"
GID = "g1"
PREMIUM, VIP, OLD_PREMIUM = "p-prem", "p-vip", "p-prem-old"
NEW = ["🎓 A course for members", "Second line"]
NEW_STORED = [line + "\n" for line in NEW]


def _about(model=3):
    """An about payload like Skool's: lines stored as a JSON string, each ending in \\n."""
    return {"pageProps": {
        "currentGroup": {"id": GID, "name": SLUG, "metadata": {
            "membershipModel": model, "displayName": "Some Group", "privacy": 1,
            "description": "About us.",
            "freeBenefits": json.dumps(["The community.\n", "Ask us.\n"]),
        }},
        "groupMembershipProducts": [
            {"id": OLD_PREMIUM, "tier": "premium", "activatedAt": "2026-01-01T00:00:00Z",
             "deactivatedAt": "2026-06-01T00:00:00Z",
             "metadata": {"benefits": json.dumps(["old price\n"])}},
            {"id": PREMIUM, "tier": "premium", "activatedAt": "2026-06-01T00:00:00Z",
             "deactivatedAt": None, "monthlyBpId": "bp-m", "annualBpId": "bp-y",
             "metadata": {"benefits": json.dumps(["Hosted.\n", "$7 a month.\n"])}},
            {"id": VIP, "tier": "vip", "activatedAt": "2026-06-01T00:00:00Z",
             "metadata": {"benefits": json.dumps(["Support.\n"])}},
        ],
    }}


class _FakeHTTP:
    """Serves the about page and the group; a benefits write lands in the page
    the way Skool would store it (a JSON string), unless write_sticks is False."""

    def __init__(self, about, *, write_sticks=True, archived=False, strip_endings=False,
                 read_back_fails=None, drift=None):
        self.about, self.write_sticks, self.archived = about, write_sticks, archived
        self.strip_endings, self.read_back_fails, self.drift = strip_endings, read_back_fails, drift
        self.gets, self.writes = [], []

    def get_next(self, q, slug):
        self.gets.append(q)
        if self.writes and self.read_back_fails:
            raise self.read_back_fails
        return copy.deepcopy(self.about)

    def get_api2(self, q):
        self.gets.append(q)
        return {"id": GID, "archived": self.archived}

    def put_api2(self, path, body):
        self.writes.append((path, body))
        if not self.write_sticks:
            return {}
        pp = self.about["pageProps"]
        if self.drift:  # Skool reset other fields of the community too
            pp["currentGroup"]["metadata"].update(self.drift)
        value = body.get("benefits", body.get("free_benefits"))
        if self.strip_endings:
            value = [v.rstrip("\n") for v in value]
        stored = value if isinstance(value, str) else json.dumps(value)
        if "free_benefits" in body:
            pp["currentGroup"]["metadata"]["freeBenefits"] = stored
        for p in pp["groupMembershipProducts"]:
            if path.endswith(f"/membership-products/{p['id']}"):
                p["metadata"]["benefits"] = stored
        return {}

    post_api2 = delete_api2 = None  # nothing else may be written


def _client(model=3, **kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP(_about(model), **kw)
    return c


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _set(c, *args, **kw):
    import catknows.mcp_server as m
    old = m._get_client
    m._get_client = lambda: c
    try:
        return _fn(m.set_tier_benefits)(SLUG, *args, **kw)
    finally:
        m._get_client = old


def _refused(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("not refused")


def test_limits_are_skool_s():
    ok = ["x" * 88] * 6
    assert SkoolClient.check_tier_benefits(ok) == [line + "\n" for line in ok]
    assert SkoolClient.check_tier_benefits([]) == [], "an empty tier is allowed"
    # an emoji is 2 UTF-16 units, as JavaScript counts it
    assert SkoolClient.benefit_length("🎓") == 2 and SkoolClient.benefit_length("ü") == 1
    assert SkoolClient.check_tier_benefits(["🎓" + "x" * 86]) == ["🎓" + "x" * 86 + "\n"]
    _refused(lambda: SkoolClient.check_tier_benefits(["🎓" + "x" * 87]))
    _refused(lambda: SkoolClient.check_tier_benefits(["x" * 89]))
    _refused(lambda: SkoolClient.check_tier_benefits(["a"] * 7))
    _refused(lambda: SkoolClient.check_tier_benefits(["a", "  "]))
    _refused(lambda: SkoolClient.check_tier_benefits(["a\nb"]))
    _refused(lambda: SkoolClient.check_tier_benefits("one line"))
    _refused(lambda: SkoolClient.check_tier_benefits([3]))
    _refused(lambda: SkoolClient.check_tier_benefits(["\n\n"]))
    # control characters and broken text, wherever they sit in the line
    for bad in ("a\x00", "a\tb", "\x1b[31mred", "a\u2028b", "a\u2029", "a\x0b", "a\x7f",
                "a\x85", "a\r\n", "\ud800", " a\t"):
        _refused(lambda: SkoolClient.check_tier_benefits([bad]))
    # at most two newlines at the end: "\n" ends the line, "\n\n" adds one empty line
    _refused(lambda: SkoolClient.check_tier_benefits(["x\n\n\n"]))
    _refused(lambda: SkoolClient.check_tier_benefits(["x" + "\n" * 500]))
    assert SkoolClient.check_tier_benefits(["Zero\u200bwidth"]) == ["Zero\u200bwidth\n"], \
        "only control characters are refused, not every invisible one"
    # trailing newlines do not count against the 88, and they stay: "\n\n" is
    # an empty line after the text on the card
    assert SkoolClient.check_tier_benefits([" " + "x" * 88 + "\n"]) == ["x" * 88 + "\n"]
    assert SkoolClient.check_tier_benefits(["It stays free. \n\n"]) == ["It stays free.\n\n"]


def test_the_wire_form_switches_in_one_place():
    assert SkoolClient.BENEFITS_WIRE == "list", "the default form is a list"
    assert SkoolClient.benefits_wire(["a\n", "ü\n\n"]) == ["a\n", "ü\n\n"]
    old = SkoolClient.BENEFITS_WIRE
    try:
        SkoolClient.BENEFITS_WIRE = "json"
        assert SkoolClient.benefits_wire(["a\n", "ü\n"]) == '["a\\n", "ü\\n"]'
        c = _client()
        c.set_tier_benefits(SLUG, "vip", ["a"], product_id=VIP)
        assert c.http.writes == [(f"/groups/{GID}/membership-products/{VIP}",
                                  {"benefits": '["a\\n"]'})], c.http.writes
        SkoolClient.BENEFITS_WIRE = "xml"
        _refused(lambda: SkoolClient.benefits_wire(["a"]))
    finally:
        SkoolClient.BENEFITS_WIRE = old


def test_the_client_refuses_before_sending():
    c = _client()
    _refused(lambda: c.set_tier_benefits(SLUG, "gold", ["a"], product_id=VIP))
    _refused(lambda: c.set_tier_benefits(SLUG, "vip", ["a"]))  # paid tier needs a product
    _refused(lambda: c.set_tier_benefits(SLUG, "free", ["a"], product_id=VIP))
    _refused(lambda: c.set_tier_benefits(SLUG, "vip", ["a"] * 7, product_id=VIP))
    _refused(lambda: c.set_tier_benefits(SLUG, "vip", ["a"], product_id=".."))
    assert c.http.writes == [], c.http.writes
    archived = _client(archived=True)
    _refused(lambda: archived.set_tier_benefits(SLUG, "vip", ["a"], product_id=VIP))
    assert archived.http.writes == [], "an archived community is not written to"


def test_the_active_product_is_found():
    about = _about()
    assert normalize.tier_benefits(about, "premium") == {
        "tier": "premium", "product_id": PREMIUM, "benefits": ["Hosted.\n", "$7 a month.\n"]}
    assert normalize.tier_benefits(about, "free") == {
        "tier": "free", "product_id": "", "benefits": ["The community.\n", "Ask us.\n"]}
    for tier, why in (("standard", "no active standard tier"),):
        try:
            normalize.tier_benefits(about, tier)
        except ValueError as e:
            assert why in str(e), e
        else:
            raise AssertionError(f"{tier} was found")
    # only a switched-off product: not found, and said so
    off = _about()
    off["pageProps"]["groupMembershipProducts"] = off["pageProps"]["groupMembershipProducts"][:1]
    try:
        normalize.tier_benefits(off, "premium")
    except ValueError as e:
        assert "1 switched off" in str(e), e
    else:
        raise AssertionError("a switched-off product was picked")
    # two active products of one tier: no guessing
    two = _about()
    two["pageProps"]["groupMembershipProducts"][0]["deactivatedAt"] = ""
    try:
        normalize.tier_benefits(two, "premium")
    except ValueError as e:
        assert "2 active" in str(e), e
    else:
        raise AssertionError("one of two active products was guessed")
    # a "tiers" community carries freeBenefits as a leftover: no free tier there
    try:
        normalize.tier_benefits(_about(model=4), "free")
    except ValueError as e:
        assert "no free tier" in str(e), e
    else:
        raise AssertionError("the leftover freeBenefits of a tiers community was used")


def test_about_shows_the_free_tier():
    ap = normalize.about_pricing(_about())
    assert [(t["tier"], t["active"]) for t in ap["tiers"]] == [
        ("premium", False), ("premium", True), ("vip", True), ("free", True)], ap["tiers"]
    # the paid entries keep their old shape (Skool's lines as stored)
    assert ap["tiers"][1]["benefits"] == ["Hosted.\n", "$7 a month.\n"], ap["tiers"][1]
    assert ap["tiers"][-1]["benefits"] == ["The community.\n", "Ask us.\n"], ap["tiers"][-1]
    assert [t["tier"] for t in normalize.about_pricing(_about(model=4))["tiers"]] == \
        ["premium", "premium", "vip"], "no free entry for a tiers community"
    import catknows.mcp_server as m
    old = m._get_client
    m._get_client = lambda: _client()
    try:
        out = _fn(m.get_community_about)(SLUG)
    finally:
        m._get_client = old
    assert out["tiers"][-1]["tier"] == "free", out["tiers"]


def test_the_draft_changes_nothing():
    c = _client()
    out = _set(c, "premium", NEW)
    assert "DRAFT" in out["status"] and c.http.writes == [], out
    would = out["would_set_benefits"]
    assert would["benefits_now"] == ["Hosted.\n", "$7 a month.\n"], would
    assert would["benefits_new"] == NEW_STORED and would["tier"] == "premium", would
    assert "not_verified" not in out, "the paid call is verified live"
    assert "before_you_show_this" in out, "public text: the humanizer pass applies"
    assert c.http.about == _about(), "the page is as it was"
    free = _set(c, "free", NEW)
    assert "DRAFT" in free["status"] and c.http.writes == [], free
    assert "general group update" in free["not_verified"], free


def test_confirm_sends_exactly_one_put_and_reads_back():
    c = _client()
    out = _set(c, "premium", NEW, confirm=True)
    assert c.http.writes == [(f"/groups/{GID}/membership-products/{PREMIUM}",
                              {"benefits": ["🎓 A course for members\n", "Second line\n"]})], \
        c.http.writes
    assert out["status"] == "benefits set", out
    assert out["benefits_read_back"] == NEW_STORED, out
    assert out["benefits_now"] == ["Hosted.\n", "$7 a month.\n"], out
    # the switched-off product of the same tier was not touched
    old = c.http.about["pageProps"]["groupMembershipProducts"][0]
    assert old["metadata"]["benefits"] == json.dumps(["old price\n"]), old


def test_the_free_tier_goes_to_the_group():
    c = _client()
    out = _set(c, "free", ["Everything free."], confirm=True)
    assert c.http.writes == [(f"/groups/{GID}", {"free_benefits": ["Everything free.\n"]})], \
        c.http.writes
    assert out["status"] == "benefits set", out
    assert out["benefits_read_back"] == ["Everything free.\n"], out
    assert "group_changes" not in out, out
    paid = _client(model=4)
    out = _set(paid, "free", ["x"], confirm=True)
    assert "REFUSED" in out["status"] and "no free tier" in out["status"], out
    assert paid.http.writes == []


def test_a_write_skool_does_not_show_is_not_called_done():
    c = _client(write_sticks=False)
    out = _set(c, "vip", NEW, confirm=True)
    assert len(c.http.writes) == 1 and "NOT CONFIRMED" in out["status"], out
    assert out["benefits_read_back"] == ["Support.\n"], out


def test_nothing_is_sent_without_a_reason():
    c = _client()
    out = _set(c, "premium", ["Hosted.", "$7 a month."], confirm=True)
    assert out["status"].startswith("unchanged") and c.http.writes == [], out
    out = _set(c, "standard", NEW, confirm=True)
    assert "REFUSED" in out["status"] and "no active standard" in out["status"], out
    asked = len(c.http.gets)
    for tier, lines in (("gold", NEW), ("vip", ["a"] * 7), ("vip", ["x" * 89]), ("vip", "one")):
        out = _set(c, tier, lines, confirm=True)
        assert "REFUSED" in out["status"], out
    assert len(c.http.gets) == asked, "a wrong tier or line costs no request"
    assert c.http.writes == [], c.http.writes
    off = _client()
    off.http.about["pageProps"]["groupMembershipProducts"].pop(1)
    out = _set(off, "premium", NEW, confirm=True)
    assert "REFUSED" in out["status"] and "switched off" in out["status"], out
    assert off.http.writes == [], "a switched-off product is never written"


def test_an_empty_line_after_a_benefit_survives():
    c = _client()
    lines = ["Hosted.", "🔒 Made your account before 18 November 2026? It stays free.\n\n",
             "☕ Solo project."]
    out = _set(c, "premium", lines, confirm=True)
    sent = c.http.writes[0][1]["benefits"]
    assert sent == ["Hosted.\n", "🔒 Made your account before 18 November 2026? It stays free.\n\n",
                    "☕ Solo project.\n"], sent
    assert out["status"] == "benefits set", out
    # read back and sent again unchanged: nothing goes out
    again = _set(c, "premium", out["benefits_read_back"], confirm=True)
    assert again["status"].startswith("unchanged") and len(c.http.writes) == 1, again
    # the lines without their "\n" are the same lines too
    same = _set(c, "vip", ["Support."], confirm=True)
    assert same["status"].startswith("unchanged"), same


def test_other_line_endings_are_named():
    c = _client(strip_endings=True)
    out = _set(c, "vip", NEW, confirm=True)
    assert "other line endings" in out["status"], out
    assert out["benefits_read_back"] == NEW, out


def test_a_free_write_that_changes_the_group_says_so():
    c = _client(drift={"displayName": "", "membershipModel": 1, "privacy": 0})
    out = _set(c, "free", ["Everything free."], confirm=True)
    assert len(c.http.writes) == 1, c.http.writes
    assert out["status"].startswith("SENT, CHECK GROUP"), out
    assert out["group_changes"] == {
        "displayName": {"before": "Some Group", "after": ""},
        "membershipModel": {"before": 3, "after": 1},
        "privacy": {"before": 1, "after": 0},
    }, out["group_changes"]
    # a product's billing id that moves is a change too
    before = _about()
    after = _about()
    after["pageProps"]["groupMembershipProducts"][1]["monthlyBpId"] = "bp-new"
    assert list(normalize.group_changes(before, after)) == ["products"]
    # benefit lines are what changes: they never count
    after = _about()
    after["pageProps"]["currentGroup"]["metadata"]["freeBenefits"] = "[]"
    after["pageProps"]["groupMembershipProducts"][2]["metadata"]["benefits"] = "[]"
    assert normalize.group_changes(before, after) == {}


def test_a_failed_read_back_is_reported_not_raised():
    from catknows.http import SkoolHTTPError, SkoolSecurityChallenge
    for error in (SkoolHTTPError("HTTP 500 on /about", 500), ConnectionError("network down"),
                  KeyError("pageProps")):
        c = _client(read_back_fails=error)
        out = _set(c, "vip", NEW, confirm=True)
        assert len(c.http.writes) == 1, "the write went out"
        assert out["status"].startswith("SENT, NOT CONFIRMED — reading back failed"), out
        assert type(error).__name__ in out["status"] and out["benefits_read_back"] is None, out
    # Skool's security question is never swallowed (docs/GUARDRAILS.md §6)
    c = _client(read_back_fails=SkoolSecurityChallenge("AUTH-SEC-501", "GET", "/about"))
    try:
        _set(c, "vip", NEW, confirm=True)
    except SkoolSecurityChallenge:
        pass
    else:
        raise AssertionError("the security question was swallowed")


def test_an_archived_community_stops_at_the_tool():
    c = _client(archived=True)
    out = _set(c, "vip", NEW)
    assert "DRAFT" in out["status"], "archived communities stay readable: the draft works"
    for tier in ("vip", "free"):
        try:
            _set(c, tier, NEW, confirm=True)
        except ValueError as e:
            assert "archived" in str(e), e
        else:
            raise AssertionError(f"{tier}: an archived community was written to")
    assert c.http.writes == [], c.http.writes


def test_the_tool_is_annotated():
    import catknows.mcp_server as m
    assert "set_tier_benefits" in m._DESTRUCTIVE and "set_tier_benefits" not in m._READ_ONLY


def test_without_the_write_switch_there_is_no_tool():
    env = dict(os.environ, CATKNOWS_ALLOW_WRITE="0")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [os.path.dirname(os.path.abspath(__file__)),
                                                      env.get("PYTHONPATH", "")]))
    code = ("import asyncio; from catknows import mcp_server as m; "
            "names = {t.name for t in asyncio.run(m.mcp.list_tools())}; "
            "print('set_tier_benefits' in names, 'get_community_about' in names)")
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]
    assert done.stdout.split() == ["False", "True"], done.stdout


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("all green")
