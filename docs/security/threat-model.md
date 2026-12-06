# Cecil threat model

Last reviewed: 2026-12-05. Review again when a new data source, a new way in (an endpoint,
an integration) or a new kind of user is added.

## What we protect

| Asset | Why it matters |
| --- | --- |
| Friends' accounts and conversations | They talk about real money: positions, amounts, plans |
| The Anthropic API key and the budget | Anyone who can make Cecil talk spends Carlos's money |
| The Pi Zero and the tailnet | A foothold there reaches Carlos's home network and other devices |
| Push keys, session tokens, access links | Each one is a way to act as someone |
| Backups | Same data as the live DB, stored on the SD card and on Carlos's PC |

## How a request travels

```
browser ──HTTPS──▶ Vercel (static site + /api rewrite)
                     └──HTTPS──▶ Tailscale Funnel (cecil.tail48a0bd.ts.net)
                                   └──▶ 127.0.0.1:8000  Cecil (FastAPI, SQLite) on the Pi Zero
                                          ├──▶ Anthropic API (answers)
                                          ├──▶ Yahoo Finance (prices, news)
                                          └──▶ Groq (voice notes → text)
```

Trust boundaries: the browser (untrusted), the public internet up to Funnel (untrusted, and
the Funnel URL can be reached directly, without Vercel), the Pi (trusted), and third-party
APIs (trusted to answer, **not** trusted for content: news and web pages are data).

## Threats and what stops them

| Threat | Mitigation | Tested |
| --- | --- | --- |
| Password guessing | Argon2id, 10+ chars, per-email lockout, per-IP limit, global ceiling on auth | `test_auth.py`, `test_security.py` |
| Stolen session token | 256-bit random, hashed at rest, "sign out everywhere", deleted on disable/reset | `test_auth.py` |
| One friend reading another's data | Every query filters by the signed-in user; ids from the URL are re-checked | `test_authz.py` |
| A friend calling owner endpoints | `owner_user` dependency on every `/api/admin/*` route | `test_authz.py` |
| Running up the bill | Per-user chat limits (20/h, 100/day), media limits, a monthly cap per user (default $5, set in Admin) | `test_security.py`, `test_engine.py` |
| XSS → token theft | No raw HTML is ever rendered (Markdown only, no `rehype-raw`, no `dangerouslySetInnerHTML`), strict CSP, `connect-src 'self'` | header drift test |
| Clickjacking | `frame-ancestors 'none'`, `X-Frame-Options: DENY` | `test_security.py` |
| Malicious uploads | Image types only, decoded and re-encoded (drops EXIF/GPS and payloads), size cap enforced before reading the body | `test_features.py`, `test_security.py` |
| Memory exhaustion on the Pi | Bodies over 26 MB refused from the header; bounded reads; systemd `MemoryMax=320M` | `test_security.py` |
| SQL injection | Parameterised queries everywhere; SQL text is built only from fixed fragments | `test_security.py` |
| Path traversal | Uploads are looked up by id in the DB, never by a path from the request | `test_security.py` |
| Account takeover by "forgot password" | No self-service reset: only Carlos creates access links; requests never reveal if an account exists | `test_auth.py` |
| Someone on the home Wi-Fi | Cecil listens on 127.0.0.1 only; Funnel is the only way in, over HTTPS | — |
| Leaked secrets in the public repo | `.env` files outside the repo (`~/cecil-data/.env`, mode 600); CI secret scan over all history | CI |
| Vulnerable dependency | Dependabot weekly, `pip-audit` and `npm audit` in CI, CodeQL | CI |
| Bad release | One-command deploy with DB snapshot, health check and automatic rollback | `deploy/deploy.sh` |
| SD card dies | Nightly snapshots (30 daily, 52 weekly) plus a copy pulled to the PC at logon | — |
| Silent failures | Errors become an inbox note for Carlos (max once per hour per problem); audit log in Admin | `test_security.py` |

## Risks we accept (for now)

- **`X-Forwarded-For` can be forged** by anyone hitting the Funnel URL directly, so the per-IP
  limit can be dodged. The per-email lockout and the global ceiling still hold.
- **`script-src 'unsafe-inline'`**: Next's static export needs inline bootstrap scripts.
  With no HTML from users or models ever rendered, there's no way to inject one.
- **Session token in `localStorage`**: an XSS would expose it. Accepted because of the line
  above; moving to an `HttpOnly` cookie would need CSRF protection and a same-site API.
- **Prompt injection** through news or web pages could skew an answer. Cecil's tools are
  read-only (no trades, no messages, no money moves), so the worst case is a bad
  recommendation, which the odds check and the user's judgment should catch.
- **Carlos can read friends' questions and Cecil's full answers** in Analytics (decided
  2026-12-06, to audit answer quality and cost). Only the owner role can open that view
  (tested). **Friends should be told this.**
- **Single device.** If the Pi dies, Cecil is down until it's restored from backup (minutes
  with a spare SD card). No high availability: it isn't worth the cost here.
- **Chunked uploads without `Content-Length`** spool to the Pi's disk before the size check.
  Disk is plentiful (100+ GB) and only signed-in users reach the upload endpoints.

## Owner checklist

- Rotate the Anthropic and Groq keys if a device with `.env` access is lost.
- Check **Admin → Seguridad** after a burst of failed sign-ins.
- Merge Dependabot PRs once CI is green; deploy with `deploy/deploy.sh`.
- Keep the PC's `B:\cecil-backup` task enabled; test a restore once a quarter.
