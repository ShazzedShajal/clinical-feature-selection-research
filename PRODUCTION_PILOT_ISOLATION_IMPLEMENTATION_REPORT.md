# Production Pilot Isolation Implementation Report

## Result

**IMPLEMENTATION COMPLETE — PILOT NOT EXECUTED**

The isolated pilot interface is implemented and focused tests pass. No production
pilot, full experiment, or experiment unit was executed.

## Files changed

- [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py)
  - Added `--production-pilot`, `--dataset`, `--repeat`, `--fold`, and `--output`.
  - Added pilot-only validation, isolated output handling, live RSS monitoring,
    atomic pilot persistence, and failure/interruption status handling.
- [src/evaluation/nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py)
  - Replaced the protocol's fixed `fold_runtime_s: 0.0` value with a measured
    outer-fold protocol runtime.
- [tests/test_production_pilot_isolation.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_production_pilot_isolation.py)
  - Added isolated, mocked tests for exact-unit execution and file safety.

No production configuration or expected-unit manifest was changed.

## Implementation details

### Exact-unit selection

Pilot mode requires:

- `--production-pilot`
- `--exp primary`
- `--pipeline protocol`
- `--n-jobs 1`
- `--dataset early_diabetes_uci_529`
- `--repeat`
- `--fold`
- `--output`

It rejects synthetic mode, real-data parameter overrides, another dataset,
legacy pipeline mode, and unit-level parallelism. Repeat and fold must belong to
the approved primary outer-CV configuration.

The runner locates one matching split from `diabetes_outer_splits()` and rejects
any result where the split lookup does not return exactly one unit.

### Scientific settings

The pilot uses the unchanged production configuration and therefore preserves:

- Candidate requests: `300`
- Population: `20`
- Optimizer runs: `3`
- Fitness folds: `3`
- Fitness RF trees: `300`
- Inner-validation RF trees: `300`
- Final RF trees: `300`
- Primary alpha: `0.95`
- 5-fold x 2-repeat outer CV
- 3-fold inner CV

Synthetic and real-data budget/run overrides are rejected in pilot mode.

### Output isolation

All pilot artifacts are directed beneath the supplied output directory:

- `pilot_config.json`
- `PILOT_REPORT.json`
- `progress.jsonl`
- `rss_samples.jsonl`
- `logs/`
- `results_raw/primary/early_diabetes_uci_529/r<repeat>_f<fold>.json`

The output directory is rejected if it is inside or is the repository root,
`experiments/results_raw`, `experiments/results_raw_synthetic`,
`experiments/configs`, `experiments/logs`, or the production manifest paths.
The output directory must be empty. An existing target result is refused rather
than reused or overwritten.

Pilot mode does not open or append `experiments/experiment_manifest.csv` and
does not create or modify an experiment config snapshot in production locations.

### Runtime and memory

`run_outer_fold_protocol()` now records actual protocol elapsed time in
`fold_runtime_s`. The isolated runner also records wall runtime from pilot setup
through result persistence.

The RSS monitor samples the current process every 250 ms, appends live samples
to `rss_samples.jsonl`, tracks the peak, and records final RSS. The final pilot
report contains `runtime_s`, `fold_runtime_s`, and `peak_rss_mb`.

### Failure safety

The success record is written atomically only after the protocol returns
successfully and is assigned `complete: true`. Exceptions, `KeyboardInterrupt`,
preflight failures, and RSS-monitor setup failures write atomic result JSON with
`complete: false` and a failed/interrupted status.

Existing or missing result files are not interpreted as complete.

## Tests

Executed:

```text
python -m pytest -q tests/test_production_pilot_isolation.py tests/test_phase2_integration.py
```

Result:

```text
10 passed
```

Covered:

- Exactly one requested split and unit executes under mocked protocol execution.
- Pilot artifacts remain inside the supplied isolated directory.
- Production manifest and production result snapshots remain unchanged.
- Failed and interrupted mock units remain `complete: false`.
- Runtime and peak RSS fields and RSS/progress files are recorded.
- Production locations are rejected as pilot output directories.

No actual pilot protocol, model fit, or experiment unit was run.

## Evidence production files were not modified

- `git status --short` showed only the implementation files and requested reports;
  [configs/protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml)
  and [experiments/expected_unit_manifest.csv](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/expected_unit_manifest.csv)
  were not modified.
- No `experiments/experiment_manifest.csv` file was created or appended.
- No files under `experiments/results_raw/` were created or changed.
- The test suite snapshots production result files and manifest paths before and
  after mocked pilot execution.

## Exact isolated pilot command

Run this command only when the user/operator is ready to execute the one pilot.
It was not executed by this implementation.

```powershell
python .\experiments\run_experiments.py --production-pilot --exp primary --pipeline protocol --dataset early_diabetes_uci_529 --repeat 0 --fold 0 --n-jobs 1 --output "C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research\experiments\pilot_runs\production_pilot_r0_f0"
```

The output directory must not exist or must be empty.

## Remaining risks

- The pilot is still a full production-budget unit and may run for hours.
- The implementation does not interrupt the monolithic protocol mid-unit; a
  process-level timeout must be enforced externally if a hard wall-clock
  bound is mandatory.
- RSS is process working-set measurement, not a guaranteed allocator or peak
  physical-memory measurement.
- A crash or hard process termination leaves the latest incomplete artifact;
  it is not promoted to complete.
- Windows job/process behavior and thermal/paging effects remain hardware-dependent.
