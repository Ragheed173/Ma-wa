import argparse, contextlib, io, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import part5_stage as p

class StageTests(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(p.event_date(45292), '2024-01-01')
        self.assertEqual(p.event_date(pd.Timestamp('2026-07-01')), '2026-07-01')
        with self.assertRaises(ValueError): p.event_date('01/02/2026')
    def test_manual_workflow_and_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); manual=d/'manual'; manual.mkdir()
            baseline=d/'protection_clean.csv'
            pd.DataFrame([{'source_id':str(i),'source':'insecurity_insight','region':'West Bank'} for i in range(1,2782)]).to_csv(baseline,index=False)
            def row(sid,date='2026-07-01',region='West Bank',camp=None):
                return {'SiND ID':sid,'Date':date,'Admin 1':region,'Country ISO':'PSE','Camp Name':camp}
            for theme,rows in {'food':[row(1),row(3000),row(3001),row(3002,region='Gaza Strip')], 'water':[row(3000),row(3001,date='2026-07-02')], 'health':[row(3000,camp='Jenin Camp'),row(3003)]}.items():
                pd.DataFrame(rows).to_excel(manual/f'ii_{theme}.xlsx',index=False)
            with patch.object(p.time,'sleep'),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(p.fetch(argparse.Namespace(out=d/'out',manual_dir=manual)),0)
                run=next((d/'out').iterdir()); self.assertEqual(p.normalize(argparse.Namespace(run=run,baseline=baseline)),0)
            report=json.loads(next(run.glob('normalized-*/summary.json')).read_text())
            self.assertEqual(report['scoped_source_rows'],7)
            self.assertEqual(report['unique_source_ids'],4)
            self.assertEqual(report['baseline_overlap_ids'],1)
            self.assertEqual(report['multi_theme_ids'],2)
            self.assertEqual(report['quarantined_ids'],1)
            self.assertEqual(report['normalized_ids'],3)
            self.assertEqual(report['normalized_not_in_baseline_ids'],2)
            with (run/'ii_food.xlsx').open('ab') as f:f.write(b'tamper')
            with self.assertRaisesRegex(ValueError,'Hash mismatch'): p.normalize(argparse.Namespace(run=run,baseline=baseline))
            with self.assertRaises(FileNotFoundError): p.read_baseline(d/'missing.csv')
    def test_invalid_file(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'fake.xlsx'; f.write_text('<html>challenge</html>')
            with self.assertRaisesRegex(ValueError,'signature'): p.parse(f,'food')
    def test_no_repo_output(self):
        with self.assertRaisesRegex(ValueError,'outside repository'): p.run_root(p.ROOT/'data'/'raw')
    def test_invalid_schema_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'bad.xlsx'
            pd.DataFrame([{'Date':'2026-07-01','Admin 1':'West Bank'}]).to_excel(f,index=False)
            with self.assertRaisesRegex(ValueError,'Expected one SiND'): p.parse(f,'food')
            pd.DataFrame([{'SiND ID':1,'Date':'2026-07-01','Admin 1':'Gaza Strip','Country ISO':'PSE'}]).to_excel(f,index=False)
            with self.assertRaisesRegex(ValueError,'No West Bank'): p.parse(f,'food')
if __name__=='__main__': unittest.main()
