# Part 2 — Local performance benchmark

## Method

`performance_benchmark.scala` measures the wall-clock time from building a bounded Kafka read to collecting a monthly governorate aggregation over 1,117 demolition records. The measured interval includes Kafka access, JSON parsing, aggregation and result collection, but excludes the subsequent correctness assertions and CSV writing. AQE is disabled for this benchmark. Executor memory is 1 GiB; the worker is configured with two cores and 2 GiB. The main topic has three Kafka partitions. Shuffle partitions (2, 4, 8) are a separate configuration parameter.

For each of six configurations: one unmeasured warm-up and three measured runs (18 timed runs, six warm-ups). Each timed run validates 230 output rows, 1,117 source records, 3,588 structures and 6,384 recorded displaced. All configurations reported PASS. The observed two-core runs were executed first in an already-used Spark session; the one-core runs followed in a newly started shell. Results were supplied from local execution on 30 November 2026.

## Measured results

Times are in seconds. Throughput is input records / median duration, not an independently measured peak capacity.

| Cores | Shuffle partitions | Run 1 | Run 2 | Run 3 | Mean | Median | Records/s |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2 | 2.116346 | 2.110308 | 2.067582 | 2.098079 | 2.110308 | 529.31 |
| 1 | 4 | 1.874746 | 1.907216 | 1.875498 | 1.885820 | 1.875498 | 595.58 |
| 1 | 8 | 1.891986 | 1.851849 | 1.846469 | 1.863435 | 1.851849 | 603.18 |
| 2 | 2 | 1.297472 | 1.289541 | 1.237253 | 1.274755 | 1.289541 | 866.20 |
| 2 | 4 | 1.223441 | 1.287322 | 1.285559 | 1.265441 | 1.285559 | 868.88 |
| 2 | 8 | 1.239749 | 1.226973 | 1.229018 | 1.231913 | 1.229018 | 908.86 |

## Speedup

Speedup = one-core median / two-core median at the same shuffle partition count.

| Shuffle partitions | Speedup | Time reduction |
|---:|---:|---:|
| 2 | 1.64x | 38.9% |
| 4 | 1.46x | 31.5% |
| 8 | 1.51x | 33.6% |

Best observed configuration: two cores and eight shuffle partitions, median 1.2290 s and 908.86 records/s. Relative to the slowest observed configuration (one core, two shuffle partitions), speedup was approximately 1.72x and median time decreased by 41.8%. This comparison changes two parameters, so it cannot isolate the effect of either one.

## Limitations

This is a small, local batch benchmark on a single physical host, with only three timed repetitions per configuration. Session history, JVM warm-up, caching outside Spark, background workload and fixed experiment order can confound comparisons. No statistical significance, peak capacity, multi-node scaling, or streaming-optimal shuffle setting is established. A stronger follow-up would use fresh sessions for both core settings, balanced experiment order, more repetitions and controlled data-size scaling. The final course requirement to evaluate probabilistic algorithms against exact computation (error, memory, runtime) is separate and remains pending.

The generated CSV files are under `runtime/benchmark/cores_1/` and `runtime/benchmark/cores_2/`. Runtime output is excluded from Git.
