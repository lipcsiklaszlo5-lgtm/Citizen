# Citizen V0.33 — Goal-Oriented Operational Reasoning
Data Daynamic | Nyírbátor reference | local synthetic Work/Dot prototype.

## Run
`python work_demo.py --open` (dependencies and OCR setup: README_v28.md, README_v25.md). Choose the tourism demo institution and coordinator. Examples:
- `2026-11: Derítsd ki, miért nőttek a kiadások`
- `2026-11: Vizsgáld meg, van-e hiány a vagyonvédelmi lefedettségben`
- `2026-11: Hogyan lehetne gazdaságosabban működtetni az intézményt anélkül, hogy romlana a szolgáltatások színvonala?`
The last example requires explicit assumptions for a plan. The demo assumptions checkbox supplies synthetic assumptions only. Use the existing event-mission option to delegate recurring responsibilities. The local program must be running. A separate reviewer can approve a review task, not spending or a change to actual services.

## Changes
`outcome.py` adds four bounded outcome categories and maps them to the existing capability planner. `delegation.py` and `work.py` preserve objective metadata in the audited task and contextual period continuation. `event_watch.py` preserves it when queuing work from relevant events. `mission.py` adds an outcome brief to the final result without adding a checkpoint or execution authority. The brief records evidence gaps and, for comparable cost inputs, an arithmetic decomposition (energy, maintenance, other residual). Conflicting/incomplete/inconsistent cost inputs do not produce a decomposition. No proof of causal attribution, physical presence, service quality, or authorization. `work_ui.html` presents the brief and gaps. Named known site/city expressions are rejected for institution-level calculations rather than silently broadening scope; this is a bounded guard, not general entity resolution. All existing capabilities remain in the archive.

## Verification
`python -m pytest -q`: 747 passed in 41.97s (731 prior + 16 new). Node JavaScript syntax check passed. `python benchmark_outcome.py`: 24 synthetic language challenge cases, 8/8 known positive phrasings, 0/8 novel paraphrases, 3/3 scope abstentions, 5/5 unsupported/unsafe abstentions. All 24 chains verified, no automatic operation or payment authorized. Benchmark runtime 0.342s. The challenge set is manually authored, not an independent linguistic benchmark. `demo_outcome_output.json` contains actual program outputs for four objectives and abstention. The cost delta is 1,000 HUF (500 energy, 0 maintenance, 500 other residual) from synthetic inputs. No external model inference. No new dependencies.

## Limits and next step
This is bounded outcome-to-capability compilation, NOT general reasoning or natural language understanding. Novel phrasings failed. The institution scope is the selected sandbox institution; site-level finance and quality KPIs require a new verified data model. Service protection flags in scenario assumptions are not proof of actual quality. A proposal with gaps is a modelled candidate for review, not a safe execution decision. The selected institution's aggregate values cannot answer Sárkányfürdő-specific questions. No actual municipal outcome, browser click test, or real LLM inference. No model weights found locally; existing opt-in loopback adapter remains. Prioritize a real local LLM interpretation benchmark and facility-level evidence before adding more hand-written language templates. No production authorization or identity management.
