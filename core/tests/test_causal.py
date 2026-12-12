import unittest

from citizen.causal import CausalGraph, nyirbator_graph, propagation_lines_hu


class TestCausal(unittest.TestCase):
    def test_propagation_with_elasticity_and_lag(self):
        graph = CausalGraph()
        graph.add_node("a", "A", "metric", 1000)
        graph.add_node("b", "B", "budget", 5000)
        graph.add_node("c", "C", "budget", 100000)
        graph.add_edge("a", "b", 0.5, 1)
        graph.add_edge("b", "c", 0.1, 2)
        effects = {e["node"]: e for e in graph.propagate({"a": 10})}
        self.assertEqual(effects["b"]["effect_percent"], 5.0)
        self.assertEqual(effects["b"]["delta_value"], 250)
        self.assertEqual(effects["c"]["effect_percent"], 0.5)
        self.assertEqual(effects["c"]["lag_months"], 3)
        self.assertEqual(effects["c"]["path"], ["a", "b", "c"])

    def test_cycle_safe(self):
        graph = CausalGraph()
        graph.add_node("a", "A", "metric")
        graph.add_node("b", "B", "metric")
        graph.add_edge("a", "b", 0.5)
        graph.add_edge("b", "a", 0.5)
        effects = graph.propagate({"a": 10})
        self.assertTrue(effects)

    def test_nyirbator_energy_shock_reaches_budget(self):
        effects = nyirbator_graph().propagate({"furdo_energia": 20})
        nodes = {e["node"] for e in effects}
        self.assertIn("turizmus_keret", nodes)
        self.assertIn("varosi_koltsegvetes", nodes)
        lines = propagation_lines_hu(effects)
        self.assertIn("Ok-okozati hatáslánc", lines[1])

    def test_arrears_shock_hurts_liquidity(self):
        effects = {e["node"]: e for e in
                   nyirbator_graph().propagate({"inkubator_hatralek": 95})}
        self.assertLess(
            effects["vagyonkezelo_likviditas"]["effect_percent"], 0)


if __name__ == "__main__":
    unittest.main()
