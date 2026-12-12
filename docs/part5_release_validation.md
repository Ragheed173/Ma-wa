# Ma’wa V2 — Integration, local operation and release validation

Status: integrated on 12 December 2026. Application source baseline: `4f4f347a7881f9619a6bf476462234edfe46446d` (PR #14, including PRs #12 and #13). This is a private research extension to the publicly hosted V1 historical snapshot, not a public V2 data release.

## Extension architecture and source grain

```mermaid
flowchart TD
  S[Reviewed thematic inputs] --> P[Python staging and baseline comparison]
  U[Reviewed UNOSAT assessment transcription] --> B[Isolated Spark SQL batch]
  O[OCHA candidate extraction] --> B
  P --> B
  P --> K[Isolated thematic Kafka replay]
  K --> T[Structured Streaming and independent checkpoint]
  T --> Q[Daily and monthly reconciliation with batch]
  B --> M[(Local maawa_v2)]
  B --> A[MinHash CMS HLL evaluation]
  A --> M
  M --> V[Loopback V2 API port 3001]
  L[(Local maawa V1)] --> E[V1 API port 3000]
  V --> F[Vite development atlas]
  E --> F
  P --> R[Private refresh candidate and change report]
```

Thematic normalization produced 3,300 distinct publisher IDs in the scoped data, including 272 IDs already in the 2,781-record protection baseline. The additional 3,028 IDs are not independently verified unique incidents. The other inputs are three aggregate camp imagery assessments and 64 candidate text blocks from five OCHA publications. These are distinct analytical grains, not additive incident or person counts. The baseline has 4,469 mixed source records; the extension adds 3,095 mixed input records, producing a bookkeeping total of 7,564 (+69.25%). No raw inputs, candidate text, individual IDs, binary sketches or source files are distributed here. Source terms and manual geographic review remain open.

## Observed processing results (private historical runs, December 10–11)

| Component | Observed result |
|---|---|
| Batch | Six outputs: 3,028 additional thematic rows, 132 monthly regional rows, 234 monthly theme rows, 3 assessment rows, 64 narrative candidates, 5 publication summaries |
| Kafka | 3,028 acknowledged messages, offsets 0–3,027, isolated one-partition historical replay |
| Streaming | 13 nonempty micro-batches, zero watermark drops, 1,131 daily and 132 monthly rows |
| Reconciliation | Daily and monthly batch comparison passed; same-checkpoint restart processed zero input |
| MongoDB batch | Six collections, 3,466 documents; source-column readback and repeat-load validation passed |
| MongoDB PDS | Nine collections, 14,721 documents; readback, repeat-load and sketch verification passed |
| Refresh | Five unit tests; private candidate validated, no normalized changes in the compared 3,300 IDs; no publication |

See [staging](part5_staging.md), [UNOSAT](part5_unosat.md), [OCHA](part5_ocha.md), [batch](part5_batch.md), [streaming](part5_streaming.md), [algorithms](part5_algorithms.md), [MongoDB](part5_mongodb.md), [PDS storage](part5_pds_storage.md) and [refresh](part5_refresh.md). These documents retain historical authoring-stage limitations. Observations above are the later team-run results, not CI assertions.

## Probabilistic evaluation

| Metric | V1 | V2 |
|---|---:|---:|
| MinHash possible pairs | 143,577 | 214,809 |
| Exact threshold matches / retrieved | 13 / 13 | 13 / 13 |
| Precision / recall / F1 against exact Jaccard | 1 / 1 / 1 | 1 / 1 / 1 |
| Exact comparison time (s, single run) | 3.754 | 5.433 |
| LSH join time (s, single run) | 2.119 | 2.030 |
| Combined CMS document-token entries | 121,972 | 126,514 |
| Combined CMS domain-term mean relative error | 1.80% | 1.89% |
| CMS serialized bytes | 74,780 | 74,780 |
| Combined HLL exact / estimated cardinality | 4,981 / 4,981 | 5,173 / 5,167 |
| Combined HLL relative error | 0% | 0.116% |
| HLL serialized bytes | 16,424 | 16,424 |

MinHash uses 16 hash tables, seed 42 and Jaccard threshold 0.30. Exact-threshold agreement is not verified incident linkage. CMS uses epsilon 0.0015, confidence 0.99 and seed 42; rare-token relative error can be high (V2 combined all-term mean relative error approximately 217.45%). HLL uses lgK 14; the V2 modeled exact token payload is 55,282 bytes versus 16,424 serialized sketch bytes (70.3% reduction). These are modeled payload and sketch measurements, not JVM heap usage. The comparison timings are single observations; LSH join excludes preparation and fit, and HLL was slower than exact counting in the expanded single run. No general speedup claim.

## Run the integrated application locally (existing verified snapshots)

Prerequisites: Git, Python 3.14, Node 24, Docker Compose, a permitted copy of the frozen inputs and reviewed snapshots, root private `.env`, populated `maawa` and `maawa_v2` databases, and their dedicated read-only users. The full fresh-clone processing pipeline on another machine has not been verified. Do not rerun initializers on an already populated V2 database or delete volumes/checkpoints.

```bash
docker compose up -d
docker compose ps
```

Terminal 1 (V1, Git Bash):
```bash
cd backend
npm ci
unset MONGO_URI PORT
export MONGO_HOST=127.0.0.1 MONGO_PORT=27017 API_PORT=3000 API_HOST=127.0.0.1 SERVE_FRONTEND=false
npm run dev
```
Use a local root .env with the V1 read-only username/password and no cloud MONGO_URI or conflicting PORT entries.

Terminal 2 (V2, from repository root):
```bash
cd backend
read -r -s -p "V2 Backend password: " V2_PASS
printf '\n'
export MAAWA_V2_URI=$(V2_PASS="$V2_PASS" node -e 'process.stdout.write("mongodb://maawa_v2_backend:"+encodeURIComponent(process.env.V2_PASS)+"@127.0.0.1:27017/maawa_v2?authSource=maawa_v2")')
unset V2_PASS
node part5/server.mjs
```

Terminal 3 (from repository root):
```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173/#overview or http://127.0.0.1:5173/#v2-overview. The local development atlas has 17 sections (12 original plus five extension views). The V2 API provides nine GET routes including health: see [API](part5_api.md) and [atlas](part5_atlas.md). Production and preview remain V1-only by design. No V2 cloud data or credential changes are authorized by this documentation.

## Final integrated acceptance (December 12, 2026)

Source tree matched the merged main tree; the only working-copy differences observed in the two preprocessing files disappeared when ignoring line-ending whitespace. This verification was performed using a separate worktree on the original PC, not a new full pipeline run.

| Check | Observed result |
|---|---|
| Python Part 5 unittest discovery | 27 passed, 0 failed (0.838 s) |
| V2 backend query unit tests | 6 passed, 0 failed |
| V2 frontend model unit tests | 6 passed, 0 failed |
| MongoDB initializer and V2 backend JS syntax | Passed |
| Frontend TypeScript and Vite build | Passed; 82 modules |
| npm ci audit output, backend and frontend | 0 reported vulnerabilities at time of execution |
| Local V1 MongoDB recount | 16 collections; 6,579 documents |
| Local V2 MongoDB recount | 15 collections; 18,187 documents |
| Both API health endpoints | Passed |
| V2 real MongoDB HTTP smoke tests | PART5_API_PASSED |
| Playwright V1 + V2 | 23 passed, 0 failed (21.3 s), 1 worker |
| Public V1 HTTP and API health | HTTP 200; database connected |

Total unit and browser tests: 62/62. HTTP smoke assertions and other checks are additional, not counted as unit/browser tests. The final recount confirms counts, not a new byte-for-byte content comparison. Spark and Kafka were not rerun from scratch after merging. No continuous CI, exhaustive vulnerability audit, fresh-machine end-to-end reproduction, availability SLA or field verification is implied.

Re-run from repository root with Python environment active and both local APIs and development UI running:
```bash
python -m unittest discover -s tests -p "test_part5*.py" -v
node --check mongodb/init_part5_mongodb.js
node --check mongodb/init_part5_pds.js
cd backend
npm ci
node --check part5/server.mjs
node --check part5/queries.mjs
node --test tests/part5-queries.test.mjs
node tests/part5-api-smoke.mjs
cd ../frontend
npm ci
npm run typecheck
npm run build
node --test tests/part5-atlas.test.mjs
DASHBOARD_URL=http://127.0.0.1:5173 npx playwright test tests/part5-atlas.spec.ts tests/dashboard.spec.ts --workers=1
```
If Chromium is absent, run `npx playwright install chromium` before browser tests.

## Contribution and release boundaries

PR #12: thematic refresh integration (Fathi); contributor ran five unit tests successfully. PR #13: algorithms and storage integration (Nada); contributor ran JavaScript syntax and staged diff checks, with full Spark/MongoDB runtime testing performed previously on the lead PC. PR #14: V2 API/atlas integration (Ragheed); final integrated checks on the lead PC. Ibrahim's earlier data acquisition workstream is retained as a role; document actual individual implementation and review contributions in the course report. PR integration ownership is not proof of original authorship. Prepared code and AI assistance must be disclosed accurately.

Before public V2 data publication: review source rights, OCHA candidate geographic scope, privacy and deployment architecture; retain separate private snapshots. Daily discovery, arbitrary file upload, automated approval/reprocessing, AI agent and live map belong to the proposed V3, not implemented V2 features. The repeatable thematic refresh job is manual/on-demand, not a scheduled service. No release tag is created by this document.
