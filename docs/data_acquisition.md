# Source acquisition and frozen baseline

Ma’wa uses three tabular source files and nine cached OCHA HTML reports. `scripts/download_data.py` downloads missing files from the URLs recorded in [sources.md](sources.md), checks expected spreadsheet/CSV headers and report headings, and records SHA-256 hashes in an acquisition manifest under the ignored `data/raw/` directory. It never overwrites existing input files. It requires the project's Python dependencies; it does not start Kafka or Spark, clean data, or modify MongoDB.

## Existing historical environment

From the repository root (Windows Git Bash):

```bash
source .venv/Scripts/activate
python scripts/download_data.py --verify-only
```

All twelve inputs should pass. Preserve the generated `acquisition_manifest_*.json` with your frozen snapshot. It records the bytes actually checked, not a claim that these are the original publisher's historical version. If a cached report is absent, inspect the source and restore the original cached file if available before verifying the baseline.

## Fresh checkout

Review source-specific permissions and access conditions before downloading or sharing. The scripts do not grant rights to redistribute data. If a source requires login or is unavailable, obtain the permitted file manually and save it at the documented path; do not circumvent access controls.

```bash
python -m venv .venv
source .venv/Scripts/activate # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/download_data.py
python preprocessing/clean_demolitions.py
python preprocessing/clean_protection.py
python preprocessing/clean_idmc.py
python preprocessing/collect_ocha_reports.py
python preprocessing/validate_data.py
```

Use a separate fresh checkout for new downloads so the existing frozen dataset, cleaned outputs and runtime state are not replaced. The validator expects 1,117 demolition rows, 2,781 protection rows, 442 IDMC rows and 129 report blocks (4,469 total), with the other documented baseline assertions. Stop if validation fails. Upstream files may have changed or been withdrawn; a row-count pass alone does not prove byte identity. A downloaded snapshot is not automatically the historical baseline.

If you have the manifest from the verified historical raw inputs, require exact hashes on acquisition:

```bash
python scripts/download_data.py --expect-manifest /path/to/frozen_manifest.json
```

For an isolated download test, use `--output /path/to/empty/raw`; this does not redirect the existing preprocessing scripts. Move only validated, permitted files into a separate fresh checkout's `data/raw/` before running preprocessing. Do not replay the main Kafka topics or remove checkpoints/volumes to test the downloader.

The script validates format/required headers, not the contents of every record, source authenticity beyond HTTPS, license rights, or completeness. The full data validator and project acceptance tests remain necessary. No third-party dataset is bundled in this patch. The campaign-hosted demolition workbook is the historical project's documented source; the official OCHA reference is https://www.ochaopt.org/data/demolition. Refer to [sources.md](sources.md) for attribution and unresolved terms.
