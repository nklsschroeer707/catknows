#!/usr/bin/env python3
"""Delete catknows accounts that never confirmed their email.

    prune_unverified.py            # dry run: counts only
    prune_unverified.py --delete   # delete them through the Keycloak admin API

An account goes when all of this holds: email not verified, created more than
PRUNE_DAYS (7) days ago, no catknows_tier attribute (founders and gifted tiers
stay, verified or not), not a service account. Everything else is left alone.

Why: until 13.12.2026 a script signed up strangers' addresses by the hundred.
Each of those rows is dead weight, and the signup funnel counted them as people.

Deletes go through the admin API, never SQL: Keycloak then removes credentials,
sessions and consents with the user. Prints counts, never names or addresses.

Reads KC_PRUNE_CLIENT / KC_PRUNE_SECRET from the environment (see
setup-prune-client.sh). Standard library only, so it runs on the bare host.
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
PAGE = 200


def is_dead(user, now_ms, days=DAYS):
    """True if this user representation may be deleted."""
    if user.get("emailVerified") is not False:
        return False
    # Service accounts are users too, unverified ones. The user list does not
    # carry serviceAccountClientId, so the name prefix is what identifies them.
    # Without this the job deletes its own account (seen in the local test).
    if user.get("serviceAccountClientId") or str(user.get("username", "")).startswith("service-account-"):
        return False
    if (user.get("attributes") or {}).get("catknows_tier"):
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
    token = get_token()
    before = call("GET", f"/admin/realms/{REALM}/users/count", token)
    # Collect first, delete after: deleting while paging shifts the offsets.
    dead = [u["id"] for u in unverified_users(token) if is_dead(u, now_ms)]
    print(f"accounts={before} unverified_older_than_{DAYS}d={len(dead)}")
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
        if not is_dead(fresh, now_ms):
            skipped += 1
            continue
        call("DELETE", f"/admin/realms/{REALM}/users/{uid}", token)
        gone += 1
    after = call("GET", f"/admin/realms/{REALM}/users/count", get_token())
    print(f"deleted={gone} skipped={skipped} accounts={after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
