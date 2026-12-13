#!/usr/bin/env python3
"""Delete catknows accounts that never confirmed their email.

    prune_unverified.py            # dry run: counts only
    prune_unverified.py --delete   # delete them through the Keycloak admin API

An account goes when all of this holds: email not verified, created more than
PRUNE_DAYS (7) days ago, not on the founders list (founders stay, verified or
not), not a service account. Everything else is left alone.

Why: until 13.12.2026 a script signed up strangers' addresses by the hundred.
Each of those rows is dead weight, and the signup funnel counted them as people.

Deletes go through the admin API, never SQL: Keycloak then removes credentials,
sessions and consents with the user. Prints counts, never names or addresses.

Reads KC_PRUNE_CLIENT / KC_PRUNE_SECRET from the environment (see
setup-prune-client.sh) and the founders list from PRUNE_KEEP_FILE. A missing or
empty list stops the run: better no cleanup than a founder gone. Standard library only, so it runs on the bare host.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("KC_URL", "http://127.0.0.1:8080")
REALM = os.environ.get("KC_REALM", "catknows")
DAYS = int(os.environ.get("PRUNE_DAYS", "7"))
# Refuse to act when the batch is implausibly large: a bug in the filter should
# stop here, not empty the realm. The one-off cleanup raises it on purpose.
MAX_DELETE = int(os.environ.get("PRUNE_MAX", "100"))
KEEP_FILE = os.environ.get("PRUNE_KEEP_FILE", "/var/lib/catknows-billing/founders.txt")
PAGE = 200


def load_keep(path=KEEP_FILE):
    """Account ids that are never deleted. Raises if the list is missing or empty."""
    with open(path, encoding="utf-8") as f:
        keep = {line.strip() for line in f if line.strip()}
    if not keep:
        raise RuntimeError(f"{path} is empty")
    return keep


def is_dead(user, now_ms, keep, days=DAYS):
    """True if this user representation may be deleted."""
    if not user.get("id") or user["id"] in keep:
        return False
    if user.get("emailVerified") is not False:
        return False
    # Service accounts are users too, unverified ones. The user list does not
    # carry serviceAccountClientId, so the name prefix is what identifies them.
    # Without this the job deletes its own account (seen in the local test).
    if user.get("serviceAccountClientId") or str(user.get("username", "")).startswith("service-account-"):
        return False
    created = user.get("createdTimestamp")
    if not isinstance(created, int):
        return False
    return created < now_ms - days * 86_400_000


def call(method, path, token=None, data=None, form=False):
    body = None
    headers = {}
    if data is not None:
        body = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


def get_token():
    out = call("POST", f"/realms/{REALM}/protocol/openid-connect/token", form=True, data={
        "grant_type": "client_credentials",
        "client_id": os.environ["KC_PRUNE_CLIENT"],
        "client_secret": os.environ["KC_PRUNE_SECRET"],
    })
    return out["access_token"]


def unverified_users(token):
    first = 0
    while True:
        page = call("GET", f"/admin/realms/{REALM}/users?emailVerified=false"
                           f"&briefRepresentation=false&first={first}&max={PAGE}", token)
        if not page:
            return
        yield from page
        first += PAGE


def main():
    delete = "--delete" in sys.argv[1:]
    now_ms = int(time.time() * 1000)
    keep = load_keep()
    token = get_token()
    before = call("GET", f"/admin/realms/{REALM}/users/count", token)
    # Collect first, delete after: deleting while paging shifts the offsets.
    dead = [u["id"] for u in unverified_users(token) if is_dead(u, now_ms, keep)]
    print(f"accounts={before} kept_by_list={len(keep)} unverified_older_than_{DAYS}d={len(dead)}")
    if not delete:
        print("dry run, nothing deleted")
        return 0
    if len(dead) > MAX_DELETE:
        print(f"refusing: {len(dead)} is above PRUNE_MAX={MAX_DELETE}", file=sys.stderr)
        return 2
    gone = skipped = 0
    for i, uid in enumerate(dead):
        if i % 200 == 0:
            token = get_token()  # access tokens are short-lived
        # Read it again right before deleting: someone may have confirmed since.
        try:
            fresh = call("GET", f"/admin/realms/{REALM}/users/{uid}", token)
        except urllib.error.HTTPError:
            skipped += 1
            continue
        if not is_dead(fresh, now_ms, keep):
            skipped += 1
            continue
        call("DELETE", f"/admin/realms/{REALM}/users/{uid}", token)
        gone += 1
    after = call("GET", f"/admin/realms/{REALM}/users/count", get_token())
    print(f"deleted={gone} skipped={skipped} accounts={after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
