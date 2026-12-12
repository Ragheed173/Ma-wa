import unittest

import mongomock

from maawa_v3.lifecycle import LifecycleError, allowed_next, transition


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3
        self.sid = self.db.snapshots.insert_one({"source_id": "s", "state": "DISCOVERED"}).inserted_id

    def test_happy_path_to_review(self):
        for state in ("STAGED", "VALIDATED", "IN_REVIEW", "PUBLISHED", "SUPERSEDED"):
            transition(self.db, self.sid, state, actor="t")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.sid})["state"], "SUPERSEDED")
        self.assertEqual(self.db.audit_log.count_documents({"action": "snapshot.state"}), 5)

    def test_illegal_transitions_are_refused_and_leave_state_unchanged(self):
        for target in ("PUBLISHED", "IN_REVIEW", "VALIDATED", "ROLLED_BACK"):
            with self.assertRaises(LifecycleError, msg=target):
                transition(self.db, self.sid, target, actor="t")
        self.assertEqual(self.db.snapshots.find_one({"_id": self.sid})["state"], "DISCOVERED")

    def test_review_can_send_back_or_reject_but_not_skip_review(self):
        for s in ("STAGED", "VALIDATED"):
            transition(self.db, self.sid, s, actor="t")
        with self.assertRaises(LifecycleError):
            transition(self.db, self.sid, "PUBLISHED", actor="t")
        transition(self.db, self.sid, "IN_REVIEW", actor="t")
        transition(self.db, self.sid, "VALIDATED", actor="t", note="changes requested")
        transition(self.db, self.sid, "IN_REVIEW", actor="t")
        transition(self.db, self.sid, "REJECTED", actor="t", note="bad data")
        self.assertEqual(allowed_next("REJECTED"), set())

    def test_failed_can_be_retried_and_unknown_states_are_refused(self):
        transition(self.db, self.sid, "FAILED", actor="t")
        transition(self.db, self.sid, "DISCOVERED", actor="t")
        with self.assertRaises(LifecycleError):
            transition(self.db, self.sid, "NOPE", actor="t")

    def test_transition_records_actor_and_note_in_audit(self):
        transition(self.db, self.sid, "STAGED", actor="alice", note="ok")
        entry = self.db.audit_log.find_one({"action": "snapshot.state"})
        self.assertEqual((entry["actor"], entry["details"]["from"], entry["details"]["to"], entry["details"]["note"]),
                         ("alice", "DISCOVERED", "STAGED", "ok"))


if __name__ == "__main__":
    unittest.main()
