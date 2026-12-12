import sqlite3
import unittest

from citizen.store import RecordStore


def record(site="furdo", value=100):
    return {"site": site, "period": "2026-11", "metric": "energia",
            "value": value, "unit": "HUF",
            "lineage": {"file": "x.csv", "row": 2, "sha256": "h"}}


class TestImportBatches(unittest.TestCase):
    def test_erroneous_batch_excluded_but_audited(self):
        store = RecordStore(sqlite3.connect(":memory:"))
        good = store.save_import_batch([record()], "jo.csv", "polgarmester")
        bad = store.save_import_batch([record("kemping", 999)],
                                      "rossz.csv", "polgarmester")
        self.assertEqual(len(store.all_records()), 2)
        store.mark_batch_erroneous(bad["batch_id"], "polgarmester")
        records = store.all_records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["site"], "furdo")
        batches = {b["file_name"]: b["status"]
                   for b in store.import_batches()}
        self.assertEqual(batches["rossz.csv"], "erroneous")
        actions = [e["action"] for e in store.audit_events()]
        self.assertIn("import_erroneous", actions)
        self.assertEqual(good["stored"], 1)

    def test_double_mark_rejected(self):
        store = RecordStore(sqlite3.connect(":memory:"))
        batch = store.save_import_batch([record()], "x.csv", "a")
        store.mark_batch_erroneous(batch["batch_id"], "a")
        with self.assertRaises(ValueError):
            store.mark_batch_erroneous(batch["batch_id"], "a")


if __name__ == "__main__":
    unittest.main()


class TestGodMode(unittest.TestCase):
    def test_update_delete_and_audit(self):
        store = RecordStore(sqlite3.connect(":memory:"))
        batch = store.save_import_batch([record()], "x.csv", "polgarmester")
        updated = store.god_update_record(
            "furdo", "2026-11", "energia", 250, "polgarmester")
        self.assertEqual(updated["old_value"], 100)
        self.assertEqual(store.all_records()[0]["value"], 250)
        deleted = store.god_delete_batch(batch["batch_id"], "polgarmester")
        self.assertEqual(deleted["deleted_records"], 1)
        self.assertEqual(store.all_records(), [])
        actions = [e["action"] for e in store.audit_events()]
        self.assertIn("god_update", actions)
        self.assertIn("god_delete_batch", actions)
