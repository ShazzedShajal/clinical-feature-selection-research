# Copilot Final Handover

## What changed

- Added a standalone compact config, runner, strict validator, and checksummed
  run manifest. The compact path does not load the legacy experiment config.
- Added a genuine one-fold real-Diabetes diagnostic with a two-request cap.
- Added fold-safe preprocessing to the RF pilot and preserved both its prior
  output and the aligned recheck.
- Added regression tests for protocol identity, group splitting, request budget,
  configuration mismatch, and incomplete results.
- Changed protocol SHAP to held-out outer-fold observations and recorded
  sample count/provenance.
- Added checksummed mean-absolute-SHAP plots.
- Removed an extra selected-optimizer search that did not feed reported
  selections or method comparisons.
- Recorded exact-fitted-model cache decision as disabled.
- Preserved all historical results, locks, logs, and legacy configuration.

## Pilot evidence

Prior ordinal-encoded pilot:

- 50 trees: mean F1 0.9337
- 100 trees: mean F1 0.9429
- 150 trees: mean F1 0.9222

Production-preprocessing aligned recheck:

- 50 trees: mean F1 0.9491
- 100 trees: mean F1 0.9355
- 150 trees: mean F1 0.9342

The configured 100 trees remains the explicit user-confirmed value, but the
discrepancy makes `PILOT_READY = NO` for a production tree-count justification.
No optimality claim is made.

## Dry-run evidence

Latest verified diagnostic:
`experiments/diabetes_compact_v1_runs/20261227T203523_446564Z_4ae12e08`

- One outer fold only, diagnostic budget 2/run.
- 36 inner and 12 outer optimizer runs with distinct seeds.
- 8 final methods, 8 held-out SHAP artifacts and a summary plot.
- Strict validator accepted the result; an independently rerun validation
  accepted it, while checksummed incomplete-result and incompatible-config
  mutations were rejected.
- Manifest and dataset/config/split/source/result/plot checksums verified.
- Lock cleanup completed; no legacy result directory was touched.
- Full suite: 226 passed, 3 synthetic-statistics warnings; focused tests: 41
  passed; compileall passed.
- Measured fold: 33.96 seconds internal, 41.15 seconds process wall. Stage-scaled
  full-run estimate is about 1 h 46 min; conservative estimate about 2 h 21 min.

These are diagnostic outputs, not research results.

## What remains

- Resolve the preprocessing/pilot tree-count discrepancy before claiming full
  experiment readiness.
- Treat the 1 h 46 min stage-scaled estimate (2 h 21 min conservative) as
  provisional; it extrapolates one fold with a 2-request cap.
- Obtain explicit authorization before full main execution.

## Next command

```powershell
Get-Content .\experiments\pilot_runs\diabetes_compact_rf_pilot_20261227_200029\PILOT_REPORT.md; Get-Content .\experiments\pilot_runs\diabetes_compact_rf_pilot_20261227_201915\PILOT_REPORT.md
```

Do not run the five-fold main experiment until the pilot discrepancy has been
reviewed and the user explicitly authorizes execution.
