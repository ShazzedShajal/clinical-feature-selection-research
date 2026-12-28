# Compact Protocol Audit

## Scope and evidence

This audit was performed without running a full primary or sensitivity
experiment. Historical partial/failed results were not treated as research
evidence.

## Repository state

- Primary branch: `diabetes-compact-protocol`.
- Legacy and compact implementation paths coexist; historical configurations
  are preserved.
- Existing worktree changes are limited to the `.gitignore` modification and
  untracked audit/pilot artifacts. No unrelated tracked files were discarded.
- No commit or push was performed.

## Dataset verification

- Canonical local file:
  `data/raw/Diabetes/diabetes_data_upload.csv`
- SHA-256:
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
- Shape: 520 rows, 16 predictors, 1 target.
- Target counts: Positive = 320, Negative = 200.
- Identical predictor profiles: 251 unique groups.
- Duplicate profile groups: 107 groups contain more than one row.
- Excess duplicate copies: 269 relative to one copy per profile.

The 251-profile/107-duplicated-group result matches the prior local audit and
is recorded in the implementation preflight.

## Existing architecture

The implementation has separate data, preprocessing, feature-selection,
optimizer, nested-CV, reporting, validation, SHAP, and crash-safe execution
modules. The protocol runner has a group-aware Diabetes outer, inner, and fitness
split path.

Key implementations:

- `src/splits.py`: Diabetes predictor-profile groups and partition fingerprints.
- `src/preflight.py`: outer/inner/fitness group-leakage feasibility.
- `src/evaluation/nested_cv.py`: protocol nested-CV, vault, SHAP, and result
  serialization.
- `src/feature_selection/fitness.py`: merged objective and candidate accounting.
- `src/feature_selection/optimizers.py`: BPSO, BGWO, and BGA request budgets.
- `src/evaluation/outer_test_guard.py`: one-materialization outer-test vault.
- `src/validation/strict_unit_validator.py`: unit completeness and run accounting.
- `experiments/run_experiments.py`: resumable execution and crash-safe lifecycle.

## Test status

The initial audit-phase full suite produced:

- 212 passed.
- 3 warnings in a synthetic result-serialization/statistics test.
- Compilation completed successfully.

The suite is not research evidence; it verifies implementation behavior. The
latest continuation full suite subsequently passed 226 tests with 3 warnings.

## Leakage and splitting findings

- Diabetes outer splitting uses `StratifiedGroupKFold` on identical predictor
  profiles.
- Protocol inner splitting is group-aware for Diabetes.
- Protocol fitness splitting is group-aware inside each outer/inner partition.
- The outer-test vault requires explicit authorization and permits exactly one
  materialization.
- Preprocessing and MI are fitted from training-side partitions.
- Protocol SHAP was changed to explain the held-out outer-fold observations
  only after outer-test finalization, using the fold-specific final model.

## Implementation findings

### Candidate budget

The evaluator has a 100/300 budget enforced with `n_requests`. Initialization
candidates count as requests. Repaired subsets count as requests if they are
unique, and cache hits count as requests. Unique subset misses and cache hits
are recorded separately. Actual RF fits are also recorded separately.

One run must remain independent from the other; different seeds and separate
evaluator instances provide that independence.

### Aggregation

The existing outer-training implementation reruns both independent runs and
selects the run with the lowest training-side fitness. It can now be treated as
the predefined two-run aggregation rule. It does not use outer-test metrics.

### Population size

Population size 10 is technically compatible with all three optimizer schedules
and uses 100 candidate requests in batches of 10. It reduces cost while
preserving each algorithm's population semantics. It is the compact
recommendation.

### Cache

The exact-fitted-model cache is disabled. The evaluator's per-run candidate
cache remains enabled. The candidate cache key includes partition identity,
fold-specific MI eligibility/ranking, canonical subset, alpha, RF seed/tree
count, and software/job configuration. Fitted-model reuse is not needed for
correctness and lacks a measured benefit; disabling it avoids any risk of
cross-context model reuse.

### Main protocol stale guards

The legacy validator and provenance modules retain legacy settings. They are
not reused by the compact runner; compact validation is implemented separately
in `src/validation/compact_protocol.py`.

## Runtime

The original training-only RF pilot completed all candidates in about 2.33
seconds using ordinal-encoded categories. The later preprocessing-aligned
recheck recommended 50 trees; the config remains at the user-confirmed 100.

The pilot recommendation was 100 trees. It is a small two-fold training-side
pilot, not proof of an optimum.

## Required changes completed in this audit phase

- Added `configs/diabetes_compact_v1.yaml`.
- Added a bounded 50/100/150 training-only RF pilot.
- Verified pilot metrics and generated JSON/Markdown outputs.
- Locked 100 trees only after reviewing the pilot result, marked as a
  pilot-dependent implementation decision.
- Changed protocol SHAP to held-out outer-fold observations post-selection.
- Documented exact-fit cache disablement.

## Remaining work at audit close

- The implementation and validation path now exist and passed the compact
  diagnostic and full test suite described below.
- Resolve the fold-safe pilot's recommendation (50) against the explicit
  user-confirmed 100-tree configuration before full-experiment readiness.
- Obtain explicit authorization before full five-fold execution.

## Continuation audit addendum

The compact path is now isolated from the legacy runner:

- `experiments/run_diabetes_compact.py` loads and verifies only
  `configs/diabetes_compact_v1.yaml`; no legacy sensitivity experiment is
  reachable from this entry point.
- `src/validation/compact_protocol.py` validates compact configuration,
  dataset/config identity, all expected method/run rows, request and fit
  accounting, objective values, group-aware splits, held-out predictions,
  SHAP records/plots, result completeness, and artifact checksums.
- The generated manifest contains 60 reproducible split records, all compact
  optimizer seeds, implementation/data/config/pilot checksums, environment,
  output identity, lifecycle, and result checksums.
- Diagnostic run passed manifest and strict result verification. Its output is
  explicitly diagnostic and isolated under
  `experiments/diabetes_compact_v1_runs/`.
- Final diagnostic process wall time was 41.15 seconds; internal fold time was
  33.96 seconds, with 96 requests and 192 optimizer RF fits.
- Full suite: 226 passed, 3 warnings; focused tests: 41 passed; compileall
  passed.
- Full workload extrapolation: about 1 h 46 min stage-scaled, 2 h 21 min
  conservative. These extrapolate one low-budget diagnostic fold.
- The prior 100-tree pilot used ordinal categories; an aligned training-only
  recheck with `fold_safe.fit_transform_fold` selected 50. The 100-tree setting
  remains unchanged because of the confirmed user decision; full readiness is
  blocked until the discrepancy is addressed.

## Final RF configuration approval addendum — 2026-12-28

The previous audit conclusions above describe the state before the final
configuration decision and are retained as historical evidence. The user
subsequently approved the 50-tree choice from the controlled matched pilot.

- Authoritative YAML now specifies 50 trees for fitness CV, inner validation,
  and final outer-fold evaluation.
- The matched pilot means (sample SD across three seeds) were F1 0.9274
  (0.0067), accuracy 0.9039 (0.0090), precision 0.9159 (0.0086), recall 0.9412
  (0.0121), and ROC-AUC 0.9607 (0.0017) for 50 trees; 0.9296 (0.0123), 0.9070
  (0.0154), 0.9200 (0.0045), 0.9414 (0.0191), and 0.9612 (0.0049) for 100;
  and 0.9308 (0.0140), 0.9087 (0.0180), 0.9232 (0.0100), 0.9403 (0.0167),
  and 0.9633 (0.0049) for 150.
- The 0.0034 mean-F1 range is within the 0.005 compactness tie-break; each
  candidate led on one seed. This supports a practical compactness/runtime
  choice, not a statistical superiority or optimality claim.
- Historical pilot reports and previous 100-tree diagnostic manifests were
  preserved unchanged. No five-fold run or outer-test evaluation was performed
  for this configuration update.

## Authorization and aggregation remediation addendum — 2026-12-28

The earlier authorization-blocker and unspecified-aggregation findings above
describe the pre-remediation state. They are superseded by the implementation
and tests documented in `FINAL_PREFLIGHT_REPORT.md`.

- Production `run()` now requires both `execution.full_main_experiment_authorized:
  true` and a fresh, one-use explicit authorization capability. The checked-in
  YAML remains false; CLI confirmation is propagated, and unsupported resume
  mode cannot initiate a unit.
- The production aggregation rule is pooled out-of-fold metrics for
  threshold-dependent outcomes and unweighted fold-macro ROC-AUC/average
  precision, with fold means and sample SDs recorded for every metric.
- Production aggregate metrics are reproduced from all five validated fold
  payloads and checksum-listed in manifest schema v2. Diagnostic runs do not
  emit a pooled aggregate.
- Tests use temporary configs and synthetic records. No production unit,
  full experiment, or real outer-test evaluation was performed.
