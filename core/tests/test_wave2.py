import unittest

from citizen.data_health import health_report
from citizen.entity_resolution import EntityResolver
from citizen.security_markings import filter_records


def record(metric, site="furdo", period="2026-11"):
    return {"site": site, "period": period, "metric": metric,
            "value": 100, "unit": "HUF",
            "lineage": {"file": "x", "row": 1, "sha256": "h"}}


class TestMarkings(unittest.TestCase):
    def test_role_and_purpose_filter(self):
        records = [record("energia"), record("őrzés"), record("költség")]
        guard = filter_records(records, "szolgaltato", "elemzes")
        self.assertEqual(len(guard["records"]), 1)
        self.assertEqual(guard["withheld"], 2)
        mayor = filter_records(records, "polgarmester", "audit")
        self.assertEqual(len(mayor["records"]), 3)


class TestHealth(unittest.TestCase):
    def test_coverage_state(self):
        records = [record("energia", "furdo", "2026-10"),
                   record("energia", "furdo", "2026-11")]
        report = health_report(records, ["furdo", "kemping"],
                               ["2026-10", "2026-11"], "energia")
        self.assertEqual(report["coverage"], 0.5)
        self.assertEqual(report["state_hu"], "piros")
        self.assertEqual(len(report["missing"]), 2)


class TestEntityResolution(unittest.TestCase):
    def setUp(self):
        self.resolver = EntityResolver([
            {"id": "furdo", "name": "Sárkány Wellness és Gyógyfürdő",
             "aliases": ["fürdő"], "address": "Fürdő u. 1."},
            {"id": "kemping", "name": "Sárkány Apartman és Kemping",
             "aliases": ["kemping"], "address": "Fürdő u. 3."}])

    def test_exact_and_address(self):
        self.assertEqual(self.resolver.resolve("Fürdő")["entity_id"], "furdo")
        self.assertEqual(
            self.resolver.resolve("Fürdő u. 3.")["entity_id"], "kemping")

    def test_similarity_is_proposal_then_learned(self):
        result = self.resolver.resolve("Sárkány Wellness Gyógyfürdő")
        self.assertIn(result["status"], ("proposal", "resolved"))
        self.resolver.learn("Sárkány Wellness Gyógyfürdő", "furdo")
        learned = self.resolver.resolve("Sárkány Wellness Gyógyfürdő")
        self.assertEqual(learned["method"], "learned_alias")

    def test_unknown_unresolved(self):
        self.assertEqual(
            self.resolver.resolve("Ismeretlen telephely XYZ")["status"],
            "unresolved")


if __name__ == "__main__":
    unittest.main()
