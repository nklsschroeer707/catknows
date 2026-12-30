"""Self-check: the read tools and filters added on 2026-12-19.

Skool's website asks for more than catknows did: a member's course progress
and invoices (admin), the member list by level, the feed's
"Watching" tab, the discovery page's search box, and the viewer's own
row on the revenue leaderboard. Shapes measured live on 2026-12-19
(docs/API.md §1.1, §1.2, §6.1, §6.2, §6.5b).

The invoice output is the sensitive one: Skool's raw invoice carries the card,
the billed email and, in the detail, the whole member and group. None of it
may leave a tool, and the scrub lists must also keep a member's billing email,
Stripe subscription id and a group's API key tokens out of every raw view.

Run: python test_read_gaps.py    (no network, no pytest)
"""

import json

import catknows.mcp_server as m
from catknows import normalize
from catknows.client import MemberList, SkoolClient, _members_query
from catknows.http import SkoolHTTPError

SLUG = "some-group"
GID = "g" * 32
MID = "m" * 32
PRICE = "0123456789abcdef0123456789abcdef"  # invented

PAYER = {"id": "u1", "name": "example-member", "firstName": "Example", "lastName": "Member",
         "metadata": {"spData": '{"pts":7,"lv":2}'},
         "member": {"id": MID, "role": "member", "groupId": GID,
                    "billingProductId": PRICE, "billingDeclined": True,
                    "metadata": {"mbme": "payer@example.com", "msbs": "sub_SECRET",
                                 "mbscpe": "1800271609", "mbsltv": "1400",
                                 "mmbp": '{"currency":"usd","amount":700,"tier":"premium"}'}}}
PLAIN = {"id": "u2", "name": "plain-member", "metadata": {},
         "member": {"id": "n" * 32, "role": "member", "groupId": GID, "metadata": {}}}

INVOICE = {"invoice_id": "in_1", "invoice_number": "ABC-0049", "invoice_created_at": 1796177134,
           "group": None, "user": None, "charge_id": "ch_1", "charge_created_at": 1796177137,
           "status": "paid", "automatic_attempt_count": None, "manual_attempt_count": None,
           "refundable": False, "refunded": False, "disputed": False, "card_country": "",
           "amount": 700, "tax": 0, "tax_refunded": 0, "currency": "usd",
           "support_email": "owner@example.com", "fees": None,
           "user_payment_method": {"country": "US", "last4": "4242", "exp_month": 3,
                                   "exp_year": 2031, "brand": "mastercard", "source": "card"},
           "billed_email": "payer@example.com", "reference_product_type": ""}
DETAIL = {**INVOICE, "status": "open", "automatic_attempt_count": 3, "manual_attempt_count": 1,
          "decline_code": "insufficient_funds",
          "group": {"id": GID, "metadata": {"billing_email": "owner@example.com",
                                            "payment_card": "{}"}},
          "user": {"id": "u1", "email": "payer@example.com", "first_name": "Example"},
          "fees": [{"type": 1, "currency": "usd", "amount": 100, "percent": 0.1},
                   {"type": 2, "currency": "usd", "amount": 50}]}
COURSES = {"courses": [
    {"id": "c1", "name": "x", "metadata": {"title": "Start here", "num_modules": 11,
                                           "user_completed": 4, "user_has_access": 1}},
    {"id": "c2", "name": "y", "metadata": {"title": "Locked", "num_modules": 0,
                                           "user_completed": 0, "user_has_access": 0}}]}


class _FakeHTTP:
    def __init__(self):
        self.gets = []

    def get_api2(self, path):
        self.gets.append(path)
        if "member-course-permissions" in path:
            return COURSES
        if "member-membership-billing-invoice" in path:
            return DETAIL
        if "/invoices" in path:
            return {"invoices": [INVOICE, INVOICE], "has_more": False, "next_page": ""}
        raise AssertionError(path)

    def get_next(self, q, slug):
        self.gets.append(q)
        if "/discovery.json" in q:
            return {"pageProps": {"numGroups": 12, "categories": [
                {"id": "c" * 32, "slug": "hobbies", "name": "🎨 Hobbies"}],
                "groups": [{"group": {"name": "some-group", "metadata": {
                    "displayName": "Some Group", "totalMembers": 5}}, "rank": 0}]}}
        if "/games.json" in q:
            return {"pageProps": {"rows": [], "categories": [],
                                  "authStatus": {"rank": 4711, "categoryRank": 12,
                                                 "mrr": 123456.0}}}
        return {"pageProps": {"users": [], "postTrees": [], "totalPages": 1,
                              "currentGroup": {"labels": []}}}

    def build_id(self, slug):
        return "b"

    def _no_write(self, *a, **k):
        raise AssertionError("a read sent a write")

    post_api2 = put_api2 = delete_api2 = post_api2_read = _no_write


def _client():
    c = SkoolClient.__new__(SkoolClient)
    c.http = _FakeHTTP()
    c.group_id_for = lambda slug, for_write=False: GID
    return c


def _fn(tool):
    return tool.fn if hasattr(tool, "fn") else tool


def _with_client(c, call):
    old = m._get_client
    m._get_client = lambda: c
    try:
        return call(m)
    finally:
        m._get_client = old


def _refused(call):
    try:
        call()
    except ValueError:
        return True
    return False


# -- member list: level and price filter, payment fields ---------------------------

def test_members_query_without_the_new_filters_is_unchanged():
    assert _members_query(SLUG, 1, sort_type="-lastoffline") == \
        f"/{SLUG}/-/members.json?sortType=-lastoffline&group={SLUG}"
    assert "&levels=&price=&" in _members_query(SLUG, 2, sort_type="-lastoffline")


def test_levels_go_out_on_every_page():
    one = _members_query(SLUG, 1, sort_type="x", levels=[1, 2])
    assert "&levels=1,2&group=" in one, one
    two = _members_query(SLUG, 2, sort_type="x", levels=[1, 2])
    assert "&levels=1,2&price=&" in two, two


def test_a_level_outside_1_to_9_is_refused_before_skool():
    c = _client()
    assert _refused(lambda: c.members(SLUG, levels=["0"]))
    assert _refused(lambda: c.members(SLUG, levels=["ten"]))
    assert c.http.gets == [], "nothing may reach Skool"
    c.members(SLUG, levels=["3"], limit=5)
    assert "levels=3" in c.http.gets[0], c.http.gets


def test_member_billing_shows_who_failed_to_pay_and_hides_the_address():
    b = normalize.member_billing(PAYER)
    assert b["member_id"] == MID and b["payment_failed"] is True and b["cancelling"] is False, b
    assert b["tier"] == "premium" and b["pays"] is True, b
    assert b["lifetime_value"] == 14.0 and b["paid_until"].year == 2027, b
    assert "example.com" not in json.dumps(b, default=str) and "sub_" not in json.dumps(b, default=str)


def test_a_member_without_payment_marks_only_gets_the_member_id():
    assert normalize.member_billing(PLAIN) == {"member_id": "n" * 32}
    assert normalize.member_billing({}) == {}


class _MemberClient:
    def __init__(self):
        self.kw = None

    def members(self, slug, **kw):
        self.kw = kw
        return MemberList([PAYER, PLAIN])


def test_list_members_carries_the_payment_side_and_passes_the_filters():
    c = _MemberClient()
    out = _with_client(c, lambda m: _fn(m.list_members)(SLUG, levels="1, 2"))
    assert c.kw["levels"] == ["1", "2"], c.kw
    assert out[0]["payment_failed"] is True and out[0]["member_id"] == MID, out[0]
    assert "payment_failed" not in out[1] and out[1]["member_id"] == "n" * 32, out[1]
    assert "example.com" not in json.dumps(out) and "sub_SECRET" not in json.dumps(out)


def test_raw_members_lose_the_billing_email_and_the_subscription_id():
    out = _with_client(_MemberClient(), lambda m: _fn(m.list_members)(SLUG, raw=True))
    text = json.dumps(out)
    assert "mbme" not in text and "msbs" not in text and "example.com" not in text, text
    assert "mbsltv" in text, "the rest of the raw record stays"


def test_api_key_tokens_never_survive_the_scrub():
    raw = {"pageProps": {"currentGroup": {"metadata": {
        "apiKeys": [{"name": "zap", "token": "tok_SECRET"}], "displayName": "G"}},
        "other": [{"api_keys": '[{"token":"tok_SECRET"}]'}]}}
    out = m._safe_raw(raw)
    assert "tok_SECRET" not in json.dumps(out) and "apiKeys" not in json.dumps(out), out
    assert out["pageProps"]["currentGroup"]["metadata"] == {"displayName": "G"}


def test_the_card_and_billed_address_are_on_the_scrub_list():
    out = normalize.scrub(json.loads(json.dumps(DETAIL)))
    assert "user_payment_method" not in out and "billed_email" not in out, out
    assert "billing_email" not in out["group"]["metadata"], out


# -- course progress and invoices ---------------------------------------------------

def test_course_progress_per_member():
    c = _client()
    out = _with_client(c, lambda m: _fn(m.get_member_course_progress)(SLUG, MID))
    assert c.http.gets == [f"/groups/{GID}/member-course-permissions?progression=true&member={MID}"]
    assert out["count"] == 2, out
    assert out["courses"][0] == {"course_id": "c1", "title": "Start here", "has_access": True,
                                 "lessons": 11, "completed": 4, "percent": 36}, out
    assert out["courses"][1]["percent"] == 0 and out["courses"][1]["has_access"] is False


def test_invoices_query_like_the_website():
    c = _client()
    c.member_invoices(MID)
    c.member_invoices(MID, offset=10, limit=5, product_type="course")
    assert c.http.gets == [f"/members/{MID}/invoices?limit=10",
                           f"/members/{MID}/invoices?limit=5&offset=10&product_type=course"]
    assert _refused(lambda: c.member_invoices(MID, product_type="gold"))
    assert _refused(lambda: c.member_invoices(".."))


def test_the_invoice_list_has_amounts_and_no_card_or_email():
    out = _with_client(_client(), lambda m: _fn(m.get_member_invoices)(SLUG, MID))
    assert out["count"] == 2 and out["has_more"] is False, out
    row = out["invoices"][0]
    assert row["number"] == "ABC-0049" and row["status"] == "paid", row
    assert row["amount"] == 7.0 and row["currency"] == "usd" and row["tax"] == 0.0, row
    assert row["created_at"].startswith("2026-"), row
    text = json.dumps(out)
    for leak in ("4242", "mastercard", "example.com", "last4", "exp_year"):
        assert leak not in text, leak


def test_one_invoice_shows_the_attempts_and_still_no_card_or_email():
    c = _client()
    out = _with_client(c, lambda m: _fn(m.get_member_invoices)(SLUG, MID, invoice_id="in_1"))
    assert c.http.gets == [f"/groups/{GID}/member-membership-billing-invoice?invoice=in_1"]
    inv = out["invoice"]
    assert inv["status"] == "open" and inv["automatic_attempts"] == 3, inv
    assert inv["manual_attempts"] == 1 and inv["decline_code"] == "insufficient_funds", inv
    assert inv["fees"] == 1.5, inv
    text = json.dumps(out)
    for leak in ("4242", "mastercard", "example.com", "payment_card", "first_name"):
        assert leak not in text, leak


# -- discovery: search and filters ------------------------------------------------------

def test_plain_discovery_query_is_unchanged():
    c = _client()
    c.discovery()
    c.discovery(3)
    assert c.http.gets == ["/discovery.json", "/discovery.json?p=3"], c.http.gets


def test_a_discovery_search_goes_out_like_the_search_box():
    c = _client()
    c.discovery(query="chess club")
    c.discovery(2, query=" chess ")
    assert c.http.gets == ["/discovery.json?q=chess%20club", "/discovery.json?q=chess&p=2"], c.http.gets


def test_the_discovery_tool_searches():
    c = _client()
    out = _with_client(c, lambda m: _fn(m.get_discovery)(query="chess"))
    assert c.http.gets[-1] == "/discovery.json?q=chess", c.http.gets
    assert out["communities"][0]["slug"] == "some-group" and out["total_ranked"] == 12, out


# -- revenue leaderboard: own row, and the redirect ---------------------------------------

def test_the_board_shows_the_viewers_own_standing():
    out = _with_client(_client(), lambda m: _fn(m.get_revenue_leaderboard)())
    assert out["me"] == {"global_rank": 4711, "category_rank": 12, "mrr_usd": 1235}, out


def test_a_viewer_outside_skoolers_gets_a_reason_instead_of_an_error():
    c = _client()

    def away(q, slug):
        raise SkoolHTTPError("Skool redirected this members-only page", status=307)

    c.http.get_next = away
    out = _with_client(c, lambda m: _fn(m.get_revenue_leaderboard)(category="hobbies"))
    assert out["status"] == "not available" and out["rows"] == [], out
    assert "Skoolers" in out["reason"], out


def test_another_error_on_the_board_is_still_an_error():
    c = _client()

    def broken(q, slug):
        raise SkoolHTTPError("HTTP 500", status=500)

    c.http.get_next = broken
    try:
        _with_client(c, lambda m: _fn(m.get_revenue_leaderboard)())
    except SkoolHTTPError:
        return
    raise AssertionError("a 500 was swallowed")


# --- read receipt on a chat channel (measured live 2026-12-19, docs/API.md §1.6) ---

ME, OTHER = "a" * 32, "b" * 32


def _channel(last_from, unread_ids, updated="2026-12-19T18:38:20.550034Z"):
    return {"id": "ch1", "user": {"id": OTHER, "metadata": {}}, "user_ids": [ME, OTHER],
            "unread_user_ids": unread_ids, "updated_at": updated,
            "last_message_at": "2026-12-19T18:12:09.937252Z",
            "last_message": {"id": "m1", "metadata": {"src": last_from, "content": "hi"}}}


def test_receipt_says_unread_while_the_recipient_is_on_the_unread_list():
    r = normalize.chat_read_receipt(_channel(ME, [OTHER]))
    assert r == {"last_message_from": "me", "read_by_recipient": False, "read_at_latest": ""}, r


def test_receipt_says_read_and_gives_the_time_once_the_recipient_left_the_list():
    r = normalize.chat_read_receipt(_channel(ME, None))
    assert r["read_by_recipient"] is True, r
    assert r["read_at_latest"] == "2026-12-19T18:38:20.550034Z", r


def test_receipt_gives_no_time_when_the_channel_did_not_change_after_the_message():
    r = normalize.chat_read_receipt(_channel(ME, None, updated="2026-12-19T18:12:09.937252Z"))
    assert r["read_by_recipient"] is True and r["read_at_latest"] == "", r


def test_receipt_is_not_claimed_when_the_other_side_wrote_last():
    r = normalize.chat_read_receipt(_channel(OTHER, [ME]))
    assert r == {"last_message_from": "them", "read_by_recipient": None, "read_at_latest": ""}, r


def test_receipt_survives_a_channel_without_the_fields():
    r = normalize.chat_read_receipt({"id": "ch1"})
    assert r["read_by_recipient"] is None and r["last_message_from"] == "", r


def test_list_chat_channels_carries_the_receipt():
    c = _client()
    c.chat_channels = lambda **kw: {"channels": [_channel(ME, [OTHER]), _channel(ME, None)]}
    out = _with_client(c, lambda m: _fn(m.list_chat_channels)())
    got = [ch["read_receipt"]["read_by_recipient"] for ch in out["channels"]]
    assert got == [False, True], out


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"ok  {name}")
    print("all green")
