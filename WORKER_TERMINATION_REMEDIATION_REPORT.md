# Worker Termination Remediation Report

## Verdict

**FIXED_AND_VALIDATED**

This verdict is supported by deterministic lifecycle tests, 200 passing repository
tests, process-tree child tests, and synthetic end-to-end lifecycle tests. A five-hour
production experiment was not executed.

## Files changed

- [experiments/run_experiments.py](experiments/run_experiments.py)
- [tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py)

## Technical fix

Added:

- `_close_worker_ipc()` for idempotent queue closure and feeder-thread handling.
- `_join_worker_verified()` for join, process-handle reaping, terminate fallback,
  kill fallback, and final liveness verification.
- `_cleanup_worker()` for repeated, fail-closed cleanup of process trees and IPC.
- Verified normal completion, timeout, exception, and `KeyboardInterrupt` cleanup in
  `_run_protocol_with_timeout()`.
- POSIX graceful SIGTERM first, followed by SIGKILL when needed.
- Explicit worker process close only after verification.

The timeout path now:

1. Terminates descendants and the worker tree.
2. Joins and verifies the multiprocessing process handle.
3. Uses terminate and kill fallbacks only if the handle remains alive.
4. Raises `_PilotTimeout` only after verified cleanup.
5. Raises `_UnsafeProcessTermination` when verification or cleanup fails.
6. Preserves timeout diagnostics and closes queue/process resources.

The parent interruption path terminates and verifies the worker before re-raising
`KeyboardInterrupt`. Ordinary exceptions and cleanup failures are also explicit
and auditable.

Unit locks remain retained when `_UnsafeProcessTermination` or heartbeat cleanup
failure occurs. They are released only after the heartbeat stops and no owned worker
is known to remain alive.

## Recovery policy

No durable partial-unit recovery was added. Completed logs and counters are diagnostic
only. Unit 2 and every interrupted/unsafe unit restart from the beginning. No
outer-test result or OuterTestVault state is reused.

## Protocol invariance

The protocol/configuration sources and source tree were not modified. Git diff showed
only [experiments/run_experiments.py](experiments/run_experiments.py) and
[tests/test_phase6c_crash_safe.py](tests/test_phase6c_crash_safe.py) changed.

The immutable protocol values remain in [configs/protocol_config.yaml](configs/protocol_config.yaml):

- 5 outer folds x 2 repeats
- 3 inner folds
- 3 fitness folds
- population 20
- candidate budget 300
- 3 optimizer runs
- 300 RF trees for all three model roles
- primary alpha 0.95, sensitivity 0.90 and 0.98
- `exact_fit_cache=False`
- `n_jobs=1`

SHA-256 of `configs/protocol_config.yaml` at validation: `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`.

No OuterTestVault access or production experiment execution was performed.

## Git state

- Repository HEAD before final reports: `738c9b368396f1de124cf773539d938219167077`
- Changes are currently uncommitted.
