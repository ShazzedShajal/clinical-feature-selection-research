# SECOND_UNIT_EXECUTION_AND_REMEDIATION_REPORT

## Summary

The second eligible real-data unit was not completed. It timed out after 110 minutes, no canonical result was created, strict validation could not pass, and no unit was retried or any additional real-data unit executed.

## Second-unit identity

- Experiment: `primary`
- Dataset: `early_diabetes_uci_529`
- Repeat: `0`
- Outer fold: `2`
- Alpha: `0.95`
- Canonical output: `experiments/results_raw/primary/early_diabetes_uci_529/r0_f2.json`

This is the second eligible identity after excluding the exposed Phase 7H unit.

## Previous launcher root cause

The previous launcher dynamically loaded `run_experiments.py` under a synthetic module name. Under Windows spawn, `_protocol_worker` had an invalid import/pickle identity and child bootstrap failed with:

- `_protocol_worker` could not be pickled
- import of module `main_production_runner` failed
- child process attempted to bootstrap before the parent finished

The actual production runner already had a top-level `if __name__ == "__main__": main()` guard, but it did not call `multiprocessing.freeze_support()` for normal Windows Python entry.

## Exact launcher code changes

The production runner was changed only to add:

```python
if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
```

No scientific configuration or method implementation was changed.

The real launcher used in this phase imported `experiments.run_experiments` normally and used `multiprocessing.freeze_support()` plus `if __name__ == "__main__"` in the launcher entry point. It called the existing `run_unit` API and existing `_protocol_worker`; it did not use a mocked launcher or mocked validator.

## Lock and lifecycle forensics

### Target unit

The target unit had no canonical result.

The previous target attempt used a valid released lock:

- Owner PID: `14412`
- State: dead
- Lifecycle: `FAILED`
- Recorded failure: Windows spawn bootstrap before worker start
- Outer test: no scientific worker completed and no result was materialized

The target was retried only once after synthetic and strict gates passed. It reached a new attempt, lifecycle `TIMEOUT`, worker PID `16760`, and safely released its lock:

- Lock owner PID: `13680`
- Lock state: released
- Lifecycle state: `TIMEOUT`
- Worker PID `16760`: not alive after timeout

### Malformed known lock

The unrelated known lock:

- `sens_alpha / early_diabetes_uci_529 / r0 / f2 / alpha 0.98`
- Recorded owner PID: `13428`
- Lifecycle: `FAILED`
- Owner PID: dead
- No live process or descendant was found

The exact lock bytes and lifecycle record were preserved as forensic copies. The original evidence was left untouched because the unit is unrelated and no existing safe recovery API established that modifying malformed evidence was required.

### Abandoned/running entries

The reconciliation entries for:

- `primary / early_diabetes_uci_529 / r0 / f1 / alpha 0.95`
- `primary / early_diabetes_uci_529 / r0 / f4 / alpha 0.95`
- `sens_alpha / early_diabetes_uci_529 / r0 / f2 / alpha 0.90`

recorded no live owner PIDs. Their lifecycle and lock evidence was preserved and not modified.

## Synthetic Windows E2E verification

A synthetic isolated temporary test used the actual `_protocol_worker`, `_run_protocol_with_timeout`, atomic writer, strict unit validator, lock, and lifecycle implementation.

Results:

- Windows spawn worker completed: passed
- Worker elapsed: `75.58610359999875` seconds
- Recursive bootstrap: absent
- Atomic serialization: passed
- Strict valid synthetic fixture: passed
- Missing seed provenance: rejected
- Lock acquisition and release: passed
- Lifecycle lock cleanup: passed
- Canonical real-data result created: no

The timeout and interruption behavior was covered by the existing focused suite. The synthetic test used reduced budgets only for its isolated fixture; no scientific configuration or approved manifest was changed.

## Test results

- Focused lifecycle/strict-validator/pilot-isolation suite: `125 passed`
- Full suite: `192 passed, 3 warnings`
- Compile and reconciliation checks: passed

The three warnings are existing NumPy degrees-of-freedom/runtime warnings in `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`.

## Real-data execution

- Start: `2026-12-26T10:37:50`
- End: `2026-12-26T12:27:51`
- Runtime: `6600.659` seconds, approximately `110` minutes
- Final runner status: `timeout`
- Final lifecycle state: `TIMEOUT`
- Strict validation: failed
- Canonical result: absent

## Resource measurements

Pre-real-execution:

- Available RAM: `0.629 GiB`
- Memory utilization: `92.0%`
- CPU load: `45.0%`
- Disk free: `77.201 GiB`

At timeout:

- Available RAM: `0.610 GiB`
- CPU load: `27.8%`
- Disk free: `77.150 GiB`

Post-timeout:

- Available RAM: `0.924 GiB`
- Memory utilization: `88.2%`
- CPU load: `41.1%`
- Disk free: `77.152 GiB`

No OS memory-exhaustion event or live worker corruption was observed.

## Candidate and RF accounting

No canonical result or runtime instrumentation was produced. Therefore:

- Candidate requests: unavailable
- Unique candidates: unavailable
- Cache hits: unavailable
- Actual RF fits: unavailable

No result was accepted or promoted to confirmatory evidence.

## Eight-method and provenance validation

Because the unit timed out before a result was committed:

- All eight methods: not validated
- Candidate accounting: not validated
- Optimizer run accounting: not validated
- Split provenance: not validated
- Seed provenance: not validated
- Dataset fingerprint: verified before execution
- Config fingerprint: verified before execution
- OuterTestVault materialization: no result evidence of any successful production materialization

The target unit did not reach outer-test result serialization.

## Strict reconciliation

After timeout:

- Completed valid: `0`
- Retryable: `39`
- Manual recovery: `1`
- Abandoned/running lifecycle reconciliation entries: `3`
- Orphan temporary files: `0`

The target is missing its canonical result and remains retryable in reconciliation; however, it was not retried.

## Phase 7H exclusion

The exposed unit was not rerun:

`primary / early_diabetes_uci_529 / repeat 0 / fold 0 / alpha 0.95`

No Phase 7H scientific result artifact or directory was accessed or modified.

## Remaining limitations

- The 110-minute timeout prevented a strict-valid real-data result.
- The target unit remains unresolved and should not be retried without a separate authorization.
- The unrelated malformed sensitivity lock remains untouched with exact forensic copies preserved.
- No remaining real-data unit was executed.
