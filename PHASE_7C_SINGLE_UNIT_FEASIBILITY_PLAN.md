# Phase 7C - Single-Unit Feasibility Preflight and Execution Plan

NO EXPERIMENT WAS EXECUTED.

## 1. Executive summary

Phase 7C is a read-only feasibility planning audit for one future authorized real-data pilot. It does not execute the runner or any experiment.

The recommended representative unit is:

- experiment: `primary`
- dataset: `early_diabetes_uci_529`
- repeat: `0`
- fold: `0`
- alpha: `0.95`

This is the exact manifest identity `primary / early_diabetes_uci_529 / r0 / f0 / alpha 0.95`, which maps to:

`experiments/results_raw/primary/early_diabetes_uci_529/r0_f0.json`

The historical real-data instrumented pilot for this exact identity reached inner fold 2 before a 240-minute timeout. It did not produce strict scientific completion. Therefore the repository is suitable for explicit single-unit feasibility authorization, but only as a bounded pilot and not as readiness for production units or the 40-unit experiment.

## 2. Exact definition of one experimental unit

The canonical manifest contains exactly 40 units. One unit is a five-field identity:

1. experiment
2. dataset
3. repeat
4. fold
5. alpha

For the representative unit:

```text
(primary, early_diabetes_uci_529, 0, 0, 0.95)
```

The unit executes one protected outer-test split for repeat 0 and fold 0, then training-side protocol work. The implementation also uses:

- 3 inner splits;
- 3 fitness splits;
- 3 optimizer runs;
- population 20;
- 300 candidate requests per applicable optimizer run;
- 300 fitness RF trees;
- 300 inner-validation RF trees;
- 300 final-model RF trees;
- exact-fit cache disabled;
- `n_jobs=1`.

Within this unit, the eight method identities are:

1. `ALL`
2. `MI`
3. `BPSO`
4. `BGWO`
5. `BGA`
6. `MI+BPSO`
7. `MI+BGWO`
8. `MI+BGA`

The optimizer stages cover `BPSO`, `BGWO`, `BGA`, `MI+BPSO`, `MI+BGWO`, and `MI+BGA`, with three run identities (`0`, `1`, `2`) for each.

Major stages are:

- outer split setup;
- inner CV partitioning;
- three inner folds;
- inner preprocessing and fitness-CV work;
- inner validation;
- training-side final feature selection;
- outer-training selected optimizer reruns;
- wrapper/hybrid reruns;
- final model fitting;
- delayed OuterTestVault authorization;
- exactly one outer-test materialization;
- strict result serialization.

The expected canonical result is the canonical `r0_f0.json` artifact listed above. Operational evidence should also include:

- isolated pilot report;
- pilot configuration;
- progress JSONL;
- RSS samples;
- log;
- result JSON;
- lifecycle state;
- lock state.

Strict completion requires all of the following:

- `complete=true`;
- canonical identity and canonical result path;
- no failed/timeout/interrupted status;
- no error field;
- approved dataset ID, size, and SHA-256;
- canonical effective configuration fingerprint;
- deterministic seed provenance;
- exact outer, three-inner-fold, nine-fitness, and three-outer-fitness split evidence;
- all eight metric methods and all seven required metric names;
- six optimizer method groups with exactly three runs each;
- exactly 300 requests per optimizer run;
- budget exhaustion evidence;
- derived seeds;
- approved population/budget/CV/RF/cache/thread configuration;
- OuterTestVault authorized, materialized exactly once.

## 3. Representative pilot unit

Recommendation: execute this exact unit only after explicit written authorization:

```text
--exp primary
--dataset early_diabetes_uci_529
--repeat 0
--fold 0
--alpha 0.95 (fixed by production-pilot mode)
```

Rationale:

- it is in the canonical manifest;
- it is the primary experiment, not a sensitivity experiment;
- it uses the first repeat and first fold;
- it uses the approved primary alpha;
- Diabetes has historical real-data execution evidence;
- the exact same identity and production-pilot restrictions were used by the instrumented timeout;
- it provides a direct first comparison between a previous incomplete run and a future complete run.

Cleveland and sensitivity units are not representative substitutes for this feasibility pilot.

## 4. Historical pilot assessment

The instrumented production pilot was:

- isolated in `experiments/pilot_runs/phase2_instrumented_production_pilot_20261225`;
- restricted to `primary / early_diabetes_uci_529 / repeat 0 / fold 0`;
- configured as a production-pilot BPSO/protocol run;
- terminated after the 240-minute protocol-worker deadline.

Measured and recorded work:

- inner CV partitioning completed;
- inner fold 1 preprocessing and fitness CV completed in 4009.148 seconds;
- inner fold 1 inner validation completed in 6.939 seconds;
- inner fold 2 preprocessing and fitness CV was running when timeout occurred;
- no complete outer-test evaluation occurred;
- no strict completed result exists;
- worker timeout elapsed 14,400.0187 seconds;
- pilot wall runtime was 14,405.6388 seconds;
- pilot peak RSS was 326.12109375 MB.

The pilot was not one isolated method: progress shows protocol outer-fold execution and all-method inner protocol work before timeout. It was intended to execute the complete unit and did not complete one method-only diagnostic job.

Legitimately reusable measurements:

- dataset identity and hash;
- executable and executable hash;
- production/config hash;
- timeout elapsed duration;
- 4009.148-second completion of inner fold 1 preprocessing and fitness CV;
- 6.939-second inner-fold-1 inner-validation stage;
- peak RSS and operational progress evidence;
- evidence that the machine completed that stage in less than or equal to 4009 seconds;
- evidence that 240 minutes was insufficient to complete the unit.

Cannot be inferred:

- full-unit elapsed duration;
- complete inner folds 2 and 3 durations;
- per-method full-unit runtime;
- final candidate/cache totals;
- cache behavior;
- optimizer bottlenecks;
- full disk usage;
- completion probability;
- a precise 6-34-hour estimate;
- scientific validity of the partial timeout.

The partial result, report, and progress/RSS artifacts remain forensic evidence only. They are not safely reusable scientific work.

## 5. Future pilot acceptance criteria

The future pilot is acceptable only if all criteria pass.

### Full completion

- runner status is `ok`;
- pilot/report status is complete;
- unit JSON contains `complete=true`;
- process returns normally;
- no unsafe-cleanup or timeout state remains.

### Strict result validation

The post-run validator must return `valid=true`, with no reasons. The canonical result path must be:

`experiments/results_raw/primary/early_diabetes_uci_529/r0_f0.json`

### Methods and optimizer accounting

- all eight approved methods occur exactly in the approved method set;
- all seven required metrics occur;
- `BPSO`, `BGWO`, `BGA`, `MI+BPSO`, `MI+BGWO`, and `MI+BGA` each have run IDs `0`, `1`, `2`;
- every optimizer run records 300 requests and budget exhaustion evidence;
- derived run seeds match strict validator reconstruction.

### Provenance

- dataset size and SHA-256 match approved Diabetes identity;
- configuration fingerprint matches the effective approved protocol;
- seed base and derived seeds match;
- split manifests contain exactly one outer row, three inner rows, nine fitness rows, and three outer-fitness rows;
- train/validation indices match partition fingerprint evidence.

### OuterTestVault

- `authorized=true`;
- `materialized=true`;
- `materialization_count=1`.

### Runtime and resources

Record:

- wall runtime;
- worker elapsed runtime;
- per-stage elapsed values;
- peak RSS;
- RSS sample availability and gaps;
- free/available memory before and after;
- disk free before and after;
- result/log/report disk usage;
- executable hash;
- dataset hash;
- production/config hash.

The pilot must not rely on RSS peak as proof of memory safety without recording resource availability before and after.

### Lifecycle and lock

- lifecycle reaches a terminal valid state;
- lock releases successfully;
- no heartbeat shutdown failure;
- no lock cleanup failure;
- no manual-recovery state;
- no unsafe process-termination state.

### Reconciliation

Reconciliation must show the unit as strictly valid/completed and must not classify a released lock as live merely because JSON remains in the lock path.

## 6. Failure and recovery behavior

### Timeout

- preserve all partial artifacts;
- do not delete or overwrite existing evidence;
- mark the unit incomplete;
- retain lifecycle and lock for manual recovery if unsafe cleanup occurs;
- do not splice or reuse partial scientific results.

### Windows restart

- do not resume the unit speculatively;
- preserve logs and lifecycle evidence;
- inspect reconciliation manually;
- rerun only if explicit unit identity and strict-result policy permit it.

### Process crash

- treat no-strict-result state as incomplete;
- preserve result/lifecycle/lock evidence;
- inspect stale versus live owner records;
- do not delete lock or result artifacts to force retry.

### Heartbeat shutdown failure

- retain the lock;
- do not release it;
- preserve lifecycle manual-recovery evidence;
- require operator recovery.

### Process termination unverified

- raise unsafe-cleanup handling;
- retain the lock;
- retain lifecycle state;
- do not commit a timeout/partial result as scientific completion;
- do not claim process-tree completion.

### Valid result already exists

- strict validation is authority;
- preserve existing canonical result;
- do not overwrite it;
- perform reconciliation and skip only if strict validation passes.

### Partial or invalid result exists

- preserve the existing artifact;
- do not delete or repair it merely to retry;
- classify as retryable or manual recovery according to strict validation and lock/lifecycle state;
- require explicit operator decision for replacement or rerun.

## 7. Execution duration

Measured historical values:

- 240-minute timeout elapsed: 14,400.0187 seconds;
- pilot wall runtime: 14,405.6388 seconds;
- inner fold 1 preprocessing and fitness CV: 4,009.148 seconds;
- inner fold 1 inner validation: 6.939 seconds.

The 240-minute run did not complete. The 4,009.148-second stage is measurable, but it is only one stage of three inner folds plus later reruns and outer-test work.

Historical reports contain rough planning ranges of 6-34 hours, but those are derived/reduced-stage estimates and are explicitly not measured full-unit runtime. This plan does not adopt or recalculate any full-unit completion-time estimate.

An initial 12-hour administrative timeout is proposed because it exceeds the observed 240-minute timeout and the historical 484-minute wall run. It is an operational cap, not an expected completion time. The cap may be increased or decreased only by explicit authorization after resource and Windows uptime review.

## 8. Proposed future execution plan

### Proposed unit identity

```text
primary / early_diabetes_uci_529 / repeat 0 / fold 0 / alpha 0.95
```

### Proposed command

This command is a proposal only. It must not be run in Phase 7C or before explicit authorization.

```powershell
python .\experiments\run_experiments.py `
  --exp primary `
  --pipeline protocol `
  --production-pilot `
  --dataset early_diabetes_uci_529 `
  --repeat 0 `
  --fold 0 `
  --n-jobs 1 `
  --max-minutes 720 `
  --unit-timeout-minutes 720 `
  --output ".\experiments\pilot_runs\authorized_phase7c_diabetes_r0_f0_20261225"
```

The output directory is a proposed future isolated directory. It must not exist or be reused unless an authorized operator deliberately selects it. Existing pilot directories must remain untouched.

### Timeout policy

- initial administrative cap: 720 minutes;
- do not infer success if the runtime approaches the cap;
- stop or escalate on unsafe cleanup, lock/manual-recovery, or process-verification failure;
- no production unit or second unit should be started based on a timeout or partial run;
- a later timeout policy change requires explicit protocol/operations authorization.

### Pre-run resource checks

Before future authorization:

1. verify no existing process is running for this unit or an overlapping unit;
2. verify the canonical dataset hash and size;
3. verify the canonical manifest contains the proposed identity once;
4. verify approved protocol config and strict validator configuration;
5. verify at least 8 GB RAM is available and no forced Windows sleep/hibernate policy can interrupt the run;
6. verify at least 20 GB free disk as an initial operational reserve;
7. verify executable and repository paths have no unexpected updates;
8. create an isolated output directory;
9. record existing canonical result/lifecycle/lock paths before start;
10. do not run if an existing strict-valid result is already present.

These thresholds are pre-run resource checks, not evidence that a unit will complete.

### Windows uptime precautions

- disable sleep and hibernate for the machine for the authorization window;
- prevent automatic shutdown/restart;
- keep server/Windows updates from scheduling forced reboot;
- keep AC power connected;
- disable accidental RDP/logoff restart where policy allows;
- retain PID, worker, lock, lifecycle, log, and resource telemetry;
- stop if Windows restart or process-termination verification becomes uncertain.

### Expected artifacts

- isolated pilot report JSON;
- pilot configuration JSON;
- progress JSONL;
- RSS JSONL;
- unit log;
- canonical strict-result JSON;
- lifecycle evidence;
- lock evidence;
- post-run reconciliation evidence.

### Post-run validation commands

Read-only source validation proposal:

```powershell
python -m compileall -q src experiments tests
python -m pytest -q tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py
git diff --check
```

Strict unit validation proposal:

```powershell
python -c "from pathlib import Path; from src.validation.strict_unit_validator import validate_strict_unit; p=Path(r'experiments\results_raw\primary\early_diabetes_uci_529\r0_f0.json'); v=validate_strict_unit(p, ('primary','early_diabetes_uci_529',0,0,0.95), manifest_path=Path(r'experiments\expected_unit_manifest.csv'), results_root=Path(r'experiments\results_raw'), repository_root=Path(r'.')); print(v.as_dict())"
```

Reconciliation should be invoked in print-only mode or with an operator-approved report destination, but must not overwrite historical reconciliation evidence.

### Stop conditions

Stop before or during the pilot for:

- missing canonical dataset or fingerprint mismatch;
- manifest mismatch;
- existing strict-valid result;
- protocol/config override attempt;
- existing live lock or ambiguous lock state;
- no isolated output directory policy;
- insufficient disk or memory reserve;
- restart/sleep uncertainty;
- unsafe process termination;
- heartbeat shutdown failure;
- timeout with lock/manual-recovery state;
- strict validator failure.

Do not proceed to the 40-unit experiment or additional production units after the pilot.

## 9. Read-only/reproducibility statement

This phase did not:

- run a real-data pilot;
- run a production unit;
- launch the 40-unit experiment;
- modify implementation files;
- modify scientific configuration or manifests;
- modify datasets, fingerprints, split manifests, lifecycle evidence, locks, logs, or results;
- delete or clean pilot artifacts.

## 10. Recommendation

**READY FOR EXPLICIT SINGLE-UNIT PILOT AUTHORIZATION**

This is conditional authorization to decide whether to run exactly one isolated real-data Diabetes unit. It is not authorization to execute the unit now and not authorization to proceed to production units or the 40-unit experiment.
