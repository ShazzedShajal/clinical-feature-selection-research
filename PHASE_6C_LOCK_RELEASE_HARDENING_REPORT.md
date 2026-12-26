# Phase 6C Lock Release Hardening Report

Remediation date: 2026-12-25

## Scope

This work hardens unit-lock ownership after the previous remediation left
compare-and-unlink as a portable limitation. It does not perform a real-data
experiment, pilot, or 40-unit execution.

## Previous race

The previous `UnitLock.release()` implementation verified the JSON record,
re-read it, compared inode/device identity, and then called `unlink()`.
Repeated checks reduced the race window but did not provide an atomic
ownership-safe deletion primitive. Another attempt could replace the pathname
before unlink or otherwise change ownership between verification and deletion.

The implementation also allowed stale-lock recovery to unlink and recreate
the lock pathname, creating another replacement race.

## Chosen ownership model

Unit ownership is now held by an OS-level exclusive lock/handle for the lifetime
of the `UnitLock` instance:

- POSIX platforms use `fcntl.flock()` with a non-blocking exclusive lock on the
  lock-file descriptor. The descriptor is held until release or object cleanup.
- Windows uses `CreateFileW` plus `LockFileEx` for the lock file. The owner handle
  uses read sharing while denying write/delete sharing, preventing replacement
  of a live owner through ordinary `CreateFileW` callers.
- Unsupported platforms fail closed when the required locking primitive is
  unavailable.

The lock file is retained after release. Release writes a `released: true`
record to the already-locked descriptor and closes the OS lock. This record
allows the next acquisition to reuse the inode. No release path unlinks or
replaces the lock file.

## Platform-specific guarantees

### POSIX

The acquisition descriptor is opened with exclusive creation for a new lock.
For an existing lock, acquisition opens the same inode and obtains `flock`
before reading ownership state. A live owner cannot be acquired as the
non-blocking lock remains unavailable. Acquisition verifies that descriptor
and pathname refer to the same inode before state changes.

Release verifies the acquired-record snapshot and owner/attempt/unit fields
through the held descriptor, writes the released marker, and closes the
descriptor. A second release of the same object reports `already_released`.
No check-then-unlink operation remains.

### Windows

The owner handle is created with `CreateFileW`, `FILE_SHARE_READ`, and no write
or delete sharing. `LockFileEx` provides byte-range ownership for the lifetime
of the handle. Contending acquisitions fail closed instead of replacing or
deleting a live owner.

The Windows implementation also supports stale recovery after the owner handle
is released by process crash or normal close. Retained-file state is overwritten
in place only after the caller obtains the lock and validates process/PID state.

## Crash recovery

Process crash closes POSIX descriptors and Windows handles automatically.
After the kernel releases the OS lock, an acquisition can open the retained
lock file, obtain ownership, validate the JSON record, and classify the previous
owner as live or dead.

- Dead owner with the same unit identity and a valid attempt record: stale
  recovery rewrites the record on the owned inode.
- Live owner: acquisition is rejected.
- Invalid JSON or identity mismatch: fail closed for manual recovery.
- Ambiguous PID/psutil/access-denied state: fail closed.
- Released record: normal reuse rewrites the record for the next attempt.

## Tests

Executed commands and exact results:

1. `python -m pytest -q tests/test_phase6c_crash_safe.py`
   - 22 passed.
2. `python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py`
   - 65 passed.
3. `python -m pytest -q`
   - 132 passed, 0 failed, 3 existing statistical warnings in
     `test_no_leakage.py`.

Synthetic coverage includes:

- Live duplicate runner rejection.
- Concurrent lock release and replacement.
- Two release calls on one owner.
- Stale-lock recovery.
- Multiple stale recoverers racing for one lock.
- Process crash and subsequent stale recovery.
- Windows handle-sharing/lock behavior.
- Malformed and ambiguous ownership.
- Access-denied and invalid-PID fail-closed behavior.
- Existing strict lifecycle, result-validation, reconciliation, timeout, and
  process-isolation tests.

The tests demonstrate that no normal release path invokes unlink and that a
live OS owner rejects same-path acquisition. Replaced-record and two-release
cases do not permit one attempt to mark or overwrite another attempt's active
ownership.

## Remaining limitations

- Advisory locking does not protect against a process that ignores the OS lock
  protocol or changes lock files outside `UnitLock`.
- On Windows, native handle-sharing behavior is platform/API dependent and is
  not a substitute for process isolation or filesystem permissions. Unsupported
  or access-denied opening remains fail closed.
- POSIX `flock` is an advisory mechanism. All repository owners must use
  `UnitLock`; unrelated external processes can modify the filesystem if they
  deliberately bypass access controls.
- Retained lock files grow no larger than rewritten JSON ownership state.
- This implementation does not change strict result validation or reconciliation
  semantics.

## Git diff summary

Implementation and tests:

- `src/execution/crash_safe.py`: UnitLock now holds POSIX/Windows OS ownership
  for lifetime, writes in-place ownership/released records, and never unlinks
  on release.
- `tests/test_phase6c_crash_safe.py`: Added deterministic concurrent,
  stale-race, crash-close, and Windows-sharing synthetic coverage.
- `CHANGELOG.md`: Updated the Phase 6C remediation summary and full-suite result.
- `PHASE_6C_LOCK_RELEASE_HARDENING_REPORT.md`: Added this report.

No protocol configuration, dataset, manifest, seed, scientific-method,
parallelism, cache, or expected-unit change was made.

No real-data experiment, pilot, or 40-unit execution was performed.
