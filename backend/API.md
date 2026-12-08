# Ma'wa analytical API

All routes are GET and read from MongoDB through the backend read-only account. No data are hardcoded in handlers. Responses are `{data, meta}` except the existing `/api/health`. Errors: 400 INVALID_QUERY, 404 NOT_FOUND, 500 INTERNAL_ERROR; health 503 if unavailable.

- `/api/overview`: `data.demolitions` and `data.protection`, separate monthly aggregates. `from`, `to` optional YYYY-MM inclusive. Empty scopes have `source_rows:0` and null totals.
- `/api/governorates`, `/api/camps`: grouped monthly totals; `from`, `to` optional YYYY-MM inclusive.
- `/api/demolitions/monthly`, `/api/protection/monthly`, `/api/context`: optional YYYY-MM inclusive `from`, `to`; `governorate` (demolitions/context) or `camp_name` (protection). Context only Jenin and Tulkarm.
- `/api/demolitions/daily`, `/api/protection/daily`: same location filters, `from` inclusive and `to` exclusive YYYY-MM-DD, UTC.
- `/api/algorithms/minhash`: `data.candidates`, `data.metrics`, `data.stability`, `data.publication_lags`; optional `governorate`, `date_plausible=true|false` filters apply to candidates only.
- `/api/algorithms/cms`: `data.frequencies`, `data.metrics` (ten domain terms).
- `/api/algorithms/hll`: `data.metrics`, `data.merged`, excluding binary sketches.

Timeline, context and candidate lists accept `limit` (default 200, max 1000) and `offset` (default 0, max 1000000). `meta.total` is the filtered total; ordering is deterministic. Invalid/unknown parameters are rejected. BSON dates use UTC ISO timestamps, large Long values become strings if unsafe as JS numbers. No snapshot totals are embedded in API queries; expected values in `tests/analytics-smoke.mjs` are historical regression assertions only. No source coverage is represented by null, not fabricated zeros. Daily data and monthly snapshots have separate freshness; do not sum them together. Candidate matches are unverified; metrics measure exact-threshold retrieval, not human-confirmed incident linkage.

Run `npm run typecheck`, `npm run build`, `npm run check:db` from backend. Start `npm run dev`, then in a second terminal in backend run `node tests/analytics-smoke.mjs`. The tests expect the frozen historical snapshot and do not mutate data. If API_PORT differs, set API_BASE_URL to the actual loopback URL. Tests use built-in Node fetch and assert (no extra dependencies). The suite is an HTTP smoke/regression test, not exhaustive unit or browser testing.
