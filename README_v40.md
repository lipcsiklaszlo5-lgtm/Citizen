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

# V0.36 – Operational Trust

Local authenticated Work prototype. Existing `work_demo.py` remains an explicitly synthetic unauthenticated demo; it refuses databases containing the account table. Use a separate database for authenticated mode. No new runtime dependencies.

## Start authenticated prototype

Run in the extracted directory, using the existing project Python environment:

```
python work_secure.py create coordinator tourism c
python work_secure.py create reviewer tourism r
python work_secure.py serve --open
```

Passwords are entered interactively (12–256 characters), not passed on the command line. No default credentials. Local CLI administration only: `python work_secure.py disable coordinator` or `python work_secure.py reset coordinator`. To select a different database, use `python work_secure.py --db path.sqlite ...`. These commands use the synthetic Nyírbátor demo seed, not actual municipal data. Stop the server for normal local account administration; tests also verified live account/role revalidation. Database and backups need OS access restrictions. Account role is pinned to current kernel role; a changed role requires explicit reset/rebinding. Account identity is scoped to one org/actor. A reset enables the account again, invalidates previous sessions, and permits previously paused Work/Dot tasks to resume; it is not cancellation. Logout does not stop delegated tasks.

- `local_auth.py`: per-account salt and stdlib scrypt (N=32768, r=8, p=1), bounded process-local sessions using random tokens stored as hashes; 30-minute inactivity and 8-hour absolute expiry. Background history/session polling does not extend idle expiry. Five failed login attempts in a rolling 60-second window throttle subsequent login attempts globally in this single local process; restart clears rate limiter and sessions. Account provisioning/reset/disable are appended to the existing hash chain without passwords. Login attempts are not yet durably audited. One account per org/actor; fixed demo roles only.
- `work_demo.py`: optional authenticated mode derives identity server-side from session, rejects inconsistent request identity, enforces existing local host/token and Origin checks; HttpOnly SameSite=Strict cookie. Loopback HTTP only, not TLS; cookies are not port-isolated. Do not expose the server on a network or treat it as protection against a hostile local machine/process. No MFA, SSO, per-user rate limit, password recovery, encryption at rest, session persistence or production identity management. Authenticated mode intentionally blocks cross-city capacity reporting because demo actor IDs (`c`, `r`, `d`) are reused across institutions and do not prove a shared person's identity. Existing city engine remains in demo mode. Explicit institution membership mapping must precede enabling this capability for authenticated users.
- `work.py`: optional principal guard applies to Work tasks, timed and event-driven watches, worker advances and owner check during plan approval. Disabled or role-mismatched accounts cannot continue; already completed actions are not reversed. Account enable/reset can resume old work; separate cancellation/transfer lifecycle remains open. Scope of this guard is Work, not all low-level direct Python APIs. CLI/filesystem administrators are trusted; hash chain is not a tamper-proof external anchor.
- `work_ui.html`: login, session restore, logout, expiry and clearing of local rendered history and attachments, hidden demo identity selectors in authenticated mode. JS syntax validated, no full browser click test. Actual HTTP endpoints exercised with cookies and cross-org/role spoofing, correct independent approval, account role revocation. No secure browser storage of passwords/tokens by app. The existing demonstration identity remains in legacy demo only. All synthetic data and demo assumptions remain explicit.
- `test_local_auth.py`: 18 new tests, 18 passed in 7.40s. Total collected 802. Initial combined run timed out (no assertion failure shown; exact cause not established). Separate disjoint collected-node groups ran to completion: first 472 passed in 25.06s, remaining 330 passed in 30.56s. Logs: `tests_v36_first.txt`, `tests_v36_remaining.txt`, `tests_auth_v36.txt`; original incomplete run retained as `tests_v36.txt`. Combined 802/802 in two runs, not a single uninterrupted regression. Prior 784 tests included. No model inference, real operational or production security certification.

# V0.37 – Institutional Identity (current release)

Authenticated Work accounts may now have one primary and additional explicitly administered institutional memberships, with one actor/role per institution and optional absolute UTC Unix-second expiry on secondary memberships. Existing account rows are retained; initialization adds a table without rewriting old tasks. Local trusted CLI commands:

```
python work_secure.py create worker tourism c
python work_secure.py grant worker maintenance r
python work_secure.py memberships worker
python work_secure.py revoke worker maintenance
python work_secure.py serve --open
```

For time-limited access add `--expires-utc UNIX_SECONDS` to `grant`. The administrator must convert the intended local date/time to an unambiguous UTC timestamp. Expiry is exclusive (access denied at the exact boundary). The primary membership is not time-limited; disable the entire account to revoke it. Secondary memberships cannot currently be renewed, reassigned or re-granted after expiry/revocation. This is intentional conservative behavior to avoid inheriting a previous person's work. Existing fixed synthetic actor registry remains; new real personnel provisioning, same-institution shift substitution, physical attendance, facility-scoped guard rights, delegation transfer, explicit cancellation and password recovery remain gaps. A temporary membership is permission, not evidence that a shift is actually covered.

- `local_auth.py`: exclusive ownership across primary and secondary memberships, transactional grant/revoke and appended audit events; current kernel role and account enabled status are checked for every active membership. Revocation/expiry denies Work access, worker continuation and watch triggers for that principal. A session switch preserves the original creation/absolute timeout and does not authorize an arbitrary org/actor supplied by the browser. Account disable applies to all memberships. Existing reset behavior can re-enable paused work on still valid memberships. Expiry depends on trusted system wall time; clock rollback, direct database tampering and concurrent administration during an in-flight operation are not hardened. The local administrator is trusted, and no separate administrator identity is recorded in grant audit events.
- `city_capacity.py`: authenticated report and scheduled/readback access permitted only if every required organization's director principal is explicitly bound to the same account. Existing engine requires the same actor ID across those organizations, and all required director memberships; no partial report or generic cross-org role joins. Revocation denies retrieval of earlier report and its subsequent scheduled runs. Previously exported copies cannot be recalled. This replaces V0.36's blanket authenticated-mode city report block.
- `work_demo.py`, `work_secure.py`: session-derived identity, list/switch endpoints, CLI grant/revoke/list. No remote membership administration. Single local process remains the intended deployment. Existing direct Python motor interfaces are not secured by the HTTP account guard.
- `work_ui.html`: authorized workspace selector; resets prior context, attachment list, history and pending request retry on switch. Unsent text/attachments prevent switch until sent or cleared. Session identity mismatch clears the local rendered view; a report absent from refreshed history is removed from the active view. JavaScript syntax checked only; no full browser interaction test. Other previously identified auth limits remain (loopback only, no TLS/MFA, no production deployment).
- `test_institutional_identity.py`: 20 new tests, 20 passed in 8.39 s, including actual local HTTP session switching and external CLI-equivalent revocation. Full collection 822 tests, split into disjoint 411-node groups: 411 passed in 20.94 s and 411 passed in 47.28 s. Groups ran concurrently as separate test processes, not a single uninterrupted run. Logs included. No new runtime dependencies, LLM inference or real municipal data.
- `demo_institutional_identity.py`: reproducible synthetic scenario, two workspaces and two timed watches before expiry, one after expiry; five-institution city report permitted then inaccessible after one grant revoked; chain verified. `demo_institutional_identity_output.json` contains actual run result.

Next priority: secure daily guard/reception workflow (key not returned/lost, visitor/contractor departure, actual shift handover/absence) with explicit permissions and exception handling, followed by cancellation/transfer and backup/restore. Do not equate grant permission with verified physical presence.

# V0.38 — Everyday Operational Intelligence

27 new tests; 849 total passed in two disjoint processes (424 in 21.81 s; 425 in 44.50 s). No new dependencies. `reception.py` extends the existing `SecurityOps` note ledger, not an independent visitor database. Guard-only on-duty arrivals/departures, explicit visit ID and opaque reference, one active visit per reference/site, explicit UTC minute deadline. Exact replay idempotent while authorized; changed payload rejected. Current reports flag elapsed deadlines strictly after the deadline, never infer departure or physical presence. No calendar schedule automation. A recorded key deadline is pinned to the custody revision; a handover deadline to the shift revision. Reporting missing keys blocks issuance, cancels pending issue proposals, does not alter recorded custody, permits confirmed return, and requires a separate reviewer to clear the exception after recorded custody is empty. The review reference is an assertion, not independent proof of a physical recovery. Reception notes are bound to ledger entries and deletion/mutation is detected on report; handover snapshots include the notes. Source note identifiers and hashes accompany reports. Reports omit visitor references, guard and recipient names. Time is integer UTC minutes; UI formats Budapest local time. No historical replay, time-zone input conversion or daylight-saving roster scheduling.

`Ellenőrizd a portaszolgálatot` or `Mutasd a portaszolgálat állapotát` in security_provider, c or r with exactly one authorized security site. Use the existing timed Dot watch (not the event trigger) for deadlines. Work authorizes the principal as before and checks site scope, including on retrieval. Reports appear as readable artifact sections plus JSON. The HTTP auth/report/watch/logout test passed. Guards' write operations are still trusted Python API only; not exposed to HTTP and not connected to real identity lifecycle or physical access hardware. Real key return still requires two actors as before. No real visitor details, camping bookings, legal guest reporting, emergency dispatch, notification deduplication between timed slots, visitor corrections, rescheduling of visit deadlines, missing-key replacement, or absent-guard substitution. The UI JS syntax check passed; no browser click test. Current mutable custody/shift state remains a materialized view; legacy timestamps and all DB rows not independently reconstructed/validated. Ledger scans are unbounded and need performance work for live data. The prototype is local only, not production ready.

`python -m pytest -q test_reception.py` -> 27 passed in 2.03 s. `python benchmark_reception.py` -> 30 synthetic cycles, 60 reports, 60 key transfers, 30 handovers, 30 arrivals and departures each, 30 each of overdue visits/keys/handovers and blocked missing-key issues, 30 replay requests without new events, 511 audit events, chain valid, 1.3068 s. The first benchmark attempt contained a missing actor argument; fixed in the script before the successful recorded run. Regression logs `tests_v38_part1.txt` and `tests_v38_part2.txt`. Prior README archived in README_v37.md.

# V0.39 – Frontline Work Experience

- `frontline.py`: authenticated, explicitly site-scoped actions for guards, recipients, reviewers and coordinators. Eleven supported operations: arrival, departure, key issue/return initiation, recipient confirmation, key deadline, missing key, reviewer resolution, handover initiation/confirmation, shift deadline. Guards/recipients have no management Work privileges. Recipients receive only their own pending proposals, not the visitor report. Confirmation checks the counterpart's active account. Exact schemas, server-generated UTC event time, explicit deadline UTC minutes, no LLM execution or autonomous authority.
- `security_transaction.py`: nested savepoints for security/reception mutations. `frontline_receipts` stores request fingerprint, operation, site, timestamp and result, bound to the existing SHA-256 chain. Mutation and receipt atomic. Same actor/request and payload replay across minute changes or server restart returns original receipt; changed payload or damaged receipt rejected. A new conflicting pending proposal for the same key revision/handover snapshot is blocked. No external physical event is verified. Full chain verification per action is deliberately conservative; scaling not measured.
- `work_ui.html`: contextual quick-recording cards in the same Work shell, separate guard/recipient controls and coordinator/reviewer actions. Explicit submission and confirmation; no arbitrary natural language write. Keeps pending request in memory for retry on network loss, clears only on acknowledged response or first definite validation error. Does not recover pending form after browser reload or logout. Date input uses explicit ISO date and offset or Z (e.g. `2026-12-05T18:00+01:00`), validates calendar and numeric offset. Browser workflow not verified: `browser_frontline_test.py` attempts true Chromium interaction; environment denied navigation (`net::ERR_BLOCKED_BY_ADMINISTRATOR`). JavaScript syntax checked and nine independent timestamp checks passed. Do not treat this as UI acceptance.

## Try local authenticated prototype (synthetic only)

```
python work_secure.py create guard1 security_provider g1
python work_secure.py create guard2 security_provider g2
python work_secure.py create recipient security_provider holder
python work_secure.py create coordinator security_provider c
python work_secure.py create reviewer security_provider r
python work_secure.py serve --open
```

Use different passwords and separate browser profiles/contexts or sign out between accounts; the same browser origin shares the session cookie. The configured demo starts with g1 on duty. Use pseudonymous references, not real visitor or credential data. A key transfer requires a separate recipient login; a handover requires the other guard's own login. The coordinator can still request `Ellenőrizd a portaszolgálatot` and set a timed Dot. No production deployment. No real actor registry, batch actions, visitor extension/correction, full shift calendar, offline synchronization, or formal security review. No new runtime dependencies.

## Reproduction

- `python -m pytest -q test_frontline.py` (19 new tests including one real multi-account HTTP test). Full 868 tests collected and passed in two disjoint groups (434 each; 36.39 s / 46.69 s); see `tests_v39_part1.txt`, `tests_v39_part2.txt`.
- `python benchmark_frontline.py`: 30 synthetic cycles, 240 recorded receipts and 240 identical retries, no duplicate receipts, 60 confirmed key transfers, 30 confirmed handovers, 30 closed visits, 523 audit events, verified chain, 2.859 s (excluding setup). See `benchmark_frontline_output.json`.
- `python browser_frontline_test.py`: optional Playwright/Chromium interaction test; blocked by environment, see `browser_frontline_output.json`.

# V0.40 – Secure Key Transfer

Implements the user's shared-port terminal workflow. A guard stays authenticated; a designated recipient enters a dedicated four-digit key PIN to confirm actual physical handover. On issue, guard selects asset and recipient; on return, the current recorded holder is resolved server-side. The recipient does not get a login session. The existing separate-account route is retained as a fallback, not an automatic bypass. All existing Work/Dot and reception capabilities remain.

## Local synthetic setup

```
python work_secure.py create guard1 security_provider g1
python work_secure.py create recipient1 security_provider holder
python work_secure.py pin-set security_provider holder
python work_secure.py serve --open
```

The `pin-set` command prompts twice without echo; leading zeroes are allowed. Simple repeated digits and a few obvious sequences are rejected. `python work_secure.py pin-revoke security_provider holder` removes the credential. Only the trusted local administrator can provision/revoke PINs. Account password reset/disable changes generation and invalidates the existing PIN. Configure a new PIN after account reactivation. A recipient must have active account membership and the existing recipient role at the site; per-individual-key authorization is not yet implemented. PINs are independent of login passwords; same numeric PIN chosen by two recipients is not prohibited, so explicit recipient selection is required for issue. No PIN-only identity search.

- `key_pin.py`: per-recipient salted scrypt verifier, no plaintext storage; rolling 5 failed attempts per organization per 300 seconds, durable across restart. The limit can block legitimate users in the same organization; alternative separate-login flow remains available. Failed attempts are counted, not full audit events. The wall clock and trusted local DB/OS are dependencies. Four digits provide low entropy: a stolen database permits offline guessing, despite scrypt. No server-side pepper or production-grade protection for a hostile device. PINs can be observed/shared; this is evidence of credential use, not proof of physical delivery or identity, and does not prevent collusion.
- `frontline.py`: PIN-confirmed proposal, custody update and audit-bound receipt share a transaction; existing site/role, on-duty, missing-key and pending-proposal gates remain. Expected key revision prevents stale requests. Return resolves recorded holder on server. Replaying a committed identical request returns only its original receipt without another PIN or state mutation; changed payload rejected. PIN never enters a receipt, proposal, or event body. Same request with no successful receipt still needs PIN verification. Full browser reload recovery remains open.
- `work_demo.py`: authenticated `frontline_pin` endpoint. `work_ui.html`: masked PIN field, numeric keyboard hint, PIN cleared before the request result, no PIN in retained retry payload. JS syntax check passed, full browser click test not performed. Guard selection uses demo actor IDs, not real employee names. Local loopback prototype only.
- `test_key_pin.py`: 18 new tests, including actual HTTP server with a single guard session, incorrect recipient PIN, persistent throttling, revocation/reset, stale revision, atomic rollback, missing key, repeat receipt and inability to log in with the PIN. All 886 collected tests passed, in two nonoverlapping groups of 443 (42.72 s and 54.57 s). Earlier targeted run 36 passed (17 new + 19 inherited); separate HTTP test passed. See logs.
- `benchmark_key_pin.py`: 30 synthetic issue/return cycles, 60 committed transfers, 60 exact receipt replays, 60 unique receipts, final revision 60, 222 audit events, chain valid, 7.171 s including verification and repeat requests, excluding account setup. No LLM calls. Not real-world timing, no production security certification. Broader operational continuity goals deferred in favor of requested key workflow.
