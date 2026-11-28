# Global Stock Simulator v0.4.0 — Phase 4 Update Log

Date: 2026-11-28
Base version: v0.3.0
Release version: v0.4.0

## Delivered
- News source registry with license status and activation controls.
- News/article model supporting market news, issuer announcements, earnings, macro and analysis.
- Symbol/exchange tagging, timestamps, canonical URL uniqueness and moderation states.
- Public read APIs limited to published articles.
- Admin source/article management and moderation APIs protected by role checks.
- Publication guard requiring an active source, `licensed` or `public_domain` status, and explicit reviewer verification.
- SQLite schema initialization and PostgreSQL reference schema.

## Verification
- Automated tests: 21 passed, 0 failed.
- Python syntax compilation: passed.
- HTTP smoke tests: health 200; public news list 200; missing article 404; unauthenticated admin request 401.

## Limitations and operational cautions
- No live news vendor, RSS feed, exchange announcement provider, or crawler is connected.
- No synthetic news stories were generated or presented as real.
- License status is an administrative assertion and not a legal determination. Production publication requires legal review and documented rights.
- Current service remains a development HTTP server; do not expose it directly to the public internet. Production requires HTTPS reverse proxy, hardened secrets, rate limiting, audit logs, backups, monitoring and privacy review.
- Android app, Web frontend and full administration UI remain future work.
