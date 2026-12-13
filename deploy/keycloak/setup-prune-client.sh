#!/usr/bin/env bash
# Create the service account that prune_unverified.py signs in with. Idempotent.
#
#   docker compose exec -T \
#     -e KC_BOOTSTRAP_ADMIN_USERNAME=... -e KC_BOOTSTRAP_ADMIN_PASSWORD=... \
#     keycloak bash < setup-prune-client.sh > /etc/catknows/prune.env
#   chmod 600 /etc/catknows/prune.env
#
# Its own client rather than the admin login: it may manage users in the
# catknows realm and nothing else, and its secret lives in a root-only file, so
# the nightly job never needs the admin password. stdout carries only the two
# env lines; everything else goes to stderr.
set -euo pipefail

REALM=catknows
CLIENT=catknows-prune
KCADM=/opt/keycloak/bin/kcadm.sh

"$KCADM" config credentials --server http://127.0.0.1:8080 \
  --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
  --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null 2>&1

cid() {
	"$KCADM" get clients -r "$REALM" -q "clientId=$CLIENT" --fields id 2>/dev/null \
		| grep '"id"' | cut -d'"' -f4 | head -1 || true
}

if [ -z "$(cid)" ]; then
	"$KCADM" create clients -r "$REALM" \
	  -s "clientId=$CLIENT" \
	  -s enabled=true \
	  -s publicClient=false \
	  -s serviceAccountsEnabled=true \
	  -s standardFlowEnabled=false \
	  -s directAccessGrantsEnabled=false >&2
fi

for role in manage-users view-users query-users; do
	"$KCADM" add-roles -r "$REALM" --uusername "service-account-$CLIENT" \
	  --cclientid realm-management --rolename "$role" >&2
done

secret=$("$KCADM" get "clients/$(cid)/client-secret" -r "$REALM" | grep '"value"' | cut -d'"' -f4)
[ -n "$secret" ] || { echo "no client secret returned" >&2; exit 1; }
echo "KC_PRUNE_CLIENT=$CLIENT"
echo "KC_PRUNE_SECRET=$secret"
