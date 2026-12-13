import io
import json
import unittest

import openpyxl

from maawa_v3.tabular import TabularError, read_table
from maawa_v3.schema import normalize_name, profile_table
from maawa_v3.mapping import MappingError, suggest_mapping, validate_mapping


def make_xlsx(rows, sheet_rows_before=0):
    wb = openpyxl.Workbook()
    ws = wb.active
    for _ in range(sheet_rows_before):
        ws.append([])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TabularTest(unittest.TestCase):
    def test_reads_csv_with_utf8_bom_and_semicolons(self):
        t = read_table("﻿Date;Governorate\n2026-01-01;Jenin\n".encode("utf-8"), "csv")
        self.assertEqual(t.columns, ["Date", "Governorate"])
        self.assertEqual(t.rows, [{"Date": "2026-01-01", "Governorate": "Jenin"}])

    def test_reads_windows_1256_arabic_csv(self):
        t = read_table("التاريخ,المحافظة\n2026-01-01,جنين\n".encode("cp1256"), "csv")
        self.assertEqual(t.columns, ["التاريخ", "المحافظة"])
        self.assertEqual(t.rows[0]["المحافظة"], "جنين")

    def test_reads_xlsx_skipping_leading_blank_rows(self):
        t = read_table(make_xlsx([["id", "n"], [1, 5], [2, 7]], sheet_rows_before=2), "xlsx")
        self.assertEqual(t.columns, ["id", "n"])
        self.assertEqual(t.rows, [{"id": 1, "n": 5}, {"id": 2, "n": 7}])

    def test_hxl_hashtag_row_right_after_the_header_is_dropped_in_csv_and_xlsx(self):
        csv_bytes = b"Date,Admin 1,Count\n#date,#adm1 +name,#affected\n2026-01-01,West Bank,3\n"
        t = read_table(csv_bytes, "csv")
        self.assertEqual(t.rows, [{"Date": "2026-01-01", "Admin 1": "West Bank", "Count": "3"}])
        x = read_table(make_xlsx([["Date", "Count"], ["#date", "#affected +num"], ["2026-01-01", 3]]), "xlsx")
        self.assertEqual(x.rows, [{"Date": "2026-01-01", "Count": 3}])

    def test_a_value_starting_with_hash_in_a_normal_row_is_kept(self):
        t = read_table(b"id,note\n1,#tag\n2,ok\n", "csv")
        self.assertEqual(len(t.rows), 2)
        t2 = read_table(b"id,note\n#1,tag\n2,ok\n", "csv")   # only a first row where every non-empty cell is a hashtag is HXL
        self.assertEqual(len(t2.rows), 2)

    def test_reads_json_list_and_data_wrapper(self):
        a = read_table(json.dumps([{"a": 1}, {"a": 2, "b": 3}]).encode(), "json")
        self.assertEqual(a.columns, ["a", "b"])
        b = read_table(json.dumps({"data": [{"a": 1}]}).encode(), "json")
        self.assertEqual(b.rows, [{"a": 1}])

    def test_duplicate_or_empty_headers_are_rejected_not_guessed(self):
        with self.assertRaisesRegex(TabularError, "duplicate"):
            read_table(b"a,a\n1,2\n", "csv")
        with self.assertRaisesRegex(TabularError, "header"):
            read_table(b",b\n1,2\n", "csv")

    def test_row_limit_is_enforced(self):
        with self.assertRaisesRegex(TabularError, "rows"):
            read_table(b"a\n1\n2\n3\n", "csv", max_rows=2)

    def test_pdf_and_html_are_not_tabular(self):
        with self.assertRaises(TabularError):
            read_table(b"%PDF-1.4", "pdf")


class SchemaTest(unittest.TestCase):
    def test_normalize_name_keeps_arabic_and_collapses_punctuation(self):
        self.assertEqual(normalize_name("  Event Date (UTC) "), "event_date_utc")
        self.assertEqual(normalize_name("تاريخ الحدث"), "تاريخ_الحدث")

    def test_fingerprint_ignores_column_order_and_case_but_not_names_or_types(self):
        a = read_table(b"Date,N\n2026-01-01,5\n", "csv")
        b = read_table(b"n,date\n7,2026-02-02\n", "csv")
        c = read_table(b"Date,Count\n2026-01-01,5\n", "csv")
        fa, fb, fc = (profile_table(x)["fingerprint"] for x in (a, b, c))
        self.assertEqual(fa, fb)
        self.assertNotEqual(fa, fc)

    def test_profile_reports_types_nulls_and_samples(self):
        t = read_table(b"d,n,s\n2026-01-01,5,x\n2026-01-02,,y\n", "csv")
        cols = {c["name"]: c for c in profile_table(t)["columns"]}
        self.assertEqual(cols["d"]["type"], "date")
        self.assertEqual(cols["n"]["type"], "integer")
        self.assertEqual(cols["n"]["null_rate"], 0.5)
        self.assertEqual(cols["s"]["type"], "text")
        self.assertEqual(cols["s"]["samples"], ["x", "y"])


class MappingTest(unittest.TestCase):
    def profile(self, csv_text):
        return profile_table(read_table(csv_text.encode(), "csv"))

    def test_suggests_known_aliases_with_high_confidence_in_english_and_arabic(self):
        p = self.profile("Incident Date,Governorate,Lat,Lon,المحافظة2\n2026-01-01,Jenin,32.4,35.3,x\n")
        s = suggest_mapping(p)
        self.assertEqual(s["Incident Date"]["target"], "event_date")
        self.assertEqual(s["Governorate"]["target"], "governorate")
        self.assertEqual(s["Lat"]["target"], "latitude")
        self.assertEqual(s["Lon"]["target"], "longitude")
        self.assertEqual(s["Lat"]["confidence"], "high")
        self.assertNotIn("المحافظة2", s)

    def test_insecurity_insight_style_columns_are_recognised(self):
        p = self.profile("Date,Admin 1,SiND Event ID,Sind Event ID2\n2026-01-01,West Bank,142001,7\n")
        s = suggest_mapping(p)
        self.assertEqual(s["Admin 1"]["target"], "region")
        self.assertEqual(s["SiND Event ID"]["target"], "record_id")
        self.assertEqual(s["SiND Event ID"]["confidence"], "high")

    def test_numeric_unmatched_columns_are_low_confidence_measure_suggestions(self):
        p = self.profile("date,structures\n2026-01-01,5\n")
        s = suggest_mapping(p)
        self.assertEqual(s["structures"], {"target": "measure:structures", "confidence": "low", "reason": "numeric column"})

    def test_validate_mapping_rejects_unknown_targets_duplicates_and_missing_identity(self):
        p = self.profile("id,date\n1,2026-01-01\n")
        with self.assertRaisesRegex(MappingError, "unknown target"):
            validate_mapping({"id": "colour", "date": "event_date"}, p, identity_fields=["record_id"])
        with self.assertRaisesRegex(MappingError, "twice"):
            validate_mapping({"id": "record_id", "date": "record_id"}, p, identity_fields=["record_id"])
        with self.assertRaisesRegex(MappingError, "identity"):
            validate_mapping({"date": "event_date"}, p, identity_fields=["record_id"])
        with self.assertRaisesRegex(MappingError, "not in the file"):
            validate_mapping({"nope": "record_id", "date": "event_date"}, p, identity_fields=["record_id"])
        validate_mapping({"id": "record_id", "date": "event_date"}, p, identity_fields=["record_id"])


if __name__ == "__main__":
    unittest.main()
