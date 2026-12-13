import copy
import json
import unittest
from pathlib import Path

from citizen.kernel import Rejected
from citizen.ontology import validate_graph, validate_ontology

SPEC = json.loads((Path(__file__).resolve().parents[1] / "examples" / "civitas_ontology.json")
                  .read_text(encoding="utf-8"))


def provenance(source="sensor://demo/17", observed="2026-12-13T08:15:00Z",
               valid_from="2026-12-13T08:00:00Z", valid_to=None,
               verification="observed", confidence=0.98):
    return {"source_ref": source, "observed_at": observed,
            "valid_time": {"from": valid_from, "to": valid_to},
            "confidence": confidence, "verification": verification}


def graph():
    return {
        "objects": [
            {"id": "city.hub", "type": "Facility", "state": "operational",
             "props": {"name": "Városi átemelő", "facility_kind": "water", "lat": 47.5, "lon": 19.0},
             "provenance": provenance("asset-register://demo/12", verification="human_verified")},
            {"id": "city.pressure", "type": "Sensor", "state": "active",
             "props": {"name": "Nyomásmérő", "sensor_kind": "pressure", "sampling_seconds": 60},
             "provenance": provenance()},
            {"id": "city.pressure.obs", "type": "Observation",
             "props": {"name": "Nyomás 08:15", "metric": "pressure", "value": 3.2, "unit": "bar", "quality": "valid"},
             "provenance": provenance()},
            {"id": "logistics.load", "type": "Shipment", "state": "in_transit",
             "props": {"name": "Bemutató szállítmány", "weight_kg": 1200, "eta": "2026-12-13T12:00:00Z"},
             "provenance": provenance("tms://synthetic/LOAD-01", verification="unverified")},
            {"id": "park.line", "type": "ProductionLine", "state": "maintenance",
             "props": {"name": "Mintagyártósor", "process_code": "PACK-01", "rated_output": 50, "output_unit": "unit/h"},
             "provenance": provenance("mes://synthetic/line-1")},
        ],
        "relationships": [
            {"source": "city.hub", "type": "measured_by", "target": "city.pressure"},
            {"source": "city.pressure.obs", "type": "observes", "target": "city.hub"},
            {"source": "city.pressure.obs", "type": "affects", "target": "city.hub"},
        ],
    }


class TestCivitasOntology(unittest.TestCase):
    def test_shared_ontology_accepts_city_logistics_and_industry(self):
        self.assertIs(validate_ontology(SPEC), SPEC)
        result = validate_graph(SPEC, graph())
        self.assertEqual(result["objects"], 5)
        self.assertEqual(result["relationships"], 3)
        self.assertEqual(result["domains"], ["city", "core", "industrial", "logistics"])
        self.assertEqual(result["evidence_coverage"], 1.0)

    def test_inherited_required_properties_are_enforced(self):
        twin = graph()
        twin["objects"][0]["props"].pop("name")
        with self.assertRaisesRegex(Rejected, "missing required property"):
            validate_graph(SPEC, twin)

    def test_relationship_endpoint_type_is_enforced(self):
        twin = graph()
        twin["relationships"][0]["target"] = "logistics.load"
        with self.assertRaisesRegex(Rejected, "invalid endpoint types"):
            validate_graph(SPEC, twin)

    def test_dangling_edges_and_duplicate_edges_rejected(self):
        twin = graph()
        twin["relationships"][0]["target"] = "missing.sensor"
        with self.assertRaisesRegex(Rejected, "dangling"):
            validate_graph(SPEC, twin)
        twin = graph()
        twin["relationships"].append(copy.deepcopy(twin["relationships"][0]))
        with self.assertRaisesRegex(Rejected, "duplicate relationship"):
            validate_graph(SPEC, twin)

    def test_bitemporal_provenance_requires_timezone_and_valid_range(self):
        twin = graph()
        twin["objects"][0]["provenance"]["observed_at"] = "2026-12-13T08:15:00"
        with self.assertRaisesRegex(Rejected, "timezone"):
            validate_graph(SPEC, twin)
        twin = graph()
        twin["objects"][0]["provenance"]["valid_time"] = {
            "from": "2026-12-14T00:00:00Z", "to": "2026-12-13T00:00:00Z"}
        with self.assertRaisesRegex(Rejected, "ends before"):
            validate_graph(SPEC, twin)

    def test_confidence_is_bounded_and_state_is_domain_specific(self):
        twin = graph()
        twin["objects"][0]["provenance"]["confidence"] = 1.01
        with self.assertRaisesRegex(Rejected, "confidence"):
            validate_graph(SPEC, twin)
        twin = graph()
        twin["objects"][0]["state"] = "in_transit"
        with self.assertRaisesRegex(Rejected, "invalid state"):
            validate_graph(SPEC, twin)

    def test_controlled_vocabulary_and_units_are_typed(self):
        twin = graph()
        twin["objects"][0]["props"]["facility_kind"] = "airport"
        with self.assertRaisesRegex(Rejected, "controlled vocabulary"):
            validate_graph(SPEC, twin)
        twin = graph()
        twin["objects"][1]["props"]["sampling_seconds"] = True
        with self.assertRaisesRegex(Rejected, "integer"):
            validate_graph(SPEC, twin)

    def test_required_relationship_cardinality(self):
        spec = copy.deepcopy(SPEC)
        spec["relationships"]["measured_by"]["min_per_source"] = 1
        twin = graph()
        twin["relationships"] = [e for e in twin["relationships"] if e["type"] != "measured_by"]
        with self.assertRaisesRegex(Rejected, "cardinality"):
            validate_graph(spec, twin)

    def test_inheritance_cycles_and_bad_relationships_fail_closed(self):
        spec = copy.deepcopy(SPEC)
        spec["types"]["Thing"]["extends"] = "Place"
        with self.assertRaisesRegex(Rejected, "cycle"):
            validate_ontology(spec)
        spec = copy.deepcopy(SPEC)
        spec["relationships"]["operated_by"]["source"] = ["NotAType"]
        with self.assertRaisesRegex(Rejected, "source types"):
            validate_ontology(spec)

    def test_sensitive_field_flag_is_ontology_metadata(self):
        prop = SPEC["types"]["Shipment"]["properties"]["load_reference"]
        self.assertTrue(prop["sensitive"])


if __name__ == "__main__":
    unittest.main()
