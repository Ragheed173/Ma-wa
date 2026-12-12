# Part 5: expanded probabilistic algorithm evaluation

Private research experiment. Uses the validated batch output and frozen cleaned inputs. No Kafka, Atlas, MongoDB or V1 writes. OCHA candidates require manual scope review and permission before publication. A candidate is not a confirmed incident link. No raw text or binary sketches should be committed.

Run on Spark 3.5.10 from the existing shell configured with `spark.maawa.part5.path=/runtime/part5/batch-b6c0666ea2ee`. Copy `spark/part5_algorithms.scala` to `/tmp/part5_algorithms.scala` in spark-master from a separate host terminal. Then at `scala>`:

```scala
spark.conf.set("spark.maawa.part5.algorithmRunId", "algorithms01")
:load /tmp/part5_algorithms.scala
```

Use a fresh algorithm run ID if the run fails. Do not use or publish incomplete outputs; `_PART5_ALGORITHMS_PASSED` marks a finished run. Each Parquet output is written with error-if-exists and count-checked. Sketch serialization round trips are checked separately.

## Methodology

- Same Unicode lowercase, non-letter/non-number splitting and within-document unique token sets as V1. 1,113 valid demolition descriptions, 129 baseline report texts, 64 additional candidates, 193 combined. Thematic records have no descriptions and are not inputs.
- MinHash: binary CountVectorizer fitted separately per corpus (full vocabulary required), 16 hash tables, seed 42, Jaccard threshold 0.30. Exact cross-join is the reference; V1 must have 13 exact pairs. V2 match count, recall and other metrics are measured, not predetermined. Possible pairs: 143,577 and 214,809. Publication lag is not evidence of a real incident match. Candidate scores are checked against exact Jaccard on true positives.
- CMS: epsilon 0.0015, confidence 0.99, seed 42. Demolitions-only scope reproduces V1 input; combined_v1 and combined_v2 give a like-for-like comparison of corpus expansion. Counts are document frequencies, not incident frequency. Report actual error, bound violations, and serialized size; do not assume all errors satisfy a probabilistic bound. Exact payload is modeled as count header, length-prefixed UTF-8 token, and 8-byte count.
- HLL: lgK=14. Demolition, baseline/expanded report, baseline/expanded combined scopes; union test on demolition and expanded reports. Cardinality is unique tokens. Exact payload is a modeled length-prefixed token set. Union estimates can differ from a directly built sketch.
- Timing is a single observed run, not a controlled benchmark; cache state and vocabulary change can affect comparisons. No universal speedup or accuracy claim.

Outputs under `/runtime/part5/<batch-id>/algorithms-<algorithm-run-id>/`: scoped MinHash metrics, matches, exact matches, missed and false positives; CMS metrics/frequencies/domain frequencies/sketch; HLL metrics/sketches/merged metrics. These are local Parquet, not MongoDB. Scope names distinguish different input corpora. Review metrics before designing the storage contract.
