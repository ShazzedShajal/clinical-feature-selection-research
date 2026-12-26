# Phase 6C - Crash-Safe Execution and Recovery Foundation

## Scope

Phase 6C adds lifecycle metadata, per-unit leases, per-unit timeout handling,
atomic result commits, and reconcile-only restart inspection for the canonical
40-unit manifest. It does not execute a production pilot or any real-data unit.

## Changed files

- `src/execution/crash_safe.py`: lifecycle, lock, stale-lock, heartbeat, atomic
  JSON, atomic result commit, abandoned-RUNNING, and orphan-temp helpers.
- `src/execution/__init__.py`: crash-safe execution package exports.
- `experiments/run_experiments.py`: integrates lifecycle/lock acquisition,
  per-unit timeout, strict-completion gates, atomic commit, reconcile-only mode,
  and serial unit timeout configuration.
- `tests/test_phase6c_crash_safe.py`: synthetic crash-safety and reconciliation tests.
- `experiments/reconciliation_6c.json`: reconcile-only report generated during
  verification.
- `PHASE_6C_CRASH_SAFE_EXECUTION_REPORT.md`: this report.

No dataset, protocol configuration, or `experiments/expected_unit_manifest.csv`
was changed.

## Lifecycle design

Canonical units use the identity
`(experiment, dataset, repeat, fold, alpha)`. Lifecycle records are stored separately
under `experiments/lifecycle/` and support `PENDING`, `RUNNING`, `COMPLETED`,
`FAILED`, `TIMEOUT`, and `INTERRUPTED`.

Each record contains unit identity, state, start timestamp, heartbeat timestamp,
last heartbeat timestamp, end timestamp where applicable, process ID, attempt
number and attempt identity, and failure/timeout reason. Lifecycle JSON writes
use destination-local temporary files, flush, `fsync`, and atomic replacement.
A RUNNING unit receives periodic heartbeat updates while executing.

Lifecycle state is never authoritative for scientific completion. Only
`validate_strict_unit` may accept a completed canonical result.

## Lock and stale-lock recovery

Each canonical unit has a lock under `experiments/locks/`. Lock files are created
with atomic exclusive creation and record owner PID, attempt identity, unit
identity, and acquisition timestamp.

Lock acquisition checks existing owners by process identity. A live owner is
never displaced. Stale locks are recovered only after the process is verified
dead or zombie. `psutil` availability and access errors fail closed. Invalid JSON,
identity mismatch, unknown PID, or ambiguous process verification require manual
recovery. Lock files are released only after verifying owner PID, attempt identity,
and unit identity, preventing accidental deletion by another runner.

## Per-unit timeout

The general protocol runner has `--unit-timeout-minutes`, defaulting to
`--max-minutes`. It reuses the existing spawned-process `_run_protocol_with_timeout`
implementation and `_terminate_process_tree` process-tree termination function.
At timeout, the worker process tree is terminated, the process is joined, and
TIMEOUT lifecycle state and the worker PID/reason are recorded.

The existing production-pilot timeout behavior remains unchanged and isolated.
Timeout and failed execution do not commit a valid completed result.

## Windows process-tree termination evidence

The existing real Windows process-tree tests pass for both `psutil` and the
Windows fallback path. Focused verification confirmed parent and child process
termination and no orphan child process for the tested worker trees.

## Atomic commit design

Canonical result commits write a unique temporary file in the destination
directory, flush and `fsync` the stream, atomically replace the destination, and
`fsync` the destination directory where supported. Existing strictly valid
results are tested before commit and are never replaced.

After commit, the Phase 6A/6B strict validator decides whether lifecycle may
transition to COMPLETED. A strict-validation failure leaves the unit FAILED and
the scientific result retryable. Partial `.tmp` artifacts remain identifiable and
are never interpreted as completed results.

## Restart and reconciliation

`--reconcile-only` reads the exact 40-row manifest and checks every canonical
path with the strict validator. It skips only strictly valid units, marks missing
or invalid units retryable subject to lock checks, detects abandoned RUNNING
records, and inventories orphan temporary artifacts.

No lifecycle, lock, or temporary artifact is silently deleted. Live owners and
ambiguous records are classified for manual recovery. The reconcile-only report
is written to `experiments/reconciliation_6c.json`.

Verification reconciliation result:

- Manifest units: 40
- Strictly valid completed units: 0
- Retryable units: 40
- Manual-recovery units: 0
- Orphan temporary artifacts: 0

This report reflects the current repository state and does not launch execution.

## Test results

- Focused Phase 6A/6B: `30 passed`.
- Focused Phase 6C: `17 passed`.
- Windows process-tree timeout tests: `3 passed`.
- Synthetic dispatch compatibility: `1 passed`.
- Full suite: `126 passed`, `3 warnings`.
- Python compilation: passed.
- Protocol configuration validation: passed.
- `git diff --check`: passed.

The three warnings are existing numerical warnings from
`test_no_leakage.py`.

## Resource usage

No production-scale memory or runtime measurement was added. Tests used temporary
directories and synthetic fixtures only. Execution remained serial and no parallel
worker suite was launched.

## Git status and diff summary

Final status contains the pre-existing modified and untracked files plus the
Phase 6C implementation and report. The reconciliation report is newly
untracked. Phase 6C source changes are in `experiments/run_experiments.py`,
`src/execution/crash_safe.py`, `src/execution/__init__.py`, and
`tests/test_phase6c_crash_safe.py`.

The pre-existing worktree modifications and untracked artifacts were preserved.

## Known limitations

- Stale-lock recovery depends on a reliable local process-existence check. If
  process state cannot be verified, the lock remains protected and manual
  recovery is required.
- PID reuse cannot be distinguished from the original owner once a process
  appears live; such locks are therefore fail-closed rather than displaced.
- The reconciliation report inventory is not an implementation claim for
  successful real-unit completion.
- Independent Cleveland official provenance remains outside this phase.

## Final confirmation

- No real-data unit was launched.
- No production pilot was launched.
- The full 40-unit experiment was not launched.
- No dataset was modified.
- No scientific parameter was changed.
- `experiments/expected_unit_manifest.csv` was not modified.
- Existing strict Phase 6A/6B validation remains authoritative.
