# Citizen V0.21 — Continuous Operational Intelligence
Data Daynamic · Nyírbátor reference implementation · experimental sandbox

Built on V0.20. No new dependencies, no LLM, no OCR or external actions. Earlier municipal, dispatch, facility, security, economic, and document modules are retained.

## New functionality
- `continuous.py`: explicit registration of a single isolated intervention following a completed strategic review. The review is not itself implementation evidence. Separate implementation assertion, cost, context/version and comparison amount/evidence are recorded before the outcome is imported.
- Subsequent monthly cost data comes from the existing Data Engineer. A separate reviewer confirms the outcome and whether service quality was unchanged. Observed gross difference = preregistered comparison amount minus imported subsequent cost; net = gross minus separately asserted implementation cost. The compared cost must exclude the intervention cost; comparability and scope are asserted, not automatically verified. This is not causal attribution.
- Calibration is scoped to the same organization, intervention ID, bucket and caller-supplied context. It uses only outcomes confirmed by the requested logical clock and no later than the planning month, with a 12-month lookback. Three samples are required for calibration; a negative or zero net outcome, or asserted service degradation, blocks even with fewer samples. Changed source snapshots block the affected option. Savings are capped downward by worst observed realization, costs raised by worst observed cost ratio. Original estimates are used as the learning denominator even if the historical proposal was calibrated.
- `ContinuousOps.prepare()` adds optional learning provenance to strategic assumptions. The V0.20 strategic dossier independently recomputes those adjustments at proposal and review approval; stale or changed learning metadata is rejected. Existing V0.20 workflow without optional calibration is unchanged. No spend or implementation authority is conferred. Calibration is optional, not an unavoidable policy gate.
- Registration, confirmations, and plan review are linked to the existing SQLite audit log. No claims of actual signature, immutable ledger, or production authentication.

## Reproduction
From extracted directory (same dependencies as V0.20):
```
python -m pytest -q
python benchmark_continuous.py
python benchmark_continuous.py --seed 92026
```
`tests_v21.txt`: 473 passed in 8.06 s (447 existing + 26 added).

## Forward benchmark (synthetic)
240 scenarios (4 regimes, 30 per regime, 2 seeds), 720 historical trials. New outcome sampled after both the original and calibrated strategic proposals. Both planners see the same inputs. A further 60 simulated loss-making outcomes are explicitly registered and confirmed to test subsequent blocking. 240/240 chain verifications succeeded. Times 1.927 s and 1.869 s. Zero model calls.

| regime | original vs calibrated absolute net error sum | profitable options missed by calibrated | loss-making choices original / calibrated |
|---|---:|---:|---:|
| persistent overestimate | 6927 / 828 | 41 | 0 / 0 |
| accurate estimate | 590 / 877 | 0 | 0 / 0 |
| improving environment | 850 / 8165 | 46 | 0 / 0 |
| deteriorating environment | 11835 / 11221 | 0 | 60 / 60 |

Calibrated policy improved error under persistent overestimate (88.05% reduction) but was overly conservative in profitable cases. In deteriorating conditions both policies initially incurred losses; after the first observed and independently attested loss, calibration blocked repeat selection in 60/60 cases. This is a reactive safeguard, not advance detection. Total simulated net if followed: original 17,972 HUF, calibrated 9,112 HUF. The latter is worse in this benchmark; do not make this optional policy the default. All costs are small synthetic HUF values, not real savings or observed municipal outcomes. Regimes, sample minimum and lookback were chosen by the author; data are not an independent empirical sample. See raw JSON for all counts.

## Limits and next step
No autonomous causal discovery, implementation control, or automatic observation of physical work. Caller roles, clock, comparator, actual implementation cost, service quality and context are trusted sandbox inputs. Registration before import does not prove registration before the real-world event. Whole-snapshot invalidation can be overly strict, and multiple simultaneous interventions cannot be attributed by this design. A blocked historical context may age out after 12 months; manual review is still needed. No new continuous background process. No real Nyírbátor financial outcome validated. Improve calibration and compare adaptive forecasts to simple references before using it as default. Consider a separate low-cost pilot/recalibration mode to avoid irreversible stale assumptions, and an evaluation with actual measured data.
