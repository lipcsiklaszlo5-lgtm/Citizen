"""Data health: expected data actually arriving, per site and metric."""
from __future__ import annotations


def health_report(records: list[dict], expected_sites: list[str],
                  expected_periods: list[str], metric: str) -> dict:
    present = {(r["site"], r["period"]) for r in records
               if r["metric"] == metric}
    expected = {(site, period) for site in expected_sites
                for period in expected_periods}
    missing = sorted(expected - present)
    coverage = (len(expected & present) / len(expected)
                if expected else 1.0)
    if coverage >= 0.95:
        state = "zöld"
    elif coverage >= 0.75:
        state = "sárga"
    else:
        state = "piros"
    return {"metric": metric, "coverage": round(coverage, 4),
            "state_hu": state,
            "missing": [{"site": site, "period": period}
                        for site, period in missing],
            "summary_hu": f"Adat-egészség ({metric}): {state}, "
                          f"lefedettség {coverage * 100:.0f}%, "
                          f"{len(missing)} hiányzó telephely-hónap."}
