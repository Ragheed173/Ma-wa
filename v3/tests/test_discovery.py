import unittest

import mongomock

from maawa_v3.db import ensure_indexes
from maawa_v3.discovery import run_discovery, ingest_manual
from maawa_v3.fetch import Response
from maawa_v3.storage import LocalRawStore, sha256_hex
from helpers import FakeFetcher, make_source, ok, xlsx_bytes
import tempfile

CSV1 = "id,date\n1,2026-01-01\n"
CSV2 = "id,date\n1,2026-01-01\n2,2026-01-02\n"
URL = "https://example.org/data.csv"


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3
        ensure_indexes(self.db)
        self.store = LocalRawStore(tempfile.mkdtemp(prefix="maawa-raw-"))
        self.src = make_source(id="s1", endpoint=URL)

    def run_once(self, fetcher, sources=None):
        return run_discovery(sources or [self.src], fetcher, self.store, self.db, now="2026-12-12T00:00:00Z")

    def test_first_run_stores_file_privately_and_records_snapshot(self):
        summary = self.run_once(FakeFetcher({URL: ok(CSV1, etag='"v1"')}))
        self.assertEqual(summary["new_snapshots"], 1)
        snap = self.db.snapshots.find_one({"source_id": "s1"})
        self.assertEqual(snap["sha256"], sha256_hex(CSV1.encode()))
        self.assertEqual(snap["state"], "DISCOVERED")
        self.assertEqual(snap["file_type"], "csv")
        self.assertEqual(snap["url"], URL)
        self.assertEqual(snap["size"], len(CSV1))
        self.assertFalse(snap["publishable"])
        self.assertEqual(snap["license_status"], "pending_review")
        self.assertEqual(self.store.get(snap["storage_key"]), CSV1.encode())
        self.assertEqual(self.db.audit_log.count_documents({"action": "snapshot.discovered"}), 1)

    def test_rerun_with_identical_content_creates_nothing(self):
        f = FakeFetcher({URL: ok(CSV1)})
        self.run_once(f)
        summary = self.run_once(f)
        self.assertEqual(summary["new_snapshots"], 0)
        self.assertEqual(summary["unchanged"], 1)
        self.assertEqual(self.db.snapshots.count_documents({}), 1)

    def test_changed_content_creates_exactly_one_new_snapshot_linked_to_previous(self):
        self.run_once(FakeFetcher({URL: ok(CSV1)}))
        self.run_once(FakeFetcher({URL: ok(CSV2)}))
        snaps = list(self.db.snapshots.find({}).sort("discovered_at", 1))
        self.assertEqual(len(snaps), 2)
        newest = [s for s in snaps if s["sha256"] == sha256_hex(CSV2.encode())][0]
        self.assertEqual(newest["previous_sha256"], sha256_hex(CSV1.encode()))

    def test_conditional_request_headers_are_sent_after_first_run(self):
        self.run_once(FakeFetcher({URL: ok(CSV1, etag='"v1"', last_modified="Mon, 01 Jan 2026 00:00:00 GMT")}))
        f = FakeFetcher({URL: Response(304, {}, b"")})
        summary = self.run_once(f)
        data_requests = [r for r in f.requests if not r[0].endswith("/robots.txt")]
        self.assertEqual(data_requests[0][1].get("If-None-Match"), '"v1"')
        self.assertEqual(summary["unchanged"], 1)
        self.assertEqual(self.db.source_status.find_one({"source_id": "s1"})["availability"], "available")

    def test_refusals_mark_source_unavailable_and_never_raise_or_store(self):
        for status in (202, 401, 403, 429):
            f = FakeFetcher({URL: Response(status, {}, b"")})
            summary = self.run_once(f)
            self.assertEqual(summary["unavailable"], 1, status)
            self.assertEqual(len([r for r in f.requests if not r[0].endswith("/robots.txt")]), 1, "no retry around a refusal")
        self.assertEqual(self.db.snapshots.count_documents({}), 0)
        self.assertEqual(self.db.source_status.find_one({"source_id": "s1"})["availability"], "unavailable")

    def test_one_failing_source_does_not_stop_the_others(self):
        other = make_source(id="s2", endpoint="https://example.org/other.csv")
        f = FakeFetcher({"https://example.org/other.csv": ok(CSV2)})  # s1's URL 404s
        summary = self.run_once(f, [self.src, other])
        self.assertEqual(summary["new_snapshots"], 1)
        self.assertEqual(summary["unavailable"], 1)

    def test_unsafe_content_is_rejected_not_stored(self):
        f = FakeFetcher({URL: ok("<html><body>login</body></html>")})
        summary = self.run_once(f)
        self.assertEqual(summary["rejected"], 1)
        self.assertEqual(self.db.snapshots.count_documents({}), 0)
        self.assertEqual(self.db.audit_log.count_documents({"action": "file.rejected"}), 1)

    def test_page_watch_pages_may_be_html(self):
        src = make_source(id="p1", adapter="page_watch", endpoint="https://example.org/updates",
                          raw={"link_pattern": "update-\\d+"})
        page = "<html><body><a href='/update-1'>1</a></body></html>"
        f = FakeFetcher({"https://example.org/updates": ok(page),
                         "https://example.org/update-1": ok("<html><body>Report text</body></html>")})
        summary = self.run_once(f, [src])
        self.assertEqual(summary["new_snapshots"], 1)
        self.assertEqual(self.db.snapshots.find_one({})["file_type"], "html")

    def test_same_bytes_from_two_sources_are_two_snapshots_one_per_source(self):
        other = make_source(id="s2", endpoint="https://example.org/mirror.csv")
        f = FakeFetcher({URL: ok(CSV1), "https://example.org/mirror.csv": ok(CSV1)})
        self.run_once(f, [self.src, other])
        self.assertEqual(self.db.snapshots.count_documents({}), 2)

    def test_manual_sources_are_not_checked_and_drop_a_stale_status_from_an_older_setup(self):
        src = make_source(id="m2", adapter="manual", endpoint=None)
        self.db.source_status.insert_one({"source_id": "m2", "availability": "unavailable", "detail": "old config error"})
        summary = self.run_once(FakeFetcher({}), [src])
        self.assertEqual(summary["sources_checked"], 0)
        self.assertEqual(self.db.source_status.count_documents({"source_id": "m2"}), 0)

    def test_manual_ingest_records_manual_provenance(self):
        src = make_source(id="m1", adapter="manual", endpoint=None)
        snap = ingest_manual(src, "report.xlsx", xlsx_bytes(), self.store, self.db, actor="me", now="2026-12-12T00:00:00Z")
        self.assertEqual(snap["acquisition"], "manual")
        self.assertEqual(snap["file_type"], "xlsx")
        again = ingest_manual(src, "report.xlsx", xlsx_bytes(), self.store, self.db, actor="me", now="2026-12-12T00:00:00Z")
        self.assertEqual(again["_id"], snap["_id"])
        self.assertEqual(self.db.snapshots.count_documents({}), 1)

    def test_unique_index_blocks_duplicate_fingerprint_per_source(self):
        self.run_once(FakeFetcher({URL: ok(CSV1)}))
        snap = self.db.snapshots.find_one({})
        dup = {k: v for k, v in snap.items() if k != "_id"}
        with self.assertRaises(Exception):
            self.db.snapshots.insert_one(dup)


if __name__ == "__main__":
    unittest.main()
