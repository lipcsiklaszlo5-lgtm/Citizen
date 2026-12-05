# Citizen V0.34 — Facility Intelligence

Builds on V0.33 (archived in README_v33.md). CPU-only Python/SQLite sandbox. 765 tests passed (747 inherited + 18 new), 44.12 s. No new runtime dependencies. The seeded 18-case site benchmark passed, produced 15 event-triggered reports and 687 audit events in 0.300 s. HTTP submission plus event-watch report and stop passed in a real local server process. JS syntax check passed; no browser click test.

## Run

`python work_demo.py --open`

In the tourism organization as coordinator, use `2026-11: hogyan lehetne gazdaságosabban működtetni a Sárkányfürdőt anélkül, hogy romlana a szolgáltatások színvonala?` Attach explicitly site-scoped CSV files for the current/previous period. No pre-seeded site financial data. The site registry is explicit trusted configuration; the demo opts into the earlier public reference, not production access. Supported command aliases: bath, camp, incubator and market. Follow-up `Az előző hónapot is` preserves the site. `Új eseménynél` (read-only event watch) observes site imports for that site and current/prior period. The local process must run. No automatic decision or payment.

Site CSV schema: `org;site;period;metric;unit;value`. Units HUF for operating_cost, energy_cost, maintenance_cost, revenue, operating_budget; minute for security_required, security_verified; count for visits. Explicit nonnegative integer values. All attachments validated before atomic staging; conflicting values block a complete report. Partial reports identify missing evidence. Raw bytes, SHA-256, row references and audit links retained; historical projections exclude later-recorded imports. Site data never falls back to or enters organization totals. Signed budget gap = operating cost minus budget; operating balance = revenue minus operating cost (not accounting profit). Cost bridge is arithmetic only, not causal evidence. Site-tagged visible open jobs are contextual only. No site-level contract reconciliation, service-quality verification, allocation of shared costs, validated savings, correction lifecycle or generic OCR site schema yet. Conflicting site records cannot yet be superseded through the existing correction UI. Facility identity policy comes from trusted application config, not an automatically validated live operator registry. Actor selection is demo authentication. General language understanding not solved; no local model weights/server available. Existing language adapter unchanged; no real inference claimed. No production deployment or large-scale parallel validation.

## Reproduction

`python -m pytest -q` — tests_v34.txt
`python benchmark_site_intelligence.py` — benchmark_site_output.json, demo_site_output.json
`demo_site_http_output.json` — observed local HTTP demo.

Prior README files contain previous versions' scope and limitations.

# V0.35 – Unified City Intelligence / everyday reliability

- `city_capacity.py`: read-only current city queue report, requiring director membership in all configured routing/resource organizations; no physical staff availability or financial savings claims. Distinguishes dependency, occupied or missing resources, stale sources, competing candidates and overdue work. Advisory next offers use existing priority policy; no mutation. Work command: `Mutasd a városi kapacitásokat`. Same command may be scheduled by timed Dot; cross-organization event trigger not implemented.
- `site_intelligence.py`: site open jobs now resolved through authorized detail (inbox intentionally lacks site), excluding closed/withdrawn jobs; explicitly current queue, not historical reconstruction.
- Work retry with same request ID, payload, and later clock preserves original result/task. Changed payload or backwards clock rejected. Browser retry ID retained in memory for same payload; browser reload not covered. Upload period no longer hardcoded; explicit single YYYY-MM prefill or user choice required; skipped files reported. Browser JS syntax verified, full interactive browser test not performed.
- `DAILY_OPERATIONS_ACCEPTANCE_HU.md`: explicit everyday acceptance and gap matrix, proposed priorities, engine vs UI distinctions.
- `test_city_capacity.py`: 19 new tests. Final full suite 784 passed in 48.14 s; one earlier isolated mixed-work test had an Excel artifact-tool RPC connection error, final full suite passed. No claim of eliminating underlying library instability.
- `benchmark_daily_operations.py`: 30 synthetic shift cycles, 60 key transfers, 30 handovers, 60 notes, 30 duplicate route retries, 30 Work reports, 90 closed jobs, 43 overdue observations, 30/30 candidate sets matched existing priority offer implementation, 749 audit events, ledger verified. No LLM inference or measured real city cost savings. See JSON output.

Limits: demo identity is not authentication; city scope is all-or-nothing for configured routing/resource organizations. No shift calendars, travel, physical presence, inventory, resource costs, or shared-cost allocation. No claims of optimality beyond existing priority policy. No real municipal data, legal compliance certification, browser interaction validation, or production pilot. Existing hash chain verifies event history, not every mutable materialized row or external physical event.
