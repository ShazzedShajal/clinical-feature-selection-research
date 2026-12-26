# Runtime Instrumentation Implementation Report

## Scope

Phase 1 adds read-only runtime evidence collection only. It does not add caching,
parallelism, candidate-budget changes, RF-tree changes, or protocol changes.

No production experiment was launched and no existing pilot artifact was
modified.

## Implementation summary

The implementation now records:

- monotonic and wall-clock start/end information for protocol stages;
- per-inner-fold, preprocessing, MI eligibility, optimizer-run, inner-validation,
  outer-training rerun, final-model, and outer-test intervals;
- individual candidate fitness evaluation intervals;
- individual RF-fit intervals;
- aggregate candidate requests, unique evaluations, cache hits, actual RF fit
  count, RF fit time, mean RF fit time, candidate evaluation time, and optimizer
  elapsed time;
- worker PID, Python executable path and executable hash, production config hash,
  dataset hash, and seed information.

Progress remains stage-based. The fitness implementation no longer emits a log
record for every RF fit or candidate. Individual timing values are aggregated
into the existing optimizer result records and are not emitted as separate
progress lines.

## Changed files

### `src/feature_selection/fitness.py`

Added timing collection to both fitness evaluators:

- candidate start/end wall timestamps;
- candidate monotonic-derived elapsed time;
- individual RF fit wall start/end timestamps;
- RF and candidate elapsed arrays;
- no change to cache keys, cache behavior, budget checks, or
  `n_classifier_fits` semantics.

### `src/feature_selection/optimizers.py`

Added to optimizer results:

- `total_rf_fit_time_s`
- `mean_rf_fit_time_s`
- `total_candidate_eval_time_s`
- `mean_candidate_eval_time_s`
- candidate fitness intervals
- RF fit intervals

These fields are derived only; optimizer decisions and seed sequences are
unchanged.

### `src/evaluation/nested_cv.py`

Added `_RuntimeTimeline`, recording monotonic nanosecond intervals for:

- outer-fold setup;
- inner-fold execution;
- inner-fold preprocessing;
- MI eligibility;
- each inner-fold optimizer run;
- inner validation;
- training-side feature selection;
- outer-training preprocessing;
- outer-training MI eligibility;
- selected-optimizer outer reruns;
- every wrapper/hybrid outer-training optimizer run;
- final model fitting;
- outer-test protected evaluation;
- individual inner-validation RF fits;
- individual final-model RF fits.

The returned protocol result now includes `runtime_instrumentation` with:

- worker PID;
- executable path and executable hash;
- production config hash;
- dataset hash;
- global and derived-seed descriptions;
- timeline snapshot.

The existing result fields, accounting, and OuterTestVault flow remain intact.

### `experiments/run_experiments.py`

Added pilot identity evidence:

- `_sha256_file()` for dataset, executable, and production config hashing;
- `dataset_hash` in pilot config/report;
- `production_config_hash` in pilot config/report;
- executable path/hash in pilot config/report;
- seed information in pilot config/report;
- worker PID in successful protocol results and timeout reports;
- `_PilotTimeout.worker_pid`.

The protocol worker timeout is still enforced by wall-clock elapsed time with
50 ms queue polling and Windows-aware process-tree termination.

### `tests/test_optimizers.py`

Added tests for:

- candidate and RF timing interval accuracy;
- `n_requests == n_unique + n_cache_hits`;
- actual fit count;
- non-negative aggregate fit/candidate elapsed times.

### `tests/test_production_pilot_isolation.py`

Added:

- monotonic timeline accuracy test;
- identity/hash assertions for timeout artifacts;
- a real sleeping spawned worker short-timeout test;
- timeout tolerance and wall-clock termination assertions.

## Preserved protocol settings

The instrumentation changes preserve:

- all 8 methods;
- 300 candidate requests;
- population 20;
- 3 optimizer runs;
- 3 fitness folds;
- 3 inner folds;
- fitness/inner-validation/final RF trees of 300;
- alpha 0.95;
- outer CV 5 x 2;
- deterministic seed derivation;
- OuterTestVault authorization/materialization behavior;
- existing candidate accounting semantics.

No caching, RF parallelism, process parallelism, budget, or tree-count
optimization was implemented.

## Tests

### Targeted

```text
python -m pytest -q tests/test_optimizers.py tests/test_production_pilot_isolation.py
32 passed in 24.84s
```

### Full suite

```text
python -m pytest -q
72 passed, 3 warnings in 224.36s
```

The warnings are the existing NumPy degrees-of-freedom/runtime warnings in
`test_no_leakage.py` and `src/evaluation/stats.py`.

Python compilation also succeeded for `src` and
`experiments/run_experiments.py`.

## Timeout verification

The real short-worker test passed with:

- a 30-second sleeping worker;
- 0.002-minute timeout;
- `_PilotTimeout` raised;
- worker elapsed between 80 ms and 1.5 seconds;
- wall elapsed under 5 seconds.

The timeout report now includes worker PID and identity hashes. Existing timeout
tests continue to verify `complete=false` and isolated production output.

## Remaining risks

1. Individual fit/candidate interval arrays can increase result JSON size for
   large no-cache runs. They are stored in the final result and never emitted as
   separate progress records, but a bounded or streaming storage format may be
   preferable for future production evidence.
2. Wall timestamps are time.time_ns values; elapsed stage time is based on
   perf_counter_ns, so timestamp ordering and elapsed duration cannot be
   confused.
3. Executable hashing may be expensive on some platforms. It is performed once
   in the parent and once in the worker for its copy of the executable.
4. Dataset hashing in this implementation covers the Diabetes raw CSV.
   Multi-dataset support may require an explicit dataset manifest hash rather
   than one dataset-specific file.
5. The instrumented protocol can add a small amount of in-memory timing storage
   and final JSON serialization cost. It does not add candidate/RF progress
   writes.
6. No CPU utilization, process wait, or per-thread measurement is present yet.
   The timeline identifies elapsed wall time but not CPU saturation.
7. Windows process-tree exit should still be tested with a real descendant
   process. The existing test verifies the real protocol worker's timeout and
   process termination, while the fallback/descendant behavior remains a release
   smoke-test item.
