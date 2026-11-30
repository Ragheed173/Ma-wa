# Part 1 — discussion guide

1. Why preprocess? Normalize heterogeneous source fields, preserve provenance and catch invalid records before streaming.
2. Why CSV and JSONL? CSV supports tabular analysis; each JSONL line can become one Kafka message with explicit nulls and booleans.
3. Why retain missing GPS? Dropping records would introduce severe coverage loss; missing coordinates remain unknown.
4. Why not add IDMC and OCHA figures? Their definitions, coverage, roles and reporting windows may overlap. They are separate measures.
5. What does a unique record ID mean? It identifies a source record, not necessarily a unique real-world incident.
6. What did validation check? Schema, types, dates, unique IDs, format consistency, baseline counts and selected business rules.
7. Why separate publication and event dates? Reports may describe earlier incidents; publication date cannot directly replace incident date.
8. What is the next stage? Kafka historical replay, Spark SQL/Structured Streaming, and probabilistic algorithms with explicitly evaluated linkage candidates.
9. Are 129 text blocks 129 matches? No. They are unlabelled candidates requiring independent review.
10. Is this live or large-scale data? Historical small-scale replay. Throughput experiments should clearly disclose simulation and preserve the distinction between test traffic and real evidence.
