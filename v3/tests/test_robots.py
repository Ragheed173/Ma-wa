import tempfile
import unittest

import mongomock

from maawa_v3.db import ensure_indexes
from maawa_v3.discovery import run_discovery
from maawa_v3.fetch import FetchError, Response
from maawa_v3.robots import RobotsChecker
from maawa_v3.storage import LocalRawStore
from helpers import FakeFetcher, make_source, ok

DISALLOW = "User-agent: *\nDisallow: /private/\n"


class RobotsTest(unittest.TestCase):
    def check(self, robots_response, url):
        f = FakeFetcher({"https://example.org/robots.txt": robots_response})
        return RobotsChecker(f).allowed(url)

    def test_disallowed_path_is_blocked_and_others_allowed(self):
        self.assertFalse(self.check(ok(DISALLOW), "https://example.org/private/x.csv"))
        self.assertTrue(self.check(ok(DISALLOW), "https://example.org/public/x.csv"))

    def test_missing_robots_means_allowed_but_server_error_means_blocked(self):
        self.assertTrue(self.check(Response(404, {}, b""), "https://example.org/x.csv"))
        self.assertFalse(self.check(Response(503, {}, b""), "https://example.org/x.csv"))

    def test_network_failure_blocks(self):
        class Boom:
            def get(self, url, headers=None):
                raise FetchError("down")

        self.assertFalse(RobotsChecker(Boom()).allowed("https://example.org/x.csv"))

    def test_robots_is_fetched_once_per_host(self):
        f = FakeFetcher({"https://example.org/robots.txt": ok(DISALLOW)})
        rc = RobotsChecker(f)
        rc.allowed("https://example.org/a")
        rc.allowed("https://example.org/b")
        self.assertEqual(len(f.requests), 1)

    def test_discovery_skips_file_url_sources_that_robots_disallows(self):
        db = mongomock.MongoClient().maawa_v3
        ensure_indexes(db)
        store = LocalRawStore(tempfile.mkdtemp(prefix="maawa-raw-"))
        src = make_source(id="s1", endpoint="https://example.org/private/data.csv")
        f = FakeFetcher({"https://example.org/robots.txt": ok(DISALLOW),
                         "https://example.org/private/data.csv": ok("a,b\n1,2\n")})
        summary = run_discovery([src], f, store, db, now="2026-12-12T00:00:00Z")
        self.assertEqual(summary["new_snapshots"], 0)
        self.assertEqual(summary["unavailable"], 1)
        self.assertNotIn("https://example.org/private/data.csv", [u for u, _ in f.requests])
        self.assertIn("robots", db.source_status.find_one({"source_id": "s1"})["detail"])

    def test_documented_api_sources_are_not_subject_to_robots(self):
        db = mongomock.MongoClient().maawa_v3
        ensure_indexes(db)
        store = LocalRawStore(tempfile.mkdtemp(prefix="maawa-raw-"))
        import json
        src = make_source(id="c1", adapter="ckan", endpoint="https://data.example.org", raw={"dataset_id": "d"})
        payload = {"success": True, "result": {"resources": [{"id": "r", "format": "CSV", "url": "https://data.example.org/f.csv"}]}}
        f = FakeFetcher({"https://data.example.org/robots.txt": ok("User-agent: *\nDisallow: /\n"),
                         "https://data.example.org/api/3/action/package_show?id=d": ok(json.dumps(payload)),
                         "https://data.example.org/f.csv": ok("a,b\n1,2\n")})
        summary = run_discovery([src], f, store, db, now="2026-12-12T00:00:00Z")
        self.assertEqual(summary["new_snapshots"], 1)


if __name__ == "__main__":
    unittest.main()
