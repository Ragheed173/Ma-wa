import json
import os
import tempfile
import unittest

import mongomock

from maawa_v3.cli import main
from maawa_v3.storage import LocalRawStore
from helpers import FakeFetcher, ok

YAML = """
version: 1
sources:
  - id: demo
    name: Demo
    wave: 1
    adapter: file_url
    endpoint: https://example.org/d.csv
    category: demolitions
    identity_fields: [record_id]
    license: {status: pending_review}
    publishable: false
"""


class CliTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3
        self.store = LocalRawStore(tempfile.mkdtemp(prefix="maawa-raw-"))
        f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False)
        f.write(YAML)
        f.close()
        self.registry = f.name
        self.fetcher = FakeFetcher({"https://example.org/d.csv": ok("id,date\n1,2026-01-01\n")})

    def run_cli(self, *argv, out=None):
        return main(["--registry", self.registry, *argv], db=self.db, store=self.store, fetcher=self.fetcher, out=out)


    def test_discover_prints_summary_and_creates_notification(self):
        buf = []
        code = self.run_cli("discover", out=buf.append)
        self.assertEqual(code, 0)
        summary = json.loads(buf[0])
        self.assertEqual(summary["new_snapshots"], 1)
        self.assertEqual(self.db.notifications.count_documents({"kind": "new_dataset_discovered"}), 1)

    def test_stage_all_moves_discovered_snapshots_to_mapping_required(self):
        self.run_cli("discover", out=lambda s: None)
        buf = []
        self.assertEqual(self.run_cli("stage", out=buf.append), 0)
        self.assertEqual(self.db.snapshots.find_one({})["state"], "MAPPING_REQUIRED")
        self.assertEqual(self.db.notifications.count_documents({"kind": "mapping_required"}), 1)

    def test_stage_with_ai_flag_works_when_no_provider_is_configured(self):
        self.run_cli("discover", out=lambda s: None)
        buf = []
        self.assertEqual(self.run_cli("stage", "--ai", out=buf.append), 0)
        self.assertEqual(self.db.snapshots.find_one({})["state"], "MAPPING_REQUIRED")

    def test_mapping_review_lists_waiting_files_grouped_by_schema_with_suggestions(self):
        self.run_cli("discover", out=lambda s: None)
        self.run_cli("stage", out=lambda s: None)
        buf = []
        self.assertEqual(self.run_cli("mapping-review", out=buf.append), 0)
        text = "\n".join(buf)
        self.assertIn("demo", text)
        self.assertIn("1 file(s) share this schema", text)
        self.assertIn("date", text)
        self.assertIn("event_date", text)          # suggested target for the date column
        self.assertEqual(self.db.snapshots.find_one({})["state"], "MAPPING_REQUIRED")  # read-only

    def test_mapping_review_with_nothing_waiting_says_so(self):
        buf = []
        self.assertEqual(self.run_cli("mapping-review", out=buf.append), 0)
        self.assertIn("nothing waiting", "\n".join(buf).lower())

    def test_dismiss_rejects_waiting_files_whose_title_does_not_match(self):
        keep = self.db.snapshots.insert_one({"source_id": "demo", "title": "2020-2026 PSE Explosive Weapons Incident Data.xlsx",
                                             "state": "MAPPING_REQUIRED", "sha256": "a" * 64, "discovered_at": "2026-12-12T00:00:00Z"}).inserted_id
        drop = self.db.snapshots.insert_one({"source_id": "demo", "title": "2019 PSE SHCC Health Care Data.xlsx",
                                             "state": "MAPPING_REQUIRED", "sha256": "b" * 64, "discovered_at": "2026-12-12T00:00:00Z"}).inserted_id
        other = self.db.snapshots.insert_one({"source_id": "other", "title": "x", "state": "MAPPING_REQUIRED",
                                              "sha256": "c" * 64, "discovered_at": "2026-12-12T00:00:00Z"}).inserted_id
        buf = []
        self.assertEqual(self.run_cli("dismiss", "--source", "demo", "--keep-title", "explosive weapons", out=buf.append), 0)
        self.assertEqual(self.db.snapshots.find_one({"_id": keep})["state"], "MAPPING_REQUIRED")
        self.assertEqual(self.db.snapshots.find_one({"_id": drop})["state"], "REJECTED")
        self.assertEqual(self.db.snapshots.find_one({"_id": other})["state"], "MAPPING_REQUIRED")
        self.assertIn("1", "\n".join(buf))

    def test_confirm_suggested_applies_suggestions_for_named_sources_only_and_validates(self):
        self.run_cli("discover", out=lambda s: None)
        self.run_cli("stage", out=lambda s: None)
        other = self.db.snapshots.insert_one({"source_id": "other", "title": "x", "state": "MAPPING_REQUIRED",
                                              "sha256": "c" * 64, "discovered_at": "2026-12-12T00:00:00Z"}).inserted_id
        buf = []
        self.assertEqual(self.run_cli("confirm-suggested", "--source", "demo", out=buf.append), 0)
        self.assertEqual(self.db.snapshots.find_one({"source_id": "demo"})["state"], "VALIDATED")
        self.assertEqual(self.db.snapshots.find_one({"_id": other})["state"], "MAPPING_REQUIRED")
        m = self.db.mappings.find_one({"source_id": "demo"})
        self.assertEqual(m["mapping"]["id"], "record_id")
        self.assertEqual(m["confirmed_by"], "cli")
        self.assertIn("validated", "\n".join(buf))

    def test_confirm_suggested_requires_at_least_one_source(self):
        with self.assertRaises(SystemExit):
            self.run_cli("confirm-suggested", out=lambda s: None)

    def test_publish_approved_publishes_only_an_already_approved_release(self):
        from maawa_v3.release import approve, build_candidate
        from helpers import add_validated, publishable_source
        src = publishable_source("demo")
        yaml = YAML.replace("license: {status: pending_review}\n    publishable: false",
                            "license: {status: cleared, reviewed_by: me, reviewed_on: '2026-12-12'}\n    publishable: true")
        open(self.registry, "w").write(yaml)
        add_validated(self.db, "demo", [("1", {"event_date": "2026-01-05", "governorate": "Jenin", "measures": {}})])
        rel = build_candidate(self.db, {"demo": src}, actor="t", release_id="r_cli")
        buf = []
        self.assertEqual(self.run_cli("publish-approved", out=buf.append), 1)          # nothing approved yet: refuse
        self.assertEqual(self.db.releases.find_one({"release_id": "r_cli"})["state"], "CANDIDATE")
        approve(self.db, "r_cli", actor="t", confirm="r_cli")
        buf = []
        self.assertEqual(self.run_cli("publish-approved", out=buf.append), 0)
        self.assertEqual(self.db.releases.find_one({"release_id": "r_cli"})["state"], "PUBLISHED")
        self.assertIn("r_cli", "\n".join(buf))

    def test_status_reports_counts_by_state(self):
        self.run_cli("discover", out=lambda s: None)
        buf = []
        self.run_cli("status", out=buf.append)
        self.assertEqual(json.loads(buf[0])["snapshots_by_state"], {"DISCOVERED": 1})

    def test_create_user_hashes_password_and_refuses_duplicates(self):
        code = main(["--registry", self.registry, "create-user", "alice", "--role", "reviewer"], db=self.db,
                    store=self.store, fetcher=self.fetcher, out=lambda s: None, password_fn=lambda: "a long enough password")
        self.assertEqual(code, 0)
        doc = self.db.users.find_one({"username": "alice"})
        self.assertEqual(doc["role"], "reviewer")
        self.assertNotIn("a long enough password", str(doc))
        with self.assertRaises(SystemExit):
            main(["--registry", self.registry, "create-user", "alice", "--role", "admin"], db=self.db, store=self.store,
                 fetcher=self.fetcher, out=lambda s: None, password_fn=lambda: "a long enough password")

    def test_unknown_command_exits_nonzero(self):
        with self.assertRaises(SystemExit):
            self.run_cli("bogus")


if __name__ == "__main__":
    unittest.main()
