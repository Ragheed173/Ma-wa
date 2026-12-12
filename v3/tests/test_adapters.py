import json
import unittest

from maawa_v3.adapters import discover_items
from maawa_v3.adapters.base import AdapterError
from helpers import FakeFetcher, make_source, ok

CKAN = {"success": True, "result": {"id": "d1", "title": "Protection", "metadata_modified": "2026-11-01T10:00:00",
        "resources": [
            {"id": "r1", "name": "data.xlsx", "format": "XLSX", "url": "https://data.humdata.org/r1.xlsx", "last_modified": "2026-11-01T10:00:00"},
            {"id": "r2", "name": "readme.pdf", "format": "PDF", "url": "https://data.humdata.org/r2.pdf", "last_modified": "2026-10-01T10:00:00"}]}}

RW = {"data": [
    {"id": "100", "fields": {"title": "oPt: Situation Report #5", "url": "https://reliefweb.int/report/100",
                             "date": {"original": "2026-11-20T00:00:00+00:00"},
                             "file": [{"url": "https://reliefweb.int/attachments/a.pdf", "filename": "a.pdf", "mimetype": "application/pdf"}]}},
    {"id": "101", "fields": {"title": "No attachment", "url": "https://reliefweb.int/report/101", "date": {"original": "2026-11-21T00:00:00+00:00"}}}]}

HTML = """<html><body>
<a href="/content/humanitarian-situation-update-352-west-bank">Update 352</a>
<a href="https://www.ochaopt.org/content/humanitarian-situation-update-353-west-bank">Update 353</a>
<a href="https://other.example/content/humanitarian-situation-update-9">external</a>
<a href="/about">About</a></body></html>"""


class AdapterTest(unittest.TestCase):
    def test_file_url_yields_the_endpoint(self):
        src = make_source(adapter="file_url", endpoint="https://example.org/d.csv")
        (item,) = discover_items(src, FakeFetcher({}))
        self.assertEqual(item.url, "https://example.org/d.csv")

    def test_ckan_filters_resources_by_format(self):
        src = make_source(adapter="ckan", endpoint="https://data.humdata.org",
                          raw={"dataset_id": "d1", "match": {"format": ["xlsx"]}})
        url = "https://data.humdata.org/api/3/action/package_show?id=d1"
        items = discover_items(src, FakeFetcher({url: ok(json.dumps(CKAN))}))
        self.assertEqual([i.url for i in items], ["https://data.humdata.org/r1.xlsx"])
        self.assertEqual(items[0].modified, "2026-11-01T10:00:00")
        self.assertEqual(items[0].external_id, "r1")

    def test_ckan_error_payload_raises(self):
        src = make_source(adapter="ckan", endpoint="https://data.humdata.org", raw={"dataset_id": "d1"})
        url = "https://data.humdata.org/api/3/action/package_show?id=d1"
        with self.assertRaises(AdapterError):
            discover_items(src, FakeFetcher({url: ok(json.dumps({"success": False}))}))

    def test_ckan_without_dataset_id_is_a_configuration_error(self):
        src = make_source(adapter="ckan", endpoint="https://data.humdata.org")
        with self.assertRaisesRegex(AdapterError, "dataset_id"):
            discover_items(src, FakeFetcher({}))

    def test_reliefweb_needs_an_appname_and_lists_attachments_only(self):
        src = make_source(adapter="reliefweb", endpoint="https://api.reliefweb.int",
                          raw={"query": {"country_iso3": "PSE"}})
        with self.assertRaisesRegex(AdapterError, "appname"):
            discover_items(src, FakeFetcher({}), env={})
        calls = {}

        def respond(headers):
            return ok(json.dumps(RW))

        fetcher = FakeFetcher({})
        fetcher.routes = {}

        class Recorder(FakeFetcher):
            def get(self, url, headers=None):
                calls["url"] = url
                return ok(json.dumps(RW))

        items = discover_items(src, Recorder({}), env={"RELIEFWEB_APPNAME": "my-app"})
        self.assertIn("appname=my-app", calls["url"])
        self.assertEqual([i.url for i in items], ["https://reliefweb.int/attachments/a.pdf"])
        self.assertEqual(items[0].published, "2026-11-20")
        self.assertEqual(items[0].title, "oPt: Situation Report #5")

    def test_page_watch_keeps_same_host_links_matching_pattern(self):
        src = make_source(adapter="page_watch", endpoint="https://www.ochaopt.org/updates",
                          raw={"link_pattern": r"humanitarian-situation-update-\d+"})
        items = discover_items(src, FakeFetcher({"https://www.ochaopt.org/updates": ok(HTML)}))
        self.assertEqual([i.url for i in items], [
            "https://www.ochaopt.org/content/humanitarian-situation-update-352-west-bank",
            "https://www.ochaopt.org/content/humanitarian-situation-update-353-west-bank"])

    def test_ckan_match_name_keeps_only_matching_resources_case_insensitively(self):
        payload = {"success": True, "result": {"id": "d1", "resources": [
            {"id": "a", "name": "2020-2026 PSE Explosive Weapons Incident Data.xlsx", "format": "XLSX", "url": "https://data.humdata.org/a.xlsx"},
            {"id": "b", "name": "2016-2026 PSE Attacks on Health Care Incident Data.xlsx", "format": "XLSX", "url": "https://data.humdata.org/b.xlsx"},
            {"id": "c", "name": "2019 PSE SHCC Health Care Data.xlsx", "format": "XLSX", "url": "https://data.humdata.org/c.xlsx"}]}}
        src = make_source(adapter="ckan", endpoint="https://data.humdata.org",
                          raw={"dataset_id": "d1", "match": {"format": ["xlsx"], "name": "attacks on health care incident data"}})
        url = "https://data.humdata.org/api/3/action/package_show?id=d1"
        items = discover_items(src, FakeFetcher({url: ok(json.dumps(payload))}))
        self.assertEqual([i.external_id for i in items], ["b"])

    def test_repository_ocha_entry_keeps_reports_and_drops_navigation_and_news(self):
        import os
        from maawa_v3.registry import load_registry
        yaml_path = os.path.join(os.path.dirname(__file__), "..", "..", "config", "sources.yaml")
        src = next(s for s in load_registry(yaml_path) if s.id == "ocha-humanitarian-situation-updates")
        base = "https://www.ochaopt.org"
        page = """<html><body>
<a href="#main-content">Skip to main content</a><a href="/about-us">About Us</a><a href="/data">Data</a>
<a href="/he">עברית</a><a href="/page/contacts">Contact us</a><a href="/page/privacy">Privacy Notice</a>
<a href="/content/humanitarian-situation-report-3-december-2026">Humanitarian Situation Report</a>
<a href="/content/reported-impact-snapshot-gaza-strip-2-december-2026">Snapshot</a>
<a href="/content/un-relief-chief-urges-security-council-action">News story</a>
<a href="/content/helping-children-in-the-west-bank-catch-up-on-learning">Story</a>
</body></html>"""
        items = discover_items(src, FakeFetcher({src.endpoint: ok(page)}))
        self.assertEqual([i.url for i in items], [
            base + "/content/humanitarian-situation-report-3-december-2026",
            base + "/content/reported-impact-snapshot-gaza-strip-2-december-2026"])

    def test_manual_source_yields_nothing_automatically(self):
        self.assertEqual(discover_items(make_source(adapter="manual", endpoint=None), FakeFetcher({})), [])

    def test_unavailable_listing_is_reported_not_raised_as_data(self):
        src = make_source(adapter="ckan", endpoint="https://data.humdata.org", raw={"dataset_id": "d1"})
        url = "https://data.humdata.org/api/3/action/package_show?id=d1"
        from maawa_v3.fetch import Response
        with self.assertRaisesRegex(AdapterError, "403"):
            discover_items(src, FakeFetcher({url: Response(403, {}, b"")}))


if __name__ == "__main__":
    unittest.main()
