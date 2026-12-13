# Citizen V0.44 — Intelligence First

> **CIVITAS digitálisiker-prototípus:** a közös városi/logisztikai/ipari ontológia, tartós gráftárolás, HMAC-kapuzott GeoJSON/IoT-bemenet, auditlánc és interaktív térkép/gráf nézet aktuális fejlesztői állapota a [`core/README.md`](core/README.md) és [`core/docs/civitas-ontology-hu.md`](core/docs/civitas-ontology-hu.md) fájlban található. Ez még nem éles Palantir-szintű platform, nincs éles GIS/IoT/TMS/MES kapcsolat, és nem jogosít valós érzékeny adat betöltésére.

Data Daynamic. The operational intelligence layer for cities. Builds on V0.43; history in `README_v43.md` and prior files. CPU-only Python/SQLite sandbox; no new runtime dependencies.

## Product correction: no parallel cashier administration
- Manual hospitality entry, the hospitality panel, its HTTP endpoints, and legacy hospitality Work/timed Dot reports are disabled in the default local HTTP product. Old reports are not shown in history and scheduled legacy checks pause. No previous records are deleted.
- The synthetic experiment remains available to developers with `python work_secure.py --db <synthetic-db> serve --experimental-hospitality`. Use only test data; direct Python API remains available for benchmarks. Prior hospitality HTTP tests explicitly opt into this experimental mode. No live cashier, card, SZÉP-card, wristband, discount or lodging system integration exists. No manual duplicate accounting workflow should be offered in the product. A real integration requires an agreed interface to the existing system, without extra entry by staff.

## New cross-institution budget sensitivity engine
`Szimuláld a városi létesítmények költségvetési változását 2026-11` or `Vizsgáld meg a létesítmények költségvetési kockázatát 2026-11`.
- Reuses existing site evidence (`operating_cost`, `operating_budget`, HUF), including source hashes and row references. All configured sites must have both unambiguous metrics; incomplete or conflicting data returns coverage/gaps and no aggregate scenario. No institution-total fallback. Evidence is unverified. Report checks the event chain and reads as of the given logical clock. A site raw blob of wrong type is explicitly rejected.
- The fixed 0/5/10/20% cuts are illustrative, selected for this prototype. First cut each historical site budget proportionally, rounding down to HUF. Compute per-site nonnegative deficits against historical costs. Second, simulate unrestricted transfers of surplus from sites to deficit sites, never overspending the total. Exact lower bound for summed positive deficits is max(0, sum(cost)-sum(reduced budget)). Greedy allocation attains that bound, with total hypothetical transfers equal to the reduction in gross shortfall. No service prioritization or legal constraints modeled; allocation order deterministic, not a policy recommendation.
- This is a configured site portfolio, **not the municipal budget**. Shared costs or duplicate allocation across sites may exist; nonoverlap and comparability must be verified before interpretation. Historical spending is not a forecast or service-quality floor. Free movement of appropriations is hypothetical, not authorized. No real savings, actual transfers, payment or operational change. All report outputs contain explicit limitations and source evidence.
- Work stores scope and source-backed results; full city director scope is required, including any additional configured site organizations. Authenticated mode requires a single account with explicit active director memberships. Revocation or changed site scope prevents access to stored reports. Timed Dot evaluates the same explicitly requested month; no automatic month rollover. Both use the bounded Hungarian grammar; no new LLM capability.
- UI shows coverage, missing data and both gap figures with warnings; full result includes per-site budgets, gaps and hypothetical transfers. JavaScript syntax checked, no new browser click test. Demo database starts without required site budget/cost evidence, so it correctly reports missing data until existing source data is provided; synthetic seed only in the reproducible demos.

## Reproduction
`python -m pytest -q test_city_scenario.py` — 14 tests, including 625 exhaustive small two-site cases within a single test, scope checks, revocation, tampered evidence, missing/future/conflicting data, and default parked hospitality.
`python benchmark_city_scenario_v44.py` — seed 44, 30 synthetic nine-site portfolios, 120 scenarios independently checked, 117 with reduced modeled gross shortfall, 88 with residual gap, 666 hypothetical transfer lines, 660 input/setup events, 0 mutations by report, 0 actual transfers, 0 LLM calls, 0.377 s observed.
`python demo_city_scenario_http.py` — actual authenticated loopback HTTP success for 9/9 sites and 4 scenarios, timed watch creation, access denied and previous result hidden after membership revocation; verified ledger. Synthetic only.
Final regression logs `tests_final_v44_part1.txt` through `tests_final_v44_part4.txt`. Earlier intermediate full regression logs `tests_v44_part*.txt` are retained separately; the final implementation also parks legacy reports and tests that behavior.

## Next: operational decision intelligence, not POS/ERP
Link budget risk to service obligations, nontransferable appropriations, contracts, maintenance backlog and measured service quality. Test independently verified constraint-aware allocation and uncertainty; only then propose reviewable actions. For source systems, prefer live read-only interfaces with explicit coverage/freshness, not repeated manual bookkeeping. Keep guarding and municipal public-safety coordination in the same operational model. No real data feeds, production deployment, or regulatory compliance claim.

Final regression: 963/963 passed in four disjoint processes (240 + 241 + 241 + 241). Final logs: tests_final_v44_part1.txt through tests_final_v44_part4.txt.

# V0.45 – Unified Intelligence

- `Dolgozd fel a létesítményi adatforrásokat 2026-11`: coordinator-only Work request with one or more existing CSV exports (max 8 files, 2 MB per file). Explicit header `org;site;period;metric;unit;value`. All rows must belong to the authenticated institution, registered sites and declared period; prior month attachments also allowed. Every file and row validated before an atomic write. Original bytes, SHA-256 and source record ordinal are preserved; multi-site source may be stored per site, not separate manual input. Replaying the same import does not create additional facts. Contradictions remain visible, never summed or silently resolved.
- `Készíts városvezetői döntési jelentést 2026-11`: read-only unified Work dossier: site-level cost and coverage differences, source-quality gaps, existing contract snapshots, current queue and candidate capacity allocation, four budget scenarios. Complete status refers to availability of budget/cost inputs, not accuracy or completeness of all data. Historical cost and live queue have distinct time scopes. No causal inference, actual transfers, payment or assignment. Explicit director membership in all relevant institutions is required, pinned scope rechecked on reads.
- Same decision brief available as timed Dot and event-triggered Dot (new relevant site-source events for selected or preceding month across pinned authorized portfolio). No trigger from the report's own events; revoke or change scope pauses watch; no claim of real external source connectivity. Timed watch is fixed to a specified month, not rolling daily reporting. Event watcher responds to site data only; operational/contract changes covered by periodic refresh, not yet event triggers.
- Local model adapter can suggest the canonical city brief command; user must confirm by resubmitting. Test stub only, no real model inference; no general planner or arbitrary natural-language support. Existing document/OCR pipeline is unchanged; new portfolio import is CSV only. No new dependencies. Experimental cashier remains disabled by default; no new parallel administrative system.

## Reproduction

`python -m pytest -q test_city_brief.py`

`python demo_city_brief_http.py` (synthetic local HTTP, 3 accounts, 2 exports, 9 sites, automatic event result).

The demonstration uses synthetic data and configured site scope, not the municipality's real operational dataset. The full browser click test, live connectors, regulatory compliance, and real model validation remain outstanding.

Validation: 12 new tests passed; all 975 collected tests completed in four disjoint processes (243 + 244 + 244 + 244, exit 0). Loopback authenticated HTTP demonstration passed. JavaScript syntax checked, not a browser interaction test. No local GGUF weights found in the inspected paths; real LLM inference was not attempted.
