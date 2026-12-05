# Citizen V0.6 — Universal Intake Engine
Data Daynamic | experimental CPU-only prototype

V0.5 retained. New read-only intake accepts actual CSV, XLSX, DOCX and text-layer PDF files. It uses explicit Hungarian field aliases and exact normalized reference matching, integer HUF amounts, typed document roles, source coordinates and file SHA-256. It flags conflicts, missing roles, duplicate normalized values and unparseable records. No LLM, external service, financial approval or production writes. Draft reuse candidates are heuristic and never activated.

## Reproduce
Install dependencies in a Python environment: `pip install artifact_tool python-docx pymupdf reportlab pytest` (artifact_tool is provided by the original execution environment; availability elsewhere is not guaranteed). Fixtures already included. Generator requires DejaVu Sans at the indicated Linux path.

```
python -m pytest -q
python benchmark_intake.py fixtures
python intake.py fixtures/613/input
# To generate another set in a clean directory:
python generate_intake.py new_fixtures
```

The generator stores the oracle outside each input folder; the intake engine never reads it. Three seeded batches of 40 synthetic cases each, four documents per batch. 470 valid records, 120/120 correct case classifications including duplicate counts (67 consistent, 32 conflicting, 21 missing); 11 duplicate records, 3 unlinked records rejected, zero false consistent classifications among 53 expected exception cases. 129 automated tests passed (109 retained, 20 new). Measured intake benchmark ~2.65 seconds across three batches in the local environment, including first workbook import. Benchmark verifies record counts and case status/duplicate counts, not independent exact field-level accuracy for every record.

## Limits
Synthetic data generated to known field vocabulary and reference pattern. No unrestricted prose, scanned PDF OCR, arbitrary spreadsheet formulas, identity resolution without reference, signed evidence verification, multi-currency or real purchase/accounting rules. Unknown or invalid records are flagged, but a case-level consistent result does not imply completeness of all source files or correctness of documents. No automatic approval; the draft reuse candidates rely on explicit known roles and equality, not causal inference or safe-to-automate proof. New intake is not yet integrated with the audit ledger or counterfactual engine. No production security or resource-exhaustion guarantees. V0.6 prioritizes mixed-file intake instead of the planned full process synthesis; next milestone is heterogeneous schemas, realistic unstructured documents, independently generated holdout fixtures and policy-constrained synthesis.
