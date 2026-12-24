# Final Pilot Isolation Code Review

## Verdict

**FAIL**

The exact-unit isolation and production-file protections are largely implemented
and the complete test suite passes, but the implementation does not enforce a
bounded pilot duration. It therefore does not fully satisfy the original
"one bounded, full-production-budget pilot" requirement.

## Review scope

Reviewed:

- [experiments/run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py)
- [src/evaluation/nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py)
- [tests/test_production_pilot_isolation.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_production_pilot_isolation.py)
- Complete tracked diff and repository status.

No experiment or pilot was executed. No source changes were made during this
review.

## Full test results

### Complete suite

Command:

```text
python -m pytest -q
```

Result:

```text
65 passed, 3 warnings in 194.69s
```

Warnings:

- Three pre-existing NumPy degrees-of-freedom/runtime warnings in
  `tests/test_no_leakage.py` / `src/evaluation/stats.py`.
- No test failures or collection errors.

### Configuration validation

Command:

```text
python .\experiments\run_experiments.py --validate-config --exp primary
```

Result:

```text
"validated": true
"execution_authorized": false
```

Validated values include:

- Candidate requests: `300`
- Population: `20`
- Optimizer runs: `3`
- Fitness folds: `3`
- Fitness RF trees: `300`
- Inner-validation RF trees: `300`
- Final RF trees: `300`
- Outer splits/repeats: `5` / `2`
- Inner folds: `3`
- Primary alpha: `0.95`

## Code-review findings

### Exact-unit selection

PASS:

- Pilot mode requires `--exp primary`, `--pipeline protocol`,
  `--n-jobs 1`, the Diabetes dataset, repeat, fold, and isolated output.
- It rejects synthetic mode and all real-data budget/run overrides.
- It validates repeat and fold against the approved primary configuration.
- It computes the matching Diabetes split list and filters to
  `(repeat, fold)`.
- It fails unless exactly one matching split exists.
- It calls `run_outer_fold_protocol()` once for that one split.
- The rest of the production unit enumerator is not reached in pilot mode.

The requested fold is selected exactly once; additional outer folds cannot be
enumerated or dispatched.

### Production manifest and result isolation

PASS:

- Pilot mode returns before constructing `experiments/results_raw`,
  `experiments/configs`, `experiments/logs`, or
  `experiments/experiment_manifest.csv`.
- It rejects output directories inside or equal to repository root,
  production result directories, logs, configs, or production manifest paths.
- It requires an empty output directory and refuses an existing target result.
- Pilot artifacts are written beneath the isolated output directory.
- The implementation does not read or append the production experiment
  manifest.
- It does not modify `expected_unit_manifest.csv`.
- Mocked pilot tests snapshot and verify production manifest and result files
  remain unchanged.

### Runtime measurement

PASS for outer-fold execution:

- `run_outer_fold_protocol()` starts `fold_t0` at entry and records elapsed time
  in `fold_runtime_s`.
- The isolated runner separately measures protocol wall time immediately around
  the call and records it in the pilot result/report.
- `PILOT_REPORT.json` contains both pilot wall runtime and outer-fold runtime.
- The protocol result no longer reports the former fixed `0.0` runtime.

The measurement begins after preflight/split lookup and dataset loading, and
ends after the protocol call returns. It covers the intended outer-fold
execution.

### RSS monitoring

PASS with platform caveat:

- The RSS monitor starts before protocol execution and samples every 250 ms.
- It records RSS samples, peak RSS, and final RSS.
- It writes samples to `rss_samples.jsonl` and the final peak to
  `PILOT_REPORT.json`.
- `psutil` is not in the declared dependencies, but the implementation includes
  a Windows `GetProcessMemoryInfo` fallback.

This is process working-set evidence, not a guarantee of physical-memory peak.

### Failure and interruption handling

PASS for caught exceptions and interruption:

- Protocol exceptions write `complete: false` plus failed status.
- `KeyboardInterrupt` writes `complete: false` plus interrupted status.
- RSS-monitor startup failures write a failed result/report.
- The result is atomic JSON via temporary-file replacement.
- A success record is marked complete only after the protocol returns.
- No failure or interruption record can satisfy `complete: true`.
- Hard process termination is not converted into completion; the previous report
  may remain `RUNNING` and the result remains missing/incomplete.

## Unresolved risks

1. **No enforced pilot duration.**
   The interface accepts `--max-minutes`, but pilot mode ignores it. A pilot can
   run indefinitely. This is the primary reason for the FAIL verdict.

2. **No external hard timeout.**
   Stopping a process is left to the shell/operator; interrupted status handling
   is catch-based and cannot cover a hard kill or power loss.

3. **RSS dependency fallback.**
   The fallback covers Windows, but `psutil` is not declared. RSS monitoring
   success is therefore less portable and should be verified on the exact runtime.

4. **Output directory race.**
   Empty-directory and existing-result checks are not atomic against concurrent
   creation. The normal operator workflow is single-process, but concurrent
   execution is not protected.

5. **CLI mode tests are indirect.**
   The test suite mocks `run_production_pilot()` dependencies and validates the
   isolated function. It does not launch `main()` and parse all CLI combinations.

## Production execution regression assessment

No production behavior regression was observed in the complete suite:

- Existing runner, protocol, leakage, preflight, optimizer, and reporting tests
  passed.
- The default production runner path remains separate from pilot mode.
- Runtime fields now use measured values instead of fixed placeholders.
- No scientific parameters or production configuration values were modified.

## Final verdict

**FAIL**

The implementation passes exact-unit selection, isolation, runtime, RSS, failure,
and suite checks. It must enforce a hard or bounded pilot wall time before a
bounded production-pilot command can be considered launch-ready.
