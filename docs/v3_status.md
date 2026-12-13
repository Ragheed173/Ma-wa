# Ma'wa V3 — implementation status and runbook

Branch: `claude/pensive-davinci-0ezqem`. All code lives in new paths (`v3/`, `config/`, `docs/v3_*`, `.github/workflows/v3-*.yml`);
V1/V2 files are untouched. Plan: [v3_plan.md](v3_plan.md). Baseline report: [v3_phase0.md](v3_phase0.md).
Nothing here has been merged to `main` (that is the owner's decision, after the course grading).

## What exists and is tested

| Plan phase | Implemented in `v3/maawa_v3/` | Tests |
|---|---|---|
| 1 Registry, adapters, daily discovery | `registry`, `netguard` (SSRF), `fetch`, `robots`, `adapters/*` (ckan with format/name filters, reliefweb, file_url, page_watch with `link_pattern`, manual), `storage` (local + S3/R2), `filetypes`, `discovery` | fake fetcher/storage |
| 2 Staging, mapping, validation, diff | `tabular` (CSV/XLSX/JSON, HXL tag row skipped), `schema`, `mapping`, `values`, `validate`, `diff`, `lifecycle`, `staging` | unit |
| 3 Releases, review, publish, rollback | `release` (hash-bound approval, pointer publish, rollback, prune, explicit rebuild), `notifications`, `users`, `web/` (admin UI + public API), `cli` | unit + Flask client |
| 4 Map | `web/public/map.*` (SVG, Arabic/English, RTL, dark, replay, polling, regional-totals table) | 11 Playwright tests |
| 5 AI | `ai/` (Gemini primary, Groq fallback, license gate, quote verification, evaluation helpers) | fake providers |
| CI | `.github/workflows/v3-ci.yml`, `v3-discovery.yml` | — |

Test commands (from the repository root; Python 3.13/3.14):

```bash
pip install -r v3/requirements.txt
(cd v3 && python -m unittest discover -s tests)                         # V3 unit tests (195)
npm install --no-save playwright && bash v3/tests/e2e/run.sh            # map browser tests (synthetic data, 11)
```

## First real run (2026-12-12, owner's machine, local MongoDB, Windows + Python 3.14)

The whole chain ran on real data: discover → stage → confirm mapping → validate → build → approve → publish → map.

* **Working sources (8):** OCHA/Save Al Makhrour demolitions (xlsx), seven Insecurity Insight incident files (one source per
  theme: protection, health attacks, education, explosive weapons, aid workers, food systems, water systems), OCHA situation
  reports (`page_watch`, restricted to report URLs).
* **Real-data findings that shaped the code:**
  * the HDX "Protection in Danger" dataset bundles ~17 files; a source releases only one snapshot, so each theme is its own
    source (`match.name` regex in the registry). Yearly SHCC slices, the Overview file and CRSV are intentionally not matched
    (superseded, aggregate, or sensitive);
  * Insecurity Insight **withholds coordinates**, so those sources carry only a region (`West Bank`, `Gaza Strip`, `East Jerusalem`);
    the map shows them in a separate "Not assigned to a governorate (regional totals)" table instead of colouring governorates;
  * region spellings that differ only by case/spacing (`Gaza Strip` / `Gaza strip`) are merged when aggregating;
  * the demolitions file has no ID column: identity is `event_date + governorate + description`;
  * one SHCC file has duplicate column names in its header and is refused rather than guessed (not one of the active sources).
* **Licenses:** the owner states permission was obtained from every publisher; the registry records it as `cleared` with
  `reviewed_by`/`reviewed_on` and the wording "Owner attests… documentation is kept by the owner, not in this repo".
  Wave 2/3 candidates remain `pending_review`. (Public terms read during the run: the OCHA oPt Terms of Use allow personal,
  non-commercial use only and forbid redistribution/derivatives, so keep the owner's permission on file.)

## Not done or not verified (be honest about these)

* **`idmc-idu-events`:** HDX answered HTTP 202 ("accepted, not ready") to the direct download URL on the first real run.
  The fetcher now polls a 202 up to 3 times (honouring `Retry-After`, at most 15 s each) and otherwise reports the source as
  unavailable; 401/403/429 are still never worked around. **Unverified against the real host:** if it still reports 202 after
  this change, the host is probably applying a bot rule, and the file should be uploaded manually from the Inbox instead.
* **Six sources still unconfigured:** `wfp-fao-food-security` (HDX has WFP food *prices*, not clearly what is wanted),
  `btselem` and `peace-now` (no verified page URL), three ReliefWeb sources (need a registered `RELIEFWEB_APPNAME`; the request
  parameters are unverified). `who-opt-health-attacks`, `cod-ab-boundaries`, `ii-thematic-food-water-health` are `manual`.
* **Gemini/Groq request shapes are unverified** (no live network in the build environment); model names are never guessed.
* **Atlas/R2/Render were not used**; the first run used the local Docker MongoDB (`mongo:8.0`, loopback only) with the root user,
  which is acceptable locally but not for deployment (create `v3_app` readWrite and `v3_readonly` users on `maawa_v3`).
* **Phase 0 and the fresh-clone rebuild** of V1/V2 and the 23 original Playwright tests still need the owner's machine and data.
* **Kafka/Spark cross-check** (optional Phase 7) and the probabilistic-algorithm metrics per release are not built.
* **AI evaluation sets** (30 datasets, 50 reports) must be built by the owner: see `v3/eval/README.md`.
* `gunicorn` does not run on Windows; use `python v3/dev_server.py` locally (loopback only, never for deployment).

## Environment variables

| Variable | Used by |
|---|---|
| `MONGO_V3_URI` | everything (database name is always `maawa_v3`) |
| `MONGO_V3_READONLY_URI` | optional, public API reads |
| `V3_SECRET_KEY` | web session signing (required for `wsgi.py` / `dev_server.py`) |
| `V3_INSECURE_COOKIES=1` | local `http` only |
| `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | raw storage (else `V3_RAW_DIR`, default `~/maawa-raw`, which must be outside any git repository) |
| `RELIEFWEB_APPNAME` | ReliefWeb adapter (registered appname required) |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL` | AI layer (optional) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | email digest (optional) |

## Operating it

```bash
export PYTHONPATH=v3 MONGO_V3_URI=... V3_RAW_DIR=$HOME/maawa-raw
python -m maawa_v3 create-user you --role admin          # prompts for a password (min 12 characters)
python -m maawa_v3 discover                              # check sources, store new files privately
python -m maawa_v3 stage [--ai]                          # profile + validate; new schemas wait for a mapping
python -m maawa_v3 mapping-review                        # read-only: files waiting for a mapping, grouped by schema, with suggestions
python -m maawa_v3 confirm-suggested --source ID [--source ID2 ...]   # apply the suggestions you reviewed, then validate
python -m maawa_v3 dismiss --source ID --keep-title REGEX             # reject waiting files of one source that do not match
python -m maawa_v3 publish-approved                                  # publish the newest release you already approved
python -m maawa_v3 status
V3_SECRET_KEY=... V3_INSECURE_COOKIES=1 python v3/dev_server.py       # local admin at /admin, public map at /v3/map
# deployment: V3_SECRET_KEY=... gunicorn --chdir v3 wsgi:app
```

Workflow: discover → **Inbox** (shows only files needing attention; "Show all" lists staged documents) → confirm mappings
(per file in the UI, or `confirm-suggested`) → **Build from validated files** (or **Rebuild from already-published data** after an
aggregation fix) → review the release page (rights, quality, diff, quarantine) → type the release id to **Approve** → **Publish**.
The public map shows the last *published* release; approving alone does not change it. **Rollback** is on the Releases page.
Publication is refused if any input or output changed after approval, or if a source's license no longer allows it.
