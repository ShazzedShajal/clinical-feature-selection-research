# Phase 4 Implementation Report

## Git and working-tree state

- Revision: `2d0fc79469c3d72a826b437543a69dcae27f21b0`
- Branch: `main`
- Initial status included modified existing implementation/test files and untracked reports/pilot artifacts. The final status also contains the Phase 4 implementation and benchmark additions.
- Existing production manifests and existing pilot artifacts were not overwritten or deleted.

## Files changed

Implementation:

- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`

Tests:

- `tests/test_optimizers.py`

Benchmark:

- `experiments/run_phase4_rf_benchmark.py`
- `experiments/pilot_runs/phase4_rf_parallelism_20261225_161333/benchmark.json`

Reports:

- `PHASE_4_OPTIMIZATION_FEASIBILITY_REPORT.md`
- `PHASE_4_IMPLEMENTATION_REPORT.md`

No production manifest or expected-unit manifest was changed.

## Optimization design

### Exact fitted-model reuse

Added `exact_fit_cache=False` and `n_jobs=1` parameters to `FoldSpecificCVEvaluator`. When disabled, behavior is unchanged.

When enabled:

1. The existing candidate cache is evaluated first.
2. For a candidate-cache miss, each fitness fold repairs its effective mask.
3. The physical model key is checked against an evaluator-local immutable fit cache.
4. On a miss, one exact RF is fit and stored.
5. On a hit, the exact fitted estimator is reused and its validation prediction is recomputed.

The existing candidate cache still determines logical unique evaluations and cache hits. Physical reuse is recorded separately.

The `_key()` candidate cache key now also includes partition fingerprint, `n_jobs`, and scikit-learn implementation identity.

### RF parallelism

The RF constructor now accepts an explicit `n_jobs` parameter, defaulting to `1`. This is used by the benchmark and retains production default behavior.

No parallelism default or protocol configuration was changed.

## Tests and results

### Focused tests

Command:

```text
python -m pytest -q tests/test_optimizers.py tests/test_production_pilot_isolation.py tests/test_no_leakage.py
```

Result: **47 passed**, 3 existing NumPy/scikit-learn warning outputs.

Covered:

- cache candidate and budget accounting;
- exact fit reuse;
- prediction fitness equivalence;
- different masks;
- different seeds;
- different partitions;
- different tree counts;
- different `n_jobs`;
- disabled-by-default behavior;
- OuterTestVault and leakage isolation.

### Full suite

Command:

```text
python -m pytest -q
```

Result: **79 passed**, 3 existing warnings.

### Synthetic RF benchmark

Artifact:

`experiments/pilot_runs/phase4_rf_parallelism_20261225_161333/benchmark.json`

| n_jobs | wall | MCC | RSS change | prediction equality |
|---:|---:|---:|---:|---|
| 1 | 2.070670799992513 s | 0.5103545438827408 | +3.691406 MB | exact vs n_jobs=2 |
| 2 | 1.997085499999229 s | 0.5103545438827408 | +0.726562 MB | exact vs n_jobs=1 |

Wall-speed gain for `n_jobs=2`: approximately 3.56%.

The benchmark used 600 synthetic rows, 20 selected features, 300 trees, fixed partition/split seed and fixed RF seed, and did not use nested parallelism.

## RF fit counts

The exact-fit regression test measured:

- baseline: 6 physical RF fits for two distinct canonical candidates (3 folds each);
- cache-enabled: 3 physical RF fits for the first candidate plus 3 fit-cache reuse hits for the second canonical candidate;
- logical candidate requests: unchanged.

The benchmark measured one physical RF fit for each `n_jobs` setting.

## Memory observations

Process RSS increased by approximately 3.69 MB for `n_jobs=1` and 0.73 MB for `n_jobs=2` in the bounded benchmark. These are single-process end-state deltas, not sustained production memory measurements.

## Determinism and safety

- Existing defaults remain `n_jobs=1`.
- Exact fit caching remains disabled.
- All protocol budgets and folds remain unchanged.
- Existing candidate accounting remains intact.
- OuterTestVault code was not changed.
- Existing timeout instrumentation remains compatible.
- No production pilot isolation behavior was changed.

## Failed or inconclusive tests

The first focused run found a test-fixture bug in a newly added model-key test: it passed the entire `(FoldMatrices, y_tr, y_va)` tuple instead of `FoldMatrices`. This was corrected, and the complete focused rerun passed.

The parallelism benchmark had exact equality but only a small synthetic wall-time advantage, so it is inconclusive for production enablement.

## Scientific risks

- Exact-fit reuse is dangerous if partition identity or RF configuration is incomplete.
- Reusing across outer folds or OuterTestVault rows would be invalid.
- Parallel RF scheduling must be repeated and independently verified before production enablement.
- Synthetic performance does not estimate production runtime.

## Final verdict

- Exact model reuse: **implemented but disabled; safe for isolated experimental use after key tests**.
- RF parallelism `n_jobs=2`: **not enabled; synthetic equality demonstrated but performance inconclusive**.
- Production implementation: **unchanged**.
- Phase 4 stop condition met: no production pilot, full experiment, or scientific protocol change was run.
