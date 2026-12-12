# Part 5 thematic refresh (private candidate staging)

Run from repository root with the existing Python environment. Depends on `scripts/part5_stage.py` and the unchanged 2,781-ID protection baseline. Use `--previous` to point to the reviewed normalized snapshot, not raw input. `--out` must be outside the repository. The stage downloader uses its existing pinned resource URLs; if upstream replaces them, review the new resource before changing configuration. Authorized manual XLSX input may be supplied with `--manual-dir` (same filenames as the staging script). No automatic challenge bypass.

```bash
python -m unittest discover -s tests -p test_part5_refresh.py -v
python scripts/part5_refresh.py --previous "$HOME/Maawa-Research/part5/20261210T231754Z-c93903f4/normalized-99d8363e" --out "$HOME/Maawa-Research/part5-refresh"
```

Every invocation creates a separate private run. It checks the previous and candidate snapshots against the same baseline hash, verifies ID uniqueness and membership, detects new IDs, missing IDs, and changes to date, region, camp, themes and source-row count. Missing IDs are not confirmed deletions. A successful run writes `refresh_summary.json` and private `changes.json`, plus the original staging provenance and candidate normalized data. `no_normalized_changes` means no changes in compared normalized fields, not byte-identical upstream files. `review_required` means differences need a human review. A conflict, missing source, hash mismatch, or invalid schema fails closed. Never publish private output or commit it. Rerun with the same `--previous` until a candidate is separately approved; this script never advances the reference automatically.

Only Insecurity Insight thematic acquisition is automated here. OCHA's existing five-date extractor and UNOSAT's manually verified product are intentionally frozen. New OCHA dates need discovery and section review; new UNOSAT products need manual interpretation and provenance verification. The frozen batch/streaming/storage assertions are not generic incremental processors. A changed snapshot needs new acceptance counts and a separate rebuild after permission/scope review. No cron/Task Scheduler is installed by this package; this is a repeatable one-shot job suitable for scheduling externally after review. The included tests use synthetic data, not publisher files. No credentials needed.
