# Ma'wa V3 — Multi-Source Verified Update Platform

**Status:** proposed plan, revised 12 December 2026 for a **solo side project**. Replaces the earlier "V3 Master Development Plan" draft.
**Goal in one line:** find new humanitarian data from many sources, stage it privately, let a human approve exactly what will be published, and publish it as a versioned release that can be rolled back.

```
Discover -> Stage -> Validate -> Build candidate release -> Human review -> Publish -> Visualize
```

---

## 0. Scope: a solo side project, separate from the course

V3 is **not** part of the An-Najah course submission and has no deadline. It is built by one person, so the plan is shaped by that:

- **One builder, one admin account.** No per-person owners, no two-person review rule.
- **Ship in thin slices.** Each phase ends with something that works on its own, so stopping after any phase leaves a usable system.
- **Kafka/Spark are optional and last.** They were in the plan mainly to serve the course; without it they're the most expensive part for the least gain (see section 7).
- **Licensing matters more, not less.** Under the course the data was a private research snapshot. As an independent public project, publishing third-party data without checked terms is a real risk. The "no terms, no publication" rule stays absolute.
- **V3 lives in the same repository as V1/V2 (decided 12 December 2026).** The repository is public and shared with teammates, and `main` is what the course submission and the hosted V1 site are built from. So V3 follows the rules in section 3a.

Effort estimate (rough, part-time): the core (phases 0–6, without the optional Kafka/Spark phase) is about 150–250 hours. Treat that as a guess, not a commitment.

---

## 1. What changed from the earlier draft

| Earlier draft | This plan | Why |
|---|---|---|
| Fixed list of six sources | **Source registry**: any source can be added as configuration plus one of a few generic adapters | Lets you collect from many sources without new code for each one |
| 17 lifecycle states, two approval gates | 9 states, **one** approval gate | The reviewer approves the processed release candidate, i.e. exactly what will be published |
| 13 Kafka topics, streaming for every new file | Python batch builds releases; Kafka/Spark become an **optional last phase** (independent cross-check) | The data volume (thousands of rows a month) doesn't need streaming, and without the course there's no requirement for it |
| Licensing review deferred until cloud deployment | **Licensing review comes first**, per source, enforced by the registry | A source without cleared terms can't be published, so it's checked before any work is built on it |
| 22 MongoDB collections | 8 collections in `maawa_v3` | Only what the workflow uses |
| AI across ten capabilities | AI for two jobs, each with a labeled evaluation set | Measurable instead of "looked right in the demo" |
| "Live Humanitarian Map" | **Verified Update Map** with a visible "data as of" date | Updates are human-approved and periodic, not real time |
| No dates, owners or acceptance criteria | Every phase has a size estimate and a "done when" check | You know when a phase is finished and can stop after any of them |

Kept from the earlier draft, unchanged: never invent values, coordinates or incidents; keep original location precision; never add different measures into one total; similar reports are candidates, not confirmed duplicates; V1 and V2 are preserved; approval is bound to exact fingerprints; human approval before any publication.

---

## 2. Principles

1. **Many sources, one gate.** Discovery is broad and automatic. Publication is narrow and human.
2. **No terms, no publication.** Every source carries a rights status. Data from a source whose status isn't `cleared` can be staged and analyzed privately but never enters a public release.
3. **Sources are never summed.** OCHA demolition counts and another publisher's demolition counts are shown side by side with attribution, not added.
4. **Missing is not zero.** A source that stops reporting creates a coverage gap, not a decline.
5. **Fail closed.** A schema change, hash mismatch or failed check stops that source's update and raises it for review. It never silently degrades.
6. **Every published number traces back** to a source URL, a retrieval date and a file fingerprint.
7. **V1 and V2 are untouched.** V3 uses its own database (`maawa_v3`), its own storage and its own API routes.

---

## 3. Architecture

```mermaid
flowchart TD
  subgraph Discovery[Daily discovery - GitHub Actions schedule]
    R[(Source registry)] --> AD[Adapters: CKAN, ReliefWeb, file URL, page watch, manual upload]
    AD --> FP[Download, SHA-256, size and type checks]
  end
  FP --> RAW[(Private raw storage)]
  FP --> IN[Discovery inbox]
  IN --> ST[Staging: schema profile, mapping, normalization]
  ST --> VA[Validation and diff against current release]
  VA --> CB[Candidate release build - Python batch]
  CB -. optional cross-check .-> KS[Kafka replay + Spark batch/streaming]
  KS -. must match .-> CB
  CB --> RV[Review page: diff, quality report, rights status]
  RV -->|approve| PUB[Publish: move current_release pointer]
  RV -->|reject| REJ[Rejected, reason logged]
  PUB --> API[Read-only V3 API]
  API --> MAP[Verified Update Map + research dashboard]
  PUB --> NOTE[Notification: new release]
```

**Hosting (no new paid services):**

| Component | Where |
|---|---|
| Discovery and staging jobs | GitHub Actions scheduled workflow (daily), plus local runs |
| Raw files | Cloudflare R2 private bucket (free tier; see below), with a local weekly copy |
| Database | MongoDB Atlas, new `maawa_v3` database with its own least-privilege users |
| API and frontend | Existing Render service; V3 routes behind a feature flag until the first release is approved |
| Kafka and Spark | Optional; local Docker Compose, as in V1/V2 |

### 3a. Working in the shared public repository

Facts checked on 12 December 2026: the repository is **public**; the default branch is `main`; `render.yaml` deploys `main` (so every push to `main` can redeploy the public V1 site); there are no GitHub Actions workflows yet.

| Rule | Why |
|---|---|
| New code goes in **new paths only**: `v3/` (code), `config/`, `docs/v3_*`. Existing V1/V2 files (`backend/`, `frontend/`, `spark/`, `kafka/`, `preprocessing/`, `scripts/`, `tests/`) aren't edited, except the additive, flag-gated V3 routes in Phase 4 | The 62 tests and the deployed V1 stay untouched |
| Develop on a branch; merge to `main` by pull request, only after the 62 tests pass | `main` is what Render deploys |
| **Don't merge anything to `main` until the course submission/grading is finished**, or until you've confirmed with your teammates | The course may evaluate `main`; V3 is independent, but changes to it aren't yours alone to make |
| Scheduled GitHub Actions run **only from the default branch** (`main`), so the daily discovery workflow can't run on a feature branch. Until V3 can be merged, run discovery manually or from a local scheduler (cron / Task Scheduler) | A platform rule: workflows with a `schedule` trigger are read from the default branch |
| Before the first merge to `main`, check Render: a push triggers a rebuild of the same V1 site (a short restart). If you want to avoid even that, add a build filter so only changes under `backend/` and `frontend/` redeploy | Public site stays stable |
| **Nothing private is ever committed**: no raw data, no API keys, no bucket tokens, no `.env`. Anyone can read this repository, its history and its forks | Public repository |
| `config/sources.yaml` and the docs are public by design: keep license notes factual and don't record anything about people or private arrangements | Public repository |
| Add a `.gitignore` entry for the local raw-storage folder and any `.env` files before the first discovery run | Prevents accidents |
| Standard GitHub-hosted Actions runners are free for public repositories (verify the current terms) | $0 budget |
| Optional later: move V3 to its own repository when it has its own identity; the new-paths rule makes that a simple copy | Keeps the option open |

### Private raw storage: Cloudflare R2 (decided 12 December 2026)

Raw files are the source of truth: `maawa_v3` can be rebuilt from them plus the code, so they're backed up separately from the database.

**Free tier (as published around October 2026, verify before relying on it):** 10 GB-month Standard storage, 1 million Class A and 10 million Class B operations per month, free egress. It doesn't apply to Infrequent Access storage, so use Standard only. Whether signup needs a payment card is **not verified**: check when creating the account. If it does and you don't want that, fall back to Backblaze B2 (first 10 GB free; free downloads up to 3x stored data). Only the storage client's endpoint and keys change, since both speak the S3 API.

| Setting | Value |
|---|---|
| Bucket | One private bucket, e.g. `maawa-v3-raw`; public access and public `r2.dev` URL stay **off** |
| Object key | `raw/<source_id>/<sha256>` (content-addressed: identical files are stored once, an existing key is never overwritten) |
| Metadata | Stored in `snapshots` (Mongo), not in the object: source URL, retrieval time, size, content type |
| Credentials | An R2 API token **scoped to this one bucket** (object read/write only), saved as GitHub Actions secrets and local environment variables; never in Git |
| Access | Only the discovery/staging jobs and the release builder read or write it. The public site and API never serve raw files |
| Client | One small module speaking the S3 API (`put(key, bytes)`, `get(key)`, `exists(key)`), so the provider is replaceable |
| Backup | Weekly copy of the bucket to a local folder outside the repository (or an external disk). The Atlas free tier keeps few snapshots, so don't depend on it |
| Hygiene | Verify the SHA-256 after every download and again after every read; a mismatch fails closed |
| Rights | Files from sources that aren't `cleared` are stored (private use) but flagged `publishable: false` and never leave the bucket except to your own jobs. They aren't sent to Gemini or Groq |
| Limits | A job checks usage monthly and warns at 70% of the free storage and operations; at 90% it stops new downloads rather than risk charges |

Development before the bucket exists: the same client writes to a local directory outside the repository.

---

## 4. Multi-source discovery

The user requirement is data from as many sources as possible, not only the ones Ma'wa already uses. Writing a custom scraper per publisher doesn't scale, so discovery is built from **a registry plus a few generic adapters**. Adding a source means adding a registry entry; new code is only needed for a genuinely new access pattern.

### 4.1 Adapters

| Adapter | Covers | How change is detected |
|---|---|---|
| `ckan` | HDX and any other CKAN portal. HDX alone hosts data from OCHA, IDMC, Insecurity Insight, UNOSAT, WFP, WHO, UNICEF, OSM/HOT, clusters and many NGOs | Dataset `metadata_modified`, resource hashes, new resources matching registry filters (country `pse`, tags, organizations) |
| `reliefweb` | ReliefWeb API: reports, situation reports and assessments from hundreds of UN agencies and NGOs | New documents matching country/theme/date filters. Check the current API access terms (an app name is required) |
| `file_url` | A stable URL to a CSV/XLSX/JSON file (for example the current Save Al Makhrour workbook) | HTTP `ETag` / `Last-Modified`, then SHA-256 |
| `page_watch` | A publisher page that lists reports or data files with no API | New links matching a pattern on an allowed page; only downloads files under the same publisher's domain |
| `manual` | Files you obtain by authorized manual download or by agreement with a publisher | Uploaded through the admin page; recorded as `manual` provenance |

Adapters never bypass logins, CAPTCHAs, rate limits, `robots.txt` or paywalls. A `202`, `401`, `403` or challenge response is recorded as `unavailable`, not retried around.

### 4.2 Registry entry

Each source is one document in `sources` (and mirrored in `config/sources.yaml` for review in Git):

```yaml
id: ii-protection-in-danger
name: Insecurity Insight — Protection in Danger
publisher: Insecurity Insight
adapter: ckan
endpoint: https://data.humdata.org
match: { dataset: b36e1975-4428-4caa-9b00-e0d8793130d0, format: [xlsx] }
category: protection            # demolitions | displacement | protection | health | food | water | damage | reports | boundaries | population
geography: { country: PSE, scope: [West Bank, East Jerusalem] }
record_identity: "SiND Event ID"   # how one record is recognized across releases (see 4.4)
license: { name: "CC BY-SA 4.0 (to verify)", status: pending_review, attribution: "...", reviewed_by: null, reviewed_on: null }
publishable: false               # becomes true only after license review
check_every: 1d
```

`license.status` is one of `pending_review`, `cleared`, `cleared_aggregates_only`, `private_only`, `blocked`. The release builder refuses any record from a source that isn't `cleared` or (for aggregate outputs only) `cleared_aggregates_only`.

### 4.3 Candidate source catalog

A starting list to evaluate in Phase 0. **Every access method and license entry below is unverified**; Phase 0 confirms each one. Sources are added in waves so you never have more unreviewed sources than one person can handle.

| Source | Data | Likely access | Wave |
|---|---|---|---|
| OCHA oPt — demolitions and displacement | Structures demolished, people displaced, by locality and date | `page_watch` on ochaopt.org data pages; HDX `ckan` where mirrored | 1 (existing) |
| Save Al Makhrour | Copy of OCHA demolition data (current V1 input) | `file_url` | 1 (existing) — prefer the OCHA original once available |
| Insecurity Insight (Protection in Danger, health, food, water, education) | Incident records with source IDs | `ckan` (HDX) | 1 (existing) |
| IDMC — IDU events | Displacement estimates | `ckan` (HDX) | 1 (existing) |
| OCHA Humanitarian Situation Updates | Narrative reports | `reliefweb` or `page_watch` | 1 (existing) |
| UNOSAT / UNITAR | Satellite damage assessments | `ckan` (HDX) and `page_watch` | 1 (existing) |
| UNRWA situation reports | Camp-level conditions for Jenin, Tulkarm, Nur Shams and other camps | `reliefweb` | 2 |
| WHO oPt — attacks on health care | Health-care incident aggregates | `ckan` / `page_watch` | 2 |
| Protection, Shelter and WASH clusters (oPt) | Cluster assessments and dashboards | `ckan` / `reliefweb` | 2 |
| WFP / FAO food security | Food prices, food security indicators | `ckan` (HDX) | 2 |
| PCBS (Palestinian Central Bureau of Statistics) | Population by locality and governorate — needed to express counts per capita | `file_url` / `manual` | 2 |
| B'Tselem | Demolition and fatality statistics | `page_watch` / `manual` | 3 |
| Peace Now | Settlement and planning data | `page_watch` / `manual` | 3 |
| Al-Haq, Al Mezan, PCHR and other human-rights NGOs | Reports (mostly PDF) | `reliefweb` / `page_watch` | 3 (reports only, AI triage) |
| ACLED | Conflict event data | Requires registration; redistribution is restricted by its terms | 3 — likely `private_only` or aggregates only |
| COD-AB boundaries (HDX), geoBoundaries, OpenStreetMap / HOT | Governorate boundaries, camp footprints, localities | `ckan` / `file_url` | 1 (boundaries already used) |

Waves: **Wave 1** re-registers everything V1/V2 already uses, so V3 rebuilds today's data through the new path before adding anything. **Wave 2** adds sources reachable through the two generic adapters (`ckan`, `reliefweb`) — most of the breadth comes from here at little cost. **Wave 3** adds sources that need manual acquisition, special terms or PDF extraction.

### 4.4 Record identity, overlap and conflicts

The diff (added / changed / missing / unchanged) only works if a record is recognized across two releases of the same source. The registry therefore defines `record_identity` per source:

- **Publisher ID** where one exists (for example SiND Event ID).
- **Composite key** where none exists (for example date + locality + structure type for demolitions), with collisions reported, not merged.
- **Document identity** for reports: publisher + URL + publication date, plus the SHA-256 of the extracted text.

Across **different** sources there is no shared identity. Records about what may be the same event are linked only as **candidates** (MinHash LSH for text, date/place proximity for tables), shown to the reviewer, and never merged or deduplicated automatically. Published figures always state which source they come from.

A record is **conflicting** when the same identity in the same source changes a key field (date, location, count) between releases. Conflicts are shown in the review page; they're never resolved automatically.

---

## 5. Dataset lifecycle

Nine states, one approval gate.

| State | Meaning | Next states |
|---|---|---|
| `DISCOVERED` | New or changed file found, downloaded, fingerprinted | `STAGED`, `FAILED` |
| `STAGED` | Raw file stored privately, schema profiled | `MAPPING_REQUIRED`, `VALIDATED`, `FAILED` |
| `MAPPING_REQUIRED` | Unknown or changed schema; a person must confirm the column mapping | `STAGED` (after mapping), `REJECTED` |
| `VALIDATED` | Normalized, checked, diffed against the current release | `IN_REVIEW` (after candidate build), `FAILED` |
| `IN_REVIEW` | Included in a candidate release awaiting a reviewer | `PUBLISHED`, `REJECTED` |
| `PUBLISHED` | Part of the current public release | `SUPERSEDED`, `ROLLED_BACK` |
| `REJECTED` | Reviewer declined it; reason recorded | — |
| `FAILED` | A check failed; error recorded; can be retried as a new attempt | `DISCOVERED` (retry) |
| `SUPERSEDED` / `ROLLED_BACK` | Replaced by a newer release, or withdrawn by rollback | — |

Quarantine is a property of individual **records** (invalid, out of scope, conflicting), not a dataset state: quarantined records are listed in the review page and excluded from the release.

**The approval gate.** The reviewer approves a **candidate release**, not a raw input. The approval document stores the release ID, the SHA-256 of every input file and the hash of every output collection. Publishing checks those hashes again; if anything changed after approval, publication is refused.

---

## 6. Releases and rollback

- Each candidate release writes to versioned collections, for example `r_2027_01_15_a__demolitions_monthly`.
- The API reads from a single pointer document: `{ _id: "current_release", release: "r_2027_01_15_a" }`.
- **Publishing** = verifying hashes, then updating the pointer in one write. Nothing half-built is ever readable.
- **Rollback** = pointing back to the previous published release (one write, logged).
- The last three published releases are kept; older ones are archived to private storage.
- V1 (`maawa`) and V2 (`maawa_v2`) aren't touched. The first V3 release is a rebuild of the V1/V2 data through the V3 path (Wave 1) and must match V1/V2 published figures.

---

## 7. Processing

- **Primary path:** a Python batch job builds every candidate release from normalized, validated inputs. It is deterministic: the same inputs produce byte-identical outputs. This is all that is needed to publish.
- **Probabilistic algorithms** (MinHash LSH, Count-Min Sketch, HyperLogLog) run on each candidate release, with exact baselines and recorded error, parameters, runtime and sketch size. At this data size exact counting is cheap, so these are shown as methods evaluated against exact answers, which is what they are. They stay because they already exist in V2 and are cheap to rerun.
- **Optional cross-check (last phase):** replay the same inputs through Kafka (`maawa.v3.<category>`) into Spark and require identical outputs. Worth doing only if you want an independent verification of releases or want to keep the streaming skills alive; skipping it doesn't affect any other phase.

---

## 8. AI — two jobs, each measured

| Job | What the AI does | What it never does | Evaluation |
|---|---|---|---|
| **Column mapping suggestions** | For a new or changed table, proposes a mapping from source columns to Ma'wa fields, with a confidence and the sample values it based this on | Never applies a mapping itself; a person confirms in `MAPPING_REQUIRED` | 30 labeled datasets (existing sources plus Wave 2), measure field-level accuracy; target ≥ 90% top-1 before it's shown to reviewers |
| **Report triage and extraction** | For ReliefWeb/NGO reports (Arabic and English): relevance to the target area, category, and candidate dates/places/counts **each with a verbatim quote and page number** | Never creates records directly; never fills missing values; never infers coordinates | 50 labeled reports; measure precision/recall per field; any extraction without a matching quote is discarded automatically |

Safeguards: documents are untrusted input and are passed as data, never as instructions; the model has no tools that write to the database or fetch URLs; outputs must match a JSON schema or are rejected; every call is logged with input hash, prompt version and output. 

**LLM providers (decided 12 December 2026; budget is $0):**

| Role | Provider | Use |
|---|---|---|
| Primary | Google Gemini API, free tier | Cleared public documents only |
| Fallback | Groq, free tier | Same restriction; used when Gemini is rate-limited or unavailable |

Rules:

- **Only data from sources with `license.status: cleared` may be sent to either provider.** `private_only`, `pending_review` and `blocked` data is never sent. The code checks the registry before every call and refuses otherwise.
- **Gemini's free tier lets Google use submitted content to improve its products** and allows human review, per Google's terms (re-read the current terms before first use). Enabling Cloud Billing on the project changes this to the paid-tier terms; do not do it by accident, and do not rely on it either way.
- Groq's data-use terms are **not yet verified**: read them before the first call.
- Free-tier limits change often. Calls go through one small provider interface (`complete(prompt, schema) -> JSON`) so a provider can be replaced by editing one file. Retry with backoff, then fall back, then fail closed: no AI result means the reviewer maps columns by hand.
- Arabic quality of both providers is **unmeasured**. The 30-dataset and 50-report evaluation sets decide whether each job is shown to the reviewer at all.
- API keys live only in GitHub Actions secrets and local environment variables, never in Git.

---

## 9. Admin pages

One small authenticated area, not a command center:

1. **Sources** — registry list, last check, last change, availability, license status.
2. **Inbox** — discovered and staged items, mapping requests.
3. **Review** — the candidate release: diff per source (added/changed/missing/conflicting/quarantined), quality report, AI notes, rights status, preview of the map and charts. Approve or reject with a required comment.
4. **Releases** — history, current pointer, rollback button (admin only).
5. **Activity** — audit log and in-app notifications.

Roles: a single `admin` account to start. A `reviewer` role (review, approve/reject, mapping; no rollback or license edits) is added only if someone else ever joins. Because there's no second pair of eyes, approval needs a typed confirmation of the release ID and re-verifies every hash at publish time.

---

## 10. Public map and dashboard

- **Verified Update Map**: governorate aggregates and camp-level layers; never invented coordinates; each layer labeled with source, measure, and precision (governorate / camp / locality).
- A visible **"Data as of <release date>"** stamp and a release selector for historical comparison.
- Filters by source, category, date range and region. Layers from different sources are never combined into one total.
- **Coverage view**: which sources report on which areas and periods, so gaps aren't read as zeros.
- Arabic (RTL) and English, light and dark, mobile layout — reusing the V1/V2 design system.
- New releases are picked up by polling a small `/api/v3/release` endpoint (every few minutes). SSE can be added later if needed; with releases a few times a month it adds nothing now.
- CSV export of published aggregates only, with attribution included in the file.

---

## 11. Data model (`maawa_v3`)

| Collection | Purpose |
|---|---|
| `sources` | Registry entries, license status, last check results |
| `snapshots` | Every discovered file: source, URL, retrieval time, size, SHA-256, raw storage key, state |
| `mappings` | Confirmed column mappings per source and schema fingerprint |
| `validation_reports` | Checks, diff, quarantine list, conflicts per snapshot |
| `releases` | Candidate and published releases: inputs, output hashes, metrics, state |
| `approvals` | Reviewer, decision, comment, bound hashes |
| `audit_log` | Every state change and admin action (append-only) |
| `users` | Admin and reviewer accounts (hashed passwords) |

Plus the versioned release collections and the `current_release` pointer. Indexes: unique `sha256` per source in `snapshots`; unique `(source, identity)` per release collection. Separate database users: `v3_discovery` (write `snapshots`, `sources` status), `v3_builder` (write release collections), `v3_api` (read-only on published collections and the pointer), `v3_admin`.

---

## 12. Security — focused on the real risks

| Risk | Control |
|---|---|
| Fetching arbitrary URLs (SSRF) | Adapters only fetch hosts listed in the registry; block private/loopback IP ranges; no URL entry from the public site |
| Malicious uploads | Size limit, type check by content (not extension), XLSX/PDF parsed in a sandboxed worker with timeouts; raw files never served back to browsers |
| Prompt injection through documents | Documents are data only; the model has no write or fetch tools; schema-validated output; quotes checked against the source text |
| Admin access | Hashed passwords (argon2 or bcrypt), secure cookies, session expiry, rate-limited login, admin routes not exposed until authenticated |
| Secrets | Environment variables on Render and GitHub Actions secrets only; nothing in Git |
| Sensitive data | Only aggregates and published-source fields are public; source IDs and raw text stay private unless the license and content review allow it |
| Dependency issues | `npm audit` / `pip-audit` in CI |

---

## 13. Phases

Sizes: **S** ≈ under 15 hours, **M** ≈ 15–40, **L** ≈ 40+. These are guesses. Each phase leaves a working system; you can stop after any of them.

### Phase 0 — Baseline and rights · S

- Run the V2 runbook from a fresh clone on your machine; run the 23 Playwright tests; record results in [v3_phase0.md](v3_phase0.md).
- Fill in `config/sources.yaml` for each Wave 1 source: verify access method and license, set `license.status`, record reviewer and date.
- Create the Cloudflare R2 account, the private bucket and the bucket-scoped token (check whether signup requires a card). LLM providers and storage are decided: Gemini primary, Groq fallback (section 8; read Groq's data terms), R2 for raw files (section 3).

**Done when:** the fresh rebuild matches the documented V1/V2 counts; 62/62 tests pass; every Wave 1 source has a recorded license decision.

### Phase 1 — Registry, adapters and daily discovery · M

- Registry loader and validation (a source can't be `publishable` without a cleared license).
- Adapters: `ckan`, `reliefweb`, `file_url`, `manual`.
- Download, SHA-256, size/type checks, private storage, `snapshots` records.
- Daily GitHub Actions workflow writing a discovery summary. It only runs on schedule once it's on `main` (section 3a); until then, run it manually or locally.

**Done when:** the daily job runs for 5 consecutive days; Wave 1 sources are detected; re-running on unchanged sources creates no new snapshot; a deliberately changed file creates exactly one.

### Phase 2 — Staging, mapping, validation and diff · L

- Schema profiling and fingerprinting; `MAPPING_REQUIRED` for unknown or changed schemas.
- Normalizers for each Wave 1 source, reusing `preprocessing/` and `scripts/part5_*`.
- Validation rules, quarantine, record-identity diff, conflict detection.

**Done when:** each Wave 1 source stages and validates end to end; synthetic tests cover added/changed/missing/conflicting/quarantined records and a schema change that must stop the pipeline.

### Phase 3 — Releases, review and publication · L

- Python release builder writing versioned collections.
- Admin pages (Sources, Inbox, Review, Releases, Activity), login, single admin account.
- Approval bound to hashes; publish by pointer update; rollback.
- In-app notifications; optional daily email summary from the Actions job.

**Done when:** the first V3 release (Wave 1 rebuild) matches V1/V2 figures; approve, reject, publish and rollback each pass an automated test; tampering with an input after approval blocks publication.

*Milestone:* after Phase 3 you have a working "discover → review → publish" system on the original sources. Everything after adds breadth.

### Phase 4 — Wave 2 sources and the Verified Update Map · L

- Add Wave 2 sources through `ckan`, `reliefweb` and `page_watch`.
- Map with release selector, source/category filters and coverage view; `/api/v3/*` read-only routes behind a feature flag.

**Done when:** at least 5 Wave 2 sources pass discovery → review → publish; map tests pass in Arabic and English, desktop and mobile; no layer shows a summed cross-source total.

### Phase 5 — AI assistance · M

- Column-mapping suggestions in `MAPPING_REQUIRED`; quote-backed report extraction.
- Evaluation sets (30 datasets, 50 reports) and a results table in the docs.

**Done when:** results are recorded; mapping suggestions reach the target or stay hidden; every extracted field has a verified quote; prompt-injection test documents trigger no actions.

### Phase 6 — Hardening and v3.0.0 · M

- Security checks from section 12, CI for all tests, backup and restore drill of `maawa_v3`.
- Runbook, admin guide, source catalog with license decisions.
- Release `v3.0.0`.

**Done when:** all tests pass in CI; restore from backup reproduces the current release; a fresh clone follows the runbook from discovery to publish.

### Phase 7 (optional) — Kafka/Spark cross-check and algorithm metrics · M

- `maawa.v3.<category>` topics, Spark batch and streaming jobs, automatic comparison with the Python outputs; algorithm metrics stored per release.

**Done when:** Spark and Python outputs are identical for a release and a checkpoint restart reprocesses nothing.

**Wave 3 sources** (manual or restricted, PDF-heavy) are added afterwards as time allows.

---

## 14. Testing

Existing 62 tests stay and run in CI. New tests:

| Area | Tests |
|---|---|
| Adapters | Each adapter against recorded responses (no live network in CI); unavailable/403/202 handling; host allowlist |
| Discovery | Unchanged source → no snapshot; changed file → one snapshot; duplicate fingerprint ignored |
| Staging | Schema change → `MAPPING_REQUIRED`; invalid records quarantined; identity collisions reported |
| Diff | Added / changed / missing / unchanged / conflicting on synthetic releases |
| Rights | Records from a non-cleared source never appear in a release |
| Workflow | Every allowed state transition; every disallowed one is refused |
| Approval | Hash binding; tampering blocks publish; typed release-ID confirmation required |
| Release | Publish is atomic (pointer); rollback restores previous outputs exactly |
| Reconciliation | Python and Spark outputs identical; checkpoint restart processes nothing |
| AI | Schema-valid outputs; quotes verified; injection documents ignored; evaluation script reproducible |
| Auth and API | Login, roles, rate limits, admin routes require auth, public routes read-only |
| Frontend | Playwright: map layers, release selector, RTL, mobile, no cross-source totals |

---

## 15. Deferred to V3.x

Listed so they're not lost, and so it's clear they're out of scope for `v3.0.0`:

- Real-time SSE push, heatmaps and marker clustering.
- Separate development, staging and production cloud environments.
- Kafka and Spark in the cloud.
- Malware scanning service, backup encryption beyond the provider's defaults.
- AI dataset classification, semantic duplicate detection across sources, automated insight writing.
- PDF research summaries.
- Wave 3 sources that need agreements with publishers.

---

## 16. Open decisions

| Decision | Needed by |
|---|---|
| License status for each Wave 1 and Wave 2 source | Phase 0 / Phase 4 |
| Replace the Save Al Makhrour copy with the OCHA original? | Phase 0 |
| ~~LLM provider and budget~~ — decided: Gemini free (primary), Groq free (fallback), $0 | Done |
| ~~Private storage provider~~ — decided: Cloudflare R2 (Backblaze B2 as fallback) | Done |
| ~~Repository~~ — decided: same repository, new paths only, rules in section 3a | Done |
| When to merge V3 to `main` (after course grading / teammates' agreement) | Before the first scheduled workflow |
| Whether Phase 7 (Kafka/Spark) is worth doing at all | After Phase 6 |
