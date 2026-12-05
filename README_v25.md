# Citizen V0.25 — Work / Dot-style local task experience
Data Daynamic | Nyírbátor reference, synthetic local demo only

## Run
From the extracted folder, use the existing Python environment (tested with Python 3.13, pytest, python-docx, pypdf, artifact_tool for mixed Excel parsing; see earlier version readmes for inherited dependencies). No LLM is required. The basic text-only demo uses the Python standard library and existing core modules. To start:

```sh
python work_demo.py --open
```

Open http://127.0.0.1:8765 if the browser did not open. `--port 8766` changes the port; `--db path.sqlite` changes the persistent demo database. Stop with Ctrl+C. Use only a local, synthetic demo database; do not connect to a real institution or upload real personal data. The identity selector is deliberately NOT authentication. The local server binds to loopback, uses a per-process request token and does not expose a production service.

Example tasks (Hungarian, explicit period):
- Elemezd 2026-11 havi működését
- Készíts intézkedési tervet 2026-11 (select demo assumptions explicitly)
- Mutasd a feladatokat
- Ellenőrizd a vagyonvédelmi szerződéseket

The interface has task history, file attachments (per-file month, max eight files, known metric schema), result steps, readable summaries, complete JSON export and an explicit reviewer approval for strategic review tasks. Select reviewer in the same demo organization to review a proposed plan. Approval queues an existing review job, not an actual financial payment or execution of the proposed investments. Read-only contract checks expose existing reconciliation snapshots, not a new invoice reconciliation. Municipal and guarding-origin work are pre-seeded synthetic jobs in public_safety and maintenance scopes. They remain separate from contract and financial records.

To set a read-only watch, type a supported read-only task, choose cadence and press Ismétlés. It runs locally only while the process runs, at most once per latest due slot, with no catch-up backlog. The history shows results after refresh (polls every 10 seconds). Stop a watch from the sidebar. No email, push, external search, or real cloud/background execution. Periods are explicit, not automatically advanced to a new month. Schedule execution uses a logical UTC minute clock derived from the host, not a calendar scheduler.

## Implementation
`work.py` provides scoped task submission, immutable input/attachment hashes, separate durable results, audit binding, retry of a known task, review delegation, read-only schedule ticks and stop. Uses existing DataEngineer, BusinessAnalyst, StrategicOps and UrbanOps/ContractOps. Unknown natural-language requests return needs_input; no model is connected and no arbitrary instructions are executed. `work_demo.py` serves `work_ui.html` via a local single-threaded stdlib HTTP server and a synthetic database. Historical context is persisted as separate task records, not automatic conversational memory across tasks. Result steps are recorded after completion; the browser shows a generic running status while the synchronous request is in flight, not streamed step progress. If a task was persisted but did not complete, the owner can resume from history. Individual attachment imports may commit before a later step fails; there is no all-or-nothing task transaction. Inherited idempotent imports/strategic proposals limit duplicate effects; HTTP submission retry itself is not deduplicated. Task results and files are stored in SQLite; storage/retention policy, encrypted backups and external audit anchors are not implemented. Schedule ticks assume a single server; parallel execution/multi-process concurrency not tested. No production authorization or identity federation, no OCR or LLM, no general natural language planning, no voice, no document generation beyond JSON results.

## Verification
`python -m pytest -q` : 589 passed in 11.27 s (555 inherited + 34 new). `test_work.py` covers parser abstention, role scope, attachment integrity and four existing mixed-format fixtures, audit binding, persistent restart, stale plans, retry, recurring read-only tasks, clock rollback and stop, and real localhost HTTP endpoints for submit/history/approval/watch/stop and municipal/security-origin inboxes. JavaScript extracted from HTML passed `node --check`. Chromium full browser test `python browser_work_test.py` attempted but navigation to loopback was blocked by the execution environment (ERR_BLOCKED_BY_ADMINISTRATOR). No screenshot or successful browser interaction result is claimed. Optional browser test script included for local execution where allowed. All data and assumptions synthetic; no production readiness or real municipal savings established. Previous source versions, benchmarks, configuration and fixtures retained. OCR is still a later adapter. Recommended next: real replaceable language adapter with strict typed intent validation, task context/clarification and a real-browser usability test before further new features.
