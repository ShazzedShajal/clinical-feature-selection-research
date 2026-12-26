# Worker Termination Root-Cause Report

## Summary

The confirmed production failure is a worker lifecycle defect, not evidence that the
scientific protocol is at fault. The timeout path first used a process-tree verifier,
then used a separate two-second multiprocessing join and `process.is_alive()` check.
That path did not establish a platform-consistent multiprocessing reaped state,
did not provide enough kill fallback/reaping verification, and did not close the
worker queue/process handle safely on every path. It also lacked verified cleanup
for parent `KeyboardInterrupt` and ordinary exceptions.

## Exact lifecycle defect

At timeout, the old code:

1. Called `_terminate_process_tree(process.pid)`.
2. Called `process.join(timeout=2.0)`.
3. Called `process.kill()` and joined for another two seconds.
4. Raised `_UnsafeProcessTermination` when `process.is_alive()` remained true.

This is not an unsafe assumption by itself about tree termination, but it is an
unsafe architectural boundary: process-tree verification and multiprocessing handle
reaping were separate checks with only short joins. The final exception could therefore
be raised from a race or stale handle/reaping state rather than from a demonstrated
PID-reuse or descendant-liveness fact. The wrapper also used a kill request as a
success condition and did not close IPC resources or close the multiprocessing
process handle.

The POSIX native fallback sent SIGKILL directly instead of first attempting graceful
SIGTERM. The psutil path had graceful behavior, but the native fallback did not.
This difference is platform-sensitive and could cause unnecessary forced termination
on workers that could exit cleanly.

## Process ownership and start method

- `_run_protocol_with_timeout()` explicitly uses `multiprocessing.get_context("spawn")`.
- The parent owns one `multiprocessing.Process`.
- Workers are spawned in the Linux/Windows process-management environment.
- Worker descendants are possible and are tracked recursively.
- The unit lock belongs to the parent runner; its release is independent of worker
  cleanup in `run_unit()`.

## Colab/Linux considerations

The observed environment uses Linux process semantics. `/proc` identity is checked
from process state and start time, descendants are enumerated by task `children`,
and termination fallback is native only when psutil cannot safely provide verification.
Google Colab or hosted Linux supervision can introduce zombies, wrapper processes,
short PID lifecycle races, and process cleanup delays. The fix therefore requires:

- graceful SIGTERM first,
- SIGKILL fallback,
- repeat process-state verification,
- `/proc` or psutil identity verification,
- multiprocessing join and exit-state verification,
- explicit IPC closure,
- no lock release until worker and descendants are verified dead.

## Partial computation and recovery

The runtime diagnostic file records counters and the last completed stage, but it is
not an optimizer checkpoint, inner-fold replay plan, or OuterTestVault authorization
record. Cache contents and partial optimizer state exist only for the terminated
worker process. Completed stages can be used for evidence and diagnosis, but they
cannot be replayed as a completed result. Partial optimizer runs must not be
promoted to completed runs, and outer-test information must not be reused.

Therefore, Unit 2 must restart from the beginning after an unsafe or interrupted
run. No partial or resumed computation is implemented or authorized.
