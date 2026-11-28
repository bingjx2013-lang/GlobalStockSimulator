# Public deployment on Render (free tier)

This document describes the smallest supported public deployment of Global Stock Simulator v0.7.0.

## Architecture

- **Web service:** Render Python free instance, `python -m gss.server`
- **Database:** Render PostgreSQL free plan, connected through `GSS_DATABASE_URL`
- **Public URL:** `https://<service-name>.onrender.com`
- **TLS:** terminated by Render; the app receives `X-Forwarded-Proto: https` and marks session cookies `Secure`
- **Sessions:** persisted in PostgreSQL (`web_sessions`), HttpOnly cookies
- **CSRF:** double-submit cookie plus `X-CSRF-Token`

No paid resources are required for this configuration.

> **Free-tier warning**
> Render's free web service spins down after 15 idle minutes and wakes in about a minute.
> Render's free PostgreSQL instance expires after 30 days. Use Supabase or a paid Render
> database for a durable public deployment; the application itself does not need code changes.

## One-time setup

1. Sign in to <https://dashboard.render.com> with GitHub.
2. Choose **New → Blueprint**, connect the `bingjx2013-lang/GlobalStockSimulator` repository, and select `main`.
3. Render reads `render.yaml` and creates:
   - `global-stock-simulator` web service
   - `gss-postgres` free PostgreSQL database
4. When prompted, provide:
   - `GSS_OWNER_EMAIL`: the owner login email
   - `GSS_OWNER_PASSWORD`: at least 16 characters, unique and not reused
   - `GSS_ALLOWED_ORIGINS`: leave blank for same-origin use, or set the final `https://...onrender.com` URL
5. Apply the blueprint and wait for the first deploy.
6. Confirm `https://<service>.onrender.com/ready` returns:
   ```json
   {"status":"ready","database":"ok","version":"0.7.0"}
   ```
7. Open `https://<service>.onrender.com/` and register a normal user, or use the owner account.

## Required environment variables

| Variable | Source |
|---|---|
| `GSS_ENV` | `production` in `render.yaml` |
| `GSS_HOST` | `0.0.0.0` in `render.yaml` |
| `GSS_DATABASE_URL` | Render database connection string |
| `GSS_TOKEN_SECRET` | Render-generated secret |
| `GSS_OWNER_EMAIL` | Set during blueprint creation |
| `GSS_OWNER_PASSWORD` | Set during blueprint creation, 16+ chars |
| `GSS_ALLOWED_ORIGINS` | Optional; same-origin works when blank |
| `GSS_RATE_LIMIT_PER_MINUTE` | `120` in `render.yaml` |

Do not commit `GSS_TOKEN_SECRET`, the owner password, database URLs, or SMTP credentials.

## Post-deploy smoke test

```bash
BASE=https://<service>.onrender.com
curl -fsS "$BASE/health"
curl -fsS "$BASE/ready"
curl -fsS -o /dev/null -w '%{http_code}\n' "$BASE/"
```

Expected: health `200`, readiness `200` with `database: ok`, web client `200`.

## Operational limits

- Free web instance sleeps after 15 idle minutes; first request after sleep is slow.
- Free PostgreSQL expires after 30 days; export any needed data before expiry.
- In-process rate limiting is per instance. A horizontally scaled deployment needs a shared limiter.
- Email verification, password reset delivery, persisted MFA, backups/restore drills, monitoring, and licensed market/news feeds remain outstanding.
- This is a development/demo deployment, not a production-financial system.
