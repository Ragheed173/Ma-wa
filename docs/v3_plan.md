# Ma'wa V3 — Multi-Source Verified Update Platform

**Status:** proposed plan, 12 December 2026. Replaces the earlier "V3 Master Development Plan" draft.
**Goal in one line:** find new humanitarian data from many sources, stage it privately, let a human approve exactly what will be published, and publish it as a versioned release that can be rolled back.

```
Discover -> Stage -> Validate -> Build candidate release -> Human review -> Publish -> Visualize
```

---

## 1. What changed from the earlier draft

| Earlier draft | This plan | Why |
|---|---|---|
| Fixed list of six sources | **Source registry**: any source can be added as configuration plus one of a few generic adapters | Lets the team collect from many sources without new code for each one |
| 17 lifecycle states, two approval gates | 9 states, **one** approval gate | The reviewer approves the processed release candidate, i.e. exactly what will be published |
| 13 Kafka topics, streaming for every new file | Python batch builds releases; Kafka/Spark kept as a **reconciliation path** that must produce identical outputs | The data volume (thousands of rows a month) doesn't need streaming; agreement between the two paths is a real, testable Big Data result |
| Licensing review deferred until cloud deployment | **Licensing review comes first**, per source, enforced by the registry | A source without cleared terms can't be published, so it's checked before any work is built on it |
| 22 MongoDB collections | 8 collections in `maawa_v3` | Only what the workflow uses |
| AI across ten capabilities | AI for two jobs, each with a labeled evaluation set | Measurable instead of "looked right in the demo" |
| "Live Humanitarian Map" | **Verified Update Map** with a visible "data as of" date | Updates are human-approved and periodic, not real time |
| No dates, owners or acceptance criteria | Every phase has an owner, a duration and acceptance checks | So the team knows when a phase is done |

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
  CB -. reconciliation .-> KS[Kafka replay + Spark batch/streaming]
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
| Raw files | Private S3-compatible bucket on a free tier (for example Cloudflare R2 or Backblaze B2) — verify current limits — or local storage outside the repository during development |
| Database | MongoDB Atlas, new `maawa_v3` database with its own least-privilege users |
| API and frontend | Existing Render service; V3 routes behind a feature flag until the first release is approved |
| Kafka and Spark | Local Docker Compose, as in V1/V2 |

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
| `manual` | Files the team obtains by authorized manual download or by agreement with a publisher | Uploaded through the admin page; recorded as `manual` provenance |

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
owner: Ibrahim
```

`license.status` is one of `pending_review`, `cleared`, `cleared_aggregates_only`, `private_only`, `blocked`. The release builder refuses any record from a source that isn't `cleared` or (for aggregate outputs only) `cleared_aggregates_only`.

### 4.3 Candidate source catalog

A starting list to evaluate in Phase 0. **Every access method and license entry below is unverified**; Phase 0 confirms each one. Sources are added in waves so the team never has more unreviewed sources than it can handle.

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

## 7. Processing: batch build and Kafka/Spark reconciliation

- **Primary path:** a Python batch job builds every candidate release from normalized, validated inputs. It is deterministic: the same inputs produce byte-identical outputs.
- **Reconciliation path:** the same inputs are replayed through Kafka (one V3 topic per category, `maawa.v3.<category>`) into Spark batch and Structured Streaming, reusing the V1/V2 patterns. Acceptance requires the Spark outputs to match the Python outputs exactly. This keeps the course's Big Data components meaningful: they independently verify every release.
- **Probabilistic algorithms** (MinHash LSH, Count-Min Sketch, HyperLogLog) run on each candidate release, with exact baselines and recorded error, parameters, runtime and sketch size. They're presented as methods evaluated against exact answers, which is what they are at this data size.

---

## 8. AI — two jobs, each measured

| Job | What the AI does | What it never does | Evaluation |
|---|---|---|---|
| **Column mapping suggestions** | For a new or changed table, proposes a mapping from source columns to Ma'wa fields, with a confidence and the sample values it based this on | Never applies a mapping itself; a person confirms in `MAPPING_REQUIRED` | 30 labeled datasets (existing sources plus Wave 2), measure field-level accuracy; target ≥ 90% top-1 before it's shown to reviewers |
| **Report triage and extraction** | For ReliefWeb/NGO reports (Arabic and English): relevance to the target area, category, and candidate dates/places/counts **each with a verbatim quote and page number** | Never creates records directly; never fills missing values; never infers coordinates | 50 labeled reports; measure precision/recall per field; any extraction without a matching quote is discarded automatically |

Safeguards: documents are untrusted input and are passed as data, never as instructions; the model has no tools that write to the database or fetch URLs; outputs must match a JSON schema or are rejected; every call is logged with input hash, prompt version and output. The LLM provider is chosen in Phase 0 (cost and Arabic quality).

---

## 9. Admin pages

One small authenticated area, not a command center:

1. **Sources** — registry list, last check, last change, availability, license status.
2. **Inbox** — discovered and staged items, mapping requests.
3. **Review** — the candidate release: diff per source (added/changed/missing/conflicting/quarantined), quality report, AI notes, rights status, preview of the map and charts. Approve or reject with a required comment.
4. **Releases** — history, current pointer, rollback button (admin only).
5. **Activity** — audit log and in-app notifications.

Roles: `admin` (everything, including rollback and license status) and `reviewer` (review, approve/reject, mapping). Two accounts minimum; a person can't approve a release that contains a mapping they created alone.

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

Durations assume four people working part-time and are estimates — adjust to the course deadline. Owners follow the V1 workstreams and can be reassigned.

### Phase 0 — Baseline and rights (week 1) · owner: Ragheed, all

- Fresh-clone rebuild of V1 and V2 from the documented runbooks; record the results.
- Rerun all 62 existing tests.
- Create `config/sources.yaml` with Wave 1 and Wave 2 candidates; verify access method and license for each; mark `license.status`.
- Choose the LLM provider and the private storage option.
- Tag the current main as the V2 baseline (if not already tagged).

**Done when:** fresh-clone rebuild matches the published V1 figures and the documented V2 counts; 62/62 tests pass; every Wave 1 source has a recorded license decision.

### Phase 1 — Registry, adapters and discovery (weeks 2–3) · owner: Ibrahim

- `sources` registry loader and validation.
- Adapters: `ckan`, `reliefweb`, `file_url`, `manual` (`page_watch` in Phase 5).
- Download, SHA-256, size/type checks, private storage, `snapshots` records.
- Daily GitHub Actions workflow running discovery and writing a discovery summary.

**Done when:** the daily job runs for 5 consecutive days; Wave 1 sources are all detected; re-running on unchanged sources creates no new snapshots; a deliberately changed file creates exactly one.

### Phase 2 — Staging, mapping, validation and diff (weeks 3–5) · owner: Ibrahim, Fathi

- Schema profiling and fingerprinting; `MAPPING_REQUIRED` for unknown or changed schemas.
- Normalizers for each Wave 1 source (reusing the existing `preprocessing/` and `scripts/part5_*` logic).
- Validation rules, quarantine, record-identity diff, conflict detection.

**Done when:** each Wave 1 source stages and validates end to end; synthetic tests cover added/changed/missing/conflicting/quarantined records and a schema change that must stop the pipeline.

### Phase 3 — Candidate releases, review and publication (weeks 5–7) · owner: Fathi, Nada

- Python release builder writing versioned collections.
- Admin pages: Sources, Inbox, Review, Releases, Activity; authentication and the two roles.
- Approval bound to hashes; publish by pointer update; rollback.
- In-app notifications; optional daily email digest from the GitHub Actions job.

**Done when:** first V3 release (Wave 1 rebuild) matches V1/V2 published figures; approve, reject, publish and rollback each pass an automated test; tampering with an input after approval blocks publication.

### Phase 4 — Kafka/Spark reconciliation and algorithms (weeks 6–8) · owner: Ragheed

- `maawa.v3.<category>` topics, replay of a candidate release's inputs, Spark batch and streaming jobs.
- Automatic comparison with the Python release outputs.
- MinHash LSH, CMS and HLL on each release, with exact baselines and metrics stored in `releases`.

**Done when:** Spark and Python outputs are identical for the first release; checkpoint restart reprocesses nothing; algorithm metrics are recorded for every release.

### Phase 5 — Wave 2 sources and map (weeks 7–9) · owner: Nada, Ibrahim

- Add Wave 2 sources through `ckan`, `reliefweb` and `page_watch`.
- Verified Update Map with release selector, source/category filters and coverage view.
- `/api/v3/*` read-only routes behind a feature flag.

**Done when:** at least 5 Wave 2 sources pass discovery → review → publish; map tests pass in Arabic and English, desktop and mobile; no layer shows a summed cross-source total.

### Phase 6 — AI assistance (weeks 8–10) · owner: Fathi

- Column mapping suggestions shown in `MAPPING_REQUIRED`.
- Report triage and quote-backed extraction for ReliefWeb/NGO reports.
- Evaluation sets (30 datasets, 50 reports) and a results table in the docs.

**Done when:** evaluation results are recorded; mapping suggestions reach the target or stay hidden; every extracted field has a verified quote; prompt-injection test documents produce no actions.

### Phase 7 — Hardening and release (weeks 10–11) · owner: all

- Security checks from section 12, CI for all tests, backup and restore drill of `maawa_v3`.
- Documentation: architecture, runbook, admin guide, source catalog with license decisions.
- Demo video; GitHub Release `v3.0.0`.

**Done when:** all tests pass in CI; restore from backup reproduces the current release; a fresh clone can run discovery → publish following the runbook.

**Wave 3 sources** (manual or restricted, PDF-heavy) are added after Phase 7 as time allows.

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
| Approval | Hash binding; tampering blocks publish; self-approval rule |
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

| Decision | Needed by | Owner |
|---|---|---|
| Course deadline and final scope cut | Phase 0 | Ragheed |
| License status for each Wave 1 and Wave 2 source | Phase 0 / Phase 5 | Ibrahim |
| Whether to replace Save Al Makhrour with the OCHA original | Phase 0 | Ibrahim |
| LLM provider and monthly budget | Phase 0 | Fathi |
| Private storage provider | Phase 0 | Ragheed |
| Who holds the `admin` role in production | Phase 3 | Team |
