#!/usr/bin/env python3
"""One announcement mail to every confirmed catknows.app account (PRIVACY.md §8).

    python3 -I deploy/announce.py --text mail.txt                  # dry run (default)
    python3 -I deploy/announce.py --text mail.txt --test-to ADDR   # one mail, to ADDR only
    python3 -I deploy/announce.py --text mail.txt --send --yes     # everyone, resumable

Runs as root on the box, from the root-owned checkout (/usr/local/src/catknows),
with the system python3 and the standard library only, like the billing
receiver: Keycloak's database is read through `docker exec ... psql`
(catknows/billing.py `_psql`), and mail goes through the SMTP account Keycloak
already uses, with its sender and Reply-To (billing.py `_smtp_config`,
`smtp_send`). No password or key is read from anywhere else, and none is printed.

The text file: first line `Subject: ...`, then the body (a blank line after
the subject is dropped). Sent exactly as written.

Who gets it: every account of the catknows realm with a confirmed email that
is enabled and not a service account; each address once (compared in lower
case).

What is printed: counts, the domains that have at least MIN_DOMAIN accounts
(the rest as "other", so a one-person company domain names nobody), the
text. Never an address.

Resumable: every address that was sent is written to the progress file as
the sha256 of its lower-case form (0600, one per line), and skipped on the
next run. An address the server refuses (SMTPRecipientsRefused, "no such
mailbox") is written too, marked "refused", and never tried again; it does not
count as an error. Three other SMTP errors in a row stop the run. Fixed pause
between mails, at least 1 s. `--send` needs `--yes` and says what it is about
to do first.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import re
import smtplib
import stat
import sys
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STATE_DIR = Path("/var/lib/catknows")
PAUSE_S = 3.0
MAX_ERRORS_IN_A_ROW = 3
MIN_DOMAIN = 3
# Strict on purpose: a comma or quote in an address would split the To header.
_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TAG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def load_billing():
    """catknows/billing.py from this checkout, as a standalone module (no catknows
    package import, which would pull in the venv's dependencies). As root it must
    be root-owned, the same rule deploy/billing/install.sh applies."""
    path = REPO / "catknows" / "billing.py"
    if os.geteuid() == 0:
        st = os.stat(path)
        if st.st_uid != 0 or st.st_mode & 0o022:
            raise SystemExit(f"refusing: {path} must be root-owned and not group/world-writable "
                             "(run from the root checkout /usr/local/src/catknows)")
    spec = importlib.util.spec_from_file_location("ck_billing", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_text(path: str) -> tuple[str, str]:
    raw = Path(path).read_text(encoding="utf-8")
    first, _, rest = raw.partition("\n")
    if not first.startswith("Subject: ") or not first[9:].strip():
        raise SystemExit(f"{path}: the first line must be 'Subject: ...'")
    body = rest[1:] if rest.startswith("\n") else rest
    if not body.strip():
        raise SystemExit(f"{path}: no body after the subject line")
    return first[9:].strip(), body


def recipients(billing) -> list[str]:
    """Confirmed, enabled, non-service accounts of the realm, each address once, lower case."""
    rows = billing._psql(
        "select coalesce(email, ''), email_verified, enabled from user_entity "
        f"where realm_id = {billing._REALM} and service_account_client_link is null")
    out = set()
    for line in rows.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        email, verified, enabled = parts[0].strip().lower(), parts[1] == "t", parts[2] == "t"
        if verified and enabled and _EMAIL.fullmatch(email):
            out.add(email)
    return sorted(out)


def digest(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()


def domains(emails: list[str], min_count: int = MIN_DOMAIN) -> list[tuple[str, int]]:
    c = Counter(e.rsplit("@", 1)[1] for e in emails)
    shown = sorted(((d, n) for d, n in c.items() if n >= min_count), key=lambda x: (-x[1], x[0]))
    other = sum(n for n in c.values() if n < min_count)
    return shown + ([("other", other)] if other else [])


def progress_path(tag: str, state_dir: Path = STATE_DIR) -> Path:
    if not _TAG.fullmatch(tag):
        raise SystemExit("--tag: lower-case letters, digits and '-' only")
    return state_dir / f"announce-{tag}.sent"


def _open_progress(path: Path, mode: int):
    """No symlink, a regular file, ours, 0600. The directory belongs to the service
    user, so a planted link must not make root write somewhere else."""
    fd = os.open(path, mode | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or st.st_nlink != 1:
        os.close(fd)
        raise SystemExit(f"refusing: {path} is not a plain file owned by this user")
    os.fchmod(fd, 0o600)
    return fd


def already_sent(path: Path) -> set[str]:
    if not os.path.lexists(path):
        return set()
    fd = _open_progress(path, os.O_RDONLY)
    with os.fdopen(fd, "r", encoding="ascii") as f:
        # "<sha256>" (sent) or "<sha256> refused" (the server refused the address)
        return {line.split()[0] for line in f
                if line.split() and re.fullmatch(r"[0-9a-f]{64}", line.split()[0])}


def send_all(emails, subject, body, send, path: Path, pause: float = PAUSE_S,
             sleep=time.sleep, out=print) -> dict:
    """Send to everyone not in the progress file. Returns the numbers; never prints an address."""
    done = already_sent(path)
    n = {"sent": 0, "skipped": 0, "refused": 0, "errors": 0, "aborted": False}
    fd = _open_progress(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    errors_in_a_row = 0
    first = True
    with os.fdopen(fd, "a", encoding="ascii") as log:
        for i, email in enumerate(emails, 1):
            h = digest(email)
            if h in done:
                n["skipped"] += 1
                continue
            if not first:
                sleep(pause)
            first = False
            try:
                send(email, subject, body)
            except smtplib.SMTPRecipientsRefused:
                # This one address does not exist or is not accepted: mark it, move on.
                # Not an error of the server, so it neither stops the run nor resets the count.
                n["refused"] += 1
                out(f"refused {i}/{len(emails)} (address not accepted, not retried)")
                log.write(h + " refused\n")
                log.flush()
                os.fsync(log.fileno())
                done.add(h)
                continue
            except Exception as e:
                n["errors"] += 1
                errors_in_a_row += 1
                out(f"error {i}/{len(emails)}: {type(e).__name__}")
                if errors_in_a_row >= MAX_ERRORS_IN_A_ROW:
                    n["aborted"] = True
                    out(f"stopped after {MAX_ERRORS_IN_A_ROW} SMTP errors in a row; run again to resume")
                    break
                continue
            errors_in_a_row = 0
            log.write(h + "\n")
            log.flush()
            os.fsync(log.fileno())
            done.add(h)
            n["sent"] += 1
            if n["sent"] % 25 == 0:
                out(f"progress: {n['sent']} sent")
    return n


def main(argv: list[str] | None = None, billing=None, sleep=time.sleep, out=print,
         state_dir: Path = STATE_DIR) -> int:
    ap = argparse.ArgumentParser(description="Announcement mail to every confirmed catknows.app account")
    ap.add_argument("--text", required=True, help="file: 'Subject: ...' line, then the body")
    ap.add_argument("--tag", help="name of the progress file (default: from the text file name)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--send", action="store_true", help="send to everyone (resumable)")
    mode.add_argument("--test-to", metavar="ADDRESS", help="send to this one address only")
    ap.add_argument("--yes", action="store_true", help="confirm --send (without it --send only says what it would do)")
    ap.add_argument("--pause", type=float, default=PAUSE_S, help="seconds between mails (default 3, at least 1)")
    a = ap.parse_args(argv)
    if a.pause < 1:
        raise SystemExit("--pause: at least 1 second")

    subject, body = read_text(a.text)
    tag = a.tag or re.sub(r"[^a-z0-9-]+", "-", Path(a.text).stem.lower()).strip("-")[:64]
    path = progress_path(tag, state_dir)
    billing = billing or load_billing()

    if a.test_to:
        if not _EMAIL.fullmatch(a.test_to.strip()):
            raise SystemExit("--test-to: not an email address")
        billing.smtp_send(billing._smtp_config(), a.test_to.strip(), subject, body)
        out("test mail sent (1 address, progress file untouched)")
        return 0

    emails = recipients(billing)
    done = already_sent(path)
    todo = sum(digest(e) not in done for e in emails)
    if not a.send:
        out(f"recipients: {len(emails)} (confirmed, enabled, each address once)")
        out(f"already sent (progress file {path.name}): {len(emails) - todo}, still to send: {todo}")
        for d, n in domains(emails):
            out(f"  {d} {n}")
        out(f"at {a.pause:g} s apart that takes about {int(todo * a.pause // 60) + 1} min")
        out("---- mail ----")
        out(f"Subject: {subject}\n\n{body}")
        out("---- dry run, nothing sent. Add --send --yes to send. ----")
        return 0

    out(f"about to send: {todo} of {len(emails)} recipients still open, subject {subject!r}, "
        f"progress file {path}, {a.pause:g} s apart")
    if not a.yes:
        out("not sent: add --yes to confirm (run the dry run first)")
        return 2
    cfg = billing._smtp_config()
    n = send_all(emails, subject, body, lambda to, s, b: billing.smtp_send(cfg, to, s, b), path,
                 pause=a.pause, sleep=sleep, out=out)
    out(f"sent {n['sent']}, skipped {n['skipped']} (sent before), refused {n['refused']}, errors {n['errors']}"
        + (" (stopped early)" if n["aborted"] else ""))
    return 1 if n["aborted"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
