# Ma'wa V3 — implementation status and runbook

Branch: `claude/pensive-davinci-0ezqem`. All code lives in new paths (`v3/`, `config/`, `docs/v3_*`, `.github/workflows/v3-*.yml`);
V1/V2 files are untouched. Plan: [v3_plan.md](v3_plan.md). Baseline report: [v3_phase0.md](v3_phase0.md).

## What exists and is tested (offline, synthetic data)

| Plan phase | Implemented in `v3/maawa_v3/` | Tests |
|---|---|---|
| 1 Registry, adapters, daily discovery | `registry`, `netguard` (SSRF), `fetch`, `robots`, `adapters/*` (ckan, reliefweb, file_url, page_watch, manual), `storage` (local + S3/R2), `filetypes`, `discovery` | fake fetcher/storage |
| 2 Staging, mapping, validation, diff | `tabular`, `schema`, `mapping`, `values`, `validate`, `diff`, `lifecycle`, `staging` | unit |
| 3 Releases, review, publish, rollback | `release` (hash-bound approval, pointer publish, rollback, prune), `notifications`, `users`, `web/` (admin UI + public API), `cli` | unit + Flask client |
| 4 Map | `web/public/map.*` (SVG, Arabic/English, RTL, dark, replay, polling) | 10 Playwright tests |
| 5 AI | `ai/` (Gemini primary, Groq fallback, license gate, quote verification, evaluation helpers) | fake providers |
| CI | `.github/workflows/v3-ci.yml`, `v3-discovery.yml` | — |

Test commands (from the repository root):

```bash
pip install -r requirements.txt -r v3/requirements.txt
PYTHONPATH=v3:v3/tests python -m unittest discover -s v3/tests          # V3 unit tests
python -m unittest discover -s tests -p "test_part5*.py"                # V2 tests, unchanged
npm install --no-save playwright && v3/tests/e2e/run.sh                 # map browser tests (synthetic data)
```

## Not done or not verified (be honest about these)

* **No live network test.** The build environment blocked HDX, ReliefWeb, OCHA, Gemini and Groq. The ReliefWeb request
  parameters and both LLM request/response shapes follow my knowledge of the documented APIs and are **unverified**; model
  names are never guessed (`GEMINI_MODEL`, `GROQ_MODEL`).
* **No live MongoDB.** Tests use `mongomock`. Run once against a real `maawa_v3` database (Atlas M0) and check the indexes.
* **`identity_fields` are configured only for the three sources whose ID is documented** (Insecurity Insight x2, IDMC; taken from `docs/data_dictionary.md`, not checked against the real files). Demolitions, UNOSAT, boundaries and the OCHA reports have none yet (add them in
  `config/sources.yaml` once you've decided each source's record identity; discovery works without them, staging fails closed).
  License status for every source is still `pending_review`: **nothing can be published until you review and set it.**
* **Phase 0 and the fresh-clone rebuild** of V1/V2 and the 23 Playwright tests still need your machine and data.
* **Kafka/Spark cross-check** (optional Phase 7) and the probabilistic-algorithm metrics per release are not built.
* **Deployment:** no Render/Atlas/R2 resources were created. `v3/wsgi.py` is the entry point (`gunicorn --chdir v3 wsgi:app`).
* **AI evaluation sets** (30 datasets, 50 reports) must be built by you: see `v3/eval/README.md`.
* The admin UI is server-rendered and has no JavaScript; it has not been visually reviewed in a browser.

## Environment variables

| Variable | Used by |
|---|---|
| `MONGO_V3_URI` | everything (database name is always `maawa_v3`) |
| `MONGO_V3_READONLY_URI` | optional, public API reads |
| `V3_SECRET_KEY` | web session signing (required for `wsgi.py`) |
| `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | raw storage (else `V3_RAW_DIR`, default `~/maawa-raw`, which must be outside any git repository) |
| `RELIEFWEB_APPNAME` | ReliefWeb adapter (registered appname required) |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL` | AI layer (optional) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | email digest (optional) |

## Operating it

```bash
export PYTHONPATH=v3 MONGO_V3_URI=... V3_RAW_DIR=$HOME/maawa-raw
python -m maawa_v3 create-user you --role admin     # prompts for a password (min 12 characters)
python -m maawa_v3 discover                          # check sources, store new files privately
python -m maawa_v3 stage [--ai]                      # profile + validate; new schemas wait for a mapping
V3_SECRET_KEY=... gunicorn --chdir v3 wsgi:app       # admin at /admin, public map at /v3/map
```

Workflow: discover → open **Inbox** → confirm any mapping → **Build from validated files** → review the release page
(rights, quality, diff, quarantine) → type the release id to **Approve** → **Publish**. **Rollback** is on the Releases page.
Publication is refused if any input or output changed after approval, or if a source's license no longer allows it.
