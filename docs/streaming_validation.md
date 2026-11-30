# Part 2 — Streaming validation

Observed local test results, 30 November 2026. The tests below demonstrate specific behaviors under the tested input and configuration; they do not establish production-grade guarantees.

## Historical input

Original full producer replay: 4,469 acknowledged messages, 21.26 s, reported 210.20 messages/s at 100 historical days/s. Spark batch connectivity test confirmed counts and unique record keys within each topic: demolitions 1,117; protection 2,781; displacement 442; reports 129.

## Stateful historical processing

| Metric | Demolitions | Protection |
|---|---:|---:|
| Kafka input rows | 1117 | 2781 |
| Target records after filtering | 1117 | 1064 |
| Daily windows written | 863 | 740 |
| Data micro-batch processed rows/s | 137.26 | 633.34 |
| State rows before watermark cleanup | 863 | 740 |
| State rows after cleanup | 37 | 9 |
| State memory before (bytes) | 197688 | 169360 |
| State memory after (bytes) | 218256 | 182384 |
| Watermark after cleanup (UTC) | 2026-05-24 | 2026-08-29 |
| Dropped by watermark | 0 | 0 |

Both jobs reported PASS and their totals matched batch results. Demolitions: 1,117 records, 3,588 structures, 6,384 recorded displaced. Protection: 1,064 records, 4 destruction indicators, 403 damage indicators; 0 unknown destruction indicator values in the selected records. These indicators are not building counts.

The state row count decreased by approximately 95.7% and 98.8%, respectively. Reported state memory nevertheless increased in both measurements; the state-row reduction must not be presented as an equivalent memory saving. Throughput figures are not a fair head-to-head comparison of different queries and inputs.

## Synthetic watermark and recovery test

`test_watermark.scala` uses an isolated single-partition topic and unique checkpoint. One-day event-time windows, 30-day allowed lateness, update mode.

| Phase | Input | Observed behavior |
|---|---|---|
| Initial event | 2025-01-10 | count = 1 |
| Advance watermark | 2025-03-10, 2025-03-20 | both accepted; watermark advances to 2025-02-18 |
| Late events | 2025-03-10, 2025-01-10 | March window becomes 2; January event dropped |
| Restart from same checkpoint | no new events | 0 input rows reprocessed |

Observed: five synthetic events sent, four accepted, one dropped; Watermark Test and Checkpoint Recovery both PASS. The recovery test checks restart after normal completion, not an abrupt failure or host loss.

## Live demonstration

The initial demo processed 60 real historical records through five nonempty micro-batches (7, 14, 15, 15, 9); zero watermark drops. A daily Hebron window for 2024-07-08 changed from one to three records across batches, demonstrating stateful updates.

The revised demo uses run-specific topics and checkpoints. Run `demo02` used `maawa.demo.demolitions.demo02` and `/runtime/checkpoints/live_demo_demo02`. It acknowledged 60 messages; Spark reported 60 input rows, zero watermark drops, and the query was stopped. Re-running its producer with the same run ID was blocked at offset 60. The run used two executor cores and eight shuffle partitions, five-second processing-time trigger, and a maximum of 15 Kafka offsets per trigger. A batch took 5,994 ms, exceeding the 5,000 ms trigger interval. No records were dropped in this run; the interval is a scheduling target, not a latency guarantee.

## Replay guard

A subsequent attempt to replay the main topics was rejected, with end offsets:

| Topic | Partition 0 | Partition 1 | Partition 2 | Sum |
|---|---:|---:|---:|---:|
| demolitions | 381 | 356 | 380 | 1117 |
| displacement | 156 | 150 | 136 | 442 |
| protection | 913 | 908 | 960 | 2781 |
| reports | 43 | 42 | 44 | 129 |

The guard checks for nonzero end offsets before ingestion. The initial topics had zero offsets and the prior batch test independently verified counts. In general, end offsets are not counts of currently retained messages. The guard prevents accidental sequential replays but does not provide a distributed lock, partial-ingestion recovery or cross-session exactly-once guarantees. The changed main producer was syntax-checked and its rejection path tested; a new successful full run on empty topics has not yet been tested after the changes.

## Final validation boundaries

The Parquet sink is local and the console sink is for demonstration. The final MongoDB sink, end-to-end dashboard, fresh-environment reproduction and crash recovery are not validated by these tests. `recentProgress` metrics are bounded recent history, not durable cumulative counters.
