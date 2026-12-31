"""Turn raw Skool JSON into flat, tidy records.

The raw API responses are nested and inconsistent (nanosecond timestamps here,
ISO strings there; camelCase on Next.js, snake_case on api2). This module is
the single place that knows those quirks, so the rest of your pipeline — and
whatever you do in Obsidian — sees clean, flat dicts with real datetimes.

Field mappings and the quirks below are ported 1:1 from the production
extractors, so a normalized record here matches what the graph app stored.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone


def _ns_or_iso_to_dt(raw) -> datetime | None:
    """Skool timestamps come as nanoseconds (int) OR ISO strings. Handle both.

    Values above 1e15 are treated as nanoseconds (Skool uses ns for member
    last-offline and some created-at fields); ISO strings are parsed as-is.
    """
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)) and raw > 1e15:
        return datetime.fromtimestamp(raw / 1_000_000_000, tz=timezone.utc)
    if isinstance(raw, (int, float)) and raw > 1e9:  # plausible unix seconds
        return datetime.fromtimestamp(raw, tz=timezone.utc)
    if isinstance(raw, str):
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _micros_to_dt(raw) -> datetime | None:
    """api2 comment timestamps: microseconds as a number, or an ISO string.

    The cursor field (``last``) is microseconds, but ``post.created_at`` comes
    back as ISO ("2026-08-08T16:59:44.650886Z") — falling through to None on
    strings is what made every normalized comment show ``created_at: null``.
    """
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)) and raw > 0:
        return datetime.fromtimestamp(raw / 1_000_000, tz=timezone.utc)
    return _ns_or_iso_to_dt(raw)


def _sp_data(meta: dict) -> dict:
    """Parse the ``spData`` JSON-string blob (points/level/role live here)."""
    raw = meta.get("spData")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            pass
    return {}


# Skool's internal role names -> the nomenclature docs/API.md uses. Anything
# unlisted passes through unchanged rather than being swallowed into "member".
# Used by EVERY path that reports a role: the member list and self/groups spell
# the same thing differently, and a caller filtering for admins must not have to
# know which endpoint a record came from.
_ROLE_NAMES = {"group-admin": "admin", "group-moderator": "moderator"}


def _role(raw: str) -> str:
    return _ROLE_NAMES.get(raw, raw)


def _joined_at(raw) -> datetime | None:
    """``member.approvedAt`` as a date; None for nothing and for Go's empty time (year 1)."""
    joined = _ns_or_iso_to_dt(raw)
    return joined if joined and joined.year > 2000 else None


def member(user: dict) -> dict:
    """Flatten one raw ``pageProps.users[]`` object into a member record.

    ``joined_at`` is ``member.approvedAt``, the field Skool sorts "newest" by.
    When Skool does not send it, the key is missing: ``createdAt`` (of the
    account, or of the join request) is another date.

    There is no ``email`` here on purpose: Skool sends the field to admins
    (empty so far), and a flat record is what lands in tool output and vault
    notes. Nothing reads it, so a day it is filled changes nothing downstream.
    """
    m = user.get("member") or {}
    meta = user.get("metadata") or {}
    sp = _sp_data(meta)

    last_offline = meta.get("lastOffline")  # nanoseconds
    joined = _joined_at(m.get("approvedAt"))
    return {
        "skool_id": user.get("id", ""),
        "name": user.get("name", ""),
        "first_name": user.get("firstName", ""),
        "last_name": user.get("lastName", ""),
        "role": _role(m.get("role", "")),
        "group_id": m.get("groupId", ""),
        # Points live in metadata.spData.pts (a JSON string), NOT in
        # member.metadata.points (which is absent → always read as 0).
        "points": int(sp.get("pts", 0) or 0),
        "level": int(sp.get("lv", 0) or 0),
        "is_online": bool(meta.get("online")),
        "last_active": _ns_or_iso_to_dt(last_offline),
        "picture_url": meta.get("pictureProfile") or meta.get("picture", ""),
        "bio": meta.get("bio", ""),
        **({"joined_at": joined} if joined else {}),
    }


def inactive(users: list[dict], days: int, *, now: datetime | None = None) -> list[dict]:
    """The raw ``members.json`` users not active for at least ``days`` days.

    Active = online now or ``metadata.lastOffline`` within the window. A member
    without a last-offline time has never been seen and counts as inactive.
    """
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    out = []
    for u in users:
        meta = u.get("metadata") or {}
        last = _ns_or_iso_to_dt(meta.get("lastOffline"))
        if not meta.get("online") and (last is None or last <= cutoff):
            out.append(u)
    return out


def member_tier(user: dict) -> dict:
    """Tier and payment state of one raw ``members.json`` user (admin view).

    ``member.metadata.mmbp`` is a JSON string (docs/API.md §6.5a): its ``tier``
    is the tier the member is on, its ``amount`` what they pay for it. A tier
    an admin gave away has amount 0 and no ``member.billingProductId``; a
    member without ``mmbp`` is on ``standard``. ``pays`` is True as soon as
    either sign of a payment is there.
    """
    m = user.get("member") or {}
    raw = (m.get("metadata") or {}).get("mmbp")
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            raw = None
    mmbp = raw if isinstance(raw, dict) else {}
    try:
        amount = float(mmbp.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 1.0  # unreadable amount: treat as paying, the safe side
    return {"tier": str(mmbp.get("tier") or "standard"),
            "pays": bool(m.get("billingProductId")) or amount > 0}


# Payment marks Skool puts on a member for an admin (docs/API.md §6.5b). Any of
# them present means the viewer sees the admin side of this member.
_BILLING_MARKS = ("billingProductId", "billingDeclined", "billingCanceled")
_BILLING_META = ("mmbp", "mbscpe", "mbsltv", "isFreeTrial")


def _as_number(raw):
    """A number Skool sends as text (``"700"``); None when it is not one."""
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def member_billing(user: dict) -> dict:
    """What an admin sees about one member's payment, from a raw ``members.json`` user.

    Always ``member_id`` (the membership id the per-member admin tools take).
    The payment fields only when Skool sent any of them, so a regular member's
    view stays as it was: ``tier``, ``pays``, ``payment_failed`` (Skool's
    ``billingDeclined``: the last charge did not go through), ``cancelling``
    (``billingCanceled``: ends with the paid period), ``free_trial``,
    ``paid_until`` and ``lifetime_value`` (what the member has paid so far, in
    the currency's main unit). No billing email, no subscription id.
    """
    m = user.get("member") or {}
    md = m.get("metadata") or {}
    out: dict = {}
    if m.get("id"):
        out["member_id"] = m["id"]
    if not (any(k in m for k in _BILLING_MARKS) or any(k in md for k in _BILLING_META)):
        return out
    out.update(member_tier(user))
    out["payment_failed"] = bool(m.get("billingDeclined"))
    out["cancelling"] = bool(m.get("billingCanceled"))
    if md.get("isFreeTrial"):
        out["free_trial"] = True
    until = _as_number(md.get("mbscpe"))
    if until:
        out["paid_until"] = datetime.fromtimestamp(until, tz=timezone.utc)
    paid = _as_number(md.get("mbsltv"))
    if paid is not None:
        out["lifetime_value"] = round(paid / 100, 2)
    return out


def course_progress(course: dict) -> dict:
    """One course of ``member-course-permissions?progression=true`` (docs/API.md §6.5b)."""
    md = course.get("metadata") or {}
    total = int(md.get("num_modules") or 0)
    done = int(md.get("user_completed") or 0)
    return {
        "course_id": course.get("id", ""),
        "title": md.get("title", ""),
        "has_access": bool(md.get("user_has_access")),
        "lessons": total,
        "completed": done,
        "percent": round(done / total * 100) if total else 0,
    }


_EMBED_KEYS = ("src", "href", "url", "id")
_INLINE_NODES = ("text", "hardBreak", "mention", "emoji")


def tiptap_text(raw) -> str:
    """A page body as compact plain text, for reading (docs/API.md §7.3).

    Page bodies are ``[v2]`` + a JSON array of TipTap nodes; the JSON wrapping
    costs about three times the words it carries. Paragraphs and headings
    become lines, lists ``- `` / ``1. `` lines, quotes ``> `` lines, a rule
    ``---``, links ``[text](url)``; bold, italic and the like drop away. A
    node this does not know keeps its text, or becomes a short marker
    (``[image: url]``) when it only points somewhere. Anything that is not
    ``[v2]`` JSON comes back unchanged: a course ``desc`` is plain text
    already, and a body that does not parse is better shown than lost.
    For reading only: never write this back, it drops the formatting.
    """
    if not isinstance(raw, str):
        return ""
    if not raw.startswith("[v2]"):
        return raw
    try:
        doc = json.loads(raw[4:])
    except ValueError:
        return raw

    def inline(nodes) -> str:
        out = []
        for n in nodes or []:
            if not isinstance(n, dict):
                continue
            kind = n.get("type")
            if kind == "text":
                text = n.get("text") or ""
                for mark in n.get("marks") or []:
                    href = ((mark or {}).get("attrs") or {}).get("href") if (mark or {}).get("type") == "link" else ""
                    if href and text:
                        text = f"[{text}]({href})"
                out.append(text)
            elif kind == "hardBreak":
                out.append("\n")
            elif kind == "mention":
                attrs = n.get("attrs") or {}
                name = attrs.get("label") or attrs.get("name") or attrs.get("id") or ""
                out.append(f"@{name}" if name else "")
            elif kind == "emoji":
                attrs = n.get("attrs") or {}
                glyph = next((attrs[k] for k in ("emoji", "native", "text")
                              if isinstance(attrs.get(k), str) and attrs[k]), "")
                out.append(glyph or (f":{attrs['name']}:" if attrs.get("name") else ""))
            elif n.get("content"):
                out.append(inline(n["content"]))
            else:
                out.append(marker(n))
        return "".join(out)

    def marker(n: dict) -> str:
        attrs = n.get("attrs") or {}
        where = next((attrs[k] for k in _EMBED_KEYS if isinstance(attrs.get(k), str) and attrs[k]), "")
        return f"[{n.get('type') or 'embed'}: {where}]" if where else ""

    def blocks(nodes, prefix: str = "") -> list[str]:
        lines: list[str] = []
        loose: list[dict] = []  # inline nodes outside a paragraph form one line

        def flush():
            text = inline(loose).strip()
            if text:
                lines.extend(prefix + line for line in text.split("\n"))
            loose.clear()

        for n in nodes or []:
            if not isinstance(n, dict):
                continue
            kind = n.get("type")
            content = n.get("content")
            if kind in _INLINE_NODES:
                loose.append(n)
                continue
            flush()
            if kind in ("bulletList", "orderedList"):
                start = (n.get("attrs") or {}).get("start") or 1
                for i, item in enumerate(content or []):
                    bullet = f"{start + i}. " if kind == "orderedList" else "- "
                    inner = blocks((item or {}).get("content"))
                    for j, line in enumerate(inner):
                        lines.append(prefix + (bullet if j == 0 else " " * len(bullet)) + line)
            elif kind == "blockquote":
                lines.extend(blocks(content, prefix + "> "))
            elif kind == "horizontalRule":
                lines.append(prefix + "---")
            elif kind == "codeBlock":
                lines.extend(prefix + line for line in inline(content).split("\n"))
            elif kind in ("paragraph", "heading") or (kind != "listItem" and content
                                                      and all((c or {}).get("type") in ("text", "hardBreak")
                                                              for c in content)):
                text = inline(content).strip()
                if text:
                    lines.extend(prefix + line for line in text.split("\n"))
            elif content:
                lines.extend(blocks(content, prefix))
            else:
                text = marker(n)
                if text:
                    lines.append(prefix + text)
        flush()
        return lines

    return "\n".join(blocks(doc if isinstance(doc, list) else [doc]))


def _unix_to_dt(raw) -> datetime | None:
    n = _as_number(raw)
    return datetime.fromtimestamp(n, tz=timezone.utc) if n else None


def invoice(inv: dict) -> dict:
    """One invoice of a member, list row or detail (docs/API.md §6.5b).

    Only what answers "was it paid, how often was it tried, how much": number,
    dates, status, attempts, amounts in the currency's main unit. The raw
    object also carries the card (brand, last four digits, expiry), the billed
    email and, in the detail, the whole member and group with their emails.
    None of that leaves here, and there is no raw view of an invoice.
    """
    def money(key):
        n = _as_number(inv.get(key))
        return round(n / 100, 2) if n is not None else None

    out = {
        "invoice_id": inv.get("invoice_id", ""),
        "number": inv.get("invoice_number", ""),
        "created_at": _unix_to_dt(inv.get("invoice_created_at")),
        "charged_at": _unix_to_dt(inv.get("charge_created_at")),
        "status": inv.get("status", ""),
        "amount": money("amount"),
        "tax": money("tax"),
        "currency": inv.get("currency", ""),
        "automatic_attempts": inv.get("automatic_attempt_count"),
        "manual_attempts": inv.get("manual_attempt_count"),
        "refundable": bool(inv.get("refundable")),
        "refunded": bool(inv.get("refunded")),
        "disputed": bool(inv.get("disputed")),
    }
    if inv.get("decline_code"):
        out["decline_code"] = inv["decline_code"]
    if inv.get("reference_product_type"):
        out["product_type"] = inv["reference_product_type"]
    fees = [f for f in inv.get("fees") or [] if isinstance(f, dict)]
    if fees:
        out["fees"] = round(sum(_as_number(f.get("amount")) or 0 for f in fees) / 100, 2)
    return out


def chat_message(msg: dict) -> dict:
    """Flatten one raw DM message (docs/API.md §1.6).

    Everything worth having sits in ``metadata``. Note the sender field is
    ``src`` (with ``dst`` for the recipient) — not ``user``/``user_id``, which
    do not exist here; reading those gives every message the same blank author
    and makes a whole conversation look like it came from one person.

    ``attachments`` is a comma-joined id string like a post's; the file name,
    type and ready-to-use URL come out of the sibling JSON string via
    :func:`_files`, surfaced as ``files`` (same shape as a post's).
    """
    md = msg.get("metadata") or {}
    return {
        "message_id": msg.get("id", ""),
        "from_user_id": md.get("src", ""),
        "to_user_id": md.get("dst", ""),
        "content": md.get("content", ""),
        "attachments": md.get("attachments", ""),
        "files": _files(md),
        "created_at": _ns_or_iso_to_dt(msg.get("created_at")),
    }


def chat_read_receipt(channel: dict) -> dict:
    """Whether the other side has read your last DM (docs/API.md §1.6).

    Skool lists on every channel the users it is still unread for
    (``unread_user_ids``). When the last message is yours and the other
    participant is not on that list, they have read it. There is no read
    timestamp; the channel's ``updated_at`` jumps to the moment of reading, so
    it is returned as ``read_at_latest`` when it is later than the last message
    (other changes to the channel move it too, hence "latest").
    ``read_by_recipient`` is ``None`` when the other side wrote last.
    """
    other = (channel.get("user") or {}).get("id") or ""
    sender = ((channel.get("last_message") or {}).get("metadata") or {}).get("src") or ""
    out = {"last_message_from": "", "read_by_recipient": None, "read_at_latest": ""}
    if not other or not sender:
        return out
    if sender == other:
        out["last_message_from"] = "them"
        return out
    out["last_message_from"] = "me"
    out["read_by_recipient"] = other not in (channel.get("unread_user_ids") or [])
    if out["read_by_recipient"]:
        updated = _ns_or_iso_to_dt(channel.get("updated_at"))
        sent = _ns_or_iso_to_dt(channel.get("last_message_at"))
        if updated and sent and updated > sent:
            out["read_at_latest"] = channel["updated_at"]
    return out


def _files(md: dict) -> list[dict]:
    """File attachments from a DM's or post's ``metadata``, as records.

    The id list (``attachments``) is useless on its own — name, type and a
    ready-to-use download URL only live in the sibling JSON *string*, spelled
    ``attachments_data`` on api2 (DMs) and ``attachmentsData`` on the Next.js
    feed (posts). Note the post *list* payload omits it entirely and only the
    post detail page carries it, so a post record built from a feed page has
    ids but no files — that is Skool's doing, not a parse failure.
    """
    for key in ("attachments_data", "attachmentsData"):
        raw = md.get(key)
        if raw:
            break
    else:
        return []
    out = []
    for f in maybe_json(raw) or []:
        if not isinstance(f, dict):
            continue
        fm = f.get("metadata") or {}
        out.append({
            "id": f.get("id", ""),
            "file_name": _either(fm, "fileName", "file_name", "") or "",
            "content_type": _either(fm, "contentType", "content_type", "") or "",
            "url": (_either(fm, "readUrl", "read_url", "")
                    or _either(fm, "imageMdUrl", "image_md_url", "") or ""),
        })
    return out


def post(tree: dict) -> dict:
    """Flatten one raw ``pageProps.postTrees[]`` tree into a post record."""
    p = tree.get("post") or {}
    u = p.get("user") or {}
    meta = p.get("metadata") or {}
    skool_id = p.get("id", "")
    root_id = p.get("rootId", "")
    # Native poll: metadata.pollData (camelCase feed) / poll_data (api2) is a
    # JSON string with per-option vote counts. Absent on non-poll posts.
    poll = None
    poll_raw = meta.get("pollData") or meta.get("poll_data") or ""
    if poll_raw:
        try:
            poll = [{"option": e.get("text", ""), "votes": int(e.get("count", 0) or 0)}
                    for e in json.loads(poll_raw).get("entries", [])]
        except (ValueError, AttributeError):
            poll = None
    return {
        "skool_id": skool_id,
        "name": p.get("name", ""),  # URL slug, NOT the display title
        # The human-readable title and body live in metadata; without them a
        # post record is just a slug and an AI can't summarize anything.
        "title": meta.get("title", ""),
        "content": meta.get("content", ""),
        "post_type": p.get("postType", ""),
        "group_id": p.get("groupId", ""),
        "user_id": p.get("userId", ""),
        "user_name": u.get("name", ""),
        "root_id": root_id,
        "is_toplevel": root_id == "" or root_id == skool_id,
        "comments": int(meta.get("comments", 0) or 0),
        "upvotes": int(meta.get("upvotes", 0) or 0),
        "poll": poll,
        "attachments": meta.get("attachments", ""),
        "files": _files(meta),
        # Skool-hosted videos, id only — the playable/transcribable handles sit
        # outside the post object, in the detail page's postTree.videos.
        "video_ids": [v for v in (meta.get("videoIds")
                                  or meta.get("video_ids") or "").split(",") if v],
        "created_at": _ns_or_iso_to_dt(p.get("createdAt")),
        # The feed's category (Skool: label). Name via SkoolClient.post_categories.
        "category_id": p.get("labelId") or meta.get("labels") or "",
        # Skool's own "New comment" badge for the logged-in viewer.
        "has_new_comments": bool(meta.get("hasNewComments")),
    }


# Local part, "@", dotted domain. The domain must end in a label, so a full stop
# closing a sentence stays outside the match.
#
# The local part is what RFC 5322 allows. Either a run of "atext" characters and
# dots (`\w` keeps non-ASCII names working), taken whole: the lookbehind lets a
# match start only where such a run starts, so a long text without an "@" is read
# once and not once per start position (that was quadratic). Or the quoted form,
# `"anna smith"@example.com`, at most 64 characters between the quotes (the RFC's
# limit for a local part, and what keeps this branch linear too). Its closing quote
# may be escaped (`\"`), which is how it arrives inside a JSON text. Its opening
# quote does not follow a word character or a quote: that keeps the end of a JSON
# key in `"key":"@handle.name"` from being taken for one, but only when the key
# ends in a word character. After any other character (`"a key!":"@handle.name"`)
# the key's closing quote, the colon and the value's opening quote are read as a
# quoted local part and masked: too much hidden in a rare text, never too little.
_LOCAL_CHARS = r"\w.!#$%&'*+/=?^`{|}~\-"
_EMAIL_RE = re.compile(
    r"(?:(?<![" + _LOCAL_CHARS + r"])[" + _LOCAL_CHARS + r"]+"
    r'|(?<![\w"])"(?:[^"\\\r\n]|\\[^\r\n]){0,64}?\\?")'
    r"@[\w\-]+(?:\.[\w\-]+)+")


def _mask_match(mo: re.Match) -> str:
    # The LAST "@" splits the address: a quoted local part may hold one itself.
    address = mo.group(0)
    return address[0] + "***" + address[address.rindex("@"):]


def mask_email(text):
    """Hide the local part of every email address in ``text``.

    ``anna@example.com`` -> ``a***@example.com``: first character and domain
    stay, mostly enough to tell two applicants apart and to see where they
    signed up, not enough to write to them. A sign glued to the address counts
    as its first character (``email=anna@example.com`` -> ``e***@example.com``),
    and of a quoted local part the first character is its quote:
    ``"anna smith"@example.com`` -> ``"***@example.com``. Text without an
    address comes back unchanged, a text with several gets all of them masked,
    and anything that is not a string (``None``, a number) passes through.
    """
    if not isinstance(text, str):
        return text
    return _EMAIL_RE.sub(_mask_match, text)


def _mask_email_field(value):
    """``mask_email`` for a field that IS an email answer.

    A value that carries no address shape ("anna at example dot com") would
    pass ``mask_email`` untouched, but the question asked for an email, so the
    value is not let through: first character and ``***`` remain.
    """
    masked = mask_email(value)
    if masked == value and isinstance(value, str) and value.strip():
        return value.strip()[0] + "***"
    return masked


def join_request(user: dict, *, reveal_email: bool = False) -> dict:
    """Flatten one pending user from ``-/pending.json`` (docs/API.md §6.5).

    The application is the ``member`` block: ``member.id`` is what approving
    or declining needs, ``metadata.survey`` a JSON string with the answered
    join questions, ``highRiskScore`` Skool's own spam flag.

    Email addresses come out masked (``mask_email``): ``email_answer``, every
    answer to a question of type ``email`` and any address typed into another
    answer. ``reveal_email=True`` returns them as Skool sent them. This reads
    the RAW user; the result is already flat and never goes through ``scrub``
    (``num_requests`` is one of scrub's admin keys).
    """
    m = user.get("member") or {}
    md = m.get("metadata") or {}
    try:
        answers = (json.loads(md.get("survey") or "{}") or {}).get("survey") or []
    except (TypeError, ValueError):
        answers = []

    def answer(a: dict):
        value = a.get("answer", "")
        if reveal_email:
            return value
        return _mask_email_field(value) if a.get("type") == "email" else mask_email(value)

    email_answer = m.get("searchAnswer", "")
    return {
        "member_id": m.get("id", ""),
        "user_id": user.get("id", ""),
        "name": user.get("name", ""),
        "first_name": user.get("firstName", ""),
        "last_name": user.get("lastName", ""),
        "bio": (user.get("metadata") or {}).get("bio", ""),
        "requested_at": _ns_or_iso_to_dt(md.get("requestedAt")),
        "location": md.get("requestLocation", ""),
        "risk_flag": bool(md.get("highRiskScore")),
        "num_requests": md.get("numRequests"),
        "source": md.get("attrSrcComp", ""),
        "email_answer": email_answer if reveal_email else _mask_email_field(email_answer),
        "answers": [{"question": a.get("question", ""), "type": a.get("type", ""),
                     "answer": answer(a)} for a in answers if isinstance(a, dict)],
    }


# Owner revenue badges on the skoolers board (docs/API.md §6.3).
MRR_BADGES = {
    "clover": ("🍀", "$3k+"),
    "liftoff": ("🚀", "$10k+"),
    "crown": ("👑", "$30k+"),
    "diamond": ("💎", "$100k+"),
    "fire": ("♦️", "$300k+"),
    "goat": ("🐐", "$1m+"),
}


def revenue_row(row: dict) -> dict:
    """Flatten one skoolers "games" row (docs/API.md §6.1). MRR in whole dollars."""
    user = row.get("user") or {}
    group = row.get("group") or {}
    status = (user.get("metadata") or {}).get("mrrStatus") or ""
    emoji, floor = MRR_BADGES.get(status, ("", ""))
    slug = group.get("name", "")
    return {
        "global_rank": row.get("globalRank"),
        "category_rank": row.get("categoryRank"),
        "category": row.get("category", ""),
        "community": slug,
        "community_name": (group.get("metadata") or {}).get("displayName", ""),
        "owner": f"{user.get('firstName', '')} {user.get('lastName', '')}".strip(),
        "owner_handle": user.get("name", ""),
        "owner_badge": f"{emoji} {status} ({floor})" if emoji else status,
        "mrr_usd": round((row.get("mrr") or 0) / 100),
        "mrr_growth_usd": round((row.get("mrrGrowth") or 0) / 100),
        "traffic": row.get("traffic"),
        "url": f"https://www.skool.com/{slug}" if slug else "",
    }


# get_leaderboard's period -> the board and the viewer's entry in pageProps.
LEADERBOARD_PERIODS = {
    "all": ("allTime", "selfAllTime"),
    "30d": ("past30Days", "self30Days"),
    "7d": ("past7Days", "self7Days"),
}


def leaderboard(pp: dict, period: str = "all") -> dict:
    """Flatten a community's leaderboards page for one period (docs/API.md §1.10).

    ``points`` on rows and on ``me`` are the points earned in that period;
    ``total_points``/``level`` are the viewer's standing overall, from
    ``self.metadata.spData`` (there even when Skool doesn't rank the viewer).
    Only the listed fields leave here: the raw rows carry whole profiles and
    the viewer's own row carries payout and affiliate ids.
    """
    board_key, self_key = LEADERBOARD_PERIODS[period]
    board = pp.get(board_key) or {}
    rows = []
    for r in board.get("users") or []:
        u = r.get("user") or {}
        rows.append({
            "rank": r.get("rank"),
            "handle": u.get("name", ""),
            "name": f"{u.get('firstName', '')} {u.get('lastName', '')}".strip(),
            "points": r.get("points"),
            "level": int(_sp_data(u.get("metadata") or {}).get("lv", 0) or 0),
        })

    mine = pp.get(self_key) or {}
    sp = _sp_data(((pp.get("self") or {}).get("metadata")) or {})
    level = int(sp.get("lv", 0) or 0)
    # Level 9 is the top; Skool still sends a pnl for it, which means nothing.
    nxt = sp.get("pnl") if 0 < level < 9 else None
    total = sp.get("pts")
    me = {
        "rank": mine.get("rank"),
        "points": mine.get("points"),
        "level": level or None,
        "total_points": total,
        "next_level_at": nxt,
        "points_to_next_level": max(nxt - total, 0) if nxt is not None and total is not None else None,
    }
    if not mine:
        me["note"] = ("not ranked on this board: Skool leaves owners and admins off, "
                      "and members without points in this period")

    levels = [{
        "level": lv.get("number"),
        "name": lv.get("title") or lv.get("name") or f"Level {lv.get('number')}",
        "percent_of_members": lv.get("percentOfMembers"),
        "unlocks": [a.get("name", "") for a in lv.get("actions") or []],
    } for lv in pp.get("groupLevels") or []]

    return {"period": period, "updated_at": board.get("updatedAt"),
            "rows": rows, "me": me, "levels": levels}


def search_member(hit: dict) -> dict:
    """Flatten one member hit from ``/-/search.json?t=members``.

    Unlike ``members.json`` (a user with ``member`` inside), a search hit is
    the membership with the person under ``user``. Turned inside out here so
    it comes out exactly like a ``list_members`` record, plus ``member_id`` —
    the membership id that acting on a member (approve, role) needs.
    """
    user = dict(hit.get("user") or {})
    user["member"] = {"role": hit.get("role", ""), "groupId": hit.get("groupId", ""),
                      "approvedAt": hit.get("approvedAt")}
    return {**member(user), "member_id": hit.get("id", "")}


def search_user(hit: dict) -> dict:
    """Flatten one ``users[]`` entry of ``POST /search/users`` (docs/API.md §5.13).

    The entry is a user object, like the ones in ``members.json``, but api2 spells
    the top-level names snake_case (``first_name``) where the Next.js routes use
    camelCase: both are read. The record has exactly the fields of ``member()``,
    so no ``email`` and no other contact data can come along. Whether a hit also
    carries the membership is not known (§5.13 lists it as open): ``role`` and
    ``group_id`` come out as they are delivered, and an empty one means "not
    delivered", not "has no role".
    """
    user = dict(hit)
    for camel, snake in (("firstName", "first_name"), ("lastName", "last_name")):
        user[camel] = _either(user, camel, snake, "")
    return member(user)


def comments(merged: dict) -> list[dict]:
    """Flatten a merged comment tree into a list of comment records.

    Walks recursively, setting ``parent_id`` so replies point at their parent
    comment (or the post itself for first-layer comments). api2 uses
    snake_case, so we read snake_case first, camelCase as fallback.
    """
    out: list[dict] = []
    pinned = ((merged.get("pinned_post_tree") or {}).get("children")) or []
    children = ((merged.get("post_tree") or {}).get("children")) or []
    _walk_comments(pinned + children, "", out)
    seen: set = set()
    return [c for c in out if not (c["skool_id"] in seen or seen.add(c["skool_id"]))]


# Skool's paid tiers by number (docs/API.md §5.11, §7.7).
_TIER_GATES = {1: "Standard and up", 2: "Premium and up", 3: "VIP only"}


def course_access(md: dict) -> dict:
    """Who can open a course, in words, from its ``metadata`` (docs/API.md §7.7).

    ``access``, plus ``min_level`` / ``min_tier`` where Skool names one. What
    Skool left out or catknows does not know is said, never guessed; 3 and 4
    are read from Skool's page code only.
    """
    privacy = md.get("privacy")
    level = _either(md, "minAccessLevel", "min_access_level", 0) or 0
    tier = _either(md, "minTier", "min_tier", 0) or 0
    if privacy == 0:
        access = "open to all members"
    elif privacy == 1:
        access = (_TIER_GATES.get(tier, f"from tier {tier} up (name not known)") if tier
                  else "private (Skool names no tier)")
    elif privacy == 2:
        access = ("open to all members (from level 1, where everyone starts)" if level == 1
                  else f"from level {level}" if level
                  else "from a level (Skool did not say which)")
    elif privacy == 3:
        access = "purchase (not tested by catknows)"
    elif privacy == 4:
        access = "opens after some time (not tested by catknows)"
    elif privacy is None:
        access = "unknown (Skool sent no privacy value)"
    else:
        access = f"unknown (Skool's privacy value {privacy})"
    out = {"access": access}
    if level:
        out["min_level"] = level
    if tier:
        out["min_tier"] = tier
    return out


def _walk_comments(nodes: list, explicit_parent: str, out: list) -> None:
    for node in nodes:
        p = node.get("post") or {}
        skool_id = p.get("id")
        if not skool_id:
            continue
        u = p.get("user") or {}
        meta = p.get("metadata") or {}
        root_id = p.get("root_id") or p.get("rootId") or ""
        parent_id = explicit_parent or root_id
        out.append({
            "skool_id": skool_id,
            # Body is in metadata.content; `name` is a slug-ish title that is
            # None on real comments (only the self-check's fixtures set it).
            "text": meta.get("content") or p.get("name") or "",
            "user_id": p.get("user_id") or p.get("userId") or "",
            "user_name": u.get("name", ""),
            "root_id": root_id,
            "parent_id": parent_id,
            "upvotes": int(meta.get("upvotes", 0) or 0),
            "created_at": _micros_to_dt(p.get("created_at") or p.get("createdAt")),
            # Bilder/GIFs: ids in ``attachments``, Name/Typ/URL in ``attachments_data`` (wie bei DMs)
            "attachments": meta.get("attachments") or "",
            "files": _files(meta),
        })
        sub = node.get("children") or []
        if sub:
            _walk_comments(sub, skool_id, out)


_USER_TAG = re.compile(r"obj://user/([^)\s]+)")


def member_exchange(merged: dict, member_id: str, me: str, post_by: str) -> list[dict]:
    """What a member wrote in one thread and what ``me`` wrote to them, strand by strand.

    A strand is a top-level comment with its replies. All of the member's
    comments are kept. One of mine is kept when it

    - tags the member, or
    - tags nobody and is a top-level comment under the member's own post, a
      reply under the member's comment, the comment the member replied to, or a
      reply that came after the member joined the strand.

    Under the member's own post or comment, one that tags only other people is
    kept too, marked ``tags_others``: it may still answer the member. Everything
    else is somebody else's talk. A reply whose top-level comment is not kept
    carries ``under``: who wrote that comment, and its text.
    """
    rows = comments(merged)
    ids = {r["skool_id"] for r in rows}
    strands: dict[str, list[dict]] = {}
    for r in rows:
        top = r["parent_id"] if r["parent_id"] in ids else r["skool_id"]
        strands.setdefault(top, []).append(r)
    out: list[dict] = []
    for top, strand in strands.items():
        head = strand[0]
        theirs = any(r["user_id"] == member_id for r in strand)
        joined = False  # the member has written in this strand by now
        kept = []
        for r in strand:
            is_top = r["skool_id"] == top
            tags = set(_USER_TAG.findall(r["text"]))
            row = {"from": "member", "text": r["text"], "created_at": r["created_at"],
                   "comment_id": r["skool_id"]}
            if r["user_id"] == member_id:
                joined = True
            elif not me or r["user_id"] != me:
                continue
            else:
                row["from"] = "you"
                on_theirs = (post_by == member_id) if is_top else head["user_id"] == member_id
                if member_id in tags:
                    pass
                elif tags:
                    if not on_theirs:
                        continue
                    row["tags_others"] = True
                elif not (on_theirs or joined or (is_top and theirs)):
                    continue
            if not is_top:
                row["reply_to"] = top
            if r["files"] or r["attachments"]:
                row["has_attachment"] = True
            kept.append(row)
        if kept and top not in {k["comment_id"] for k in kept}:
            kept[0]["under"] = {"by": "you" if me and head["user_id"] == me
                                else head["user_name"], "text": head["text"]}
        out.extend(kept)
    return out


def like(user: dict, post_skool_id: str) -> dict:
    """Flatten one raw ``users[]`` liker into a like record (mixed case)."""
    return {
        "post_skool_id": post_skool_id,
        "user_skool_id": str(user.get("id", "")),
        "user_name": user.get("name", ""),
        "user_first_name": user.get("first_name") or user.get("firstName", ""),
        "user_last_name": user.get("last_name") or user.get("lastName", ""),
    }


def profile(user: dict) -> dict:
    """Flatten a raw ``pageProps.currentUser`` into a profile record."""
    pd = user.get("profileData") or {}
    m = pd.get("member") or {}
    return {
        "skool_id": user.get("id", ""),
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "first_name": user.get("firstName", ""),
        "last_name": user.get("lastName", ""),
        "role": _role(m.get("role", "")),
        "total_posts": int(pd.get("totalPosts", 0) or 0),
        "total_followers": int(pd.get("totalFollowers", 0) or 0),
        "total_following": int(pd.get("totalFollowing", 0) or 0),
        "total_contributions": int(pd.get("totalContributions", 0) or 0),
        "total_groups": int(pd.get("totalGroups", 0) or 0),
        "groups_member_of": _slugs(pd.get("groupsMemberOf")),
        "groups_created_by_user": _slugs(pd.get("groupsCreatedByUser")),
    }


def follow(entry: dict, direction: str) -> dict:
    """Flatten one ``follows.list[]`` entry to the person on the far side.

    A followers entry is ``{src: follower, dst: profile owner}``, a following
    entry the reverse. Only the far side is returned: the owner's side is their
    full user object, and on your own profile that includes your email and
    payout id. ``you_follow`` is the viewer's relation to that person — the
    same flag the Follow button on the list reads.
    """
    other = entry.get("src" if direction == "followers" else "dst") or {}
    meta = other.get("metadata") or {}
    return {
        "skool_id": other.get("id", ""),
        "name": other.get("name", ""),
        "first_name": other.get("firstName", ""),
        "last_name": other.get("lastName", ""),
        "bio": meta.get("bio", ""),
        "location": meta.get("location", ""),
        "picture_url": meta.get("pictureProfile", ""),
        "you_follow": bool(entry.get("following")),
    }


_PREVIEW_CHARS = 280


def about_media(lp_attachments_data) -> list[dict]:
    """The pictures and videos of an About page, in order (docs/API.md §5.14).

    ``currentGroup.metadata.lpAttachmentsData`` is a JSON *string*
    ``{attachments_data: [{id, landing_page_attachment_type, image{...},
    video{...}}]}``. Each entry becomes ``{attachment_id, kind, url}``; anything
    unreadable gives an empty list.
    """
    data = lp_attachments_data
    if isinstance(data, str):
        try:
            data = json.loads(data or "{}")
        except ValueError:
            return []
    if isinstance(data, dict):
        data = data.get("attachments_data") or data.get("attachmentsData") or []
    out = []
    for a in data if isinstance(data, list) else []:
        if not isinstance(a, dict):
            continue
        kind = a.get("landing_page_attachment_type") or a.get("landingPageAttachmentType")
        image, video = a.get("image") or {}, a.get("video") or {}
        url = (image.get("original_url") or image.get("originalUrl")
               or video.get("video_url") or video.get("videoUrl") or "")
        out.append({"attachment_id": a.get("id", ""),
                    "kind": "image" if kind == 1 else "video", "url": url})
    return out


def notification(msg: dict) -> dict:
    """Flatten one ``/self/notifications`` message (docs/API.md §1.7).

    The useful part is a JSON *string* in ``metadata.data``. ``post_id`` there
    is the object the notification is about — the comment for a mention in a
    reply — and ``root_post_id`` the post it hangs under, so a comment is the
    case where the two differ. The community slug is NOT in the payload: it is
    the first segment of ``link_as`` (the display name is not a slug: a
    "Some Group" can be ``some-group-1234``). ``target`` is shaped so it goes
    straight into get_post (community + post_name) and get_post_comments
    (community + post_id).
    """
    try:
        data = json.loads((msg.get("metadata") or {}).get("data") or "{}")
    except (TypeError, ValueError):
        data = {}
    link = data.get("link_as") or ""
    parts = link.split("?", 1)[0].strip("/").split("/")
    root = data.get("root_post_id") or ""
    obj = data.get("post_id") or ""
    content = (data.get("content") or "").strip()
    if len(content) > _PREVIEW_CHARS:
        content = content[:_PREVIEW_CHARS].rstrip() + "…"
    return {
        "id": msg.get("id", ""),
        "kind": msg.get("action") or data.get("action", ""),
        "what": data.get("text", ""),
        "who": data.get("display_name", ""),
        "who_id": data.get("src_user_id", ""),
        "when": _ns_or_iso_to_dt(msg.get("created_at")),
        "unread": bool(msg.get("unread")),
        "community": parts[0] if parts and parts[0] else "",
        "community_name": data.get("group_display_name", ""),
        "preview": content,
        "target": {
            "post_id": root,
            "comment_id": obj if obj and obj != root else "",
            # Only a post link has a second segment that is a post; /-/pending
            # and friends are pages, not posts.
            "post_name": parts[1] if root and len(parts) > 1 and parts[1] != "-" else "",
            "url": f"https://www.skool.com{link}" if link else "",
        },
    }


def _slugs(groups) -> list[str]:
    """Normalize a groups array to a plain list of slugs.

    Skool sends either ["slug1", ...] or [{"name": "slug1", ...}, ...].
    """
    if not isinstance(groups, list):
        return []
    out = []
    for g in groups:
        if isinstance(g, str) and g:
            out.append(g)
        elif isinstance(g, dict) and g.get("name"):
            out.append(g["name"])
    return out


# Skool's five pricing models, in the order of the Preise settings UI.
# Older groups may carry no membershipModel at all -> passed through as None.
_MEMBERSHIP_MODELS = {1: "free", 2: "paid", 3: "freemium", 4: "tiers", 5: "one_time"}


def maybe_json(val):
    """Skool nests JSON as *strings* inside metadata (displayPrice, owner,
    event location, ...). Parse when it is one, pass through otherwise."""
    if isinstance(val, str):
        try:
            return json.loads(val)
        except (json.JSONDecodeError, ValueError):
            return val
    return val


def about_pricing(data: dict) -> dict:
    """Membership model, price and tiers from a raw about payload.

    Paid (2) and tiers (4) groups carry ``displayPrice`` on
    ``currentGroup.metadata`` — for tiers it is the entry price. Freemium
    groups (3) never do — joining is free, and the tiers in
    ``pageProps.groupMembershipProducts`` only carry billing-product *ids*,
    not amounts, so ``price`` stays None for them.

    ``tiers`` lists every product with its ``benefits`` as Skool stores them
    and ``active`` (False once a product was switched off). Free and freemium
    communities get one more entry, last, ``tier: "free"``, with the free
    tier's lines from ``metadata.freeBenefits``.
    """
    # ponytail: tier amounts would need an api2 billing-products call; add if needed
    pp = data.get("pageProps") or {}
    md = (pp.get("currentGroup") or {}).get("metadata") or {}
    price = maybe_json(md.get("displayPrice"))
    model = _MEMBERSHIP_MODELS.get(md.get("membershipModel"), md.get("membershipModel"))
    tiers = [
        {
            "tier": p.get("tier"),
            "benefits": maybe_json((p.get("metadata") or {}).get("benefits")),
            "active": product_active(p),
        }
        for p in pp.get("groupMembershipProducts") or []
    ]
    # The free tier has no product: its lines live on the group itself. Appended
    # last so the paid entries keep their places; only where a free tier exists.
    if model in _FREE_TIER_MODELS:
        tiers.append({"tier": "free", "benefits": maybe_json(md.get("freeBenefits")) or [],
                      "active": True})
    return {
        "membership_model": model,
        "price": price,
        "tiers": tiers,
    }


# Models whose pricing cards include a free tier. A "tiers" community also
# carries `freeBenefits`, but there it is a leftover nobody sees.
_FREE_TIER_MODELS = ("free", "freemium")


def product_active(product: dict) -> bool:
    """True while a membership product is on sale (``deactivatedAt`` empty).

    Skool never deletes a product: a new price is a new product and the old one
    gets ``deactivatedAt``. Go's zero time (``0001-01-01…``) counts as empty.
    """
    off = product.get("deactivatedAt")
    return not off or str(off).startswith("0001-01-01")


def benefit_lines(value) -> list[str]:
    """Benefit lines from a JSON string or a list, exactly as Skool stores them.

    Each line normally ends in ``"\n"``, some in ``"\n\n"`` (an empty line
    after it on the card), so the endings are kept: comparing and writing back
    must not lose one.
    """
    value = maybe_json(value)
    if not isinstance(value, list):
        return []
    return [b for b in value if isinstance(b, str)]


_GROUP_GUARD_FIELDS = ("displayName", "description", "membershipModel", "privacy",
                       "displayPrice", "freeTrialEnabled", "logoUrl")
_PRODUCT_GUARD_FIELDS = ("id", "tier", "monthlyBpId", "annualBpId", "oneTimeBpId",
                         "activatedAt", "deactivatedAt")


def group_guard(data: dict) -> dict:
    """What a benefits write must leave alone, from a raw about payload.

    The community's name, display name, description, pricing model, privacy,
    entry price, trial switch, icon, and per product its id, tier, billing ids
    and on/off dates. Benefit lines are left out: they are what changes.
    """
    pp = data.get("pageProps") or {}
    group = pp.get("currentGroup") or {}
    md = group.get("metadata") or {}
    out = {"name": group.get("name")}
    out.update({f: md.get(f) for f in _GROUP_GUARD_FIELDS})
    out["products"] = [{f: p.get(f) for f in _PRODUCT_GUARD_FIELDS}
                       for p in pp.get("groupMembershipProducts") or []]
    return out


def group_changes(before: dict, after: dict) -> dict:
    """``{field: {"before", "after"}}`` for every `group_guard` field that differs."""
    b, a = group_guard(before), group_guard(after)
    return {k: {"before": b[k], "after": a.get(k)} for k in b if b[k] != a.get(k)}


def tier_benefits(data: dict, tier: str) -> dict:
    """The benefit lines one tier shows now, and where they are written.

    ``{"tier", "product_id", "benefits"}`` from a raw about payload.
    ``product_id`` is "" for ``free`` (its lines are on the group) and the one
    ACTIVE product of a paid tier otherwise. Raises ``ValueError`` when the
    community has no such tier, only switched-off products for it, or more
    than one active product (which one to change would be a guess).
    """
    pp = data.get("pageProps") or {}
    md = (pp.get("currentGroup") or {}).get("metadata") or {}
    model = _MEMBERSHIP_MODELS.get(md.get("membershipModel"), md.get("membershipModel"))
    if tier == "free":
        if model not in _FREE_TIER_MODELS:
            raise ValueError(f"this community has no free tier (pricing model: {model})")
        return {"tier": "free", "product_id": "",
                "benefits": benefit_lines(md.get("freeBenefits"))}
    products = [p for p in pp.get("groupMembershipProducts") or [] if p.get("tier") == tier]
    active = [p for p in products if product_active(p)]
    if not active:
        off = f" ({len(products)} switched off)" if products else ""
        raise ValueError(f"this community has no active {tier} tier{off}")
    if len(active) > 1:
        raise ValueError(f"this community has {len(active)} active {tier} products; "
                         "which one to change is not clear")
    product = active[0]
    if not product.get("id"):
        raise ValueError(f"the {tier} tier came without a product id")
    return {"tier": tier, "product_id": product["id"],
            "benefits": benefit_lines((product.get("metadata") or {}).get("benefits"))}


_UNREADABLE_SURVEY = "the community's join questions came in a form catknows cannot read"


def join_questions(data: dict) -> dict:
    """The questions a community asks people who request to join (docs/API.md §6.5d).

    ``{"enabled", "updated_at", "questions": [{"question", "type", "options"}]}``
    from a RAW about payload: ``metadata.surveyEnabled`` and the JSON string
    ``metadata.survey`` (``{"updated_at", "survey": [...]}``). ``options`` is
    ``[]`` for ``text`` and ``email``. Texts come exactly as stored, spaces
    included, so a read can be written back unchanged.

    This reads the raw payload BEFORE `scrub`, which drops every ``survey`` key
    (members' answers share the name). Only the community's own question list
    is read, never a member object.

    Only a page whose ``currentGroup.metadata`` is there and carries no
    ``survey`` means "no questions". Anything else that cannot be read raises
    ``ValueError``: a page without ``currentGroup`` or ``metadata`` (a
    redirect, an empty answer), a ``survey`` that is not the JSON object
    above, a question that is not a non-empty text, a ``type`` that is not
    text, options that are not a list of texts, or a ``surveyEnabled`` other
    than 0, 1, true, false or missing. Writing on top of a list nobody could
    read would be a guess.
    """
    pp = data.get("pageProps") if isinstance(data, dict) else None
    group = pp.get("currentGroup") if isinstance(pp, dict) else None
    md = group.get("metadata") if isinstance(group, dict) else None
    if not isinstance(md, dict):
        raise ValueError(_UNREADABLE_SURVEY + " (the page has no community data)")
    switch = md.get("surveyEnabled")
    if not (switch is None or isinstance(switch, bool)
            or (type(switch) is int and switch in (0, 1))):
        raise ValueError(_UNREADABLE_SURVEY + " (the on/off switch)")
    raw = md.get("survey")
    parsed = maybe_json(raw) if raw not in (None, "") else {}
    if not isinstance(parsed, dict):
        raise ValueError(_UNREADABLE_SURVEY)
    items = parsed.get("survey")
    items = [] if items is None else items
    updated = parsed.get("updated_at")
    if not isinstance(items, list) or not isinstance(updated, (str, type(None))):
        raise ValueError(_UNREADABLE_SURVEY)
    questions = []
    for q in items:
        if not isinstance(q, dict):
            raise ValueError(_UNREADABLE_SURVEY)
        text, kind, options = q.get("question"), q.get("type"), q.get("options")
        options = [] if options is None else options
        if not (isinstance(text, str) and text.strip() and isinstance(kind, str) and kind
                and isinstance(options, list) and all(isinstance(o, str) for o in options)):
            raise ValueError(_UNREADABLE_SURVEY)
        questions.append({"question": text, "type": kind, "options": list(options)})
    return {"enabled": bool(switch), "updated_at": updated or "", "questions": questions}


def _either(d: dict, camel: str, snake: str, default=None):
    """Read a field that Skool spells differently per endpoint.

    ``self/groups`` returns snake_case (``display_name``, ``total_members``)
    while other endpoints return camelCase. Reading only one spelling silently
    yields None/0 — which is exactly how blank names and 0-member counts
    shipped. Accept both; the self-check fixtures cover both spellings.
    """
    v = d.get(camel)
    return d.get(snake, default) if v is None else v


def my_community(group: dict, my_user_id: str = "") -> dict:
    """Flatten one ``self/groups`` entry into "a community I'm in" record.

    Two fields do NOT live where they look like they do. ``group.role`` does
    not exist in this payload at all, and ``group.created_at`` is when the
    *community* was founded, not when you joined it. Both really live in
    ``metadata.member`` — a JSON *string* holding your membership row
    (``role``, ``created_at``). Reading the outer fields is how every
    community came back as "member", joined on its founding date.

    Owners are a special case: Skool lists them as ``group-admin`` in
    ``metadata.member``, so ``metadata.owner`` (a user UUID, sometimes a JSON
    string) against your own id still wins and yields ``role: "owner"``.

    ``archived`` matters to a caller because an archived community stays
    readable while posting, commenting and liking are off. Skool states it
    twice, outer ``archived`` (bool) and ``metadata.archived`` (1), and this
    record used to pass on neither, so an agent could not tell a read-only
    community from a live one until a write failed.
    """
    meta = group.get("metadata") or {}
    owner = maybe_json(meta.get("owner"))
    if isinstance(owner, dict):  # some payloads nest the id
        owner = owner.get("id") or owner.get("userId") or ""
    member = maybe_json(meta.get("member"))
    if not isinstance(member, dict):
        member = {}
    role = _role(member.get("role") or group.get("role") or "")
    is_owner = bool(my_user_id and owner and owner == my_user_id)
    if is_owner:
        role = "owner"
    # No membership row means we do NOT know when you joined. The outer
    # created_at is the community's founding date, and returning it here is
    # what made every community look like a day-one join for two weeks. A
    # wrong date that looks real is worse than a gap: say None and flag it,
    # so a caller can tell "joined at founding" from "never read the row".
    joined = _either(member, "createdAt", "created_at")
    out = {
        "slug": group.get("name", ""),  # `name` is the slug, display_name is the label
        "display_name": _either(meta, "displayName", "display_name", ""),
        "role": role or "member",
        "total_members": int(_either(meta, "totalMembers", "total_members", 0) or 0),
        "is_owner": is_owner,
        "joined_at": _ns_or_iso_to_dt(joined),
        # Either spelling counts, and either alone is enough: measured live on
        # two archived communities, both carried both. `read_only` is NOT
        # derived here — no payload states it, and archived is the only
        # read-only case there is evidence for.
        "archived": bool(group.get("archived") or meta.get("archived")),
        "color": meta.get("color", ""),
        "logo_url": _either(meta, "logoUrl", "logo_url", ""),
    }
    if not member:
        # Same silence covers `role`: without the row it defaults to "member",
        # which reads as a fact but is only a guess. Owner is derived
        # separately from metadata.owner, so it stays trustworthy.
        out["incomplete"] = "metadata.member missing: joined_at unknown" + (
            "" if is_owner else ", role is a default and not measured"
        )
    return out


# -- secret scrubbing (docs/API.md §6.6) --------------------------------------
# Skool's page/api payloads carry credential-class fields that must NEVER leave
# a raw=True tool result or land in a log: cleartext Zapier keys, Stripe payout
# ids, billing/payment details, affiliate secrets, and Skool's own client-side
# platform API keys. `scrub` walks any payload and drops every such key by name,
# camelCase AND snake_case, at any depth. It is the single guard every raw path
# routes through — add a name here, not a pop() at each call site.

SECRET_KEYS = frozenset({
    # per-group / per-account secrets (§6.6)
    "apiKeys", "api_keys",
    "paymentCard", "payment_card",
    "billingEmail", "billing_email",
    "billingCycleEnd", "billing_cycle_end",
    # member.metadata, admin view: the email a paying member is billed under
    # and the Stripe subscription id
    "mbme", "msbs",
    # invoices: the card and the billed address
    "userPaymentMethod", "user_payment_method",
    "billedEmail", "billed_email",
    "payoutAccountId", "payout_account_id",
    "aflCode", "afl_code",
    "aflSetup", "afl_setup", "aflSetupStatus", "afl_setup_status",
    "aflUser", "afl_user", "aflPctAtJoin", "afl_pct_at_join",
    # the whole self-context blob (self.* holds all of the above, plus more)
    "self",
    # Skool's own client-side platform keys leaked via pageProps.env
    "env",
})

# Not credentials, but admin-side data about a PERSON: what Skool shows an admin
# on each member (join survey, the email they answered, where they came from and
# where they were, who approved them, how often they applied, an on-PC flag).
# Same rule as SECRET_KEYS: dropped by name at every depth, camelCase and
# snake_case. Normalizers read the RAW object before this runs (`join_request`
# turns `survey` into `answers`); their flat output is never scrubbed. Accepted
# side effect: a community's own join-QUESTION list is also called `survey`
# (docs/API.md §6.3) and is gone from raw About payloads; `join_questions`
# reads that list from the raw payload first, the scrub stays as it is.
PRIVATE_KEYS = frozenset({
    "survey",
    "searchAnswer", "search_answer",
    "attrComp", "attr_comp",
    "attrSrcComp", "attr_src_comp",
    "requestLocation", "request_location",
    "approvedBy", "approved_by",
    "numRequests", "num_requests",
    "onPc", "on_pc",
})

_SCRUBBED = SECRET_KEYS | PRIVATE_KEYS


def scrub(obj, keys=_SCRUBBED):
    """Recursively strip SECRET_KEYS and PRIVATE_KEYS from a payload (in place where possible).

    Returns the same object with credential-class and admin-side member keys
    removed at every depth, so a raw=True tool result can be handed to an AI or
    written to disk without leaking account secrets or member data. Idempotent;
    safe on any JSON-shaped structure. Raw Skool payloads only: a normalized
    record may legitimately carry a key of the same name (``num_requests``).

    ``keys`` is the set of names to drop; the default is the set above and every
    existing caller relies on it. One walker serves another set too
    (``strip_contact``), so the protection is never copied.
    """
    if isinstance(obj, dict):
        for key in list(obj.keys()):
            if key in keys:
                del obj[key]
            else:
                scrub(obj[key], keys)
    elif isinstance(obj, list):
        for item in obj:
            scrub(item, keys)
    return obj


# Contact data of a PERSON, dropped from raw member payloads the same way: by name,
# at every depth, in one place. Only what Skool is known to send: ``email`` (admins
# get it on member objects, docs/API.md §1.6). Normalizers never emit it anyway.
CONTACT_KEYS = frozenset({"email"})


def strip_contact(obj):
    """Recursively drop CONTACT_KEYS from a raw payload (in place): ``scrub`` with that set.

    For raw member output that must carry no address (``search_members(raw=True)``):
    ``scrub`` takes the credential-class and admin-side keys, this takes the
    contact keys, through the same walker. Returns the same object.
    """
    return scrub(obj, CONTACT_KEYS)


if __name__ == "__main__":
    # ponytail: self-check for the quirky bits — ns timestamps, mixed-case
    # likes, recursive comment parenting. Runs with `python -m catknows.normalize`.
    ns = 1_700_000_000_000_000_000
    assert _ns_or_iso_to_dt(ns).year == 2023, "nanosecond parse failed"
    assert _ns_or_iso_to_dt("2024-01-15T10:00:00Z").year == 2024, "ISO parse failed"

    ap = about_pricing({"pageProps": {
        "currentGroup": {"name": "g", "metadata": {"membershipModel": 3}},
        "groupMembershipProducts": [{"tier": "premium",
                                     "metadata": {"benefits": '["a"]'}}],
    }})
    assert ap["membership_model"] == "freemium", "freemium model map failed"
    assert ap["price"] is None, "freemium must have no join price"
    assert ap["tiers"][0]["benefits"] == ["a"], "tier benefits parse failed"
    assert ap["tiers"][0]["active"] is True, "a product without deactivatedAt is on sale"
    assert ap["tiers"][-1] == {"tier": "free", "benefits": [], "active": True}, ap
    paid = about_pricing({"pageProps": {"currentGroup": {"metadata": {
        "membershipModel": 2, "displayPrice": '{"amount":900}'}}}})
    assert paid["price"]["amount"] == 900, "paid displayPrice parse failed"
    assert paid["tiers"] == [], "a paid community has no free tier"
    assert not product_active({"deactivatedAt": "2026-11-01T10:00:00Z"})
    assert product_active({"deactivatedAt": "0001-01-01T00:00:00Z"}), "Go zero time is empty"
    assert benefit_lines('["a\\n","b\\n\\n"]') == ["a\n", "b\n\n"] == benefit_lines(["a\n", "b\n\n", 3])
    assert benefit_lines(None) == [] == benefit_lines("not json")
    jq = join_questions({"pageProps": {"currentGroup": {"metadata": {"surveyEnabled": 1,
        "survey": json.dumps({"updated_at": "2026-08-06T17:19:25Z", "survey": [
            {"question": "Mail ", "type": "email"},
            {"question": "Where from?", "type": "options", "options": ["A", "B"]}]})}}}})
    assert jq == {"enabled": True, "updated_at": "2026-08-06T17:19:25Z", "questions": [
        {"question": "Mail ", "type": "email", "options": []},
        {"question": "Where from?", "type": "options", "options": ["A", "B"]}]}, jq
    assert join_questions({"pageProps": {"currentGroup": {"metadata": {}}}}) == {
        "enabled": False, "updated_at": "", "questions": []}, "community data, no survey: none"
    for bad in ({}, {"pageProps": {}}, {"pageProps": {"__N_REDIRECT": "/x/about"}},
                {"pageProps": {"currentGroup": {}}},
                {"pageProps": {"currentGroup": {"metadata": None}}},
                {"pageProps": {"currentGroup": {"metadata": "text"}}},
                {"pageProps": {"currentGroup": {"metadata": {"survey": "{broken"}}}},
                {"pageProps": {"currentGroup": {"metadata": {"surveyEnabled": "0"}}}}):
        try:
            join_questions(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"an unreadable page must not pass for no questions: {bad}")

    m = member({"id": "u1", "name": "Ann", "member": {"role": "admin"},
                "metadata": {"online": True, "lastOffline": ns,
                             "spData": '{"pts":42,"lv":3}'}})
    assert m["points"] == 42 and m["level"] == 3, "spData points/level parse failed"
    assert m["is_online"] and m["role"] == "admin"
    # Skool's own names must map the same way on EVERY path — the member list
    # said "group-admin" while list_my_communities said "admin", so a caller
    # filtering for admins got different answers per tool. Verified live
    # against a community holding both roles.
    mod = member({"id": "u2", "member": {"role": "group-moderator"}})
    assert mod["role"] == "moderator", mod
    adm = member({"id": "u3", "member": {"role": "group-admin"}})
    assert adm["role"] == "admin", adm
    prof = profile({"id": "u4", "profileData": {"member": {"role": "group-moderator"}}})
    assert prof["role"] == "moderator", prof

    # leaderboard: flat rows, the viewer's payout id never comes along.
    lb = leaderboard({"allTime": {"users": [{"rank": 1, "points": 9, "user": {
        "name": "a", "metadata": {"spData": '{"lv":2}'}}}]},
        "self": {"metadata": {"payoutAccountId": "acct", "spData": '{"pts":7,"lv":2,"pnl":20}'}}})
    assert lb["rows"][0]["level"] == 2 and lb["me"]["points_to_next_level"] == 13, lb
    assert "acct" not in json.dumps(lb), "leaderboard leaked the payout id"

    # follows: the far side only — the owner's side carries their email.
    me = {"id": "me", "name": "owner", "email": "owner@x", "metadata": {"payoutAccountId": "acct"}}
    fan = {"id": "f1", "name": "fan", "firstName": "F", "metadata": {"bio": "hi"}}
    fr = follow({"src": fan, "dst": me, "following": False}, "followers")
    assert fr["name"] == "fan" and fr["bio"] == "hi" and not fr["you_follow"], fr
    fg = follow({"src": me, "dst": fan, "following": True}, "following")
    assert fg["name"] == "fan" and fg["you_follow"], fg
    assert "owner@x" not in str(fr) + str(fg) and "acct" not in str(fr) + str(fg)

    # DM message: body, sender and attachments all sit in metadata, and the
    # attachment id is a comma-joined string like a post's — not an array.
    dm = chat_message({
        "id": "m1", "created_at": "2026-08-14T16:27:49.772220Z",
        "metadata": {
            "content": "hi", "src": "u9", "dst": "u8", "attachments": "f1",
            "attachments_data": '[{"id":"f1","metadata":{"file_name":"a.pdf",'
                                '"content_type":"application/pdf",'
                                '"read_url":"https://x/a.pdf"}}]',
        },
    })
    # src/dst, NOT user/user_id — reading the wrong field blanks every author
    # and a whole conversation looks like one person wrote it.
    assert dm["from_user_id"] == "u9" and dm["to_user_id"] == "u8", dm
    assert dm["content"] == "hi" and dm["attachments"] == "f1", dm
    assert dm["files"][0]["file_name"] == "a.pdf", dm
    assert dm["files"][0]["url"] == "https://x/a.pdf", dm
    assert dm["created_at"].year == 2026, dm
    bare = chat_message({"id": "m2"})
    assert bare["content"] == "" and bare["files"] == [], bare

    # Poll post: vote counts ride in metadata.pollData as a JSON string.
    pp = post({"post": {"id": "p9", "metadata": {
        "title": "t", "poll": "poll1",
        "pollData": '{"entries":[{"text":"Ja","count":3},{"text":"Nein","count":1}],'
                    '"option_index":-1}'}}})
    assert pp["poll"] == [{"option": "Ja", "votes": 3},
                          {"option": "Nein", "votes": 1}], pp
    assert post({"post": {"id": "p0", "metadata": {}}})["poll"] is None

    # Post attachment, trimmed verbatim from a live detail page (17.08.). The trap: the OUTER key is camelCase
    # (attachmentsData) while the fields INSIDE the JSON string stay
    # snake_case — assuming one casing for both drops every file.
    ap = post({"post": {"id": "p8", "metadata": {
        "attachments": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
        "attachmentsData":
            '[{"id":"a1b2c3d4e5f60718293a4b5c6d7e8f90","metadata":'
            '{"content_type":"application/pdf",'
            '"file_name":"catknows_list_members_reliability_and_feature_spec.pdf",'
            '"read_url":"https://assets.skool.com/f/0a1b2c3d/1b2c3d4e",'
            '"src_content_length":60446}}]'}}})
    assert ap["attachments"] == "a1b2c3d4e5f60718293a4b5c6d7e8f90", ap
    assert ap["files"][0]["file_name"].endswith("feature_spec.pdf"), ap
    assert ap["files"][0]["content_type"] == "application/pdf", ap
    assert ap["files"][0]["url"].startswith("https://assets.skool.com/"), ap
    # The post LIST payload carries the id but no attachmentsData at all — the
    # record must still parse, with files simply empty (measured, not assumed).
    listed = post({"post": {"id": "p7", "metadata": {
        "attachments": "a1b2c3d4e5f60718293a4b5c6d7e8f90"}}})
    assert listed["attachments"] and listed["files"] == [], listed
    # videoIds is a comma-joined string; two-video posts are real (measured).
    assert post({"post": {"id": "p6", "metadata": {
        "videoIds": "a,b"}}})["video_ids"] == ["a", "b"]
    assert post({"post": {"id": "p5", "metadata": {"videoIds": ""}}})["video_ids"] == []

    lk = like({"id": 7, "name": "Bo", "firstName": "Bo"}, "p1")  # camelCase liker
    assert lk["user_first_name"] == "Bo" and lk["user_skool_id"] == "7"

    # Shaped like real api2 comments: body in metadata.content (`name` is
    # None there), created_at an ISO string — both were silently dropped once.
    tree = {"post_tree": {"children": [
        {"post": {"id": "c1", "name": None, "user_id": "u1", "root_id": "p1",
                  "created_at": "2026-08-08T16:59:44.650886Z",
                  "metadata": {"content": "hi"}},
         "children": [{"post": {"id": "c2", "name": None, "user_id": "u2",
                                "created_at": 1_754_000_000_000_000,
                                "metadata": {"content": "re"}}}]}]}}
    cs = comments(tree)
    assert len(cs) == 2, "recursive walk missed nested comment"
    assert cs[0]["parent_id"] == "p1", "first-layer parent should be the post"
    assert cs[1]["parent_id"] == "c1", "nested reply should point at its parent comment"
    assert cs[0]["text"] == "hi" and cs[1]["text"] == "re", "comment body must come from metadata.content"
    assert cs[0]["created_at"].year == 2026, "ISO comment timestamp must parse"
    assert cs[1]["created_at"].year == 2025, "microsecond comment timestamp must parse"

    # scrub: credential-class keys must vanish at every depth, both cases,
    # while ordinary data survives. This is the raw=True safety net.
    payload = {
        "pageProps": {
            "self": {"metadata": {"payoutAccountId": "acct_X"}},
            "env": {"STRIPE_PUBLISHABLE_KEY": "pk_live_X"},
            "currentGroup": {"metadata": {
                "displayName": "keep me", "billingEmail": "a@b.c",
                "apiKeys": ["zap_secret"], "paymentCard": {"last4": "4242"},
            }},
            "users": [{"name": "keep", "metadata": {
                "afl_code": "x", "payout_account_id": "acct_Y", "bio": "keep"}}],
        }
    }
    scrub(payload)
    pp = payload["pageProps"]
    assert "self" not in pp and "env" not in pp, "self/env must be dropped whole"
    md = pp["currentGroup"]["metadata"]
    assert md == {"displayName": "keep me"}, f"only non-secret group keys survive, got {md}"
    umd = pp["users"][0]["metadata"]
    assert umd == {"bio": "keep"}, f"user afl/payout must be dropped, got {umd}"
    import json as _json
    blob = _json.dumps(payload)
    for leak in ("acct_", "pk_live_", "zap_secret", "billingEmail", "4242"):
        assert leak not in blob, f"scrub leaked {leak!r}"

    # admin-side member fields go too, in both spellings and at any depth —
    # but the flat join_request record keeps its own `num_requests`, because
    # its raw input is read BEFORE scrub and its output is never scrubbed.
    adm = {"users": [{"name": "keep", "member": {
        "searchAnswer": "a@b.c", "approvedBy": "u0",
        "metadata": {"survey": "{}", "attrComp": "x", "attrSrcComp": "y",
                     "requestLocation": "z", "numRequests": 1, "onPc": 1, "role": "keep"}},
        "metadata": {"search_answer": "a@b.c", "approved_by": "u0", "attr_comp": "x",
                     "attr_src_comp": "y", "request_location": "z", "num_requests": 1,
                     "on_pc": 1, "bio": "keep"}}]}
    scrub(adm)
    assert adm == {"users": [{"name": "keep", "member": {"metadata": {"role": "keep"}},
                              "metadata": {"bio": "keep"}}]}, f"admin keys must go, got {adm}"
    assert not PRIVATE_KEYS & SECRET_KEYS, "the two lists must not overlap"
    jr = join_request({"id": "u1", "member": {"id": "m1", "searchAnswer": "ann@example.com",
                                              "metadata": {"numRequests": 2}}})
    assert jr["num_requests"] == 2, "normalized join request keeps num_requests"

    # member(): no email, even when the raw user carries one.
    assert "email" not in member({"id": "u5", "email": "ann@example.com"}), "member must not carry email"

    # mask_email: first character + domain stay, all addresses, text untouched.
    assert mask_email("anna@example.com") == "a***@example.com"
    assert mask_email("a@x.org, b@y.org.") == "a***@x.org, b***@y.org."
    assert mask_email("no address, just @handle") == "no address, just @handle"
    jm = join_request({"id": "u1", "member": {"id": "m1", "searchAnswer": "ann@example.com",
                       "metadata": {"survey": json.dumps({"survey": [
                           {"question": "q", "type": "email", "answer": "ann@example.com"}]})}}})
    assert jm["email_answer"] == "a***@example.com", jm
    assert jm["answers"][0]["answer"] == "a***@example.com", jm
    jc = join_request({"id": "u1", "member": {"id": "m1", "searchAnswer": "ann@example.com"}},
                      reveal_email=True)
    assert jc["email_answer"] == "ann@example.com", jc

    # my_community: shaped like a REAL self/groups entry — verified against live
    # api2 output, which is snake_case throughout. The fixtures used to be
    # camelCase, so the tests passed while production shipped blank names and
    # 0 members. `name` is the slug, the label lives in metadata.display_name,
    # and an owned group carries NO role at all (the owner id has to resolve it).
    # Even an owned group ships metadata.member (live: catnose lists the owner
    # as group-admin, joined on the founding day). Leaving it out of the fixture
    # is what let the founding-date fallback pass for correct.
    owned = my_community(
        {"name": "catnose", "created_at": "2025-01-02T03:04:05.000000Z",
         "metadata": {"display_name": "catknows.", "owner": "me-uuid",
                      "total_members": 29, "logo_url": "https://x/y.png",
                      "member": '{"role": "group-admin",'
                                ' "created_at": "2025-01-02T03:04:05.000000Z"}'}},
        my_user_id="me-uuid",
    )
    assert owned["slug"] == "catnose", owned
    assert owned["display_name"] == "catknows.", owned
    assert owned["role"] == "owner", f"owner has no role field, must be derived: {owned}"
    assert owned["is_owner"] is True and owned["total_members"] == 29, owned
    assert owned["joined_at"] and owned["joined_at"].year == 2025, owned
    assert owned["logo_url"] == "https://x/y.png", owned
    # Other endpoints spell the same fields camelCase — both must read.
    camel = my_community(
        {"name": "catnose", "createdAt": "2025-01-02T03:04:05.000000Z",
         "metadata": {"displayName": "catknows.", "owner": "me-uuid",
                      "totalMembers": 29, "logoUrl": "https://x/y.png",
                      "member": '{"role": "group-admin",'
                                ' "createdAt": "2025-01-02T03:04:05.000000Z"}'}},
        my_user_id="me-uuid",
    )
    assert camel == owned, f"camelCase and snake_case must normalize alike: {camel}"
    # Same group seen by somebody else: not the owner, keeps its stated role.
    other = my_community(
        {"name": "catnose", "role": "member",
         "metadata": {"displayName": "catknows.", "owner": "me-uuid"}},
        my_user_id="someone-else",
    )
    assert other["role"] == "member" and other["is_owner"] is False, other
    # Skool sometimes ships metadata.owner as a JSON string / nested object.
    nested = my_community(
        {"name": "g", "metadata": {"owner": '{"id": "me-uuid"}'}}, my_user_id="me-uuid"
    )
    assert nested["role"] == "owner", f"JSON-string owner must still resolve: {nested}"
    # No id to compare against: never claim ownership, fall back to member.
    unknown = my_community({"name": "g", "metadata": {"owner": "me-uuid"}})
    assert unknown["role"] == "member" and unknown["is_owner"] is False, unknown
    # metadata.member is a JSON *string* — role and join date both live in it.
    # Outer created_at is the community's founding date and must lose to it.
    admin = my_community(
        {"name": "some-group", "created_at": "2019-12-04T00:00:00.000000Z",
         "metadata": {"display_name": "Some Group", "owner": "someone-else",
                      "member": '{"role": "group-admin",'
                                ' "created_at": "2024-10-14T18:51:43.707306Z"}'}},
        my_user_id="me-uuid",
    )
    assert admin["role"] == "admin", f"group-admin must map to admin: {admin}"
    assert admin["joined_at"].year == 2024, f"joined_at must not be the founding date: {admin}"
    # Owner beats metadata.member, which lists owners as group-admin too.
    owner_admin = my_community(
        {"name": "catnose",
         "metadata": {"owner": "me-uuid", "member": '{"role": "group-admin"}'}},
        my_user_id="me-uuid",
    )
    assert owner_admin["role"] == "owner", f"owner must outrank group-admin: {owner_admin}"
    moderator = my_community(
        {"name": "g", "metadata": {"member": '{"role": "group-moderator"}'}}
    )
    assert moderator["role"] == "moderator", moderator
    # Unknown role values pass through instead of being swallowed into member.
    odd = my_community({"name": "g", "metadata": {"member": '{"role": "wat"}'}})
    assert odd["role"] == "wat", odd
    # Missing/unparseable metadata.member must NOT quietly become the founding
    # date. A member reported `skoolers` as 2019 (its founding) while having
    # joined in 2024 — that is this branch, and it used to assert 2019 as if it
    # were right. joined_at stays None and the record says why.
    for broken in ({}, {"member": "not json"}, {"member": None}):
        fb = my_community({"name": "g", "created_at": "2019-12-04T00:00:00.000000Z",
                           "metadata": broken})
        assert fb["joined_at"] is None, f"founding date must never pose as a join: {fb}"
        assert "incomplete" in fb, f"a missing membership row must be stated: {fb}"
        assert "role is a default" in fb["incomplete"], fb
        assert fb["role"] == "member", fb  # still a usable default, just flagged
    # Owners keep a trustworthy role even without the row (metadata.owner wins),
    # so the flag must not claim their role is guessed.
    own_norow = my_community({"name": "g", "metadata": {"owner": "me-uuid"}},
                             my_user_id="me-uuid")
    assert own_norow["role"] == "owner" and own_norow["joined_at"] is None, own_norow
    assert "role is a default" not in own_norow["incomplete"], own_norow
    # A real row never sets the flag, even when join == founding date (day-one
    # members exist: `some-group` founded 19:57, joined 20:41 the same day).
    dayone = my_community(
        {"name": "some-group", "created_at": "2024-11-25T19:57:07.561720Z",
         "metadata": {"member": '{"role": "member",'
                                ' "created_at": "2024-11-25T20:41:16.864147Z"}'}}
    )
    assert "incomplete" not in dayone, f"a present row is complete: {dayone}"
    assert dayone["joined_at"].day == 25 and dayone["joined_at"].hour == 20, dayone
    # archived: an archived community stays readable but every write is off, and
    # this record used to pass on neither of Skool's two statements of it. Shape
    # copied from a live self/groups entry (17.08., names made up): outer bool AND
    # metadata 1, both present together. Either alone must still count — nothing
    # measured says Skool always sends both, and guessing that it does is how a
    # made-up fixture would freeze the bug in place.
    arch = my_community(
        {"name": "some-group-1234", "archived": True, "public": True,
         "created_at": "2025-06-30T05:15:16.746011Z",
         "metadata": {"display_name": "Some Group", "archived": 1,
                      "total_members": 11, "color": "#E9597F",
                      "member": '{"role": "member",'
                                ' "created_at": "2025-07-01T05:15:16.746011Z"}'}}
    )
    assert arch["archived"] is True, f"both spellings present must read as True: {arch}"
    assert arch["role"] == "member" and arch["total_members"] == 11, arch
    outer_only = my_community({"name": "g", "archived": True, "metadata": {}})
    assert outer_only["archived"] is True, f"outer bool alone counts: {outer_only}"
    meta_only = my_community({"name": "g", "metadata": {"archived": 1}})
    assert meta_only["archived"] is True, f"metadata 1 alone counts: {meta_only}"
    # A live community must not come back archived, in any spelling of "no".
    for quiet in ({"name": "g", "metadata": {}},
                  {"name": "g", "archived": False, "metadata": {"archived": 0}}):
        assert my_community(quiet)["archived"] is False, quiet
    # member search (POST /search/users): api2 spells the names snake_case, and a
    # contact field on the entry never reaches the record.
    su = search_user({"id": "u5", "name": "ann", "first_name": "Ann", "last_name": "Test",
                      "email": "ann@example.com",
                      "metadata": {"spData": '{"pts":5,"lv":2}', "bio": "hi"}})
    assert su["first_name"] == "Ann" and su["last_name"] == "Test", su
    assert su["points"] == 5 and su["level"] == 2 and su["bio"] == "hi", su
    assert set(su) == set(member({})), "same fields as list_members"
    assert "ann@example.com" not in str(su), "search_user leaked an email"
    assert search_user({"id": "u6", "firstName": "Cam"})["first_name"] == "Cam"
    assert strip_contact({"users": [{"email": "a@b.c", "member": {"email": "d@e.f", "role": "m"}}]}
                         ) == {"users": [{"member": {"role": "m"}}]}, "strip_contact failed"
    _now = datetime(2026, 12, 21, tzinfo=timezone.utc)
    _ago = lambda d: int((_now - timedelta(days=d)).timestamp() * 1e9)
    _idle = inactive([{"id": "old", "metadata": {"lastOffline": _ago(400)}},
                      {"id": "new", "metadata": {"lastOffline": _ago(3)}},
                      {"id": "never", "metadata": {}},
                      {"id": "on", "metadata": {"online": 1, "lastOffline": _ago(400)}}],
                     365, now=_now)
    assert [u["id"] for u in _idle] == ["old", "never"], _idle
    print("normalize self-check OK")
