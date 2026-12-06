# Security policy

Cecil is a private, invite-only investing assistant run by one person for a small group of
friends. The code is public; the data and the running instance are not.

## Reporting a vulnerability

Please **don't open a public issue.** Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repository. Include what you found, how to
reproduce it and what an attacker could do with it.

You'll get an answer within a week. Fixes for confirmed issues ship as soon as they're ready,
and you'll be credited in the fix unless you'd rather not be.

Please don't test against the production site (`cecil.carlosbuesojr.com`) beyond what's needed
to show the issue. Never access other people's data, and don't run load tests or
denial-of-service tests. A local copy (`backend/` + `web/`, see the docs) is the right place
for anything heavier.

## Supported versions

Only the latest commit on `main` (Cecil 2.0) is supported. The v1 code in `api/`, `src/` and
`frontend/` is archived and no longer deployed.

## What's in place

| Area | Control |
| --- | --- |
| Passwords | Argon2id (v1 bcrypt hashes are rehashed at next sign-in); 10+ characters with a strength meter |
| Sessions | Random 256-bit bearer tokens, stored as SHA-256 hashes; "sign out everywhere"; disabled accounts lose sessions immediately |
| Brute force | Per-email lockout, per-IP limit and a global ceiling on auth endpoints |
| Abuse and cost | Per-user chat and media rate limits, per-user and shared monthly spend caps |
| Access recovery | One-time links created by the owner, hashed in the DB, expiring in 48 h (7 days for a first sign-in); requests never reveal whether an account exists |
| Isolation | Every query is scoped to the signed-in user; tested in `backend/tests/test_authz.py` |
| Uploads | Images only; decoded and re-encoded (strips EXIF/GPS and anything hidden), size-capped |
| Transport | HTTPS only (Vercel → Tailscale Funnel); HSTS |
| Browser | Strict CSP, `frame-ancestors 'none'`, nosniff, referrer and permissions policies |
| Audit | Sign-ins, failures, credential changes and admin actions are logged (never passwords) and visible to the owner |
| Monitoring | Unhandled errors reach the owner's inbox, at most once per hour per problem |
| Supply chain | Dependabot, `pip-audit`, `npm audit`, CodeQL and a secret scan on every push |
| Host | Dedicated user, systemd sandboxing (`ProtectSystem=strict`, `NoNewPrivileges`), memory caps, no inbound ports beyond Tailscale |
| Backups | Nightly SQLite snapshots on the device plus an off-device copy; a pre-deploy snapshot before every release |

The reasoning behind these, and the risks still accepted, are in
[docs/security/threat-model.md](docs/security/threat-model.md).
