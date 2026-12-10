"""Copy validated Part 5 snapshots into a unique ignored Spark runtime directory."""
import argparse
import hashlib
import json
import shutil
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def check(condition, message):
    if not condition:
        raise ValueError(message)

def summary(path):
    result = json.loads((path / 'summary.json').read_text(encoding='utf-8'))
    check(result['status'] == 'passed', f'Unapproved summary: {path}')
    return result

def count(path):
    with path.open(encoding='utf-8-sig') as f:
        return sum(1 for line in f if line.strip() and isinstance(json.loads(line), dict))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('ii', 'unosat', 'ocha'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    try:
        ii, un, oc = [x.resolve() for x in (a.ii, a.unosat, a.ocha)]
        for x in (ii, un, oc):
            check(x != ROOT and ROOT not in x.parents, 'Expected external research inputs')
        s, u, o = summary(ii), summary(un), summary(oc)
        check(s['normalized_ids'] == 3300 and s['normalized_not_in_baseline_ids'] == 3028 and s['conflict_ids'] == s['quarantined_ids'] == 0, 'II snapshot differs from reviewed run')
        check(u['records'] == 3 and u['total_affected_structures'] == 1521, 'UNOSAT snapshot differs')
        check(o['additional_candidate_texts'] == 64 and o['exact_text_overlap_baseline'] == 0, 'OCHA snapshot differs')
        baseline = ROOT / 'data/cleaned'
        check(sha(baseline/'protection_clean.csv') == s['baseline_sha256'], 'Protection baseline changed')
        check(sha(baseline/'ocha_reports_clean.jsonl') == o['baseline_sha256'], 'OCHA baseline changed')
        files = [(ii/'ii_events.jsonl', 3300), (un/'camp_damage_assessments.jsonl', 3), (oc/'ocha_additional_candidates.jsonl', 64)]
        for f,n in files:
            check(count(f)==n, f'Unexpected input count: {f.name}')
        run = ROOT/'runtime'/'part5'/('batch-'+uuid.uuid4().hex[:12])
        check(subprocess.run(['git','check-ignore','-q',str(run.relative_to(ROOT))+'/'],cwd=ROOT).returncode == 0, 'Runtime is not ignored by Git')
        run.mkdir(parents=True,exist_ok=False)
        try:
            manifest = []
            for f,n in files:
                dst = run/f.name
                shutil.copyfile(f,dst)
                check(sha(dst)==sha(f), 'Copy checksum mismatch')
                manifest.append({'file':f.name,'rows':n,'sha256':sha(dst)})
            (run/'inputs.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        except Exception:
            shutil.rmtree(run)
            raise
        print(run.name)
    except (OSError, ValueError, KeyError, TypeError) as e:
        p.exit(1,f'FAILED: {e}\n')

if __name__=='__main__':
    main()
