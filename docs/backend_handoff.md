# Part 4 — Backend and dashboard handoff

## Connection

Use MongoDB database `maawa`, user `maawa_backend`, role `read`, authSource `maawa`. Backend outside Docker: `127.0.0.1:27017`; backend in same Compose network: `mongodb:27017`. Build URI from environment variables, percent-encode credentials, never send credentials to frontend. Example Node.js driver configuration (proposed):

```js
const uri = `mongodb://${encodeURIComponent(process.env.MONGO_BACKEND_USERNAME)}:${encodeURIComponent(process.env.MONGO_BACKEND_PASSWORD)}@${process.env.MONGO_HOST || '127.0.0.1'}:27017/maawa?authSource=maawa`;
```

Use one pooled client, validate query params, whitelist locations, limit pagination, return sanitized errors. Never expose raw database access from browser. MongoDB BSON Long should be serialized deliberately (safe integers for current counts; use strings if outside JS safe integer range). BSON Date UTC ISO string; month YYYY-MM; missing source values remain null, never implicitly zero. Do not send sketch binary fields in normal API responses.

## Suggested API contract (not implemented)

| Route | Source | Fields / filters |
|---|---|---|
| GET /api/overview | monthly_demolitions + monthly_protection, separately | sum incident_records,total_structures,total_displaced; separately protection_records,destruction_reports,damage_reports,unknown_destruction_records |
| GET /api/governorates | monthly_demolitions | group governorate, sum demolition metrics; optional from/to month |
| GET /api/camps | monthly_protection | group camp_name, sum protection metrics; optional from/to month |
| GET /api/demolitions/monthly | monthly_demolitions | month,governorate,incident_records,total_structures,total_displaced |
| GET /api/demolitions/daily | daily_demolitions | window_start,window_end,governorate,incident_records,total_structures,total_displaced |
| GET /api/protection/monthly | monthly_protection | month,camp_name,protection_records,destruction_reports,damage_reports,unknown_destruction_records |
| GET /api/protection/daily | daily_protection | window_start,window_end,camp_name,protection_records,total_destruction_reports,total_damage_reports,unknown_destruction_records |
| GET /api/context | monthly_regional_context | month,governorate, both sets of metrics (nullable),has_demolition_data,has_protection_data |
| GET /api/algorithms/minhash | minhash_matches, minhash_metrics, minhash_stability | similarity, dates, IDs, source_url, review_status; optional governorate/date_plausible, limit |
| GET /api/algorithms/cms | cms_domain_frequencies, cms_metrics | token,exact_count,estimated_count,absolute_error,relative_error and summary |
| GET /api/algorithms/hll | hll_metrics, hll_merged | scope,exact_distinct,estimated_distinct,relative_error,lg_config_k,serialized bytes/merged_estimate; exclude sketch |

The tested query reference is `mongodb/maawa_analytical_queries.js` (Q1–Q10). Copy query patterns, not hard-coded expected totals or regression checks, into API. Month bounds inclusive; daily date bounds start inclusive, end exclusive, UTC. Stable sort then pagination; exclude `_id` unless needed. Example monthly filter `{governorate:'Jenin',month:{$gte:'2025-01',$lte:'2025-12'}}`, sort `{month:1}`. For MinHash candidate lists use `date_plausible` and descending `jaccard_similarity`. 

## Expected snapshot and interpretation

Demolition 1117 records, 3588 structures, 6384 recorded displacement, all covered governorates. Protection only target camps: Jenin Camp 400/2/155, Nur Shams Camp 340/2/136, Tulkarm Camp 324/0/112 (records/destruction reports/damage reports), total 1064/4/403. Report indicators are not counts of destroyed buildings. No summing of daily and monthly totals or across distinct sources. Governorate data is not camp data. Regional context only Jenin and Tulkarm governorates: 32 both-source rows, 3 demolition only, 55 protection only. Same region/month does not imply matched incidents. Missing months/coverage should be gaps or labeled unavailable, not fabricated zeros. MinHash 13 textual candidates, 11 nonnegative publication lags, 2 negative, all unverified; exact-threshold precision/recall is not verified real-world matching accuracy. CMS document frequency and HLL token cardinality are not counts of humans. IDMC and OCHA report source streams are not standalone analytical MongoDB collections in this snapshot; IDMC figures must not be added to these demolition/protection totals.

## UI acceptance checklist

Show separate source cards and scope/date labels; governorate and camp filters must not be conflated. Monthly and daily charts should preserve coverage gaps; explain freshness (daily updates via incremental sink, monthly and algorithm outputs frozen until refreshed). Candidate list should show source links and unverified labels. Algorithm panel should distinguish approximation error and storage payload from actual human statistics. Test API against read-only credentials, invalid filters, empty results, BSON serialization, expected snapshot totals, and missing-source nulls. Backend implementation and API tests are still pending.
