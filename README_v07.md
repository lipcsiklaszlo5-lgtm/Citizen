# Citizen V0.7 — Document Intelligence & Entity Resolution

Data Daynamic | CPU-only research prototype; read-only, no LLM, no payment approval.

## Run
Python dependencies: `pytest`, `artifact_tool` (OpenAI runtime), `python-docx`, `PyMuPDF`, `reportlab`, `Pillow`. Existing V0.1–V0.6 modules are retained. The synthetic generator uses the local DejaVu Sans font path. No font files are included.

```
pytest -q
python discovery.py fixtures_v07/6011/input
python benchmark_discovery.py fixtures_v07
python generate_discovery.py /tmp/new_citizen_data 12345
```

The processor receives only `input/`, never oracle.json. The benchmark separately compares extracted fields, proposed links and case classifications against the oracle. The generator and processor share a predefined domain vocabulary, not a learned ontology. No external API or inference server.

## Results
- 150/150 regression tests, including 21 new tests, 6.80 s in this environment.
- Five batches, 20 documents, 1,120 machine-readable records, 7,840/7,840 fields, 280/280 case labels, 655 proposed links, zero incorrect links in these generated batches; 595/595 links for non-ambiguous cases; 185 unlinked records (including ambiguous cases, repeated stages and orphans). Two held-out seeds after the fix: 112/112 cases, 3,136/3,136 fields, 262 links, no incorrect links. No automated approval.
- First run: 158/168 cases, 4,690/4,704 fields. 14 PDF amounts split across lines were partially parsed; fixed whitespace handling and added regression tests. Original results in benchmark_discovery_before_fix.json.
- Five scan-only pages are quarantined, not transcribed. Ten non-record Word paragraphs also produce issues.

## How it works
Value-profile based column inference rather than known headers; conservative matching of approved organization, site, task, supplier vocabulary and a fixed 14-day window. Amount excluded from matching so differences remain visible. Explicitly ambiguous and multiple-stage links are withheld. The output proposes observed sequences, not executable workflows. Each record includes file digest and source locator. Candidate links and consistent labels are not confirmation of identity or authorization.

## Limitations
Synthetic fixtures use known vocabulary, constrained narrative templates and one record per PDF page or Word paragraph. They are not real city documents. Exact matching cannot resolve spelling variants without configuration; semantics such as negation are unsupported. `adversarial_limits.json` records two actual counterexamples: a negated completion is parsed as completion and an unrelated invoice indistinguishable by observed attributes is attached to a visible request. Do not use this engine to automatically approve actions. The system needs independent evidence, stronger semantic parsing and ambiguity detection; OCR is not implemented. Case statuses are document consistency labels only. No causal inference or automated synthesis from raw text. No production authorization boundary or full integration into the kernel in this version. All five benchmark seeds share the same generator family.
