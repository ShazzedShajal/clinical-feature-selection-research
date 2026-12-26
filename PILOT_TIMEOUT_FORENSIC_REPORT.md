# Diabetes Production Pilot Timeout Forensic Report

## Scope and method

Read-only analysis of `experiments/pilot_runs/production_pilot_r0_f0`.
No pilot file was modified, no experiment was rerun, and no production or protocol setting was changed.

## Executive result

The production unit did **not** complete and did **not** produce a scientifically usable result.
It timed out at the configured 240-minute protocol-worker deadline while still in the first inner fold's preprocessing/fitness-CV stage.

The only persisted unit result is a `complete: false` timeout record.

## 1. Exactly where execution stopped

Measured facts:

- The pilot report records `status: TIMEOUT`, `complete: false`, `elapsed_s: 29060.147327399998`, `max_minutes: 240.0`, and `fold_runtime_s: 29060.147327399998`.
- `29060.147 s` is approximately 484.34 minutes (8 h 4.34 min), about 244.34 minutes beyond the 240-minute protocol limit.
- Overall pilot wall runtime was `29068.201 s`, approximately 484.47 minutes.
- The last progress record states:
  - `Inner fold preprocessing and fitness CV`
  - `Inner fold: 1/3`
  - `Status: RUNNING`
- It never emitted the corresponding completed record.
- The log contains only `Production pilot exceeded the configured 240-minute timeout`.
- The timeout result JSON also has `complete: false` and `status: timeout`.

The process stopped inside inner-fold 1 before inner validation began. No later method or outer-test stage was reached.

## 2. Methods and stages completed

Available progress evidence shows:

| Stage | Status | Evidence |
|---|---|---|
| Protocol outer-fold execution | Started, not explicitly completed | One running record |
| Inner CV partitioning | Completed | Running record and completed record, timestamp delta 0.011 s |
| Inner fold 1 preprocessing and fitness CV | Running at timeout | No completion record |
| Inner fold 2 preprocessing and fitness CV | Not started | No record |
| Inner fold 3 preprocessing and fitness CV | Not started | No record |
| Inner validation, including inner-fold baselines/wrapper results | Not started | No record |
| Training-side feature selection | Not started | No record |
| Outer-training selected optimizer rerun | Not started | No record |
| Outer-training wrapper/hybrid reruns | Not started | No record |
| Final model fitting | Not started | No record |
| Protected outer-test evaluation | Not started | No record |
| Result serialization | Not started | No record |

No BPSO, BGWO, BGA, ALL, MI, or hybrid method run completed in this pilot.

## 3. Runtime consumed by available stages

Measured:

- Pilot startup through final report: approximately 484.47 minutes.
- Protocol worker elapsed: approximately 484.34 minutes.
- Inner CV partitioning: 0.011 seconds between the two recorded timestamps.

Not directly measurable:

- Protocol outer-fold setup/runtime.
- Inner-fold 1 preprocessing and fitness-CV runtime from stage completion information.
- Remaining inner folds and all later stages.

The inner-fold 1 stage began approximately 8.544 seconds after the RSS monitor start and remained the active state until worker termination.
Because no stage-completion timestamp was persisted, the report's 29060.147-second value is a protocol-worker/timeout value, not a measured inner-fold stage runtime.

## 4. Peak RAM usage

Measured from `rss_samples.jsonl`:

- 12,721 RSS samples.
- Initial RSS: 155.2890625 MB.
- Maximum RSS: 312.2109375 MB.
- Pilot report `peak_rss_mb`: 312.2109375 MB.
- Final RSS after the worker shutdown: 155.86328125 MB.

The RSS sample timestamps begin at 02:45:53 and end at 10:50:15.
The sample stream has large observation gaps, including a roughly 30-minute gap from 04:05 to 04:35 and a much longer gap thereafter.
These gaps reduce confidence in continuous RSS monitoring but do not change the recorded peak.

No observed memory exhaustion or OOM event is present; peak RAM was approximately 312 MB, far below the stated 8 GB machine capacity.

## 5. Scientific validity and reuse of partial results

The partial data are **not scientifically reusable as fold or method results**:

- The timeout JSON contains administrative status only.
- The inner CV partitioning completed in memory, but its partition manifest was not written to the timeout result.
- No inner-MI eligibility masks, inner-fold optimizer records, cache accounting, inner-validation metrics, selected features, predictions, SHAP values, or fold runtime by method were persisted.
- The final result JSON explicitly has `complete: false`.
- The pilot report explicitly has `complete: false`.

The four progress lines and RSS samples are valid operational telemetry, but they are not scientific evidence.
No partial fold artifact exists that could be safely combined with a later run.
The timeout runner is monolithic; restarting and splicing partial state could mix process state or seed state and was not implemented.

Reuse verdict: **No partial fold or optimizer result is safely reusable.**
The isolated timeout artifacts should be retained for forensic evidence only.

## 6. Why the unit exceeded 240 minutes

Measured evidence:

- Execution consumed more than eight hours instead of stopping at the 240-minute worker limit.
- It spent the entire observed protocol stage in inner-fold 1 preprocessing/fitness-CV.
- RSS remained far below available memory; memory exhaustion is not supported by the evidence.
- No method completion or candidate-result accounting is present.

Protocol workload evidence:

- The approved configuration used 3 inner folds, 3 fitness folds, 3 optimizers, 2 wrapper/hybrid modes, 3 optimizer runs, population 20, and budget 300.
- The first inner fold alone can execute wrapper and hybrid optimizer runs. It should not be treated as a negligible setup stage.
- The timeout occurred before candidate accounting could be persisted, so candidate requests, cache hits, unique evaluations, and per-method runtime are unknown.
- The final result has no optimizer accounting fields.

Conclusion: the unit exceeded four hours because inner-fold fitness optimization for the full-budget Diabetes protocol was computationally much slower than the 240-minute bound.
The available artifacts do not identify a specific optimizer or candidate as the bottleneck because no optimizer log or accounting record was emitted before termination.

## 7. Realistic runtime estimate

### Measured facts

- This unit is a lower bound of at least approximately 484 minutes because it did not complete.
- A reduced 20-request BPSO pilot on the same workspace recorded:
  - 151.4556 seconds wall time;
  - 100 candidate requests;
  - 300 fitness RF fits;
  - zero cache hits.
- The full production protocol is substantially larger:
  - 75 optimizer runs per unit;
  - up to 900 fitness RF fits for a 300-request, 3-fitness-fold run;
  - up to 67,500 optimizer fitness RF fits per unit in the no-cache case.

### Estimate

A defensible planning estimate is **6 to 34 hours per complete production unit**, with substantial uncertainty:

- Lower/technical RF-fit-only bound: approximately 6.0-7.1 hours, based on measured 0.32-0.38 seconds per 300-tree fitness RF fit.
- Rough wall-time scaling bound: approximately 34 hours, based on linear extrapolation of the reduced 20-request BPSO pilot.

The 34-hour figure is a scaling estimate, not a measured full-unit result.
The true runtime may be outside this range because cache behavior, Python/Windows process overhead, optimizer differences, and in-memory state are not measured for this timeout.

The timeout itself establishes that the production unit is unlikely to complete under 240 minutes on this machine.
It does not support a precise estimate or a claim that the protocol should complete in a particular time.

## Final determination

- **Execution stop:** first inner fold, preprocessing/fitness-CV, at the 240-minute timeout.
- **Completed stages:** outer-fold startup and inner CV partitioning only.
- **Completed methods:** none.
- **Peak RAM:** 312.2109375 MB.
- **Candidate requests/cache/optimizer accounting:** unavailable.
- **Partial scientific results:** none safely reusable.
- **Measured runtime:** incomplete unit consumed at least 484 minutes.
- **Realistic estimate:** 6-34 hours per complete unit, with 34 hours being a rough scaling estimate rather than a measured result.
