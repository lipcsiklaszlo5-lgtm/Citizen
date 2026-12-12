import unittest

from citizen.app import ask, load_tenant
from citizen.data_engineer import import_csv

KKV_CSV = """Telephely;Időszak;Mutató;Érték;Mértékegység
raktár;2026-08;energia;800;ezer Ft
raktár;2026-09;energia;820;ezer Ft
raktár;2026-10;energia;810;ezer Ft
raktár;2026-11;energia;1600;ezer Ft
üzem;2026-11;energia;900;ezer Ft
""".encode("utf-8")


class TestTwoTenantPilot(unittest.TestCase):
    def test_same_core_two_tenants(self):
        nyirbator = ask("Vizsgáld az energiát 2026-11-ben!",
                        load_tenant())
        self.assertEqual(nyirbator["status"], "done")
        self.assertIn("Nyírbátor", nyirbator["report_hu"])

        kkv_records = import_csv("kkv.csv", KKV_CSV).records
        kkv = ask("Vizsgáld az energiát 2026-11-ben!",
                  load_tenant("tenant_kkv.json"),
                  stored_records=kkv_records)
        self.assertEqual(kkv["status"], "done")
        self.assertIn("Minta Logisztika", kkv["report_hu"])
        self.assertIn("Központi raktár", kkv["report_hu"])
        self.assertNotIn("Nyírbátor", kkv["report_hu"])

    def test_tenant_isolation_of_sites(self):
        kkv_records = import_csv("kkv.csv", KKV_CSV).records
        result = ask("A kemping kivételével vizsgáld az energiát 2026-11-ben!",
                     load_tenant("tenant_kkv.json"),
                     stored_records=kkv_records)
        # Kemping is not a KKV site; the exclusion must not invent it.
        self.assertNotIn("kemping", str(result["taskspec"]["exclude_sites"]))


if __name__ == "__main__":
    unittest.main()


class HallucinatingProvider:
    def propose_taskspec(self, sentence, tenant):
        return {"schema_version": 1, "intent": "analyze",
                "focus_metrics": ["energia"], "exclude_metrics": [],
                "include_sites": [], "exclude_sites": ["kemping"],
                "period": {"from": "2026-11", "to": "2026-11"}}


class TestSiteSanitization(unittest.TestCase):
    def test_foreign_site_filtered(self):
        kkv_records = import_csv("kkv.csv", KKV_CSV).records
        result = ask("Vizsgáld az energiát 2026-11-ben!",
                     load_tenant("tenant_kkv.json"),
                     stored_records=kkv_records,
                     llm_provider=HallucinatingProvider())
        self.assertEqual(result["taskspec"]["exclude_sites"], [])
