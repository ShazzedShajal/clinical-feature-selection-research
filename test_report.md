# Test report (Phase 4, gate G4)

## Phase 3.15 targeted evidence

- `tests/test_phase315_closure.py` and Phase 3.2 integration tests: 13 passed.
- Protocol serialization/analysis test passed after Phase 3.15 reconciliation
  changes.
- Complete suite: 62 passed, 0 failed, 3 warnings in 305.20 s. (Phase 4, gate G4)

## Phase 3.14

Targeted protocol integration:
**37 passed, 0 failed, 3 warnings** in 125.29 seconds.

Full suite: **56 passed, 0 failed, 3 warnings** in 125.56 seconds.

- Skipped: 0.
- Warnings: three degrees-of-freedom/Numpy scalar warnings in synthetic
  small-fold corrected resampled-t tests.
- Real-data smoke: rerun completed for Diabetes and Cleveland with all eight
  methods under explicitly reduced diagnostic settings.
- Approved 300-request 5×2 real-data units: not run.

## Phase 3.13

Targeted `tests/test_no_leakage.py`: **8 passed, 0 failed, 3 warnings** in
154.41 seconds.

Full suite: **56 passed, 0 failed, 3 warnings** in 161.12 seconds.

- Skipped: 0.
- Real-data smoke: Diabetes and Cleveland completed through the integrated
  protocol with reduced diagnostic workload; not a research experiment.
- The 3 warnings are synthetic small-fold statistical RuntimeWarnings and
  remain visible.

## Phase 3.12 rerun

Targeted: **14 passed, 0 failed, 3 warnings** in 155.25 seconds.

Full suite: **55 passed, 0 failed, 3 warnings** in 159.09 seconds.

- Skipped: 0.
- Network-dependent tests: no live acquisition.
- Synthetic and controlled fixture tests: included.
- Real-data research experiments: none run.
- The 3 warnings are synthetic small-fold statistical RuntimeWarnings and
  remain visible.

## Phase 3.11 rerun

Targeted: **20 passed, 0 failed, 3 warnings** in 149.30 seconds.

Full suite: **54 passed, 0 failed, 3 warnings** in 158.15 seconds.

- Skipped: 0.
- Network-dependent tests: no live acquisition.
- Synthetic-fixture and controlled protocol tests: included.
- Real-data research experiments: none run.
- The 3 warnings are synthetic small-fold statistical RuntimeWarnings and
  remain visible.

## Phase 3.10 rerun

Targeted Cleveland/protocol: **18 passed, 0 failed, 3 warnings** in 141.96 s.

Full suite: **52 passed, 0 failed, 3 warnings** in 160.86 s.

- Skipped: 0.
- Network-dependent tests: no live official-source acquisition.
- Synthetic-fixture tests: included.
- Real-data Cleveland: local structurally verified source loader/preflight
  tests passed; no research experiment was run.
- The three warnings are synthetic small-fold statistical RuntimeWarnings and
  remain visible.

## Phase 3.9 rerun

Targeted: **33 passed, 0 failed, 3 warnings** in 171.60 seconds.

Full suite: **51 passed, 0 failed, 3 warnings** in 150.57 seconds.

- Skipped: 0.
- Network-dependent tests: no live official-source acquisition.
- Synthetic-fixture tests: included.
- Real-data official Cleveland tests: none.
- The 3 warnings are RuntimeWarnings from synthetic small-fold statistical
  analysis and remain visible.

## Phase 3.8 rerun

Command: `python -m pytest -p no:cacheprovider -q` (Python 3.12).
Result: **50 passed, 0 failed, 3 warnings** in 298.98 seconds.

- Skipped: 0.
- Network-dependent tests: no live official-source acquisition.
- Synthetic-fixture tests: included.
- Real-data tests: no official Cleveland real-data verification completed.
- Warnings: three RuntimeWarnings from synthetic small-fold statistical
  analysis in `test_protocol_serialization_to_analysis`; they remain visible
  and are not reclassified as passes.

## Phase 3.7 final rerun

Command: `python -m pytest -p no:cacheprovider -q` (Python 3.12). Result: **49 passed, 0 failed, 3 warnings** in 315.17 seconds.

Optimizer-focused rerun: **22 passed** in 30.75 seconds.

The three warnings are RuntimeWarnings from synthetic small-fold statistical analysis in `test_protocol_serialization_to_analysis` (`Degrees of freedom <= 0`, invalid scalar divide). They are reported as warnings and were not reclassified or hidden.

Test categories:

- Passed: 49.
- Failed: 0.
- Skipped: 0.
- Warnings: 3.
- Network-dependent tests: no live official-source acquisition was used.
- Synthetic-fixture tests: included.
- Real-data tests: none completed from an official Cleveland source.

Command: `python -m pytest -p no:cacheprovider -q` (Python 3.12.10, pytest 9.2.0). Phase 3.6 rerun on 2026-12-22. Result: **45 passed, 0 failed, 3 warnings** (141.63 s).

Final rerun after project organization: **45 passed, 0 failed, 3 warnings** (172.51 s).

Cleveland ordinary tests now use an offline official-schema-shaped fixture, not official UCI source data. Real research execution still requires official Cleveland source acquisition.

| Test file | What it verifies |
|---|---|
| test_preprocessing.py | Fold-safe preprocessing equals an sklearn ColumnTransformer (median / most-frequent / one-hot) for random subsets. Test rows (including unseen categories and extreme values) do not change fitted state. Unseen levels map to all-zero blocks. |
| test_optimizers.py | Non-empty repair. Empty subsets are rejected by the evaluator. Exact fitness formula. Cache and budget accounting (unique evaluations vs requests vs classifier fits). Equal budget and determinism for BPSO/BGWO/BGA under a fixed seed. Monotone best-so-far history. Candidate → original index mapping for hybrids. Degenerate-MCC rule. |
| test_stats_stability.py | Jaccard (including the empty-set definition), Nogueira = 1 for identical subsets, corrected t interval wider than the naive one, Holm adjustment, MI top-k tie-breaking, and the k grid. |
| test_no_leakage.py | **Integration:** replacing outer-test predictors with garbage and flipping outer-test labels leaves every selection decision unchanged (MI k, pre-filter, every wrapper run and final subset) for all 8 methods. SHAP is produced for all 8. |
| test_parsers.py | ARFF rules R1 (tab/whitespace strip) and R3 (surplus empty-token rows logged), loud failure on malformed rows and unknown columns, CKD column aliases, Cleveland `num` > 0 recoding with `?` → NaN, diabetes typing and target. Run on hand-written format fixtures; **not yet run on the official files (B1)**. |
| test_preflight.py | Diabetes exact predictor-tuple grouping and nested 5/3/3 group-aware preflight; official Cleveland source preflight helper. |
| test_phase2_integration.py | Runner dispatch to the protocol orchestration. |
| test_no_leakage.py | Protocol synthetic serialization/loading/analysis workflow and nested-workflow smoke. |

Known gap: the parsers have not been run against the official UCI files. The first audit run on real files is the remaining verification step.
