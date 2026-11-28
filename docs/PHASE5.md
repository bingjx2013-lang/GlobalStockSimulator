# Phase 5 — Multiplatform Clients & Admin Console (v0.5.0)

## Scope delivered

### Responsive Web client (`/`)
- Public registration and login through `/auth/register` and `/auth/login`.
- Account cash balance, market catalogue, quotes and explicit quote data-status labels.
- Published news listing with original-source links.
- Paper order submission, order list/cancellation, portfolio and holdings.
- Uses the existing service APIs; no second account or trading implementation was introduced.

### Management console (`/admin-ui`)
- Authenticated admin/owner entry.
- User directory and role assignment (owner only).
- Configurable default virtual capital (owner only; future accounts only).
- News draft moderation and source registration/activation.
- Owner-only endpoints for owner roster and audit history.

### Android
- Native Android WebView wrapper with editable server base URL saved in SharedPreferences.
- Reuses the same-origin responsive web app and backend contracts.
- Android Studio project uses JDK 17, Android Gradle Plugin 8.2.2, compile SDK 34, min SDK 23.
- APK generation is a local Android Studio build step; no APK is claimed as built or tested in this environment.

## Owner-multi controls

The existing role model supports multiple `owner` rows. `POST /admin/users/role` is owner-only and audited. It rejects invalid roles, prevents self-demotion, and blocks demotion of the last active owner. `POST /admin/users/status` restricts non-owner admins to ordinary users and blocks self-suspension and suspension of the last active owner. `GET /admin/owners` and `GET /admin/audit` are owner-only. Administrative role/status events are stored in `admin_audit`.

## Design direction

A professional global-market workstation aesthetic: deep navy surfaces, cyan signal accent, restrained positive/negative status colors, dense but readable market tables, consistent labels, responsive layout and separate user/admin navigation. This carries forward the prior art-direction reference to Bloomberg/TradingView-style financial products; it does not reproduce their proprietary assets.

## Run

```bash
export GSS_OWNER_EMAIL='owner@example.com'
export GSS_OWNER_PASSWORD='replace-with-a-long-secret'
export GSS_TOKEN_SECRET='replace-with-a-long-random-secret'
export GSS_HOST='0.0.0.0'   # only if LAN devices need to connect
export GSS_PORT='8080'
python -m gss.server
```

Open `http://127.0.0.1:8080/` or `http://127.0.0.1:8080/admin-ui`. On a physical Android phone, use the server machine's reachable LAN address in the Android app (same Wi-Fi/LAN). Do not expose the development HTTP server directly to the public internet.

## Test results

- Python syntax compilation: passed.
- Automated unit + HTTP integration tests: 26 passed, 0 failed.
- HTTP integration covers health/version, Web and admin page delivery, CSS/JS asset delivery, authentication guard, owner promotion, owner roster, role audit and last-active-owner protection.
- Android Gradle/APK build: not run; Android SDK/Gradle build environment was not available in this execution.
- Browser visual acceptance: static assets and HTTP delivery verified; no full cross-device browser QA performed.

## Known limitations / production gates

- No licensed market-data or news provider is connected. Market prices may be absent; synthetic demo fixtures remain labelled and cannot be used by public order execution.
- No WebSocket streaming, automatic later-tick limit matching, complete global instrument master, FX conversion, market calendar or corporate-action processing.
- Android is a WebView shell, not a fully native charting/market-data implementation.
- Browser bearer tokens are stored in localStorage for this development build. Production should use a reviewed secure session/token design, MFA, email verification, password recovery, CSRF/CORS policy, rate limiting, audit coverage for all sensitive admin changes, secret rotation, HTTPS reverse proxy, PostgreSQL, backups, monitoring and privacy/legal review.
- The server currently has permissive development CORS and must not be directly exposed to public networks.
