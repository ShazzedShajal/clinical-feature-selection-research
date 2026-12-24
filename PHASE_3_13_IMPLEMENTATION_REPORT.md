# Phase 3.13 Implementation Report

## Scope

A minimal controlled real-data smoke test executed one outer diagnostic split
for Diabetes and one for Cleveland through `run_outer_fold_protocol()`. This
is not a research experiment or 5x2 run.

## Diagnostic deviations

- Inner splits: 2 instead of 3.
- Fitness splits: 2 instead of 3.
- Optimizer runs: 1 instead of 3.
- Candidate requests: 6 instead of 300.
- Population: 4 instead of 20.
- One outer split per dataset instead of 5x2.
- RF fitness/inner/final: retained at 300.

## Implementation changes

- `OuterTestVault` exposes authorization/materialization status.
- Protocol output includes finalization and outer-test access status.
- Protocol output includes inner/outer MI eligibility and outer MI mask evidence.
- Added a real-data diagnostic smoke runner:
  `experiments/phase313_smoke.py`.
- Machine-readable evidence:
  `experiments/phase313_smoke_evidence.json`.

No full real-data nested-CV, optimizer benchmark, sensitivity, or SHAP run was
performed.
