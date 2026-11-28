# Phase 4 — Global Financial News Center (v0.4.0)

## Scope delivered
- Source registry with homepage URL, license status, activation flag and notes.
- Attributed article records for market news, issuer announcements, earnings, macro and analysis.
- Symbol/exchange association, publication and retrieval timestamps, canonical URL deduplication.
- Draft/review/published/rejected/archived workflow and source verification state.
- Public endpoints expose published records only; administrative endpoints require admin role.
- Publication is blocked unless a source is active, its license is marked `licensed` or `public_domain`, and the reviewer explicitly verifies attribution.

## API
- `GET /news/articles?symbol=AAPL&category=...&article_type=news&q=...&limit=50`
- `GET /news/article/{id}`
- `GET /admin/news/articles?status=draft|published|rejected|archived`
- `GET /admin/news/sources`
- `POST /admin/news/sources` — create source
- `POST /admin/news/sources/status` — activate/deactivate and/or update license status
- `POST /admin/news/articles` — create attributed draft
- `POST /admin/news/articles/moderate` — review/publish/archive

## Important limitations
No external news provider, exchange announcement feed, RSS feed, or web crawler is connected in this release. No article content is synthesized. Admin-entered records are drafts until reviewed. The license status is an operator assertion, not legal verification. Production ingestion requires provider contracts/permissions, source-specific adapters, retention rules and legal review. Full-text storage should only be used where the applicable license permits it.
