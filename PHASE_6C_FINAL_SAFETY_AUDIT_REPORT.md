# Phase 6C Final Safety Audit Report

Audit date: 2026-12-25

## Audit scope

This was an audit-only review of the actual Phase 6C crash-safe execution and recovery implementation. It covered unit locking, lifecycle and abandoned-work recovery, timeout/process-tree termination, atomic result commit, strict reconciliation, and scientific-integrity guards. No real-data experiment, 40-unit execution, production pilot, or protocol change was performed.

## Files inspected

- `src/execution/crash_safe.py`
- `experiments/run_experiments.py`
- `src/validation/strict_unit_validator.py`
- `src/validation/provenance.py`
- `src/evaluation/outer_test_guard.py`
- `src/evaluation/nested_cv.py`
- `tests/test_phase6c_crash_safe.py`
- `tests/test_phase6a_strict_resume.py`
- `tests/test_production_pilot_isolation.py`
- `configs/protocol_config.yaml`
- `experiments/expected_unit_manifest.csv`

Relevant source sections include lock and lifecycle implementation in `src/execution/crash_safe.py`, timeout/process handling and reconciliation in `experiments/run_experiments.py`, and strict scientific validation in `src/validation/strict_unit_validator.py`.

## Tests executed and exact results

- `python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_phase6a_strict_resume.py`
  - **47 passed**
- Combined bounded crash, strict-validation, timeout, and process-tree selection:
  - **53 passed, 6 deselected**
- Exact timeout/process-tree tests:
  - `test_real_sleeping_worker_is_terminated_within_short_timeout`
  - `test_real_process_tree_termination_with_psutil`
  - `test_real_process_tree_termination_with_windows_fallback`
  - **3 passed**
- No antivirus/security warning was triggered.
- No real-data workflow or expensive scientific workflow was executed.

## Locking safety findings

The implementation uses exclusive `open("x")` lock-file creation, and a live owner is protected by PID verification. Stale locks are recovered only after the existing record is validated and re-read as unchanged. Ambiguous JSON, PID verification failure, identity mismatch, and missing `psutil` all fail closed. Existing test coverage confirms duplicate acquisition rejection and live-owner protection.

Concrete risk: `UnitLock.release()` reads the lock record, checks owner/attempt/identity, and then unlinks the path without atomically verifying that the same lock record is still present. A stale-lock contender or an external actor could replace the lock after the checks and before `unlink()`, allowing the original owner to delete another attempt's lock. See `src/execution/crash_safe.py:181-205`. This is a check/unlink TOCTOU race.

## Crash recovery findings

The implementation defines `PENDING`, `RUNNING`, `COMPLETED`, `FAILED`, `TIMEOUT`, and `INTERRUPTED` in `src/execution/crash_safe.py:11`. Lifecycle updates are atomic JSON replacements and include attempt identity and timestamps. Normal unit execution sets `RUNNING`, then sets a terminal state only after strict result handling or a timeout/interruption/error path in `experiments/run_experiments.py:163-309`.

`PENDING` is supported but is not currently written by `run_unit`; actual execution begins directly in `RUNNING`. This is not a scientific-integrity failure, but PENDING state coverage is only helper-level, not runtime behavior.

Abandoned `RUNNING` records are detected using the recorded PID. A dead PID is classified recoverable, while live or ambiguous owners require manual recovery. The reconciliation report also detects orphan temporary files and preserves them; it does not delete them. Lifecycle state alone is not used as completion evidence: reconciliation requires strict payload validation.

## Timeout and process-tree findings

The protocol timeout is implemented with `multiprocessing` spawn mode, an elapsed-time check, process-tree termination, `join()`, and a fallback `kill()` plus join. See `experiments/run_experiments.py:447-490` and `_terminate_process_tree` at `341-378`.

Synthetic sleeping-worker and Windows process-tree tests passed. The implementation also waits for the multiprocessing process after termination before raising `_PilotTimeout`.

Risks:

- `_terminate_process_tree()` enters the `psutil` path and returns after the `psutil` branch, even if termination or descendant discovery fails. Access denied or another exception is swallowed; on Windows this may leave descendants alive, and the implementation will not automatically invoke the Windows Toolhelp fallback. This is a medium process-tree robustness risk.
- The Windows fallback uses `TerminateProcess` by parent mapping, but has no verification that every descendant exited and no explicit wait for all handles; the caller's process join provides partial verification only for the main worker process.
- Timeout cannot mark a strict result complete: `_PilotTimeout` sets lifecycle `TIMEOUT` and returns a timeout status, while strict reconciliation remains file/validator based.

## Atomic commit findings

Temporary result files are created in the destination directory with unique names, data is flushed and `fsync()`ed, then `os.replace()` performs the atomic replacement. The post-replacement result is strictly validated. Existing strictly valid results are preserved before commit. See `src/execution/crash_safe.py:82-105` and `experiments/run_experiments.py:237-268`.

Concrete risk: the valid-result precheck and `os.replace()` are not atomic against a concurrent replacement. If a valid result appears after the precheck but before replacement, `atomic_commit_or_preserve_valid()` can overwrite it. Normal unit locking makes the same process pair unlikely, but the implementation cannot independently prove no external or stale lock race. This is a concurrency-safety hole.

The general `atomic_commit_result()` helper is stronger: it checks `destination.exists()` immediately before replacement and refuses to replace an existing file. It does not strict-validate the existing file, but `atomic_commit_or_preserve_valid()` is the stricter run-unit commit path.

Orphan temporary files are detected and preserved; interrupted writes do not have the canonical destination name and are not reconciled as valid results.

## Reconciliation findings

Reconciliation calls `validate_strict_unit()` for every manifest identity and skips only a strictly valid result. Missing, invalid, failed, interrupted, and timed-out payloads remain retryable or manual-recovery cases. A live lock/lifecycle owner is escalated to manual recovery; unreadable locks are escalated; abandoned owners are retryable. Reconciliation reports orphan temporaries and does not delete artifacts.

Source: `experiments/run_experiments.py:873-958`.

Only strictly valid results increment `completed_valid`; lifecycle `COMPLETED` is not an independent completion criterion.

## Scientific integrity findings

Scientific protections are not weakened by the crash-safe layer:

- OuterTestVault denies access before authorization and permits materialization exactly once (`src/evaluation/outer_test_guard.py:8-43`). Nested CV authorizes it only after training-side finalization and serializes materialization/count evidence (`src/evaluation/nested_cv.py:866-871`, `1044-1052`).
- Strict validation checks dataset identity and approved SHA-256/file-size evidence (`src/validation/strict_unit_validator.py:137-174`).
- It checks the effective configuration fingerprint and approved population, budget, run count, CV folds, RF tree counts, exact-fit-cache setting, and `n_jobs=1` (`src/validation/strict_unit_validator.py:334-351`).
- It verifies seed derivation scheme/base/outer seeds and derived inner, MI, fitness, final, and optimizer-run seeds (`src/validation/strict_unit_validator.py:208-299`, `300-332`).
- It verifies split manifests and partition fingerprints, including outer/inner/fitness partition counts (`src/validation/strict_unit_validator.py:215-271`).
- It requires all eight methods and all seven required metric fields (`src/validation/strict_unit_validator.py:272-299`).
- It requires `complete=true`, no failed/status/error indicators, canonical identity/path, and strict OuterTestVault evidence (`src/validation/strict_unit_validator.py:95-137`, `354-364`).

Synthetic commits bypass strict validation in `run_unit()` and are therefore not suitable as scientific production outputs. Normal real-data commits invoke strict validation. This is appropriate for synthetic-only test execution.

## Critical/high/medium/low risks

### Critical

- None identified.

### High

- `UnitLock.release()` can delete a lock belonging to another attempt because unlink is not tied atomically to the verified lock record.
- `atomic_commit_or_preserve_valid()` can overwrite a result that becomes strictly valid after the valid-result precheck because precheck and `os.replace()` are not an atomic transaction.

### Medium

- `_terminate_process_tree()` may swallow `psutil` AccessDenied/termination failures and not fall back to the Windows Toolhelp implementation.
- PENDING runtime adoption is absent; execution moves directly to RUNNING. This is limited to lifecycle observability and does not create scientific completion.
- Reconciliation may classify stale lock owners as stale based on PID, while PID reuse is only conservatively handled by fail-open-to-live or fail-safe ambiguity depending on `psutil` status.

### Low

- Synthetic commit mode writes a synthetic atomic temp and does not fsync the destination directory. It is not used for scientific real-data result publication.
- On Windows, directory fsync is intentionally skipped in `fsync_directory()`; Windows atomic replacement durability relies on the file-stream fsync plus `os.replace()`.

## Known limitations

- Strict split reconstruction is explicitly limited to materialized split manifests and indices/groups; it does not independently rebuild every split.
- Strict seed validation explicitly documents stage-specific seed inputs that are not recorded by the implementation.
- The audit did not execute real datasets or real optimization.
- The audit did not execute a full repository-wide test suite.
- A repository-wide clean/dirty status is expected to contain prior unrelated changes; the audit did not modify or revert them.

## Git working-tree status

Initial and final status showed the repository dirty before and after the audit, including modified experiment/evaluation/feature-selection/test files and pre-existing Phase reports, pilot-run directories, reconciliation artifacts, and untracked Phase 6C source/test files. The audit did not create or modify implementation or test source, and no implementation files were changed during this task.

Final status remains:

- Modified tracked files under `experiments/`, `src/evaluation/`, `src/feature_selection/`, and `tests/`.
- Untracked reports, pilot-run directories, reconciliation data, and Phase 6C source/test files.
- The expected final audit report is newly created as a deliverable.

The diff/stat visible at audit completion was unchanged from the initial audit view apart from creation of this report.

## Explicit verdict

**FAIL**

The Phase 6C source contains two concrete concurrency safety defects affecting lock ownership and valid-result overwrite prevention. Existing tests validate common cases but do not exercise the race windows. Timeout/process-tree behavior is robust in the bounded synthetic tests, but the Windows `psutil` access-denied path needs stronger failure handling. Therefore, this audit does not authorize Phase 7, production execution, or the 40-unit experiment.
