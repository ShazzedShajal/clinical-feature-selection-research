# Phase 3.4 - Read-Only Root-Cause Audit

Date: 2026-12-21

Mode: read-only investigation. No source/config/test/dataset file was changed during this audit. The requested audit report itself is the sole workspace write. No real optimizer search, full research experiment, sensitivity experiment, or research performance result was executed.

## A. Executive summary

The implementation is a partially integrated protocol scaffold, not yet a faithful end-to-end implementation of the locked methodology.

Confirmed root causes:

- The protocol and legacy paths have incompatible budgets and orchestration.
- Protocol wrapper-only inner search accidentally uses fold-specific MI eligibility intended for hybrid methods.
- Protocol inner selection searches wrapper methods but does not establish the same complete inner/fitness execution policy for ALL, MI-only, or hybrid baselines.
- Outer protocol reruns all eight synthetic outer-method variants, but inner/final semantics and reporting are incomplete.
- Request accounting is actually 300-request in the isolated protocol evaluator, but optimiser loops can rely on `BudgetExhausted` rather than an explicit partial-batch scheduler.
- Sensitivity alpha is not propagated correctly to protocol units in the runner.
- Reporting is legacy-oriented and only partially protocol-aware.
- Runner and preflight split logic is structurally similar but independently reconstructed; exact partition hashes are not part of the interface.
- Failure/incomplete-unit handling is not represented in the result contract or analysis expected-unit model.

The smallest coherent fix is a consolidated implementation package, not another audit sequence.

---

## B. Eight-method execution matrix

| Method | Configuration | Runner/nested entry | Inner/fitness behavior | Wrapper/MI behavior | Outer/final behavior | Serialization/reporting | Evidence status |
|---|---|---|---|---|---|---|---|
| ALL | Legacy and protocol outer loop | Legacy `run_outer_fold`; protocol `run_outer_fold_protocol` | Protocol: no wrapper/MI inner protocol search in the outer method loop | All predictors on outer evaluation | 300-tree RF on outer-training, outer-test once | Protocol metrics/selections/predictions | Partially implemented; outer baseline represented, not complete nested inner procedure |
| MI-only | Legacy and protocol outer loop | Legacy/full; protocol outer loop | Protocol: complete outer-training MI in outer loop; no demonstrated inner/fitness MI-only nested procedure | top ceil(p/2) outer complete-training MI | 300-tree RF | Protocol metrics/selections/predictions | Partially implemented |
| BPSO-only | `cfg["optimizers"]`/legacy methods | Inner protocol loop and outer rerun loop | Inner fitness uses fold-specific MI in current protocol | **Wrapper-only is accidentally MI-restricted in inner search** | Outer rerun also wrapper-only candidate masks, although repair ranks are MI-derived | accounting fields plus protocol records | Partial |
| BGWO-only | Same | Same | Same accidental MI restriction | Same | Same | Same | Partial |
| BGA-only | Same | Same | Same accidental MI restriction | Same | Same | Same | Partial |
| MI+BPSO | Legacy and protocol | Inner protocol wrapper loop and outer hybrid rerun | Inner search uses fold-specific MI eligibility | Hybrid outer reruns intersect canonical chromosome with outer MI | 300-tree final | Protocol records | Partial |
| MI+BGWO | Legacy and protocol | Same | Same | Same | Same | Protocol records | Partial |
| MI+BGA | Legacy and protocol | Same | Same | Same | Same | Protocol records | Partial |

### Exact evidence

- Legacy all eight are assembled in [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:80-135).
- Protocol inner wrapper search is entered in [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:235-300).
- Protocol inner loop uses fold-specific eligibility for every configured optimizer, at [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:238-259), regardless of wrapper-only/hybrid variant.
- Outer ALL/MI and wrapper/hybrid reruns are assembled in [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:374-490).
- Outer wrapper-only/hybrid masks are selected in [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:378-418).
- The wrapper-only branch sets MI-derived repair ranks in [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:389-390): `ranks = ranks if hybrid else all_ranks` is an outer-list shadow bug/semantic risk and wrapper-only eligibility is all-ones but ranks remain MI-derived.
- `run_experiments.py` dispatches protocol `run_outer_fold_protocol` [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:102).
- Protocol config has `[bpso, bgwo, bga]`, not method family entries [protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml:20).

### Status classification

- ALL: outer synthetic-only/partial, not fully specified nested inner procedure.
- MI-only: outer synthetic/partial.
- BPSO-only/BGWO-only/BGA-only: partially implemented; outer reruns exist, inner search accidentally uses MI eligibility.
- MI+*: partially implemented; outer reruns exist, inner semantics not equivalent to complete wrapper/MI baseline protocol.

---

## C. Request-budget root-cause analysis

### Actual request flow

Both protocol and legacy evaluators check `n_requests >= budget` before cache lookup and increment `n_requests` on all requests.

Relevant code:

- [fitness.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/feature_selection/fitness.py:69-91) legacy.
- [fitness.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/feature_selection/fitness.py:112-203) protocol fold-specific evaluator.
- [optimizers.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/feature_selection/optimizers.py:56-180).

For `FoldSpecificCVEvaluator.__call__`:

1. reject if `n_requests >= budget`;
2. build partition-aware key;
3. increment `n_requests`;
4. increment `n_cache_hits` on cache hit;
5. return cached fitness;
6. otherwise classifier-fit unique request and increment `n_unique`.

Invariant:

\[
n\_requests=n\_unique+n\_cache\_hits
\]

is structurally enforced in this evaluator.

### Answers

1. **Every actual call to `__call__` increments `n_requests`**, including cache hits.
2. **Cache hits consume the budget**.
3. Unique cache misses are tracked separately.
4. No known normal call overshoots because evaluator raises before increment when already at/above budget.
5. Partial batches are not explicitly scheduled; partial-batch tests pass because loops call population candidates and the evaluator raises on the 301st logical call boundary. This is implicit, not a deterministic partial-batch implementation.
6. Each independent run constructs a new evaluator in protocol outer and inner loop code, so run-local budget is isolated.
7. Protocol partition key includes `partition_id`, eligibility, repair ranks, alpha, clf seed and n_estimators. Legacy key is not partition-aware.
8. Protocol wrapper and hybrid both use `FoldSpecificCVEvaluator`, but wrapper-only inner configuration accidentally receives MI eligibility.
9. ALL/MI-only outer baselines do not use optimizer budget.
10. Request limit is enforced in isolated evaluator and protocol outer/inner paths, but optimizers do not explicitly implement 300-request batches/partial populations. Exact 300 tests demonstrate behavior, not a clean schedule.

### Root cause

The prior evaluator change conflated “budget is unique” and “budget is requests” at different stages:

- Legacy `InnerCVEvaluator` is request-counted now.
- Optimizers derive schedules using `T=ceil(budget/pop)` and `max_iter_factor=5`, so the number of requests is emergent.
- Explicit partial final batches are absent.
- Cache identity and canonical/effective semantics differ between legacy and protocol evaluators.

### Minimum correction

Create one explicit request-limited evaluator contract:

- request counter increment must happen exactly once per optimizer call;
- cache lookup and hit counter must occur after request increment;
- an optimizer run may specify 300 requests and at most a partial 20-element batch;
- stop exactly at the budget, not via long-run generation exhaustion;
- expose one `n_requests/n_unique/n_cache_hits/n_classifier_fits` interface;
- legacy and protocol evaluators should not silently share incompatible semantics.

---

## D. Reporting root-cause analysis

### Result flow

Runner:

- [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:92-119) executes unit and serializes `res`.
- Protocol unit schema is in [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:430-500).
- Loader/analyze:
  [analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py:30-58).

### What is implemented

- Protocol unit metrics/selections/predictions/optimizer accounting.
- Protocol completion report.
- sensitivity load path exists but uses ambiguous alpha/config assumptions.
- synthetic protocol serialize/load/analyze smoke.

### What is not

- `analyze.py` is legacy-oriented:
  - fixed `METHODS` eight legacy names;
  - legacy `selections`, `optimizer_runs`, SHAP, convergence and extra assumptions;
  - protocol units have no SHAP and no legacy convergence/runtime fields;
  - protocol selected method/sensitivity units are not complete reporting configuration records.
- Sensitivity runner cfg always builds `alpha_primary=fs["alpha_primary"]` (0.95), despite experiment sensitivity alpha list in [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:130-138).
- Primary/sensitivity unit roots and experiment config identifiers are not necessarily aligned.
- No expected-unit manifest/canonical method/dataset/repeat/fold matrix.
- `load_units` silently includes only `complete=true`.
- Invalid JSON may be handled only by the completion-report helper, not normal analysis.

### Capability classification

- Unit loading: partially implemented.
- Primary protocol aggregation: implemented enough for synthetic smoke, unverified for complete 5×2 real protocol.
- Sensitivity: partially implemented/misconfigured.
- Both datasets: not explicitly proven.
- All eight: protocol emits; reporting fixtures/analysis not fully verified.
- Repeats/folds: legacy assumptions partially.
- Incomplete/failed units: not fully modeled.
- Missing metrics: pandas/numpy paths may fail or silently propagate NaN.
- Stability: protocol canonical/effective representation not consistently integrated.
- Runtime/accounting: incomplete because protocol optimizer records are not legacy-compatible.

Required fixtures:

1. complete primary 2 datasets × 2 repeats × 5 folds × 8 methods;
2. complete sensitivity 0.90 and 0.98, same units;
3. missing method;
4. missing fold;
5. invalid/failed JSON;
6. incomplete file;
7. missing metric;
8. empty collection;
9. duplicate unit.

---

## E. Split identity analysis

### Runner

- [splits.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/splits.py):
  Diabetes outer uses `SGKF(..., outer_seed + repeat)`.
  Cleveland outer uses repeated stratified with `outer_seed`.
- [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:170-205) protocol uses these helpers.

### Preflight

- [preflight.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/preflight.py):
  Diabetes repeated preflight uses `outer_seed + repeat`.
  Inner seed uses `_derive_seed(global_seed,dataset,repeat,fold,"protocol_inner")`.
  Fitness seed uses `_derive_seed(global_seed,dataset,repeat,fold,inner_fold,"fitness")`.
- Cleveland preflight uses same outer RSKF and derived inner/fitness seeds.

Nested CV:

- [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:213-230):
  inner derive seed `derive_seed(gseed,ds,rep,fold,"protocol_inner")`.
- Fitness [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:231-250):
  derive seed `derive_seed(gseed,ds,rep,fold,inner_fold,"fitness")`.

### Structural conclusion

The seed policy is structurally aligned:

- Diabetes outer uses runner/preflight `outer_seed + repeat`;
- inner/fitness nested/preflight derived seeds match strings/argument order.
- Cleveland outer RSKF is similar.

But partition objects are independently reconstructed, with no shared split manifest, canonical partition fingerprint or test-hash. Counts can match while indices differ if version/implementation/ordering changes. Exact identity is architecturally possible, but not proven.

Minimum correction:

- shared split factory returning outer/inner/fitness index partitions;
- canonical stable hash `sha256(sorted(indices))`;
- persist manifest per dataset/seed/config;
- runner and preflight consume manifest or compare manifests.

---

## F. Leakage/access-order analysis

At protocol outer fold entry [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:201-211):

- outer-train and outer-test matrices are created;
- outer-test features/labels are already placed in local variables, but fit/MI/selection code appears to occur later.

Inner:

- inner partitions from outer-train;
- fitness matrices fit preprocessing on fitness training/validation [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:183-195);
- inner loop MI refits from fitness training.
- inner-validation matrix is fit from complete inner-train and inner-validation target only [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:260-300).

Outer final:

- outer-fitness/search before `fit_transform_fold(Xtr,Xte)`:
  [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:348-430).
- outer-test final matrix is fitted near [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:373-430), after reruns.

No access guard proves that outer-test features/labels are not read before this stage. Locals do not imply fit-time access. Synthetic leakage tests corrupt outer-test and compare legacy selections; protocol-specific access/spies are incomplete.

Minimum test architecture:

- partition-token/array wrapper forbidding outer-test reads;
- instrument preprocessing/MI/fitness/inner/final call sites;
- mocked optimizer and RF factory;
- assert outer-test is read only in final `fit_transform_fold`/predict/metrics stage.

---

## G. Failed/incomplete unit analysis

Runner `run_unit`:

- on exception writes traceback log and returns status failed;
- does not write a structured failed unit JSON;
- [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:92-119).

Existing valid complete file is skipped; interrupted/partial files are not deterministically classified.

Analyze `load_units` includes only `complete=true`, and can silently omit failed/incomplete units.

No expected-unit model exists:

- no dataset×experiment×repeat×fold×method×alpha canonical manifest;
- no duplicate detector;
- no missing-unit report.

Minimum contract:

- atomic final unit JSON;
- `status=complete|failed|incomplete`;
- failure object;
- explicit expected unit manifest;
- duplicate key check;
- analysis only complete for metrics and separate completeness tables.

---

## H. Previous phase failure analysis

### Phase 3

Attempt: protocol schema/runner/analyze compatibility.

Actual: protocol unit output partly added; analysis legacy assumptions remained.

Why: schema adaptation was patched around legacy code rather than replacing/normalizing one result contract.

### Phase 3.1

Attempt: RF roles/preflights.

Actual: repeat-aware preflights and RF config checks added.

Why: preflight and runner split functions remain independent; reporting/real-unit paths not closed.

### Phase 3.2

Attempt: split/shared helpers/reporting.

Actual: shared outer helpers and protocol completion helpers.

Why: inner/fitness identity remains independent and reporting all-method/sensitivity coverage incomplete.

### Phase 3.3

Attempt: all eight outer methods.

Actual: protocol unit outer loop emits all eight; synthetic smoke.

Why: outer output was expanded without establishing complete inner/fitness semantics for ALL/MI-only/hybrid/wrapper-only. Synthetic output is not execution proof.

Common causes:

- incomplete code integration;
- isolated tests;
- legacy/protocol interface drift;
- reporting compatibility patches;
- lack of partition manifest;
- insufficient result/failure contract;
- lack of access guards.

---

## I. Consolidated implementation plan

### 1. One protocol evaluator/request contract

Files: `src/feature_selection/fitness.py`, `optimizers.py`, tests.

- explicit request scheduler;
- request/cache/unique/fit counters;
- partition-aware cache;
- canonical versus effective subset key policy;
- partial 20-member batch;
- no legacy unique-budget silently used.

Acceptance: 300 requests exactly; no overshoot; cache hits count; invariant holds.

### 2. Method execution package

Files: `nested_cv.py`, `run_experiments.py`, `protocol_config.yaml`, tests.

- ALL: outer baseline path.
- MI-only: complete training MI protocol and final projection.
- wrapper-only: p-dimensional unrestricted eligibility.
- hybrid: fold-specific MI eligibility.
- inner search and outer rerun definitions for every method.

Acceptance: all eight reach actual protocol execution paths with distinct semantics.

### 3. Shared partition/split manifest

Files: `src/splits.py`, `preflight.py`, `run_experiments.py`, `nested_cv.py`, tests.

- shared split factory;
- exact seed policy;
- canonical index fingerprint;
- partition manifest.

Acceptance: runner/preflight hashes identical for every level.

### 4. Result/failure contract

Files: runner, nested CV, reporting, tests.

- status complete/incomplete/failed;
- expected unit manifest;
- duplicate/missing detection;
- protocol alpha/method/dataset schema.

Acceptance: no incomplete/failed unit is counted complete.

### 5. Reporting

Files: `src/reporting/analyze.py`, tests.

- protocol primary/sensitivity;
- both datasets;
- all eight;
- incomplete/failed/missing metrics;
- canonical/effective stability separate.

Acceptance: deterministic fixtures produce expected completion tables and no silent omission.

### 6. Leakage/access guard

Files: protocol nested CV plus test-only guards.

- partition ownership;
- outer-test access spy;
- real partition mocked optimizer tests.

Acceptance: forbidden outer-test access fails.

The work is feasible as one consolidated implementation phase with 3-4 dependency packages, not broad audit cycles.

---

## J. Final readiness assessment

**IMPLEMENTATION ROOT CAUSES IDENTIFIED — READY FOR CONSOLIDATED FIX**

No full experiments or real optimizer search was executed.

## K. Commands executed

- `python -m pytest -p no:cacheprovider -q`

No package install or project code diagnostic writes were intended.

## L. Final verification

No source/config/test/dataset file was changed during this audit. The requested Markdown report is the sole workspace write.

The workspace is not a Git repository, so tracked/untracked Git status verification was unavailable. No source/config/test/dataset write was performed with audit tools.

Diagnostic limitations:

- existing tests only indicate isolated behavior;
- no full real-data optimization;
- no exact nested partition-hash comparison;
- no real partition access-guard execution;
- no full primary/sensitivity reporting fixtures.
