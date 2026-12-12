"""Causal graph with effect propagation: the Vertex-style core.

Nodes are ontology objects (sites, metrics, contracts, budgets).
Edges carry elasticity and lag: a 10% move at the source moves the
target by elasticity x 10% after lag months. Propagation is
deterministic, cycle-safe, and every effect carries its path, so a
decision can be audited back to the edge assumptions.
"""
from __future__ import annotations


class CausalGraph:
    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []

    def add_node(self, node_id: str, name_hu: str, kind: str,
                 base_value: float | None = None):
        self.nodes[node_id] = {"id": node_id, "name_hu": name_hu,
                               "kind": kind, "base_value": base_value}

    def add_edge(self, source: str, target: str, elasticity: float,
                 lag_months: int = 0, assumption_hu: str = ""):
        if source not in self.nodes or target not in self.nodes:
            raise ValueError("unknown causal node")
        self.edges.append({"source": source, "target": target,
                           "elasticity": elasticity,
                           "lag_months": lag_months,
                           "assumption_hu": assumption_hu})

    def propagate(self, shocks: dict[str, float],
                  max_depth: int = 6) -> list[dict]:
        """Shocks are percent changes at source nodes.

        Returns per-node total percent effect with the strongest path.
        """
        effects: dict[str, dict] = {}
        frontier = [(node, percent, [node], 0)
                    for node, percent in shocks.items()]
        for node, percent, path, lag in frontier:
            effects[node] = {"node": node, "effect_percent": percent,
                             "path": path, "lag_months": lag}
        for _ in range(max_depth):
            next_frontier = []
            for node, percent, path, lag in frontier:
                for edge in self.edges:
                    if edge["source"] != node:
                        continue
                    target = edge["target"]
                    if target in path:
                        continue  # cycle-safe
                    effect = percent * edge["elasticity"]
                    if abs(effect) < 0.01:
                        continue
                    new_path = path + [target]
                    new_lag = lag + edge["lag_months"]
                    existing = effects.get(target)
                    if existing is None or abs(effect) > abs(
                            existing["effect_percent"]):
                        effects[target] = {
                            "node": target, "effect_percent": round(effect, 3),
                            "path": new_path, "lag_months": new_lag,
                            "assumption_hu": edge["assumption_hu"]}
                    next_frontier.append((target, effect, new_path, new_lag))
            frontier = next_frontier
            if not frontier:
                break
        result = []
        for item in effects.values():
            node = self.nodes[item["node"]]
            entry = {**item, "name_hu": node["name_hu"], "kind": node["kind"]}
            if node["base_value"] is not None:
                entry["base_value"] = node["base_value"]
                entry["delta_value"] = round(
                    node["base_value"] * item["effect_percent"] / 100, 2)
                entry["new_value"] = round(
                    node["base_value"] + entry["delta_value"], 2)
            result.append(entry)
        return sorted(result, key=lambda e: -abs(e["effect_percent"]))


def nyirbator_graph() -> CausalGraph:
    """Public-data causal skeleton for Nyírbátor operations.

    Base values from published municipal documents; elasticities are
    labeled assumptions, to be replaced by measured feedback.
    """
    graph = CausalGraph()
    graph.add_node("furdo_energia", "Fürdő energiaköltség", "metric", 1_269_167)
    graph.add_node("turizmus_keret", "Sport- és Turisztikai Kft. keret",
                   "budget", 19_000_000)
    graph.add_node("inkubator_hatralek", "Inkubátorház kintlévőség",
                   "metric", 5_718_733)
    graph.add_node("vagyonkezelo_likviditas", "Vagyonkezelő likviditás",
                   "budget", 16_206_295)
    graph.add_node("orzes_ora", "Őrzési óradíj", "contract", 4_218)
    graph.add_node("orzes_koltseg", "24/7 őrzési poszt havi költsége",
                   "metric", 3_070_000)
    graph.add_node("varosi_koltsegvetes", "Városi költségvetés főösszeg",
                   "budget", 11_522_671_823)
    graph.add_edge("furdo_energia", "turizmus_keret", 0.35, 1,
                   "feltételezés: energiaköltség-növekedés harmada keretnyomás")
    graph.add_edge("turizmus_keret", "varosi_koltsegvetes", 0.02, 2,
                   "feltételezés: intézményi keretnyomás városi szinten")
    graph.add_edge("inkubator_hatralek", "vagyonkezelo_likviditas", -0.6, 0,
                   "feltételezés: kintlévőség-növekedés likviditást csökkent")
    graph.add_edge("vagyonkezelo_likviditas", "varosi_koltsegvetes", 0.05, 3,
                   "feltételezés: likviditási nyomás költségvetési kockázat")
    graph.add_edge("orzes_ora", "orzes_koltseg", 1.0, 0,
                   "szerződéses óradíj közvetlenül havi költség")
    graph.add_edge("orzes_koltseg", "turizmus_keret", 0.25, 1,
                   "feltételezés: őrzési költség keretnyomása")
    return graph


def propagation_lines_hu(effects: list[dict]) -> list[str]:
    from .report import format_value
    lines = ["", "Ok-okozati hatáslánc:"]
    for item in effects:
        path = " → ".join(item["path"])
        delta = (f", változás {format_value(item['delta_value'])}"
                 if "delta_value" in item else "")
        lines.append(
            f"- {item['name_hu']}: {item['effect_percent']:+.1f}%{delta} "
            f"({item['lag_months']} hónap késleltetés, út: {path}).")
    return lines
