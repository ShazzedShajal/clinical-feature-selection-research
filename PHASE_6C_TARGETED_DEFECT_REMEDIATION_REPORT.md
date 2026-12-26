# Phase 6C Targeted Defect Remediation Report

Remediation date: 2026-12-25

## 1. Root cause and correction - UnitLock released-record identity bypass

### Root cause

Both the POSIX and Windows `UnitLock.acquire()` paths examined `existing.get("released") is True` before validating `unit_identity`. This allowed a matching released record to be distinguished only by the released flag, and also allowed a mismatched or malformed identity to bypass `_handle_existing_record()` and overwrite the existing record.

The vulnerability existed in:

- POSIX acquisition: `src/execution/crash_safe.py:305-318` before the correction.
- Windows acquisition: `src/execution/crash_safe.py:482-495` before the correction.

### Correction

The code now validates the existing record only after the OS-level lock or handle has been acquired:

- POSIX acquires/flocks the existing file descriptor before reading or rewriting at `src/execution/crash_safe.py:296-342`.
- Windows acquires `LockFileEx` before reading or rewriting at `src/execution/crash_safe.py:477-522`.
- Added strict `_existing_identity_matches()` validation at `src/execution/crash_safe.py:223-246`.
- The validator requires a five-element list and exact experiment/dataset/repeat/fold types plus an alpha match within `1e-12`.
- Invalid JSON or malformed/non-dict lock records return fail-closed ambiguity states.
- A mismatched or malformed `unit_identity` is rejected before `released: true` is considered.
- A matching released record is rewritten only after kernel acquisition.
- `_handle_existing_record()` also uses the identity validator, preserving stale recovery behavior while rejecting malformed/mismatched records.

Relevant corrected lines:

- Identity validation: [src/execution/crash_safe.py](src/execution/crash_safe.py:223)
- POSIX released handling: [src/execution/crash_safe.py](src/execution/crash_safe.py:327)
- Existing stale/live/identity handling: [src/execution/crash_safe.py](src/execution/crash_safe.py:351)
- Windows released handling: [src/execution/crash_safe.py](src/execution/crash_safe.py:507)

The implementation does not unlink or replace the retained lock file. The mismatched record is preserved byte-for-byte because no write occurs before the identity rejection closes the kernel handle.

## 2. Root cause and correction - Process32NextW enumeration failure

### Root cause

The native Windows snapshot loop treated every `Process32NextW()` false return as normal enumeration completion. It did not clear the thread last-error state before the call and did not distinguish `ERROR_NO_MORE_FILES` from an actual enumeration failure. This could silently produce a partial parent map.

### Correction

The native snapshot now:

- defines `ERROR_NO_MORE_FILES` as `18`;
- declares `Process32FirstW`, `Process32NextW`, `SetLastError`, and `GetLastError` ctypes signatures/restypes;
- clears thread last-error state immediately before `Process32NextW`;
- accepts false only for `ERROR_NO_MORE_FILES`;
- closes the snapshot and raises on every other error;
- closes the snapshot and raises on partial enumeration followed by API failure.

Relevant corrected lines:

- Last-error/API constants and declarations: [experiments/run_experiments.py](experiments/run_experiments.py:485)
- Enumeration completion/error handling: [experiments/run_experiments.py](experiments/run_experiments.py:532)

Existing process termination verification remains unchanged. The native branch still verifies `TerminateProcess`, `GetExitCodeProcess`, `STILL_ACTIVE`, and remaining PIDs.

## 3. New regression tests

### UnitLock released-record tests

Added in [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py):

- Matching released record direct reacquisition;
- Mismatched released record rejection;
- Mismatched record byte preservation;
- Released record while the kernel lock remains held;
- Invalid JSON fail-close;
- Concurrent released-record acquisition with one winner;
- Windows matching/mismatched identity deterministic mock;
- Windows kernel-held and invalid-JSON branches.

Relevant test lines:

- POSIX released tests: [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py:511)
- Concurrent released test: [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py:583)
- Windows direct-acquire tests: [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py:923)

Existing stale-recovery and crash-recovery tests remain active.

### Windows snapshot tests

Added in [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py):

- Normal `ERROR_NO_MORE_FILES` completion;
- `Process32NextW` unexpected failure;
- Snapshot creation failure;
- Partial enumeration followed by unexpected API failure.

Relevant test lines:

- Normal end: [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py:832)
- Snapshot/API failures: [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py:841)
- Partial enumeration: [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py:859)

## 4. Focused and full-suite results

Targeted lock/snapshot run:

- `python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_production_pilot_isolation.py -k "released or direct_acquire or windows or process32 or snapshot or process_tree or stale_recovery or duplicate_runner"`
- **27 passed, 31 deselected**

Phase 6 focused suite:

- `python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py`
- **89 passed**

Explicit real bounded process-tree tests:

- `python -m pytest -q tests/test_production_pilot_isolation.py -k "real_process_tree or real_sleeping_worker"`
- **4 passed, 9 deselected**

Full suite:

- `python -m pytest -q`
- **156 passed, 3 warnings**
- The three warnings remain existing NumPy degrees-of-freedom/statistical warnings in `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`.

## 5. Actual Windows test status

The environment is Windows:

- Real bounded multiprocessing sleeping-worker timeout behavior was exercised.
- Real psutil process-tree termination was exercised.
- Real Windows native process-tree fallback and access-denied fallback behavior were exercised.
- Released-record POSIX/Windows behavior was exercised with actual Windows file locking where applicable.
- Windows `Process32NextW` normal/failure/partial cases use deterministic kernel mocks.
- Windows `LockFileEx` held/released and invalid-record branches use deterministic mocks where native handle scheduling would otherwise be nondeterministic.

## 6. Remaining concurrency and platform limitations

- Windows process-tree termination uses a one-time snapshot. Processes or descendants created after snapshotting or reparented outside the snapshot relationship are not guaranteed to be captured.
- `Process32NextW` fixes ambiguity, but it cannot discover descendants added after snapshot completion.
- Releasing a lock writes `released: true` before closing the OS handle. Other contenders still cannot acquire during that interval under the normal kernel locking protocol.
- Stale PID recovery remains PID/psutil-dependent and fail-closes ambiguous states.
- The native Windows fallback has a bounded verification polling period and raises if a process remains `STILL_ACTIVE` after that period.

## 7. Git status and diff summary

The repository remains dirty due to pre-existing tracked and untracked changes.

Remediation source/test changes:

- Modified: `src/execution/crash_safe.py`
- Modified: `experiments/run_experiments.py`
- Modified: `tests/test_phase6c_crash_safe.py`

The focused remediation changes are limited to the lock identity handling, Windows process snapshot enumeration, and associated tests.

Protected scientific files were not changed:

- `configs/protocol_config.yaml`
- `experiments/expected_unit_manifest.csv`

No unrelated dirty working-tree changes were reverted or modified.

## 8. Execution restrictions confirmation

No real-data experiment was run.

No production pilot was run.

No 40 expected experiment units were executed.

No dataset, protocol configuration, expected-unit manifest, seed, or scientific methodology was changed.

