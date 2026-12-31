# Deploying the catknows MCP server

Phase 0/1 of [docs/HOSTED_MCP_PLAN.md](../docs/HOSTED_MCP_PLAN.md): one VPS,
Caddy in front, the MCP server on loopback behind it.

**Target:** netcup VPS 500 (2 vCore, 4 GB, 128 GB NVMe), location **Nürnberg**,
Ubuntu 24.04. Domain **catknows.app**, MCP endpoint on `mcp.catknows.app`.

Why 128 GB and not a 40 GB plan: each user keeps a persistent Chromium profile
(plan §2a). A real one measures ~130 MB, plus ~700 MB for the Chromium install
itself — 40 GB runs out at a few hundred users, and moving a box full of
logged-in profiles later is the migration you don't want.

> **Read this before you start.** The MCP transport has no authentication of its
> own — anything reaching port 8000 is trusted. That is why the server binds
> `127.0.0.1` and Caddy is the only way in: never open that port in the firewall.
>
> Requests arriving *through* Caddy are authenticated (Keycloak OAuth, §7) and
> answered per user (§5), so more than one person can use this safely.
>
> **Sign-up is self-service since 2026-08-14.** Anyone can register, confirm
> their address, connect Skool and use the tools — no operator step in between.
> The token check is `email_verified`, in `may_use_service()` in
> `catknows/auth_oauth.py`, which every request passes through. Since
> 2026-11-14 a second check sits in front of every Skool tool: a paid tier in
> the catknows community on Skool (`catknows/billing.py`, see "Paid access
> through Skool" below). It is a dry run until `CATKNOWS_KASSE_AB` is set.
> Since 2026-12-21 an account that check would refuse first gets 25 free
> requests a month per Skool account (`catknows/quota.py`, see "Free requests"
> below).
>
> The old `catknows_service=true` attribute gated this until 2026-08-14 and no
> longer does: a per-account approval nobody performs is not a gate, it is a
> dead end. The realm still declares and mints the claim, and
> `deploy/keycloak/grant-service.sh` still writes it, so the billing check that
> replaces it later has its plumbing ready — but nothing reads it today, and
> setting it grants nothing. **There is no per-user kill switch right now**; to
> lock one account out, disable the user in Keycloak.
>
> What still has to be true before you hand out access: [PRIVACY.md](PRIVACY.md)
> and [DPA.md](DPA.md) are published where users can reach them, and the
> sub-processor agreements named in them are verified as actually in place (both
> files carry a TODO where that is still open).

## 0. Install the OS

netcup ships the VPS without an OS — there is no OS choice during checkout,
and none in the CCP (that panel is for contracts and invoices). It's in the
**[SCP](https://www.servercontrolpanel.de/)**, which arrives as its own mail
with separate credentials: *Media → Images → Ubuntu 24.04 LTS → install*.

Take the plain image, not one with a hosting panel (Plesk/cPanel): those claim
ports 80 and 443, which Caddy needs.

## 1. DNS

Point an A record at the server before installing Caddy — the TLS challenge
needs it:

```
mcp.catknows.app.   A   <server-ip>
```

## 2. Lock down SSH — before anything else

A fresh VPS is reachable from the whole internet the moment it boots, and
password logins get probed within hours. Do this first, from your own machine:

```bash
ssh-copy-id root@<server-ip>          # or paste your pubkey into the panel
ssh root@<server-ip> 'echo key login works'
```

Only once the key works, turn the password off — locking yourself out is the
one mistake here that costs a reinstall:

```bash
sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sed -i 's/^#*PermitRootLogin.*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config
# Ubuntu 24.04 splits config into sshd_config.d/ — a leftover file there wins.
grep -rlE '^\s*PasswordAuthentication\s+yes' /etc/ssh/sshd_config.d/ 2>/dev/null
sshd -t && systemctl reload ssh       # sshd -t first: never reload a broken config
```

Keep the current session open and confirm a *new* one still connects before
closing it.

```bash
apt update && apt upgrade -y
apt install -y unattended-upgrades && dpkg-reconfigure -plow unattended-upgrades
```

## 3. Server basics

```bash
adduser --system --group --home /opt/catknows catknows
mkdir -p /var/lib/catknows /etc/catknows
chown -R catknows:catknows /var/lib/catknows

ufw allow OpenSSH && ufw allow 80,443/tcp && ufw --force enable
# Port 8000 stays closed on purpose. Caddy reaches it over loopback.
```

## 4. catknows itself

```bash
apt update && apt install -y python3-venv git
sudo -u catknows git clone https://github.com/nklsschroeer707/catknows.git /opt/catknows
cd /opt/catknows
sudo -u catknows python3 -m venv .venv
# [hosted]: mcp>=2.2 (MCP Apps for the free-requests card), pyjwt, cryptography, wsproto
sudo -u catknows .venv/bin/pip install -e ".[hosted]"

# Chromium + its system libraries. --with-deps needs root; the browser lands
# in PLAYWRIGHT_BROWSERS_PATH so the service user can read it.
sudo -u catknows PLAYWRIGHT_BROWSERS_PATH=/var/lib/catknows/browsers \
  .venv/bin/playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=/var/lib/catknows/browsers \
  .venv/bin/playwright install-deps chromium
```

## 5. The Skool session

Two modes, and the choice decides whether anyone but you may use this server.

### Per-user sessions (required before anyone else logs in)

With `CATKNOWS_SESSION_DIR` set, each user stores their own Skool session and
every request is served from the one belonging to its OAuth subject. A request
without a verified user is refused — there is no shared session to fall back
to. Sessions are encrypted at rest with a key you generate once:

```bash
install -d -m 700 -o catknows -g catknows /var/lib/catknows/sessions

# Both go in /etc/catknows/env, never in the unit file — `systemctl show`
# prints Environment= lines to any user.
echo 'CATKNOWS_SESSION_DIR=/var/lib/catknows/sessions' >> /etc/catknows/env
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
echo 'CATKNOWS_SESSION_KEY=<that key>' >> /etc/catknows/env

systemctl restart catknows-mcp
```

Losing the key means every stored session becomes unreadable and each user
stores theirs again — annoying, not dangerous. Back it up wherever the rest of
your secrets live.

#### Onboarding a user

Self-signup is on (`registrationAllowed=true`) and needs nothing from you:

1. **They sign up** at `catknows.app` and confirm the address Keycloak mails
   them.
2. **They connect Skool** at `catknows.app/connect` through the streamed
   browser (§8).
3. **They add the connector** — `https://mcp.catknows.app/mcp` — in their AI
   client. Done.

Two things must be true before any tool answers: the address is confirmed, and
a Skool session is stored. Miss the first and every call is refused at the token
check (`may_use_service`, logged to the journal with the reason); miss the
second and the tools refuse for want of a session. The `/connect` page names
whichever is missing rather than leaving the user at an unexplained 401.

Until 2026-08-14 this list had a step 2 for you — granting
`catknows_service=true` per account. It is gone, along with the kill switch that
came with it. `grant-service.sh` still works and the realm still mints the
claim; nothing reads it. Re-arming it means putting the `if` back in
`may_use_service()` — and whatever grants it then has to do so automatically,
or new users are stranded exactly as before.

**Removing the attribute is the per-user kill switch.** It takes effect when
their current access token expires (minutes), without touching anyone else and
without deleting their data.

> **Before you touch this, know what was already tried.** An earlier version of
> this note claimed the realm-role mapper was broken. It is not — it works, and
> it was only ever measured against a DCR client, which carries no roles in its
> token by construction. A symptom at one client says nothing about the system.
>
> The real blocker was neither mapper: Keycloak 24+ only stores attributes its
> User Profile schema **declares**. `catknows_service` was not declared, so it
> could not be written at all, and any mapper reading it carried nothing —
> silently, with nothing in the log. `setup-realm.sh` declares it now
> (admin-only for view and edit; with `user` there, anyone could clear their own
> gate). Run `check-realm.sh` if you suspect drift.
>
> Either mapper would work today. The attribute stays because it is one field to
> set, and because the check is meant to become a paid-membership lookup later —
> not because roles failed.

#### Getting a session in by hand

The streamed login (§8) is the normal route. This is the fallback for when it
can't be used — no browser to hand, a debugging session, or the dashboard is
down. Do it **on the box**, as the service user:

```bash
sudo -u catknows CATKNOWS_SESSION_DIR=/var/lib/catknows/sessions \
  CATKNOWS_SESSION_KEY=<that key> \
  /opt/catknows/.venv/bin/catknows-session store <keycloak-user-id>
```

The prompt is hidden, so the cookie stays out of the shell history and out of
`ps`. It wants the **whole `Cookie:` request header** (DevTools → Network →
any request → Request Headers), not the bare token — the `aws-waf-token` in
there is what keeps Skool's WAF from 403'ing the paginated endpoints.

> **Never paste a Skool cookie into a chat with an AI.** It is a year-long
> bearer token for the whole account: no password, no 2FA. Anything typed to a
> model goes into a conversation log. That is why storing a session is a CLI
> command and **not** an MCP tool — a tool taking a cookie invites exactly that
> paste. A cookie that ever crossed a chat should be killed by logging out of
> all devices in Skool.

`forget_skool_session` (or `catknows-session delete <subject>`) removes a
stored session again — that one is safe as a tool, it carries no secret.

> Leave `CATKNOWS_COOKIE` unset in this mode — with the store on it is ignored,
> and keeping it around only invites confusion about whose data is served.

### Rate limiting and brute force

There is deliberately **no fail2ban and no Caddy rate-limit module** here.

Caddy can't rate-limit without a plugin, which means maintaining a custom build.
What that build would be guarding is already guarded elsewhere:

| Attack | Handled by |
|---|---|
| Guessing a password | Keycloak's own brute-force detection: 5 failures → 60 s, doubling to 900 s, plus a floor on how fast attempts may arrive. Per account, seen directly rather than parsed out of a log. |
| Mass account creation | Registration is open, so accounts *can* be created in bulk — but an account is not access. Every one of them is refused at `may_use_service()` until you grant `service` by hand, so the yield of the attack is a row in the user list. |
| Reaching data without a session | The session store refuses — no identity, or no stored session, means no request is served. |

What mass signups *do* cost is one Scaleway verification mail each, which is the
real exposure now that registration is open: a quota, not a breach. Watch the
TEM usage rather than pre-building a defence — and if it is ever abused, the
cheap answer is Keycloak's own reCAPTCHA on the registration form, not fail2ban.

fail2ban would add IP-level defence against *distributed* password guessing
across many accounts, at the cost of a regex over Caddy's console-format logs —
which deliberately omit the `Authorization` and `Cookie` headers. Still not
worth it: it guards passwords, and passwords are not what stands between a
stranger and this service.

### Single-session (one operator, your own data only)

Without `CATKNOWS_SESSION_DIR`, one Skool session serves every request. Fine
while you are the only one with an account; **do not** hand out access to
anyone else in this mode — they would see your community, your DMs, your
metrics.

**A server has no display, so the login window can't open** — the server raises
a clear error instead of hanging. Seed the session one of two ways:

- **Cookie (simplest):** put your Skool `Cookie` header in `/etc/catknows/env`:
  ```bash
  install -m 600 -o catknows -g catknows /dev/null /etc/catknows/env
  echo 'CATKNOWS_COOKIE=auth_token=...' >> /etc/catknows/env
  ```
- **Profile:** run the stdio server once on a machine with a display, then copy
  `~/.catknows/skool-profile` to `/var/lib/catknows/skool-profile`
  (`chown -R catknows:catknows` afterwards).

Either way the file holds a live session — `chmod 600`, never in git, never in
a backup that leaves the box.

## 6. Services

```bash
cp deploy/catknows-mcp.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now catknows-mcp
```

Caddy isn't in Ubuntu's archive — add the upstream repo first:

```bash
apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  > /etc/apt/sources.list.d/caddy-stable.list
apt update && apt install -y caddy

# The Caddyfile logs here; the package does not create it, and Caddy refuses
# the config with "permission denied" if it can't open the file.
mkdir -p /var/log/caddy && chown -R caddy:caddy /var/log/caddy

cp deploy/Caddyfile /etc/caddy/Caddyfile
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
systemctl restart caddy
```

## 7. Check it

```bash
systemctl status catknows-mcp
curl -sS -X POST https://mcp.catknows.app/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{
       "protocolVersion":"2025-06-18","capabilities":{},
       "clientInfo":{"name":"curl","version":"0"}}}'
```

A `serverInfo` with `"name":"catknows"` means the whole chain works. Then point
the MCP Inspector at `https://mcp.catknows.app/mcp` (transport: Streamable
HTTP), and after that add it as a connector on claude.ai.

### Is the realm still wired up?

That curl proves the transport, not the gate. When tokens are rejected —
`journalctl -u catknows-mcp | grep refusing` — check the realm before suspecting
a mapper:

```bash
cd /opt/catknows/deploy/keycloak
read -rsp "Keycloak admin password: " KCPW; echo
docker compose exec -T -e KC_BOOTSTRAP_ADMIN_USERNAME=admin \
  -e KC_BOOTSTRAP_ADMIN_PASSWORD="$KCPW" keycloak bash < check-realm.sh
unset KCPW
```

Read-only, and it names what each failure would break. Run it after a restart or
a realm import: a dropped user-profile declaration or a missing mapper surfaces
at runtime as "missing claim", which reads as a broken mapper and usually is
not — that misreading cost an afternoon on 2026-08-13.

Two things that are **not** proof and have misled us here:

* `kcadm get --fields <nested>` prints `{ }` over populated objects. Fetch the
  whole object and grep.
* An exit code of 0. Read the change back, always.

The one measurement that never lies is the token itself: decode it and look at
the claims.

## 8. The dashboard and the streamed Skool login

Plan §2a: a browser opens **on the server**, is streamed to the user, and they
log in to Skool inside it. Their password is typed on Skool's own login page. It
passes through this server as key presses and is never stored. Google/Apple SSO
simply works, because from Skool's side it is a real browser.

Why it has to be this way: Skool's `auth_token` is httpOnly and its WAF challenge
only solves in a real browser, and a login on `skool.com` in the *user's own*
browser sets that cookie on Skool's origin where this domain can never read it.
There is no OAuth redirect to borrow.

### Setup

```bash
# 1. Register the dashboard as a Keycloak client (public + PKCE, exact redirect)
cd /opt/catknows/deploy/keycloak
docker compose exec -T -e DASHBOARD_URL=https://catknows.app \
  keycloak bash < setup-dashboard-client.sh

# 2. Its env, alongside the session store's (same file, same key)
cat >> /etc/catknows/env <<'EOF'
CATKNOWS_DASHBOARD_CLIENT_ID=catknows-dashboard
CATKNOWS_DASHBOARD_URL=https://catknows.app
EOF

# 3. The service
cp /opt/catknows/deploy/catknows-dashboard.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now catknows-dashboard
systemctl status catknows-dashboard --no-pager

# 4. Caddy already has the catknows.app block — reload it
systemctl reload caddy
```

`CATKNOWS_OAUTH_ISSUER` is shared with the MCP server and already in that file.
There is **no client secret**: it is a public client and PKCE covers the code
exchange, so there is one less credential to rotate.

### Check it

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://catknows.app/            # 200
curl -s -o /dev/null -w '%{http_code}\n' https://catknows.app/privacy     # 200
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' \
     https://catknows.app/connect                                        # 302 -> /auth/login
```

Then in a browser: `catknows.app/connect` → sign in → *Open Skool login* → the
Skool page appears, streamed. Log in; the page reports the connected account and
stores the cookie encrypted. The browser profile stays on disk too, logged in to
Skool and **not** encrypted by catknows: `refresh_cookie` needs it to renew the
cookie. Treat `CATKNOWS_PROFILE_DIR` like the session store. Disconnecting deletes
both.

### Limits, deliberately

| Knob | Default | Why |
|---|---|---|
| `CATKNOWS_LOGIN_MAX_SESSIONS` | 2 | Each Chromium is ~300–400 MB. This box has 4 GB and **no swap**, with ~600 MB already in Keycloak. Past the cap a login is refused with a clear message rather than the kernel OOM-killing someone mid-password. |
| `CATKNOWS_LOGIN_TTL` | 300 s | A login takes seconds; anything older is an abandoned tab holding a slot. |
| `MemoryMax=1800M` (unit) | — | A runaway browser must not take Keycloak with it. Overshooting kills the dashboard alone, which restarts; the MCP endpoint keeps serving. |

After a RAM upgrade, raise `CATKNOWS_LOGIN_MAX_SESSIONS` and `MemoryMax` — no
code change needed.

The connected Skool account is checked against the catknows account and a
mismatch is **shown, not blocked**: using a different email at Skool than here is
perfectly normal, so refusing would lock out real users. Naming the account lets
the person notice the case that actually matters — signing into the wrong Skool
account.

### Logins unused for 12 months

PRIVACY.md §5 promises that a stored Skool session goes 12 months after its last
use. A nightly timer can keep that promise: it deletes the stored session together
with the browser profile. It needs to know the last use, and **both are off until
you switch them on**.

**The switch:** `CATKNOWS_NOTE_LAST_USE=1` in `/etc/catknows/env`. Then the server
notes the day (UTC) of the last tool call or login in `<hash>.used` next to the
session; its own cookie refresh does not count. Without the switch no such file is
written, on no way, and `forget-unused --delete` refuses (exit code 2) and changes
nothing. Notes from an earlier time with the switch on go with the next tool call,
and always when somebody disconnects or their account is deleted.

**Privacy policy first.** It has to name this day before it is stored. So: publish
the text (and the mail its §8 asks for), then the switch, then the timer.

A session without a readable day starts its 12 months with the first run of the
timer, so nobody is deleted too early. For sessions stored before that it means
later than 12 months after their real last use.

```bash
# 1. The new privacy policy is live. Then the switch, for both services:
#    the MCP server and the dashboard note the last use.
echo 'CATKNOWS_NOTE_LAST_USE=1' >> /etc/catknows/env
systemctl restart catknows-mcp catknows-dashboard

# 2. Dry run: counts only, writes nothing
sudo -u catknows env $(grep -E '^CATKNOWS_(SESSION_DIR|PROFILE_DIR|NOTE_LAST_USE)=' /etc/catknows/env | xargs) \
  /opt/catknows/.venv/bin/catknows-session forget-unused

# 3. The timer (it passes --delete). Its first run dates the existing sessions.
cp /opt/catknows/deploy/catknows-unused.service /opt/catknows/deploy/catknows-unused.timer /etc/systemd/system/
systemctl daemon-reload && systemctl start catknows-unused.service
journalctl -u catknows-unused -n 5 --no-pager   # deleted=0 dated=<all of them> failed=0
systemctl enable --now catknows-unused.timer
```

* **Output:** counts, never who. `skipped`: a login window or a refresh was open,
  next night again. `failed` (exit code 1): could not be deleted, tried again
  every night, look at it when it stays.
* **It refuses** (exit code 2, nothing deleted) when `CATKNOWS_NOTE_LAST_USE` is
  off, when more than `CATKNOWS_UNUSED_MAX` (100) would go at once, when not a
  single session was used in the last 30 days, or when something is due and the
  cleanup has not yet run 14 days in a row (gaps of up to a week are fine). The
  last one catches a clock that jumped: `cleanup-runs` next to the sessions holds
  the first and the last day of the row, a jump starts it anew. Twelve months
  after the first run many old sessions come due in the same night.
* **`but_file_newer`**: the note says over 12 months, but the session file was
  written since. It is written only on a login or a refresh, and a refresh needs a
  call by the person, so the note is wrong. Kept. Look for `last use of a session
  not noted` in the journal of `catknows-mcp`. Restoring sessions from a backup
  without their file dates (`cp` without `-p`) looks the same and delays their end
  by up to 12 months, once.
* **`profiles_left_over`**: browser profiles without a session, left from a
  disconnect that was cut off, in which nothing was written for a week. The dry run
  only counts them, the timer deletes them (`profiles=`). More of them than
  sessions: it refuses, then `CATKNOWS_SESSION_DIR` is probably wrong.
* **The clock:** the service waits for `time-sync.target`. That works only with
  `systemctl enable systemd-time-wait-sync` (systemd-timesyncd) or `chrony-wait`.
* A person whose login was deleted is told by the tools to connect Skool again.
  Their catknows account stays.

## Outbound SMTP is blocked

netcup blocks outbound 25, 465 and 587 (anti-spam). Verified on this box:

```bash
timeout 8 bash -c 'cat < /dev/null > /dev/tcp/smtp.tem.scaleway.com/465' \
  && echo open || echo blocked
```

Use a provider's alternate port instead — Scaleway TEM listens on **2465**
for implicit TLS. The failure mode is a bare `SocketTimeoutException`, which
reads like a wrong host or bad credentials rather than a blocked port, so
check reachability first when mail "just doesn't send".

## Paid access through Skool

catknows hosted is billed through the catknows community on Skool (decided
2026-11-13): Premium or VIP unlocks it, Skool is the merchant of record, this
box holds no payment data. `catknows/billing.py` has the whole story; the
operational part:

* **Who passes:** founders (accounts created before 2026-11-18 09:00 Berlin, one Keycloak id
  per line in `/var/lib/catknows/billing/founders.txt`), gift exceptions with an
  end date (sent along with the list), and anyone whose connected Skool account
  is on the payer list. Not connected = no tools anyway; the check applies the
  moment they connect. The Skool account is read from the stored session's
  `auth_token` (a JWT with `user_id`) — this box never asks Skool who pays.
* **Where the list comes from:** the operator's automation reads the community's
  ordinary members page with `tiers=premium,vip` every 6 h and pushes it over
  SSH with a key that can only run the receiver. The receiver runs as root
  (it reads Keycloak through docker), so nothing it runs, reads as code or
  writes into belongs to the service user: `deploy/billing/install.sh` installs
  it from a root-owned checkout (never from `/opt/catknows`), the system
  `python3` runs it with `-I`, and its directory `/var/lib/catknows-billing` is
  `root:catknows 2750` — the MCP server only reads it. Re-run the install after
  every deploy that touches `billing.py` or `sessions.py`.

  ```bash
  # once, as root
  git clone -b hosted-mcp https://github.com/nklsschroeer707/catknows.git /usr/local/src/catknows
  sh /usr/local/src/catknows/deploy/billing/install.sh
  # founders: ids from the 2026-11-01 export, nothing else
  # (the CSV has CRLF line ends: strip the \r, or no line matches)
  awk -F, '{sub(/\r$/,"")} NR>1 && $4=="True"{print $1}' /root/gruender-2026-11-01.csv \
    > /var/lib/catknows-billing/founders.txt && chmod 640 /var/lib/catknows-billing/founders.txt
  # the key line (public key from the operator's machine)
  echo 'command="/usr/local/sbin/catknows-billing-receive",restrict ssh-ed25519 AAAA… kasse@homelab' >> /root/.ssh/authorized_keys

  # each update
  cd /usr/local/src/catknows && git pull -q && sh deploy/billing/install.sh
  ```

  From `/etc/catknows/env` the receiver reads only `CATKNOWS_KASSE_AB`,
  `CATKNOWS_SESSION_DIR` and `CATKNOWS_SESSION_KEY`; that file belongs to the
  service user, so nothing else from it may reach a root process.

* **What `receive` does:** checks and stores the list (`payers.json`), decides
  for every account (state in `/var/lib/catknows-billing`), and prints one line of numbers — accounts, founders,
  exceptions, connected, payers, would refuse, refused, mails — plus the hosts
  Keycloak's Trusted Hosts policy turned away in the last 24 h (host names
  only), so a new AI client that cannot register gets noticed.
* **The switch:** `CATKNOWS_KASSE_AB=1` in `/etc/catknows/env`, then
  `systemctl restart catknows-mcp`. Missing = dry run: nobody is refused, no
  mail, the numbers say who *would* be.
* **When armed:** an account that is neither founder, exception nor payer is
  on the free plan (next section) and gets one mail through the realm's SMTP
  account (see "Outbound SMTP is blocked"). Once its free requests are used,
  every Skool tool answers with the plans link. Nothing is deleted; login,
  dashboard and stored session stay. Paying again makes it unlimited with the
  next list. `blocked.json` lists who is on the free plan and since when.
* **Safety:** a list older than 36 h, marked incomplete, or suddenly empty
  refuses no one new (the sender marks the last two; this box checks the age).
  Who was refused under the last good list stays refused. A state file that
  does not parse fails *open* — refusing a paying user is the worse failure.

## Free requests

Since 2026-12-21 every account the paid check would refuse gets 25 free tool
calls per calendar month (UTC), counted per connected Skool account
(`catknows/quota.py` has the reasons). Payers, founders and gift exceptions
never reach the counter. The dry run counts nobody.

* **Where:** one SQLite file, `CATKNOWS_QUOTA_DB`, default
  `/var/lib/catknows/free-requests.sqlite`. The MCP server creates it (mode
  0600, WAL) on the first free request; the dashboard only reads it. Both run
  as `catknows`, and `/var/lib/catknows` is already their `ReadWritePaths`, so
  there is nothing to create, no migration, no new unit.
* **What:** `skool_id, month, n`. Rows older than the current month and the two
  before it are deleted on every count, at most once a day from any hosted
  tool call and at start (PRIVACY.md §2.8). By hand:
  `sudo -u catknows /opt/catknows/.venv/bin/python -m catknows.quota purge`.
* **Deleting an account** (by email, PRIVACY.md §6): first `sudo -u catknows env $(grep -E '^CATKNOWS_(SESSION_DIR|SESSION_KEY|PROFILE_DIR|QUOTA_DB)=' /etc/catknows/env | xargs)
  /opt/catknows/.venv/bin/python -m catknows.quota forget-account <keycloak id>`,
  which deletes the free-request rows, the stored Skool session and the browser
  profile. Then delete the account in Keycloak. Not the other way round, and only
  once it printed "Skool login deleted" or "was not stored". "Was not stored"
  means nobody connected Skool under this id: compare the id once more, a wrong
  one looks the same. "NOT fully deleted": the browser was still in use, run it
  again. Exit code 1 without that word only says that no free-request row could
  be matched. Unconfirmed accounts that the prune timer deletes have none of
  this: connecting Skool and tool calls need a confirmed email.
* **Backups:** the file holds Skool ids. If `/var/lib/catknows` is backed up,
  keep those copies no longer than three months, or leave
  `free-requests.sqlite*` out (losing it only resets this month's counts).
* **Look at it:** `sudo -u catknows sqlite3 /var/lib/catknows/free-requests.sqlite
  'select month, count(*), sum(n), sum(n >= 25) from free_requests group by month'`
  (accounts, requests, accounts at the limit per month).
* **Broken file:** the server logs `free request counter failed, counting in
  memory` and keeps counting in memory, still 25 per account and month, until
  the file works again or the process restarts. Payers are never affected.
  Move the broken file aside; the next request creates a new one (everyone's
  count for the month starts again at 0).
* **Card:** with mcp>=2.2 (the `[hosted]` extra) the server registers
  `show_upgrade` with an MCP Apps card (`catknows/upgrade_app.py`); from the
  20th free request on, results carry one line "x of 25 free requests left".
  On 1.x the counting and the refusal text work, card and line are missing.
* **Connecting is free:** `forget_skool_session`, `show_upgrade` and the
  dashboard never spend a request (`login_to_skool` and `update_catknows` are
  not registered on the hosted server).
* **Only what returns something counts:** a call that fails (Skool error,
  refusal, bad argument), a confirm that wrote nothing and a draft that needed
  no Skool call cost nothing; the request is taken up front and given back.
  A draft that read Skool (a reply's target, a member list) counts once, also
  when it refuses, and its first confirm is then free. Only the first
  confirm of a draft that writes nothing is given back; retries count. Before counting or
  refusing, the server rereads which Skool account is connected, so an upgrade
  with a newly connected Skool account counts from the next call, not after
  the 4 h client rebuild.
* **After an upgrade:** free again as soon as the next payer list arrives. A
  purchase is seen live by the operator's automation and the list is pushed
  within minutes; otherwise the list comes every 6 h.

## Announcement mail

PRIVACY.md §8 promises an email to registered users before a material change.
`deploy/announce.py` sends one text to every account of the catknows realm with a
confirmed email that is enabled and not a service account, each address once.
Standard library only; it runs as root with the system `python3 -I` from the
root checkout, like the billing receiver, and reuses `catknows/billing.py` for
Keycloak (`docker exec ... psql`) and for the SMTP account, sender and Reply-To
Keycloak already uses. Nothing secret is read from elsewhere or printed.

The text lives in `deploy/announcements/<name>.txt`: first line `Subject: ...`,
then the body, sent exactly as written.

```bash
cd /usr/local/src/catknows && git pull -q            # root checkout, brings the text too
T=deploy/announcements/free-plan-2026-12.txt
python3 -I deploy/announce.py --text $T                    # dry run: counts, domains, the text
python3 -I deploy/announce.py --text $T --test-to you@example.com   # one mail, to you only
nohup python3 -I deploy/announce.py --text $T --send --yes > /root/announce-send.log 2>&1 &   # everyone
```

**Without the change pushed yet** (way B): copy the three files into a
root-only directory with the same layout, the script finds `billing.py` as
`../catknows/billing.py` next to its own `deploy/`:

```bash
# from the laptop, out of the checkout
ssh <server> 'mkdir -m 700 /tmp/ann'
scp deploy/announce.py deploy/announcements/free-plan-2026-12.txt catknows/billing.py <server>:/tmp/ann/
# on the server, as root
install -d -m 700 -o root -g root /root/announce /root/announce/deploy \
  /root/announce/deploy/announcements /root/announce/catknows
install -m 644 -o root -g root /tmp/ann/announce.py /root/announce/deploy/announce.py
install -m 644 -o root -g root /tmp/ann/free-plan-2026-12.txt /root/announce/deploy/announcements/
install -m 644 -o root -g root /tmp/ann/billing.py /root/announce/catknows/billing.py
rm -rf /tmp/ann
cd /root/announce && sha256sum deploy/announce.py catknows/billing.py deploy/announcements/*   # compare with the laptop
```

Then the same commands from `/root/announce`. The progress file is the same
(`/var/lib/catknows/announce-free-plan-2026-12.sent`), whichever way. Keep it:
deleting it means a repeated run mails everyone again.

* **`--send` needs `--yes`.** Without it, it prints how many are still open,
  the subject and the progress file, and stops. `--pause` is at least 1 s.
* **Run `--send` under `nohup`** (or tmux): a dropped SSH connection would end
  it mid-run. Watch it with `tail -f /root/announce-send.log` (no addresses in
  it) and `wc -l /var/lib/catknows/announce-free-plan-2026-12.sent` (sent plus
  refused). Done when the log's last line starts with `sent`.
* **Dry run is the default.** It prints the number of recipients, how many the
  progress file already has, the domains with at least 3 accounts (the rest as
  "other") and the text. Never an address.
* **Resumable.** Each sent address is written as the sha256 of its lower-case
  form to `/var/lib/catknows/announce-<name>.sent` (0600, root; a symlink or a
  file owned by someone else is refused). A second run skips those. An address
  the mail server refuses (no such mailbox) is written as `<hash> refused`,
  not retried and not counted as an error. Three other SMTP errors in a row
  stop the run; run the same command again to resume.
* **Output:** progress every 25, errors as their type, last line
  `sent N, skipped N (sent before), refused N, errors N`.

## Testing from the box itself

netcup does no hairpin NAT: the server cannot reach its **own** public IP, so
`curl https://mcp.catknows.app/...` on the box times out even when everything
works. That looks exactly like a broken vhost and isn't.

Test the local path with the real hostname instead:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' \
  --resolve mcp.catknows.app:443:127.0.0.1 https://mcp.catknows.app/mcp
```

For "does the world see it", ask from somewhere else — your laptop, or
`curl` from any other host.

## If Chromium won't start

Ubuntu 23.10+ ships `kernel.apparmor_restrict_unprivileged_userns=1`, which
blocks Chromium's namespace sandbox; the unit's `NoNewPrivileges=true` rules
out the SUID helper as well. If the first login fails with a sandbox error,
grant the exception to our binary only — not to the whole system:

```bash
CHROME=$(ls -d /var/lib/catknows/browsers/chromium-*/chrome-linux*/chrome | head -1)
cat >/etc/apparmor.d/catknows-chromium <<EOF
abi <abi/4.0>,
include <tunables/global>
profile catknows-chromium $CHROME flags=(unconfined) {
  userns,
  include if exists <local/catknows-chromium>
}
EOF
apparmor_parser -r /etc/apparmor.d/catknows-chromium
systemctl restart catknows-mcp
```

The blunt alternative is `sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`,
which lifts the restriction for every process on the box — the profile above
does the same job scoped to one binary. Note the path changes when Playwright
updates Chromium, so re-run this after a version bump.

**Not `--no-sandbox`.** This process renders pages from a site you don't
control while holding a live session; the sandbox is what stands between a
browser exploit and that session.

## Updating

```bash
cd /opt/catknows                                  # pip needs the folder
systemctl stop catknows-mcp catknows-dashboard    # old code must not load new files
sudo -u catknows git pull --ff-only
sudo -u catknows git rev-parse HEAD               # the commit you released?
sudo -u catknows .venv/bin/pip install -e ".[hosted]"
sudo -u catknows .venv/bin/python -c "import mcp.server.apps"   # 2.x present?
systemctl start catknows-mcp catknows-dashboard
# billing.py or sessions.py changed? The root receiver runs its own copy:
cd /usr/local/src/catknows && git pull -q && sh deploy/billing/install.sh
```

The site and the tools are down in between, so pick a quiet hour. Restart both
units every time. The dashboard is a second process and does not
pick up changes from the MCP restart; it imports `sessions`, `billing` and
`quota` (free requests), not only `dashboard.py` and `remote_login.py`.
Website files (`deploy/web/`) are served by the dashboard from `/opt/catknows`,
so the pull plus that restart publishes them.

## Usage records and their retention

The verifier writes one `catknows: serving subject <sub> via <client>` line per
accepted request — the only place per-person usage is visible, because Caddy
strips the bearer token and so logs an empty `user_id`. Read it with:

```bash
journalctl -u catknows-mcp --since "7 days ago" | grep "serving subject" \
  | awk '{print $8}' | sort | uniq -c | sort -rn
```

The subject maps to a stored session file as `sha256(subject)[:32]`.

**[PRIVACY.md](PRIVACY.md) §2.5 promises these are kept 30 days**, and journald
by default rotates on size alone, which makes no such promise. Set the limit so
the text is true:

```bash
mkdir -p /etc/systemd/journald.conf.d
cat >/etc/systemd/journald.conf.d/catknows-retention.conf <<'EOF'
# PRIVACY.md §2.5 states usage records are kept 30 days. Without this, journald
# rotates on size only and a quiet month would keep them far longer.
[Journal]
MaxRetentionSec=30d
EOF
systemctl restart systemd-journald
journalctl --header | grep -i retention   # confirm it took
```

## Writes

Off unless you set `CATKNOWS_ALLOW_WRITE=1` in `/etc/catknows/env`. Leave it
off until you actually want posting from the server — the draft-first confirm
still applies, but a remote server acting as you deserves the extra lock.

### Post/comment emergency switch (off since 2026-11-14)

On 2026-08-22 Skool un-listed comments written through its API: the object
survived (`GET /posts/{id}` → 200) but left the thread, measured in two
communities under two accounts. The cause was replies at the third level, fixed
in 4c0d317; the switch has been off since 2026-11-14 and hosted posts and
comments normally. Keep it as an emergency brake: to stop posts and comments
again, set in `/etc/catknows/env`:

```
CATKNOWS_WRITE_MODE=draft_only
CATKNOWS_WRITE_ALLOW_SLUGS=hoomans-9944
```

`draft_only` makes `create_post`/`create_comment` return a copy-paste block the
user pastes into Skool's own editor — nothing is written for them. `send_dm`,
`edit_*`, `delete_*` and the course tools are unaffected (no un-listing seen
there). `CATKNOWS_WRITE_ALLOW_SLUGS` is a comma-separated exemption list for the
control experiment — those communities still write normally. Remove the two
variables (the normal state) to restore full posting.

### DM limits (off)

Two optional limits per Skool account, in `/etc/catknows/env`, read after a
restart:

| Variable | Limits |
|---|---|
| `CATKNOWS_DM_PER_DAY` | sent direct messages in the last 24 hours, `send_dm` and `start_dm` together |
| `CATKNOWS_NEW_CHATS_PER_WEEK` | newly opened chats in the last 7 days (`start_dm` to somebody new); Skool itself allows 10 a week |

Whole numbers from 1. Unset means no limit; an unreadable value or 0 also means
no limit, with one line in the journal at the next DM. At the limit nothing goes
to Skool and the user reads from when it works again. The count is kept in
memory only, so a restart sets it back to zero, also in the middle of the week;
then Skool's own limit answers with HTTP 429, and `start_dm` says so.

### The write-audit log (board D8)

Every write catknows sends to Skool appends one JSON line to
`CATKNOWS_AUDIT_LOG` (the unit sets `/var/lib/catknows/writes.jsonl`). It is
written in `http._write_api2`, the single function all three write verbs pass
through, so no caller can forget it and a write tool added later is covered
without anyone remembering to wire it up.

It records metadata only: timestamp, tool, community, the ids written to, HTTP
status, a hash of Skool's response, and the mode. **No post text, no DM text,
no member data** — see [PRIVACY.md](PRIVACY.md) §2.6. It writes, it never
steers: no throttle, no queue, and a log that cannot be written drops its line
to stderr rather than failing the write.

A request that `draft_only` refused is logged too, with status
`BLOCKED_draft_only` and no response. That is deliberately *not* a write — do
not count those as posts. It answers a different question: how often people
want to post while posting is paused.

```bash
# writes per tool, last 7 days
jq -r 'select(.ts > (now-7*86400 | todate)) | .tool' /var/lib/catknows/writes.jsonl \
  | sort | uniq -c | sort -rn

# the un-listing rate the whole log exists for: what did we write, and when
jq -r 'select(.tool=="create_comment" and .status==200)
       | [.ts, .community, .created_id] | @tsv' /var/lib/catknows/writes.jsonl
```

**[PRIVACY.md](PRIVACY.md) §2.6 promises 90 days.** Nothing rotates a plain
append-only file, so say so to logrotate or the promise is just text:

```bash
cat >/etc/logrotate.d/catknows-writes <<'EOF'
# PRIVACY.md §2.6 states write-audit lines are kept 90 days.
/var/lib/catknows/writes.jsonl {
    daily
    rotate 90
    missingok
    notifempty
    copytruncate
    create 0600 catknows catknows
}
EOF
logrotate -d /etc/logrotate.d/catknows-writes   # dry run, confirm it parses
```

`copytruncate` on purpose: the server holds the file open per append, so a
rename-based rotation would leave it writing into the rotated-away inode.

## Data protection

The box processes other people's member data (names, emails). It's on German
soil with a German provider on purpose — see [../LEGAL.md](../LEGAL.md).

The Art. 28 GDPR processing agreement (AVV) with netcup is **in place** since
2026-08-11, covering this VPS. It declares no payment data — which is only true
because `normalize.scrub` strips the Stripe/payout fields Skool ships inside
otherwise ordinary payloads. **Weakening the scrub would make a signed contract
inaccurate**, not just leak a field.

Still open before anyone else uses this: a public privacy policy, and the fact
that you become *their* processor in turn. Phase 3.
