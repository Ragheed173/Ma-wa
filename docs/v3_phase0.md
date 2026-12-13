# Ma'wa V3 — Phase 0 report (baseline and rights)

Date: 12 December 2026. Baseline commit: `25c50f5` (main, PR #15). Plan: [v3_plan.md](v3_plan.md).

Phase 0 is **not finished**. This report separates what was verified in a clean container from what still needs your own machine or your decision.

## 1. Tests re-run on a clean checkout

Environment: Linux container, Python 3.13, Node 22. (The project documents Python 3.14 and Node 24; versions differ.)

| Check | Result |
|---|---|
| Python unit tests (`tests/test_part5*.py`) | 27 passed |
| Backend unit tests (`node --test tests/part5-queries.test.mjs`) | 6 passed |
| Backend `npm ci` + `npm run typecheck` | passed |
| Frontend unit tests (`node --test tests/part5-atlas.test.mjs`) | 6 passed |
| Frontend `npm ci`, `npm run typecheck`, `npm run build` | passed |
| **Subtotal** | **39 of 62** |
| Playwright (23 tests: 17 in `dashboard.spec.ts`, 6 in `part5-atlas.spec.ts`) | **not run** |

Playwright tests need the running dashboard, the API and a populated MongoDB (they use no mock data). This container has no MongoDB, no data files (raw/cleaned data is not in Git) and no Kafka/Spark runtime, so they were not attempted.

## 2. Not verified — needs your machine

- The Playwright tests (23).
- V1 analytics smoke test (`backend/tests/analytics-smoke.mjs`, 19 groups) and V2 smoke test: both need a running API and MongoDB.
- The fresh-clone data rebuild (download → clean → Kafka → Spark → MongoDB), and comparison with the documented counts: 1,117 demolition, 2,781 protection, 442 IDMC and 129 OCHA records (4,469 total); V2 adds 3,095 (7,564 combined).

**Done when for this item:** you run the runbook (`docs/part5_release_validation.md`) from a fresh clone and record pass/fail per step here.

## 3. Source rights — not verified

The session's network blocked `data.humdata.org`, `api.reliefweb.int` and `www.ochaopt.org`, so no license, access method or dataset metadata could be checked. Nothing was guessed.

`config/sources.yaml` was created with:

- 7 Wave 1 sources already used by V1/V2, filled in only with facts already in `docs/sources.md`;
- 9 Wave 2/3 candidates with `endpoint: null`;
- every source `license.status: pending_review` and `publishable: false`.

Open questions that need a person: the actual license terms of each source; whether the OCHA original can replace the Save Al Makhrour copy; the exact boundary-data source used by V1 (`scripts/fetch_governorate_boundaries.py`); the OCHA scope review that the README lists as unresolved.

## 4. Decisions still open

Decided: LLM = Gemini free (primary) + Groq free (fallback), raw storage = Cloudflare R2, $0 budget. Still to do: read Groq's data terms; create the R2 account/bucket and check whether it needs a card. Repository: decided, V3 stays in this repository (new paths only; see plan section 3a). Still open: when V3 may be merged to `main`. See plan section 16.

## 5. Next steps

1. Run the fresh-clone rebuild and the 23 Playwright tests on your machine and fill in section 2.
2. Check each Wave 1 license and fill `config/sources.yaml` (reviewer name and date).
3. Make the decisions in section 4.
4. Then Phase 1 starts (registry loader, adapters, daily discovery).
