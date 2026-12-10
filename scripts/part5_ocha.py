"""Extract West Bank narrative candidates from five staged OCHA snapshots."""
import argparse
import hashlib
import json
import re
import unicodedata
import uuid
from datetime import date
from pathlib import Path
from collections import Counter
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATES = ('2026-11-05', '2026-11-13', '2026-11-18', '2026-11-26', '2026-12-03')
HEADINGS = [f'h{i}' for i in range(1, 7)]
KEYWORDS = re.compile(r'\b(?:demoli\w*|destroy\w*|damage\w*|displac\w*|uninhabitable)\b', re.I)
BOUNDARIES = {'gaza strip', 'gaza', 'humanitarian funding', 'useful links', 'ocha sites', 'follow us', 'support', 'related content'}

def clean(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())

def text_key(text):
    return clean(text).casefold()

def url_for(day):
    d = date.fromisoformat(day)
    return f'https://www.ochaopt.org/content/humanitarian-situation-report-{d.day}-{d.strftime("%B").lower()}-{d.year}'

def outside_repo(path):
    p = path.resolve()
    if p == ROOT or ROOT in p.parents:
        raise ValueError('Research files must stay outside the repository')
    return p

def extract(html, day):
    soup = BeautifulSoup(html, 'html.parser')
    for node in soup.select('script, style, nav, footer, aside, form, noscript, [role="navigation"], [role="contentinfo"]'):
        node.decompose()
    d = date.fromisoformat(day)
    expected = text_key(f'Humanitarian Situation Report | {d.day} {d.strftime("%B")} {d.year}')
    titles = [h for h in soup.find_all(HEADINGS) if text_key(h.get_text(' ', strip=True)) == expected]
    if len(titles) != 1:
        raise ValueError(f'{day}: expected exactly one matching report title')
    nodes = list(titles[0].find_all_next(HEADINGS + ['p', 'li']))
    starts = [i for i, n in enumerate(nodes) if n.name in HEADINGS and text_key(n.get_text(' ', strip=True)) == 'west bank']
    if len(starts) != 1:
        raise ValueError(f'{day}: ambiguous/missing West Bank heading')
    start = starts[0]
    rank = int(nodes[start].name[1])
    section = 'West Bank'
    blocks = []
    closed = False
    article = nodes[start].find_parent(['article', 'main'])
    index = 0
    for n in nodes[start+1:]:
        if article is not None and article not in n.parents:
            closed = True
            break
        if n.name in HEADINGS:
            title = clean(n.get_text(' ', strip=True))
            if text_key(title) in BOUNDARIES or int(n.name[1]) <= rank:
                closed = True
                break
            section = title
            continue
        # Select the outer paragraph/list item, ignoring nested duplicate blocks.
        if n.find_parent(['p', 'li']):
            continue
        # Avoid table-of-contents links, captions, and embedded tables.
        if n.find_parent(['table', 'figure', 'header']):
            continue
        index += 1
        text = clean(n.get_text(' ', strip=True))
        if len(text.split()) >= 12 and KEYWORDS.search(text):
            blocks.append((section, index, text))
    # A final West Bank section may end at article/body end after footer removal.
    # Require a recognizable section boundary OR a valid final article ending.
    if not closed:
        # Scope can be trusted only if the West Bank heading has an article/main ancestor
        # and all extracted blocks stay inside it. Otherwise request manual review.
        if article is None:
            raise ValueError(f'{day}: no explicit end boundary; review HTML manually')
    if not blocks:
        raise ValueError(f'{day}: no keyword candidates; inspect source manually')
    return blocks

def run(staged, baseline):
    staged = outside_repo(staged)
    manifest = json.loads((staged / 'provenance.json').read_text(encoding='utf-8'))
    if not isinstance(manifest, list) or sorted(x['report_date'] for x in manifest) != sorted(DATES):
        raise ValueError('Manifest must contain exactly the five expected report dates')
    baseline_bytes = baseline.read_bytes()
    old_keys = {text_key(json.loads(line)['description']) for line in baseline_bytes.decode('utf-8-sig').splitlines() if line.strip()}
    if not old_keys:
        raise ValueError('Empty baseline text set')
    candidates = {}
    counts = Counter()
    for rec in sorted(manifest, key=lambda x: x['report_date']):
        day = rec['report_date']
        filename = f'ocha_{day}.html'
        if rec.get('status') != 'passed' or rec.get('file') != filename or rec.get('url') != url_for(day):
            raise ValueError(f'{day}: manifest mismatch')
        data = (staged / filename).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != rec.get('sha256') or len(data) != rec.get('bytes'):
            raise ValueError(f'{day}: snapshot hash/size mismatch')
        for section, index, description in extract(data, day):
            key = text_key(description)
            occurrence = dict(report_date=day, section=section, paragraph_index=index,
                              source_url=rec['url'], source_sha256=digest)
            counts[day] += 1
            if key not in candidates:
                candidates[key] = dict(report_id='OCHA-V2-' + hashlib.sha256(key.encode()).hexdigest(),
                    source='ocha_humanitarian_situation_reports', region='West Bank', description=description,
                    **occurrence, exact_text_in_baseline=key in old_keys, occurrences=[])
            candidates[key]['occurrences'].append(occurrence)
    rows = list(candidates.values())
    new = [r for r in rows if not r['exact_text_in_baseline']]
    summary = dict(status='passed', reports=len(manifest), candidates_per_report=dict(counts),
                   candidate_occurrences=sum(counts.values()), unique_candidate_texts=len(rows),
                   duplicate_text_occurrences=sum(counts.values())-len(rows),
                   exact_text_overlap_baseline=len(rows)-len(new), additional_candidate_texts=len(new),
                   baseline_sha256=hashlib.sha256(baseline_bytes).hexdigest(),
                   note='Keyword-selected West Bank section text, not verified event links. Publication date is not incident date. Manual scope and source terms review required.')
    out = staged / ('normalized-' + uuid.uuid4().hex[:10])
    out.mkdir(exist_ok=False)
    for name, records in [('ocha_candidates.jsonl', rows), ('ocha_additional_candidates.jsonl', new)]:
        with (out / name).open('w', encoding='utf-8') as fh:
            for row in records:
                fh.write(json.dumps(row, ensure_ascii=False)+'\n')
    (out/'summary.json').write_text(json.dumps(summary, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))
    print('RESULT DIRECTORY:', out)

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--baseline', type=Path, default=ROOT/'data/cleaned/ocha_reports_clean.jsonl')
    a = p.parse_args()
    try:
        run(a.run, a.baseline)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.exit(1, f'FAILED: {exc}\n')
