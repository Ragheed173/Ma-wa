"""Replay the reviewed thematic snapshot to a new, single-partition V2 topic."""
import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = '127.0.0.1:9092'
THEMES = {'food', 'water', 'health'}
REGIONS = {'West Bank', 'East Jerusalem'}


def load_events(root):
    path = root / 'ii_events.jsonl'
    manifest = json.loads((root / 'inputs.json').read_text(encoding='utf-8'))
    records = [x for x in manifest if x['file'] == path.name]
    if len(records) != 1 or records[0]['rows'] != 3300:
        raise ValueError('Expected reviewed batch input manifest')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != records[0]['sha256']:
        raise ValueError('Input checksum mismatch')
    rows = [json.loads(line) for line in raw.decode('utf-8-sig').splitlines() if line.strip()]
    return validate_events(rows)


def validate_events(rows, expected=3300, additional=3028):
    if len(rows) != expected:
        raise ValueError('Unexpected input count')
    seen = set()
    events = []
    for r in rows:
        sid = r['source_id']
        if not isinstance(sid, str) or not sid.strip() or sid in seen:
            raise ValueError('Invalid or duplicate publisher ID')
        seen.add(sid)
        if r['event_id'] != 'II-' + hashlib.sha256(sid.encode()).hexdigest():
            raise ValueError('Invalid event ID')
        if dt.date.fromisoformat(r['event_date']).isoformat() != r['event_date']:
            raise ValueError('Invalid event date')
        themes = r['themes']
        if (r['source'] != 'insecurity_insight' or r['region'] not in REGIONS
                or type(r['in_baseline']) is not bool or r['has_conflict'] is not False
                or not isinstance(themes, list) or not themes
                or len(set(themes)) != len(themes) or not set(themes) <= THEMES
                or type(r['source_row_count']) is not int or r['source_row_count'] < len(themes)):
            raise ValueError('Invalid thematic event')
        if not r['in_baseline']:
            events.append(r)
    if len(events) != additional:
        raise ValueError('Unexpected additional ID count')
    return sorted(events, key=lambda r: (r['event_date'], r['source_id']))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--batch-id', required=True)
    p.add_argument('--run-id', required=True)
    a = p.parse_args()
    if not re.fullmatch(r'batch-[0-9a-f]{12}', a.batch_id) or not re.fullmatch(r'[a-z0-9-]{1,40}', a.run_id):
        p.error('Invalid batch or streaming run ID')
    root = ROOT / 'runtime' / 'part5' / a.batch_id
    if not (root / 'output' / 'ii_additional' / '_SUCCESS').is_file():
        p.error('Batch Parquet output missing or incomplete')
    events = load_events(root)
    from kafka import KafkaProducer
    from replay_guard import ensure_empty_topics
    topic = 'maawa.v2.thematic.' + a.run_id
    ensure_empty_topics(BOOTSTRAP, [topic])
    producer = KafkaProducer(bootstrap_servers=BOOTSTRAP, acks='all',
                             enable_idempotence=True, linger_ms=5,
                             allow_auto_create_topics=False)
    offsets = []
    try:
        if producer.partitions_for(topic) != {0}:
            raise ValueError('Expected exactly one partition')
        for start in range(0, len(events), 100):
            futures = [producer.send(topic, partition=0,
                       key=r['source_id'].encode('utf-8'),
                       value=json.dumps(r, ensure_ascii=False, allow_nan=False).encode('utf-8'))
                       for r in events[start:start+100]]
            for future in futures:
                meta = future.get(timeout=60)
                if meta.partition != 0:
                    raise RuntimeError('Unexpected partition')
                offsets.append(meta.offset)
            print(f'Acknowledged {len(offsets)}/{len(events)}', flush=True)
        producer.flush(timeout=60)
    finally:
        producer.close(timeout=60)
    if offsets != list(range(len(events))):
        raise RuntimeError('Unexpected offset sequence; isolate failed run, do not replay it')
    print(f'PART5_REPLAY_PASSED: {len(offsets)} acknowledged; offsets 0..{offsets[-1]}')


if __name__ == '__main__':
    main()
