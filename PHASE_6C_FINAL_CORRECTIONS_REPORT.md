# Phase 6C Final Corrections Report

## Summary

The four unresolved Phase 6C findings were remediated in source and covered by synthetic or bounded tests. No real-data experiment, production pilot, or 40-unit experiment was run.

## Finding 1 - Released lock reconciliation

### Root cause

Reconciliation read every existing lock record and classified it solely from `owner_pid` liveness. It did not inspect `released: true`, so released records could be mislabeled as stale-owner or live-owner records.

### Files changed

- `experiments/run_experiments.py`
- `tests/test_phase6c_crash_safe.py`

### Exact correction

- Reconciliation now validates the lock's `unit_identity` before ownership classification.
- A valid record with `released: true` is classified explicitly as `released`.
- Released records do not invoke PID liveness checks and cannot themselves establish scientific completion.
- Invalid JSON is classified as `manual_recovery_ambiguous`.
- Identity mismatch is classified as `manual_recovery_identity_mismatch`.
- Missing, invalid, dead, live, and ambiguous owner records remain fail-closed.
- Strict valid result data remains the sole reconciliation evidence for scientific completion; lock metadata only controls ownership/recovery action.

### Kernel-lock reconciliation design

POSIX uses advisory `flock`; Windows uses `LockFileEx` or retained handle ownership. Reconciliation should not infer that a retained lock is free solely from JSON. Directly acquiring `UnitLock` from reconciliation would race with execution and could perform stale recovery, so reconciliation does not mutate lock state.

The safe design is:

1. Use the lock record only for explicit metadata and identity validation.
2. Never treat `released: true` as an unlocked kernel handle.
3. Use strict result validation for completed scientific units.
4. Require normal execution callers to acquire `UnitLock` before starting a unit.

This is the conservative limitation noted in the audit: JSON reconciliation cannot safely prove kernel-level ownership without participating in the lock protocol, and no alternate kernel owner state is inferred.

## Finding 2 - Windows process termination

### Root cause

The native Windows branch omitted denied or ambiguous `OpenProcess` results, did not check `TerminateProcess`, and could stop with a handle-verification gap.

### Exact correction

- Process snapshot failure now raises.
- Every `OpenProcess` result is checked.
- Access denied is raised.
- Error codes for confirmed process disappearance are distinguished from unknown ambiguity.
- `TerminateProcess` return values are checked.
- Exit state is verified through `GetExitCodeProcess`.
- `STILL_ACTIVE` is treated as alive until the timeout.
- Verification failure raises a clear runtime error.
- Only descendants in the one-shot snapshot rooted at the supplied worker PID are targeted.

### Platform limitation

Native Windows handle-failure branches, denied handles, terminate failures, process-alive state, and successful exit were exercised deterministically with synthetic kernel mocks. A real Windows process-tree termination path was also exercised in the relevant suite.

## Finding 3 - psutil process-tree termination

### Root cause

The psutil branch did not wait and verify all descendants and the worker after kill, and ignored some ambiguity.

### Exact correction

- Descendants are terminated and waited for with a second kill/wait pass.
- Remaining descendants are fail-closed.
- Worker `terminate()`, `wait()`, optional `kill()`, and final running-state verification are performed.
- Access denied and other psutil inspection failures raise on POSIX.
- On Windows, psutil access-denied or generic inspection failure falls through to the native verified Windows path.
- `NoSuchProcess` is distinguished from confirmed disappearance only when PID liveness supports that conclusion.
- The timeout caller verifies that the multiprocessing worker is no longer alive after join/kill and raises instead of reporting a successful timeout if it remains alive.

### Platform limitation

No silent success is allowed for psutil ambiguity: inaccessible or unknown state raises or falls through to a native verifier that can verify the state. Psutil synthetic tests cover access denial and remaining-alive worker behavior.

## Finding 4 - Synthetic commit overwrite

### Root cause

The synthetic-only branch used `os.replace()`, which replaced an existing destination even though the scientific real-data branch used native no-overwrite commit.

### Exact correction

- Synthetic commit now calls `atomic_commit_result()`.
- The existing platform-native no-overwrite primitive is used on Linux, macOS, and Windows.
- Existing destinations raise `FileExistsError` and are never overwritten.
- Concurrent destination creation is resolved by native atomic no-replace semantics or preexisting-destination detection.
- Temporary files are removed in `finally`.
- Synthetic output remains separate from strict real-data validation and lifecycle completion.
- Strict real-data commit and strict result validation were not weakened.

## Tests

### New focused tests

Added deterministic tests for:

- Released lock reconciliation with an alive PID.
- Released lock identity mismatch.
- Invalid lock JSON.
- Concurrent synthetic destination creation.
- Psutil access denied.
- Psutil worker remains alive.
- Windows `OpenProcess` access denied.
- Windows `TerminateProcess` failure.
- Windows process remains alive.
- Windows successful verified termination.
- Windows ambiguous `GetExitCodeProcess` state.

### Exact test results

New focused remediation tests:

- `12 passed, 21 deselected`

Relevant Phase 6 suite:

- `tests/test_phase6c_crash_safe.py`
- `tests/test_phase6a_strict_resume.py`
- `tests/test_production_pilot_isolation.py`
- Result: `76 passed in 23.23s`

Full suite:

- Result: `143 passed, 3 warnings in 373.50s`
- The three warnings are existing statistical warnings in `test_no_leakage.py::test_protocol_serialization_to_analysis`.

No real-data workflow or expensive scientific workflow was executed.

## Files changed

- `experiments/run_experiments.py`
- `src/execution/crash_safe.py`
- `tests/test_phase6c_crash_safe.py`
- `PHASE_6C_FINAL_CORRECTIONS_REPORT.md`

The existing repository was dirty before this remediation. `src/execution/crash_safe.py` and `tests/test_phase6c_crash_safe.py` were already untracked source/test files in this working copy.

## Git diff summary

Before and during the remediation, the overall pre-existing tracked diff contained eight modified tracked files:

- `CHANGELOG.md`
- `experiments/run_experiments.py`
- `src/evaluation/nested_cv.py`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `tests/test_no_leakage.py`
- `tests/test_optimizers.py`
- `tests/test_production_pilot_isolation.py`

The remediated tracked file diff is concentrated in `experiments/run_experiments.py`. Protected files:

- `configs/protocol_config.yaml`: unchanged
- `experiments/expected_unit_manifest.csv`: unchanged

## Scientific integrity

No scientific settings were changed:

- Eight feature-selection methods unchanged.
- Population 20 unchanged.
- Candidate budget 300 unchanged.
- Optimizer runs 3 unchanged.
- Fitness CV 3 unchanged.
- Inner CV 3 unchanged.
- RF trees 300/300/300 unchanged.
- Outer CV 5 folds x 2 repeats unchanged.
- Alpha values 0.95, 0.90, and 0.98 unchanged.
- `exact_fit_cache=False` unchanged.
- `n_jobs=1` unchanged.
- Dataset fingerprints, configuration fingerprints, seed derivation, split provenance, and `OuterTestVault` unchanged.

No datasets or `experiments/expected_unit_manifest.csv` were modified.

## Execution restrictions

No real-data experiment ran. No production pilot ran. No 40-unit experiment ran. This report does not authorize Phase 7 or the 40-unit experiment.
