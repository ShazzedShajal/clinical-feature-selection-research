# Phase 3 Implementation Report

## Scope

Phase 3 adds fine-grained runtime fields and timeout-preserved diagnostic
counters. It does not add caching behavior, RF parallelism, process parallelism,
candidate reductions, tree reductions, or protocol changes.

No production pilot or full experiment was launched.

## Instrumentation implementation

### Per-candidate and per-fit timing

`src/feature_selection/fitness.py` now records:

- Per-cache-lookup elapsed time.
- Per-candidate fitness elapsed time.
- Per-RF-fit elapsed time.
- Per-fitness-aggregation elapsed time.
- Per-candidate and per-RF monotonic wall intervals.

The fold-specific cache key now includes canonical mask, partition identity,
per-fold eligibility and repair, alpha, classifier seed, tree count, and
`RandomForestClassifier:n_jobs=1`.

`src/feature_selection/optimizers.py` exports cache lookup and fitness
aggregation totals and means in optimizer result records.

### Stage timing

`src/evaluation/nested_cv.py` already separates:

- Inner preprocessing.
- MI eligibility.
- Inner and outer optimizer runs.
- Inner validation.
- Outer-training preprocessing and MI.
- Selected-optimizer and all-method outer reruns.
- Final model fitting.
- Protected outer-test evaluation.

The implementation also now attaches optimizer elapsed wall time to each
optimizer timeline event.

### Atomic durable counters

`src/evaluation/nested_cv.py` adds `_DurableDiagnostics`. It atomically snapshots
every 25 diagnostic events or at stage boundaries using an fsync'd temporary
file plus `os.replace`.

Preserved timeout fields:

- Candidate requests.
- Unique evaluations.
- Cache hits.
- Actual RF fits.
- Cumulative RF fitting time.
- Cumulative cache lookup time.
- Cumulative fitness aggregation time.
- Cumulative optimizer-run elapsed time.
- Last completed stage.

The snapshot path is `runtime_diagnostics.json` in the isolated pilot output.

`experiments/run_experiments.py` passes the snapshot path into the worker and
includes the snapshot, snapshot path, and timeout identity in timeout reports.
Timeout handling does not fabricate missing counters.

## Cache key validation

Tests verify that the key changes across:

- Partition identity.
- Classifier random seed.
- Tree count.
- Alpha.
- Eligibility masks.

The protocol cache remains instance-local. It does not cross inner folds,
outer folds, optimizer runs, seeds, partitions, MI masks, or repair rankings.

## Changed files

- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `src/evaluation/nested_cv.py`
- `experiments/run_experiments.py`
- `tests/test_optimizers.py`
- `tests/test_production_pilot_isolation.py`

No production manifest or existing pilot artifact was changed.

## Validation

Focused tests:

```text
36 passed
```

Python compilation:

```text
python -m compileall -q src experiments/run_experiments.py
```

passed.

## Synthetic diagnostic

A bounded synthetic BPSO run using a 10-tree RF, not a production or Cleveland
run, produced:

- Candidate requests: 300.
- Unique evaluations: 260.
- Cache hits: 40.
- Actual RF fits: 780.
- RF fitting time: 9.748 seconds.
- Candidate evaluation time: 11.307 seconds.
- Cache lookup time: 0.006 seconds.
- Fitness aggregation time: 0.007 seconds.

This verifies accounting and timing behavior. It is not a production runtime
estimate.

## Protocol invariants

No implementation change modifies:

- Method set.
- Population.
- Candidate budget.
- Optimizer runs.
- Fitness folds.
- Inner folds.
- Fitness/inner/final RF tree counts.
- Alpha values.
- Outer 5 x 2 split structure.
- OuterTestVault authorization.
- Deterministic seed derivation.

## Remaining implementation risks

1. Candidate-generation time is derived as optimizer elapsed minus candidate
   evaluation and cache lookup totals; it is an overhead estimate, not a
   separate instrumented candidate-construction interval.
2. Outer rerun evaluator instances now have diagnostic callbacks, but only
   stage and optimizer elapsed are completed at stage boundaries.
3. Durable counters remain a diagnostic snapshot, not a replacement for the
   final complete protocol result.
