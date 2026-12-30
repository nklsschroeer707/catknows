"""Per-user Skool sessions for the hosted server, encrypted at rest.

One file per OAuth subject under CATKNOWS_SESSION_DIR, encrypted with a key
from CATKNOWS_SESSION_KEY. Without both, the hosted server has no business
storing anyone's Skool cookie — so both are required before this module does
anything.

Why encrypted at all: the stored value *is* the Skool session. Anyone reading
the file is logged in as that user. Disk-at-rest encryption means a stray
backup or a snapshot of the volume isn't a pile of live sessions.

Deleting is as first-class as writing: a user must be able to take their
session back out (GDPR art. 17).
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import re
import secrets
import sys
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path


def store_dir() -> Path | None:
    """Where sessions live, or None when per-user sessions are off."""
    d = os.environ.get("CATKNOWS_SESSION_DIR", "").strip()
    return Path(d) if d else None


def enabled() -> bool:
    return store_dir() is not None


def _fernet():
    from cryptography.fernet import Fernet

    key = os.environ.get("CATKNOWS_SESSION_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "CATKNOWS_SESSION_DIR is set but CATKNOWS_SESSION_KEY is not. "
            "Generate one with: python -c \"from cryptography.fernet import "
            'Fernet; print(Fernet.generate_key().decode())"'
        )
    return Fernet(key.encode())


class Stored(str):
    """An account known only by the hash its files are named after, as the
    nightly cleanup finds it in the folder. Every function here takes it in
    place of a subject. Never built from anything a request carries."""


def hashed(subject: str) -> str:
    if isinstance(subject, Stored):
        return str(subject)
    return hashlib.sha256(subject.encode()).hexdigest()[:32]


def _path(subject: str) -> Path:
    """File for this subject — hashed, so no user id ends up in a filename.

    Keycloak subjects are UUIDs today, but the filename is derived rather than
    trusted: a subject with a slash or ".." in it must not escape the store.
    """
    if not subject:
        raise ValueError("no subject — the token carried no identity")
    return store_dir() / f"{hashed(subject)}.session"


@contextlib.contextmanager
def locked(path: Path, wait: float):
    """Hold a lock file. Works between processes: the dashboard and the MCP
    server are two services on the same folders. Raises TimeoutError after
    ``wait`` seconds. The file is removed on release, so no trace of who was
    here stays; the inode check keeps a waiter off a lock already removed."""
    import fcntl  # not on Windows, where nothing hosted runs

    end = time.monotonic() + wait
    while True:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.path.samestat(os.fstat(fd), os.stat(path)):
                break
        except (BlockingIOError, FileNotFoundError):
            pass
        os.close(fd)
        if time.monotonic() >= end:
            raise TimeoutError("another process is still using this login")
        time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        os.close(fd)


def save(subject: str, cookie_header: str) -> None:
    d = store_dir()
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    p = _path(subject)
    tmp = p.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        tmp.touch(0o600)  # ponytail: file perms only; full-disk encryption is the host's job
        tmp.write_bytes(_fernet().encrypt(cookie_header.encode()))
        # The file system's own clock ticks in milliseconds; stamp() needs finer.
        now = time.time_ns()
        os.utime(tmp, ns=(now, now))
        os.replace(tmp, p)  # in one step: the other process never reads half a file
    finally:
        tmp.unlink(missing_ok=True)


def stamp(subject: str) -> tuple[int, int] | None:
    """Changes with every save, None without a session. One stat(), nothing is
    decrypted, so the MCP server can ask on every call whether the dashboard
    (another process) has deleted or replaced the session."""
    try:
        st = _path(subject).stat()
    except OSError:
        return None
    return st.st_ino, st.st_mtime_ns


def renew(subject: str, old: str, fresh: str) -> str | None:
    """Replace the stored cookie by a refreshed one, but only if ``old`` is
    still what is stored. Returns what counts now: the fresh cookie, a newer
    login's, or None when the user disconnected in the meantime. A plain save()
    here would bring a deleted session back."""
    d = store_dir()
    if not d.is_dir():
        return None
    with locked(_path(subject).with_suffix(".lock"), 10):
        now = load(subject)
        if now != old:
            return now
        save(subject, fresh)
        return fresh


# -- a login in progress --------------------------------------------------------
# The login runs in the dashboard, a disconnect may come from the MCP server or
# the command line. So an open login holds a ticket on disk, a random word in a
# file named after the hash. Disconnecting tears it up, and a login without its
# ticket may not store anything.


def _ticket_path(subject: str) -> Path:
    return _path(subject).with_suffix(".login")


def open_login(subject: str) -> str:
    """Start a login: returns its ticket. A newer login voids the older one."""
    store_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    ticket = secrets.token_hex(16)
    with locked(_path(subject).with_suffix(".lock"), 10):
        p = _ticket_path(subject)
        p.touch(0o600)
        p.write_text(ticket)
    return ticket


def login_open(subject: str, ticket: str) -> bool:
    try:
        return _ticket_path(subject).read_text() == ticket
    except OSError:
        return False


def save_login(subject: str, ticket: str, cookie_header: str, name: str = "") -> bool:
    """Store what a finished login brought, unless the user disconnected or
    started another one meanwhile. Checked and saved under the lock that
    delete() takes. False: nothing was stored."""
    if not store_dir().is_dir():
        return False
    with locked(_path(subject).with_suffix(".lock"), 10):
        if not login_open(subject, ticket):
            return False
        _mark_used(subject)
        save(subject, cookie_header)
        save_label(subject, name)
        _ticket_path(subject).unlink()
        return True


def close_login(subject: str, ticket: str) -> None:
    """The login ended without a result."""
    if store_dir().is_dir():
        with locked(_path(subject).with_suffix(".lock"), 10):
            if login_open(subject, ticket):
                _ticket_path(subject).unlink()


# -- last use --------------------------------------------------------------------
# PRIVACY.md §5: a stored session goes 12 months after its last use. The
# session file's own time cannot say when that was: it changes when the server
# refreshes the cookie, and does not when a refresh fails or there is no browser
# profile. So the day (UTC, nothing finer) stands in a file of its own, written
# when the person calls a tool or connects, never by a refresh.
#
# Off until the operator sets CATKNOWS_NOTE_LAST_USE=1: the privacy policy has
# to name this day before it is stored (deploy/README.md, "Logins unused for 12
# months"). Off: _mark_used(), the only writer, writes nothing, and
# remote_login.forget_unused() refuses to delete.


def notes_last_use() -> bool:
    return os.environ.get("CATKNOWS_NOTE_LAST_USE", "").strip().lower() in ("1", "true", "yes", "on")


def _used_path(subject: str) -> Path:
    return _path(subject).with_suffix(".used")


def today() -> date:
    return datetime.now(timezone.utc).date()


def used_on(subject: str) -> date | None:
    """The day of the last use. None: never noted, or the file is unreadable."""
    try:
        return date.fromisoformat(_used_path(subject).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def saved_on(subject: str) -> date | None:
    """The day (UTC) the session file was last written: a login, or a refresh
    during a call by the person. None: no session, or an impossible time."""
    try:
        return datetime.fromtimestamp(_path(subject).stat().st_mtime, timezone.utc).date()
    except (OSError, ValueError, OverflowError):
        return None


def _mark_used(subject: str) -> None:
    """Whoever calls this holds the session's lock."""
    p = _used_path(subject)
    if not notes_last_use():
        # A day from before the switch went off is wrong from now on.
        p.unlink(missing_ok=True)
        return
    p.touch(0o600)
    p.write_text(today().isoformat(), encoding="utf-8")


def touch(subject: str) -> None:
    """The person is using their session. Called on every tool call, writes once
    a day. Never raises: a tool call must not fail over this note."""
    try:
        if not notes_last_use() and not _used_path(subject).exists():
            return
        if notes_last_use() and used_on(subject) == today():
            return
        with locked(_path(subject).with_suffix(".lock"), 1):
            if _path(subject).exists():  # disconnected meanwhile: leave nothing behind
                _mark_used(subject)
    except Exception as e:
        print(f"catknows: last use of a session not noted: {type(e).__name__}", file=sys.stderr)


def stored() -> list[Stored]:
    """Everyone with a stored session, by hash."""
    d = store_dir()
    return [Stored(p.stem) for p in sorted(d.glob("*.session"))
            if re.fullmatch(r"[0-9a-f]{32}", p.stem)] if d and d.is_dir() else []


def login_running(subject: str) -> bool:
    """Is a login window open for them? A ticket older than a day is left over
    from a crash: no login lasts longer than minutes."""
    try:
        return time.time() - _ticket_path(subject).stat().st_mtime < 86400
    except OSError:
        return False


def load(subject: str) -> str | None:
    """Return the stored cookie header, or None if there is none / it's unreadable."""
    p = _path(subject)
    if not p.exists():
        return None
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(p.read_bytes()).decode()
    except InvalidToken:
        # Key rotated or file tampered with — treat as "no session" so the
        # user can just store a new one instead of hitting a 500 forever.
        return None


def age(subject: str) -> float | None:
    """Seconds since this subject's session was stored, or None if there is none.

    Drives the WAF-token refresh: the stored cookie's aws-waf-token ages while
    the login itself stays valid, so "how old is the file" is the cheap and
    honest staleness signal.
    """
    try:
        return max(0.0, time.time() - _path(subject).stat().st_mtime)
    except OSError:
        return None


def delete(subject: str) -> bool:
    """Remove this user's session file. True if there was one.

    Disconnecting is remote_login.disconnect(): it also deletes the browser
    profile, which is signed in at Skool just the same."""
    if not store_dir().is_dir():
        return False
    with locked(_path(subject).with_suffix(".lock"), 10):
        return remove_files(subject)


def remove_files(subject: str) -> bool:
    """The deleting itself. Whoever calls this holds the session's lock."""
    for p in (_label_path(subject), _ticket_path(subject), _used_path(subject)):
        p.unlink(missing_ok=True)
    p = _path(subject)
    if not p.exists():
        return False
    p.unlink()
    return True


# -- the connected account's name ----------------------------------------------
# So the dashboard can say *which* Skool account is connected instead of just
# "one is". Deliberately a separate file from the session: this is a display
# label, not a credential, and it must never be the reason the encrypted blob
# gets opened. Plain text for the same reason — it holds nothing that isn't
# already on the user's own screen.


def _label_path(subject: str) -> Path:
    return _path(subject).with_suffix(".who")


def save_label(subject: str, label: str) -> None:
    if not label:
        return
    p = _label_path(subject)
    p.write_text(label[:200], encoding="utf-8")  # bounded: it goes into a web page
    p.chmod(0o600)


def label(subject: str) -> str:
    """The connected Skool account's name, or empty if unknown.

    Empty is normal, not an error: sessions stored before this existed have no
    label, and Skool's page payload is not an API contract.
    """
    p = _label_path(subject)
    if not p.exists():
        return ""
    try:
        return p.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _cli(argv: list[str]) -> int:
    """Admin-side session management, so a cookie never has to cross a chat.

        catknows-session store <subject>    # cookie on stdin, never in argv
        catknows-session list
        catknows-session delete <subject>
        catknows-session forget-unused [--delete]   # not used for 12 months

    Run as the service user on the box that holds the store. Reads stdin so
    the cookie stays out of the shell history and out of `ps`.
    """
    usage = ("usage: catknows-session {store <subject>|list|delete <subject>|"
             "forget-unused [--delete]|self-check}")
    if not argv or argv[0] not in ("store", "list", "delete", "forget-unused", "self-check"):
        print(usage, file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]

    if cmd == "self-check":
        _self_check()
        return 0

    if not enabled():
        print("CATKNOWS_SESSION_DIR is not set — per-user sessions are off.",
              file=sys.stderr)
        return 1

    if cmd == "list":
        d = store_dir()
        files = sorted(d.glob("*.session")) if d.exists() else []
        # Subjects are hashed, so this can only ever count — by design.
        print(f"{len(files)} stored session(s) in {d}")
        return 0

    if cmd == "forget-unused":
        if rest not in ([], ["--delete"]):
            print(usage, file=sys.stderr)
            return 2
        from .remote_login import forget_unused

        return forget_unused(delete=bool(rest))

    if not rest:
        print(usage, file=sys.stderr)
        return 2
    subject = rest[0]

    if cmd == "delete":
        from .remote_login import disconnect

        try:
            existed = disconnect(subject)
        except Exception as e:
            print(f"error: not everything could be deleted: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        print("deleted" if existed else "nothing stored for that subject")
        return 0

    import getpass

    cookie = getpass.getpass("Paste the Skool cookie header (input hidden): ").strip()
    if "auth_token=" not in cookie:
        print("error: that has no auth_token= in it.", file=sys.stderr)
        return 1
    save(subject, cookie)
    touch(subject)
    print(f"stored, encrypted, for subject {subject}")
    return 0


def main() -> int:
    return _cli(sys.argv[1:])


def _self_check() -> None:
    """python -m catknows.sessions — round-trip, isolation, deletion."""
    import tempfile

    from cryptography.fernet import Fernet

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CATKNOWS_SESSION_DIR"] = tmp
        os.environ["CATKNOWS_SESSION_KEY"] = Fernet.generate_key().decode()

        assert enabled()
        assert load("alice") is None, "unknown subject has no session"

        save("alice", "auth_token=aaa; aws-waf-token=x")
        save("bob", "auth_token=bbb")
        assert load("alice") == "auth_token=aaa; aws-waf-token=x"
        assert load("bob") == "auth_token=bbb", "bob must not see alice's session"

        # age() is the WAF-refresh staleness signal: fresh ~0, unknown None.
        assert age("nobody") is None, "no session -> no age"
        a = age("alice")
        assert a is not None and a < 60, f"a just-saved session must be young: {a}"

        raw = _path("alice").read_bytes()
        assert b"aaa" not in raw, "the cookie must not sit on disk in the clear"
        assert "alice" not in _path("alice").name, "the subject must not be the filename"

        # Path traversal: a hostile subject must stay inside the store.
        assert _path("../../etc/passwd").parent == Path(tmp)

        # The display label lives beside the session, never inside it.
        assert label("alice") == "", "no label is the normal case, not an error"
        save_label("alice", "Alice A.")
        save_label("bob", "Bob B.")
        assert label("alice") == "Alice A." and label("bob") == "Bob B."
        assert b"aaa" not in _label_path("alice").read_bytes(), \
            "the label file must never carry the session"

        assert delete("alice") is True and load("alice") is None, "deletion must stick"
        assert label("alice") == "", "deleting must take the label with it (art. 17)"
        assert delete("alice") is False, "deleting twice is not an error"
        assert load("bob") == "auth_token=bbb", "deleting alice must not touch bob"
        assert label("bob") == "Bob B.", "deleting alice must not touch bob's label"

        # A refresh may only replace what it started from.
        assert renew("bob", "auth_token=bbb", "auth_token=new") == "auth_token=new"
        assert renew("bob", "auth_token=bbb", "auth_token=late") == "auth_token=new", "a newer login wins"
        assert renew("alice", "auth_token=aaa", "auth_token=late") is None
        assert load("alice") is None, "a refresh must not bring a deleted session back"
        assert not list(Path(tmp).glob("*.lock")), "no lock file stays behind"

        # A rotated key reads as "no session", not as a crash.
        os.environ["CATKNOWS_SESSION_KEY"] = Fernet.generate_key().decode()
        assert load("bob") is None, "unreadable session must degrade to None"

    print("sessions self-check OK (isolation, encryption at rest, deletion, key rotation)")


if __name__ == "__main__":
    raise SystemExit(main())
