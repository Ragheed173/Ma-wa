import hashlib
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('part5_producer', Path(__file__).resolve().parents[1] / 'kafka' / 'part5_producer.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def row(sid, date, baseline=False):
    return dict(source_id=sid, event_id='II-'+hashlib.sha256(sid.encode()).hexdigest(),
                event_date=date, source='insecurity_insight', region='West Bank',
                themes=['food'], in_baseline=baseline, has_conflict=False, source_row_count=1)


class ProducerTests(unittest.TestCase):
    def test_sort_and_exclusion(self):
        rows = [row('3','2026-02-01'), row('1','2026-01-01', True), row('2','2026-01-01')]
        self.assertEqual([r['source_id'] for r in m.validate_events(rows, 3, 2)], ['2','3'])

    def test_duplicate_id(self):
        with self.assertRaises(ValueError):
            m.validate_events([row('1','2026-01-01')]*2, 2, 2)

    def test_conflict(self):
        r = row('1','2026-01-01'); r['has_conflict'] = True
        with self.assertRaises(ValueError): m.validate_events([r], 1, 1)

    def test_wrong_count(self):
        with self.assertRaises(ValueError): m.validate_events([], 1, 1)

    def test_invalid_date(self):
        with self.assertRaises(ValueError): m.validate_events([row('1','2026-02-30')], 1, 1)


if __name__ == '__main__': unittest.main()
