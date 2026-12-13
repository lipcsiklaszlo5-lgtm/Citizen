import copy
import hashlib
import hmac
import json
import sqlite3
import time
import unittest
from pathlib import Path

from citizen.kernel import Rejected
from citizen.twin import TwinStore, verify_connector_signature

SPEC = json.loads((Path(__file__).resolve().parents[1] / "examples" / "civitas_ontology.json")
                  .read_text(encoding="utf-8"))
DIRECTOR = {"id": "director-1", "role": "polgarmester"}
WORKER = {"id": "worker-1", "role": "karbantarto"}


def evidence(source="asset://demo/1", when="2026-12-13T08:00:00Z",
             verification="observed", confidence=0.9):
    return {"source_ref": source, "observed_at": when,
            "valid_time": {"from": when, "to": None},
            "confidence": confidence, "verification": verification}


def facility_graph(object_id="city.pump"):
    return {"objects": [{"id": object_id, "type": "Facility", "state": "operational",
        "props": {"name": "Városi szivattyú", "facility_kind": "water",
                  "lat": 47.5, "lon": 19.0},
        "provenance": evidence()}], "relationships": []}


class TestTwinStore(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.store = TwinStore(self.db, SPEC)

    def tearDown(self):
        self.db.close()

    def test_persistent_upsert_and_hash_chained_audit(self):
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        self.assertTrue(self.store.audit_status("city-a")["valid"])
        self.assertEqual(self.store.audit_status("city-a")["events"], 1)
        self.assertTrue(self.store.audit_events("city-a", DIRECTOR)[0]["created_at"])
        self.assertEqual(self.store.graph("city-a", WORKER)["objects"][0]["id"], "city.pump")
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        self.assertEqual(self.store.audit_status("city-a")["events"], 2)

    def test_tenant_scope_and_source_ownership(self):
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        self.assertEqual(self.store.graph("city-b", DIRECTOR)["objects"], [])
        with self.assertRaisesRegex(Rejected, "different source"):
            self.store.put_graph("city-a", DIRECTOR, "another-source", "manual", facility_graph())

    def test_roles_and_typed_graph_are_enforced(self):
        with self.assertRaisesRegex(Rejected, "permission"):
            self.store.put_graph("city-a", WORKER, "gis-main", "gis", facility_graph())
        bad = facility_graph()
        bad["objects"][0]["props"]["facility_kind"] = "nonsense"
        with self.assertRaises(Rejected):
            self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", bad)

    def test_iot_observations_link_to_existing_city_objects(self):
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        result = self.store.ingest_observations("city-a", DIRECTOR, "pump-sensor", [{
            "id": "reading-001", "target_id": "city.pump", "metric": "pressure",
            "value": 3.2, "unit": "bar", "observed_at": "2026-12-13T08:15:00Z"}])
        self.assertEqual(result["objects"], 1)
        graph = self.store.graph("city-a", DIRECTOR)
        self.assertEqual(len(graph["objects"]), 2)
        self.assertEqual(graph["relationships"][0]["type"], "observes")
        self.assertTrue(self.store.audit_status("city-a")["valid"])

    def test_geojson_import_maps_and_drops_unmodeled_properties(self):
        result = self.store.ingest_geojson("city-a", DIRECTOR, "city-gis", {
            "type": "FeatureCollection", "features": [{"type": "Feature", "id": "lot-4",
                "geometry": {"type": "Point", "coordinates": [19.0, 47.5]},
                "properties": {"name": "Közpark", "civitas_type": "Facility",
                               "facility_kind": "park", "resident_secret": "not imported"}}]})
        self.assertEqual(result["objects"], 1)
        feature = self.store.geojson("city-a", DIRECTOR)["features"][0]
        self.assertEqual(feature["geometry"]["coordinates"], [19.0, 47.5])
        obj = self.store.graph("city-a", DIRECTOR)["objects"][0]
        self.assertNotIn("resident_secret", obj["props"])

    def test_classification_and_sensitive_fields_are_filtered(self):
        shipment = {"objects": [{"id": "logistics.load", "type": "Shipment",
            "state": "in_transit", "props": {"name": "Mintaszállítmány",
            "load_reference": "CONFIDENTIAL-REF"}, "provenance": evidence(),
            "classification": "internal"}], "relationships": []}
        self.store.put_graph("city-a", DIRECTOR, "tms-main", "tms", shipment)
        worker_graph = self.store.graph("city-a", WORKER)
        self.assertEqual(len(worker_graph["objects"]), 1)
        self.assertNotIn("load_reference", worker_graph["objects"][0]["props"])
        director_graph = self.store.graph("city-a", DIRECTOR)
        self.assertEqual(director_graph["objects"][0]["props"]["load_reference"], "CONFIDENTIAL-REF")
        restricted = copy.deepcopy(shipment)
        restricted["objects"][0]["id"] = "logistics.secure"
        restricted["objects"][0]["classification"] = "security_confidential"
        self.store.put_graph("city-a", DIRECTOR, "tms-main", "tms", restricted)
        self.assertEqual(len(self.store.graph("city-a", WORKER)["objects"]), 1)
        self.assertEqual(self.store.graph("city-a", DIRECTOR)["withheld_objects"], 0)

    def test_classification_requires_both_clearance_and_declared_purpose(self):
        finance = {"objects": [{"id": "city.budget", "type": "Observation",
            "props": {"name": "Költség adat", "metric": "budget", "value": 1,
                      "unit": "HUF"}, "provenance": evidence(),
            "classification": "finance_restricted"}], "relationships": []}
        self.store.put_graph("city-a", DIRECTOR, "finance-feed", "manual", finance)
        self.assertEqual(self.store.graph("city-a", DIRECTOR, "uzemeltetes")["objects"], [])
        self.assertEqual(len(self.store.graph("city-a", DIRECTOR, "elemzes")["objects"]), 1)

    def test_invalid_audit_chain_is_detected(self):
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        self.db.execute("UPDATE twin_audit SET payload='{}' WHERE tenant_id='city-a'")
        self.assertFalse(self.store.audit_status("city-a")["valid"])

    def test_mutated_source_snapshot_breaks_audit_integrity(self):
        result = self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        self.assertTrue(self.store.audit_status("city-a")["valid"])
        self.db.execute("UPDATE twin_batches SET payload='{}' WHERE tenant_id='city-a' AND batch_id=?",
                        (result["batch_id"],))
        self.assertFalse(self.store.audit_status("city-a")["valid"])

    def test_rejects_mutable_types_and_dangling_edge(self):
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        observation = {"objects": [{"id": "iot.obs", "type": "Observation",
            "props": {"name": "Nyomás", "metric": "pressure", "value": 2,
                      "unit": "bar"}, "provenance": evidence()}],
            "relationships": [{"source": "iot.obs", "type": "observes", "target": "absent.asset"}]}
        with self.assertRaisesRegex(Rejected, "dangling"):
            self.store.put_graph("city-a", DIRECTOR, "iot-main", "iot", observation)
        changed = facility_graph()
        changed["objects"][0]["type"] = "RoadSegment"
        changed["objects"][0].pop("state")
        changed["objects"][0]["props"] = {"name": "Másik típus"}
        with self.assertRaisesRegex(Rejected, "immutable"):
            self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", changed)

    def test_signed_connectors_require_fresh_timestamp_and_secret(self):
        secret, body, now, nonce = "s" * 40, b'{"source_kind":"gis"}', int(time.time()), "nonce-value-12345"
        material = str(now).encode() + b"." + nonce.encode() + b"." + body
        signature = "sha256=" + hmac.new(secret.encode(), material, hashlib.sha256).hexdigest()
        self.assertTrue(verify_connector_signature(secret, body, signature, str(now), nonce, now))
        self.assertFalse(verify_connector_signature(secret, body, signature, str(now - 301), nonce, now))
        self.assertFalse(verify_connector_signature("short", body, signature, str(now), nonce, now))
        self.assertFalse(verify_connector_signature(secret, body, "sha256=wrong", str(now), nonce, now))
        self.store.consume_connector_nonce("city-a", "iot-source", nonce, str(now), body)
        with self.assertRaisesRegex(Rejected, "replayed"):
            self.store.consume_connector_nonce("city-a", "iot-source", nonce, str(now), body)

    def test_source_inventory_and_audit_have_separate_permissions(self):
        self.store.put_graph("city-a", DIRECTOR, "gis-main", "gis", facility_graph())
        self.assertEqual(self.store.sources("city-a", WORKER)[0]["source_id"], "gis-main")
        with self.assertRaisesRegex(Rejected, "audit permission"):
            self.store.audit_events("city-a", WORKER)


if __name__ == "__main__":
    unittest.main()
