import csv, hashlib, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from part5_refresh import compare, load_snapshot, outside, path_marker, ROOT

def row(k, **updates):
    r=dict(source_id=k,event_id='II-'+hashlib.sha256(k.encode()).hexdigest(),source='insecurity_insight',event_date='2026-01-01',region='West Bank',camp_name=None,themes=['food'],source_row_count=1,in_baseline=False,has_conflict=False)
    r.update(updates); return r

class RefreshTests(unittest.TestCase):
    def test_same(self):
        a={'x':row('x')}; self.assertEqual(compare(a,a),dict(added_ids=[],missing_ids=[],changed_records=[],unchanged_count=1))
    def test_added_missing_changed(self):
        result=compare({'a':row('a'),'b':row('b'),'d':row('d')},{'a':row('a',themes=['food','water'],source_row_count=2),'c':row('c'),'d':row('d')})
        self.assertEqual(result['added_ids'],['c']); self.assertEqual(result['missing_ids'],['b']); self.assertEqual(result['changed_records'][0]['source_id'],'a'); self.assertEqual(result['unchanged_count'],1)
    def test_outside(self):
        with self.assertRaises(ValueError): outside(ROOT/'runtime')
    def test_path_marker(self):
        with tempfile.TemporaryDirectory() as td:
            parent=Path(td); child=parent/'run'; child.mkdir(); self.assertEqual(path_marker('RUN DIRECTORY: '+str(child),'RUN DIRECTORY:',parent),child.resolve())
            with self.assertRaises(ValueError): path_marker('RUN DIRECTORY: '+str(parent),'RUN DIRECTORY:',parent)
    def test_snapshot_validation(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); base=p/'baseline.csv'
            with base.open('w',newline='') as f:
                w=csv.writer(f); w.writerow(['source_id','source','region']); w.writerows((str(i),'insecurity_insight','West Bank') for i in range(2781))
            summary=dict(status='passed',conflict_ids=0,quarantined_ids=0,baseline_sha256=hashlib.sha256(base.read_bytes()).hexdigest(),normalized_ids=1,normalized_not_in_baseline_ids=1)
            def save(rows,s=summary):
                (p/'summary.json').write_text(json.dumps(s)); (p/'ii_events.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
            save([row('x')]); self.assertEqual(len(load_snapshot(p,base)[0]),1)
            save([row('x'),row('x')]); self.assertRaises(ValueError,load_snapshot,p,base)
            save([row('x',in_baseline=True)]); self.assertRaises(ValueError,load_snapshot,p,base)
            save([row('x')],{**summary,'conflict_ids':1}); self.assertRaises(ValueError,load_snapshot,p,base)
            save([row('x')],{**summary,'baseline_sha256':'bad'}); self.assertRaises(ValueError,load_snapshot,p,base)
if __name__=='__main__': unittest.main()
