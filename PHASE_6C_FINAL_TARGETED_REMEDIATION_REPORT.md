# Phase 6C — Final Targeted Crash-Safety Remediation Report

## Summary

The three targeted crash-safety defects are resolved by implementation and deterministic regression tests.

## Defect 1 — Heartbeat Shutdown

### Root cause

`run_unit()` set the heartbeat stop event and joined with a timeout, but did not verify that the thread had stopped. It could then release the unit lock while the heartbeat still wrote lifecycle state.

### Implementation

Changed [experiments/run_experiments.py](experiments/run_experiments.py):

- `stop_heartbeat()` joins with the normal join timeout and explicitly calls `is_alive()`.
- Join exceptions and threads still alive after joining are recorded as cleanup failures.
- An unsafe heartbeat state sets `unsafe_cleanup`.
- `run_unit()` does not call `UnitLock.release()` while the heartbeat may remain active.
- Manual-recovery evidence is recorded and the lock is retained.
- Cleanup failures are appended without replacing the original execution status or reason.

## Defect 2 — POSIX Process Tree

### Root cause

The `/proc` fallback inspected only the leader thread's `children` file and could miss non-leader-thread children and nested descendants. It did not verify worker exit races or PID identity before signaling.

### Implementation

Changed [experiments/run_experiments.py](experiments/run_experiments.py):

- Enumerates `/proc/<pid>/task/<tid>/children` for every thread.
- Recursively enumerates nested descendants.
- Takes repeated snapshots and adds newly observed descendants.
- Captures `/proc/<pid>/stat` identity start-time and rechecks it before signaling and during verification.
- Raises on worker exit or disappearance, enumeration failure, malformed state, ambiguous state, PID reuse/mismatch, or remaining live processes.
- Zombie state is terminal and not live. It is accepted for verification only after no process ambiguity or live process remains.
- If completeness is unknowable, the implementation fails closed and preserves the lock.

## Defect 3 — Timeout Ownership

### Root cause

Termination exceptions and unverified live workers could fall through generic handling. `run_unit()` could then release its lock and lifecycle handling could classify the unit as an ordinary failure or timeout.

### Implementation

Changed [experiments/run_experiments.py](experiments/run_experiments.py):

- Added `_UnsafeProcessTermination` for explicit unverified process cleanup.
- `_run_protocol_with_timeout()` converts termination exceptions and remaining live workers into `_UnsafeProcessTermination`.
- `run_unit()` catches unsafe cleanup before `_PilotTimeout` and generic `Exception` handling.
- Unsafe cleanup sets `status="unsafe_cleanup"`, preserves manual-recovery evidence, and never releases the lock.
- Verified normal timeouts retain existing `_PilotTimeout` and normal lifecycle behavior.
- Parent result commitment does not occur after unsafe worker termination.
- Existing atomic commit/preserve behavior continues to protect valid results.

## Tests Added

The new deterministic regressions cover:

- Heartbeat remains alive after join timeout.
- Unsafe timeout retains the lock and does not commit a result.
- Children created by non-leader threads.
- Nested descendants.
- Enumeration failure.
- Worker exit with descendants.
- PID identity mismatch/reuse simulation.
- Descendant appearance during termination.

## Verification

### Targeted crash-safe tests

`63 passed`

Command: `python -m pytest -q tests/test_phase6c_crash_safe.py`

### Full test suite

`173 passed, 3 warnings`

Warnings:

- Three NumPy runtime warnings in `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`, consisting of degrees-of-freedom and scalar division warnings.

### Compile verification

`python -m compileall -q src experiments tests` passed.

### Diff and protected integrity verification

- No protected diff was found under `configs/`, `experiments/expected_unit_manifest.csv`, `data/`, or `experiments/results_raw/`.
- The scoped implementation changed [experiments/run_experiments.py](experiments/run_experiments.py) and [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py).
- [src/execution/crash_safe.py](src/execution/crash_safe.py) was inspected and did not require an implementation change.
- This report was created in the repository root.

## Lock-Retention Behavior

If heartbeat shutdown or process-tree termination is unverified, the unit lock remains held and lifecycle evidence includes `MANUAL RECOVERY REQUIRED`. The lock is released only after heartbeat and process cleanup are safe.

## POSIX Limitations

The `/proc` fallback cannot establish completeness if worker identity or descendant enumeration becomes unknowable. It therefore fails closed. Zombie processes are considered terminal, but a live orphaned descendant or worker exit during enumeration prevents successful termination reporting.

## Windows Behavior and Limitations

Windows retains the native Toolhelp32 snapshot and process API verification path. Snapshot, open-process, terminate-process, and exit-code failures are fail closed. Windows PID reuse protection is limited to the snapshot and handle APIs exposed by the implementation; no stronger kernel process-group guarantee is claimed.

## Changed Files

- [experiments/run_experiments.py](experiments/run_experiments.py)
- [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py)
- [PHASE_6C_FINAL_TARGETED_REMEDIATION_REPORT.md](PHASE_6C_FINAL_TARGETED_REMEDIATION_REPORT.md)

## Git Status

The worktree contains unrelated pre-existing modifications and untracked files. This remediation did not revert or modify unrelated work.

## Scientific and Execution Integrity

- No scientific configuration, dataset, fingerprint, expected-unit manifest, or production result was modified.
- No real-data pilot or production experiment was run.
