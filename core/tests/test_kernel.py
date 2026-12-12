import json
import unittest
from pathlib import Path

from citizen.kernel import Kernel, Rejected

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class TestKernelTwoTenants(unittest.TestCase):
    def test_same_core_two_tenants(self):
        for model, lead, worker in [
            ("model_nyirbator.json", "intezmenyvezeto", "karbantarto"),
            ("model_kkv.json", "telephelyvezeto", "karbantarto"),
        ]:
            kernel = Kernel(load(model))
            boss = {"id": "boss-1", "role": lead}
            tech = {"id": "tech-1", "role": worker}
            kernel.create_object(boss, "site-1", "Site", "active",
                                 {"name": "Telephely", "lat": 47.99, "lon": 22.08})
            kernel.create_object(tech, "inc-1", "Incident", "reported", {"site": "site-1"})
            kernel.link(tech, "inc-1", "reported_at", "site-1")
            kernel.apply(boss, "assign_incident", "inc-1", {"assignee": "tech-1"})
            kernel.apply(tech, "resolve_incident", "inc-1", {"note": "javítva"})
            result = kernel.apply(boss, "close_incident", "inc-1")
            self.assertEqual(result["state"], "closed")
            self.assertTrue(kernel.verify_chain())
            geo = kernel.geojson()
            self.assertEqual(geo["features"][0]["geometry"]["coordinates"], [22.08, 47.99])

    def test_unauthorized_role_rejected(self):
        kernel = Kernel(load("model_nyirbator.json"))
        guard = {"id": "g-1", "role": "szolgaltato"}
        kernel.create_object(guard, "inc-1", "Incident", "reported")
        with self.assertRaises(Rejected):
            kernel.apply(guard, "assign_incident", "inc-1", {"assignee": "x"})

    def test_invalid_transition_rejected(self):
        kernel = Kernel(load("model_nyirbator.json"))
        boss = {"id": "b", "role": "intezmenyvezeto"}
        kernel.create_object(boss, "inc-1", "Incident", "reported")
        with self.assertRaises(Rejected):
            kernel.apply(boss, "close_incident", "inc-1")

    def test_required_field_enforced(self):
        kernel = Kernel(load("model_nyirbator.json"))
        boss = {"id": "b", "role": "intezmenyvezeto"}
        kernel.create_object(boss, "inc-1", "Incident", "reported")
        with self.assertRaises(Rejected):
            kernel.apply(boss, "assign_incident", "inc-1", {})

    def test_time_travel(self):
        kernel = Kernel(load("model_kkv.json"))
        boss = {"id": "b", "role": "telephelyvezeto"}
        tech = {"id": "t", "role": "karbantarto"}
        kernel.create_object(boss, "inc-1", "Incident", "reported")
        kernel.apply(boss, "assign_incident", "inc-1", {"assignee": "t"})
        kernel.apply(tech, "resolve_incident", "inc-1", {"note": "kész"})
        self.assertEqual(kernel.state_at(1)["inc-1"]["state"], "reported")
        self.assertEqual(kernel.state_at(2)["inc-1"]["state"], "assigned")
        self.assertEqual(kernel.state_at(3)["inc-1"]["state"], "resolved")

    def test_tamper_breaks_chain(self):
        kernel = Kernel(load("model_kkv.json"))
        boss = {"id": "b", "role": "telephelyvezeto"}
        kernel.create_object(boss, "inc-1", "Incident", "reported")
        kernel.db.execute("UPDATE events SET payload='{}' WHERE seq=1")
        kernel.db.commit()
        self.assertFalse(kernel.verify_chain())


if __name__ == "__main__":
    unittest.main()


class TestHardening(unittest.TestCase):
    def test_unknown_relation_rejected(self):
        kernel = Kernel(load("model_nyirbator.json"))
        boss = {"id": "b", "role": "intezmenyvezeto"}
        kernel.create_object(boss, "site-1", "Site", "active")
        kernel.create_object(boss, "inc-1", "Incident", "reported")
        with self.assertRaises(Rejected):
            kernel.link(boss, "inc-1", "teleports_to", "site-1")
