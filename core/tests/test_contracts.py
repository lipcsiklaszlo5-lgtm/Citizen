import json
import unittest
from pathlib import Path

from citizen import __version__
from citizen.contracts import ContractError, ModuleRegistry, validate

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


class TestTaskSpec(unittest.TestCase):
    def test_valid_with_negation_and_exclusion(self):
        doc = {"schema_version": 1, "intent": "analyze",
               "focus_metrics": ["energy"], "exclude_metrics": ["guarding"],
               "exclude_sites": ["sarkany-furdo"],
               "period": {"from": "2026-11", "to": "2026-11"}}
        self.assertEqual(validate("taskspec", doc), doc)

    def test_unknown_property_rejected(self):
        with self.assertRaises(ContractError):
            validate("taskspec", {"schema_version": 1, "intent": "analyze", "sql": "DROP"})

    def test_bad_intent_rejected(self):
        with self.assertRaises(ContractError):
            validate("taskspec", {"schema_version": 1, "intent": "delete_everything"})


class TestOperationContract(unittest.TestCase):
    def test_valid(self):
        doc = {"schema_version": 1, "name": "analyze_energy", "version": "0.1.0",
               "requires": ["scope", "period"], "provides": ["energy_report"],
               "permission": "read", "mutates": False}
        self.assertEqual(validate("operation_contract", doc), doc)

    def test_mutates_must_be_boolean(self):
        doc = {"schema_version": 1, "name": "x", "version": "0.1.0", "requires": [],
               "provides": [], "permission": "read", "mutates": "yes"}
        with self.assertRaises(ContractError):
            validate("operation_contract", doc)


class TestEvent(unittest.TestCase):
    def test_valid(self):
        doc = {"schema_version": 1, "seq": 1, "tenant_id": "nyirbator",
               "type": "incident.reported", "actor_id": "szolgaltato-1",
               "timestamp": "2026-12-12T22:00:00+01:00", "payload": {"site": "kemping"},
               "prev_hash": "0" * 64, "hash": "a" * 64}
        self.assertEqual(validate("event", doc), doc)

    def test_bad_hash_rejected(self):
        doc = {"schema_version": 1, "seq": 1, "tenant_id": "nyirbator",
               "type": "incident.reported", "actor_id": "x",
               "timestamp": "2026-12-12T22:00:00+01:00", "payload": {},
               "prev_hash": "nope", "hash": "a" * 64}
        with self.assertRaises(ContractError):
            validate("event", doc)


class TestTenants(unittest.TestCase):
    def test_both_example_tenants_valid(self):
        validate("tenant", load("tenant_nyirbator.json"))
        validate("tenant", load("tenant_kkv.json"))

    def test_bad_coordinates_rejected(self):
        doc = load("tenant_kkv.json")
        doc["sites"][0]["lat"] = 123.0
        with self.assertRaises(ContractError):
            validate("tenant", doc)


class TestModuleRegistry(unittest.TestCase):
    def test_register_and_owner(self):
        registry = ModuleRegistry(__version__)
        registry.register(load("module_energy.json"))
        self.assertEqual(registry.owner_of("operations", "analyze_energy"), "energy")

    def test_conflicting_module_rejected(self):
        registry = ModuleRegistry(__version__)
        registry.register(load("module_energy.json"))
        rival = load("module_energy.json")
        rival["name"] = "energy_rival"
        with self.assertRaises(ContractError):
            registry.register(rival)

    def test_incompatible_core_rejected(self):
        registry = ModuleRegistry(__version__)
        future = load("module_energy.json")
        future["core_compatibility"] = ">=9.0.0 <10.0.0"
        with self.assertRaises(ContractError):
            registry.register(future)

    def test_duplicate_module_rejected(self):
        registry = ModuleRegistry(__version__)
        registry.register(load("module_energy.json"))
        with self.assertRaises(ContractError):
            registry.register(load("module_energy.json"))


if __name__ == "__main__":
    unittest.main()
