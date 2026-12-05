# Citizen V0.8 — Evidence-to-Action / City Operations
Data Daynamic · Palantir for cities · CPU-only research prototype.

V0.7 retained; V0.8 adds `cityops.py`, a transactional evidence-to-action extension of the existing SQLite kernel. No LLM, external APIs, or financial authorizations.

## Reproduce
```
pytest -q
python benchmark_cityops.py
```
Dependencies inherited from V0.7 (see README_v07.md): pytest, artifact_tool, python-docx, PyMuPDF, reportlab, Pillow. The existing fixtures are synthetic and use the same generator family as V0.7. No actual city data. The operational benchmark reads input documents only; previous field/link accuracy is tested separately by the inherited oracle benchmark.

## Actual results
178 tests passed (150 inherited, 28 new) in 6.76 seconds. Mixed-document operational benchmark: 20 files, 1,120 records, 280 review cases and assigned tasks in three simulated organizational units across five independent batches; 1,704 graph nodes, 4,580 edges, 620 audit entries (includes configuration and actors); all five audit chains verify. 185 unmatched records and 15 intake issues stay outside the case workflow. Runtime 3.866 seconds. Review reasons: 105 identity confirmation, 70 conflict, 70 ambiguous, 35 missing. Zero automatic financial authorizations (no financial action implemented).

## Design
- Document candidate links are not facts. Case snapshots are hashed, versioned and atomically create review tasks with the existing kernel audit log. Duplicate ingestion is idempotent; stale snapshot replay is rejected.
- Coordinator assigns a separate reviewer. Independent references must be attested for each candidate link before the reviewer can record identity_attested, and only on a consistent snapshot. This is a human claim, not verification of the references. No payment permission.
- Scoped graph exposes Organization, Facility, Supplier, Activity, Evidence, Case, Task and Actor nodes. Candidate edges remain labeled candidates even after human attestation. Directors must have membership in each requested organization before viewing multi-unit counts.
- Explicit allowlisted inter-unit handoff sends only a handoff ID, source unit and reason; receiving coordinator can accept. No documents/amounts sent. Revision changes supersede old reviews and handoffs. This is a referral/acceptance protocol, not a fully delegated work-order system.
- Narrow conservative language filter quarantines recognized negative or conditional statements; it is not general Hungarian semantic understanding. Indistinguishable documents cannot be resolved from matching attributes alone.

## Limitations
Role membership and handoff routes are manually configured for synthetic units. Python calls trust actor IDs; production authentication, field-level permissions, concurrency/load testing, real retention controls, independent audit anchoring and a hardened service API are missing. Graph/task tables are an extension of the core database, not yet a unified generic action schema. The event chain protects logged events but does not independently reconstruct or prove current table state. File hashes are accepted from the intake layer, not a signature or verification of truth; manual attestation references are not independently validated. Unlinked records and extraction issues remain in the intake report and do not yet create assigned tasks. No actual municipal deployment, causal effect, payment workflow, or autonomous process synthesis is proven. The benchmark reuses V0.7 fixtures, not a new independent corpus. No real LLM integration or UI.
