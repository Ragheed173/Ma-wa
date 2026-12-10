#!/usr/bin/env python3
"""Acquire Ma'wa's source inputs without replacing existing files.
Review source terms first. Downloads may differ from the frozen baseline.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
# Exact report numbers from preprocessing/collect_ocha_reports.py.
REPORTS = ('189', '192', '219', '240', '242', '252', '287', '299', '352')
SOURCES = {
    'demolition-data.xlsx': 'https://savealmak.org/data/demolition-data.xlsx',
    'protection-data.xlsx': 'https://data.humdata.org/dataset/b36e1975-4428-4caa-9b00-e0d8793130d0/resource/0e7bd6f2-ee75-457a-8454-06c8bbd6a082/download/2020-2026-pse-protection-in-danger-incident-data.xlsx',
    'idmc-events.csv': 'https://data.humdata.org/dataset/a641dda7-9b19-4103-b811-76a3963d29d2/resource/e6e48083-1276-4dce-a827-a12b21f3dbac/download/pse_idmc_idu_events.csv',
    **{f'ocha_reports/ocha_{n}.html': f'https://www.ochaopt.org/content/humanitarian-situation-update-{n}-west-bank' for n in REPORTS},
}
HEADERS = {
    'demolition-data.xlsx': {'Date_of_Incident','Governorate','GPS_Coordinates','Total_Structures','Total_Displaced','Men_Displaced','Women_Displaced','Children_Displaced','Incident_Description'},
    'protection-data.xlsx': {'SiND ID','Date','Admin 1','Camp Name','Protection Event Context','Number of Attacks on Camps Reporting Destruction','Number of Attacks on Camps Reporting Damaged'},
    'idmc-events.csv': {'id','event_id','event_name','displacement_date','displacement_start_date','displacement_end_date','role','qualifier','figure','displacement_type','combined_type','locations_name','locations_accuracy','locations_type','latitude','longitude','description','sources'},
}
MAX_BYTES = 100 * 1024 * 1024


def validate(path, name):
    if not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError('empty or oversized input')
    if name.endswith('.xlsx'):
        # Open a stream so temporary file suffix does not affect openpyxl.
        with path.open('rb') as stream:
            book = load_workbook(stream, read_only=True, data_only=True)
            try:
                header = set(next(book.worksheets[0].values, ()))
            finally:
                book.close()
        missing = HEADERS[name] - header
        if missing:
            raise ValueError(f'missing expected columns: {sorted(missing)}')
    elif name.endswith('.csv'):
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.reader(stream)
            header = set(next(reader, ()))
        missing = HEADERS[name] - header
        if missing:
            raise ValueError(f'missing expected columns: {sorted(missing)}')
    else:
        number = Path(name).stem.split('_')[-1]
        soup = BeautifulSoup(path.read_bytes(), 'html.parser')
        titles = [h.get_text(' ', strip=True) for h in soup.find_all(['h1','h2'])]
        if not any(re.search(rf'Humanitarian Situation Update\s*#\s*{number}\b', t, re.I) and re.search(r'West Bank', t, re.I) for t in titles):
            raise ValueError('expected OCHA report title not found')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(session, url, path, name, expected=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.maawa-', suffix='.tmp', dir=path.parent)
    temp = Path(tmp)
    try:
        with os.fdopen(fd, 'wb') as out, session.get(url, timeout=(15, 90), stream=True) as response:
            response.raise_for_status()
            if not response.url.startswith('https://'):
                raise ValueError('unexpected non-HTTPS download URL')
            total = 0
            for chunk in response.iter_content(65536):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError('download exceeds 100 MiB')
                out.write(chunk)
        validate(temp, name)
        if expected is not None and sha256(temp) != expected:
            raise ValueError('download differs from frozen SHA-256; not saved')
        # Exclusive creation prevents overwriting even if another process created the file.
        os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'data/raw')
    parser.add_argument('--verify-only', action='store_true', help='check existing files without downloading')
    parser.add_argument('--expect-manifest', type=Path, help='require the SHA-256 values in a previously recorded manifest')
    args = parser.parse_args()
    expected = {}
    if args.expect_manifest:
        try:
            payload = json.loads(args.expect_manifest.read_text(encoding='utf-8'))
            expected = {item['path']: item['sha256'] for item in payload['files']}
            if set(expected) != set(SOURCES) or any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in expected.values()):
                raise ValueError('manifest must contain all twelve expected file hashes')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f'Invalid expected manifest: {exc}', file=sys.stderr)
            return 1
    items, failures = [], []
    with requests.Session() as session:
        session.headers.update({'User-Agent': 'Maawa Academic Research/1.0', 'Accept-Language': 'en-US,en;q=0.9'})
        for name, url in SOURCES.items():
            path = args.output / name
            try:
                existed = path.exists()
                if not existed:
                    if args.verify_only:
                        raise FileNotFoundError(name)
                    download(session, url, path, name, expected.get(name))
                validate(path, name)
                digest = sha256(path)
                if expected and digest != expected[name]:
                    raise ValueError('existing file differs from frozen SHA-256; left unchanged')
                items.append({'path': name, 'source_url': url, 'bytes': path.stat().st_size, 'sha256': digest})
                print(f'[PASS] {name} ({"existing" if existed else "downloaded"})')
            except Exception as exc:
                failures.append(name)
                print(f'[FAIL] {name}: {exc}', file=sys.stderr)
                print(f'  Source: {url}', file=sys.stderr)
        if failures:
            print('Incomplete input set. No new manifest written; do not run the historical pipeline.', file=sys.stderr)
            return 1
    manifest = {'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'files': items,
                'note': 'Structural checks and file hashes only; run preprocessing/validate_data.py for baseline checks. Hashes do not establish data rights.'}
    # Never overwrite an earlier manifest.
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = args.output / f'acquisition_manifest_{stamp}.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(manifest, stream, indent=2)
        stream.write('\n')
    print(f'All {len(items)} source files passed structural validation.')
    print(f'Manifest: {target}')
    print('Next: run all preprocessing jobs and the frozen-baseline validator in a separate fresh checkout when testing new downloads.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
