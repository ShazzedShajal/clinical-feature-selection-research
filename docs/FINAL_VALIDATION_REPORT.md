# Final Validation Report

> Historical report from before the approved 50-tree configuration and final
> preflight audit. Its 100-tree conclusions are preserved as historical
> evidence; see [FINAL_PREFLIGHT_REPORT.md](../FINAL_PREFLIGHT_REPORT.md) for
> current readiness.

## Verification completed

- Full test suite after the compact runner and validator changes: **226 passed,
  3 warnings** in 177.69 seconds. Warnings are the existing one-sample
  synthetic-statistics test's degrees-of-freedom/NaN warnings.
- Focused compact protocol/optimizer tests: **41 passed**.
- Python compilation (`python -m compileall -q src experiments tests`): passed.
- Dataset hash and shape: passed (520 rows, 16 predictors, binary target).
- Duplicate profile groups: 251 unique profiles, 107 duplicated groups.
- Reproduced 60 split identities: five outer, fifteen inner, thirty inner-fitness,
  and ten outer-fitness partitions; group leakage checks passed.
- Real-data one-fold diagnostic dry run: completed; process wall 41.15 seconds,
  fold pipeline 33.96 seconds, 2 requests/run, all eight methods, 36 inner and
  12 outer run records.
- Strict diagnostic unit validation: passed. In-memory incomplete and
  incompatible result mutations were rejected.
- Manifest and artifact verification: passed, including dataset/config/source/
  split identities and result/SHAP checksums.
- Lifecycle lock cleanup: passed; lock absent after run.
- Exact fitted-model cache: disabled. Candidate result cache remains enabled.
- Main experiment: not run.
- Final diagnostic identity: configuration SHA-256
  `30209cebc4ce51679568fb639e7fc7386c3faaaee9527a2fc082911d6bf8e4d1`;
  dataset SHA-256
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`.
- Manifest inventory: 60 split records, 240 optimizer seed identities, 40
  final-model seed identities; strict manifest independently verified.

## Pilot result

The original ordinal-encoded training-side pilot produced:

| Trees | Mean F1 |
|---:|---:|
| 50 | 0.9337 |
| 100 | 0.9429 |
| 150 | 0.9222 |

Recommendation: 100 trees. This recommendation is pilot-dependent and remains
subject to external review; it is not treated as optimal. Important correction:
the original report used ordinal encoding and recommended 100. The
preprocessing-aligned recheck used `fold_safe.fit_transform_fold` and
recommended 50. The configuration remains at the user-confirmed 100; the
pilot-selection discrepancy blocks full-experiment readiness until resolved.

The production-preprocessing-aligned recheck produced:

| Trees | Mean F1 |
|---:|---:|
| 50 | 0.9491 |
| 100 | 0.9355 |
| 150 | 0.9342 |

It recommends 50 by the configured selection rule. The config still specifies
100 by explicit user confirmation; this is recorded as a blocker, not hidden.

## Runtime

- RF pilot: approximately 2.44 seconds wall time for all candidates.
- One full compact diagnostic outer fold: 33.96 seconds internal fold time
  (41.15 seconds process wall including setup, output, and validation).
- Diagnostic optimizer work: 96 requests, 96 unique candidates, 192 RF fitness
  model fits across 48 run instances. Measured optimizer-run elapsed time was
  25.27 seconds; RF fitting within optimizer runs accounted for 24.02 seconds.
  Diagnostic budget was 2/run.
- Production workload: 4,800 optimizer requests/fold, 24,000 total; at most
  48,000 fitness RF fits (two fitness folds per unique candidate).
- SHAP diagnostic: 8 explanations × 121 held-out rows in 1.32 seconds. Full
  workload is 40 fold/method explanations over 520 held-out rows per method
  (4,160 observation explanations total).
- Measured stage-scaled estimate: about **1 h 46 min** total. It scales measured
  25.27-second optimizer time by 50 per fold, adds the 8.69-second measured
  non-optimizer fold time, and includes the 7.19-second observed process/fold
  difference once.
- Conservative estimate: about **2 h 21 min**, scaling the whole 33.96-second
  fold by 50 for all five folds. This deliberately scales fixed work too.
- Both are extrapolations from one 2-request/run diagnostic, not a measured
  100-request production benchmark; reserve additional time for system variance.

## Remaining blockers

- The production-preprocessing RF recheck recommends 50, while the
  user-confirmed fixed tree count is 100. Do not silently change this decision.
- Full compact main execution has not been run or authorized.
- Runtime estimate is based on one representative fold with a 2-request cap,
  not a production-budget benchmark.

## Status

`PILOT_READY`: no for final tree-count justification until the preprocessing
discrepancy is resolved.
`IMPLEMENTATION_READY`: yes for the isolated compact runner, diagnostic path,
strict validator, and checksummed manifest.
`FULL_EXPERIMENT_READY`: no.

No full main experiment was started.
