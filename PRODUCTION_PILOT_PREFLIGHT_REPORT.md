# Production Pilot Preflight and Runtime Instrumentation Audit

**Verdict: FAIL**

The production configuration is approved, but the existing runner is not yet
safe for a one-unit, full-budget, isolated production pilot.

## 1. Approved production configuration

PASS:

- Candidate requests: `300` per optimizer run.
- Population: `20`.
- Optimizer runs: `3`.
- Fitness folds: `3`.
- Fitness RF trees: `300`.
- Inner-validation RF trees: `300`.
- Final RF trees: `300`.
- Outer CV: 5 folds x 2 repeats.
- Inner CV: `3` folds.
- Primary alpha: `0.95`.
- Sensitivity alphas: `0.90` and `0.98`.
- Optimizers: `bpso`, `bgwo`, `bga`.
- The runner validates the 300 budget and all 300-tree roles.

Source: [configs/protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml)
and [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py).

## 2. Independent outer-fold execution

PARTIAL PASS:

The protocol runner defines one unit as `(experiment, dataset, repeat, fold)`
and can execute a specific outer fold in `run_unit()`. However, its public CLI
has no repeat/fold selector. Using `--datasets
early_diabetes_uci_529` enumerates all Diabetes units in the selected experiment
(10 primary units: repeats 0 and 1, folds 0-4).

One independent unit cannot therefore be launched safely from the documented
CLI without also running the remaining Diabetes units.

## 3. Output isolation

FAIL:

- The runner writes production outputs to
  `experiments/results_raw/<experiment>/<dataset>/`.
- It creates/appends
  `experiments/experiment_manifest.csv`.
- It creates a production-config snapshot under
  `experiments/configs/`.
- It writes unit logs under `experiments/logs/`.
- These locations are distinct from `experiments/pilot_runs/`, but they are
  production result and manifest locations. Running the pilot here would
  mutate production output state and the runtime manifest.

No current production result JSON or `experiment_manifest.csv` was found in
the inspected workspace, but isolation from prior/production artifacts is not
implemented by an isolated pilot run mode.

## 4. Atomic persistence and complete status

PASS for result semantics:

- Successful result JSON is written to a `.tmp` file and atomically replaced.
- Failed and exceptional units write `status: "failed"` and
  `complete: false`.
- Existing result files are reused only when JSON parsing succeeds and
  `complete` is true.
- The reconciliation code recognizes `status: "failed"`, missing files,
  invalid JSON, and `complete: false` as incomplete/failed.

A stopped process has no opportunity to promote an unfinished unit to
`complete: true`; a process kill, interruption, or missing output leaves the
unit missing/incomplete. A failure JSON cannot be mistaken for a completed
unit.

See [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py)
and [src/reporting/analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py).

## 5. Runtime instrumentation and memory monitoring

FAIL for the production pilot requirements:

- `run_unit()` measures the outer unit wall time and writes it to the
  experiment manifest.
- The protocol records individual optimizer-run and fold-level timing fields,
  including `n_requests` and `n_classifier_fits`.
- The production protocol result currently sets `fold_runtime_s: 0.0`; it does
  not use an actual outer-unit timer.
- The production runner does not use `psutil` or a sampler for process RSS.
- There is no explicit peak-memory, sustained-memory, or page-fault record in
  the production runner.
- The runner does collect textual progress records in memory and writes a per-unit
  log only after the unit finishes. It does not provide live stage/checkpoint
  monitoring during the monolithic protocol.

The existing pilot diagnostic scripts do have RSS sampling and stage
checkpoints, but they use reduced-pilot configurations and must not be reused
with production overrides.

## 6. Manifest and methodology isolation

PASS for methodology files:

- The real runner does not change `protocol_config.yaml`.
- It does not change `expected_unit_manifest.csv`.
- It disallows synthetic `--budget` and `--runs` overrides for real data.
- It validates the production budget and RF roles before execution.

FAIL for pilot isolation:

- Running the pilot appends to `experiments/experiment_manifest.csv`.
- Reconciliation may then include pilot records in production result state.
- This can make the pilot appear to be a full production unit unless output
  paths and result identity are separated.

No source-code or manifest change was made during this audit.

## 7. `--n-jobs 1`

SUPPORTED SAFELY, WITH CAVEATS:

- `--n-jobs 1` is an accepted argparse option.
- It is passed to `joblib.Parallel(n_jobs=1)`, so it disables unit-level
  parallelism and avoids nested loky worker contention.
- RF classifiers use `n_jobs=1` in the production implementation.
- This setting is safe for methodology and memory, but it does not isolate one
  outer fold or prevent production manifest output.

## Remaining safety defects

1. No CLI repeat/fold selector.
2. No dedicated production-pilot output directory.
3. No pilot mode that excludes production manifest writes.
4. No live process-memory monitoring in the production runner.
5. No actual measured `fold_runtime_s` in the protocol result.
6. No bounded runtime pilot command that prevents all remaining Diabetes units
   from being enumerated.

## Exact launch status

**NO EXACT LAUNCH COMMAND IS APPROVED.**

The existing CLI can launch multiple Diabetes units but cannot launch only one
fold, and it would append to production result/manifest state. It must not be
used for the requested bounded pilot.

The exact command should be added only as a new, isolated pilot interface,
for example a dedicated script or narrowly scoped CLI flags that specify:

```text
--dataset early_diabetes_uci_529
--repeat 0
--fold 0
--alpha 0.95
--n-jobs 1
--output <isolated-production-pilot-directory>
--no-production-manifest-write
```

The implementation may be an audited runner extension, but no code change was
made because this audit found no implementation change authorized by the
user; it found that the current runner lacks the required isolation interface.
