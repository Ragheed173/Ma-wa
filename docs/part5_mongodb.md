# Part 5 — local MongoDB storage

Private research snapshot only. No writes to `maawa` (V1), Atlas, or Kafka. Requires the successful Part 5 batch run (six Parquet outputs). Keep raw data, runtime, credentials and unpublished text off Git. The current snapshot is intentionally pinned to the reviewed counts. Publication rights and manual OCHA scope review remain open. Do not expose these collections through a public API before review.

## Initialization (once)

Use the local Docker Compose MongoDB administrator, run `mongodb/init_part5_mongodb.js` via mongosh, then create the `maawa_v2_spark` user in `maawa_v2` with only `readWrite` on that database. Use `passwordPrompt()` interactively. Do not reuse existing V1 credentials or drop collections. If initialization partially fails, inspect state; do not rerun blindly. This creates partial structural validators (required fields and selected value constraints, not an exhaustive schema), unique business-key indexes and selected secondary indexes.

## Spark load

Copy `spark/part5_mongodb.scala` to `/tmp/part5_mongodb.scala` in `spark-master`. Use Spark 3.5.10 and `org.mongodb.spark:mongo-spark-connector_2.12:10.7.0`, 2 executor cores, 8 shuffle partitions, UTC, and redaction of password/URI options. Set `MONGO_V2_PASSWORD` interactively, pass it only to the Spark driver container process. Set `spark.maawa.part5.path` to the successful `/runtime/part5/batch-...` path. Load the Scala file in spark-shell. Never run concurrent writers. The code preflights source counts, keys, selected totals, aggregation reconciliation and destination keys; then upserts and compares all source columns (excluding Mongo `_id`) with explicit-schema readback, twice. Date-only Spark columns are stored as ISO strings. A failure can leave partial V2 writes; inspect and fix before retrying against the same snapshot. This is not an atomic multi-collection transaction or a test of end-to-end exactly-once delivery.

Expected collections: `ii_additional` 3028, `ii_monthly_region` 132, `ii_monthly_theme` 234, `camp_damage_assessments` 3, `ocha_additional_candidates` 64, `ocha_publication_counts` 5; total 3466 documents at mixed grains. Do not sum event records with monthly summaries, damage assessments or narrative candidates. Theme counts are non-additive. The daily streaming output remains in Parquet and is not loaded by this batch snapshot script. No probabilistic algorithm outputs are loaded yet.

Acceptance marker: `PART5_MONGODB_PASSED: 6 collections; 3466 documents; full readback; replay unchanged`. This package was syntax-checked for JavaScript and reviewed against the existing batch and V1 connector code; live MongoDB and Scala execution must be verified on the team's local cluster. Record actual authorship, review and testing contributions.
