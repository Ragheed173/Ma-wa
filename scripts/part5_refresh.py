#!/usr/bin/env python3
"""Private thematic snapshot refresh; never publishes or updates serving data."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import uuid
from pathlib import Path
from part5_stage import ROOT, digest, read_baseline

FIELDS = ('event_date', 'region', 'camp_name', 'themes', 'source_row_count', 'in_baseline')

def outside(path):
    p = path.expanduser().resolve()
    if p == ROOT or ROOT in p.parents:
        raise ValueError('Research output and previous normalized snapshot must be outside repository')
    return p

def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')

def load_snapshot(folder, baseline):
    s = json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    if s['status'] != 'passed' or s['conflict_ids'] != 0 or s['quarantined_ids'] != 0:
        raise ValueError('Conflicts/quarantine: manual review required before comparison')
    if s['baseline_sha256'] != digest(baseline):
        raise ValueError('Baseline changed; comparison requires the same protection baseline')
    base = read_baseline(baseline)
    rows = {}
    path = folder/'ii_events.jsonl'
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip(): continue
        r = json.loads(line)
        key = r['source_id']
        if not isinstance(key, str) or not key or key in rows:
            raise ValueError('Invalid or duplicate publisher ID')
        if r['event_id'] != 'II-'+hashlib.sha256(key.encode()).hexdigest() or r['source'] != 'insecurity_insight':
            raise ValueError('Unexpected event identity')
        if r['has_conflict'] is not False or r['in_baseline'] is not (key in base):
            raise ValueError('Conflict or baseline membership mismatch')
        date = dt.date.fromisoformat(r['event_date'])
        if date.isoformat() != r['event_date'] or r['region'] not in {'West Bank','East Jerusalem'}:
            raise ValueError('Invalid date or region')
        themes = r['themes']
        if not isinstance(themes,list) or not themes or themes != sorted(set(themes)) or not set(themes) <= {'food','health','water'}:
            raise ValueError('Invalid themes')
        if type(r['source_row_count']) is not int or r['source_row_count'] < len(themes):
            raise ValueError('Invalid source row count')
        if r['camp_name'] is not None and not isinstance(r['camp_name'],str):
            raise ValueError('Invalid camp name')
        rows[key] = r
    if not rows or len(rows) != s['normalized_ids'] or sum(not r['in_baseline'] for r in rows.values()) != s['normalized_not_in_baseline_ids']:
        raise ValueError('Summary does not reconcile with rows')
    return rows, digest(path)

def compare(old, new):
    added = sorted(new.keys()-old.keys())
    removed = sorted(old.keys()-new.keys())
    changed = []
    for key in sorted(old.keys() & new.keys()):
        differences = {f:{'before':old[key][f],'after':new[key][f]} for f in FIELDS if old[key][f]!=new[key][f]}
        if differences: changed.append({'source_id':key,'changes':differences})
    return {'added_ids':added,'missing_ids':removed,'changed_records':changed,
            'unchanged_count':len(old.keys() & new.keys())-len(changed)}

def stage_command(args):
    # Child uses unique directories; capture only its documented output path markers.
    proc = subprocess.run([sys.executable, str(ROOT/'scripts/part5_stage.py'), *map(str,args)],
                          cwd=ROOT, text=True, encoding='utf-8', errors='replace',
                          capture_output=True, timeout=1800)
    print(proc.stdout, end='', flush=True)
    if proc.stderr: print(proc.stderr, file=sys.stderr, end='')
    if proc.returncode: raise ValueError('Acquisition or normalization failed; no publication performed')
    return proc.stdout

def path_marker(stdout, prefix, parent):
    found=[line[len(prefix):].strip() for line in stdout.splitlines() if line.startswith(prefix)]
    if len(found)!=1: raise ValueError('Unexpected staging output marker')
    p=Path(found[0]).resolve()
    if p.parent != parent.resolve() or not p.is_dir(): raise ValueError('Unexpected staging path')
    return p

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--previous',type=Path,required=True,help='Reviewed normalized thematic directory')
    p.add_argument('--out',type=Path,default=Path.home()/'Maawa-Research'/'part5-refresh')
    p.add_argument('--baseline',type=Path,default=ROOT/'data/cleaned/protection_clean.csv')
    p.add_argument('--manual-dir',type=Path,help='Authorized local XLSX fallback (ii_food.xlsx etc.)')
    a=p.parse_args()
    run=None
    try:
        prev=outside(a.previous); out=outside(a.out); base=a.baseline.resolve()
        old, old_hash=load_snapshot(prev,base)
        run=out/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:10])
        run.mkdir(parents=True,exist_ok=False)
        fetch=['fetch','--out',run]
        if a.manual_dir: fetch+=['--manual-dir',a.manual_dir.resolve()]
        staged=path_marker(stage_command(fetch),'RUN DIRECTORY:',run)
        norm=path_marker(stage_command(['normalize','--run',staged,'--baseline',base]),'RESULT DIRECTORY:',staged)
        new,new_hash=load_snapshot(norm,base)
        diff=compare(old,new)
        added=len(diff['added_ids']); missing=len(diff['missing_ids']); changed=len(diff['changed_records'])
        summary={'status':'review_required' if added or missing or changed else 'no_normalized_changes',
                 'previous_snapshot':str(prev),'candidate_snapshot':str(norm),
                 'previous_sha256':old_hash,'candidate_sha256':new_hash,'baseline_sha256':digest(base),
                 'previous_ids':len(old),'candidate_ids':len(new),'added_ids':added,'missing_ids':missing,'changed_ids':changed,
                 'unchanged_ids':diff['unchanged_count'],'previous_additional':sum(not r['in_baseline'] for r in old.values()),
                 'candidate_additional':sum(not r['in_baseline'] for r in new.values()),
                 'publication_authorized':False,'note':'Missing IDs are not confirmed deletions. No database or Kafka writes. Source IDs are not unique real-world incidents.'}
        assert len(old)==missing+changed+diff['unchanged_count'] and len(new)==added+changed+diff['unchanged_count']
        write_json(run/'changes.json',diff); write_json(run/'refresh_summary.json',summary)
        print(json.dumps(summary,indent=2)); print('PART5_REFRESH_PASSED: private candidate validated; no publication')
        print('REFRESH DIRECTORY:',run)
        return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        if run is not None and run.is_dir(): write_json(run/'refresh_failure.json',{'status':'failed','error':str(exc),'publication_authorized':False})
        print('PART5_REFRESH_FAILED:',exc,file=sys.stderr); return 1

if __name__=='__main__': sys.exit(main())
