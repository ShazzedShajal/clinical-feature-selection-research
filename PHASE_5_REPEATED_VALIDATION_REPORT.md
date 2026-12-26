# Phase 5 - Repeated Validation Report

## Scope

This report records the bounded final pre-production validation performed at
revision `2d0fc79469c3d72a826b437543a69dcae27f21b0`. It does not report or
authorize a production experiment. No production pilot, Cleveland unit, full
experiment, protocol configuration, dataset, manifest, or expected-unit
manifest was changed.

## Git and working-tree status

- Branch: `main`, tracking `origin/main`
- Revision: `2d0fc79469c3d72a826b437543a69dcae27f21b0`
- Subject: `Implement isolated production pilot with timeout controls`
- Initial and final status included modified implementation/test files and
  untracked report/pilot artifacts listed under existing pilot evidence.
- `git diff --quiet -- configs/protocol_config.yaml`: exit 0, unchanged
- `git diff --quiet -- experiments/expected_unit_manifest.csv`: exit 0, unchanged

## Evidence reviewed

- `PHASE_2_RUNTIME_VALIDATION_REPORT.md`
- `PHASE_3_RUNTIME_BOTTLENECK_REPORT.md`
- `PHASE_3_IMPLEMENTATION_REPORT.md`
- `PHASE_4_OPTIMIZATION_FEASIBILITY_REPORT.md`
- `PHASE_4_IMPLEMENTATION_REPORT.md`
- `experiments/pilot_runs/phase4_rf_parallelism_20261225_161333/benchmark.json`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `src/evaluation/nested_cv.py`
- `experiments/run_phase4_rf_benchmark.py`
- `tests/test_optimizers.py`
- `tests/test_production_pilot_isolation.py`
- `tests/test_no_leakage.py`

## Scientific invariants verified

The implementation and approved configuration retain:

- Eight feature-selection methods
- Population 20
- Candidate budget 300
- Optimizer runs 3
- Fitness folds 3
- Inner folds 3
- RF trees 300 / 300 / 300
- Primary alpha 0.95
- Sensitivity alpha 0.90 and 0.98
- Outer CV 5 folds x 2 repeats
- Deterministic seed derivation
- Fold-local preprocessing and MI eligibility
- OuterTestVault protection

No scientific value was reduced or changed.

## Commands executed

```powershell
git --no-pager status --short --branch
git --no-pager rev-parse HEAD
python -m compileall -q src experiments/run_experiments.py
python -m pytest -q tests/test_optimizers.py tests/test_production_pilot_isolation.py tests/test_no_leakage.py
python -m pytest -q
python .\experiments\run_experiments.py --validate-config
```

Repeated synthetic cache and RF commands were run inline through Python using
fixed seeds and 300-tree RF models. No benchmark created or modified a
production manifest or dataset.

## Test results

| Validation | Result |
|---|---|
| Focused optimization/isolation suite | 47 passed, 3 existing warnings |
| Full suite | 79 passed, 3 existing warnings |
| Python compilation | passed |
| Protocol validation command | validated |
| Cache campaign repetitions | 3/3 passed |
| RF paired repetitions | 5/5 paired exact-equivalence passes |

The 3 warnings are existing NumPy degrees-of-freedom warnings in
`test_no_leakage.py` / `src/evaluation/stats.py`.

## Repeated exact-fit cache campaign

Configuration:

- Fixed synthetic dataset seeds: `424242`, `424243`, `424244`
- Three fitness folds
- 12-fold-local synthetic dimensions
- Candidate budget: 4 for this reduced campaign
- RF: 10 trees in the small test, as allowed for bounded synthetic validation
- Alpha: 0.95
- Repeated canonical candidate, effective-mask repeat, and a different mask
- Cache disabled and enabled as paired baselines
- Isolation keys varied by mask, partition, seed, tree count, and `n_jobs`

Results:

| Seed | Baseline requests / unique / hits / physical fits | Cache enabled requests / unique / hits / physical fits / reuse |
|---:|---|---|
| 424242 | 4 / 3 / 1 / 9 / 0 | 4 / 3 / 1 / 6 / 3 |
| 424243 | 4 / 3 / 1 / 9 / 0 | 4 / 3 / 1 / 6 / 3 |
| 424244 | 4 / 3 / 1 / 9 / 0 | 4 / 3 / 1 / 6 / 3 |

All repetitions showed:

- Candidate request counts unchanged
- Unique evaluation counts unchanged
- Cache-hit counts unchanged
- Exact fitness-list equality
- Exact prediction equality on the repeated-mask path
- Accounting invariant `n_requests == n_unique + n_cache_hits`
- Cache isolation: different mask, partition, seed, tree count, and `n_jobs`
  keys each remained distinct

This campaign establishes repeated synthetic correctness for the present key
and counter implementation. It does not establish a wall-clock benefit from
the exact-fit cache. It also does not justify production enablement.

## Repeated RF parallelism benchmark

Configuration:

- Fixed synthetic data: 600 samples, 40 source features
- Fixed 20-feature mask
- Fixed split seed: `424242`
- Fixed RF seed: `424242`
- 300 trees
- `n_jobs=1` versus `n_jobs=2`
- No nested parallelism
- Execution order alternated: `1,2` and `2,1`
- Five paired repetitions

Environment:

- Python `3.12.6`
- scikit-learn `1.5.2`
- Platform `Windows-11-10.0.26300-SP0`
- Intel Core i3-8145U
- 2 physical cores / 4 logical processors
- Total RAM: approximately 8045 MB

Individual results:

| Repetition | Order | n_jobs=1 wall s | n_jobs=2 wall s | Exact predictions | Exact MCC |
|---:|---|---:|---:|---|---|
| 1 | 1,2 | 1.583152 | 1.279214 | yes | yes |
| 2 | 2,1 | 1.611864 | 1.211357 | yes | yes |
| 3 | 1,2 | 1.578435 | 1.118362 | yes | yes |
| 4 | 2,1 | 2.002365 | 1.422728 | yes | yes |
| 5 | 1,2 | 5.051384 | 2.875345 | yes | yes |

Median wall time:

- `n_jobs=1`: `1.611864` seconds
- `n_jobs=2`: `1.279214` seconds
- Median observed change: approximately `20.64%` faster for `n_jobs=2`

MCC was `0.5103545438827408` in every run. Predictions matched exactly for
every paired repetition.

Memory observations were single-process RSS deltas and were small:

- n_jobs=1 RSS deltas: `+3.730`, `-0.324`, `-0.020`, `-0.328`, `-0.020` MB
- n_jobs=2 RSS deltas: `+0.742`, `+0.051`, `+0.461`, `+0.129`, `+0.398` MB
- Process RSS was approximately 149-154 MB during this benchmark

The repetition 5 wall times were higher for both settings, but the n_jobs=2
median and four of five individual comparisons were faster. These data are
bounded synthetic evidence, not a production-dimension or production-runtime
guarantee.

## Runtime and memory observations

- Phase 2 short timeout: 0.125 seconds; intentionally too short for fitted
  protocol evidence
- Phase 2 instrumented 240-minute production-pilot timeout:
  14400.0187 worker seconds / 14405.6388 pilot wall seconds
- First inner fold stage: 4009.148 seconds
- First inner-fold inner validation: 6.939 seconds
- Pilot peak RSS: 326.121 MB
- Current available physical memory observed during audit: approximately
  406 MB, with 8045 MB total

## Runtime feasibility analysis

Known measured stage durations:

- Inner fold 1 combined preprocessing and fitness CV: 4009.148 seconds
- Inner fold 1 inner validation: 6.939 seconds
- Pilot remained incomplete after the 240-minute timeout

Confirmed bottleneck:

- Serial 300-tree RF fitting across the inner fitness-CV workload

Unknown runtime components:

- Inner folds 2 and 3 actual durations
- Exact RF-fit count and share in the timed unit
- Outer-training selected-optimizer reruns
- All-method outer reruns
- Finalization and outer-test evaluation
- Candidate-generation overhead at production dimensions
- Cleveland-runtime behavior

The first inner fold alone consumed about 66.8 minutes. A conservative
arithmetic scaling to all three inner folds is approximately 200-240 minutes
before inner validation, outer reruns, and finalization. The actual unit may
exceed that range substantially because no cache-hit counter was available and
outer reruns are additional. A defensible full-unit estimate is therefore
uncertain and should remain wider than the observed inner-fold evidence.
Without new complete measured units, a precise total is not supportable.

The 40-unit expected primary/sensitivity manifest indicates that a full
experiment cannot be considered an interruption-free one-shot workload on this
machine. Independently resumable units are required so completed units survive
timeouts or crashes and reruns do not overwrite them.

## Scientific and reproducibility risks

- Exact-fit reuse could become unsafe if partition, matrix, label, effective
  mask, seed, tree count, sklearn version, or RF configuration is omitted.
- Cache reuse must remain evaluator-local and must never use OuterTestVault.
- n_jobs changes should remain evidence-bounded: repeated synthetic equality
  is not proof of production-scale benefit or predictability.
- The previous instrumented timeout did not produce candidate/RF aggregate
  counters, so runtime attribution remains incomplete.
- Thermal, memory-pressure, Windows scheduling, and process cleanup can affect
  rerun duration.
- Partial output reruns create risk of interpretation or accidental replacement
  if unit completeness is not independently enforced.

## Known limitations

- The cache campaign used 10-tree synthetic RF fits, not 300-tree production
  RF fits.
- It did not measure exact-fit-cache wall-time benefit.
- The RF benchmark used 600x40 synthetic data, not clinical datasets.
- RSS observations are process RSS deltas, not system-wide or sustained memory
  measurements.
- No completed real-data production unit exists.
- The previous timeout occurred before OuterTestVault materialization.

## Optimization policy verdict

- `exact_fit_cache=False`: keep disabled.
- `n_jobs=1`: keep as the production default.
- Exact-fit cache: repeated correctness evidence passes, but no meaningful
  physical wall-time benefit was measured; do not enable.
- n_jobs=2: repeated synthetic predictions and MCC are exact, with a median
  20.64% synthetic wall-time advantage, but production-scale evidence is
  insufficient and it remains disabled.

## Final GO / NO-GO verdict

**NO-GO for enabling either optimization in the first production pilot.**
Synthetic cache correctness and repeated parallelism equality pass, but the
evidence is bounded and does not establish a safe production runtime benefit.
The approved pilot remains unchanged with both optimizations disabled.
