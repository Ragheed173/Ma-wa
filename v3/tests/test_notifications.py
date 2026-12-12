import unittest

import mongomock

from maawa_v3.notifications import (NotificationError, build_digest, list_unread, mark_read, notify,
                                    notify_discovery_summary, send_digest)
from maawa_v3.release import approve, build_candidate, publish, rollback
from helpers import add_validated, publishable_source

DAY = "2026-12-12T00:00:00Z"


class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.db = mongomock.MongoClient().maawa_v3

    def test_kinds_map_to_system_workflow_or_release_categories(self):
        notify(self.db, "kafka_failure", "Kafka down", at=DAY)
        notify(self.db, "approval_required", "Review release r1", at=DAY)
        notify(self.db, "release_published", "Release r1 published", at=DAY)
        cats = {n["kind"]: n["category"] for n in self.db.notifications.find({})}
        self.assertEqual(cats, {"kafka_failure": "system", "approval_required": "workflow", "release_published": "release"})

    def test_unknown_kind_is_refused(self):
        with self.assertRaises(NotificationError):
            notify(self.db, "made_up", "x")

    def test_unread_list_and_mark_read(self):
        n1 = notify(self.db, "source_unavailable", "OCHA unavailable", at=DAY)
        notify(self.db, "backup_completed", "Backup ok", at=DAY)
        self.assertEqual(len(list_unread(self.db)), 2)
        mark_read(self.db, n1, actor="admin")
        self.assertEqual([n["kind"] for n in list_unread(self.db)], ["backup_completed"])

    def test_discovery_summary_creates_workflow_and_system_notifications(self):
        notify_discovery_summary(self.db, {"new_snapshots": 2, "unavailable": 1, "rejected": 0, "started": DAY})
        kinds = sorted(n["kind"] for n in self.db.notifications.find({}))
        self.assertEqual(kinds, ["new_dataset_discovered", "source_unavailable"])
        notify_discovery_summary(self.db, {"new_snapshots": 0, "unavailable": 0, "rejected": 0, "started": DAY})
        self.assertEqual(self.db.notifications.count_documents({}), 2)

    def test_digest_separates_system_failures_from_workflow_and_release(self):
        notify(self.db, "kafka_failure", "Kafka down", at=DAY)
        notify(self.db, "approval_required", "Review r1", at=DAY)
        text = build_digest(self.db, since="2026-12-11T00:00:00Z")
        self.assertLess(text.index("SYSTEM"), text.index("WORKFLOW"))
        self.assertIn("Kafka down", text)
        self.assertIn("not verified humanitarian information", text)

    def test_send_digest_sends_once_and_skips_when_empty(self):
        sent = []
        notify(self.db, "approval_required", "Review r1", at=DAY)
        send_digest(self.db, lambda to, subject, body: sent.append((to, subject, body)), to="me@example.org", since="2026-12-11T00:00:00Z")
        send_digest(self.db, lambda to, subject, body: sent.append((to, subject, body)), to="me@example.org", since="2026-12-11T00:00:00Z")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "me@example.org")

    def test_release_workflow_emits_notifications(self):
        A = publishable_source("src-a")
        add_validated(self.db, "src-a", [("1", {"event_date": "2026-01-05", "governorate": "Jenin", "measures": {}})])
        build_candidate(self.db, {"src-a": A}, actor="admin", release_id="r1", now=DAY)
        approve(self.db, "r1", actor="admin", confirm="r1")
        publish(self.db, {"src-a": A}, "r1", actor="admin", now=DAY)
        kinds = [n["kind"] for n in self.db.notifications.find({})]
        self.assertEqual(kinds, ["approval_required", "release_published"])


if __name__ == "__main__":
    unittest.main()
