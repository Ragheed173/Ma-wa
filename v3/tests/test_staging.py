import tempfile
import unittest

import mongomock

from maawa_v3.db import ensure_indexes
from maawa_v3.discovery import ingest_manual
from maawa_v3.lifecycle import transition
from maawa_v3.staging import StagingError, confirm_mapping, stage_snapshot
from maawa_v3.storage import LocalRawStore
from helpers import make_source, xlsx_bytes

CFG = {"identity_fields": ["record_id"], "required": ["event_date"]}
V1 = "ID,Date,Governorate,Structures\n1,2026-01-01,Jenin,2\n2,2026-01-02,Jenin,3\n"
V2 = "ID,Date,Governorate,Structures\n1,2026-01-01,Jenin,2\n2,2026-01-02,Jenin,9\n3,2026-02-01,Tulkarm,1\n"
RENAMED = "ID,Date,Governorate,Buildings\n1,2026-01-01,Jenin,2\n"
MAPPING = {"ID": "record_id", "Date": "event_date", "Governorate": "governorate", "Structures": "measure:structures"}


class StagingTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3
        ensure_indexes(self.db)
        self.store = LocalRawStore(tempfile.mkdtemp(prefix="maawa-raw-"))
        self.src = make_source(id="s1", adapter="manual", endpoint=None, raw=CFG)

    def ingest(self, text, name="f.csv"):
        data = text.encode() if isinstance(text, str) else text
        return ingest_manual(self.src, name, data, self.store, self.db, actor="t")["_id"]

    def state(self, sid):
        return self.db.snapshots.find_one({"_id": sid})["state"]

    def test_unknown_schema_requires_mapping_and_produces_no_records(self):
        sid = self.ingest(V1)
        out = stage_snapshot(self.db, self.store, self.src, sid)
        self.assertEqual(out["status"], "mapping_required")
        self.assertEqual(self.state(sid), "MAPPING_REQUIRED")
        self.assertEqual(self.db.staged_records.count_documents({}), 0)
        schema = self.db.schemas.find_one({"snapshot_id": sid})
        self.assertEqual(schema["suggestions"]["Date"]["target"], "event_date")

    def test_ai_suggestions_fill_gaps_only_and_are_never_applied(self):
        class FakeAI:
            max_input_chars = 10_000

            def call(self, source, task, system, user):
                from maawa_v3.ai.client import AIResult
                return AIResult("fake", {"mappings": [{"column": "Place", "target": "locality", "confidence": "high", "evidence": "place names"},
                                                       {"column": "Date", "target": "description", "confidence": "high", "evidence": "wrong"}]})

        src = make_source(id="s3", adapter="manual", endpoint=None, license_status="cleared", publishable=True,
                          raw={**CFG, "license": {"status": "cleared", "reviewed_by": "me", "reviewed_on": "2026-12-12"}})
        csv = "ID,Date,Place,Structures\n1,2026-01-01,Jenin,2\n"
        sid = ingest_manual(src, "f.csv", csv.encode(), self.store, self.db, actor="t")["_id"]
        out = stage_snapshot(self.db, self.store, src, sid, ai_client=FakeAI())
        self.assertEqual(out["status"], "mapping_required")
        sug = self.db.schemas.find_one({"snapshot_id": sid})["suggestions"]
        self.assertEqual((sug["Date"]["target"], sug["Date"]["source"]), ("event_date", "rules"))  # rules win
        self.assertEqual((sug["Place"]["target"], sug["Place"]["source"]), ("locality", "ai"))     # AI fills the gap
        self.assertEqual(self.db.mappings.count_documents({}), 0)                                    # nothing applied

    def test_ai_is_skipped_for_sources_that_are_not_cleared(self):
        class Boom:
            max_input_chars = 10

            def call(self, *a, **k):
                raise AssertionError("must not be called")

        sid = self.ingest(V1)
        stage_snapshot(self.db, self.store, self.src, sid, ai_client=Boom())  # src is pending_review: no AI call
        self.assertEqual(self.state(sid), "MAPPING_REQUIRED")

    def test_confirmed_mapping_unlocks_validation_and_report(self):
        sid = self.ingest(V1)
        stage_snapshot(self.db, self.store, self.src, sid)
        confirm_mapping(self.db, self.src, sid, MAPPING, actor="admin")
        self.assertEqual(self.state(sid), "STAGED")
        out = stage_snapshot(self.db, self.store, self.src, sid)
        self.assertEqual(out["status"], "validated")
        self.assertEqual(self.state(sid), "VALIDATED")
        self.assertEqual(self.db.staged_records.count_documents({"snapshot_id": sid}), 2)
        report = self.db.validation_reports.find_one({"snapshot_id": sid})
        self.assertEqual(report["stats"]["valid"], 2)
        self.assertEqual(report["diff"]["counts"]["added"], 2)
        self.assertIsNone(report["baseline_snapshot_id"])

    def test_invalid_mapping_is_rejected_and_state_is_unchanged(self):
        sid = self.ingest(V1)
        stage_snapshot(self.db, self.store, self.src, sid)
        with self.assertRaises(Exception):
            confirm_mapping(self.db, self.src, sid, {"Date": "event_date"}, actor="admin")  # identity unmapped
        self.assertEqual(self.state(sid), "MAPPING_REQUIRED")

    def test_next_version_with_same_schema_reuses_mapping_and_diffs_against_baseline(self):
        first = self.ingest(V1)
        stage_snapshot(self.db, self.store, self.src, first)
        confirm_mapping(self.db, self.src, first, MAPPING, actor="admin")
        stage_snapshot(self.db, self.store, self.src, first)
        second = self.ingest(V2)
        out = stage_snapshot(self.db, self.store, self.src, second)
        self.assertEqual(out["status"], "validated")
        report = self.db.validation_reports.find_one({"snapshot_id": second})
        self.assertEqual(report["baseline_snapshot_id"], first)
        self.assertEqual(report["diff"]["counts"], {"added": 1, "changed": 1, "missing": 0, "unchanged": 1, "conflicting": 0})
        self.assertEqual(report["diff"]["added"], ["3"])
        self.assertEqual(report["diff"]["changed"], ["2"])

    def test_changed_schema_fails_closed_to_mapping_required(self):
        first = self.ingest(V1)
        stage_snapshot(self.db, self.store, self.src, first)
        confirm_mapping(self.db, self.src, first, MAPPING, actor="admin")
        stage_snapshot(self.db, self.store, self.src, first)
        second = self.ingest(RENAMED)
        out = stage_snapshot(self.db, self.store, self.src, second)
        self.assertEqual(out["status"], "mapping_required")
        self.assertEqual(self.db.staged_records.count_documents({"snapshot_id": second}), 0)

    def test_documents_are_staged_but_not_turned_into_records(self):
        sid = ingest_manual(self.src, "r.pdf", b"%PDF-1.4\n%x", self.store, self.db, actor="t")["_id"]
        out = stage_snapshot(self.db, self.store, self.src, sid)
        self.assertEqual(out["status"], "document")
        self.assertEqual(self.state(sid), "STAGED")

    def test_malformed_table_marks_snapshot_failed_with_error(self):
        sid = self.ingest("a,a\n1,2\n")
        out = stage_snapshot(self.db, self.store, self.src, sid)
        self.assertEqual(out["status"], "failed")
        snap = self.db.snapshots.find_one({"_id": sid})
        self.assertEqual(snap["state"], "FAILED")
        self.assertIn("duplicate", snap["error"])

    def test_source_without_identity_configuration_fails(self):
        src = make_source(id="s2", adapter="manual", endpoint=None, raw={})
        sid = ingest_manual(src, "f.csv", V1.encode(), self.store, self.db, actor="t")["_id"]
        stage_snapshot(self.db, self.store, src, sid)
        confirm_mapping(self.db, src, sid, MAPPING, actor="admin", require_identity=False)
        out = stage_snapshot(self.db, self.store, src, sid)
        self.assertEqual(out["status"], "failed")
        self.assertIn("identity_fields", self.db.snapshots.find_one({"_id": sid})["error"])

    def test_tampered_raw_file_fails_closed(self):
        sid = self.ingest(V1)
        key = self.db.snapshots.find_one({"_id": sid})["storage_key"]
        with open(f"{self.store.root}/{key}", "wb") as fh:
            fh.write(b"tampered")
        out = stage_snapshot(self.db, self.store, self.src, sid)
        self.assertEqual(out["status"], "failed")
        self.assertIn("fingerprint", self.db.snapshots.find_one({"_id": sid})["error"])

    def test_wrong_state_is_refused(self):
        sid = self.ingest(V1)
        transition(self.db, sid, "FAILED", actor="t")
        with self.assertRaises(StagingError):
            stage_snapshot(self.db, self.store, self.src, sid)


if __name__ == "__main__":
    unittest.main()
