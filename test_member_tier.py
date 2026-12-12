"""Self-check: a tier is given to one looked-up member, never to one who pays.

The member window's "(change)" menu sends POST /members/{member.id}/tier-overrides
with {"tier": ...} (docs/API.md §6.5a, read from Skool's page code 2026-12-12,
not yet watched live). Skool takes that call for ANY member, so the tool looks
the member up in the member list first and refuses one who pays.

Run: python test_member_tier.py    (no network, no pytest)
"""

import json
import os

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tool only exists with this

from catknows import normalize
from catknows.client import SkoolClient

SLUG = "some-group"

PAID = {"currency": "usd", "amount": 700, "recurring_interval": "month",
        "model": "freemium", "tier": "premium"}
GIFT = {"amount": 0, "currency": "USD", "tier": "premium"}


def _user(i, name, *, mmbp=None, product=""):
    member = {"id": f"m{i}", "role": "member", "userId": f"u{i}", "groupId": "g",
              "metadata": {"mmbp": json.dumps(mmbp)} if mmbp else {}}
    if product:
        member["billingProductId"] = product
    return {"id": f"u{i}", "name": name, "firstName": name.title(), "lastName": "X",
            "email": f"{name}@example.com", "metadata": {}, "member": member}


def _members():
    return [_user(1, "anna"), _user(2, "bob", mmbp=PAID, product="prod_1"),
            _user(3, "cleo", mmbp=GIFT)]


class _FakeHTTP:
    """Serves the member list; a tier write lands in it like Skool's page does it."""

    def __init__(self, users, *, is_admin=True, write_sticks=True):
        self.users, self.is_admin, self.write_sticks = users, is_admin, write_sticks
        self.gets, self.writes = [], []

    def get_next(self, q, slug):
        self.gets.append(q)
        return {"pageProps": {"users": self.users, "total": len(self.users),
                              "totalPages": 1 if self.is_admin else 3,
                              "isAdmin": self.is_admin}}

    def post_api2(self, path, body):
        self.writes.append((path, body))
        if self.write_sticks:
            for u in self.users:
                if path == f"/members/{u['member']['id']}/tier-overrides":
                    u["member"]["metadata"]["mmbp"] = json.dumps(
                        {"amount": 0, "currency": "USD", "tier": body["tier"]})
        return {}


def _client(**kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP(_members(), **kw)
    return c


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _set(c, *args, **kw):
    import catknows.mcp_server as m
    old = m._get_client
    m._get_client = lambda: c
    try:
        return _fn(m.set_member_tier)(SLUG, *args, **kw)
    finally:
        m._get_client = old


def test_gift_and_payment_are_told_apart():
    anna, bob, cleo = _members()
    assert normalize.member_tier(anna) == {"tier": "standard", "pays": False}
    assert normalize.member_tier(bob) == {"tier": "premium", "pays": True}
    assert normalize.member_tier(cleo) == {"tier": "premium", "pays": False}
    # one sign of a payment is enough, and a broken blob is not "free"
    assert normalize.member_tier(_user(4, "d", product="prod_1"))["pays"] is True
    assert normalize.member_tier(_user(5, "e", mmbp=PAID))["pays"] is True
    odd = _user(6, "f", mmbp={"amount": "x", "tier": "vip"})
    assert normalize.member_tier(odd) == {"tier": "vip", "pays": True}


def test_the_client_sends_the_page_s_call():
    c = _client()
    c.override_member_tier("m1", "premium")
    assert c.http.writes == [("/members/m1/tier-overrides", {"tier": "premium"})]
    for bad_tier in ("gold", "", "Premium"):
        try:
            c.override_member_tier("m1", bad_tier)
        except ValueError:
            continue
        raise AssertionError(f"tier {bad_tier!r} was sent")
    try:
        c.override_member_tier("..", "premium")
    except ValueError:
        pass
    else:
        raise AssertionError("an id of dots would leave its path segment")
    assert len(c.http.writes) == 1, c.http.writes


def test_a_tier_is_a_draft_until_confirmed():
    c = _client()
    out = _set(c, "u1", "premium")
    assert "DRAFT" in out["status"] and c.http.writes == [], out
    would = out["would_set_tier"]
    assert would["name"] == "anna" and would["member_id"] == "m1", "who, and the id that is sent"
    assert (would["tier_now"], would["tier_new"]) == ("standard", "premium"), would
    assert "not_verified" in out, "the open question travels with the draft"
    assert "example.com" not in json.dumps(out), "no email in the draft"
    out = _set(c, "u1", "premium", confirm=True)
    assert c.http.writes == [("/members/m1/tier-overrides", {"tier": "premium"})], c.http.writes
    assert out["status"] == "tier set" and out["tier_read_back"] == "premium", out


def test_the_membership_id_works_too():
    c = _client()
    out = _set(c, "m1", "vip", confirm=True)
    assert c.http.writes == [("/members/m1/tier-overrides", {"tier": "vip"})], c.http.writes
    assert out["tier_read_back"] == "vip", out


def test_a_paying_member_is_never_sent():
    c = _client()
    for tier in ("standard", "vip", "premium"):
        for confirm in (False, True):
            out = _set(c, "u2", tier, confirm=confirm)
            assert "REFUSED" in out["status"] and "pays" in out["status"], out
    assert c.http.writes == [], c.http.writes


def test_a_gift_can_be_taken_back():
    c = _client()
    out = _set(c, "u3", "standard", confirm=True)
    assert c.http.writes == [("/members/m3/tier-overrides", {"tier": "standard"})], c.http.writes
    assert out["status"] == "tier set" and out["tier_read_back"] == "standard", out


def test_nothing_is_sent_without_a_reason():
    c = _client()
    out = _set(c, "u3", "premium", confirm=True)
    assert out["status"].startswith("unchanged") and c.http.writes == [], out
    out = _set(c, "u-nobody", "premium", confirm=True)
    assert "REFUSED" in out["status"] and "not a member" in out["status"], out
    asked = len(c.http.gets)
    out = _set(c, "u1", "gold", confirm=True)
    assert "REFUSED" in out["status"] and len(c.http.gets) == asked, "a wrong tier costs no request"
    assert c.http.writes == [], c.http.writes


def test_a_regular_member_is_told_why():
    c = _client(is_admin=False)
    c.http.users = c.http.users[:1]
    out = _set(c, "u3", "premium", confirm=True)
    assert "REFUSED" in out["status"] and "admins" in out["status"], out
    assert c.http.writes == [], c.http.writes


def test_a_write_skool_does_not_show_is_not_called_done():
    c = _client(write_sticks=False)
    out = _set(c, "u1", "premium", confirm=True)
    assert len(c.http.writes) == 1 and "NOT CONFIRMED" in out["status"], out
    assert out["tier_read_back"] == "standard", out


def test_the_tool_is_annotated():
    import catknows.mcp_server as m
    assert "set_member_tier" in m._DESTRUCTIVE and "set_member_tier" not in m._READ_ONLY


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("all green")
