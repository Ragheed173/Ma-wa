"""Collect candidate OCHA text blocks for Ma'wa's record-linkage experiment."""
import csv
import hashlib
import json
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/ocha_reports'
OUT = ROOT / 'data/cleaned'
BASE = 'https://www.ochaopt.org/content/'
REPORTS = [
    ('189', '2024-07-10'), ('192', '2024-07-17'),
    ('219', '2024-09-18'), ('240', '2024-11-21'),
    ('242', '2024-11-28'), ('252', '2025-01-02'),
    ('287', '2025-05-07'), ('299', '2025-06-25'),
    ('352', '2026-01-07'),
]
KEYWORDS = re.compile(r'\b(?:demoli\w*|destroy\w*|damage\w*|displac\w*|uninhabitable)\b', re.I)
FIELDS = ['report_id', 'source', 'report_number', 'report_date',
          'source_url', 'paragraph_index', 'description']


def extract_blocks(html):
    soup = BeautifulSoup(html, 'html.parser')
    heading = soup.find(lambda tag: tag.name in ('h1', 'h2') and
                        re.search(r'Humanitarian Situation Update\s*#\s*\d+',
                                  tag.get_text(' ', strip=True), re.I))
    if heading is None:
        raise ValueError('Report title not found')
    for node in soup.select('script, style, nav, footer, aside, form, noscript'):
        node.decompose()

    start = heading
    for node in heading.find_all_next(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
        if node.name == 'h1':
            break
        if re.fullmatch(r'Key Highlights\s*:?', node.get_text(' ', strip=True), re.I):
            start = node
            break

    index = 0
    for node in start.find_all_next(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li']):
        if node.name == 'h1':
            break
        if node.name.startswith('h'):
            label = node.get_text(' ', strip=True)
            if re.match(r'^(?:Funding\b|Related (?:content|reports|documents)\b|Downloads?\b|Share this\b|More updates\b|Contact us\b)', label, re.I):
                break
            continue
        if any(parent.name in ('header', 'nav', 'footer', 'aside') or
               parent.get('role') in ('navigation', 'contentinfo', 'banner')
               for parent in node.parents if parent.name):
            continue
        if node.name == 'li':
            parts = []
            for string in node.find_all(string=True):
                if any(parent.name in ('li', 'p', 'ul', 'ol')
                       for parent in string.parents if parent is not node and
                       node in parent.parents):
                    continue
                parts.append(str(string).strip())
            text = ' '.join(parts)
        else:
            text = node.get_text(' ', strip=True)
        index += 1
        text = re.sub(r'\s+', ' ', text).strip()
        if len(text.split()) >= 12 and KEYWORDS.search(text):
            yield index, text


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0 (compatible; Maawa Academic Research/1.0)', 'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en-US,en;q=0.9'})
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Download reports again instead of using saved HTML')
    args = parser.parse_args()
    rows = []
    failures = []
    for number, report_date in REPORTS:
        url = BASE + f'humanitarian-situation-update-{number}-west-bank'
        path = RAW / f'ocha_{number}.html'
        try:
            if path.exists() and not args.refresh:
                html = path.read_text(encoding='utf-8')
            else:
                response = session.get(url, timeout=30)
                response.raise_for_status()
                html = response.text
                path.write_text(html, encoding='utf-8')
                print(f'Report #{number}: HTTP {response.status_code}, {len(response.content)} bytes saved')
                time.sleep(1)
            page = BeautifulSoup(html, 'html.parser')
            heading = page.find(lambda tag: tag.name in ('h1', 'h2') and re.search(rf'Humanitarian Situation Update\s*#\s*{number}\b', tag.get_text(' ', strip=True), re.I))
            title = heading.get_text(' ', strip=True) if heading else ''
            if not heading or not re.search(r'West Bank', title, re.I):
                raise ValueError(f'Unexpected page heading: {title!r}')
            seen = set()
            report_rows = []
            for index, description in extract_blocks(html):
                key = description.casefold()
                if key in seen:
                    continue
                seen.add(key)
                digest = hashlib.sha256((url + '\n' + description).encode('utf-8')).hexdigest()
                report_rows.append(dict(report_id='OCHA-' + digest,
                    source='ocha_humanitarian_updates', report_number=number,
                    report_date=report_date, source_url=url,
                    paragraph_index=index, description=description))
            if not report_rows:
                raise ValueError('No candidate paragraphs found')
            rows.extend(report_rows)
            print(f'Report #{number}: {len(report_rows)} candidate text blocks')
        except (requests.RequestException, OSError, ValueError) as exc:
            failures.append(number)
            print(f'Report #{number}: FAILED - {exc}')
            if path.exists():
                print(f'  Inspect saved HTML: {path.name} ({path.stat().st_size} bytes)')
    if failures:
        print('Failed reports:', ', '.join(failures))
        print('Inspect saved HTML. Use --refresh to retry downloads, or save a complete report page from your browser at the indicated path.')
        print('No new dataset exported: all listed reports must succeed.')
        raise SystemExit(1)
    with (OUT / 'ocha_reports_clean.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    with (OUT / 'ocha_reports_clean.jsonl').open('w', encoding='utf-8') as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
    print('\nCollection completed successfully!')
    print('Reports processed:', len(REPORTS))
    print('Candidate text blocks:', len(rows))
    print('Unique report IDs:', len({r['report_id'] for r in rows}))
    print('Note: report_date is publication date, not incident date.')
    print('These blocks are unlabelled candidates, not confirmed incident matches.')


if __name__ == '__main__':
    main()
