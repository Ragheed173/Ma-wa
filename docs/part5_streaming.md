# Part 5 — Isolated thematic replay and streaming verification

This experiment uses the already accepted Part 5 batch snapshot. It replays only the 3,028 distinct Insecurity Insight publisher IDs absent from the frozen Protection baseline. It does not represent verified unique incidents or live reports. UNOSAT assessments and OCHA publications are deliberately excluded because their dates and grains differ. The source terms and redistribution permissions remain under review; keep inputs and outputs local.

## Procedure

1. Complete the existing Part 5 batch run. Stop any previous Spark shell to free executor resources.
2. Use a fresh run ID, e.g. `thematic01`. Run `bash kafka/create_part5_topic.sh thematic01`. One partition is intentional for chronological ordering. Never reuse a topic after a partial or complete producer run. The offset guard is not a distributed lock; only one producer may write to this topic.
3. Run `python kafka/part5_producer.py --batch-id batch-b6c0666ea2ee --run-id thematic01`. Wait for `PART5_REPLAY_PASSED` before starting Spark. The script checks the copied input hash, validates the frozen 3,300 thematic rows, excludes 272 baseline IDs, sorts by date and ID, and confirms all 3,028 acknowledgements and contiguous offsets.
4. Copy `spark/part5_streaming.scala` into the Spark master container and launch spark-shell with the Kafka connector for Spark 3.5.10/Scala 2.12, using `spark.maawa.part5.path=/runtime/part5/batch-b6c0666ea2ee` and `spark.maawa.part5.streamRunId=thematic01` as configuration options. Load the script once.
5. Check the final `PART5_STREAMING_PASSED` marker. The query processes the preloaded historical backlog with AvailableNow, UTC event time, daily windows, 30-day watermark, update-mode foreachBatch and its own checkpoint. The bounded progress history is sufficient for this small fixed replay (250 offsets per trigger); it is not a lifetime counter.
6. Outputs live in `runtime/part5/stream-thematic01/`. Each update batch has its own Parquet directory. Latest batch per day/region is selected for exact daily and monthly comparison. A second query using the same checkpoint should process zero new input and preserve the same daily totals. No writes to MongoDB, V1 topics or the hosted site.

## Limitations

This is a fixed historical replay, not live incremental ingestion or a late-event stress test. It relies on one writer, one partition, validated unique source IDs and chronological order. The stream counts input records, not arbitrary deduplicated deliveries. The count reconciliation does not independently verify all payload fields or per-ID equality. Local batch-path replacement is not a general transactional exactly-once guarantee. A failed run may leave partial outputs; retain them for diagnosis and use a fresh topic/checkpoint/run ID. Do not commit runtime data or source documents. Future out-of-order arrivals and revisions need a separately designed ingestion/backfill strategy.
