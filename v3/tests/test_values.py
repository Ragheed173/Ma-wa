import datetime
import unittest

from maawa_v3.values import AmbiguousDate, parse_date, parse_int, parse_number


class ValuesTest(unittest.TestCase):
    def test_parse_int(self):
        self.assertEqual(parse_int("1,234"), 1234)
        self.assertEqual(parse_int(" 7 "), 7)
        self.assertEqual(parse_int(5.0), 5)
        self.assertEqual(parse_int("٣٥"), 35)  # Arabic-Indic digits
        self.assertIsNone(parse_int(""))
        self.assertIsNone(parse_int(None))
        for bad in ("3.5", "abc", True, "1e3x", float("nan")):
            with self.assertRaises(ValueError, msg=repr(bad)):
                parse_int(bad)

    def test_parse_number(self):
        self.assertEqual(parse_number("32.45"), 32.45)
        self.assertEqual(parse_number("٣٢٫٤٥"), 32.45)
        self.assertIsNone(parse_number("  "))
        with self.assertRaises(ValueError):
            parse_number("32,45,1")
        with self.assertRaises(ValueError):
            parse_number(float("inf"))

    def test_parse_date_iso_and_objects(self):
        self.assertEqual(parse_date("2026-03-05"), "2026-03-05")
        self.assertEqual(parse_date("2026-03-05T10:00:00Z"), "2026-03-05")
        self.assertEqual(parse_date(datetime.datetime(2026, 3, 5, 9, 0)), "2026-03-05")
        self.assertEqual(parse_date(datetime.date(2026, 3, 5)), "2026-03-05")
        self.assertIsNone(parse_date(""))

    def test_slash_dates_are_ambiguous_unless_decidable_or_format_given(self):
        self.assertEqual(parse_date("25/03/2026"), "2026-03-25")   # day > 12 decides
        self.assertEqual(parse_date("03/25/2026"), "2026-03-25")
        with self.assertRaises(AmbiguousDate):
            parse_date("03/04/2026")
        self.assertEqual(parse_date("03/04/2026", fmt="dmy"), "2026-04-03")
        self.assertEqual(parse_date("03/04/2026", fmt="mdy"), "2026-03-04")

    def test_invalid_and_unsupported_dates_raise(self):
        for bad in ("2026-13-40", "yesterday", 45000, "31/02/2026", "2026-02-30"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                parse_date(bad)


if __name__ == "__main__":
    unittest.main()
