# Phase 7A - Production Readiness & Execution Feasibility Audit

## 1. Executive summary

The repository has a 40-unit canonical manifest and a substantial crash-safe execution implementation. Strict result validation, per-unit timeouts, lifecycle metadata, result locking, and reconciliation are present. The current 106-test bounded Phase 6 crash-safety/resume/pilot-isolation selection passed.

However, the project is **not operationally ready** to execute the complete 40-unit experiment. The decisive blocker is runtime evidence: the one real-data instrumented production pilot for a BPSO unit reached the 240-minute timeout without completing. It did not reach outer-test evaluation or produce a strict completed result. From the pilot, only one inner-fold preprocessing/fitness stage was measured; the total runtime for that unit and all 40 units remains unknown.

The worst remaining operational concerns are the lack of any completion-time bound for even one unit and the Windows low-core/long-run reliability environment. Source-level reconciliation and lock handling are present and fail closed in many ambiguous cases, but the current code still has reconciliation classification and process-termination verification gaps.

## 2. Overall verdict

**FAIL**

This is not a Conditional PASS. No completed real-data production unit exists, one production-pilot unit timed out at 240 minutes, and there is insufficient measured evidence to demonstrate feasible completion, progress, or recovery under the actual 40-unit workload.

## 3. Phase 6C integration findings

### Strict resume and crash-safe execution

Verified in the current source:

- `run_unit()` checks for an existing canonical result and skips it only when `validate_strict_unit()` is valid: [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:123).
- Strict validation checks canonical identity/path, `complete=true`, status/error fields, dataset and configuration fingerprints, seeds, split manifests, eight methods, seven metrics, optimizer run accounting, and Vault evidence: [src/validation/strict_unit_validator.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/validation/strict_unit_validator.py:84).
- Real-data commit calls `atomic_commit_or_preserve_valid()` and then revalidates the destination before marking lifecycle `COMPLETED`: [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:278).
- Native no-replace moves are implemented for Windows and POSIX platforms in `atomic_move_noreplace()`: [src/execution/crash_safe.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/execution/crash_safe.py:85).
- Lifecycle states and atomic lifecycle JSON updates are implemented: [src/execution/crash_safe.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/execution/crash_safe.py:617).

### Lock ownership and lifecycle

Verified:

- `UnitLock.acquire()` uses exclusive OS-level locking: `O_EXCL`/`flock` on POSIX and `CreateFileW`/`LockFileEx` on Windows: [src/execution/crash_safe.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/execution/crash_safe.py:310), [src/execution/crash_safe.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/execution/crash_safe.py:481).
- Release verifies owner, attempt, identity, and held OS ownership before marking the lock released in place: [src/execution/crash_safe.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/execution/crash_safe.py:565).
- A heartbeat updates lifecycle, and cleanup failures change the result to `unsafe_cleanup` rather than silently treating cleanup as successful: [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:123).

Remaining source-level risk:

- Reconciliation does not inspect `released: true` before PID-based lock classification. A released, retained lock can be labeled stale or live-owner depending on the reused PID state: [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:1419).
- Process/PID ambiguity is manual recovery, which is fail-closed, but reconciliation cannot independently verify kernel lock ownership.
- Timeout process-tree verification is not complete on Windows in all branches: the source can omit access-denied handles from verification, and descendant discovery is snapshot-based. This is a high-risk operational gap even though bounded process-tree tests pass.

### Result overwrite and unsafe cleanup

Verified:

- Strictly valid existing results are preserved by `run_unit()`.
- Native no-replace semantics prevent replacement of an existing canonical destination.
- Invalid or failed canonical artifacts are not strict-complete and remain retryable rather than being accepted as success.
- `_UnsafeProcessTermination`, heartbeat shutdown failure, timeout, and interruption paths prevent normal cleanup assumptions from becoming success.
- Temporary files are preserved and orphaned temps are reported, not deleted.

The existing 106 bounded tests passed. These tests cover important cases, but they do not prove a missing completion-time bound or all Windows process-verification edge cases.

### Reconciliation classifications

`reconcile_canonical_units()`:

- strictly valid result: `completed_valid_skip`
- missing result: `missing_retryable`
- invalid result: `invalid_retryable`
- live lock/lifecycle owner: manual recovery
- dead abandoned `RUNNING` PID: retry abandoned running
- ambiguous owner/PID or unreadable/mismatched lock: manual recovery
- orphan temporaries: retained and reported

Source: [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:1419).

The reconciliation function was invoked in memory, not through the CLI writer. Current state:

- manifest units: 40
- completed valid: 0
- retryable: 40
- manual recovery: 0
- abandoned running: 0
- orphan temporaries: 0

No unit was launched.

## 4. 40-unit manifest verification

Verified manifest facts:

- exactly 40 rows
- exactly 40 unique identities
- zero duplicate identities
- 20 primary units and 20 sensitivity units
- 20 diabetes units and 20 Cleveland units
- primary repeats: 0 and 1
- sensitivity repeat: 0
- folds: 0-4 for all fold-bearing groups
- alphas: 20 at 0.95, 10 at 0.90, and 10 at 0.98

Evidence source: [experiments/expected_unit_manifest.csv](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/expected_unit_manifest.csv).

Verified execution coverage:

- Diabetes units use group-aware `StratifiedGroupKFold`.
- Cleveland units use repeated stratified splitting.
- Primary and sensitivity alpha identities are separate in result paths and strict validation.
- The runner builds canonical result paths and only appends units not strictly valid: [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:1689), [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:1723).
- Default unit timeout is `--max-minutes`; `--unit-timeout-minutes` can override it, and protocol execution normally uses `n_jobs=1`.
- Strict resume skips any canonical file that passes strict validation.

The manifest itself is internally complete and unique. Manifest completeness does not resolve runtime feasibility.

## 5. Runtime feasibility calculations and assumptions

### Measured runtime

The instrumented real-data production pilot was for:

- diabetes dataset
- primary
- repeat 0
- fold 0
- BPSO
- 240-minute timeout
- population 20
- candidate budget 300
- three optimizer runs
- 300 RF trees
- `n_jobs=1`

Measured results:

- wall runtime: 14,405.638764 seconds
- worker timeout elapsed: 14,400.018713 seconds
- peak RSS: 326.121094 MB
- inner-fold 1 preprocessing and fitness CV: 4,009.148 seconds
- inner-fold 1 inner-validation stage: 6.939 seconds
- outer-test evaluation: not completed
- no strict completed result

Evidence: [INSTRUMENTED_PRODUCTION_PILOT_REPORT.md](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/INSTRUMENTED_PRODUCTION_PILOT_REPORT.md:51).

### Extrapolated runtime

Using only the conservative assumption that each unit is allowed 240 minutes and sequential execution is used:

- 40 units x 240 minutes = 9,600 minutes
- 160 hours
- 6.67 days of continuous worker time

This is an upper-bound timeout allowance, not a measured completion estimate. It assumes no restarts, Windows sleep, process loss, or manual recovery. It does not assert that every unit would consume the full timeout.

If one assumes 40 units had measured times, no completion mean exists. The only completed-unit count is zero. Therefore no statistically justified 40-unit mean or confidence interval can be calculated.

### Unknown or unmeasured runtime

Unknown:

- total runtime of the single timed-out BPSO unit
- inner-fold 2 and inner-fold 3 totals
- final outer-training optimizer reruns
- all wrapper, hybrid, and MI methods
- Cleveland runtime
- sensitivity-alpha runtime
- remaining 39 units
- strict post-commit serialization cost
- variability across repeat/fold/dataset combinations

The 4,009-second first inner-fold stage is measured evidence, but applying it to three inner folds or 40 units is explicitly an assumption, not a completion measurement.

### Likely bottlenecks

- three inner folds, each with three fitness folds
- outer-training three-fold fitness CV
- all optimizer runs at population 20 and candidate budget 300
- wrapper and hybrid optimizer reruns
- fitness RF fitting
- inner-validation RF fitting
- final RF fitting and SHAP/explainability work
- repeated pandas/sklearn preprocessing on the diabetes and Cleveland data

The pilot specifically showed inner-fold preprocessing/fitness CV dominated the 240-minute attempt before timeout.

## 6. Hardware and resource assessment

### CPU suitability

The machine has 2 physical cores and 4 logical processors, while production is forced to `n_jobs=1`. For scientific parallelism, this configuration is intentionally serial. Sequential execution may avoid oversubscription, but it provides low throughput on optimizer and inner-CV workloads. The i3-8145U is not evidence of infeasible completion; it is evidence that a multi-day or longer run is likely.

### Memory

Physical RAM is 8 GB (8,435,576,832 bytes). The pilot measured peak RSS of 326.121 MB. This is low relative to total RAM and provides no evidence of memory pressure in that pilot. The unknowns are Windows allocation/standby overhead and peak consumption by larger stages that were not reached before timeout.

Measured peak RSS and 8 GB physical RAM do not prove sufficient free memory under the complete run. Memory headroom is plausible but unmeasured for every stage.

### Disk

Existing C: drive free space was approximately 77 GB at audit time. Existing execution/pilot artifact storage matched 87 files totaling 6.33 MiB.

No measured 40-unit output size exists. A 40-unit result likely includes metrics, predictions, selections, SHAP, split manifests, provenance, and instrumentation. Until one valid completed unit is measured, disk growth cannot be calculated reliably. A 77 GB C: margin is substantial, but G: and other drives are not assumed to be safe for repository outputs.

### Long-running process reliability

Operational concerns:

- Windows sleep, hibernation, battery policy, automatic restart, and update reboot can interrupt a unit.
- The runner is resumable, but no validated 40-unit unattended Windows session policy is recorded.
- Per-unit timeout process termination has synthetic and bounded validation, but Windows descendant verification remains not fully proven.
- A crash-safe process should survive normal relaunches, but an OS reboot will leave lifecycle and lock state to reconciliation/manual recovery.

## 7. Recovery and operational safety assessment

Supported:

- strict completed-unit skip
- lifecycle terminal states
- lock acquisition and live-owner rejection
- stale/dead-owner recovery
- fail-closed manual recovery for ambiguous owners
- retained timeout/failed logs
- retained orphan temporary artifacts
- reconciliation of 40 canonical identities
- no re-computation of strict valid completed units

Operational gaps:

- no completed real-data unit demonstrates resume after partial completion
- reconciliation can classify retained released locks inaccurately
- Windows process-tree verification is not fully verified end-to-end
- progress tracking is per-unit and reconciliation-based, but there is no independent wall-clock ETA
- no UPS/Windows sleep policy evidence
- no explicit disk/temperature/resource watchdog
- no verified 40-unit unattended process management

Manual recovery is preserved as fail-closed rather than silently deleting or overwriting evidence.

## 8. Scientific integrity assessment

Verified in source and configuration:

- diabetes outer splits are group-aware.
- Cleveland outer splits are repeated stratified.
- preprocessing is fold-local through `fit_transform_fold()`.
- feature selection and model fitting use outer-training data before outer-test materialization.
- Cleveland positive disease mapping maps original classes 1-4 to binary 1.
- `OuterTestVault` denies access until authorization and permits exactly one materialization.
- final metric remains MCC as the primary metric and threshold is 0.5.
- optimizer accounting is strict: three runs for six optimizer/hybrid methods, 300 candidate requests each.
- the effective protocol remains population 20, budget 300, fitness CV 3, inner CV 3, RF trees 300/300/300, outer CV 5 folds x 2 repeats, alphas 0.95/0.90/0.98, `exact_fit_cache=False`, and `n_jobs=1`.

Evidence: [configs/protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml), [src/splits.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/splits.py:20), [src/preprocessing/fold_safe.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/preprocessing/fold_safe.py:49), [src/evaluation/nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:365), [src/evaluation/outer_test_guard.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/outer_test_guard.py:8).

The audit found no source change that weakens fold-local preprocessing or OuterTestVault protection.

## 9. Critical blockers, high-risk findings, and recommendations

### Critical blockers

1. **No completed real-data unit is available.** The only production-pilot unit timed out at 240 minutes.
2. **No 40-unit runtime estimate can be evidence-based.** Only one stage and a timeout were measured; all unit and dataset runtime totals remain unknown.
3. **A 40-unit full run is not operationally authorized or feasible to infer.** Sequential timeout allowances could reach 160 hours before even accounting for retries/restarts.

### High-risk findings

1. Retained released locks can be misclassified by reconciliation because `released: true` is not inspected before PID/lock-status classification.
2. Windows process-tree timeout verification lacks complete handle/descendant proof in every access-denied or race branch.
3. Windows sleep/restart and update interruption risk are not mitigated by a verified machine policy.
4. Disk growth and strict-completed-result size are unmeasured.
5. The low-core i3 machine is likely to make 40 units exceptionally long, but this is a capacity assessment, not a measured exact duration.

### Recommendations

- Do not launch production units or Phase 7B until completion-time evidence exists for an actual unit.
- Preserve the timeout pilot artifacts and no completed-unit state.
- Before any future production authorization, run bounded operational prechecks only if authorized under the project's subsequent phase; do not modify or pilot under this audit.
- Correct reconciliation released-lock classification and improve Windows descendant verification if future implementation phases require it.
- Record and verify Windows sleep, hibernation, battery, update, and unattended-session policies.
- Add disk-growth and output-size evidence only after a future completed unit is produced.
- Maintain strict no-overwrite behavior and manual recovery.

## 10. Exact evidence

### Source files and functions

- `src/execution/crash_safe.py`
  - `UnitLock.acquire()`, `_acquire_posix()`, `_acquire_windows()`, `release()`
  - `atomic_move_noreplace()`, `atomic_commit_result()`, `atomic_commit_or_preserve_valid()`
  - `detect_abandoned_running()`, `find_orphan_temporaries()`
- `src/validation/strict_unit_validator.py`
  - `_load_manifest()`, `validate_strict_unit()`, `is_strictly_valid_completed_unit()`
- `experiments/run_experiments.py`
  - `run_unit()`, `_run_protocol_with_timeout()`, `_terminate_process_tree()`
  - `reconcile_canonical_units()`, `main()`
- `src/evaluation/nested_cv.py`
  - `run_outer_fold_protocol()`
- `src/evaluation/outer_test_guard.py`
  - `OuterTestVault.authorize()`, `OuterTestVault.materialize_once()`
- `src/preprocessing/fold_safe.py`
  - `fit_transform_fold()`
- `src/splits.py`
  - `diabetes_outer_splits()`, `cleveland_outer_splits()`
- `configs/protocol_config.yaml`
- `experiments/expected_unit_manifest.csv`

### Tests

Command:

```text
python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py
```

Result:

- **106 passed**
- Duration: **28.01 seconds**

Command:

```text
python experiments/run_experiments.py --validate-config
```

Result:

- `validated=true`
- `execution_authorized=false`
- effective protocol constants matched the approved config

### Manifest and reconciliation commands

Manifest count/uniqueness command:

```text
python -c "import csv, collections; rows=list(csv.DictReader(open(r'experiments\expected_unit_manifest.csv', newline='', encoding='utf-8'))); ids=[(...); print(...)"
```

The shortened command was used by the shell as direct Python identity/count logic. It verified 40 rows and 40 unique identities.

In-memory reconciliation command invoked `reconcile_canonical_units()` directly and did not call `--reconcile-only`, thereby avoiding CLI artifact rewrite.

Result:

- 40 manifest units
- 0 completed valid
- 40 retryable
- 0 manual recovery

### Resource commands

```text
Get-PSDrive -PSProvider FileSystem
Get-CimInstance Win32_ComputerSystem
Get-ChildItem -LiteralPath .\experiments -Recurse -File
```

## 11. Git status and changed-file summary

Initial and final git status remained dirty.

Tracked modifications observed:

- `CHANGELOG.md`
- `experiments/run_experiments.py`
- `src/evaluation/nested_cv.py`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `tests/test_no_leakage.py`
- `tests/test_optimizers.py`
- `tests/test_production_pilot_isolation.py`

Existing untracked areas include prior Phase reports, pilot-run directories, reconciliation artifacts, `src/execution/`, `src/validation/`, and associated Phase 6C tests.

This audit created only the requested report:

- `PHASE_7A_PRODUCTION_READINESS_AUDIT_REPORT.md`

No implementation or existing artifact was modified or deleted.

## 12. Explicit execution confirmation

**No real-data pilot was executed during this audit.**

**No production unit was executed during this audit.**

**No 40-unit experiment was executed during this audit.**

The existing historical pilot evidence was inspected only. Manifest reconciliation was executed in memory, and all test work was limited to existing bounded synthetic/temp-file tests or configuration validation.
