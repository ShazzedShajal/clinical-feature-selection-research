# Phase 7N - Timeout Forensic Audit and Automated Remediation

## 1. Executive verdict

**REMEDIATION_PASS_WITH_LIMITATIONS**

The timeout was caused by incomplete timeout observability combined with a 110-minute limit that was materially shorter than actual full-unit evidence. The real unit did not create a result and was safely terminated. Remediation now preserves atomic progress, resource telemetry, durable candidate accounting, and timeout snapshots for future authorized executions.

No real-data retry was performed.

## 2. Root cause

### Verified root causes

1. The production timeout was 110 minutes.
2. The target worker reached the timeout and was terminated.
3. The target lifecycle was recorded as `TIMEOUT`.
4. The target lock was released.
5. Worker PID `16760` and lock owner PID `13680` are no longer alive.
6. No canonical target result exists.
7. The target did not pass strict validation.

### Verified observability defects

1. The normal production `run_unit()` path did not supply `runtime_context["diagnostics_path"]`, so `_DurableDiagnostics` was not created.
2. Progress messages were held in an in-memory list and only written to the unit log at a terminal path.
3. On timeout, the log was replaced with only the traceback, not the last execution stage.
4. Resource telemetry was not persisted every few seconds.
5. The timeout did not preserve a structured candidate/RF snapshot.
6. The timeout supervisor had verified process-tree termination, but the produced timeout evidence did not retain process RSS or available-RAM history.

### Incomplete evidence

The actual target's last completed execution stage cannot be reconstructed because no target progress JSONL or runtime diagnostics file was created during the attempt. It is therefore not verified whether the timeout occurred during inner preprocessing, MI, optimizer evaluation, finalization, or outer-test evaluation.

The target attempt's lifecycle only records its final `TIMEOUT` state and worker PID.

### Runtime hypothesis supported by evidence

Phase 7H isolated pilot evidence previously recorded approximately 4 hours 24 minutes for a complete Diabetes primary unit. That evidence is 264 minutes, exceeding the 110-minute timeout. The target timeout is consistent with an underestimated wall-time limit, not evidence of a scientific deadlock.

This remains a runtime hypothesis rather than a verified target-stage fact because the previous target did not retain stage-level logs.

## 3. Actual execution progress recovered

Recovered target evidence:

- Lifecycle state: `TIMEOUT`
- Worker PID: `16760`
- Lock owner PID: `13680`
- Lock released at: `2026-12-26T06:27:51Z`
- Runtime: `6600.659` seconds
- Canonical result: absent
- Strict validation: failed due to missing canonical result
- No candidate/RF accounting file was emitted
- No target progress JSONL was emitted
- No target resource JSONL was emitted

No evidence establishes an exact last completed scientific stage.

## 4. RAM and CPU analysis

Pre-execution:

- Available RAM: 0.629 GiB
- Memory utilization: 92.0%
- CPU load: 45.0%

At timeout:

- Available RAM: 0.610 GiB
- CPU load: 27.8%
- Disk free: 77.150 GiB

Post-timeout:

- Available RAM: 0.924 GiB
- Memory utilization: 88.2%
- CPU load: 41.1%

No OS memory-exhaustion event or live worker was observed after timeout.

The available-RAM measurements lack a pre-remediation 5-second worker-RSS timeline. The new telemetry closes that evidence gap for future authorized runs.

## 5. Engineering defects found

1. Windows spawn/launcher guard was incomplete.
2. Normal production runs did not set runtime diagnostic paths.
3. Progress logs were not persisted incrementally.
4. Candidate/RF counters were not persisted on timeout.
5. Worker and descendant RSS were not sampled periodically.
6. Timeout diagnostics did not embed durable counter snapshots.
7. The default timeout was 110 minutes despite prior full-unit evidence near 264 minutes.
8. The target timeout left no atomic stage progress.

The Windows launcher defect was separately remediated in the prior phase and reverified here.

## 6. Fixes implemented

### Atomic progress persistence

`run_unit()` now creates unit-specific:

- `<unit>.progress.jsonl`
- `<unit>.resources.jsonl`
- `<unit>.runtime_diagnostics.json`

Progress lines are written with an atomic replace-plus-fsync JSONL helper.

### Durable worker diagnostics

Normal production protocol runs now supply `runtime_context.diagnostics_path` to `_DurableDiagnostics()`.

Durable stages now include:

- inner preprocessing
- MI eligibility
- inner validation
- training-side feature selection
- outer-training MI eligibility
- outer-test evaluation

### Candidate/RF timeout accounting

Timeout exceptions now:

- read the durable diagnostics snapshot
- attach it to `_PilotTimeout`
- include it in lifecycle timeout reasons
- preserve candidate, unique, cache, RF-fit, and stage counters when available

### Periodic resource telemetry

The timeout supervisor samples every 5 seconds:

- elapsed time
- worker PID
- worker RSS
- descendant RSS
- available RAM
- memory utilization
- CPU utilization
- worker alive state

### Timeout default

The production default changed from 110 to 300 minutes. This is supported by prior observed 264-minute complete pilot evidence and provides 36 minutes of operational headroom. The `--unit-timeout-minutes` and `--max-minutes` options remain explicit overrides.

### Process isolation

Windows `freeze_support()` was retained in the production entry point. The synthetic spawn test passed with normal importable worker identity and no recursive bootstrap.

## 7. Changed files

- `experiments/run_experiments.py`
  - normalizable Windows entry guard
  - atomic progress JSONL writer
  - unit diagnostic paths
  - periodic resource sampling
  - timeout diagnostics attachment
  - 300-minute evidence-based default
- `src/evaluation/nested_cv.py`
  - additional durable stage completion snapshots
- `tests/test_production_pilot_isolation.py`
  - atomic progress append test
  - timeout durable diagnostics test
- `experiments/reconciliation_6c.json`
  - reconciliation evidence refresh
- `PHASE_7N_TIMEOUT_FORENSIC_AUTO_REMEDIATION_REPORT.md`
  - this report

No approved manifest or protocol YAML was changed.

## 8. Test results

### Focused timeout/lifecycle suite

`127 passed`

Covered:

- strict resume
- crash-safe lifecycle
- locks
- pilot isolation
- timeout process termination
- atomic progress persistence
- durable timeout diagnostics

### Windows synthetic spawn E2E

Passed:

- actual `_protocol_worker` spawned
- no recursive bootstrap
- worker completed
- atomic serialization succeeded
- strict synthetic fixture passed
- missing provenance was rejected
- lock acquired and released
- lifecycle cleanup completed
- no canonical real-data result was created

The reduced synthetic fixture worker elapsed 130.54 seconds.

### Full suite

`194 passed, 3 warnings`

Warnings are existing NumPy degrees-of-freedom/runtime warnings in `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`.

### Compile and patch checks

- Python compileall: passed
- `git diff --check`: passed
- Strict reconciliation: no valid target result
- Target canonical output: absent

## 9. Candidate/RF accounting improvements

Future interrupted or timed-out runs can now persist:

- candidate requests
- unique evaluations
- cache hits
- actual RF fits
- RF fit timing
- cache lookup timing
- fitness aggregation timing
- optimizer elapsed time
- last completed stage

These counters remain diagnostic evidence until strict validation establishes a completed result. They do not make partial results scientifically complete.

The previous timeout could not recover these counters because the normal run supplied no diagnostics path.

## 10. Full-unit runtime estimate

The best available measured evidence is the earlier Phase 7H Diabetes full-unit result:

- approximately 264 minutes

No target-stage timeline is available to improve the estimate. The 300-minute default is a controlled wall-time allowance, not a guarantee that every unit completes inside it.

Synthetic reduced-budget timing is not used to estimate scientific full-unit runtime.

## 11. Checkpoint/resume safety

The protocol is still monolithic inside an outer unit. The fixes provide interruption observability but do not add partial-unit scientific resumption.

A timed-out unit must be rerun from the beginning only after explicit authorization. Partial progress and diagnostics must not be spliced into a result.

## 12. Configuration hash comparison

Protocol YAML hash before and after remediation:

- `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`

Expected-unit manifest hash before and after remediation:

- `63d5f90fbf3baa1203aea8db0b5cd130471ed98cd8fcc958dfc24c5a0b4601c4`

Effective approved configuration fingerprint:

- `9178ebaba9789ba3ed6f53ed2f70282ec1cf4e49830101617474b0ae7ba8b1cc`

No scientific configuration or manifest change was made.

## 13. Production readiness check

- Target identity remains unchanged.
- Target lifecycle remains `TIMEOUT`.
- Target lock is released.
- Worker and lock owner PIDs are dead.
- Target canonical result remains absent.
- Exposed Phase 7H unit remains untouched.
- No duplicate target process is running.
- Strict validator remains active.
- Provenance implementation remains unchanged.
- `n_jobs=1`, 300-request budget, 300 RF trees, three optimizer runs, and all scientific invariants remain unchanged.
- No real-data unit was retried.

## 14. Remaining limitations

1. The previous timeout does not provide exact target-stage progress.
2. The 300-minute limit is evidence-based but not a guarantee.
3. Partial-unit checkpoint/resume remains unsafe and unsupported.
4. Low available RAM remains a possible future operational constraint.
5. The unrelated malformed sensitivity lock remains untouched.
6. Cleveland and Phase 7H artifact restrictions remain unchanged.

## 15. Final limitation and authorization boundary

The target unit remains unresolved. A real-data retry requires new explicit user authorization.

No real-data unit was executed during Phase 7N.
