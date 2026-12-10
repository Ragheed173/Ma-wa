# Part 5.3 — UNOSAT camp damage assessments (isolated research)

Source: [UNOSAT product 4242](https://unosat.org/products/4242), report dated 23 February 2026. Manually transcribed measurements from PDF pages 5 (Jenin), 7 (Nur Shams), and 9 (Tulkarm, spelled Tulkarem in the source). The image dates are 26 January and 5 February 2026; the comparison imagery is dated 16 October 2025. Source percentages are approximate and are not recomputed with inferred denominators.

Run from repository root:

```bash
python -m unittest discover -s tests -p test_part5_unosat.py -v
python scripts/part5_unosat.py --pdf "$UNOSAT_DIR/unosat_4242.pdf" --out "$UNOSAT_DIR"
```

The input must match the byte size and SHA-256 of the snapshot downloaded by the project leader. This proves identity with that local snapshot, not an independent publisher checksum. The script materializes reviewed aggregate measurements; it is not a general PDF parser. New releases require separate review. Each run writes CSV, JSONL, and a summary to a fresh directory outside the repository.

Grain: one camp per imagery date. These three assessments total 1,521 affected structures across two image dates. Do not treat them as 1,521 individual events, sum them with OCHA incident counts, infer displacement totals, or compute a combined percentage. The source describes preliminary analysis not validated in the field. Do not publish source PDFs or derived results without checking applicable rights. No changes to baseline files, Kafka, MongoDB or the hosted dashboard.
