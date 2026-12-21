"""Self-check: members are removed only after a draft, never staff, payers or you.

The member window's "Remove from group" sends POST /members/{member.id}/role
with {"new": "declined"} (docs/API.md §6.5d, read from Skool's page code
2026-12-21). That call changes ANY member's role, so the tool looks every id
up in the member list first and refuses the ones Skool's page protects.

Also checks list_members(inactive_days=N), the way to find who to remove.

Run: python test_remove_members.py    (no network, no pytest)
"""

import json
import os
from datetime import datetime, timedelta, timezone

os.environ["CATKNOWS_ALLOW_WRITE"] = "1"  # the write tool only exists with this

from catknows.client import SkoolClient
from catknows.http import SkoolHTTPError

SLUG = "some-group"
NOW = datetime.now(timezone.utc)
PAID = {"currency": "usd", "amount": 700, "tier": "premium"}
GIFT = {"amount": 0, "currency": "", "tier": "premium"}


def _ago(days):
    return int((NOW - timedelta(days=days)).timestamp() * 1e9)


def _user(i, name, *, role="member", idle=400, mmbp=None, product="", msbs=""):
    member = {"id": f"m{i}", "role": role, "userId": f"u{i}", "groupId": "g",
              "metadata": {}}
    if mmbp:
        member["metadata"]["mmbp"] = json.dumps(mmbp)
    if msbs:
        member["metadata"]["msbs"] = msbs
    if product:
        member["billingProductId"] = product
    return {"id": f"u{i}", "name": name, "firstName": name.title(), "lastName": "X",
            "email": f"{name}@example.com",
            "metadata": {"lastOffline": _ago(idle)}, "member": member}


def _members():
    return [_user(0, "me", role="group-admin", idle=0),
            _user(1, "anna"), _user(2, "bob", mmbp=PAID, product="prod_1"),
            _user(3, "cleo", mmbp=GIFT), _user(4, "dan", role="group-moderator"),
            _user(5, "eve", idle=2), _user(6, "fay", msbs="sub_1"),
            _user(7, "gus", role="group-admin")]


class _FakeHTTP:
    """Serves the member list and /self; a removal drops the member like Skool does."""

    def __init__(self, users, *, me="u0", is_admin=True, write_sticks=True, fail=None):
        self.users, self.me, self.is_admin = users, me, is_admin
        self.write_sticks, self.fail = write_sticks, fail or {}
        self.gets, self.writes = [], []

    def get_next(self, q, slug):
        self.gets.append(q)
        return {"pageProps": {"users": list(self.users), "total": len(self.users),
                              "totalPages": 1 if self.is_admin else 3,
                              "isAdmin": self.is_admin}}

    def get_api2(self, path):
        return {"id": self.me}

    def post_api2(self, path, body):
        self.writes.append((path, body))
        mid = path.split("/")[2]
        if mid in self.fail:
            raise SkoolHTTPError("no", self.fail[mid])
        if self.write_sticks:
            self.users = [u for u in self.users if u["member"]["id"] != mid]
        return {}


def _client(**kw):
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP(_members(), **kw)
    return c


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _call(c, tool, *args, **kw):
    import catknows.mcp_server as m
    old = m._get_client
    m._get_client = lambda: c
    try:
        return _fn(getattr(m, tool))(SLUG, *args, **kw)
    finally:
        m._get_client = old


def _remove(c, ids, **kw):
    return _call(c, "remove_members", ids, **kw)


def test_the_client_sends_the_page_s_call():
    c = _client()
    c.remove_member("m1")
    assert c.http.writes == [("/members/m1/role", {"new": "declined"})], c.http.writes
    try:
        c.remove_member("..")
    except ValueError:
        pass
    else:
        raise AssertionError("an id of dots would leave its path segment")


def test_a_removal_is_a_draft_until_confirmed():
    c = _client()
    out = _remove(c, "u1,m3")
    assert out["status"].startswith("DRAFT") and c.http.writes == [], out
    names = [w["name"] for w in out["would_remove"]]
    assert names == ["anna", "cleo"], "a gifted tier is no payment: cleo may go"
    assert out["would_remove"][0]["member_id"] == "m1" and out["would_remove"][0]["last_active"]
    assert "not_verified" in out and "example.com" not in json.dumps(out), out
    out = _remove(c, "u1,m3", confirm=True)
    assert c.http.writes == [("/members/m1/role", {"new": "declined"}),
                             ("/members/m3/role", {"new": "declined"})], c.http.writes
    assert out["status"] == "removed 2" and len(out["removed"]) == 2, out


def test_staff_payers_and_you_are_never_sent():
    c = _client()
    for confirm in (False, True):
        out = _remove(c, "u0,u2,u4,u6,u7,u-nobody", confirm=confirm)
        assert "REFUSED" in out["status"], out
        reasons = {r.get("name", r.get("id")): r["reason"] for r in out["refused"]}
        assert reasons["me"] == "this is you", reasons
        assert "admin" in reasons["gus"] and "moderator" in reasons["dan"], reasons
        assert "pays" in reasons["bob"] and "pays" in reasons["fay"], reasons
        assert "not a member" in reasons["u-nobody"], reasons
    assert c.http.writes == [], c.http.writes


def test_refused_ids_do_not_stop_the_others():
    c = _client()
    out = _remove(c, "u2,u1,m1", confirm=True)
    assert c.http.writes == [("/members/m1/role", {"new": "declined"})], "once, payer skipped"
    assert out["status"] == "removed 1" and out["refused"][0]["name"] == "bob", out


def test_a_call_has_a_ceiling():
    c = _client()
    out = _remove(c, ",".join(f"u{i}" for i in range(11)), confirm=True)
    assert "at most 10" in out["status"] and c.http.gets == [], out
    out = _remove(c, " , ", confirm=True)
    assert "REFUSED" in out["status"] and c.http.writes == [], out


def test_only_an_admin_may_remove():
    c = _client(me="u4")  # a moderator
    out = _remove(c, "u1", confirm=True)
    assert "only an admin" in out["status"] and c.http.writes == [], out
    c = _client(is_admin=False)
    out = _remove(c, "u1", confirm=True)
    assert "regular member" in out["status"] and c.http.writes == [], out


def test_a_removal_skool_does_not_show_is_not_called_done():
    c = _client(write_sticks=False)
    out = _remove(c, "u1", confirm=True)
    assert len(c.http.writes) == 1 and "NOT CONFIRMED 1" in out["status"], out
    assert out["removed"] == [] and out["sent_not_confirmed"][0]["name"] == "anna", out


def test_a_rejection_stops_the_batch():
    c = _client(fail={"m1": 429})
    try:
        _remove(c, "u1,u3", confirm=True)
    except SkoolHTTPError:
        pass
    else:
        raise AssertionError("a 429 must stop the batch")
    assert len(c.http.writes) == 1, "nothing goes out after a 429"
    c = _client(fail={"m1": 404})
    out = _remove(c, "u1,u3", confirm=True)
    assert [w["name"] for w in out["failed"]] == ["anna"], out
    assert [w["name"] for w in out["removed"]] == ["cleo"], out


def test_list_members_finds_the_inactive():
    c = _client()
    out = _call(c, "list_members", limit=200, inactive_days=365)
    names = [r["name"] for r in out if "name" in r]
    assert "eve" not in names and "me" not in names, names
    assert set(names) == {"anna", "bob", "cleo", "dan", "fay", "gus"}, names
    out = _call(c, "list_members", limit=2, inactive_days=365, offset=1)
    assert [r["name"] for r in out if "name" in r] == ["bob", "cleo"], out
    try:
        _call(c, "list_members", inactive_days=-1)
    except ValueError:
        pass
    else:
        raise AssertionError("negative days must be refused")


def test_the_tool_is_annotated():
    import catknows.mcp_server as m
    assert "remove_members" in m._DESTRUCTIVE and "remove_members" not in m._READ_ONLY


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("all green")
