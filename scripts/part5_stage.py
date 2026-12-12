#!/usr/bin/env python3
"""Isolated Ma'wa Part 5 research staging. No Kafka/MongoDB writes."""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, json, shutil, sys, time, uuid
from pathlib import Path
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://data.humdata.org/dataset/b36e1975-4428-4caa-9b00-e0d8793130d0/resource/'
SOURCES = {
    'food': ('cdf30499-566a-4942-a73b-6984c4ef6383', '2024-2026-pse-conflict-related-incidents-affecting-food-systems-incident-data.xlsx'),
    'water': ('b8a375d9-c2be-4f12-af01-6d29c2da2b2a', '2025-2026-pse-conflict-related-incidents-affecting-water-systems-incident-data.xlsx'),
    'health': ('e5e62e1c-7350-416a-8077-10c948652d84', '2016-2026-pse-attacks-on-health-care-incident-data.xlsx'),
}
REGIONS = {'West Bank', 'East Jerusalem'}
IDS = ('SiND ID', 'SiND Event ID', 'Sind Event ID')
MAX_BYTES = 50 * 1024 * 1024

def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n', encoding='utf-8')
def clean(v):
    if pd.isna(v): return None
    v = str(v).strip()
    return v or None

def sid(v):
    s = clean(v)
    if s is None: raise ValueError('Missing SiND ID in scoped row')
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if int(v) != v: raise ValueError('Nonintegral numeric SiND ID')
        return str(int(v))
    return s

def event_date(v):
    if pd.isna(v): raise ValueError('Missing date in scoped row')
    if isinstance(v, (dt.datetime, dt.date, pd.Timestamp)):
        return v.date().isoformat() if isinstance(v, dt.datetime) else v.isoformat()
    if isinstance(v, (int,float)) and not isinstance(v,bool):
        if not 1 <= v <= 100000: raise ValueError('Invalid Excel serial date')
        return (dt.datetime(1899,12,30)+dt.timedelta(days=v)).date().isoformat()
    s = str(v).strip()
    for fmt in ('%Y-%m-%d','%Y-%m-%d %H:%M:%S'):
        try: return dt.datetime.strptime(s,fmt).date().isoformat()
        except ValueError: pass
    raise ValueError('Unsupported date format: review source rather than guessing')

def parse(path, theme):
    if not 0 < path.stat().st_size <= MAX_BYTES: raise ValueError('Empty or oversized source')
    with path.open('rb') as f:
        if f.read(4) != b'PK\x03\x04': raise ValueError('Not an XLSX ZIP signature')
    df = pd.read_excel(path, dtype=object)
    idcols = [c for c in IDS if c in df.columns]
    if len(idcols) != 1 or not {'Date','Admin 1','Country ISO'}.issubset(df.columns):
        raise ValueError('Expected one SiND ID column and Date, Admin 1, Country ISO')
    rows = []
    for _, r in df.iterrows():
        region = clean(r['Admin 1'])
        if region not in REGIONS: continue
        if clean(r['Country ISO']) != 'PSE': raise ValueError('Unexpected country in scoped row')
        rows.append({'source_id':sid(r[idcols[0]]), 'event_date':event_date(r['Date']), 'region':region,
                     'camp_name':clean(r.get('Camp Name')), 'theme':theme})
    if not rows: raise ValueError('No West Bank/East Jerusalem records')
    return rows, {'source_rows':len(df),'scoped_rows':len(rows),'unique_ids':len({r['source_id'] for r in rows}),
                  'min_date':min(r['event_date'] for r in rows),'max_date':max(r['event_date'] for r in rows)}

def read_baseline(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not {'source_id','source','region'}.issubset(reader.fieldnames or []): raise ValueError('Wrong baseline schema')
        rows=list(reader)
    ids={r['source_id'].strip() for r in rows}
    if len(rows)!=2781 or len(ids)!=2781 or '' in ids or any(r['source']!='insecurity_insight' or r['region'] not in REGIONS for r in rows):
        raise ValueError('Expected frozen protection baseline of 2781 distinct SiND IDs')
    return ids

def run_root(out):
    out=out.resolve()
    if out==ROOT or ROOT in out.parents: raise ValueError('Staging must be outside repository; use ~/Maawa-Research/part5')
    root=out/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    root.mkdir(parents=True,exist_ok=False)
    return root

def fetch_file(session,url,tmp):
    with session.get(url,stream=True,timeout=(15,120)) as r:
        if r.status_code==202: raise ValueError('HTTP 202: upstream challenge/pending response; use authorized manual download')
        r.raise_for_status()
        if r.status_code != 200: raise ValueError(f'Unexpected HTTP {r.status_code}')
        size=0
        with tmp.open('xb') as f:
            for chunk in r.iter_content(65536):
                size+=len(chunk)
                if size>MAX_BYTES: raise ValueError('Source exceeds 50 MiB cap')
                f.write(chunk)
        return {'http_status':r.status_code,'final_url':r.url,'last_modified':r.headers.get('Last-Modified'),'etag':r.headers.get('ETag')}

def fetch(a):
    root=run_root(a.out); print('RUN DIRECTORY:',root,flush=True)
    manifest={'run_id':root.name,'created_utc':now(),'files':[],'license_status':'Not verified; private research staging only'}
    with requests.Session() as s:
        s.headers['User-Agent']='Maawa Academic Research/1.0'
        s.mount('https://',HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1,status_forcelist=[429,500,502,503,504],allowed_methods=['GET'],respect_retry_after_header=True)))
        for theme,(resource,filename) in SOURCES.items():
            url=BASE+resource+'/download/'+filename
            target=root/f'ii_{theme}.xlsx'; tmp=root/f'ii_{theme}.partial.xlsx'
            rec={'theme':theme,'file':target.name,'source_url':url,'resource_id':resource,'retrieved_at_utc':now()}
            try:
                local=a.manual_dir/target.name if a.manual_dir else None
                if local and local.is_file():
                    if local.stat().st_size>MAX_BYTES: raise ValueError('Manual file exceeds size limit')
                    shutil.copyfile(local,tmp); rec['method']='manual_supplied'; rec['original_sha256']=digest(local)
                else:
                    rec['method']='download'; rec.update(fetch_file(s,url,tmp))
                _,stats=parse(tmp,theme); rec.update(stats,bytes=tmp.stat().st_size,sha256=digest(tmp),status='passed')
                tmp.rename(target); print('[PASS]',theme,stats,flush=True)
            except (OSError,ValueError,requests.RequestException,KeyError,TypeError,OverflowError) as e:
                rec.update(status='failed',error=str(e)); print('[FAIL]',theme,str(e),flush=True)
            except Exception as e:
                rec.update(status='failed',error=f'{type(e).__name__}: {e}'); print('[FAIL]',theme,type(e).__name__,flush=True)
            finally:
                tmp.unlink(missing_ok=True); manifest['files'].append(rec); write_json(root/'provenance.json',manifest)
            time.sleep(1)
    ok=all(r['status']=='passed' for r in manifest['files'])
    print('COMPLETE' if ok else 'INCOMPLETE — do not normalize; supply missing authorized inputs in a new run')
    return 0 if ok else 1

def normalize(a):
    root=a.run.resolve()
    if root==ROOT or ROOT in root.parents: raise ValueError('Run must be outside repository')
    manifest=json.loads((root/'provenance.json').read_text(encoding='utf-8'))
    recs=manifest['files']
    if len(recs)!=len(SOURCES) or {r['theme'] for r in recs}!=set(SOURCES) or any(r['status']!='passed' for r in recs): raise ValueError('Incomplete acquisition manifest')
    base=read_baseline(a.baseline); base_sha=digest(a.baseline)
    groups={}; per_theme={}
    for rec in recs:
        theme=rec['theme']; file=root/f'ii_{theme}.xlsx'
        if rec['file']!=file.name or digest(file)!=rec['sha256']: raise ValueError(f'Hash mismatch: {theme}')
        rows,stats=parse(file,theme); ids={r['source_id'] for r in rows}
        per_theme[theme]={**stats,'baseline_overlap_ids':len(ids & base)}
        for row in rows: groups.setdefault(row['source_id'],[]).append(row)
    events=[]; conflicts=[]; quarantine=[]
    for key,rows in sorted(groups.items()):
        fields={f:sorted({r[f] for r in rows if r[f] is not None}) for f in ('event_date','region','camp_name')}
        conflict={f:vals for f,vals in fields.items() if len(vals)>1}
        event={'event_id':'II-'+hashlib.sha256(key.encode()).hexdigest(),'source':'insecurity_insight','source_id':key,
               'themes':sorted({r['theme'] for r in rows}),'in_baseline':key in base,'source_row_count':len(rows),
               **{f: vals[0] if len(vals)==1 else None for f,vals in fields.items()},'has_conflict':bool(conflict)}
        if conflict: conflicts.append({'source_id':key,'values':conflict,'themes':event['themes']})
        if event['event_date'] is None or event['region'] is None: quarantine.append(event)
        else: events.append(event)
    report={'status':'passed_with_quarantine' if quarantine else 'passed','baseline_sha256':base_sha,'baseline_ids':len(base),
            'per_theme':per_theme,'scoped_source_rows':sum(len(r) for r in groups.values()),'unique_source_ids':len(groups),
            'baseline_overlap_ids':len(set(groups)&base),'not_in_protection_baseline_ids':len(set(groups)-base),
            'multi_theme_ids':sum(len({r['theme'] for r in rows})>1 for rows in groups.values()),
            'conflict_ids':len(conflicts),'quarantined_ids':len(quarantine),'normalized_ids':len(events),
            'normalized_not_in_baseline_ids':sum(not r['in_baseline'] for r in events),
            'normalized_on_or_after_2026_07_01':sum(r['event_date']>='2026-07-01' for r in events),
            'note':'Distinct publisher IDs, not verified unique real-world incidents. Do not combine with demolition counts.'}
    result=root/('normalized-'+uuid.uuid4().hex[:8]); result.mkdir(exist_ok=False)
    for name,items in [('ii_events.jsonl',events),('ii_conflicts.jsonl',conflicts),('ii_quarantine.jsonl',quarantine)]:
        with (result/name).open('x',encoding='utf-8') as f:
            for item in items: f.write(json.dumps(item,ensure_ascii=False,allow_nan=False)+'\n')
    write_json(result/'summary.json',report); print(json.dumps(report,indent=2)); print('RESULT DIRECTORY:',result)
    return 0

def main():
    p=argparse.ArgumentParser(description=__doc__); subs=p.add_subparsers(dest='command',required=True)
    f=subs.add_parser('fetch'); f.add_argument('--out',type=Path,default=Path.home()/'Maawa-Research'/'part5'); f.add_argument('--manual-dir',type=Path); f.set_defaults(fn=fetch)
    n=subs.add_parser('normalize'); n.add_argument('--run',type=Path,required=True); n.add_argument('--baseline',type=Path,default=ROOT/'data/cleaned/protection_clean.csv'); n.set_defaults(fn=normalize)
    a=p.parse_args()
    try: return a.fn(a)
    except (OSError,ValueError,KeyError,TypeError) as e: print('FAILED:',e,file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
