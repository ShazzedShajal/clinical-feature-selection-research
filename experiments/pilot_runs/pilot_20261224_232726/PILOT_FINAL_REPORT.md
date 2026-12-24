# PILOT - NOT FOR FINAL RESEARCH ANALYSIS

## A. Executive verdict

**PILOT FAILED**

The pilot stopped because the real-data execution exceeded a 25-minute bounded
wait and remained active without completing or persisting a dataset unit.
No pilot unit completed successfully.

## B. Execution summary

| Dataset | Method | Status | MCC | Runtime | Selected features |
|---|---|---|---:|---:|---|
| Early Stage Diabetes UCI 529 | ALL | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | MI | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | BPSO | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | BGWO | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | BGA | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | MI+BPSO | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | MI+BGWO | INCOMPLETE — interrupted | — | — | — |
| Early Stage Diabetes UCI 529 | MI+BGA | INCOMPLETE — interrupted | — | — | — |
| Cleveland UCI 45 | ALL | MISSING — not started | — | — | — |
| Cleveland UCI 45 | MI | MISSING — not started | — | — | — |
| Cleveland UCI 45 | BPSO | MISSING — not started | — | — | — |
| Cleveland UCI 45 | BGWO | MISSING — not started | — | — | — |
| Cleveland UCI 45 | BGA | MISSING — not started | — | — | — |
| Cleveland UCI 45 | MI+BPSO | MISSING — not started | — | — | — |
| Cleveland UCI 45 | MI+BGWO | MISSING — not started | — | — | — |
| Cleveland UCI 45 | MI+BGA | MISSING — not started | — | — | — |

The interrupt occurred after preflight and before a dataset result file or
`units.json` was persisted.

## C. Technical verification

- **Dataset integrity:** Diabetes local SHA-256
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
  matched the expected value. Cleveland local SHA-256
  `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`
  matched the locked value.
- **Cleveland provenance:** independent official provenance remains
  unconfirmed.
- **Preflight:** Diabetes preflight reported 520 rows, 251 groups and feasible
  5-fold outer partitions. Cleveland preflight and Cleveland split preflight
  were included and passed before execution.
- **Leakage safeguards:** the pilot runner uses `run_outer_fold_protocol`,
  `OuterTestVault`, fold-local preprocessing and the same split/preprocessing
  code; no safeguard was disabled.
- **Diabetes duplicate tuples:** preflight reported 251 predictor groups and
  zero outer-fold train/test group overlap in reported outer folds.
- **RF 300/300/300:** isolated pilot configuration records fitness,
  inner-validation and final RF as 300.
- **Pilot overrides:** outer split count 1; one optimizer run; budget 20;
  population 20; inner CV 3; fitness CV 3; alpha 0.95.
- **Production isolation:** pilot configuration and output are separate. The
  approved protocol and expected-unit manifest were not modified.
- **Optimizer accounting/result persistence:** no completed unit, so optimizer
  accounting and result loading could not be verified for this pilot.
- **Resume behavior:** the runner had no completed unit to resume and no
  resume mechanism was exercised.

## D. Hardware performance

- Total observed bounded wait: more than 25 minutes.
- Dataset runtime: unavailable because no per-dataset completion metadata was
  emitted before interruption.
- Runtime per method: unavailable.
- Peak memory: not reliably measurable by the available tracemalloc. A sampled
  process working set was approximately 168 MB near the end of the wait; this
  is not reported as peak memory.
- Bottleneck: extended real-data execution remained active without intermediate
  persistence; continued execution was stopped conservatively.
- Full-experiment runtime: no estimate is provided. No measured per-method or
  per-dataset runtime exists, and the request budget differs from production.

## E. Problems and limitations

- No dataset/unit completed within the bounded wait.
- Diabetes execution was interrupted; Cleveland was not started.
- 16 combination statuses are incomplete/missing rather than failed evaluations.
- The pilot runner prints its output directory only at completion, so the
  active dataset cannot be distinguished safely from the external process view.
- No exceptions were recorded; interruption is not represented as a pipeline
  failure.
- Cleveland official independent provenance remains unresolved.
- No optimizer or SHAP output was persisted.

## F. Next action

**Fix a specific blocker and repeat only the affected pilot units.**

The specific blocker is insufficient progress visibility/runtime control for
the integrated real-data unit. Add bounded progress/persistence for pilot
execution and isolate or measure the integrated unit before repeating; do not
change approved RF/CV/methodology settings or production configuration.
