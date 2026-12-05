# Citizen V0.23 — Mixed Document Operational Integration
Data Daynamic | Nyírbátor reference, sandbox only

V0.22 is preserved as README_v22.md and all prior code/tests remain. V0.23 adds `mixed_metrics.py` and `DataEngineer.ingest_document(org, actor, period, raw, suffix, now)`; existing CSV API remains backward compatible. CSV / XLSX / DOCX / text PDF inputs with explicit monthly metric schema can now enter the same analyst/strategic pipeline directly. Hungarian and English header aliases, reordered columns, Hungarian grouped integers and explicit unit aliases are supported. Original raw-file SHA-256 and document-relative row/section locator are preserved. XLSX locations are relative to the extracted used range, not guaranteed Excel absolute coordinates. Whole-file quarantine on any parse/validation issue; duplicate values never summed and conflicting values excluded by existing snapshot logic. Imported data remains unverified. No new services, no OCR or LLM, no payment or live action.

## Reproduction
From this directory in the same Python environment as previous versions (pytest, python-docx, PyMuPDF, reportlab, artifact_tool):

```
python -m pytest -q
python benchmark_mixed_city.py fixtures_mixed/23119 23119
python benchmark_mixed_city.py fixtures_mixed/52913 52913
```

523 passing tests (495 inherited + 28 new), 10.17 s measured in final regression. Two independent random seeds, 12 configured scenarios each, 96 generated documents. Both seeds 12/12 expected dispositions, 4 strategy review tasks queued, 20 plans blocked, 76 total closed simulated tasks (24 municipal_review, 24 municipal_cleanup, 24 security_maintenance, 4 contract_review), 1,234 audit events; all 24 chains verified. Actual fixture documents and JSON output included. Each seed has one clean and one duplicate case, plus conflict, missing metric, wrong unit, foreign scope, corrupt PDF, formula, infeasible budget, stale plan, wrong period, malformed value. These are designed scenarios with randomized numbers and header order, not a population accuracy estimate. Tests include same-db scope separation for three institutions; benchmark financial planning uses tourism only, with independent security and municipal dispatch flows. Source security events and contract are generated separately, not parsed from arbitrary shift logs or invoices.

## Limits and next step
Known schemas and eight metrics only; no automatic semantic mapping of arbitrary invoices, operational logs or free-form prose. Existing V0.7 transaction reconciliation remains separate. Parser limits are basic (not a hardened sandbox), PDF image-bearing files require review, no OCR. Sources are hashed but raw bytes are not retained inside SQLite; source archive must be retained separately. No proof of factual truth, authorization, legal compliance or operational impact. The current batch ledger has no correction/supersession workflow; a quarantined or conflicting batch remains blocking until an explicit governed correction mechanism is implemented. No load/concurrency/city-wide capacity benchmark; no real Nyírbátor data or savings demonstrated. Human role identifiers and sandbox configuration from prior versions remain. Suggested V0.24: source correction workflow with reviewer-approved replacement, audit and stale-plan invalidation; then document-semantic mapping and OCR adapters. No additional agent framework.
