# Ma’wa (مأوى) — Historical Displacement Analytics

**Big Data Engineering (10672333) · An-Najah National University · Fall 2026/27**  
Instructor: Dr. Hamed Abdelhaq

[Live dashboard](https://maawa-research-atlas.onrender.com/) · [API health](https://maawa-research-atlas.onrender.com/api/health) · [API contract](backend/API.md) · [Source provenance](docs/sources.md)

## Overview

Ma’wa is a bilingual historical research platform for studying demolition-related displacement in the West Bank, with a focus on Jenin, Tulkarm and Nur Shams camps. It integrates heterogeneous historical sources, replays them through Apache Kafka, processes them with Apache Spark, evaluates probabilistic algorithms against exact baselines, and exposes analytical results through MongoDB, an Express REST API and a React dashboard.

The hosted application serves a frozen historical snapshot. Kafka and Spark run locally; the public dashboard is **not a live incident reporting, prediction or early-warning service**. Candidate text matches are not verified cross-source incident links.

## V2 extension — integrated and locally validated

**12 December 2026:** V2 application code is integrated into main (PRs #12–14). The hosted dashboard continues to serve V1 only; V2 is a private local research extension. See the [V2 integration, operation and validation guide](docs/part5_release_validation.md) for the complete local runbook, numerical results, test commands and release limitations.

| Measure | V1 | V2 extension |
|---|---:|---:|
| Mixed source inputs | 4,469 | 3,095 additional (7,564 combined) |
| MongoDB collections | 16 | 15 additional (31 combined) |
| Analytical MongoDB documents | 6,579 | 18,187 additional (24,766 combined) |
| Local dashboard sections | 12 | 17 combined |
| GET API routes including health | 12 | 9 additional |

The extension integrates 3,028 additional thematic publisher IDs, three aggregate satellite damage assessments and 64 candidate report blocks. These heterogeneous records are not unique incidents or persons. The thematic Kafka replay acknowledged all 3,028 records; Spark processed 13 nonempty micro-batches with zero watermark drops, reconciled daily/monthly outputs with batch and processed zero new input on checkpoint restart. The separate local database and three probabilistic algorithms were evaluated against reviewed snapshots. The thematic refresh job stages and compares candidates without automatic publication.

**Final integrated acceptance:** 27 Python unit tests, six backend unit tests, six frontend unit tests and 23 Playwright tests passed (62/62 total); V2 HTTP smoke tests, frontend typecheck/build and MongoDB counts passed. Public V1 returned HTTP 200 and a connected database health response. Processing results were retained from previous verified local runs; no new complete fresh-clone replay was performed after integration. Source rights and manual OCHA scope review remain unresolved.

The V2 API binds only to loopback port 3001; the Vite development proxy combines it with V1 port 3000. Production builds remain V1-only. No daily discovery scheduler, AI ingestion agent or live incident map has been implemented.

## Team

| Member | Role / workstream |
|---|---|
| Ragheed Kamal | Team leader; Kafka and Spark processing |
| Ibrahim Aqqal | Data acquisition, cleaning and validation |
| Fathi Abdat | Probabilistic algorithms and MongoDB |
| Nada Nour | Backend API and dashboard |

The workstreams describe initial V1 role assignments. For V2, PR #12 (Fathi) integrated thematic refresh and passed five contributor-side unit tests; PR #13 (Nada) integrated algorithms/storage and passed contributor-side syntax and diff checks; PR #14 (Ragheed) integrated the API/atlas, followed by final PC integration tests. These are integration and review roles, not proof of original code authorship. Document actual individual contributions and AI assistance in the course report.

## Project status

| Stage | Implementation |
|---|---|
| Part 1 — Data engineering | Implemented; frozen baseline validated |
| Part 2 — Kafka and Spark | Implemented; batch, streaming and local benchmarks validated |
| Part 3 — Probabilistic algorithms and MongoDB | Implemented; exact baselines, tuning, persistence and acceptance checks completed |
| Part 4 — REST API and dashboard | Implemented; bilingual dashboard, geographic explorer and automated tests |
| Cloud deployment | V1 on Render + MongoDB Atlas; public HTTPS regression tests passed on 2026-12-08 |
| Part 5 — V2 extension | Integrated and locally validated on 2026-12-12; private data only |

## Architecture

```mermaid
flowchart TD
  subgraph Local[Local data engineering and processing]
    A[Historical source files and reports] --> B[Python preprocessing and validation]
    B --> C[Kafka producer / historical replay]
    C --> D[Four Kafka topics]
    D --> E[Spark SQL batch]
    D --> F[Structured Streaming]
    F --> G[Parquet daily window updates]
    G --> H[Monthly Spark SQL analytics]
    B --> J[MinHash LSH / CMS / HLL]
    E --> Q[Source-specific batch validation]
    F --> I[(Local MongoDB)]
    H --> I
    J --> I
  end
  subgraph Cloud[Hosted historical research platform]
    M[(MongoDB Atlas)] --> K[Express read-only REST API]
    K --> L[React bilingual dashboard]
  end
  I -->|Verified historical snapshot export / restore| M
```

The regional join provides contextual comparisons by month and governorate, not incident identity. Daily streaming outputs use independent checkpoints; the monthly and algorithm snapshots do not automatically refresh when new daily records arrive.

## Technology stack

| Layer | Technologies |
|---|---|
| Data preparation | Python 3.14, CSV, JSONL |
| Ingestion | Apache Kafka 3.9.1, KRaft, kafka-python 3.0.13 |
| Processing | Apache Spark 3.5.10, Scala 2.12.18, Java 17, Spark SQL, Structured Streaming |
| Probabilistic methods | Spark ML MinHash LSH, Count-Min Sketch, Spark SQL DataSketches HLL |
| Storage | Parquet, MongoDB 8.0, MongoDB Spark Connector 10.7.0 |
| Backend | Node.js 24, TypeScript, Express, MongoDB native driver, Zod, Helmet, CORS |
| Frontend | React, Vite, TypeScript, TanStack Query, SVG charts and geographic maps |
| Infrastructure | Docker Compose locally; Render and MongoDB Atlas for the hosted snapshot |
| Testing | TypeScript checks, HTTP regression tests, Playwright Chromium tests |

## Historical data and provenance

| Cleaned dataset | Rows | Source and analytical purpose |
|---|---:|---|
| `demolitions_clean` | 1,117 | OCHA demolition measures via Save Al Makhrour |
| `protection_clean` | 2,781 | Insecurity Insight Protection in Danger; regional and camp context |
| `idmc_clean` | 442 | IDMC displacement estimates and source roles; separate contextual evidence |
| `ocha_reports_clean` | 129 | Candidate text paragraphs from nine OCHA Humanitarian Situation Updates |
| **Total** | **4,469** | Mixed source-record grains, not unique incidents |

See [sources](docs/sources.md), [data dictionary](docs/data_dictionary.md), [data quality report](docs/data_quality_report.md) and [frozen validation results](docs/data_validation.json). Geographic boundaries are documented in [geographic intelligence](docs/geographic_intelligence.md).

Raw and cleaned source files are excluded from Git. Obtain the permitted frozen inputs before reproduction. Source redistribution and public-display rights must be checked independently; the repository does not establish permission to redistribute third-party data. A permitted input sample or reproducible acquisition workflow for the manually acquired inputs remains a submission requirement to verify.

## Key historical findings

| Measure | Frozen result |
|---|---:|
| Demolition source records | 1,117 |
| Recorded structures affected | 3,588 |
| Recorded displaced count | 6,384 |
| Target-camp protection records | 1,064 |
| Jenin Camp protection records | 400 |
| Nur Shams Camp protection records | 340 |
| Tulkarm Camp protection records | 324 |
| Destruction-report indicators | 4 |
| Damage-report indicators | 403 |

These are source-specific historical measures. Protection indicators are not counts of buildings or displaced persons. IDMC estimates are not added to demolition displacement totals. Missing coverage is not zero; daily and monthly aggregates must not be summed together. Source record IDs do not identify the same incident across datasets.

## Kafka and Spark

| Topic | Acknowledged records |
|---|---:|
| `maawa.demolitions` | 1,117 |
| `maawa.protection` | 2,781 |
| `maawa.displacement` | 442 |
| `maawa.reports` | 129 |

Historical replay covered 2020-12-31 through 2026-10-26 across the four sources. The original full run acknowledged 4,469 messages in 21.26 seconds (210.20 messages/s at 100 historical days/s). This is paced replay throughput, not peak Kafka capacity. Each main topic has three partitions and replication factor one.

Structured Streaming uses UTC event time, one-day windows, a 30-day watermark, update mode, `foreachBatch` and persistent checkpoints. `AvailableNow` processes the existing Kafka backlog; a separate isolated demonstration uses ongoing micro-batches. Parquet updates are selected by latest batch per business key, rather than summed across batch versions. The MongoDB sink uses replacement/upsert semantics. Historical and isolated restart/late-event tests were validated locally.

| Analytical output | Rows |
|---|---:|
| Daily demolition windows | 863 |
| Daily target-camp protection windows | 740 |
| Monthly demolition rows | 230 |
| Monthly protection rows | 116 |
| Monthly regional context rows | 90 |

The best measured local batch configuration was two executor cores and eight shuffle partitions: median 1.229 s, 908.86 records/s over 1,117 demolition records. This is a small single-host benchmark, not a multi-node scalability or streaming-optimality claim.

Further reading: [processing pipeline](docs/processing_pipeline.md), [streaming validation](docs/streaming_validation.md), [performance benchmark](docs/performance_benchmark.md).

## Probabilistic algorithms

All three methods were evaluated against exact calculations. Inputs are 1,113 nonempty demolition descriptions and 129 report paragraphs; tokenization uses lowercase Unicode words and within-document deduplication.

| Algorithm | Selected parameters | Historical evaluation |
|---|---|---|
| MinHash LSH | 16 hash tables, seed 42, Jaccard ≥ 0.30 | 143,577 possible pairs; 13 exact-threshold matches, all 13 retrieved; precision/recall/F1 = 1 relative to the exact threshold |
| Count-Min Sketch | ε = 0.0015, confidence 0.99, seed 42, width 1,334, depth 7 | 112,665 entries, 4,496 distinct tokens; MAE 3.166; max error 56; domain-term MRE 1.73%; serialized 74,780 B |
| HyperLogLog | lgK = 14 | Combined distinct-token estimate 4,981 vs exact 4,981; demolition estimate 4,512 vs 4,496; report estimate 1,930 vs 1,926 |

MinHash reduced collision candidates by 18% at the selected historical configuration. All 13 returned candidates remain unverified; exact-threshold agreement is not real-world linkage accuracy. CMS overestimation is substantial for some rare terms (all-term mean relative error 156.28%). HLL counts unique tokens, not people or incidents; zero observed combined error does not imply exactness in general. Its 16,424-byte combined sketch is 3.24 times smaller than the modeled exact payload (53,168 bytes). These memory comparisons are serialized/sketch payload estimates, not total heap measurements. Synthetic comparisons include cases where MinHash was slower than exact matching.

See [algorithm methodology, tuning, exact baselines and scalability](docs/probabilistic_algorithms.md).

## MongoDB and REST API

The verified historical snapshot contains **16 collections and 6,579 documents**. Documents represent mixed analytical grains, not additional source events. Collections use business-key validation and unique indexes; selected query paths have secondary indexes. Spark uses a read/write account and the API uses a dedicated read-only account. The Atlas restore transferred all 6,579 documents with zero failures and restored indexes.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | API and database readiness |
| `GET /api/overview` | Historical source-specific summary |
| `GET /api/governorates` | Governorate comparisons |
| `GET /api/camps` | Target-camp comparisons |
| `GET /api/demolitions/monthly` | Monthly demolition analytics |
| `GET /api/demolitions/daily` | Daily demolition analytics |
| `GET /api/protection/monthly` | Monthly protection analytics |
| `GET /api/protection/daily` | Daily protection analytics |
| `GET /api/context` | Regional source coverage |
| `GET /api/algorithms/minhash` | Text candidates and evaluation |
| `GET /api/algorithms/cms` | Domain token frequencies and evaluation |
| `GET /api/algorithms/hll` | Distinct-token estimates and evaluation |

Filters are validated, pagination is bounded, and missing source values remain null. See [API contract](backend/API.md), [MongoDB schema and acceptance](docs/mongodb_storage.md), and [backend handoff](docs/backend_handoff.md).

## Dashboard

The hosted dashboard supports English and Arabic with native RTL layout, responsive design, light/dark theme and persistent navigation preferences. Views include historical overview, governorate and camp comparisons, daily/monthly timelines, source-coverage matrix with CSV export, interactive geographic explorer, algorithm evaluation, methodology, pipeline architecture and source catalog.

The geographic explorer presents governorate-level filtered measures using documented boundary geometry. It does not imply verified incident-level locations. Most demolition GPS coordinates are missing in the frozen source.

## Reproduce locally

The commands below were used in Windows Git Bash. The complete fresh-clone pipeline on another machine remains to be verified. Linux/macOS equivalents may require path or container-platform adjustments. Do not delete existing volumes or checkpoints to repeat verification.

### 1. Prepare the frozen source data

Install Python 3.14, Node.js 24+, npm, Docker with Compose, and Git. Clone the repository, then place permitted inputs in `data/raw/`:

- `demolition-data.xlsx`
- `protection-data.xlsx`
- `idmc-events.csv`
- `ocha_reports/ocha_NUMBER.html` (optional cached official pages; missing pages are fetched)

```bash
python -m venv .venv
source .venv/Scripts/activate  # Windows Git Bash
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python preprocessing/clean_demolitions.py
python preprocessing/clean_protection.py
python preprocessing/clean_idmc.py
python preprocessing/collect_ocha_reports.py
python preprocessing/validate_data.py
```

Expect 4,469 records. The report collector reuses cached pages by default. Refreshed upstream inputs can differ from the baseline; review new baselines explicitly.

### Automated data acquisition

Download and structurally validate the source files:

```bash
python scripts/download_data.py
```

Validate existing local inputs without downloading replacements:

```bash
python scripts/download_data.py --verify-only
```

See the [Data Acquisition Guide](docs/data_acquisition.md).

**Reproducibility verification — December 11, 2026:**

- 11 of 12 source files downloaded successfully.
- The IDMC download failed; the preserved historical CSV was supplied manually.
- All 12 source files passed structural validation.
- SHA-256 acquisition manifests were generated.
- All four preprocessing jobs passed in an isolated directory.
- Frozen-baseline validation reproduced 4,469 records with the expected counts and validation metrics.

This verifies preprocessing reproducibility with the available inputs, not byte-for-byte identity or a complete fresh-clone pipeline execution. Source availability and redistribution permissions remain subject to provider terms.

### 2. Start infrastructure and replay

Create root `.env` from `.env.example` with secure local passwords before starting a fresh MongoDB volume. On an existing initialized volume, retain its original credentials.

```bash
mkdir -p runtime
docker compose config -q
docker compose up -d
docker compose ps
bash kafka/create_topics.sh
python kafka/producer.py --days-per-second 100
```

Wait for Kafka to be healthy and the Spark worker to register at `http://localhost:18080` before processing. Replay only against empty main topics: the producer's nonzero-offset guard intentionally blocks a second run. The guard is not a distributed lock or partial-ingestion recovery mechanism.

### 3. Spark processing and MongoDB initialization

Follow the [Part 3 runbook](docs/part3_runbook.md) for database initialization, read-only and read/write users, Spark connector dependencies, and secure credential handling. For a fresh run, use the Kafka connector and two cores/eight shuffle partitions consistently.

```bash
for script in spark/*.scala; do
  docker compose cp "$script" "spark-master:/tmp/$(basename "$script")"
done
MSYS_NO_PATHCONV=1 docker compose exec spark-master \
  /opt/spark/bin/spark-shell \
  --master spark://spark-master:7077 \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.10 \
  --driver-memory 1g --executor-memory 1g \
  --executor-cores 2 --total-executor-cores 2 \
  --conf spark.driver.host=spark-master \
  --conf spark.driver.bindAddress=0.0.0.0 \
  --conf spark.sql.shuffle.partitions=8 \
  --conf spark.jars.ivy=/tmp/maawa-ivy
```

Run each in the Scala shell and check its output before continuing:

```scala
:load /tmp/test_kafka_connection.scala
:load /tmp/batch_processing.scala
:load /tmp/streaming_processing.scala
:load /tmp/streaming_protection.scala
:load /tmp/monthly_analytics.scala
:load /tmp/validate_outputs.scala
:load /tmp/test_watermark.scala
:quit
```

Use the separate [Part 3 runbook](docs/part3_runbook.md) to execute all algorithm, parameter-tuning, evaluation, MongoDB snapshot and streaming-sink scripts with the MongoDB connector and appropriate credentials. The expected populated database has 16 collections and 6,579 documents. Do not reload snapshots concurrently with active writers.

### 4. Run the local application

With the verified local snapshot and root `.env` configured, open two terminals at the repository root.

**Terminal 1 — backend:**

```bash
unset MONGO_URI
cd backend
npm ci
npm run check:db
npm run dev
```

**Terminal 2 — frontend:**

```bash
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. The Vite development proxy forwards `/api` to `127.0.0.1:3000`. See [Part 4 runbook](docs/part4_runbook.md) for local preview and troubleshooting.

### 5. Reusable streaming demonstration

Use a new run ID for each demonstration. This isolated demo uses its own topic and checkpoint, and a console sink.

```bash
bash kafka/create_demo_topic.sh presentation01
```

In the Spark shell (with current scripts copied):

```scala
spark.conf.set("maawa.demo.runId", "presentation01")
:load /tmp/streaming_demo.scala
demoQuery.isActive
```

In another host terminal with the Python environment active:

```bash
python kafka/demo_producer.py --run-id presentation01
```

Then in the Scala shell:

```scala
demoQuery.processAllAvailable()
demoQuery.recentProgress.map(_.numInputRows).sum
demoQuery.recentProgress.flatMap(_.stateOperators).map(_.numRowsDroppedByWatermark).sum
demoQuery.stop()
```

Expected short-demo result: 60 input rows and zero watermark drops. Recent progress is a bounded history, not a durable lifetime counter. Do not reuse a run ID for another full replay.

## Cloud deployment

The committed [Render Blueprint](render.yaml) builds both npm packages from their lockfiles and starts the Express process. The API and compiled frontend share one HTTPS origin. Render runs in Frankfurt on the free plan, with Node.js 24 and `/api/health` as the health-check path.

Set `MONGO_URI` securely in the hosting dashboard using the read-only Atlas database user. The backend supports standard `mongodb://` and SRV `mongodb+srv://` URIs. Use TLS and Atlas authentication settings; percent-encode credentials. A standard URI using the Atlas-provided replica-set hosts was used to work around a Windows Node.js SRV DNS failure during local testing. Do not commit the real URI or passwords. Allow only the actual Render outbound CIDRs in Atlas, verify read-only access, and revoke temporary import privileges when no longer needed.

See [cloud deployment runbook](docs/cloud_deployment.md). The initial deployment failed with `MongoServerSelectionError` before network access was configured. The subsequent deployment connected to Atlas and became live on 2026-12-08. Free-tier cold starts and quotas can delay availability. Confirm source-publication permissions before distributing the dashboard.

## Verification and acceptance

Observed execution results on 2026-12-08:

| Verification | Result |
|---|---|
| Backend TypeScript and build | Passed |
| Frontend TypeScript and build | Passed |
| Atlas migration | 6,579 restored, 0 failed |
| Local unified app connected to Atlas | 19/19 API groups, 17/17 Playwright tests |
| Hosted API health | `status: ok`, `database: connected` |
| Hosted API regression | 19/19 groups passed |
| Hosted Playwright Chromium regression | 17/17 tests passed (39.2 s) |

These are observed team-run tests, not a continuous CI guarantee. The tests exercise expected historical totals, filters, pagination, null handling, algorithms, API errors, mobile layout, geography, bilingual content and preferences. They do not establish general correctness on arbitrary datasets, exhaustive security or load-test coverage.

Run the hosted regression suite from Git Bash (install npm dependencies and Chromium first if needed):

```bash
curl -f https://maawa-research-atlas.onrender.com/api/health
cd backend
API_BASE_URL=https://maawa-research-atlas.onrender.com node tests/analytics-smoke.mjs
cd ../frontend
npx playwright install chromium
DASHBOARD_URL=https://maawa-research-atlas.onrender.com npx playwright test tests/dashboard.spec.ts
```

For local testing use the corresponding local API and frontend URLs. Keep URLs free of unrelated tracking query parameters; API validation rejects unexpected parameters.

## Limitations and responsible use

- Source coverage, dates, geography and measures differ. Historical records are not a census of all displaced people; report publication dates are not incident dates.
- Text similarity does not establish causation or verified cross-source incident identity. No human-labeled linkage gold standard is available.
- Protection and IDMC measures must remain separate from demolition displacement counts. Missing data must not be interpreted as zero.
- A single local Kafka broker and Spark worker do not provide high availability or demonstrated multi-node scalability. No general end-to-end exactly-once guarantee is claimed.
- The online dashboard is a static historical analytical snapshot, not an automated live pipeline. The local streaming sink has been tested on historical and isolated live/late events; monthly and algorithm outputs are not automatically refreshed.
- Upstream redistribution/publication terms and an independently reproducible frozen input distribution remain to be confirmed. The complete fresh-clone pipeline on another machine is not yet established.

## Repository documentation

| Topic | Documentation |
|---|---|
| Data and provenance | [Sources](docs/sources.md), [dictionary](docs/data_dictionary.md), [quality](docs/data_quality_report.md), [validation](docs/data_validation.json) |
| Kafka and Spark | [Pipeline](docs/processing_pipeline.md), [streaming](docs/streaming_validation.md), [benchmark](docs/performance_benchmark.md) |
| Algorithms and storage | [Part 3](README_PART3.md), [algorithms](docs/probabilistic_algorithms.md), [MongoDB](docs/mongodb_storage.md), [runbook](docs/part3_runbook.md) |
| Application | [Part 4](README_PART4.md), [API](backend/API.md), [local runbook](docs/part4_runbook.md), [advanced analytics](frontend/ADVANCED_ANALYTICS.md) |
| Geographic and cloud | [Geographic intelligence](docs/geographic_intelligence.md), [cloud deployment](docs/cloud_deployment.md) |
| V2 private extension | [Release validation and runbook](docs/part5_release_validation.md), [API](docs/part5_api.md), [atlas](docs/part5_atlas.md), [refresh](docs/part5_refresh.md) |

Some part-specific documents preserve earlier stage acceptance results and pending items as historical records. This root README and the [V2 validation guide](docs/part5_release_validation.md) summarize integrated status as of 2026-12-12.

## Shutdown and security

Stop active queries and application servers, exit the Scala shell with `:quit`, then run `docker compose stop`. Preserve Kafka and MongoDB volumes, checkpoints and runtime outputs. Do not use `docker compose down -v` to troubleshoot. Keep real credentials, raw data, archives and runtime outputs out of Git.

## Academic integrity and acknowledgments

Developed for the Big Data Engineering course at An-Najah National University. Source ownership and attribution remain with the respective data providers. AI assistance was used for implementation guidance, code drafting, debugging and documentation; the final course report should disclose the tools used and actual contributions. Team members are responsible for reviewing and understanding the submitted implementation and its limitations.
