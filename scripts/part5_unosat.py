"""Materialize reviewed, aggregate UNOSAT 4242 measurements, not incident records.

The numbers are manually transcribed from report pages 5, 7, 9 (1-based).
No OCR, automated PDF extraction, or redistribution of the source PDF.
"""
import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'https://unosat.org/static/unosat_filesystem/4242/OCHA-CBPF-OPT-035_UNOSAT_CE20231007PSE_WestBank_RefugeeCamps_CDA_SA_20260205.pdf'
EXPECTED_SHA256 = 'd748f3985119013b6256aa67096b563a94c31cc232408cf1e4add3841ae880fd'
EXPECTED_SIZE = 6091070
# camp, governorate, image date, report page, destroyed, severe, moderate, published total, approximate share
REVIEWED = (
    ('Jenin Camp', 'Jenin', '2026-01-26', 5, 209, 118, 353, 680, 53),
    ('Nur Shams Camp', 'Tulkarm', '2026-02-05', 7, 171, 39, 224, 434, 55),
    ('Tulkarm Camp', 'Tulkarm', '2026-02-05', 9, 257, 50, 100, 407, 37),
)


def verify_pdf(path):
    data = path.read_bytes()
    if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:
        raise ValueError('Invalid or incomplete PDF')
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        raise ValueError('PDF differs from the downloaded snapshot; review the source before updating the pinned hash')
    return digest


def records(digest):
    rows = []
    for camp, gov, date, page, destroyed, severe, moderate, total, pct in REVIEWED:
        if min(destroyed, severe, moderate) < 0 or destroyed + severe + moderate != total or not 0 <= pct <= 100:
            raise ValueError(f'Invalid reviewed figures for {camp}')
        rows.append({
            'assessment_id': f'UNOSAT-4242-{camp.lower().replace(" ", "-")}-{date}',
            'source': 'unosat', 'product_id': '4242', 'camp_name': camp,
            'governorate': gov, 'assessment_date': date,
            'comparison_image_date': '2025-10-16', 'report_date': '2026-02-23',
            'destroyed_structures': destroyed, 'severely_damaged_structures': severe,
            'moderately_damaged_structures': moderate, 'total_affected_structures': total,
            'affected_share_pct_approx': pct, 'assessment_status': 'preliminary',
            'field_validated': False, 'source_page': page, 'source_url': SOURCE,
            'source_sha256': digest, 'extraction_method': 'manual_transcription',
        })
    if len({r['assessment_id'] for r in rows}) != 3:
        raise ValueError('Duplicate assessment IDs')
    return rows


def summarize(rows):
    fields = ('destroyed_structures', 'severely_damaged_structures', 'moderately_damaged_structures', 'total_affected_structures')
    totals = {k: sum(r[k] for r in rows) for k in fields}
    if len(rows) != 3 or list(totals.values()) != [637, 207, 677, 1521]:
        raise ValueError('Unexpected reviewed snapshot totals')
    return {'status': 'passed', 'records': len(rows), **totals,
            'grain': 'camp x assessment date', 'field_validated': False,
            'note': 'Three camp assessments from two imagery dates; not incident or displacement counts. Public redistribution not approved by this script.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path, help='External research directory')
    args = parser.parse_args()
    try:
        root = args.out.expanduser().resolve()
        if root == ROOT or ROOT in root.parents:
            raise ValueError('Output must be outside the repository')
        digest = verify_pdf(args.pdf)
        rows = records(digest)
        summary = summarize(rows)
        out = root / ('normalized-' + uuid4().hex[:12])
        out.mkdir(parents=True, exist_ok=False)
        with (out / 'camp_damage_assessments.jsonl').open('x', encoding='utf-8') as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
        with (out / 'camp_damage_assessments.csv').open('x', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
        summary.update({'source_sha256': digest, 'source_bytes': EXPECTED_SIZE,
                        'generated_utc': datetime.now(timezone.utc).isoformat()})
        (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'FAILED: {exc}\n')
    print(json.dumps(summary, indent=2))
    print('RESULT DIRECTORY:', out)


if __name__ == '__main__':
    main()
