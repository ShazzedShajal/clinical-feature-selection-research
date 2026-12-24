# Production Pilot Timeout Fix Report

## Verdict

**PASS**

The isolated production pilot now enforces an actual wall-clock timeout using a
separate protocol worker process on Windows and records timeout status without
marking the unit complete.

No actual pilot or experiment was executed.

## Files changed

- [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py)
  - Added timeout validation.
  - Added a Windows-compatible spawned protocol worker.
  - Added elapsed wall-clock enforcement.
  - Added process-tree termination with Windows fallback.
  - Added timeout result/report/status handling.
  - Passed `--max-minutes` into isolated pilot execution.
- [tests/test_production_pilot_isolation.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_production_pilot_isolation.py)
  - Added timeout status, no-false-completion, process termination, invalid
    timeout, and production-file isolation coverage.

No scientific methodology or production configuration was changed.

## Timeout implementation

Pilot mode validates `--max-minutes` as a positive, finite number before
creating any pilot artifact.

The protocol is executed in a `multiprocessing` spawned child process.
The parent:

1. Starts the protocol child.
2. Streams protocol progress from a multiprocessing queue.
3. Checks elapsed wall time on 50 ms polling intervals.
4. When the deadline is reached, terminates the child and any discovered
   descendants.
5. Raises `_PilotTimeout` with elapsed and configured runtime.
6. Writes atomic `TIMEOUT` report and `complete: false` result records.
7. Preserves the isolated config, progress, RSS, and log artifacts.

Process termination first uses `psutil` process-tree operations when available.
On Windows without `psutil`, it uses `OpenProcess` and `TerminateProcess`.
On non-Windows systems, it uses the process PID termination fallback.

The timeout deadline applies to the protocol worker itself. The overall pilot
wall runtime and protocol elapsed runtime are also recorded.

## Timeout artifacts

On timeout:

- `PILOT_REPORT.json` has `status: "TIMEOUT"` and `complete: false`.
- `r<repeat>_f<fold>.json` has `status: "timeout"` and `complete: false`.
- The timeout text and elapsed/runtime values are recorded.
- `progress.jsonl`, `rss_samples.jsonl`, `pilot_config.json`, and the unit log
  remain in the isolated output directory.
- The production manifest and `results_raw` directories are not touched.

## Test results

Focused:

```text
python -m pytest -q tests/test_production_pilot_isolation.py tests/test_phase2_integration.py
13 passed in 14.30s
```

Complete:

```text
python -m pytest -q
68 passed, 3 warnings in 367.44s
```

The warnings are existing NumPy degrees-of-freedom/runtime warnings in
[tests/test_no_leakage.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_no_leakage.py)
and [src/evaluation/stats.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/stats.py).

Additional Windows CLI check:

```text
--max-minutes 0
```

was rejected cleanly with:

```text
--max-minutes must be a positive finite number
```

No experiment or pilot was started.

## Production isolation verification

- Tests snapshot `experiments/experiment_manifest.csv`,
  `experiments/expected_unit_manifest.csv`, and production `results_raw`
  JSON files before and after mocked pilot execution.
- Timeout tests verify the snapshots remain unchanged.
- Pilot output is required to be outside all production locations.
- Existing target pilot results cannot be reused or overwritten.

## Remaining risks

- Process termination can depend on Windows security privileges or inaccessible
  descendants.
- A hard power loss or forced OS process termination remains unrecoverable and
  is recorded only as missing/incomplete state, not complete.
- RSS remains a working-set observation, not guaranteed physical peak memory.
- The protocol child uses `spawn`; startup overhead is part of pilot wall time.
