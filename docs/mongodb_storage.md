# MongoDB storage and acceptance

Validated locally 2026-12-02: MongoDB 8.0.38, Spark 3.5.10, Scala 2.12.18, Java 17, MongoDB Spark Connector 10.7.0, Kafka 3.9.1. Local standalone development setup, not production HA. Persistent `mongo-data` volume; host binding 127.0.0.1:27017, internal mongodb:27017. Root authenticates against admin; Spark and backend against maawa. Keep credentials out of Git and logs.

## Collections and business keys

| Collection | Historical rows | Unique business key |
|---|---:|---|
| daily_demolitions | 863 | window_start, window_end, governorate |
| daily_protection | 740 | window_start, window_end, camp_name |
| monthly_demolitions | 230 | month, governorate |
| monthly_protection | 116 | month, camp_name |
| monthly_regional_context | 90 | month, governorate |
| minhash_matches | 13 | incident_id, report_id |
| minhash_metrics | 1 | hash_tables, seed, similarity_threshold |
| minhash_stability | 1 | hash_tables, similarity_threshold |
| cms_frequencies | 4496 | token |
| cms_domain_frequencies | 10 | token |
| cms_metrics | 1 | epsilon, confidence, seed |
| cms_sketch | 1 | epsilon, confidence, seed |
| hll_metrics | 3 | scope, lg_config_k |
| hll_sketches | 3 | scope, lg_config_k |
| hll_merged | 1 | lg_config_k |
| algorithm_manifest | 10 | dataset |
| Total | 6579 | Mixed analytical grains, not incidents |

Each collection uses strict key-field `$jsonSchema` validation and `uq_business_key` unique index. Secondary indexes: `idx_governorate_day`, `idx_camp_day`, `idx_governorate_month`, `idx_camp_month`, `idx_region_month`, `idx_candidate_review`. Validation covers business keys, not every analytic field. Snapshot loader checks source keys/counts, existing destination keys/indexes, daily latest batch version, full read-back and replay equality. Replacement upserts use the business keys and preserve nulls; never sum update-mode versions. Snapshot writes are not a cross-collection transaction.

## Streaming

`streaming_mongodb_sink.scala` reads demolition/protection topics, parses JSON, filters required fields and target camps, uses UTC event time, 1-day windows, 30-day watermark, update mode, AvailableNow, foreachBatch and replace/upsert. Uses separate persistent checkpoints `runtime/checkpoints/mongodb_daily_demolitions_v1` and `mongodb_daily_protection_v1`. Historical test: 1117/2781 Kafka rows, 863/740 windows, zero watermark drops, full equality to reference; restart without new input: zero rows/updates. Live test on isolated topic: 6 events, 5 accepted, 1 dropped; 3 final windows, counts (1,2,2), structures (1,6,8), displaced (2,8,10). Existing window updated during running query, restart no duplicate updates. Test collection removed; test topic/checkpoint retained. Historical counts unchanged.

`verifyHistorical=true` checks frozen baseline; `false` enables incremental AvailableNow runs using same checkpoint. Incremental mode is implemented but not validated on newly arriving production records. Do not delete checkpoints while keeping target state; do not run snapshot reload concurrently or after live data without explicit reconciliation. No upstream incident-level dedup guarantee. Monthly and algorithm snapshots do not automatically refresh with daily updates. No claim of end-to-end exactly-once, multi-node availability, or production deployment.

## Acceptance evidence

- Connector test: insert value 1; replace same key with value 2; one document remains; temporary collection removed.
- Snapshot: all 16 sources validated, 6579 stored, read-back and repeat load identical.
- Read-only analytics Q1–Q10 passed. Natural and hinted Jenin monthly query used `idx_governorate_month`, 10 returned/10 keys/10 documents examined; 1/0 ms displayed. Not a general performance guarantee.
- Final acceptance: all 16 key schemas/indexes and counts, manifest, CMS 74780-byte sketch, three HLL 16424-byte sketches and merged payload checked. Spark write/read succeeded; duplicate error 11000, invalid type/missing key error 121 in temporary collection. Backend write denied error 13. Both accounts passed; snapshot counts retained.

Evidence is from local execution logs, not CI. Fresh clone and cross-platform reproduction remain to be verified.
