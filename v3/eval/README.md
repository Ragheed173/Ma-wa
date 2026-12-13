# AI evaluation sets (to be built by you)

The AI layer is only shown to reviewers if it measures well on **your** labeled data. This folder is where the sets go.
Nothing here is real data; the unit tests use synthetic fixtures only.

## Column mapping set (target: 30 datasets)
One JSON file per dataset: `{"source_id": "...", "columns": ["..."], "samples": {...}, "expected": {"col": "target"}}`.
Include every Wave 1 source, plus Wave 2 sources as they are added, plus a few deliberately renamed/unknown schemas.
Run `maawa_v3.ai.evaluate.evaluate_mapping(cases, predictions)`. Target: field-level top-1 accuracy >= 90%
before AI suggestions are enabled for reviewers; otherwise keep them off.

## Report extraction set (target: 50 reports, Arabic and English)
For each report: the text and the facts a careful person would extract: `[("date","2026-03-12"), ("count","14"), ("location","Jenin")]`.
Run `evaluate_extraction(expected, got)` per report and average. Every accepted fact already carries a verified quote.

Only use documents whose source license is `cleared` for external LLM calls.
