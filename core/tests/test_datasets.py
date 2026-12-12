import sqlite3
import unittest

from citizen.datasets import DatasetStore


def record(value, period="2026-11"):
    return {"site": "furdo", "period": period, "metric": "energia",
            "value": value, "unit": "HUF",
            "lineage": {"file": "x.csv", "row": 2, "sha256": "h"}}


class TestDatasets(unittest.TestCase):
    def setUp(self):
        self.store = DatasetStore(sqlite3.connect(":memory:"))

    def test_commit_branch_diff_rollback(self):
        v1 = self.store.commit([record(100)], note="import 1")
        self.store.branch("forgatokonyv-a")
        v2 = self.store.commit([record(120), record(50, "2026-12")],
                               branch="forgatokonyv-a", note="szimuláció")
        diff = self.store.diff(v1["version_id"], v2["version_id"])
        self.assertEqual(len(diff["added"]), 1)
        self.assertEqual(diff["changed"][0]["to"], 120)
        self.assertEqual(self.store.head("main"), v1["version_id"])
        self.store.rollback("forgatokonyv-a", v1["version_id"])
        self.assertEqual(self.store.head("forgatokonyv-a"),
                         v1["version_id"])
        # history is immutable: rollback does not delete v2
        self.assertEqual(len(self.store.records(v2["version_id"])), 2)

    def test_content_hash_stable(self):
        a = self.store.commit([record(100)])
        b = self.store.commit([record(100)])
        self.assertEqual(a["content_hash"], b["content_hash"])
        self.assertEqual(b["parent_id"], a["version_id"])


if __name__ == "__main__":
    unittest.main()
