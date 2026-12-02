# Cecil web

The Cecil 2.0 website: a static Next.js export (no Node server). All data comes
from the Cecil API (`backend/`) in the browser, using a bearer token.

## Run locally

```powershell
# 1. API (terminal 1) - data lives in ~/cecil-data, outside the repo
cd backend
.venv\Scripts\cecil serve            # http://localhost:8000

# 2. Website (terminal 2)
cd web
npm run dev                          # http://localhost:3000
```

`.env.development` already points the site at `http://localhost:8000`.
First time only: put `ANTHROPIC_API_KEY=...` in `~/cecil-data/.env`, then run
`.venv\Scripts\cecil create-owner you@example.com "Your name"` from `backend/`.

## Build

```powershell
npm run build        # -> out/  (plain HTML/CSS/JS)
```

`NEXT_PUBLIC_API_URL` is baked in at build time:

| Where | `NEXT_PUBLIC_API_URL` |
|---|---|
| Local dev | `http://localhost:8000` (from `.env.development`) |
| Vercel (pages only) | the Zero's Tailscale Funnel URL; add the Vercel domain to the API's `ALLOWED_ORIGINS` |
| Served by the Pi | empty, so the site and the API share an origin; set `WEB_DIR=/path/to/web/out` for `cecil serve` |

Links use query parameters (`/chat/?c=12`, `/invite/?t=...`), so any static host works
without rewrites. When the API can't be reached, the site shows a calm "Cecil is resting"
screen and keeps retrying.
