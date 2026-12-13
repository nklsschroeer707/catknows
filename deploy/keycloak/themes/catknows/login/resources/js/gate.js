// Marks this visitor as a real browser that rendered the page.
//
// The signup form was being posted by a script that never loads CSS or JS and
// submits 0.1 s after fetching the form (measured 13.12.2026: 79 of 82
// signups). Each one mailed a verification link to a stranger's address.
// Caddy refuses a registration POST without this cookie (deploy/Caddyfile,
// auth.catknows.app), before Keycloak creates an account or sends mail.
//
// ponytail: a constant, not a secret. It stops clients that do not run
// scripts; someone driving a real browser gets through. Next step up if that
// happens is a challenge widget (Turnstile).
document.cookie = "ck_gate=1; Path=/realms/; Max-Age=3600; SameSite=Strict; Secure";
