# Phase 2 Runtime Validation Report

**Verdict: VALIDATION PASSED**

## Scope

Phase 2 inspected the Phase 1 runtime instrumentation, pilot isolation, timeout
implementation, configuration, and tests. The research protocol and production
manifests were not modified.

## Test results

- Targeted instrumentation and pilot tests: **34 passed**
- Full suite: **74 passed, 3 warnings**
- Python compilation: passed
- The warnings were existing NumPy degrees-of-freedom warnings in
  `test_no_leakage.py` / `src/evaluation/stats.py`.

## Process termination

The implementation now verifies and terminates a real parent process and real
child process with both:

- the psutil-enabled path; and
- the Windows fallback path when psutil import is unavailable.

Both real process-tree regression tests passed. After termination, neither the
parent PID nor descendant PID remained as a running process. The psutil branch
terminates descendants before the parent and kills any descendants or parent
that remain alive. The Windows fallback also enumerates descendants from the
Windows process snapshot and terminates them before the parent.

## Short CLI timeout smoke test

The following actual CLI mode was run with a deliberately short 0.00208333-minute
(0.125-second) timeout:

```text
--production-pilot --exp primary --pipeline protocol
--dataset early_diabetes_uci_529 --repeat 0 --fold 0 --n-jobs 1
--max-minutes 0.0020833333333333333
```

Results:

- Status: `TIMEOUT`
- Worker elapsed: `0.1264283999989857` seconds
- Pilot wall runtime: `4.412442799999553` seconds
- Worker PID: `22316`
- Unit `complete=false`
- Pilot report `complete=false`
- No remaining Python process was observed after termination.
- Pilot artifacts were isolated under
  `experiments/pilot_runs/phase2_cli_smoke_20261225`.
- The production manifest, expected-unit manifest, protocol configuration,
  production result directory, and existing production pilot directory were
  unchanged.

## Instrumentation checks

Unit and integration tests verify the implementation:

- candidate requests equal unique evaluations plus cache hits;
- unique evaluations have one candidate timing interval per evaluation;
- RF fit intervals correspond to the actual `n_classifier_fits`;
- RF fit and candidate elapsed totals are non-negative;
- monotonic timeline intervals are internally ordered;
- executable, production-config, dataset, and seed identity evidence is written;
- worker PID and executable hash are written to timeout and successful records;
- stage timeline records use monotonic elapsed time.

Missing measurements are not interpreted as zero in timeout artifacts.

## Candidate/fit measurements

No completed protocol result was produced by the intentionally short timeout,
so candidate requests, cache hits, actual RF fits, RF fit time, optimizer
runtime, and stage runtime are not claimed for that smoke run.

## Verdict

Runtime instrumentation and Windows process termination validation passed.
