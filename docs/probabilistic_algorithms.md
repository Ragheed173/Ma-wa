# Part 3 — Probabilistic algorithms and evaluation

Ma'wa | Big Data Engineering | Fall 2026/27 | Historical snapshot validated 2026-12-02.

## Data and methodology

Use cleaned demolition descriptions and OCHA report paragraphs, not Protection descriptions. Lowercase Unicode words, split on non-letter/non-number characters, remove empty tokens and deduplicate within each document; no stemming or stopword removal. 1,113 demolition descriptions (four missing excluded), 129 paragraphs, 143,577 cross-source pairs. Shared binary vocabulary: 4,981 terms. Exact Jaccard = intersection/union. Report dates are publication dates; textual similarity is not proof of a common incident.

## MinHash LSH

Spark ML CountVectorizer (binary) and MinHashLSH. Selected 16 hash tables, seed 42, Jaccard similarity >= 0.30. Exact threshold baseline: 13 pairs; retrieved 13, TP 13, FP 0, FN 0, TN 143,564; precision, recall and F1 = 1 relative to the exact threshold, not human labels. Maximum score difference 5.55e-17. Eleven candidates have nonnegative publication lag, two negative; all remain `unverified`. For seed 42, 117,733 collision candidates (18.00% reduction), 158,976 bytes of primitive signature payload (not total index/heap). Tuning used 1,2,4,8,16,32 tables, seeds 42/43/44, thresholds .20/.30/.40. At .30, 16 was the smallest tested configuration with recall 1 for all three seeds. At .20, mean recall for 16 tables was .99383. Mean seed-median retrieval at .20: 1.414 s versus exact 3.686 s; this excludes shared vector preparation and fit and must not be presented as end-to-end speedup.

## Count-Min Sketch

Document frequency counts each term at most once per demolition description. 112,665 entries, 4,496 distinct terms. Selected epsilon .0015, confidence .99, seed 42, width 1334, depth 7. Tuning examined epsilon .01, .005, .0025, .002, .0015, .001, .0005, .0001. The selection favors ten domain terms while remaining smaller than the estimated exact payload. MAE 3.16615, max error 56, 986 exact estimates, no observed bound violations (bound 168.913). Mean relative error across all terms 156.28%, across the ten domain terms 1.73%. Serialized CMS 74,780 B vs modeled exact payload 83,956 B; exact median .113660 s, CMS build .029804 s, query .000548 s. Estimates are upper estimates, not actual document counts. Errors on rare terms remain substantial; do not use CMS as authoritative humanitarian counts.

| Term | Exact | Estimated |
|---|---:|---:|
| demolition | 917 | 924 |
| demolished | 907 | 909 |
| palestinian | 490 | 492 |
| displaced | 457 | 461 |
| structures | 456 | 466 |
| house | 395 | 396 |
| camp | 63 | 63 |
| jenin | 55 | 56 |
| tulkarm | 41 | 42 |
| shams | 12 | 13 |

## HyperLogLog

Spark SQL DataSketches HLL (`hll_sketch_agg`, `hll_sketch_estimate`, `hll_union_agg`); tested lgK 8,10,12,14,16; selected 14. 

| Scope | Exact | Estimate | Relative error | Serialized bytes |
|---|---:|---:|---:|---:|
| demolitions | 4496 | 4512 | .3559% | 16424 |
| ocha_reports | 1926 | 1930 | .2077% | 16424 |
| combined | 4981 | 4981 | 0% | 16424 |

Direct and merged combined estimate both 4981. Zero observed error does not guarantee exactness on other inputs. Combined exact modeled payload 53,168 B, ratio 3.24; exact median .097479 s, HLL median .059246 s. Counts refer to unique tokens, not people or incidents. Final evaluation rebuilt and decoded CMS, checked exact MinHash pairs, and validated HLL serialized/merged estimates.

## Synthetic scalability

Fixed local cluster resources, cached inputs, one warm-up and three measured runs; medians below. Synthetic data were not added to project statistics.

| Entries | Distinct | CMS MAE | CMS MRE | CMS exact/serialized B | Exact/build/query s | HLL estimate | HLL error | HLL exact/serialized B | Exact/HLL s |
|---:|---:|---:|---:|---|---|---:|---:|---|---|
| 10000 | 1000 | .075 | 1.32% | 24894/74780 | .10298/.03852/.000098 | 1000 | 0% | 16894/8204 | .09379/.06929 |
| 100000 | 10000 | 23.685 | 430.23% | 258894/74780 | .09829/.03595/.000740 | 9917 | .83% | 178894/16424 | .11579/.08060 |
| 500000 | 50000 | 237.8363 | 4325.70% | 1338894/74780 | .17092/.05176/.004133 | 49415 | 1.17% | 938894/16424 | .16081/.09331 |

CMS had no bound violations, but relative error rose substantially. HLL largest workload: 57.17x smaller modeled payload and 1.72x faster measured time. 

| Documents per side | Possible pairs | True/retrieved pairs | Precision/recall | Collision candidates | Reduction | Exact/LSH median s |
|---:|---:|---:|---|---:|---:|---|
| 100 | 10000 | 100/100 | 1/1 | 9697 | 3.03% | .11902/.25838 |
| 300 | 90000 | 300/300 | 1/1 | 86982 | 3.35% | .15725/.36522 |
| 1000 | 1000000 | 1000/1000 | 1/1 | 963864 | 3.61% | .95027/1.09472 |

MinHash was slower in all three synthetic workloads, with very high collision rates. No universal speedup claim. Storage comparisons are serialized sketches vs modeled exact payloads, not measured JVM heap or total database size. Local single-worker tests do not establish multi-node scaling.

## Outputs

`runtime/algorithms/{exact_jaccard,minhash_lsh,count_min_sketch,hyperloglog,tuning,final,scalability}`. Final manifest lists ten datasets; MongoDB stores those datasets and manifest, not the full exact pair matrix or the synthetic runs. Runtime files are generated locally.
