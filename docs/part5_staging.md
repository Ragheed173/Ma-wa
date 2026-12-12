# Part 5 — Isolated thematic data research (Phase 1)

This experimental work does not change the submitted Ma'wa snapshot (4,469 source records / 6,579 analytical documents), the original Kafka topics, checkpoints, MongoDB, or Render. Keep it on a separate branch; do not merge until the submission is secured and permissions are checked.

## Scope

Start with three Insecurity Insight thematic XLSX files: food systems, water systems, health care. URLs and resource IDs come from the supplied 8 and 11 December 2026 research catalogues. Fresh network availability, license terms, and current row counts must be verified separately. The reported reference counts (West Bank plus East Jerusalem) were 1,439, 582 and 1,287 respectively; they are not hard-coded assertions and may change.

## Run in Git Bash

From the existing Ma'wa repository with its Python environment active:

```bash
python -m unittest discover -s tests -p test_part5_stage.py -v
python scripts/part5_stage.py fetch --out "$HOME/Maawa-Research/part5"
```

Each run writes a new external timestamped directory with a random suffix. A manifest records source URLs, acquisition method, retrieval timestamp, file size, SHA-256 and structural checks. No previous run is overwritten. A failure leaves the successful sources intact and exits nonzero. A 202 response is not bypassed. If an authorized manual download is available, rename the three files to `ii_food.xlsx`, `ii_water.xlsx`, `ii_health.xlsx`; put them in a separate directory (you can also copy previously successful files there). Start a new run with `--manual-dir PATH`. Missing manual inputs are attempted from the documented source URLs; manually supplied files are not asserted to have verified network provenance.

Only after all three pass, use the exact run directory printed by the command:

```bash
python scripts/part5_stage.py normalize --run "$HOME/Maawa-Research/part5/REPLACE_WITH_RUN_ID"
```

By default the script requires the frozen `data/cleaned/protection_clean.csv` with 2,781 distinct source IDs, and records its SHA-256. It verifies all staged file hashes, then filters exactly West Bank/East Jerusalem, groups by SiND source ID, preserves all thematic memberships and flags overlap with the baseline. It does not match events across other publishers. Conflicting dates/regions go to quarantine; conflicting camp labels become null and are recorded. Missing dates/IDs in scoped rows or unexpected schemas stop validation; review any changed source format rather than weakening checks. Each normalization writes a separate output directory containing `summary.json`, `ii_events.jsonl`, `ii_conflicts.jsonl`, `ii_quarantine.jsonl`. Outputs may contain sensitive source identifiers; share only the aggregate summary for review, not raw files or individual records. Counts absent from the protection baseline are not verified newly occurring or unique humanitarian incidents. Theme counts overlap. No precise coordinates are inferred.

## Test evidence

Five local unit tests passed on synthetic workbook fixtures (manual acquisition, scoped filtering, ID deduplication, overlap, date conflict quarantine, tamper rejection, missing baseline, invalid file/schema and repository output rejection). The actual previously provided Protection in Danger workbook was parsed separately: 7,736 raw rows, 2,781 scoped distinct IDs, 2020-12-31 through 2026-10-26. This does not establish the current thematic XLSX schemas or network success. Live downloads and actual thematic normalization remain to be executed. No dependencies beyond the project's Python environment are needed.

## Next phase gate

Review summary, source licensing, conflicts, date coverage, missing values and source overlap. Only then design separate versioned Spark batch outputs and new Kafka topics for incremental inputs. Historical backfill must not be inserted into existing watermarked queries. UNOSAT camp-date severity counts, OCHA weekly report text, population and regional aggregates require independent source/grain-specific validation; none are integrated in this phase. Do not add theme incident counts to baseline demolition/displacement counts or treat unverified linkage as ground truth.
