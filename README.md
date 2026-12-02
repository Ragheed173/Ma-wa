# Ma’wa — Historical Displacement Analytics

Big Data Engineering (10672333), An-Najah National University — Fall 2026  
Instructor: Dr. Hamed Abdelhaq  
Team: Ragheed Kamal, Ibrahim Aqqal, Fathi Abdat, Nada Nour

## Objective

Build a traceable historical data pipeline for studying demolition-related displacement in the West Bank, with a case study of Jenin, Tulkarm and Nur Shams camps. Historical records are replayed at a controlled rate; this is not a live reporting or early-warning service. Source record identifiers are not cross-source incident identities.

## Project status

- Part 1: data acquisition, cleaning and frozen-baseline validation implemented.
- Part 2: Kafka ingestion, Spark batch and stateful streaming, Parquet outputs, monthly analytics and local validation implemented.
- Part 3: probabilistic algorithms, exact-versus-approximate evaluation and MongoDB integration pending.
- Part 4: backend and dashboard pending.

The current Parquet and console sinks are development sinks, not the final MongoDB integration required by the course.

## Architecture

```mermaid
flowchart LR
  A[Historical sources] --> B[Python cleaning / JSONL]
  B --> C[Kafka producer]
  C --> D[Kafka topics]
  D --> E[Spark SQL batch]
  D --> F[Stateful Structured Streaming]
  F --> G[Parquet window updates]
  G --> H[Monthly Spark SQL analytics]
  H -. pending .-> I[MongoDB]
  B -. pending .-> J[Probabilistic algorithms]
  J -. pending .-> I
  I -. pending .-> K[Backend and dashboard]
```

## Requirements

- Python 3.14 (the tested local environment used 3.14.6), pip and Bash.
- Docker Engine with Compose v2 (or Docker Desktop); sufficient memory for Kafka and Spark. The tested worker was configured with two cores and 2 GiB worker memory.
- Network access for container images, Python dependencies and the Spark Kafka connector on first use.
- Source data obtained with appropriate usage permissions (see `docs/sources.md`).

Tested components: Kafka 3.9.1, Spark 3.5.10, Scala 2.12.18, Java 17 (in Spark containers), kafka-python 3.0.13. The demonstrated environment was Windows Git Bash. Linux/macOS commands are provided as intended equivalents, but have not been independently tested. Image platform availability and bind-mount permissions may require adjustment on other machines.

## 1. Prepare the data

Place the files in `data/raw/` using these exact names. Check usage/redistribution permissions before sharing data. See `docs/sources.md`.

- `demolition-data.xlsx`
- `protection-data.xlsx`
- `idmc-events.csv`
- `ocha_reports/ocha_NUMBER.html` (optional cached official pages; collector fetches missing pages)

Run from the repository root:

```bash
python -m venv .venv
# Windows Git Bash:
source .venv/Scripts/activate
# macOS/Linux: use source .venv/bin/activate instead
python -m pip install -r requirements.txt
python preprocessing/clean_demolitions.py
python preprocessing/clean_protection.py
python preprocessing/clean_idmc.py
python preprocessing/collect_ocha_reports.py
python preprocessing/validate_data.py
```

Use `python3` to create the environment if `python` is unavailable on macOS/Linux. The report collector reuses cached HTML by default; `--refresh` downloads again. The validator checks the frozen 4,469-row baseline. Upstream changes require a reviewed new baseline, not silently changing expected counts.

| Cleaned file stem (CSV and JSONL) | Rows | Purpose |
|---|---:|---|
| `demolitions_clean` | 1117 | Recorded demolition and displacement measures |
| `protection_clean` | 2781 | West Bank and East Jerusalem protection context |
| `idmc_clean` | 442 | Separate displacement estimates and source roles |
| `ocha_reports_clean` | 129 | Unlabelled text candidates from nine reports |

Raw and cleaned data are excluded from Git. A permitted sample or reproducible download script for the remaining manually acquired inputs must still be provided before final submission; source links alone do not fulfill that requirement.

## 2. Start Kafka and Spark

```bash
mkdir -p runtime
docker compose config -q
docker compose up -d
docker compose ps
```

Wait for Kafka to report `healthy` and confirm that a worker is registered at http://localhost:18080. The host producer connects to `127.0.0.1:9092`; container applications use `kafka:29092`.

```bash
bash kafka/create_topics.sh
```

The four main topics each have three partitions and replication factor one. This single-broker setup is not fault tolerant.

## 3. Replay historical data once

```bash
python kafka/producer.py --days-per-second 100
```

On a fresh broker, the expected acknowledged count is 4,469. The replay guard rejects topics with nonzero end offsets, so a second run is intentionally blocked. The guard is not a distributed lock or a recovery mechanism for a partial ingestion. Use one producer at a time. Do not delete Kafka history or checkpoints to bypass the guard.

## 4. Run Spark jobs

Copy the scripts into the Spark master container (repeat after editing a script or recreating the container):

```bash
for script in spark/*.scala; do
  docker compose cp "$script" "spark-master:/tmp/$(basename "$script")"
done
```

Start the Scala shell. The `MSYS_NO_PATHCONV` environment variable prevents path conversion on Windows Git Bash; it is harmless in the intended POSIX shell equivalents.

```bash
MSYS_NO_PATHCONV=1 docker compose exec spark-master \
  /opt/spark/bin/spark-shell \
  --master spark://spark-master:7077 \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.10 \
  --driver-memory 1g --executor-memory 1g \
  --executor-cores 2 --total-executor-cores 2 \
  --conf spark.driver.host=spark-master \
  --conf spark.driver.bindAddress=0.0.0.0 \
  --conf spark.sql.shuffle.partitions=4 \
  --conf spark.jars.ivy=/tmp/maawa-ivy
```

In the Scala shell, execute these in order:

```scala
:load /tmp/test_kafka_connection.scala
:load /tmp/batch_processing.scala
:load /tmp/streaming_processing.scala
:load /tmp/streaming_protection.scala
:load /tmp/monthly_analytics.scala
:load /tmp/validate_outputs.scala
:load /tmp/test_watermark.scala
```

The streaming jobs use `AvailableNow` and stop after processing available data. They share the host `runtime/` mount with the worker. Checkpoints and corresponding output directories belong together. Keep the stateful query configuration (including shuffle partition count) compatible across restarts. Do not treat a replay against existing checkpoints as a fresh test.

Expected frozen-baseline results: 4,469 Kafka messages; 863 daily demolition windows; 740 daily protection windows; 230 monthly demolition rows; 116 monthly protection rows; 90 monthly regional context rows. Monthly output validation reports zero duplicate keys.

## 5. Reusable live demo

Use a fresh run ID for each demonstration; the following is an example ID.

In a host terminal:

```bash
bash kafka/create_demo_topic.sh presentation01
```

In the Scala shell (after copying the current script as above):

```scala
spark.conf.set("maawa.demo.runId", "presentation01")
:load /tmp/streaming_demo.scala
demoQuery.isActive
```

In a second host terminal, activate the virtual environment and run:

```bash
python kafka/demo_producer.py --run-id presentation01
```

After the producer finishes, immediately check in the Scala shell:

```scala
demoQuery.processAllAvailable()
demoQuery.recentProgress.map(_.numInputRows).sum
demoQuery.recentProgress.flatMap(_.stateOperators).map(_.numRowsDroppedByWatermark).sum
demoQuery.stop()
```

Expected for this short test: 60 input rows and zero watermark drops. `recentProgress` is a bounded history, not a durable lifetime counter. Reusing the same run ID for the producer is intentionally blocked. Create a new run ID for another full demo. The demo has a separate topic and checkpoint and uses a console sink, not MongoDB.

## 6. Performance benchmark

Run `:load /tmp/performance_benchmark.scala` in a shell configured for two cores, then exit with `:quit` and repeat in a fresh shell with both `--executor-cores 1` and `--total-executor-cores 1`. Each configuration is warmed up and measured three times. Results are written to `runtime/benchmark/cores_1/` and `cores_2/`. See `docs/performance_benchmark.md` for the observed results and limits.

## 7. Documentation and output contract

- [Sources](docs/sources.md), [data dictionary](docs/data_dictionary.md), [data quality report](docs/data_quality_report.md), [baseline validation](docs/data_validation.json).
- [Processing pipeline](docs/processing_pipeline.md).
- [Streaming validation](docs/streaming_validation.md).
- [Performance benchmark](docs/performance_benchmark.md).
- [Handoff contract](docs/handoff_contract.md).

Keep source and record ID; report paragraphs use publication dates, not event dates. Match candidates using text and independently checked time/location evidence. Never add IDMC estimates to demolition totals or treat protection indicators as displaced-person or building counts. No confirmed cross-source linkage labels have been established.

## Shutdown

Stop active streaming queries, exit the Scala shell with `:quit`, and run `docker compose stop`. This preserves Kafka data and host runtime files. Avoid `docker compose down -v` unless deliberately discarding the entire local Kafka history with a separately coordinated reset of dependent outputs/checkpoints.

## Contributions and AI assistance

The final contribution statement must document actual work and review responsibilities. AI assistance was used in implementation guidance, code drafting, debugging and documentation drafting; disclose its use in the final report. Team members should independently review and be able to explain the submitted code.

## Part 3 — Probabilistic Algorithms & MongoDB

- [Part 3 Overview](README_PART3.md)
- [Probabilistic Algorithms](docs/probabilistic_algorithms.md)
- [MongoDB Storage](docs/mongodb_storage.md)
- [Part 3 Runbook](docs/part3_runbook.md)
- [Backend Handoff](docs/backend_handoff.md)