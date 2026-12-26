# Phase 5 - Production Readiness Report

## Scope

Final pre-production readiness audit for one isolated first pilot unit.
Revision: `2d0fc79469c3d72a826b437543a69dcae27f21b0`.

No production pilot or full experiment was launched. No production configuration,
dataset, expected-unit manifest, experiment manifest, or existing pilot artifact
was modified.

## Git and working-tree status

- Branch: `main`, tracking `origin/main`
- Revision: `2d0fc79469c3d72a826b437543a69dcae27f21b0`
- Working tree contains pre-existing modified implementation/test files and
  untracked reports/pilot artifacts.
- Protocol diff: unchanged
- Expected-unit manifest diff: unchanged
- Existing pilot output directories were preserved

## Commands executed

```powershell
git --no-pager status --short --branch
git --no-pager rev-parse HEAD
python .\experiments\run_experiments.py --validate-config
Get-FileHash data\raw\Diabetes\diabetes_data_upload.csv -Algorithm SHA256
python -m pytest -q
python -m compileall -q src experiments/run_experiments.py
```

No pilot command or full experiment command was executed during Phase 5.

## Configuration and invariant audit

`configs/protocol_config.yaml` validates as implementation locked:

- Population: 20
- Candidate requests: 300
- Optimizer runs: 3
- Fitness folds: 3
- Inner folds: 3
- Fitness RF trees: 300
- Inner-validation RF trees: 300
- Final RF trees: 300
- Primary alpha: 0.95
- Sensitivity alpha: 0.90 and 0.98
- Outer folds: 5
- Outer repeats: 2
- 8 methods are represented by ALL, MI, BPSO, BGWO, BGA, MI+BPSO,
  MI+BGWO, and MI+BGA

Pilot mode requires:

- `--exp primary`
- `--pipeline protocol`
- `--n-jobs 1`
- Dataset `early_diabetes_uci_529`
- approved repeat and fold
- explicit isolated `--output`
- positive `--max-minutes`

Real-data budget/run overrides and synthetic mode are rejected.

## Dataset and manifest audit

- Diabetes dataset: 520 rows, 17 columns, no null values
- Diabetes dataset bytes: 34,682
- SHA-256:
  `7889D9D0BEB7DD1CCC58DA99F72763F16AFB259B5DBBAA086F8195366FF66137`
- The pilot report records this same dataset hash
- Protocol config hash in the instrumented timeout:
  `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`
- Expected-unit manifest remains unchanged and contains 40 listed units
- `experiments/experiment_manifest.csv` was not modified by Phase 5
- Cleveland raw data is not altered

## Isolation, timeout, and atomicity

- Pilot output must be isolated and empty
- Production result and manifest locations are rejected
- Existing target unit files are refused rather than overwritten
- Timeout is enforced by worker/process-tree termination
- RSS, progress, and runtime diagnostics are sampled and persisted
- `runtime_diagnostics.json` uses atomic temp-file plus `os.replace`
- Success unit JSON is written atomically only after complete protocol return
- Timeout/failure unit JSON and pilot report remain `complete=false`
- Worker PID and executable hash are recorded
- Process-tree termination was covered by real-process tests

## OuterTestVault

`OuterTestVault` remains an authorization-and-materialization guard:

- Not authorized until training-side finalization
- Materialization exactly once
- Repeat materialization denied
- Unauthorized materialization denied

The previous instrumented timeout occurred before outer-test authorization or
materialization.

## Available disk and memory

- C: free approximately 82 GB
- E: free approximately 195 GB
- F: free approximately 254 GB
- Total RAM: approximately 8045 MB
- Available physical memory during audit: approximately 406 MB
- Previous instrumented pilot peak RSS: 326.121 MB
- Available memory is low but peak RSS remained well below the installed 8 GB
  during the incomplete unit

Disk capacity is sufficient; currently low free physical memory and Windows
scheduling/paging risk remain blockers for a long uninterrupted unit.

## Existing runtime evidence

- Short 0.125-second CLI timeout passed but is not a workload result
- 240-minute instrumented pilot timed out
- Worker elapsed: 14400.0187 seconds
- Pilot elapsed: 14405.6388 seconds
- First inner fold preprocessing plus fitness CV: 4009.148 seconds
- First inner fold inner validation: 6.939 seconds
- Inner folds 2 and 3 and training-side reruns did not complete
- OuterTestVault outer-test evaluation did not complete
- No aggregate candidate/RF counters were preserved by the incomplete timeout
  artifact

## Runtime feasibility

The observed inner fold 1 stage is enough to conclude that one unit can take
longer than 240 minutes on the current machine. Three inner-fold stages alone
scale conservatively to roughly 200-240 minutes if linear, but that is not a
complete estimate because outer reruns, cache behavior, and exact RF counts are
unknown. A realistic complete unit may require several hours.

The hardware has 2 physical / 4 logical cores and approximately 8 GB RAM. It
is adequate for bounded synthetic validation and isolated unit-level processing,
but not established as adequate for an uninterrupted full experiment.

## Partial-output and rerun risks

- Atomicity protects individual files, but a timeout result must not be
  promoted or interpreted as complete
- Existing valid unit files are not overwritten
- Reruns require an independently named or empty isolated output location
- Unit-level reruns may duplicate compute but preserve isolation
- A crash between snapshot and final result can leave stale progress, so
  completeness must be derived from `complete=true` final unit records
- The 40-unit manifest requires independent unit scheduling and resumability

## Tests passed/failed

Passed:

- 47 focused optimization/isolation tests
- 79 full-suite tests
- Protocol validation
- Python compilation
- Three repeated cache campaigns
- Five paired RF benchmark repetitions

Failed:

- No test failed

Warnings:

- 3 existing NumPy/scikit-learn warnings remain in leakage/statistics tests

## Scientific and reproducibility risks

- The previous timeout is timeout evidence, not a successful reproduction
- A no-cache first unit may be excessively slow
- Physical-memory pressure could cause paging and timing instability
- Parallel RF scheduling remains unapproved for the production pilot
- Exact-fit cache remains unapproved for the production pilot
- A partial unit must never replace or satisfy an expected completed unit

## Known blockers

1. No complete real-data production unit exists.
2. One instrumented 240-minute pilot already timed out before completion.
3. Runtime is highly uncertain; inner-fold 1 alone consumed 4009.148 seconds.
4. Candidate/RF aggregate counters are unavailable for the timed unit.
5. Available physical memory was approximately 406 MB during the Phase 5 audit.
6. No production-scale optimization benefit has been established.

## Final GO / NO-GO verdict

**NO-GO for the first production pilot.**

The pilot isolation and timeout controls are implemented and tested, but the
previous authorized pilot did not complete and the current hardware has not
demonstrated a reasonable unit completion bound.

Optimizations remain disabled:

- `exact_fit_cache=False`
- `n_jobs=1`

Required blockers before an operator authorizes a first pilot:

- A completed bounded real-data unit or other direct unit-duration evidence
- Resolution of the 240-minute timeout behavior
- Confirmed memory and process stability under repeated workload
- Acceptance of independently resumable unit scheduling

## Exact next command if an operator approves the pilot

Do not launch this command now. If explicitly approved, use a new empty output
directory and a positive timeout appropriate to the approved operator policy:

```powershell
python .\experiments\run_experiments.py --production-pilot --exp primary --pipeline protocol --dataset early_diabetes_uci_529 --repeat 0 --fold 0 --n-jobs 1 --max-minutes 240 --output "C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research\experiments\pilot_runs\phase5_authorized_pilot_r0_f0"
```

The output directory must not exist or must be empty. The command must be run
only after the NO-GO blockers are resolved and with explicit external
authorization. It must not enable `exact_fit_cache` or change `n_jobs=1`.
