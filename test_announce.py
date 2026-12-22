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
    rc, out = run(["--text", str(text), "--send", "--yes", "--tag", "gratis"], b, state)
    assert rc == 1 and "stopped after 3" in out, out
    assert [s[0] for s in b.sent] == ["bob@gmail.com"], b.sent
    for e in want:
        assert e not in out, "no address in the send output"
    prog = state / "announce-gratis.sent"
    assert stat.S_IMODE(prog.stat().st_mode) == 0o600
    assert prog.read_text().split() == [hashlib.sha256(b"bob@gmail.com").hexdigest()]

    # Resume: skips the one sent, sends the rest.
    b = FakeBilling()
    rc, out = run(["--text", str(text), "--send", "--yes", "--tag", "gratis"], b, state)
    assert rc == 0 and sorted(s[0] for s in b.sent) == sorted(set(want) - {"bob@gmail.com"})
    assert "sent 4, skipped 1 (sent before), refused 0, errors 0" in out, out
    assert len(prog.read_text().split()) == 5
    rc, out = run(["--text", str(text), "--tag", "gratis"], FakeBilling(), state)
    assert "still to send: 0" in out, out
    rc, out = run(["--text", str(text), "--send", "--yes", "--tag", "gratis"], b2 := FakeBilling(), state)
    assert not b2.sent and "sent 0, skipped 5" in out, "a third run sends nobody twice"

    # A planted symlink as progress file is refused.
    (state / "announce-evil.sent").symlink_to(tmp / "victim")
    try:
        run(["--text", str(text), "--send", "--yes", "--tag", "evil"], FakeBilling(), state)
        raise AssertionError("symlink accepted")
    except (SystemExit, OSError):
        pass
    assert not (tmp / "victim").exists()

    # --send without --yes: says what it would do, sends nothing.
    b = FakeBilling()
    rc, out = run(["--text", str(text), "--send", "--tag", "noyes"], b, state)
    assert rc == 2 and not b.sent and "about to send: 5 of 5" in out and "add --yes" in out, out
    assert "catknows hosted: 25 free requests a month" in out and "@" not in out

    # Bad inputs.
    bad = tmp / "bad.txt"
    bad.write_text("Hello\n\nno subject line\n", encoding="utf-8")
    for args in (["--text", str(bad)], ["--text", str(text), "--tag", "../x"],
                 ["--text", str(text), "--test-to", "nope"], ["--text", str(text), "--test-to", "a,b@x.de"],
                 ["--text", str(text), "--send", "--yes", "--pause", "0"],
                 ["--text", str(text), "--send", "--yes", "--pause", "-1"]):
        try:
            run(args, FakeBilling(), state)
            raise AssertionError(f"accepted {args}")
        except SystemExit:
            pass

# The real billing.smtp_send with a fake smtplib: sender, Reply-To, UTF-8 body,
# and a refused recipient (smtplib's own exception) is marked, not retried,
# and does not count towards the three errors in a row.
import smtplib  # noqa: E402

real = announce.load_billing()
wire, REFUSED = [], {"ada@example.com", "bob@gmail.com", "cy@gmail.com", "dee@gmail.com"}


class FakeSMTP:
    def __init__(self, host, port, timeout=None, **kw):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def send_message(self, m, from_addr=None):
        if m["To"] in REFUSED:
            raise smtplib.SMTPRecipientsRefused({m["To"]: (550, b"5.1.1 no such mailbox")})
        wire.append((from_addr, m))


real._psql = lambda sql: ROWS
real._smtp_config = lambda: {"host": "smtp.example", "port": "587", "starttls": "true", "auth": "true",
                             "user": "u", "password": "p", "from": "hello@catknows.app",
                             "fromDisplayName": "catknows", "replyTo": "niklas@example.org"}
real_smtp = smtplib.SMTP
smtplib.SMTP = FakeSMTP
try:
    with tempfile.TemporaryDirectory() as tmp2:
        tmp2 = Path(tmp2)
        (tmp2 / "mail.txt").write_text(TEXT, encoding="utf-8")
        lines = []
        rc = announce.main(["--text", str(tmp2 / "mail.txt"), "--send", "--yes", "--tag", "real"], billing=real,
                           sleep=lambda s: None, out=lines.append, state_dir=tmp2)
        out = "\n".join(lines)
        assert rc == 0 and "sent 1, skipped 0 (sent before), refused 4, errors 0" in out, out
        (frm, m), = wire
        assert m["To"] == "eve@solo-company.de" and m["Reply-To"] == "niklas@example.org"
        assert frm == "hello@catknows.app" and "catknows" in m["From"]
        assert m["Subject"] == "catknows hosted: 25 free requests a month, starting tomorrow"
        assert m.get_content() == TEXT.split("\n", 2)[2], "the body arrives exactly as written"
        prog = (tmp2 / "announce-real.sent").read_text().splitlines()
        assert sum(l.endswith(" refused") for l in prog) == 4 and len(prog) == 5
        for e in REFUSED | {"eve@solo-company.de"}:
            assert e not in out
        lines.clear()
        rc = announce.main(["--text", str(tmp2 / "mail.txt"), "--send", "--yes", "--tag", "real"], billing=real,
                           sleep=lambda s: None, out=lines.append, state_dir=tmp2)
        assert len(wire) == 1 and "sent 0, skipped 5" in "\n".join(lines), "refused ones are not retried"
finally:
    smtplib.SMTP = real_smtp

# The real billing.py loads standalone (system python, no catknows package) and
# has what announce.py uses.
real = announce.load_billing()
assert callable(real.smtp_send) and callable(real._smtp_config) and callable(real._psql)
print("announce OK (recipients, dry run without addresses, test mail, --yes, pause, resumable send, error stop, "
      "refused address with real smtplib, symlink refused)")
