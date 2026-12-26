# Phase 7B - Reconciliation and Windows Process-Safety Remediation

## 1. Executive summary

Phase 7B implemented identity-safe released-lock reconciliation and strengthened Windows process-tree termination verification.

The result is a CONDITIONAL PASS: the scoped reconciliation and process-cleanup failure cases are now covered and all requested bounded suites pass. Windows process-tree snapshot and PID-reuse limitations cannot be completely eliminated by the available Win32 APIs, so complete process-tree coverage is not claimed.

No real-data pilot, production unit, or 40-unit experiment was executed.

## 2. Original Phase 7A findings

1. Reconciliation inspected `released: true` before fully validating the lock record, allowing a released-looking record to suppress PID and stale-lock checks.
2. Windows process-tree termination could return success from incomplete verification paths, including access-denied, enumeration, retained-handle, and snapshot-race scenarios.

## 3. Root cause of each defect

### Reconciliation

The reconciliation branch recognized `released: true` after only the unit tuple match and did not verify required record fields or the kernel lock state. It could therefore treat JSON metadata as authority even if the record was malformed or the OS-level lock was still held. It also did not use an actual kernel-lock probe for POSIX or Windows reconciliation.

### Windows process termination

The native fallback used a Toolhelp32 snapshot and could omit handle retention and identity verification. OpenProcess failures, enumeration failures, stale PIDs, and descendant races could lead to ambiguous or incomplete cleanup conclusions.

## 4. Exact implementation changes and source locations

- Added complete released-record validation in `UnitLock`:
  - `src/execution/crash_safe.py:264`
  - POSIX release-acquisition checks: `src/execution/crash_safe.py:331`
  - Windows release-acquisition checks: `src/execution/crash_safe.py:505`
- Added reconciliation kernel-lock probing for POSIX `flock` and Windows `LockFileEx`:
  - `experiments/run_experiments.py:1521`
- Added reconciliation released-record validation:
  - `experiments/run_experiments.py:1609`
- Updated reconciliation classification:
  - `experiments/run_experiments.py:1631`
- Retained native process handles for discovered Windows processes and added identity/exit verification:
  - `experiments/run_experiments.py:479`
- Added deterministic reconciliation and Windows mocked-API regression coverage:
  - `tests/test_phase6c_crash_safe.py`

## 5. Reconciliation state-classification behavior

A lock record is considered a valid released record only if it has:

- exact strict unit identity;
- a positive non-boolean owner PID;
- a non-empty attempt identity;
- non-empty `acquired_at`;
- non-empty `released_at`;
- `released: true`.

Classification rules:

- malformed record: `manual_recovery_malformed_released_record`;
- mismatched identity: `manual_recovery_identity_mismatch`;
- unreadable JSON: `manual_recovery_ambiguous`;
- valid released record and no kernel lock: `released`;
- valid released record while the kernel lock is held: `live_owner`;
- probe failure or ambiguity: fail closed as manual recovery or live/held state, never released;
- strictly valid completed result: `completed_valid_skip` and `skip`, because strict result validation is the scientific completion authority.

Released lock JSON is never deleted or rewritten during reconciliation.

## 6. Windows process termination verification design

The native Windows implementation:

- enumerates all Toolhelp32 snapshot entries and distinguishes normal end-of-snapshot from unexpected enumeration errors;
- discovers descendants from the snapshot parent map;
- opens and retains handles for every discovered process where possible;
- uses `GetProcessTimes` to record and recheck process identity;
- terminates only through retained process handles;
- verifies exit with `GetExitCodeProcess`;
- raises on access-denied, ambiguous OpenProcess state, `TerminateProcess` failure, `GetProcessTimes` failure, identity change, `GetExitCodeProcess` failure, or remaining live processes;
- closes retained handles only after the verification path completes or fails.

The parent runner already sets `unsafe_cleanup` and retains the unit lock when `_UnsafeProcessTermination` occurs. Normal timeout cleanup only commits results after the timeout worker path is verified as safe.

## 7. Tests added and exact results

Added/updated reconciliation regressions:

- matching released record with live-looking PID;
- mismatched released identity;
- malformed released record;
- released JSON while kernel lock remains held;
- valid completed result with released lock;
- reconciliation repeatability.

Added/updated Windows regressions:

- access denied;
- terminate failure;
- process remains alive;
- snapshot failure;
- enumeration error;
- partial enumeration then failure;
- ambiguous exit-code verification;
- successful verified termination;
- process identity/PID reuse change;
- normal snapshot end.

Requested validation results:

- `python -m pytest -q tests/test_phase6c_crash_safe.py`: 67 passed;
- `python -m pytest -q tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py`: 43 passed;
- `python -m pytest -q`: 177 passed, 3 warnings;
- `python -m compileall -q src experiments tests`: passed;
- `git diff --check`: passed.

## 8. Real Windows versus mocked test evidence

### Real Windows evidence

The repository's Windows test environment ran the real native process and pilot-isolation tests, including:

- real process-tree termination with psutil;
- access-denied psutil fallback;
- forced psutil-import-unavailable Windows fallback;
- parent and descendant exit verification.

This is evidence for the implementation on the test host. It is not evidence for every Windows version, access-control configuration, anti-malware environment, or dynamically changing process tree.

### Deterministic mocked API evidence

The synthetic Toolhelp32/kernel tests deterministically cover access denied, terminate failure, retained-process exit verification, PID identity change, snapshot enumeration failure, unexpected enumeration errors, and normal end-of-snapshot.

### Source-level reasoning

Source review confirms that access-denied and ambiguous API results raise explicit failures, retained handles are used for exit verification, and unsafe cleanup prevents normal lock release and result commitment.

## 9. Remaining platform limitations

- A Toolhelp32 snapshot is a point-in-time view; a process or descendant created after enumeration cannot be proven absent.
- Toolhelp32 alone cannot provide a creation-identity token for the snapshot itself. Retained handles plus `GetProcessTimes` prevent a known opened process handle from being silently reused after identity verification, but a snapshot-to-OpenProcess race may still occur across process PID reuse.
- Access-controlled processes may remain uninspectable; uninspectable descendants fail closed rather than being omitted.
- Complete guarantee across every Windows process-security configuration is not claimed.

## 10. Changed files and Git status

Phase 7B implementation files:

- `src/execution/crash_safe.py`
- `experiments/run_experiments.py`
- `tests/test_phase6c_crash_safe.py`
- `PHASE_7B_RECONCILIATION_WINDOWS_SAFETY_REPORT.md`

The working tree also contains unrelated pre-existing modifications and untracked reports/artifacts. This phase did not revert or overwrite them.

## 11. Protected scientific files unchanged

The Phase 7B diff does not modify the expected-unit manifest, datasets, split manifests, fingerprints, method configuration, population/budget/CV/optimizer settings, or other protected scientific protocol files.

Existing experiment and pilot artifacts were not deleted or overwritten.

## 12. Execution confirmation

No real-data pilot, production unit, or 40-unit experiment was executed.
