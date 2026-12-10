# Part 5.4 — OCHA narrative staging

Run from the repository root with the existing Python environment:

```bash
python -m unittest discover -s tests -p test_part5_ocha.py -v
python scripts/part5_ocha.py --run "$HOME/Maawa-Research/part5/ocha-2_jwrz1p"
```

Inputs: the five saved HTML pages and their `provenance.json` from the November 5, 13, 18, 26 and December 3, 2026 collection. A baseline JSONL from `data/cleaned/ocha_reports_clean.jsonl` is required. Each source URL, date, file size and SHA-256 must match the manifest. Output goes to a fresh normalized subdirectory outside Git. No Kafka, database, or original cleaned files are modified.

The extractor uses matching report title/date, the West Bank heading, section boundaries and a keyword filter equivalent to the historical collector. Paragraph/list blocks of at least 12 words containing demolition, destruction, damage, displacement or uninhabitable word forms are candidates. Exact normalized text duplicates are consolidated with their occurrence provenance retained. Exact baseline text overlaps are flagged and excluded from the additional-candidates file. No fuzzy duplicate or cross-source event identity is inferred. The first publication date is not an incident date. Some text in the West Bank section may reference other places; manually review candidates and heading boundaries before use. Only five reports are sampled. No completeness claim or permission to republish full text is established.

The tests use synthetic HTML structures, not the five downloaded snapshots. If boundaries or title checks fail, inspect the saved page before changing extraction logic.
