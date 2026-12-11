# Part 5 — local PDS storage

This is an additive local `maawa_v2` snapshot, not a hosted release. Keep the V1 database, topics, checkpoints and website unchanged. Run the existing Part 5 batch and MongoDB loader before creating the PDS collections. The earlier loaders intentionally expect only six V2 collections; do not rerun those initial loaders after adding these nine collections. If initialization is interrupted, the initializer can resume matching schemas; a mismatched validator or unexpected collection causes a failure. No collection drops or overwrites are used.

Use `mongodb/init_part5_pds.js` with the local administrator; use `spark/part5_pds_storage.scala` with the existing restricted `maawa_v2_spark` user, Spark MongoDB connector 10.7.0, `spark.maawa.part5.path=/runtime/part5/batch-b6c0666ea2ee`, and `spark.maawa.part5.algorithmRunId=algorithms01`. Keep the existing shell if available. The algorithm acceptance marker and reviewed execution counts are required. This is deliberately a pinned research snapshot, not a general incremental ingestion service. Never run concurrent writers. After a partial write, inspect and rerun the same snapshot only; the key checks and replacement upserts allow repair. A new acquisition requires a fresh reviewed snapshot and migration plan.

| Collection | Unique key | Expected documents |
|---|---|---:|
| pds_minhash_metrics | scope | 2 |
| pds_minhash_matches | scope, incident_id, report_id | 26 |
| pds_minhash_exact | scope, incident_id, report_id | 26 |
| pds_cms_metrics | scope | 3 |
| pds_cms_frequencies | scope, token | 14650 |
| pds_cms_sketches | scope | 3 |
| pds_hll_metrics | scope | 5 |
| pds_hll_sketches | scope | 5 |
| pds_hll_merged | scope | 1 |

9 algorithm collections, 14,721 documents; 15 V2 collections, 18,187 documents including the earlier 3,466. Counts mix grains and repeated comparison scopes, not incidents. Exact/approximate MinHash pairs are separate experimental results; empty discrepancy outputs remain in Parquet and are checked. CMS frequencies have an `is_domain_term` flag; sketches are binary and must not be included in public API responses. Readback verifies content, sketch estimates and idempotent replay; the original six collection counts are checked, not their full contents. Do not expose source text, individual source IDs or frequency tables publicly until rights and scope review is complete. No new accuracy claims beyond the exact mathematical reference.

Authoring note: the JavaScript is syntax checked; the Scala is reviewed against actual output schemas but Spark/MongoDB execution must be validated locally. Record actual implementation, review and tests by each contributor; acknowledge AI assistance.
