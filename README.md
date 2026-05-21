# LUVKASEofficial — Internal Etsy Open API v3 tool

Private automation service for **LUVKASEofficial**: OAuth 2.0 (authorization code + **PKCE** per [Etsy authentication](https://developer.etsy.com/documentation/essentials/authentication)), SQLite-backed token storage, and a small FastAPI surface for completing the browser login.

## Stack

| Layer | Choice |
|--------|--------|
| Language | Python 3.11+ |
| HTTP API | FastAPI |
| HTTP client | `httpx` |
| Database | SQLite (default) via SQLAlchemy — swap `DATABASE_URL` for PostgreSQL later if you want |
| Config | `pydantic-settings` (environment variables) |

## Prerequisites

- Python **3.11** or newer on your PATH.
- An Etsy app from [Your Apps](https://www.etsy.com/developers/your-apps) with a registered **HTTPS** redirect URI (Etsy rejects `http://` callbacks).

### Local HTTPS note

Etsy's redirect rules expect `https://`. For local development, typical options are:

- **Reverse tunnel** (ngrok, Cloudflare Tunnel, etc.) exposing `https://.../auth/etsy/callback`, registered verbatim in the Etsy app, and set as `ETSY_REDIRECT_URI`, or  
- A locally trusted TLS setup (mkcert + reverse proxy) bound to the same URL you register with Etsy.

Do **not** commit a real `.env` or your SQLite file if it contains tokens.

## Setup

From this directory (path contains spaces — keep the quotes in PowerShell):

```powershell
cd "c:\Users\w088s\OneDrive\Documents\E-Commerce\Etsy\Accounts\Account 2\LUVKASEofficial\LUVKASEofficial Personal Access API"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
copy .env.example .env
# Edit .env: set ETSY_CLIENT_ID, ETSY_REDIRECT_URI, and optional ETSY_CLIENT_SECRET / scopes
```

## Run the development server

```powershell
uvicorn luvkase_etsy.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` for interactive OpenAPI.

## OAuth flow (first-time)

1. Ensure `ETSY_REDIRECT_URI` matches the Etsy app **exactly** (scheme, host, path, casing, no extra `/`).
2. In a browser, open **`GET /auth/etsy/start`** (Swagger: try it out, or visit  
   `http://127.0.0.1:8000/auth/etsy/start`).
3. Etsy redirects to your HTTPS callback with `code` and `state`.  
4. Tokens are stored in SQLite (`./data/luvkase_etsy.db` by default).  
5. Check **`GET /auth/etsy/status`** for a non-secret summary (prefix + expiry).

Manual refresh: **`POST /auth/etsy/refresh`**.  
Application code should call `EtsyOAuthService.get_valid_access_token(db)` before API calls so tokens are refreshed shortly before the ~1 hour expiry.

## Project layout

```
luvkase_etsy/
  main.py                 # FastAPI app + lifespan (creates tables, purges stale OAuth state)
  config.py               # Env-driven settings (client id/secret, redirect, scopes, DB URL)
  exceptions.py           # EtsyOAuthError, EtsyRateLimitError
  api/
    router.py             # Aggregates route modules
    routes/
      health.py
      oauth.py            # /auth/etsy/* OAuth helpers
  db/
    base.py               # SQLAlchemy DeclarativeBase
    models.py             # OAuth pending row + token row (id=1)
    session.py            # Engine + SessionLocal + get_db dependency
    oauth_repository.py   # Persistence helpers
  services/
    etsy_oauth.py         # PKCE, authorize URL, token exchange, refresh, get_valid_access_token
```

## Listing sync (next step)

Inventory sync is **not** implemented in this initial commit. The next increment will add a job/endpoint that calls the Open API with a token from `get_valid_access_token`, respects **429** / `Retry-After`, and upserts listing inventory into a local table.

## Security

- Keep **`ETSY_CLIENT_ID`**, **`ETSY_CLIENT_SECRET`**, and the SQLite DB (tokens) out of version control.  
- Never paste live secrets into chat or tickets; use `.env` on your machine only.  
- Treat refresh tokens like passwords (90-day lifetime per Etsy docs — plan to re-consent if they lapse).
