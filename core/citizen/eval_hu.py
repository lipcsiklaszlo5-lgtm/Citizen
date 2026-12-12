"""Hungarian language eval: the measuring stick for every model swap.

The same dataset scores the deterministic parser and any future LLM
provider. A model is only adopted if it beats the deterministic
baseline here, category by category, especially negation, exclusion
and clarification behaviour.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from .language import parse_hu
from .task_engine import ClarificationNeeded

EVAL_PATH = Path(__file__).resolve().parent.parent / "examples" / "eval_hu.jsonl"
EVAL_DATE = date(2026, 12, 12)  # fixed, so relative periods are stable


def load_cases(path: Path = EVAL_PATH) -> list[dict]:
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _matches(spec: dict, expected: dict) -> list[str]:
    problems = []
    if spec.get("intent") != expected["intent"]:
        problems.append(f"intent {spec.get('intent')} != {expected['intent']}")
    for field in ("focus_metrics", "exclude_metrics",
                  "include_sites", "exclude_sites"):
        if sorted(spec.get(field, [])) != sorted(expected[field]):
            problems.append(f"{field} {spec.get(field)} != {expected[field]}")
    if "period" in expected and spec.get("period") != expected["period"]:
        problems.append(f"period {spec.get('period')} != {expected['period']}")
    if "change_percent" in expected:
        got = spec.get("parameters", {}).get("change_percent")
        if got != expected["change_percent"]:
            problems.append(f"change_percent {got} != {expected['change_percent']}")
    return problems


def run_eval(tenant: dict, parse_fn=None, cases: list[dict] | None = None,
             delay: float = 0.0) -> dict:
    parse_fn = parse_fn or (lambda s: parse_hu(s, tenant, today=EVAL_DATE))
    cases = cases if cases is not None else load_cases()
    by_category: dict[str, list[bool]] = defaultdict(list)
    failures = []
    import time as _time
    for index, case in enumerate(cases):
        if delay and index:
            _time.sleep(delay)
        try:
            spec = parse_fn(case["sentence"])
            clarified = False
        except Exception as error:  # provider failure is a failed case, not a crash
            if type(error).__name__ != "ClarificationNeeded":
                by_category[case["category"]].append(False)
                failures.append({"id": case["id"], "category": case["category"],
                                 "sentence": case["sentence"],
                                 "problems": [f"provider hiba: {error}"]})
                continue
            spec, clarified = {}, True
        if case["clarification"]:
            ok = clarified
            problems = [] if ok else ["visszakérdezést vártunk, választ kaptunk"]
        elif clarified:
            ok, problems = False, ["választ vártunk, visszakérdezést kaptunk"]
        else:
            problems = _matches(spec, case["expected"])
            ok = not problems
        by_category[case["category"]].append(ok)
        if not ok:
            failures.append({"id": case["id"], "category": case["category"],
                             "sentence": case["sentence"], "problems": problems})
    total = sum(len(v) for v in by_category.values())
    passed = sum(sum(v) for v in by_category.values())
    return {
        "total": total, "passed": passed,
        "accuracy": round(passed / total, 4) if total else 0,
        "by_category": {cat: {"passed": sum(v), "total": len(v),
                              "accuracy": round(sum(v) / len(v), 4)}
                        for cat, v in sorted(by_category.items())},
        "failures": failures,
    }


def main() -> None:
    """CLI: python3 -m citizen.eval_hu [--llm-port 8080]"""
    import argparse

    from .app import load_tenant
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm-port", type=int)
    parser.add_argument("--llm-model", default="qwen3-4b")
    parser.add_argument("--gemini", action="store_true")
    parser.add_argument("--delay", type=float, default=0.0)
    args = parser.parse_args()
    tenant = load_tenant()
    if args.gemini:
        from .gemini_adapter import GeminiProvider
        provider = GeminiProvider.from_env()
        if provider is None:
            raise SystemExit("Állítsd be: CITIZEN_LLM_PROVIDER=gemini "
                             "és CITIZEN_GEMINI_API_KEY")
        result = run_eval(tenant, parse_fn=lambda s: provider.propose_taskspec(s, tenant), delay=args.delay)
        label = f"Gemini ({provider.model})"
    elif args.llm_port:
        from .llm_adapter import LocalLlmProvider
        provider = LocalLlmProvider(port=args.llm_port, model=args.llm_model)
        result = run_eval(tenant, parse_fn=lambda s: provider.propose_taskspec(s, tenant), delay=args.delay)
        label = f"LLM ({args.llm_model})"
    else:
        result = run_eval(tenant)
        label = "Determinisztikus alap"
    print(f"{label}: {result['passed']}/{result['total']} "
          f"({result['accuracy']:.1%})")
    for category, stats in result["by_category"].items():
        print(f"  {category}: {stats['passed']}/{stats['total']}")
    for failure in result["failures"]:
        print(f"  HIBA {failure['id']}: {failure['sentence']} "
              f"-> {failure['problems']}")


if __name__ == "__main__":
    main()
