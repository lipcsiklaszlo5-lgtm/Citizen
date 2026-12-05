# Citizen V0.22 — Adaptive Intelligence
Data Daynamic · Nyírbátor reference implementation · experimental sandbox

Built from the supplied V0.21 archive. All earlier modules and tests retained. No additional dependencies, OCR, LLM or external actions.

## Implementation
`continuous.py` adds opt-in `adaptive_v2` via `ContinuousOps.prepare(..., method='adaptive_v2')`. Existing default `worst_v1` and previous metadata remain compatible. StrategicOps independently recomputes the named calibration at proposal and approval; method changes, changed source facts and stale proposals are rejected. The existing independent ledger checker remains unchanged. This is not a formal proof or automatic expenditure authorization.

The new estimator weights up to five eligible outcomes in chronological order by 1,2,4,8,16 (only as many weights as observations), with two pseudo-observations worth of original estimate at weight 1. Each savings ratio is capped at 100%, each cost ratio floored at 100%; arithmetic uses integer basis points. With at least four eligible outcomes, two recent observations consistently at least 1500 basis points apart from both preceding observations in savings or cost ratios trigger an observed shift diagnostic. Then focus on the last two observations; omit the prior for deterioration or mixed changes. No change detection is possible before observed evidence. Minimum 3 samples, 12-month lookback, organization/option/bucket/context scope, distinct reviewer, source revalidation and nonpositive net/service degradation blocking from V0.21 remain. The caller still chooses whether to use learning; the block is not a global authorization gate. Neither causal attribution nor real-world service quality is proven by this design.

## Reproduction
```
python -m pytest -q
python benchmark_adaptive.py --seed 2219
python benchmark_adaptive.py --seed 70226
python benchmark_adaptive_shift.py
```
495 tests passed in 8.34 s (473 retained + 22 new). Integrated synthetic benchmark: 640 scenarios across 8 regimes, 1920 historical trials, two seeds. The future observation is generated after all three proposals. Runtime 5.513 + 5.554 s. 640/640 audit checks passed. The new policy blocked repeat suggestions after 142/142 subsequently confirmed nonpositive outcomes (139 negative, 3 zero). All observations are synthetic. No real Nyírbátor financial outcome validated.

| Metric | V0.20 baseline | V0.21 worst | V0.22 adaptive |
|---|---:|---:|---:|
| Absolute net forecast error sum | 58262 | 45527 | 44564 |
| Negative choices | 139 | 120 | 139 |
| Missed profitable choices | 0 | 200 | 0 |
| Simulated net if followed | 40454 | 24995 | 40454 |

V0.22 reduced error 23.51% vs baseline, 2.12% vs worst. Its selections were identical to the baseline on this benchmark: all 640 options selected. It gave up V0.21's protection against some marginal losses. Therefore keep adaptive opt-in and do not claim decision superiority. Synthetic near-break-even: 21 negative choices adaptive vs 2 worst; unseen sharp deterioration: 80/80 negative choices under each policy. Repeated nonpositive outcome block is reactive and within the configured lookback/context.

## Separate policy-only shift benchmark
1000 synthetic cases, 200 each of observed improvement, observed deterioration, stable history, transient latest observation, and unseen future shift. Shift classification matched the constructed label in all cases (unseen shift correctly labeled no observed shift, NOT predicted). The two observed-shift regimes each have 200/200 matching classifications. Direct estimator MAE (baseline/worst/adaptive): observed improvement 33.15/91.985/13.43; observed deterioration 122.53/5.365/4.66; stable 82.105/10.395/10.06; transient latest 82.07/47.88/13.835; unseen shift 122.505/85.09/92.695. This is a separate pure estimator test, not an integrated city simulation. Synthetic ranges deliberately separated; no evidence of real-world shift sensitivity. The 4-sample confirmed-outcome integration test also passes.

## Limits and next step
Parameters and regimes chosen by the author, not learned from municipality data. No empirical out-of-distribution validation, real outcome feed, causal inference or autonomous actions. Sudden unobserved changes cannot be detected ahead of time. The existing monthly inputs limit how many isolated comparable samples fit in the lookback window. No mixed-document large stress test or OCR was added in this revision. Preserve prior public municipal configuration and modules. Next: integrated mixed-format data quality and operational benchmark; separately investigate calibrated uncertainty and conservative pilot/review options for near-break-even situations. Keep V0.20 and V0.21 policies available.
