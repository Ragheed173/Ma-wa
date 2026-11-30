# Data quality report — baseline snapshot

Evidence: successful local terminal outputs supplied by the team for all four cleaning/collection steps and `validate_data.py`. The generated machine-readable report is `docs/data_validation.json`; these notes are not a substitute for it.

| Dataset | Input | Output | Columns | Validation |
|---|---:|---:|---:|---|
| Demolitions | 1117 records | 1117 | 11 | PASS |
| Protection | 7736 records | 2781 | 10 | PASS |
| IDMC | 442 records | 442 | 23 | PASS |
| OCHA updates | 9 reports | 129 blocks | 7 | PASS |

Total output: 4,469 records/blocks, not unique real-world incidents. Validator checked schemas, CSV/JSONL consistency, unique source-specific IDs, date formats, null counts, types and source-specific rules. IDMC and protection data remain distinct from demolition measures.

## Observed quality and transformations

- Demolitions: 3,588 structures; 6,384 recorded displaced persons (1,844 men, 1,788 women, 2,752 children). The demographic sum matches the recorded total. 1,109 GPS values and 4 descriptions are missing, retained as null. Exact duplicate removal and content-derived record IDs are used.
- Protection: 2,659 West Bank and 122 East Jerusalem records retained (4,955 rows outside the selected region labels excluded). Missing camp names: 16; event contexts: 11; destruction indicators: 11. Negative destruction values were treated as unknown, not zero. Damage indicators have no missing values in the retained snapshot.
- IDMC: 108 Recommended figure and 334 Triangulation rows. All 23 selected output fields are populated in this snapshot. Ten location fields mention a camp; six mention a target camp under the implemented regular expression. A mention is not an exclusive camp assignment. No combined sum is reported.
- OCHA updates: 129 text blocks extracted from nine HTML pages. Text is keyword-filtered and duplicates within a report removed. No gold-standard match labels, precision, recall or confirmed pairs are available yet.

| Camp | Protection records | Destruction indicator sum | Damage indicator sum |
|---|---:|---:|---:|
| Jenin Camp | 400 | 2 | 155 |
| Nur Shams Camp | 340 | 2 | 136 |
| Tulkarm Camp | 324 | 0 | 112 |

These indicators are not counts of demolished buildings or displaced persons. Unknown indicators are not evidence of no damage.

## Limitations and safeguards

The snapshot is small; stress testing must be explicitly described as replay/simulation. Missing coordinates preclude reliable incident-level mapping for most demolition rows. Geographical labels differ by source; do not infer exact camp-level displacement from governorate totals. Displacement estimates can overlap across records, time windows and sources; do not present sums as deduplicated people. IDMC roles must remain separate. OCHA publication dates may differ from incident dates, and keyword extraction may include summaries or unrelated content. Manual adjudication is necessary for linkage evaluation. Source permissions must be checked before redistribution.
