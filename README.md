# Ma’wa — Part 1: Data Engineering

Big Data Engineering (10672333), An-Najah National University — Fall 2026  
Instructor: Dr. Hamed Abdelhaq  
Team: Ragheed Kamal, Ibrahim Aqqal, Fathi Abdat

## Objective
Prepare traceable, validated historical records for a Kafka/Spark pipeline that studies demolition-related displacement in the West Bank, with a case study of Jenin, Tulkarm and Nur Shams camps. This is historical replay, not a live reporting system. Source record identifiers are not cross-source incident identities.

## Inputs
Place the files in `data/raw/` using these exact names. Download sources and check usage/redistribution permissions before sharing data. See `docs/sources.md`.

- `demolition-data.xlsx`
- `protection-data.xlsx`
- `idmc-events.csv`
- `ocha_reports/ocha_NUMBER.html` (optional cached official pages; collector fetches missing pages)

## Environment and execution (Windows Git Bash)
Run from the project root. The project was successfully run in the team's local virtual environment. Install the dependencies from its `requirements.txt`.

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python preprocessing/clean_demolitions.py
python preprocessing/clean_protection.py
python preprocessing/clean_idmc.py
python preprocessing/collect_ocha_reports.py
python preprocessing/validate_data.py
```

The report collector reuses cached HTML by default; `--refresh` downloads again. The validator intentionally checks the frozen baseline (4,469 rows); changes to upstream data require review and a new baseline, not silently changing expected counts.

## Outputs
Each stem has `.csv` and `.jsonl` versions under `data/cleaned/`:

| Stem | Records | Purpose |
|---|---:|---|
| demolitions_clean | 1117 | Recorded demolition and displacement measures |
| protection_clean | 2781 | West Bank and East Jerusalem protection context |
| idmc_clean | 442 | Separate displacement estimates and source roles |
| ocha_reports_clean | 129 | Unlabelled text candidates from nine reports |

`docs/data_validation.json` is produced by the validator. `docs/data_dictionary.md` defines the output contract. `docs/data_quality_report.md` describes the reported validation results and limitations.

## Handoff to Part 2
Use JSONL for one-message-per-record Kafka ingestion and CSV for batch analysis. Keep source and record ID; use separate schemas per dataset. Report paragraphs use publication dates, not event dates. Match candidates using text and independently checked time/location evidence. Never add IDMC estimates to demolition totals or use camp protection records as displaced-person counts. No confirmed linkage labels have been established at this stage.

## Contribution record
The team must document actual contributions and review responsibilities accurately before submission. No authorship or individual work completion is asserted by this README.
