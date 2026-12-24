# Phase 3.7 Implementation Report

## Scope and outcome

Phase 3.7 performed an implementation and verification audit. The request scheduler was made explicit and deterministic, and repository-wide tests were run. The project remains not ready for research experiments.

## Files changed

- `src/feature_selection/optimizers.py`
- `tests/test_optimizers.py`
- `PHASE_3_7_IMPLEMENTATION_REPORT.md`
- `PHASE_3_7_FINAL_VERIFICATION_REPORT.md`
- `PROJECT_STATUS.md`
- `progress.md`
- `test_report.md`
- `CHANGELOG.md`

## Functions/classes changed

- Added `request_batches(evaluator, pop)` in `src/feature_selection/optimizers.py`.
- Updated BPSO, BGWO, and BGA execution loops to consume deterministic initial/follow-up/partial batches.
- BGA elite carry-forward requests are now accounted for in the same scheduler budget.

## Technical implementation

The scheduler contract is:

1. Validate positive population and candidate budget.
2. Request `min(pop, budget)` candidates initially.
3. Request subsequent batches of `pop`, with a deterministic final partial batch.
4. Stop exactly at the configured request budget.

For budget 300 and population 20 this yields `[20] + [20] * 14`. For budget 25 and population 20 this yields `[20, 5]`.

## Tests added

- Deterministic full/partial batch schedules.
- Zero and negative candidate budgets.
- Invalid population.

## Tests executed

- Optimizer-focused suite: `22 passed`.
- Full suite: `49 passed, 0 failed, 3 warnings` in 315.17 seconds.

The warnings are RuntimeWarnings from small synthetic fold/statistical-analysis fixtures in `test_protocol_serialization_to_analysis`; they are not reclassified as passes.

## Audit findings

- Existing protocol and legacy code contains substantial nested-CV infrastructure, but task-level evidence for several 3.7 requirements is incomplete.
- Split helper fingerprints exist, but exact runner-produced manifests and partition-role/hash coverage are not complete.
- Outer-test corruption tests exist, but an explicit testable outer-test access-order guard is not fully established.
- Primary/sensitivity and failure handling are partially implemented.
- No official `processed.cleveland.data` or official archive was found locally; the workspace has an alternate Cleveland CSV and official-schema-shaped fixtures.
- Fitness RF 50 trees, inner-validation RF 300 trees, and final RF 300 trees require a methodological decision.

## Remaining blockers

- Complete split manifests and exact runner-partition identity.
- Add explicit access-order guards for outer-test data.
- Complete reporting for all methods/datasets and failed/incomplete units.
- Obtain official Cleveland source and make real-data source failure behavior clear.
- Resolve RF 50/300-tree mismatch with explicit user approval.

No full real-data nested-CV, optimizer benchmark, sensitivity experiment, or SHAP experiment was run.
