"""Self-check: the public texts promise only what the server enforces.

What must hold (2026-12-30):
* The Skool password: people type it on Skool's own login page, in a browser
  on the server. It passes through the server and is never stored
  (catknows/remote_login.py). So no text says it stays with Skool, goes only
  to Skool or never reaches the server.
* What the hosted server keeps: an encrypted cookie and the browser profile
  that stays logged in to Skool. So no text says it keeps only the encrypted
  session, and none calls the profile encrypted. Disconnecting deletes both.
* Writing: the server refuses confirm=true before the same call returned its
  draft (_draft_gate in catknows/mcp_server.py, test_draft_gate.py). It cannot
  see whether a person said yes: the AI app asks, and a scheduled post runs
  without a click. So no text promises that nothing goes out without a yes.
  "Drafts first, then your AI asks you" is true and stays allowed.
* Where a visitor reads the address spelled out, it starts with https://
  (Niklas, 2026-12-30). Only visible text counts: not link targets, code
  blocks, comments, email addresses, internal docs or the legal texts.
* The link preview og-image.jpg is rendered from og-image.html as it is now,
  and that template shows no invented product.

Run: python test_true_sentences.py    (no network, no pytest)
"""

from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "deploy" / "web"

SOURCES = [ROOT / "README.md", ROOT / "llms-install.md", ROOT / "server.json",
           ROOT / "glama.json", ROOT / "docs" / "GUARDRAILS_HOSTED.md", ROOT / "deploy" / "FAQ.md", ROOT / "deploy" / "README.md",
           WEB / "index.html", WEB / "faq.html", WEB / "llms.txt", WEB / "site_meta.py",
           *WEB.glob("build-*.py"),
           *(ROOT / "packaging").rglob("*.md"), *(ROOT / "examples").rglob("*.md"),
           *(WEB / "content").rglob("*.md"), *(WEB / "tool-notes").rglob("*.md"),
           *(WEB / "pages").rglob("*.html")]

YES = r"(?:explicit )?(?:yes|ok|okay|go|approval|confirmation)\b"
YOU_AGREE = r"you(?:'ve)? (?:say|said|approve|approved|confirm|confirmed|agree|agreed)\b"
TOO_STRONG = [re.compile(p, re.I) for p in (
    # the password
    r"password[^.]{0,40}\bstays? with\b",
    r"password[^.]{0,40}\b(?:goes|go|sent) (?:only|straight|directly)?\s*to skool",
    r"password[^.]{0,60}\b(?:never here|nowhere else)",
    r"password[^.]{0,40}\bnever (?:reaches|touches|sees|passes)",
    r"skool login is secure",
    # what is kept
    r"\b(?:keep|kept|store|stored|remains?)\b[^.]{0,20}\bonly\b[^.]{0,40}\b(?:session|cookie)",
    r"\bonly (?:keep|store)[^.]{0,40}\b(?:session|cookie)",
    r"\bwhat i keep is the session\b",
    r"\bencrypted skool session\b",
    r"\bi keep[^.]{0,20}\bsession\b[^.]{0,30}\bencrypted",
    r"\b(?<!not )encrypted (?:browser )?profile",
    r"\bprofile (?:is|are|stays) (?:also )?encrypted",
    r"\bdeletes your stored session(?! and)",
    # the yes
    rf"\bwithout your {YES}",
    rf"\bwaits for your {YES}",
    rf"\bneeds your {YES}",
    r"\bonly your yes\b",
    rf"\b(?:nothing|never|no)\b[^.:]{{0,60}}\b(?:until|before|unless|without) (?:your {YES}|{YOU_AGREE})",
    rf"(?<!should )\bonly\b[^.:]{{0,40}}\b(?:after|on|once|when) (?:your {YES}|{YOU_AGREE})",
    r"\bsay yes,? and only then\b",
    r"\bonly the ones you say yes to\b",
    r"\bsee every text before it leaves\b",
    r"\bcall with your yes\b",
    r"\basks (?:your )?permission before every tool call",
)]


def plain(text: str) -> str:
    """One line of straight text: no comments, tags, entities or curly quotes."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", text))
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("**", ""))


def too_strong(text: str) -> list[str]:
    text = plain(text)
    return [text[max(0, m.start() - 40):m.end() + 40]
            for rx in TOO_STRONG for m in rx.finditer(text)]


# The check itself: it catches what was published, and leaves true sentences alone.
for bad in (
    "Your Skool password stays with Skool",
    "Their password goes to Skool, never here",
    "nothing is posted, sent or deleted without your explicit yes",
    "nothing goes live until you say yes", "Nothing goes out without your yes.",
    "It drafts the event first and waits for your yes.",
    "Uploaded only after your yes.", "only your yes sends it",
    "Nothing is sent before you said yes to the exact text.",
    "I keep only the encrypted session, never the password.",
    "I keep only the session that login creates, encrypted.",
    "What is kept is only the session cookie the login produces, encrypted.",
    "What I keep is the session cookie that login produces, encrypted at rest.",
    "your encrypted Skool session, and 30 days", "The browser profile is encrypted.",
    "Disconnecting deletes your stored session from the server.",
    "their password never touches our code",
):
    assert too_strong(bad), f"not caught: {bad}"
for good in (
    "Drafts first, then your AI asks you.",
    "The server refuses to send before a draft exists. Your AI app is what asks you, "
    "so keep its approval prompt on.",
    "It passes through my server and is never stored.",
    "catknows tells your AI to wait for your yes.",
    "Your Skool password never goes to ChatGPT.",
    "Not your Skool password. Nothing to install.",
    "I keep the login: an encrypted cookie, and the browser profile that stays logged in.",
):
    assert not too_strong(good), f"wrongly caught: {good} -> {too_strong(good)}"

found = [f"{p.relative_to(ROOT)}: ...{hit}..." for p in SOURCES
         for hit in too_strong(p.read_text(encoding="utf-8"))]
assert not found, "promises the server does not keep:\n" + "\n".join(found)

faq = plain((ROOT / "deploy" / "FAQ.md").read_text(encoding="utf-8"))
for must in ("passes through my server and is never stored",
             "refuses to send before a draft exists",
             "keep its approval prompt on", "scheduled post",
             "browser profile that stays logged in to Skool",
             "deletes both from the server: the cookie and the browser profile"):
    assert must in faq, f"FAQ.md must say: {must}"

# -- the address, as a visitor reads it ---------------------------------------
BARE = re.compile(r"(?<![\w./@-])(?:www\.|mcp\.)?catknows\.app\b", re.I)


def bare_address(text: str) -> list[str]:
    text = re.sub(r"<(head|style|script|pre)\b.*?</\1>|^```.*?^```", " ", text,
                  flags=re.S | re.M)
    text = re.sub(r"\]\([^)]*\)", "]", text)  # Markdown link targets
    text = plain(text)
    return [text[max(0, m.start() - 40):m.end() + 20] for m in BARE.finditer(text)]


assert bare_address("Go to [catknows.app](/)") and bare_address("<a href='/'>mcp.catknows.app/mcp</a>")
for good in ("[my site](https://catknows.app)", "Go to [https://catknows.app](/).",
             "mail info@catknows.app", "`https://mcp.catknows.app/mcp`",
             "<head><title>catknows.app</title></head>", "```\nmcp.catknows.app. A\n```"):
    assert not bare_address(good), good

VISIBLE = [ROOT / "README.md", ROOT / "llms-install.md", ROOT / "deploy" / "FAQ.md",
           WEB / "faq.html", WEB / "llms.txt", WEB / "og-image.html",
           *(ROOT / "packaging").rglob("*.md"), *(ROOT / "examples").rglob("*.md"),
           *(WEB / "content").rglob("*.md"), *(WEB / "tool-notes").rglob("*.md"),
           *(WEB / "pages").rglob("*.html")]
found = [f"{p.relative_to(ROOT)}: ...{hit}..." for p in VISIBLE
         for hit in bare_address(p.read_text(encoding="utf-8"))]
assert not found, "address without https://:\n" + "\n".join(found)

# -- the link preview ----------------------------------------------------------
template = (WEB / "og-image.html").read_bytes()
seen = plain(re.sub(r"<style.*?</style>", "", template.decode(), flags=re.S))
assert "unofficial" in seen.lower(), "the preview must say unofficial"
for gone in ("cat-ai", "the skool cat", "get_member_activity", "hooman"):
    assert gone not in seen.lower(), f"og-image.html shows {gone!r}"
mark = b"og-image.html sha256 " + hashlib.sha256(template).hexdigest().encode()
assert mark in (WEB / "og-image.jpg").read_bytes(), (
    "og-image.jpg was not rendered from this og-image.html: "
    "run deploy/web/build-assets.py og")

print(f"ok: {len(SOURCES)} public texts, link preview from its template")
