import unittest

import mongomock

from maawa_v3.db import ensure_indexes
from maawa_v3.release import (ReleaseError, approve, build_candidate, current_release_view, prune_releases,
                              publish, reject, rollback)
from helpers import add_validated, make_source, publishable_source

A = publishable_source("src-a")
B = publishable_source("src-b")
PRIVATE = make_source(id="src-p")  # pending_review, not publishable

RECS_A = [("1", {"event_date": "2026-01-05", "governorate": "Jenin", "measures": {"structures": 2}}),
          ("2", {"event_date": "2026-01-20", "governorate": "Jenin", "measures": {"structures": 3}}),
          ("3", {"event_date": "2026-02-02", "governorate": "Tulkarm", "measures": {"structures": None}})]
RECS_B = [("x", {"event_date": "2026-01-09", "governorate": "Jenin", "measures": {"structures": 100}})]


def sources(*s):
    return {x.id: x for x in s}


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3
        ensure_indexes(self.db)
        self.a1 = add_validated(self.db, "src-a", RECS_A)
        self.b1 = add_validated(self.db, "src-b", RECS_B)
        self.p1 = add_validated(self.db, "src-p", RECS_B)
        self.srcs = sources(A, B, PRIVATE)

    def build(self, rid="r1", srcs=None):
        return build_candidate(self.db, srcs or self.srcs, actor="admin", release_id=rid, now="2026-12-12T00:00:00Z")

    def test_only_publishable_sources_enter_and_others_stay_private(self):
        rel = self.build()
        self.assertEqual(sorted(i["source_id"] for i in rel["inputs"]), ["src-a", "src-b"])
        self.assertEqual([e["source_id"] for e in rel["excluded"]], ["src-p"])
        self.assertEqual(self.db.snapshots.find_one({"_id": self.p1})["state"], "VALIDATED")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.a1})["state"], "IN_REVIEW")
        self.assertEqual(rel["state"], "CANDIDATE")

    def test_aggregates_are_per_source_per_month_and_region_and_never_combined(self):
        rel = self.build()
        outs = {o["source_id"]: o for o in rel["outputs"]}
        rows = {(d["month"], d["region"]): d for d in self.db[outs["src-a"]["collection"]].find({})}
        self.assertEqual(rows[("2026-01", "Jenin")]["records"], 2)
        self.assertEqual(rows[("2026-01", "Jenin")]["measures"], {"structures": 5})
        self.assertEqual(rows[("2026-02", "Tulkarm")]["measures"], {"structures": None})  # all null stays null, not zero
        self.assertNotEqual(outs["src-a"]["collection"], outs["src-b"]["collection"])
        self.assertEqual(self.db[outs["src-b"]["collection"]].find_one({})["measures"], {"structures": 100})

    def test_region_names_differing_only_by_case_or_spacing_are_one_group(self):
        db = mongomock.MongoClient().maawa_v3
        ensure_indexes(db)
        recs = [("1", {"event_date": "2026-01-05", "region": "Gaza Strip", "measures": {"n": 1}}),
                ("2", {"event_date": "2026-01-06", "region": "Gaza Strip", "measures": {"n": 1}}),
                ("3", {"event_date": "2026-01-07", "region": "Gaza strip", "measures": {"n": 1}}),
                ("4", {"event_date": "2026-01-08", "region": " Gaza  Strip ", "measures": {"n": 1}}),
                ("5", {"event_date": "2026-01-09", "region": "West Bank", "measures": {"n": 1}})]
        add_validated(db, "src-a", recs)
        rel = build_candidate(db, sources(A), actor="t")
        rows = list(db[rel["outputs"][0]["collection"]].find({}))
        by_region = {d["region"]: d for d in rows}
        self.assertEqual(sorted(by_region), ["Gaza Strip", "West Bank"])   # most common spelling is displayed
        self.assertEqual(by_region["Gaza Strip"]["records"], 4)
        self.assertEqual(by_region["Gaza Strip"]["measures"], {"n": 4})

    def test_nothing_new_or_nothing_publishable_is_refused(self):
        with self.assertRaisesRegex(ReleaseError, "no publishable"):
            build_candidate(self.db, sources(PRIVATE), actor="admin", release_id="r0", now="t")

    def test_rebuild_reuses_published_data_only_when_asked_explicitly(self):
        rel = self.build()
        approve(self.db, rel["release_id"], actor="admin", confirm=rel["release_id"])
        publish(self.db, sources(A, B), rel["release_id"], actor="admin")
        with self.assertRaisesRegex(ReleaseError, "no publishable"):
            build_candidate(self.db, sources(A, B), actor="admin", release_id="r_again", now="2026-12-13T00:00:00Z")
        again = build_candidate(self.db, sources(A, B), actor="admin", release_id="r_again",
                                now="2026-12-13T00:00:00Z", rebuild=True)
        self.assertTrue(all(i["carried_forward"] for i in again["inputs"]))
        self.assertEqual({o["source_id"]: o["count"] for o in again["outputs"]},
                         {o["source_id"]: o["count"] for o in rel["outputs"]})

    def test_same_inputs_give_identical_output_hashes(self):
        r1 = self.build("r1")
        # reset the snapshots to VALIDATED and rebuild
        self.db.snapshots.update_many({"state": "IN_REVIEW"}, {"$set": {"state": "VALIDATED"}})
        r2 = self.build("r2")
        self.assertEqual([o["hash"] for o in r1["outputs"]], [o["hash"] for o in r2["outputs"]])

    def test_publish_requires_approval_and_typed_confirmation(self):
        self.build()
        with self.assertRaisesRegex(ReleaseError, "approved"):
            publish(self.db, sources(A, B), "r1", actor="admin")
        with self.assertRaisesRegex(ReleaseError, "confirm"):
            approve(self.db, "r1", actor="admin", confirm="wrong")
        approve(self.db, "r1", actor="admin", confirm="r1", comment="looks right")
        self.assertEqual(self.db.releases.find_one({"release_id": "r1"})["state"], "APPROVED")
        approval = self.db.approvals.find_one({"release_id": "r1"})
        self.assertEqual(len(approval["inputs"]), 2)
        self.assertEqual(len(approval["outputs"]), 2)

    def test_publish_moves_pointer_and_marks_snapshots(self):
        self.build()
        approve(self.db, "r1", actor="admin", confirm="r1")
        publish(self.db, sources(A, B), "r1", actor="admin", now="2026-12-12T01:00:00Z")
        self.assertEqual(self.db.pointers.find_one({"_id": "current_release"})["release_id"], "r1")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.a1})["state"], "PUBLISHED")
        view = current_release_view(self.db)
        self.assertEqual(view["release_id"], "r1")
        self.assertEqual(sorted(o["source_id"] for o in view["outputs"]), ["src-a", "src-b"])
        self.assertNotIn("storage_key", str(view))

    def test_tampering_with_output_after_approval_blocks_publication(self):
        rel = self.build()
        approve(self.db, "r1", actor="admin", confirm="r1")
        coll = rel["outputs"][0]["collection"]
        self.db[coll].update_one({}, {"$set": {"records": 999}})
        with self.assertRaisesRegex(ReleaseError, "changed after approval"):
            publish(self.db, sources(A, B), "r1", actor="admin")
        self.assertIsNone(self.db.pointers.find_one({"_id": "current_release"}))

    def test_license_revoked_after_approval_blocks_publication(self):
        self.build()
        approve(self.db, "r1", actor="admin", confirm="r1")
        revoked = publishable_source("src-b", status="blocked") if False else make_source(id="src-b", license_status="blocked")
        with self.assertRaisesRegex(ReleaseError, "license"):
            publish(self.db, sources(A, revoked), "r1", actor="admin")
        self.assertIsNone(self.db.pointers.find_one({"_id": "current_release"}))

    def test_input_snapshot_modified_after_approval_blocks_publication(self):
        self.build()
        approve(self.db, "r1", actor="admin", confirm="r1")
        self.db.snapshots.update_one({"_id": self.a1}, {"$set": {"sha256": "0" * 64}})
        with self.assertRaisesRegex(ReleaseError, "changed after approval"):
            publish(self.db, sources(A, B), "r1", actor="admin")

    def test_reject_needs_a_reason_and_releases_snapshots_as_rejected(self):
        self.build()
        with self.assertRaisesRegex(ReleaseError, "reason"):
            reject(self.db, "r1", actor="admin", reason="")
        reject(self.db, "r1", actor="admin", reason="source scope wrong")
        self.assertEqual(self.db.releases.find_one({"release_id": "r1"})["state"], "REJECTED")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.a1})["state"], "REJECTED")
        self.assertEqual(self.db.audit_log.count_documents({"action": "release.rejected"}), 1)

    def _publish_first(self):
        self.build("r1")
        approve(self.db, "r1", actor="admin", confirm="r1")
        publish(self.db, sources(A, B), "r1", actor="admin", now="2026-12-12T01:00:00Z")

    def test_second_release_supersedes_first_and_carries_forward_untouched_sources(self):
        self._publish_first()
        a2 = add_validated(self.db, "src-a", RECS_A + [("4", {"event_date": "2026-03-01", "governorate": "Jenin", "measures": {"structures": 1}})],
                           discovered_at="2026-12-20T00:00:00Z")
        rel2 = self.build("r2", sources(A, B))
        self.assertEqual(sorted(i["source_id"] for i in rel2["inputs"]), ["src-a", "src-b"])  # src-b carried forward
        self.assertEqual({i["source_id"]: i["snapshot_id"] for i in rel2["inputs"]}["src-b"], self.b1)
        approve(self.db, "r2", actor="admin", confirm="r2")
        publish(self.db, sources(A, B), "r2", actor="admin", now="2026-12-21T00:00:00Z")
        self.assertEqual(self.db.releases.find_one({"release_id": "r1"})["state"], "SUPERSEDED")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.a1})["state"], "SUPERSEDED")
        self.assertEqual(self.db.snapshots.find_one({"_id": a2})["state"], "PUBLISHED")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.b1})["state"], "PUBLISHED")

    def test_rollback_restores_previous_release_atomically(self):
        self._publish_first()
        add_validated(self.db, "src-a", RECS_A[:1], discovered_at="2026-12-20T00:00:00Z")
        self.build("r2")
        approve(self.db, "r2", actor="admin", confirm="r2")
        publish(self.db, sources(A, B), "r2", actor="admin", now="2026-12-21T00:00:00Z")
        rollback(self.db, actor="admin", reason="bad import")
        self.assertEqual(self.db.pointers.find_one({"_id": "current_release"})["release_id"], "r1")
        self.assertEqual(self.db.releases.find_one({"release_id": "r2"})["state"], "ROLLED_BACK")
        self.assertEqual(self.db.releases.find_one({"release_id": "r1"})["state"], "PUBLISHED")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.a1})["state"], "PUBLISHED")

    def test_rollback_without_a_previous_release_is_refused(self):
        self._publish_first()
        with self.assertRaisesRegex(ReleaseError, "previous"):
            rollback(self.db, actor="admin", reason="x")
        self.assertEqual(self.db.pointers.find_one({"_id": "current_release"})["release_id"], "r1")

    def test_prune_keeps_current_and_recent_releases(self):
        self._publish_first()
        for i, day in enumerate(("20", "21", "22", "23"), start=2):
            add_validated(self.db, "src-a", RECS_A[:1], discovered_at=f"2026-12-{day}T00:00:00Z")
            self.build(f"r{i}")
            approve(self.db, f"r{i}", actor="admin", confirm=f"r{i}")
            publish(self.db, sources(A, B), f"r{i}", actor="admin", now=f"2026-12-{day}T12:00:00Z")
        dropped = prune_releases(self.db, keep=3)
        self.assertEqual(dropped, ["r1", "r2"])
        self.assertEqual(self.db.pointers.find_one({"_id": "current_release"})["release_id"], "r5")
        for o in self.db.releases.find_one({"release_id": "r1"})["outputs"]:
            self.assertEqual(self.db[o["collection"]].count_documents({}), 0)


if __name__ == "__main__":
    unittest.main()
