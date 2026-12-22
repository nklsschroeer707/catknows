"""Text rules for what catknows writes into Skool: tappable links, real tags.

Pure functions, no requests. They run on the text of posts, comments, edits
and DMs before it is shown in a draft and again, identically, before it is
sent, so the user approves the text that goes out.

- :func:`link_bare_urls`: a bare ``https://…`` or ``www.…`` address becomes
  ``[address](https://…)``, the form Skool stores links in (docs/API.md §5.1).
- :func:`plain_mentions` / :func:`apply_tags`: a plain "@Name" notifies nobody;
  only ``[@Name](obj://user/<id>)`` is a tag. Finding out who "@Name" is needs
  the community's members, so that part lives in the client
  (``SkoolClient.resolve_mentions``) and runs only when the user confirms.

Finished markdown links (``[..](..)``, which includes every tag), ``<…>``
autolinks and code (```…``` blocks and `…` spans) are never touched, and both
functions are idempotent: running them on their own output changes nothing.
"""

from __future__ import annotations

import re

# Regions no rule may change: fenced code, inline code, finished links/tags,
# <autolinks>. Order matters: a fence must win over two inline backticks.
_PROTECTED = re.compile(
    r"```.*?```"                    # fenced code block
    r"|`[^`\n]*`"                   # inline code span
    # [label](target "title"): a link or a tag. The label may span lines and
    # hold one level of [brackets]; the target one level of (parentheses).
    r"|\[(?:[^\[\]]|\[[^\[\]]*\])*\]\((?:[^()\s]|\([^()\s]*\))*(?:\s+\"[^\"]*\")?\)"
    r"|<https?://[^>\s]*>",         # <autolink>
    re.S,
)

# A bare address: not glued to a word, a slash, a dot, an @ or an opening
# bracket, and never right after "](" (mail addresses, paths, link labels, the
# target of a link the protected pattern could not read).
_URL = re.compile(r"(?<![\w/@.\[])(?<!\]\()(?:https?://|www\.)[^\s<>\[\]`\"]+", re.I)
_TRAILING = ".,;:!?'*"

# "@Name" up to "@Four Word Name" (each further word only when it starts with
# a capital: "@The Skool Cat" is first name "The Skool", last name "Cat").
# Not after a word character, a slash, a dot, a backtick or "[" (mail
# addresses, URL paths, code, tags). Letters only to start: "@123" is no name.
# The capitals are checked in code.
MENTION_WORDS_MAX = 4
_MENTION = re.compile(r"(?<![\w/.`\[@])@([^\W\d_][\w-]*)((?: [^\W\d_][\w-]*){0,%d})"
                      % (MENTION_WORDS_MAX - 1))


def _outside_protected(text: str, fn) -> str:
    """Apply ``fn`` to every stretch of ``text`` that is not protected."""
    out, pos = [], 0
    for m in _PROTECTED.finditer(text):
        out.append(fn(text[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(fn(text[pos:]))
    return "".join(out)


def _trim(url: str) -> tuple[str, str]:
    """Split trailing punctuation and an unbalanced ``)`` off an address.

    The address ends at the first ``)`` that closes nothing opened inside it,
    so "(https://x.com/a)b" keeps ")b" outside.
    """
    depth = 0
    for i, ch in enumerate(url):
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                url, tail = url[:i], url[i:]
                break
            depth -= 1
    else:
        tail = ""
    while url:
        last = url[-1]
        if last in _TRAILING or (last == ")" and url.count(")") > url.count("(")):
            tail = last + tail
            url = url[:-1]
        else:
            break
    return url, tail


def _link(m: re.Match) -> str:
    url, tail = _trim(m.group(0))
    if not url or url.lower() in ("www.", "http://", "https://"):
        return m.group(0)
    if url.lower().startswith("www."):
        target, label = "https://" + url, url
    else:
        target, label = url, re.sub(r"^https?://", "", url, flags=re.I)
    label = label.rstrip("/") or label
    return f"[{label}]({target}){tail}"


def link_bare_urls(text: str) -> str:
    """Bare http(s):// and www. addresses -> ``[address](url)``, everything else as is.

    The label is the address without its scheme and trailing slash. Trailing
    ``.,;:!?'`` and a ``)`` without its ``(`` stay outside the link.
    """
    if not text or ("://" not in text and "www." not in text.lower()):
        return text or ""
    return _outside_protected(text, lambda part: _URL.sub(_link, part))


def _clean(word: str) -> str:
    return word.rstrip("-")


def plain_mentions(text: str) -> list[str]:
    """The plain "@Name" / "@First Last" candidates in ``text``, each once, in order.

    Tags (``[@Name](obj://…)``), addresses, link targets and code don't count.
    A candidate of several words ("@Bob Miller", "@The Skool Cat", at most
    four, each further word capitalised) is matched as a full name only: a
    capitalised word may be a surname, and tagging another Bob would be worse
    than tagging nobody.
    """
    found: list[str] = []

    def collect(part: str) -> str:
        for piece in _URL.split(part):  # an @ inside a bare URL is no mention
            for m in _MENTION.finditer(piece):
                words = [_clean(m.group(1))]
                for word in (m.group(2) or "").split():
                    word = _clean(word)
                    if not word or not word[0].isupper():
                        break
                    words.append(word)
                cand = " ".join(words)
                if words[0] and cand not in found:
                    found.append(cand)
        return part

    _outside_protected(text or "", collect)
    return found


def apply_tags(text: str, tags: dict[str, tuple[str, str]]) -> str:
    """Swap each resolved "@candidate" for ``[@Name](obj://user/<id>)``.

    ``tags`` maps a candidate (as :func:`plain_mentions` returns it, or its
    first word) to ``(user_id, display name)``. At each "@" the longest
    candidate that matches as whole words wins; unresolved ones stay as text.
    """
    return apply_tags_used(text, tags)[0]


def apply_tags_used(text: str, tags: dict[str, tuple[str, str]]) -> tuple[str, set]:
    """:func:`apply_tags`, plus the set of candidates actually swapped in."""
    used: set = set()
    if not tags or not text:
        return text or "", used
    keys = sorted(tags, key=len, reverse=True)

    def swap_in(piece: str) -> str:
        out, i = [], 0
        while True:
            j = piece.find("@", i)
            if j < 0:
                out.append(piece[i:])
                return "".join(out)
            out.append(piece[i:j])
            before = piece[j - 1] if j else " "
            hit = None
            if not (before.isalnum() or before in "_/.`[@"):
                for key in keys:
                    end = j + 1 + len(key)
                    nxt = piece[end:end + 1]
                    if piece[j + 1:end] == key and not (nxt and (nxt.isalnum() or nxt in "_-")):
                        hit = key
                        break
            if hit:
                uid, name = tags[hit]
                used.add(hit)
                out.append(f"[@{name}](obj://user/{uid})")
                i = j + 1 + len(hit)
            else:
                out.append("@")
                i = j + 1

    def swap(part: str) -> str:
        # Keep bare URLs (and any @ in them) out of reach.
        pos, out = 0, []
        for m in _URL.finditer(part):
            out.append(swap_in(part[pos:m.start()]))
            out.append(m.group(0))
            pos = m.end()
        out.append(swap_in(part[pos:]))
        return "".join(out)

    return _outside_protected(text, swap), used
