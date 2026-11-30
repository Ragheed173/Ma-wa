# Part 2 → Part 3 — Data handoff contract

## Storage conventions

Paths below are inside Spark containers under the host-mounted `/runtime`. Daily tables currently contain update batches, not materialized unique-key snapshots. Read the Parquet root (including partition discovery of `batch_id`), then select the row with highest batch ID per composite window key. Never sum multiple versions of the same window. The proposed MongoDB collections are not created by Part 2.

| Logical output | Current Parquet path | Latest rows in baseline | Proposed collection | Unique business key |
|---|---|---:|---|---|
| Daily demolitions | `/runtime/demolition_windows` | 863 | `daily_demolitions` | window_start, window_end, governorate |
| Daily protection | `/runtime/protection_windows` | 740 | `daily_protection` | window_start, window_end, camp_name |
| Monthly demolitions | `/runtime/analytics/monthly_demolitions` | 230 | `monthly_demolitions` | month, governorate |
| Monthly protection | `/runtime/analytics/monthly_protection` | 116 | `monthly_protection` | month, camp_name |
| Monthly regional context | `/runtime/analytics/monthly_regional_context` | 90 | `monthly_regional_context` | month, governorate |

The five logical outputs contain 2,039 baseline aggregate rows across different grains. They are not independent events. Only the three monthly outputs (436 rows) passed the dedicated duplicate-key and count validation. Daily output totals were checked by the streaming jobs; a separate daily key/null validation is recommended before loading MongoDB.

## Field definitions

Spark `Long` should map to BSON int64 or a lossless equivalent, `Timestamp` to UTC BSON Date, `String` to string, `Boolean` to bool. Preserve null values instead of converting missing observations to zero. Spark read-back schemas may mark all fields nullable; the business-key fields must be non-null for MongoDB loading and should be explicitly checked.

### Daily demolitions

| Field | Spark type | Meaning |
|---|---|---|
| window_start, window_end | Timestamp | UTC day interval, start inclusive and end exclusive |
| governorate | String | Source governorate name |
| incident_records | Long | Count of source demolition records |
| total_structures | Long | Sum of source-recorded structures |
| total_displaced | Long | Sum of source-recorded displaced values |
| batch_id | Partition column, inferred numeric | Update version; use to select latest, then remove or retain separately as provenance |

### Daily protection

| Field | Spark type | Meaning |
|---|---|---|
| window_start, window_end | Timestamp | UTC day interval |
| camp_name | String | Jenin Camp, Tulkarm Camp or Nur Shams Camp |
| protection_records | Long | Number of target-camp source records |
| total_destruction_reports | Long | Sum of reported destruction indicators |
| total_damage_reports | Long | Sum of reported damage indicators |
| unknown_destruction_records | Long | Count of records with null destruction indicator |
| batch_id | Partition column, inferred numeric | Update version |

### Monthly demolitions

`month` (String, YYYY-MM), `governorate` (String), `incident_records` (Long), `total_structures` (Long), `total_displaced` (Long).

### Monthly protection

`month` (String, YYYY-MM), `camp_name` (String), `protection_records` (Long), `destruction_reports` (Long), `damage_reports` (Long), `unknown_destruction_records` (Long).

### Monthly regional context

| Field | Type | Meaning |
|---|---|---|
| month | String | YYYY-MM calendar month |
| governorate | String | Jenin or Tulkarm |
| incident_records, total_structures, total_displaced | Long, nullable | Governorate-wide demolition-source metrics |
| protection_records, destruction_reports, damage_reports | Long, nullable | Protection-source indicators for selected camps mapped to that governorate |
| has_demolition_data | Boolean | Whether a matching monthly demolition row exists |
| has_protection_data | Boolean | Whether a matching monthly protection row exists |

The two sources have different coverage. A governorate-wide demolition total must not be labelled as a camp-specific total. This join is contextual, not record-level linkage. Missing rows are not proof of no incidents. Months absent from both sources are not materialized by the full outer join. Protection indicators are not counts of affected buildings or people.

## MongoDB implementation recommendations (pending)

Create unique compound indexes on the business keys above after validation. For streaming update-mode outputs, use replacement or `$set` upserts of cumulative window totals, not `$inc` (which would double count replays or repeated updates). Preserve batch/checkpoint lineage if using batch IDs to guard updates: IDs are scoped to a query/checkpoint, not globally monotonic after resets. Coordinate any reset with its output sink. Validate partial failures and restart behavior before claiming delivery guarantees. Use batch queries over MongoDB and reconcile counts/totals against this baseline before exposing API results.

## Frozen baseline acceptance checks

- Demolitions: 1,117 records, 3,588 structures, 6,384 recorded displaced across monthly rows.
- Target protection: Jenin Camp (400 records, 2 destruction, 155 damage), Nur Shams Camp (340, 2, 136), Tulkarm Camp (324, 0, 112). Total: 1,064 / 4 / 403. Unknown destruction records: 0 in all three camps.
- Monthly row counts: 230, 116, 90, with zero duplicate composite keys in the observed validation.
- Regional source-presence flags matched non-null source record counts in the observed test.

## Inputs for probabilistic algorithms

Use original cleaned CSV/JSONL under `data/cleaned/` or the equivalent Kafka records where appropriate; see `data_dictionary.md` for source fields. Candidate MinHash LSH matches between demolition descriptions and OCHA report paragraphs need independent date/location review and a labelled evaluation subset; report_date is publication time. No confirmed match labels have been established. Keep IDMC Recommended figure and Triangulation roles separate; do not add them to OCHA totals. Evaluate chosen probabilistic methods against exact computation, including error, memory and runtime. Integration into the final pipeline is pending.
