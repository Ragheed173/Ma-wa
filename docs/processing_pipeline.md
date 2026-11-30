# Part 2 — Kafka and Spark processing pipeline

## Scope

Historical replay of the frozen cleaned dataset, batch analysis, stateful event-time aggregation, and local persisted results. The tests documented here were reported from the team's local Windows/Docker environment on 30 November 2026. MongoDB and probabilistic processing remain pending integration.

## Infrastructure

| Component | Configuration |
|---|---|
| Kafka | 3.9.1, one KRaft broker/controller, persistent volume |
| Main topics | 3 partitions each, replication factor 1 |
| Spark | 3.5.10 standalone, one worker, 2 cores, 2 GiB worker memory |
| Scala / JVM | 2.12.18 / Java 17 |
| Kafka connector | `spark-sql-kafka-0-10_2.12:3.5.10` |
| Host producer | Python, kafka-python 3.0.13, `127.0.0.1:9092` |
| Container broker address | `kafka:29092` |
| Local shared storage | host `runtime/` mounted at `/runtime` on master and worker |

The single broker and single worker on a single physical host are suitable for development, not a highly available distributed deployment. Shared bind-mounted storage does not survive loss of the host.

## Ingestion

| Kafka topic | JSONL input | Records | Key | Historical date field |
|---|---|---:|---|---|
| `maawa.demolitions` | `demolitions_clean.jsonl` | 1117 | incident_id | event_date |
| `maawa.protection` | `protection_clean.jsonl` | 2781 | incident_id | event_date |
| `maawa.displacement` | `idmc_clean.jsonl` | 442 | incident_id | event_date |
| `maawa.reports` | `ocha_reports_clean.jsonl` | 129 | report_id | report_date |

The producer loads and sorts records by historical date, topic and key. It schedules events according to the selected historical days per second, then publishes JSON encoded as UTF-8 with the source record ID as key. Kafka message timestamps represent publication during replay; report dates are publication dates, not necessarily event dates. Kafka guarantees ordering within a partition, not globally across partitions. Producer acknowledgements and idempotence are enabled; with replication factor one they do not provide broker redundancy or deduplication across separate producer sessions.

The observed original full replay at 100 historical days/sec covered 2020-12-31 to 2026-10-26 across all four sources, acknowledged 4,469 messages, took 21.26 seconds and reported 210.20 messages/sec. This rate is replay-paced, not peak Kafka capacity. The subsequent replay guard rejected a second run; the revised main producer's successful fresh full replay path has not yet been rerun.

## Batch processing

`test_kafka_connection.scala` reads bounded Kafka offsets and validated 4,469 records with distinct keys within each topic. `batch_processing.scala` applies explicit schemas, `from_json`, date conversion and ID/date checks, then uses Spark SQL temporary views to calculate source-specific aggregations. It validated 1,117 demolition records, 3,588 structures and 6,384 recorded displaced, and 1,064 target-camp protection records. IDMC roles were 334 Triangulation and 108 Recommended figure; these are kept separate and not summed with OCHA demolition figures.

## Stateful streaming

`streaming_processing.scala` and `streaming_protection.scala` use Kafka `readStream`, explicit JSON schemas, historical event time in UTC, one-day windows, 30-day watermark, update mode and `foreachBatch` Parquet output. The protection query filters to the three target camps before aggregation. Each query has its own checkpoint and output directory. `AvailableNow` processes available data and terminates; the separate `streaming_demo.scala` uses a five-second processing-time trigger for ongoing micro-batches.

The Parquet layout stores window updates by `batch_id`; select the latest update for each composite window key rather than summing multiple versions. Batch-directory overwrite provides a retry-friendly local convention, not a general transactional exactly-once sink guarantee.

## Monthly analysis

`monthly_analytics.scala` reads the latest daily window versions, aggregates by calendar month, and maps the camps to their governorates. It aggregates protection indicators before a full outer join on month and governorate, avoiding duplication of demolition totals when two camps map to Tulkarm. Missing-source metrics stay null and source-presence flags distinguish missing data from recorded zero values. The join provides context, not evidence of incident identity.

| Output | Observed rows |
|---|---:|
| Daily demolition windows | 863 |
| Daily protection windows | 740 |
| Monthly demolitions | 230 |
| Monthly protection | 116 |
| Monthly regional context | 90 |

The monthly totals matched the batch and streaming baselines; `validate_outputs.scala` checked the three monthly tables for expected counts, duplicate keys and consistent source-presence flags.

## Pending final integration

- Connect processed results to MongoDB, including a streaming sink and batch queries over MongoDB data.
- Implement and evaluate the probabilistic algorithms against exact results (error, memory and runtime).
- Build and validate backend/dashboard outputs.
- Provide a permitted data sample or reproducible download script, and test setup on another team member's machine.
- Validate daily snapshot uniqueness and totals explicitly before MongoDB handoff; the current dedicated output validation script checks monthly tables only.

## Technical references

- Apache Spark 3.5.10 documentation: https://spark.apache.org/docs/3.5.10/structured-streaming-kafka-integration.html
- Structured Streaming programming guide: https://spark.apache.org/docs/3.5.10/structured-streaming-programming-guide.html
- Apache Kafka documentation: https://kafka.apache.org/documentation/
- Course project specification, Fall 2026, sections 3–4 and 8–10 (provided by the instructor).
