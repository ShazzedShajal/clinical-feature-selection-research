# Phase 7E - Pilot Execution Blocker Remediation

Check timestamp: 2026-12-25 23:55:30 UTC+06:00

## 1. Working-tree classification

The working tree remains dirty; no reset, stash, cleanup, or overwrite was performed.

### Required implementation changes

- `experiments/run_experiments.py`
  - Contains crash-safe execution, isolated pilot, timeout, process-tree termination, strict commit support, reconciliation, and the Phase 7E isolated strict-validation gate.
- `src/evaluation/nested_cv.py`
  - Contains runtime timeline/durable diagnostics and protocol execution instrumentation.
- `src/feature_selection/fitness.py`
  - Adds fitness/evaluator accounting and exact-fit-cache/n_jobs handling.
- `src/feature_selection/optimizers.py`
  - Adds optimizer accounting and runtime fit/candidate diagnostics.
- `src/execution/` and `src/validation/`
  - Untracked implementation modules for crash-safe locking/commit and strict/provenance validation. These are required supporting implementations for the current runner.

### Test-only changes

- `tests/test_production_pilot_isolation.py`
  - Adds pilot isolation, strict-result, timeout, process-termination, and diagnostics regressions.
- `tests/test_no_leakage.py`
  - Small protocol/no-leakage adjustment.
- `tests/test_optimizers.py`
  - Optimizer accounting and behavior tests.
- `tests/test_phase6a_strict_resume.py`
  - Untracked strict-resume tests.
- `tests/test_phase6c_crash_safe.py`
  - Untracked crash-safe lock/commit tests.

### Documentation/report

- `CHANGELOG.md`
- `PHASE_2_RUNTIME_VALIDATION_REPORT.md`
- `PHASE_3_*REPORT.md` and later phase reports
- `PHASE_7A_PRODUCTION_READINESS_AUDIT_REPORT.md`
- `PHASE_7B_RECONCILIATION_WINDOWS_SAFETY_REPORT.md`
- `PHASE_7C_SINGLE_UNIT_FEASIBILITY_PLAN.md`
- `PHASE_7D_FINAL_PILOT_PREEXECUTION_REPORT.md`
- `PILOT_TIMEOUT_FORENSIC_REPORT.md`
- `RESUMABLE_EXECUTION_ARCHITECTURE_AUDIT.md`
- `RUNTIME_INSTRUMENTATION_IMPLEMENTATION_REPORT.md`
- `TIMEOUT_AND_RUNTIME_ENGINEERING_AUDIT.md`

### Generated artifact

- `experiments/pilot_runs/` historical pilot logs, reports, result copies, progress, RSS, and diagnostics.
- `experiments/reconciliation_6c.json`
- `experiments/results_raw_synthetic/` is not an untracked top-level change listed by Git status.
- `experiments/run_phase4_rf_benchmark.py`
- `experiments/pilot/` and `experiments/configs/` existing or generated supporting artifacts may be present in the working tree, but were not modified or deleted during Phase 7E.

No unrelated or unexplained source change was identified.

The implementation is internally consistent with the protocol constants and the strict validator, and the current working tree is deterministically testable. It is not reproducible from the recorded commit alone unless the dirty implementation is preserved or a clean commit is created, so the dirty-tree risk remains a pre-execution caution rather than a pilot science-parameter blocker.

## 2. Strict validation changes

A small helper was added to `experiments/run_experiments.py`:

- `_validate_isolated_pilot_result(...)`
- It calls the existing `validate_strict_unit` with the exact pilot identity and repository root.
- It intentionally does not pass `results_root`, because the result is isolated under `experiments/pilot_runs/...` rather than under canonical production `experiments/results_raw/...`.

In the production-pilot success path, the result is now strictly validated after atomic isolation writes but before the report is marked `COMPLETE`.

On validation failure:

- The report status becomes `VALIDATION_FAILED`.
- `complete=false`.
- The isolated result is rewritten to `status=failed`, `complete=false`, with the strict-validation reasons and error.
- The report, result, progress, RSS, pilot config, logs, and diagnostics are preserved in the isolated output directory.
- No canonical result or canonical manifest is written.
- `run_production_pilot()` returns `validation_failed` rather than `ok`.

The existing strict validator was not weakened or duplicated.

## 3. New regression tests

The pilot isolation test module now verifies:

- Valid isolated strict result.
- Missing required fields.
- Incorrect unit identity.
- Missing methods.
- Missing optimizer-run accounting.
- Invalid `complete` state.
- Validation failure report/result behavior while preserving isolated artifacts.
- Existing success reporting only after a valid strict validation response.

The Windows fallback identity check was also corrected to compare process creation time only. A process may acquire changing exit/user/kernel timestamps after termination, but its creation time remains stable.

## 4. Test results

- Bounded pilot suite: `20 passed`.
- Windows fallback regression: `1 passed`.
- Full suite: `184 passed, 3 warnings`.
- No real-data runner, pilot, canonical unit, or 40-unit command was executed.

The full-suite warnings are existing statistical degrees-of-freedom and scalar invalid-value warnings in protocol serialization tests.

## 5. Resource safety assessment

Phase 7D measurements remain:

- Physical RAM: `8435576832` bytes, approximately `7.86 GiB`.
- Free physical RAM: `399609856` bytes, approximately `381 MiB`.
- Used visible RAM: approximately `8035966976` bytes, `95.2%`.
- Free project-drive disk: approximately `76.98 GiB`.
- CPU: Intel Core i3-8145U at 2.10 GHz, 4 logical processors.

The 381 MiB measurement is an instantaneous free-memory value, not evidence of a safe pilot allowance. It is close to active process pressure and leaves no confidence margin for the worker tree, Python/scientific stack, OS cache reclamation, or an unexpectedly higher full-unit peak.

The historical pilot peak RSS of `312.2109375 MiB` was observed during a `240-minute` incomplete timeout run. It is partial-pilot evidence, not a successful full-unit bound.

### Practical manual pre-run check

Before any future authorization and preflight:

1. Close or suspend unnecessary user applications.
2. Open Task Manager and inspect `Memory > In use` and `Available`.
3. Confirm available RAM rather than merely checking the taskbar or free disk.
4. Use repeated Windows Resource Monitor samples for at least 5 minutes.
5. Confirm no Python, optimizer, experiment, or other heavy scientific process is active.
6. Stop and report if available RAM falls sharply or frequently.
7. Do not launch if memory availability is uncertain.

### Conservative reserve

Using actual measurements, retain at least `2 GiB` available RAM immediately before execution and a `4 GiB` peak-RSS headroom target relative to the 381 MiB instant baseline. This is a conservative operational reserve, not a measured full-pilot requirement.

Available RAM and RSS are different quantities:

- Available RAM is system-wide memory capacity immediately before launch.
- RSS is process memory used by one process or process tree.
- Historical partial-pilot RSS cannot establish a safe full-pilot available-RAM threshold.

Disk capacity is sufficient; disk sufficiency does not make memory sufficient.

## 6. Scientific protocol integrity

Verified unchanged against Git:

- `configs/protocol_config.yaml`
- `experiments/expected_unit_manifest.csv`

Verified constants:

- Alpha primary: `0.95`
- All eight methods: `ALL`, `MI`, `BPSO`, `BGWO`, `BGA`, `MI+BPSO`, `MI+BGWO`, `MI+BGA`
- Population: `20`
- Candidate budget: `300`
- Optimizer runs: `3`
- Fitness CV: `3`
- Inner CV: `3`
- RF trees: fitness `300`, inner validation `300`, final `300`
- Outer CV: `5` folds x `2` repeats
- `n_jobs=1`
- `exact_fit_cache=false`
- Manifest row count: `40`

The real diabetes dataset hash and size remain:

- SHA-256: `7889D9D0BEB7DD1CCC58DA99F72763F16AFB259B5DBBAA086F8195366FF66137`
- Size: `34682` bytes

Git reports no diff for protocol config or expected manifest.

## 7. Remaining risks

- The working tree is dirty, including the runner and nested-CV implementation. A clean commit or explicitly preserved working-copy source state is required before treating execution as fully reproducible.
- The 381 MiB free-RAM measurement provides no safe-margin evidence.
- Full-unit peak RSS and runtime remain unbounded by the historical incomplete pilot.
- Strict isolated validation gates success, but no real-data pilot result has yet demonstrated strict acceptance.
- Final resource preflight must be repeated immediately before any explicit authorization.

## 8. Verdict

**READY FOR FINAL PREFLIGHT**

The three Phase 7D blocker categories have been addressed to the extent possible without executing or authorizing a pilot:

1. The dirty tree was classified; required implementation changes were identified and remain preserved.
2. The isolated success path now requires existing strict-validator success before reporting completion.
3. The resource reserve and manual pre-run procedure are documented.

This verdict does not make the machine ready for execution. It means the implementation and safety evidence are ready for a separate final preflight. The pilot remains blocked until explicit user authorization and a fresh resource check show adequate memory.

**NO EXPERIMENT WAS EXECUTED.**
