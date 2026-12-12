import os
import tempfile
import textwrap
import unittest

from maawa_v3.registry import RegistryError, load_registry, can_publish, can_send_to_llm

REPO_YAML = os.path.join(os.path.dirname(__file__), "..", "..", "config", "sources.yaml")


def write(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8")
    f.write(textwrap.dedent(text))
    f.close()
    return f.name


BASE = """
version: 1
sources:
  - id: a
    name: A
    wave: 1
    adapter: file_url
    endpoint: https://example.org/a.csv
    category: demolitions
    license: {status: %s, reviewed_by: %s, reviewed_on: %s}
    publishable: %s
"""


class RegistryTest(unittest.TestCase):
    def test_repository_registry_loads_and_every_publishable_source_has_a_recorded_review(self):
        sources = load_registry(REPO_YAML)
        self.assertGreaterEqual(len(sources), 16)
        # load_registry itself rejects publishable sources without a cleared license and reviewer/date
        # sources that are not configured yet (no endpoint) must stay unpublishable
        self.assertFalse(any(can_publish(s) for s in sources if not s.endpoint and s.adapter != "manual"))

    def test_publishable_requires_cleared_license(self):
        path = write(BASE % ("pending_review", "x", "2026-12-12", "true"))
        with self.assertRaisesRegex(RegistryError, "publishable"):
            load_registry(path)

    def test_publishable_requires_reviewer_and_date(self):
        path = write(BASE % ("cleared", "null", "null", "true"))
        with self.assertRaisesRegex(RegistryError, "reviewed_by"):
            load_registry(path)

    def test_cleared_and_reviewed_source_is_publishable_and_llm_allowed(self):
        path = write(BASE % ("cleared", "me", "2026-12-12", "true"))
        (s,) = load_registry(path)
        self.assertTrue(can_publish(s))
        self.assertTrue(can_send_to_llm(s))

    def test_aggregates_only_is_publishable_for_aggregates_but_not_records_or_llm(self):
        path = write(BASE % ("cleared_aggregates_only", "me", "2026-12-12", "true"))
        (s,) = load_registry(path)
        self.assertTrue(can_publish(s, aggregate=True))
        self.assertFalse(can_publish(s, aggregate=False))
        self.assertFalse(can_send_to_llm(s))

    def test_unknown_adapter_and_duplicate_ids_are_rejected(self):
        bad = BASE % ("pending_review", "null", "null", "false")
        with self.assertRaisesRegex(RegistryError, "adapter"):
            load_registry(write(bad.replace("file_url", "carrier_pigeon")))
        dup = bad + bad.split("sources:")[1]
        with self.assertRaisesRegex(RegistryError, "duplicate"):
            load_registry(write(dup))

    def test_llm_never_allowed_for_non_cleared_status(self):
        for status in ("pending_review", "private_only", "blocked"):
            path = write(BASE % (status, "null", "null", "false"))
            (s,) = load_registry(path)
            self.assertFalse(can_send_to_llm(s), status)
            self.assertFalse(can_publish(s), status)


if __name__ == "__main__":
    unittest.main()
