import unittest

from maawa_v3.diff import diff_records
from maawa_v3.tabular import Table
from maawa_v3.validate import validate_table

MAP = {"id": "record_id", "date": "event_date", "gov": "governorate", "lat": "latitude", "lon": "longitude",
       "n": "measure:structures", "note": "description"}
CFG = {"identity_fields": ["record_id"], "required": ["event_date"]}


def table(*rows):
    cols = ["id", "date", "gov", "lat", "lon", "n", "note"]
    return Table(cols, [dict(zip(cols, r)) for r in rows])


def row(id="1", date="2026-01-01", gov="Jenin", lat="", lon="", n="2", note="x"):
    return (id, date, gov, lat, lon, n, note)


class ValidateTest(unittest.TestCase):
    def run_validate(self, *rows, cfg=CFG, mapping=MAP):
        return validate_table(table(*rows), mapping, cfg)

    def test_valid_rows_become_normalized_records_with_stable_hashes(self):
        res = self.run_validate(row("1"), row("2", n="3"))
        self.assertEqual([r["identity"] for r in res.records], ["1", "2"])
        self.assertEqual(res.records[0]["fields"]["measures"], {"structures": 2})
        self.assertEqual(res.records[0]["fields"]["governorate"], "Jenin")
        again = self.run_validate(row("2", n="3"), row("1"))
        self.assertEqual({r["identity"]: r["hash"] for r in res.records}, {r["identity"]: r["hash"] for r in again.records})
        self.assertEqual(res.stats["valid"], 2)

    def test_missing_required_and_identity_values_are_quarantined_with_reasons(self):
        res = self.run_validate(row("1", date=""), row("", date="2026-01-01"))
        reasons = sorted(q["reason"] for q in res.quarantined)
        self.assertEqual(reasons, ["missing identity: record_id", "missing required field: event_date"])
        self.assertEqual(res.records, [])

    def test_ambiguous_and_invalid_dates_are_quarantined_not_guessed(self):
        res = self.run_validate(row("1", date="03/04/2026"), row("2", date="2026-02-30"))
        self.assertTrue(all("date" in q["reason"] for q in res.quarantined))
        self.assertTrue(res.quarantined[0]["reason"].startswith("ambiguous date"))
        ok = self.run_validate(row("1", date="03/04/2026"), cfg={**CFG, "date_format": "dmy"})
        self.assertEqual(ok.records[0]["fields"]["event_date"], "2026-04-03")

    def test_bad_measure_is_quarantined_and_negative_becomes_null_with_warning(self):
        res = self.run_validate(row("1", n="many"), row("2", n="-4"))
        self.assertEqual(res.quarantined[0]["reason"], "invalid measure structures")
        rec = res.records[0]
        self.assertIsNone(rec["fields"]["measures"]["structures"])
        self.assertEqual(rec["warnings"], ["negative structures set to null"])

    def test_coordinates_are_validated_never_invented_or_swapped(self):
        none = self.run_validate(row("1"))
        self.assertIsNone(none.records[0]["fields"]["latitude"])
        good = self.run_validate(row("1", lat="32.46", lon="35.30"))
        self.assertEqual(good.records[0]["fields"]["latitude"], 32.46)
        swapped = self.run_validate(row("1", lat="35.30", lon="32.46"))
        self.assertIn("swapped", swapped.quarantined[0]["reason"])
        outside = self.run_validate(row("1", lat="48.8", lon="2.3"))
        self.assertIn("outside", outside.quarantined[0]["reason"])
        half = self.run_validate(row("1", lat="32.4", lon=""))
        self.assertIn("both latitude and longitude", half.quarantined[0]["reason"])

    def test_exact_duplicates_collapse_and_conflicting_duplicates_are_set_aside(self):
        res = self.run_validate(row("1"), row("1"), row("2"), row("2", n="9"))
        self.assertEqual([r["identity"] for r in res.records], ["1"])
        self.assertEqual(res.stats["duplicates"], 1)
        self.assertEqual(len(res.conflicts), 1)
        self.assertEqual(res.conflicts[0]["identity"], "2")
        self.assertEqual(len(res.conflicts[0]["rows"]), 2)

    def test_composite_identity(self):
        cfg = {"identity_fields": ["event_date", "governorate"], "required": ["event_date"]}
        res = self.run_validate(row("a", "2026-01-01", "Jenin"), row("b", "2026-01-01", "Tulkarm"), cfg=cfg)
        self.assertEqual([r["identity"] for r in res.records], ["2026-01-01|jenin", "2026-01-01|tulkarm"])

    def test_quality_stats(self):
        res = self.run_validate(row("1"), row("2", date=""), row("3"), row("3", n="9"))
        self.assertEqual(res.stats["rows"], 4)
        self.assertEqual(res.stats["valid"], 1)
        self.assertEqual(res.stats["quarantined"], 1)
        self.assertEqual(res.stats["conflicting_rows"], 2)
        self.assertEqual(res.stats["valid_share"], 0.25)


class DiffTest(unittest.TestCase):
    def test_diff_categories(self):
        prev = {"a": "h1", "b": "h2", "c": "h3"}
        cur = {"a": "h1", "b": "CHANGED", "d": "h4"}
        d = diff_records(prev, cur)
        self.assertEqual(d["added"], ["d"])
        self.assertEqual(d["changed"], ["b"])
        self.assertEqual(d["missing"], ["c"])
        self.assertEqual(d["unchanged"], ["a"])

    def test_no_previous_means_everything_is_added(self):
        d = diff_records({}, {"a": "1"})
        self.assertEqual((d["added"], d["missing"]), (["a"], []))

    def test_conflicting_identities_are_excluded_from_all_buckets(self):
        d = diff_records({"a": "1", "x": "1"}, {"a": "1"}, conflicting={"x", "a"})
        self.assertEqual(d["conflicting"], ["a", "x"])
        self.assertEqual((d["added"], d["changed"], d["missing"], d["unchanged"]), ([], [], [], []))


if __name__ == "__main__":
    unittest.main()
