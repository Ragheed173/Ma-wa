import tempfile
import unittest
from pathlib import Path
from scripts import part5_unosat as m

class UnosatTests(unittest.TestCase):
    def test_grain(self):
        rows = m.records(m.EXPECTED_SHA256)
        self.assertEqual(len(rows), 3)
        self.assertEqual(len({r['assessment_id'] for r in rows}), 3)
        self.assertEqual({r['source_page'] for r in rows}, {5,7,9})
        self.assertTrue(all(not r['field_validated'] for r in rows))
    def test_totals(self):
        s = m.summarize(m.records(m.EXPECTED_SHA256))
        self.assertEqual(s['total_affected_structures'], 1521)
        self.assertEqual(s['destroyed_structures'], 637)
    def test_reject_invalid_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'fake.pdf'; p.write_bytes(b'not pdf')
            with self.assertRaises(ValueError): m.verify_pdf(p)
    def test_reject_changed_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'changed.pdf'; p.write_bytes(b'%PDF-1.7\n%%EOF')
            with self.assertRaises(ValueError): m.verify_pdf(p)

if __name__ == '__main__': unittest.main()
