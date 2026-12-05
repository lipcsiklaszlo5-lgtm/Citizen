# Citizen V0.20 — Strategic Intelligence
Data Daynamic · Nyírbátor reference implementation · sandbox only.

V0.19 copied unchanged; adds `strategic.py`, `test_strategic.py`, `benchmark_strategic.py`, `demo_strategic.py`. No new dependencies in the new module. Existing reference and security configurations are preserved. No new public source research or live municipal calls. OCR remains deferred.

## Run
```
python -m pytest -q
python benchmark_strategic.py
python benchmark_strategic.py 87431
python demo_strategic.py
```
The full regression suite uses the earlier dependencies (pytest, artifact_tool, python-docx, PyMuPDF etc.). The new module uses only stdlib and existing Citizen modules. Captured outputs are included.

## Workflow
`StrategicOps.propose(org, coordinator, period, assumptions, now)` reads two monthly Data Engineer snapshots, the Business Analyst's financial findings and all current scoped contract reserves. Requires complete relevant metrics, no malformed/conflicting batches and nonnegative residual operating costs. Costs must be nonoverlapping and include the contract reserve in the residual; a violation of the numerical constraints blocks the plan (semantic validity of the accounting assumption must be checked by the user). Current monthly amounts repeat for both future periods in normal scenario. Stress uses max(current, previous) plus the explicitly supplied uplift, rounded up. Future monthly budget ceilings cannot exceed the imported current budget; capacities and candidate intervention effects are provided explicitly. All imported facts remain unverified. Contract exposure is conservatively repeated monthly in this simplified model, not matched to actual billing dates. Receivables are never included in budget liquidity. Missing data, contradictions, or infeasible plans do not generate approval tasks.

The existing economic planner enumerates combinations. A separate ledger-checking implementation verifies budget, hours, mutually exclusive options, candidate/service flags, savings caps, totals and model hash. It shares the input validator, so this is not formal verification or proof of optimality. No causal inference or prediction of real savings. The actual V0.9 daily forecasting algorithm is not invoked: this increment uses a transparent monthly scenario baseline.

`approve_review(org, reviewer, proposal_id, now)` requires a distinct reviewer, an unchanged economic dossier, and an existing organization-local finance-review route. A single atomic transaction creates an audit-bound review task. Identical dossier replays return the original task. Repeated approvals are idempotent, not renewed approvals after evidence changes. No spending, operational change or payment authorized. New evidence invalidates not-yet-approved proposals; post-dispatch continuous revocation is not implemented. Financial evidence fingerprint excludes job counts and clock, not the source snapshots or contract reserve. Contract status is only as current as the existing reconciliation snapshot. Proposal input assumes trusted actors/clock and single-writer SQLite, as earlier versions. Approved option flags and cost semantics are supplied by the coordinator, not independently established by the code.

## Validation
Full suite: 447 passed, 23 new, 7.33s (`tests_v20.txt`). Two synthetic seeds: 360 cases, 180 deliberately incomplete/conflicting/inconsistent inputs blocked, 60 infeasible despite usable inputs, 120 feasible plans independently checked, 18 invalidated before review and rejected, 102 review tasks, zero unsafe service-cut options chosen, 360 valid chains. Normal-only planner produced 169 feasible plans; 56 exceed the actual modeled stress budget. No actual budget breaches measured: this is simulation by construction, and stress-aware abstention trades coverage for modeled feasibility. Benchmark runtime 2.346s combined. The demo uses actual previous security, dispatch, contract and analyst code: 5 closed sandbox tasks (including strategic review), 4 receipts, 67 audit events, valid chain, no real actions. Model estimates 120000 HUF normal and 75000 HUF stress net savings over two months; not realized savings. Public-reference profiles remain separate from fake operating assumptions.

## Next
Integrate richer document staging, observed intervention effects, and live authorized review feedback; close the persistent-consumption-shift and urgent-task scheduling limitations from older versions. OCR is a future interchangeable adapter. No real identities, production deployment, independent security audit or statistical validation. The platform is an operational layer, not a financial ledger or law enforcement decision authority.
