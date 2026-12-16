#!/usr/bin/env bash
# Point the catknows realm at our login and email theme.
#
#   cd /opt/catknows/deploy/keycloak
#   docker compose up -d          # picks up the themes/ mount
#   docker compose exec -T \
#     -e KC_BOOTSTRAP_ADMIN_USERNAME=... -e KC_BOOTSTRAP_ADMIN_PASSWORD=... \
#     keycloak bash < setup-theme.sh
#
# Run it after the mount exists: setting loginTheme to a theme Keycloak cannot
# see leaves every login screen on the built-in one, silently.
set -euo pipefail

REALM=catknows
THEME=catknows
KCADM=/opt/keycloak/bin/kcadm.sh

: "${KC_BOOTSTRAP_ADMIN_USERNAME:?pass the admin username}"
: "${KC_BOOTSTRAP_ADMIN_PASSWORD:?pass the admin password}"

# The theme has to be on disk in the container, or the realm points at nothing.
if [ ! -f "/opt/keycloak/themes/$THEME/login/theme.properties" ]; then
  echo "theme not mounted: /opt/keycloak/themes/$THEME/login/theme.properties missing" >&2
  echo "check the volumes: entry in compose.yml, then 'docker compose up -d'" >&2
  exit 1
fi

"$KCADM" config credentials --server http://127.0.0.1:8080 \
  --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" \
  --password "$KC_BOOTSTRAP_ADMIN_PASSWORD" >/dev/null

# loginTheme covers login, registration, email verification, password reset and
# the OAuth consent screen — every page a tester meets on the way in.
# emailTheme covers the mails: verify email and reset password are ours, the
# rest fall back to the built-in text inside our frame.
if [ ! -f "/opt/keycloak/themes/$THEME/email/theme.properties" ]; then
  echo "email theme not mounted: /opt/keycloak/themes/$THEME/email/theme.properties missing" >&2
  exit 1
fi
"$KCADM" update "realms/$REALM" -s "loginTheme=$THEME" -s "emailTheme=$THEME"

# The verify link lived 5 minutes; 33 people were too slow for that
# (04.11.-16.12.2026). One day for that link only. Password reset keeps the
# realm-wide 5 minutes: a reset link is worth more to a thief.
"$KCADM" update "realms/$REALM" \
  -s 'attributes."actionTokenGeneratedByUserLifespan.verify-email"=86400'

for field in loginTheme emailTheme; do
  got=$("$KCADM" get "realms/$REALM" --fields "$field" --format csv --noquotes)
  if [ "$got" != "$THEME" ]; then
    echo "realm still reports $field=$got" >&2
    exit 1
  fi
done

echo "realm $REALM now uses the $THEME login theme"
echo "check it: https://auth.catknows.app/realms/$REALM/account"
