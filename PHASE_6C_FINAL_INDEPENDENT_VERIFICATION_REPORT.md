# Phase 6C Final Independent Verification Report

Audit date: 2026-12-25

## 1. Verdict

**FAIL**

The reconciliation implementation correctly handles `released: true` for archive/report classification, and strict reconciliation remains fail-closed for invalid JSON and identity mismatch. However, direct `UnitLock.acquire()` handling bypasses identity validation when an existing record has `released: true`, allowing a mismatched record to be overwritten and a lock to be reacquired. This is not covered by the new reconciliation tests. The Windows process-tree branch also has an ambiguous `Process32NextW` enumeration failure path that can be mistaken for normal end-of-snapshot.

The passing test suite and prior reports are not sufficient to upgrade this result.

## 2. Independent verification of each previous finding

### Finding 1 - Released lock reconciliation

**Disposition: CONFLICTING / NOT FULLY VERIFIED**

The reconciliation path in `experiments/run_experiments.py:1115-1138`:

- validates the recorded `unit_identity` before released classification;
- classifies a valid matching record as `released`;
- skips PID liveness for released records;
- classifies invalid JSON as `manual_recovery_ambiguous`;
- classifies identity mismatch as `manual_recovery_identity_mismatch`.

This is not used as scientific completion evidence: reconciliation still requires strict payload validation in `experiments/run_experiments.py:1065-1086`.

The interval between writing `released: true` and closing the OS handle is fail-safe in normal execution:

- POSIX obtains an advisory `flock` before reacquiring/releasing; `release()` writes the released record and only then calls `_close_owned_handle()` in `src/execution/crash_safe.py:518-565`;
- Windows obtains `LockFileEx` ownership before reacquiring/releasing; the same release sequence unlocks/closes after writing the released field in `src/execution/crash_safe.py:518-565`;
- reconciliation does not attempt stale PID recovery or lock replacement for a released record;
- while the handle remains locked, a competing UnitLock is rejected by the kernel lock check.

Remaining defect:

- The direct POSIX and Windows acquisition branches accept `released: true` before identity validation in `src/execution/crash_safe.py:305-318` and `src/execution/crash_safe.py:482-495`.
- Both branches write the candidate record immediately, bypassing `_handle_existing_record()`, even if `unit_identity` is mismatched.
- `_handle_existing_record()` would reject mismatched identity, but released handling does not call it (`src/execution/crash_safe.py:326-351`).

An actual Windows probe after the report corrections produced:

- first acquire: `True, "acquired"`
- release: `True, "released"`
- the lock record was replaced with `released: true` and a mismatched `unit_identity`;
- second acquire: `True, "released_lock_reacquired"`.

This probe used only a temporary directory and did not execute a real data unit.

Therefore reconciliation itself is corrected, but direct acquisition is not fully fail-closed for released identity mismatch.

### Finding 2 - Windows process-tree termination

**Disposition: PARTIALLY VERIFIED / CONDITIONAL PASS**

The native Windows branch:

- raises when `CreateToolhelp32Snapshot` fails;
- raises when `Process32FirstW` fails;
- checks every `OpenProcess` during termination and verification;
- distinguishes `ERROR_INVALID_PARAMETER`/`ERROR_NOT_FOUND` from access denied and unknown errors;
- checks `TerminateProcess`;
- polls `GetExitCodeProcess`;
- raises for `STILL_ACTIVE`, `GetExitCodeProcess` failure, access denied, and remaining PIDs;
- verifies the worker in the timeout caller after join/kill.

Relevant source: `experiments/run_experiments.py:341-610` and `experiments/run_experiments.py:642-654`.

Access denied and ambiguous states are not silently classified as success.

Remaining limitations:

- `Process32NextW()` false is not checked against `GetLastError()`; it can mean normal end of enumeration or enumeration failure. This can silently omit descendants. Source: `experiments/run_experiments.py:505-531`.
- The snapshot is one-time. A descendant created after the snapshot or reparented outside the snapshot parent map is not guaranteed to be included.
- The snapshot is also not guaranteed to capture descendants that terminate and reparent before enumeration.
- Windows handle success only proves that `GetExitCodeProcess` did not report `STILL_ACTIVE`; it does not wait through an explicit kernel wait object.
- A real Windows process-tree test and Windows access-denied fallback test were executed successfully in this environment. Deterministic mocked tests also covered access denied, terminate failure, alive state, successful exit, and ambiguous `GetExitCodeProcess`.

The Windows behavior was therefore actually tested on Windows, not only mocked.

### Finding 3 - psutil process-tree termination

**Disposition: PASS, WITH PLATFORM LIMITATIONS**

The psutil branch:

- snapshots descendants recursively;
- terminates all descendants;
- waits with `psutil.wait_procs`;
- uses a second kill/wait pass;
- raises if descendants remain alive;
- terminates the worker;
- waits with timeout;
- kills after timeout;
- checks final running/zombie state;
- raises on AccessDenied and ambiguous timeout/state.

Relevant source: `experiments/run_experiments.py:341-469`.

On Windows, psutil access denied or generic inspection failure falls through to the native verified branch; on POSIX it raises fail-closed. `NoSuchProcess` is accepted as disappearance only after confirmed PID absence or when no process remains running.

The timeout caller additionally joins the multiprocessing worker, optional-kills it, joins again, and raises unless `process.is_alive()` is false: `experiments/run_experiments.py:642-654`.

Real bounded psutil worker and process-tree tests passed on this Windows environment. Synthetic psutil tests passed for AccessDenied and a worker that remains alive.

Platform limitation: the initial descendant snapshot remains one-time. A child can appear after snapshotting or escape the supplied snapshot.

### Finding 4 - Synthetic commit overwrite

**Disposition: PASS**

Synthetic commit now calls `atomic_commit_result()` in `experiments/run_experiments.py:228-235`.

Atomic no-overwrite behavior is implemented in `src/execution/crash_safe.py:140-158` and `src/execution/crash_safe.py:31-103`:

- Linux uses `renameat2(RENAME_NOREPLACE)`;
- macOS uses `renamex_np(RENAME_EXCL)`;
- Windows uses `MoveFileExW` without replacement flags;
- unsupported platforms refuse the commit instead of silently overwriting.

Existing destinations raise `FileExistsError`; a concurrent destination creation loses the no-replace race and returns an existing/OS error. The temporary file is unique and removed in `finally`; it cannot normally remove another process's uniquely named output.

The concurrent synthetic destination test passed, and the strict real-data no-overwrite/concurrent test passed.

## 3. Additional regression checks

### Real-data strict commit and strict resume

The strict validator in `src/validation/strict_unit_validator.py:90-174` and `src/validation/strict_unit_validator.py:200-365` checks canonical identity, JSON status, dataset provenance, size/SHA-256, configuration fingerprint, approved config, seeds, split manifests, eight methods, required metrics, optimizer accounting, and OuterTestVault evidence.

Real-data commit in `experiments/run_experiments.py:237-268`:

- performs strict pre-validation for existing outputs;
- uses no-replace atomic commit;
- validates after commit;
- changes lifecycle to `COMPLETED` only if committed and strictly valid;
- changes to `FAILED` otherwise.

Tests for direct valid-output preservation and invalid-output retry passed. Strict resume test coverage passed.

### OuterTestVault protection

`src/evaluation/outer_test_guard.py:8-43` denies unauthorized materialization and permits exactly one materialization. Nested CV authorizes it only after training-side finalization in `src/evaluation/nested_cv.py:1044-1052`.

Isolation tests, including pilot location restrictions and failed/interrupted pilot non-completion, passed.

### Correction regression safety

The corrections did not change dataset, expected-unit, or protocol files. No weakened strict checks or OuterTestVault behavior were found.

## 4. Test commands and exact results

- `python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py`
  - `76 passed in 34.86s`
- `python -m pytest -q tests/test_production_pilot_isolation.py -k "real_process_tree or real_sleeping_worker"`
  - `4 passed, 9 deselected in 10.97s`
- `python -m pytest -q`
  - `143 passed, 3 warnings in 354.24s`
  - The three warnings were existing NumPy degrees-of-freedom/statistical warnings in `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`.
- Direct temporary-directory lock probe:
  - demonstrated `released_lock_reacquired` after an identity-mismatched released record.

## 5. Remaining race conditions and platform limitations

1. Direct lock acquisition accepts `released: true` without identity validation on POSIX and Windows.
2. Windows process snapshot enumeration does not distinguish normal end from `Process32NextW` failure.
3. Windows process-tree termination uses a one-time process snapshot; descendants spawned or reparented after snapshotting can be missed.
4. Lock release writes `released: true` before closing the OS handle. This interval does not trigger reconciliation replacement, but it is a brief metadata/handle inconsistency window; normal kernel acquisition remains locked.
5. Strict commit prechecks existing results separately from no-replace atomic move. The no-replace primitive prevents overwrite even if a destination appears between precheck and commit.

## 6. Windows testing status

Windows-specific behavior was not only mocked:

- a real bounded sleeping multiprocessing worker timeout test passed;
- real psutil process-tree termination tests passed;
- a real Windows access-denied fallback test passed;
- a real Windows native process-tree fallback test passed;
- mocked kernel tests covered denied `OpenProcess`, `TerminateProcess` failure, `STILL_ACTIVE`, successful exit, and `GetExitCodeProcess` failure.

## 7. Git status and diff summary

Initial and final tracked/untracked status remained dirty due to pre-existing project changes. Relevant tracked diff summary:

- 8 tracked files modified;
- 1,515 insertions and 78 deletions overall in the tracked diff;
- [experiments/run_experiments.py](experiments/run_experiments.py) has the largest remediated source diff.
- Modified tracked files also include `CHANGELOG.md`, nested CV, feature-selection, optimizer, and tests.

Protected scientific files were unchanged:

- `configs/protocol_config.yaml`
- `experiments/expected_unit_manifest.csv`

This audit created only `PHASE_6C_FINAL_INDEPENDENT_VERIFICATION_REPORT.md`. It did not modify implementation or test source.

## 8. Execution restrictions confirmation

No real-data experiment was run.

No production pilot was run.

No 40 expected experiment units were executed.

No dataset, protocol configuration, expected-unit manifest, seed, or scientific methodology was changed.
