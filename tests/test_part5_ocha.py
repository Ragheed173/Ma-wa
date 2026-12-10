import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('part5_ocha', Path(__file__).resolve().parents[1]/'scripts/part5_ocha.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
WB = 'Several families were displaced after the demolition of residential structures in the West Bank.'
GZ = 'Several families were displaced after the destruction of residential structures in the Gaza Strip.'
TITLE = '<h1>Humanitarian Situation Report | 5 November 2026</h1>'

class OchaTests(unittest.TestCase):
    def test_wb_first(self):
        html = TITLE + f'<h2>West Bank</h2><h3>Demolitions</h3><p>{WB}</p><h2>Gaza Strip</h2><p>{GZ}</p>'
        self.assertEqual(m.extract(html, '2026-11-05'), [('Demolitions',1,WB)])
    def test_gaza_first(self):
        html = TITLE + f'<h2>Gaza Strip</h2><p>{GZ}</p><h2>West Bank</h2><p>{WB}</p><h2>Useful Links</h2><p>{GZ}</p>'
        self.assertEqual(m.extract(html,'2026-11-05'), [('West Bank',1,WB)])
    def test_article_end(self):
        html = '<main>'+TITLE+f'<h2>West Bank</h2><p>{WB}</p></main><p>{GZ}</p>'
        self.assertEqual(len(m.extract(html,'2026-11-05')),1)
    def test_wrong_date(self):
        with self.assertRaises(ValueError): m.extract(TITLE,'2026-11-13')
    def test_ambiguous_section(self):
        with self.assertRaises(ValueError): m.extract(TITLE+'<h2>West Bank</h2><h2>West Bank</h2>','2026-11-05')
    def test_no_boundary(self):
        with self.assertRaises(ValueError): m.extract(TITLE+f'<h2>West Bank</h2><p>{WB}</p>','2026-11-05')
    def test_text_key(self):
        self.assertEqual(m.text_key(' A  B '),m.text_key('a b'))
    def test_repo_output(self):
        with self.assertRaises(ValueError): m.outside_repo(m.ROOT/'data')

if __name__ == '__main__': unittest.main()
