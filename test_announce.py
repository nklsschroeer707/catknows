"""Self-check for deploy/announce.py: the one-off announcement mail (PRIVACY.md §8).

Fake Keycloak (the psql rows) and fake SMTP, no network:
* only confirmed, enabled, non-service accounts; each address once, lower case;
* the dry run sends nothing and prints no address, only counts and the text;
* small domains are grouped as "other";
* --send writes one sha256 per sent address (0600), a rerun skips them;
* three SMTP errors in a row stop the run, the next run resumes;
* --test-to sends one mail and leaves the progress file alone;
* subject and body go out exactly as in the file; a planted symlink is refused.

Run: python test_announce.py    (no network, no pytest)
"""

import hashlib
import importlib.util
import os
import stat
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("announce", ROOT / "deploy" / "announce.py")
announce = importlib.util.module_from_spec(spec)
spec.loader.exec_module(announce)

TEXT = ("Subject: catknows hosted: 25 free requests a month, starting tomorrow\n\nHey :)\n\n"
        "👉 Everyone gets 25 free requests a month.\n\nNiklas\n")
ROWS = "\n".join([
    "ada@example.com\tt\tt",
    "Ada@Example.com\tt\tt",        # same address, other case: once
    "bob@gmail.com\tt\tt",
    "cy@gmail.com\tt\tt",
    "dee@gmail.com\tt\tt",
    "eve@solo-company.de\tt\tt",
    "unconfirmed@gmail.com\tf\tt",  # not confirmed
    "disabled@gmail.com\tt\tf",     # disabled
    "\tt\tt",                       # no address
    "not-an-address\tt\tt",
])


class FakeBilling:
    _REALM = "(realm)"

    def __init__(self, fail=()):
        self.sent, self.fail, self.sql = [], list(fail), []

    def _psql(self, sql):
        self.sql.append(sql)
        return ROWS

    def _smtp_config(self):
        return {"host": "smtp.example", "from": "hello@catknows.app", "replyTo": "niklas@example"}

    def smtp_send(self, cfg, to, subject, body):
        if self.fail and self.fail.pop(0):
            raise ConnectionError("smtp down")
        self.sent.append((to, subject, body))


def run(args, billing, state):
    lines = []
    rc = announce.main(args, billing=billing, sleep=lambda s: None, out=lines.append, state_dir=state)
    return rc, "\n".join(lines)


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    text = tmp / "mail.txt"
    text.write_text(TEXT, encoding="utf-8")
    state = tmp / "state"
    state.mkdir()
    want = ["ada@example.com", "bob@gmail.com", "cy@gmail.com", "dee@gmail.com", "eve@solo-company.de"]

    b = FakeBilling()
    assert announce.recipients(b) == want, announce.recipients(b)
    assert "service_account_client_link is null" in b.sql[0], "service accounts stay out"

    # Dry run: counts, grouped domains, the text; no address, nothing sent.
    rc, out = run(["--text", str(text)], b, state)
    assert rc == 0 and not b.sent
    assert "recipients: 5" in out and "gmail.com 3" in out and "other 2" in out, out
    for e in want:
        assert e not in out, "the dry run must not print an address"
    assert "example.com" not in out and "solo-company" not in out, "small domains are grouped"
    assert "Subject: catknows hosted: 25 free requests a month, starting tomorrow" in out
    assert "👉 Everyone gets 25 free requests a month." in out

    # Test mail: one address, progress file untouched.
    rc, out = run(["--text", str(text), "--test-to", "niklas@famiwy.de"], b, state)
    assert rc == 0 and [s[0] for s in b.sent] == ["niklas@famiwy.de"] and "niklas" not in out
    subject, body = b.sent[0][1], b.sent[0][2]
    assert subject == "catknows hosted: 25 free requests a month, starting tomorrow"
    assert body == TEXT.split("\n", 2)[2], "body exactly as in the file"
    assert not list(state.iterdir()), "--test-to writes no progress"

    # Send: an error, a success (resets the count), then three errors in a row stop the run.
    b = FakeBilling(fail=[True, False, True, True, True])
    rc, out = run(["--text", str(text), "--send", "--tag", "gratis"], b, state)
    assert rc == 1 and "stopped after 3" in out, out
    assert [s[0] for s in b.sent] == ["bob@gmail.com"], b.sent
    for e in want:
        assert e not in out, "no address in the send output"
    prog = state / "announce-gratis.sent"
    assert stat.S_IMODE(prog.stat().st_mode) == 0o600
    assert prog.read_text().split() == [hashlib.sha256(b"bob@gmail.com").hexdigest()]

    # Resume: skips the one sent, sends the rest.
    b = FakeBilling()
    rc, out = run(["--text", str(text), "--send", "--tag", "gratis"], b, state)
    assert rc == 0 and sorted(s[0] for s in b.sent) == sorted(set(want) - {"bob@gmail.com"})
    assert "sent 4, skipped 1 (sent before), errors 0" in out, out
    assert len(prog.read_text().split()) == 5
    rc, out = run(["--text", str(text), "--tag", "gratis"], FakeBilling(), state)
    assert "still to send: 0" in out, out
    rc, out = run(["--text", str(text), "--send", "--tag", "gratis"], b2 := FakeBilling(), state)
    assert not b2.sent and "sent 0, skipped 5" in out, "a third run sends nobody twice"

    # A planted symlink as progress file is refused.
    (state / "announce-evil.sent").symlink_to(tmp / "victim")
    try:
        run(["--text", str(text), "--send", "--tag", "evil"], FakeBilling(), state)
        raise AssertionError("symlink accepted")
    except (SystemExit, OSError):
        pass
    assert not (tmp / "victim").exists()

    # Bad inputs.
    bad = tmp / "bad.txt"
    bad.write_text("Hello\n\nno subject line\n", encoding="utf-8")
    for args in (["--text", str(bad)], ["--text", str(text), "--tag", "../x"],
                 ["--text", str(text), "--test-to", "nope"]):
        try:
            run(args, FakeBilling(), state)
            raise AssertionError(f"accepted {args}")
        except SystemExit:
            pass

# The real billing.py loads standalone (system python, no catknows package) and
# has what announce.py uses.
real = announce.load_billing()
assert callable(real.smtp_send) and callable(real._smtp_config) and callable(real._psql)
print("announce OK (recipients, dry run without addresses, test mail, resumable send, error stop, symlink refused)")
