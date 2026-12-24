# Phase 3.1 Final Runner-Level Closure and Experiment Readiness Report

**Date:** 2026-12-21

**Status:** Engineering verification report; no full real-data experiments or research performance results were generated.

## Executive verdict

**NOT READY — REMAINING BLOCKERS LISTED**

The targeted runner/preflight/RF-role work completed substantially, but the project is not ready for full research experiment authorization. Remaining blockers are primarily reporting completeness, sensitivity integration, exact runner split-seed coupling, and end-to-end real-data protocol orchestration.

## Blocker-by-blocker table

| Original blocker | Implementation or verification performed | Test evidence | Final status |
|---|---|---|---|
| Diabetes nested split feasibility | Repeat-aware 5×2 outer, 3 inner, 3 fitness preflight implemented and executed against 520-row Diabetes file using exact predictor-tuple groups. | 5 folds in repeat 0 and repeat 1 reported feasible; 251 groups; 520 rows. | Closed for configured nominal preflight; actual runner unit integration should be retained as a gate |
| Cleveland official-data integration | Official UCI 45 archive preflight and nested 5×2/3/3 preflight implemented; runner calls official source preflight and nested preflight. | Cleveland nested preflight 10 folds feasible in direct execution. | Closed for in-memory official source/preflight; actual preprocessing is still not fully protocol-lock verified |
| RF role consistency | Protocol nested code accepts inner/final RF tree counts; runner validates fitness RF=50 and inner/final=300. | RF-role tests pass. | Closed |
| Outer rerun/accounting | Protocol workflow records final-run accounting and final run tie-break; outer-test placement remains in protocol code. | Synthetic protocol smoke passes. | Partial: optimizer search is not mocked in a runner-level real-partition test |
| Reporting | Protocol unit schema and `analyze.py` synthetic serialization/analysis smoke added; incomplete-unit guard improved. | Synthetic protocol serialization/analysis test passes; 40-test suite pass. | Partial: full primary/sensitivity method family and incomplete-unit reporting not fully verified |
| Real-data engineering smoke | Official Cleveland and Diabetes preflights execute; Diabetes/Cleveland split/preprocessing helpers execute. | 40 tests pass, plus direct preflight executions. | Partial: no actual runner unit end-to-end on real partitions |

## Files changed during Phase 3.1

- `src/preflight.py`
- `experiments/run_experiments.py`
- `src/evaluation/nested_cv.py`
- `src/models/factory.py`
- `tests/test_preflight.py`
- `tests/test_no_leakage.py`
- `test_report.md`
- `progress.md`

## Diabetes repeat-aware preflight

Direct execution:

- rows: 520;
- provisional predictor-vector groups: 251;
- outer repeats: 2;
- folds per repeat: 5;
- repeat 0: all 5 outer folds and nested checks feasible;
- repeat 1: all 5 outer folds and nested checks feasible;
- no implementation of ordinary row-level fallback.

The exact seed coupling for inner/fitness partitions in preflight should remain a release gate when runner units are executed.

## Cleveland preflight

Direct official archive preflight:

- 303 rows;
- num 0/1/2/3/4: 164/55/36/35/13;
- binary 0/1: 164/139;
- ca missing: 4;
- thal missing: 2;
- missing overlap: 0;
- complete-case n: 297;
- nested 10-fold Cleveland preflight feasible in direct execution.

## RF roles

Runner validates:

- fitness RF: 50;
- inner-validation RF: 300;
- final RF: 300.

Protocol nested code receives inner/final tree settings.

## Tests

Complete suite:

- 40 passed;
- 0 failed;
- 1 plotting warning;
- runtime approximately 104.85 seconds.

The repeat-aware/preflight tests and protocol nested tests passed.

## Remaining blockers

1. `analyze.py` is not fully demonstrated across 5×2 primary and both sensitivity alphas with all expected protocol methods.
2. Real-data runner unit end-to-end smoke is not demonstrated.
3. Inner/fitness split seed identity should be compared exactly between runner and preflight for every repeat/fold.
4. Cleveland actual fold-local preprocessing and MI eligibility on the runner path require more end-to-end evidence.
5. Complete protocol reporting/schema for failed/incomplete units and sensitivity units should be locked.
6. Outer rerun/final run accounting needs runner-level mocked-optimizer evidence on real partitions.

## Full research experiment authorization

No full real-data optimizer experiment or sensitivity experiment was run.

No verdict should be considered READY for full research experiment authorization.
