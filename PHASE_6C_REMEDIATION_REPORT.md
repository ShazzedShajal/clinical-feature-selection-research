# Phase 6C Remediation Report

Remediation date: 2026-12-25

## Scope

This remediation addressed the three findings from `PHASE_6C_FINAL_SAFETY_AUDIT_REPORT.md`:

1. Unit-lock release check/unlink race.
2. Valid-result overwrite check/replacement race.
3. Windows process-tree fallback after `psutil` access-denied or other failures.

No real-data experiment, pilot, or 40-unit execution was performed.

## Root causes and fixes

### 1. Lock release race

Root cause:

`UnitLock.release()` verified owner, attempt, and identity, then called `unlink()` without re-verifying that the same lock record remained at the path.

Fix:

- Preserve the existing owner PID, attempt identity, and unit identity checks.
- Re-read and compare the lock record twice immediately before deletion.
- Compare file identity (device/inode where available) immediately before unlink.
- Return `lock_changed_before_release` instead of unlinking if a replacement is observed.
- Preserve fail-closed handling for malformed, mismatched, live, and ambiguous locks.
- The stale-lock acquisition path remains limited to a PID reported as dead and also re-reads the lock before unlinking and opening the replacement.

Implementation: `src/execution/crash_safe.py`, `UnitLock.release()`.

Concurrency guarantee:

- A replacement observed before unlink is not deleted.
- Live owners are still protected by process/PID checks.
- The remaining OS-level limitation is that no portable filesystem API provides a compare-and-unlink primitive atomically; the implementation uses repeated record and inode checks plus exclusive lock creation to reduce the TOCTOU window substantially.

### 2. Valid-result overwrite race

Root cause:

`atomic_commit_or_preserve_valid()` prechecked destination validity and then used `os.replace()`, which can replace a result committed concurrently.

Fix:

- Added `atomic_move_noreplace()` in `src/execution/crash_safe.py`.
- Linux uses `renameat2(..., RENAME_NOREPLACE)`.
- macOS uses `renamex_np(..., RENAME_EXCL)`.
- Windows uses `MoveFileExW` without `MOVEFILE_REPLACE_EXISTING`.
- Both `atomic_commit_result()` and `atomic_commit_or_preserve_valid()` now use the no-replacement primitive.
- Existing strictly valid results are rechecked before the commit attempt.
- A destination that appears concurrently is rejected as a file-exists race.
- Temporary files remain unique and are cleaned in `finally`.
- Strict validation remains the authority for scientific completion.

Concurrency guarantee:

- One concurrent attempt wins atomically; all others receive a file-exists/no-replacement failure and do not overwrite the winner.
- On Linux/macOS/Windows platforms with the native APIs used here, no hard-link or hard-link-like workaround is used.

Remaining limitation:

- Unsupported POSIX platforms fail closed with `ENOTSUP` rather than executing a potentially overwriting fallback.

### 3. Windows process-tree fallback

Root cause:

The original `psutil` branch swallowed access-denied and generic exceptions, while the native Windows fallback did not verify termination.

Fix:

- `psutil` child/worker access-denied and process errors now trigger the fallback instead of being silently accepted.
- The Windows fallback snapshots only descendants of the supplied worker PID and terminates only that process tree.
- Native fallback termination now waits and verifies remaining PIDs through `OpenProcess`/`GetExitCodeProcess`.
- Unix fallback waits and verifies PID/ZOMBIE state.
- If verification remains unsuccessful, `_terminate_process_tree()` raises `RuntimeError`.
- Timeout handling receives a failure instead of reporting the process tree as successfully terminated.

Implementation: `experiments/run_experiments.py`, `_terminate_process_tree()`.

## Files changed

- `src/execution/crash_safe.py`
- `experiments/run_experiments.py`
- `tests/test_phase6c_crash_safe.py`
- `tests/test_production_pilot_isolation.py`
- `CHANGELOG.md`
- `PHASE_6C_REMEDIATION_REPORT.md`

No change was made to protocol configuration, datasets, expected-unit manifest, seeds, scientific methods, cache, parallelism, or OuterTestVault code.

## Regression tests

Focused remediation tests:

- Lock replacement rejection test passed.
- Concurrent atomic no-overwrite commit test passed.
- Windows access-denied fallback test passed.

Existing relevant suites:

- `tests/test_phase6c_crash_safe.py`
- `tests/test_phase6a_strict_resume.py`
- `tests/test_production_pilot_isolation.py`
- Result: **62 passed**

Full suite:

- `python -m pytest -q`
- Result: **129 passed**, 3 warnings
- Warnings were existing statistical warnings in `test_no_leakage.py`.

No antivirus/security warning was triggered.

## Scientific integrity verification

- No protocol configuration or expected-unit manifest change.
- No dataset or seed change.
- All eight methods remain unchanged.
- `exact_fit_cache=False` remains unchanged.
- `n_jobs=1` remains unchanged.
- Strict unit validation remains the scientific completion authority.
- OuterTestVault implementation and nested-CV authorization flow remain unchanged.

## Git diff summary

Remediation changed only crash-safe execution, timeout handling, focused tests, changelog, and the remediation report. Initial unrelated working-tree modifications remain unrelated and were not reverted.

`configs/protocol_config.yaml` and `experiments/expected_unit_manifest.csv` had no diff.

## Remaining limitations

- Lock release cannot use a fully portable compare-and-unlink primitive. Its record/inode rechecks reduce the race but do not provide an absolute OS-independent atomic compare-and-delete guarantee.
- Windows native process verification depends on process handles and snapshot visibility; denied handles can still prevent verification and correctly raise a fail-closed termination error.
- Strict split and seed provenance limitations documented in the Phase 6A/6B validator remain unchanged.
- This remediation used synthetic temporary directories only.

## Explicit outcome

No real-data experiment was executed. No pilot or 40-unit experiment was executed. This report does not authorize Phase 7 or the 40-unit experiment.
