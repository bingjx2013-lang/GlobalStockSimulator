# v0.7.0 Security & Operations baseline

## Delivered and covered by HTTP/unit tests
- Browser and admin web login issue random server-side sessions. Only SHA-256 token digests are persisted in `web_sessions`; the session cookie is HttpOnly, SameSite=Lax, path-wide, expiring, and Secure when production or forwarded HTTPS is detected.
- Cookie-authenticated POST requests require the CSRF cookie value repeated in `X-CSRF-Token`. Bearer Authorization is evaluated first and remains compatible for API clients.
- Web and admin clients use same-origin cookies and no longer store access tokens in localStorage.
- `GET /ready` performs `SELECT 1` through the configured database adapter and returns 503 when the database check fails. `/health` remains a liveness endpoint.
- TOTP and provider-neutral email-token primitives plus PostgreSQL custom-format backup/restore scripts remain available from the first candidate. The console email adapter logs tokens only in development.

## Deferred to v0.8.0
- Persisted TOTP enrollment, administrator login challenge, recovery codes, and management UX.
- Persisted email verification/password-reset token issuance, transactional one-time consumption, and account-state/password update endpoints. The console provider is not a real mail service.

## Operational limitations
- Session cookie security assumes HTTPS termination is correctly represented by `X-Forwarded-Proto: https` in production; deploy behind a trusted TLS proxy and do not trust arbitrary client-supplied forwarding headers.
- PostgreSQL backup scripts require pg_dump/pg_restore and a valid `GSS_DATABASE_URL`; CI mocks process invocation and does not perform a managed-database restore drill.
- The current rate limiter remains process-local; multi-instance production needs shared storage.
- No real market/news feeds, public deployment, or paid infrastructure are included.
