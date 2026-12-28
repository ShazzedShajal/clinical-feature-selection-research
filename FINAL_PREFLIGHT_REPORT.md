# Independent Final Compact Research Preflight

**Audit date:** 2026-12-28
**Experiment:** `diabetes_compact_v1`
**Final verdict:** **NOT_READY**

This preflight inspected the current source, tests, configuration and historical
compact-run metadata independently. It did not launch a diagnostic or production
unit, evaluate real outer-test observations or labels, alter experiment outputs,
or grant production authorization.

## Executive decision

Two unresolved blockers prevent readiness:

1. **Production authorization can be bypassed through the outer-fold API.**
   `run_outer_fold_protocol()` applies its permit check only when its caller
   supplies `compact_protocol_id="diabetes_compact_v1"`. With the compact
   runtime settings and dataset ID but those marker fields omitted, the
   authorization helper returns without requiring a permit. A synthetic spy
   confirmed that this direct call reached fold preprocessing with no permit.
   The test stopped there; no model fit, production unit, or test evaluation
   was run. Calls for folds zero through four can therefore bypass the runner's intended
   authorization boundary. Fix and retest this before any production approval.
2. **The active compact protocol has no unambiguous single primary reported
   metric.** The general methodology names MCC as primary for a different,
   legacy protocol, while the compact protocol calls several metrics "primary
   row-level metrics" and the aggregate exposes a multi-metric
   `primary_metrics` object. Do not assume the legacy designation applies or
   choose a metric silently. Record an explicit methodology/reporting decision
   before interpreting full-experiment outcomes.

The checked-in YAML still sets
`execution.full_main_experiment_authorized: false`. No production execution
should be approved or launched until the authorization bypass is closed and
the reporting decision is resolved.

## Verified

### Authorization and execution boundary

- The compact runner's `run("production")` gate checks that YAML authorization
  is an explicit boolean `true` and consumes a fresh, exact-type,
  one-use `ProductionAuthorization`. Missing, malformed, false, missing-token,
  invalid-token and reused-token cases reject before data loading.
- The checked-in YAML remains `false`. Its loader validates boolean type; it
  does not create authorization. A valid capability does not override `false`.
- The CLI requires `--confirm-full-experiment` with `--execute`, creates a
  CLI-sourced capability and passes it into the same runner gate. Without the
  flag, argparse rejects before `run()`; a CLI test confirms no runner call.
- A new capability is needed for each run/restart. The permit accepts only
  repeat 0 and sequential folds zero through four, once each, when the compact
  markers are present. The fifth claim exhausts it.
- Diagnostic mode passes the authorization helper without a production
  capability. No diagnostic unit was launched in this preflight.
- Mocks in the focused tests confirm rejected runner calls do not reach the
  dataset loader or fold executor.
- **Bypass found:** a direct `run_outer_fold_protocol()` call with dataset ID
  `early_diabetes_uci_529`, compact runtime settings, no compact marker and no
  permit passes its gate. A synthetic spy observed entry into preprocessing.
  The helper treats a missing protocol ID as a non-compact call and returns
  without checking `mode` or a permit. This violates the requirement that the
  active compact fold orchestrator always require its run-scoped permit.
- Legacy `run_outer_fold()` and legacy experiment entry points are separate
  paths; they do not cure or authorize the compact path.

### Aggregation and metrics

- The aggregate is rebuilt from serialized per-method fold predictions. It
  validates stored fold metrics against those predictions and requires the
  expected fold set and each observation index exactly once.
- MCC, F1, sensitivity, specificity, precision, accuracy and Brier score are
  recalculated from pooled out-of-fold rows. Duplicate profiles remain
  separate observations.
- ROC-AUC and average precision use unweighted means of defined fold values;
  pooled ranking metrics are omitted. Undefined fold ranking metrics are
  excluded, with `folds_included` recorded.
- Fold summaries use unweighted mean and sample SD (`ddof=1`); SD is `null`
  when fewer than two folds are defined. This is descriptive, not inferential.
- The same aggregation function applies to all eight methods. Synthetic
  tests cover exact-once coverage, repeated-index rejection, reconstruction,
  unweighted ranking means, altered aggregates, and checksum mismatch.
- The production artifact validator checks the aggregate checksum and exact
  reproduction from the validated fold payloads. The real-run validator was
  not invoked because it loads the real dataset and compares held-out labels.

### Compact protocol and implementation

| Requirement | Independently observed |
|---|---|
| Dataset identity | `early_diabetes_uci_529`, `data/raw/Diabetes/diabetes_data_upload.csv`; SHA-256 verified as `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137` by hashing file bytes only |
| CV | 5 outer folds × 1 repeat; 3 inner folds; 2 fitness folds |
| Methods | ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA |
| Optimizers | BPSO, BGWO, BGA; two independent runs in each method/context |
| Candidate budget / population | 100 requests per optimizer run; population 10; requests (including cache hits) consume the budget |
| RF trees | YAML values 50 for fitness, inner validation and final outer-fold fits; runtime receives all three values; strict unit validation checks stage records |
| Objective / alpha | `0.95 * (1 - mean fitness-fold MCC) + 0.05 * mean effective selected features / p`; lower is better; `p=16` |
| MI eligibility | Top `ceil(p/2)` features; MI is fitted on training-side data; hybrid fitness eligibility is fold-local; current YAML says `top_ceil_half` |
| Repair / run selection | Empty candidates are repaired; empty effective hybrid masks use an eligible MI-ranked feature; outer-training runs minimize fitness, then feature count, then run index |
| Caching / seeds | Exact fitted-model cache is disabled; candidate result cache is evaluator/run-local and a hit still consumes a request; CRC32 pipe-joined seeds are deterministic |
| Preprocessing / leakage | Preprocessors fit only on their training partition; group-aware outer, inner and fitness splits keep identical predictor profiles together; outer test is materialized after training-side finalization |
| SHAP / metrics | Eight post-selection TreeExplainer computations per fold, for explanation only; metrics use positive class 1 and threshold 0.5; AP is sklearn step-wise average precision |

No current YAML/runtime value mismatch was found for the approved compact
settings above. There is a validator-coverage gap: `validate_compact_config()`
does not pin every descriptive YAML field, including the MI-eligibility
declaration, objective formula text and some SHAP details. Their checked-in
values match the inspected runtime, but changing those fields would not
necessarily be rejected at config load.

### Execution safety and historical isolation

- The runner uses a timestamp/UUID child under the compact-only
  `experiments/diabetes_compact_v1_runs` root and creates a lock with exclusive
  `"x"` mode. Existing locks fail closed; stale locks are not automatically
  removed. No compact lock was present at inspection.
- Fold result JSON and manifest JSON use same-directory temporary files,
  flush/fsync and `os.replace`. The checksum sidecar is written separately;
  a crash between writes causes validation failure rather than a valid-looking
  completion. Incomplete/failed statuses, wrong mode/fold inventory, missing
  files, checksum changes and unexpected JSON result files are rejected.
- Schema-v2 manifests inventory config, dataset, software, splits, code and
  artifact hashes. Synthetic schema/checksum tests passed.
- Four historical compact run directories were inspected through manifest
  metadata and sidecars only; result payloads were not opened. All are
  diagnostic 100-tree runs: three `diagnostic_complete`, one
  `failed_validation`; all four manifest sidecar hashes match. No production
  run was found. These historical outputs were not modified or merged.
- The compact validator restricts runs to the compact output root and expects
  the compact experiment identity and exact artifact inventory; legacy result
  roots are separate. No historical results were validated against real labels.
- Windows paths use `pathlib`; same-directory `os.replace` is used for atomic
  JSON replacement. This Windows audit did not test Colab/Google Drive
  filesystem semantics. The runner has no explicit Colab mount or persistence
  integration; Colab execution must not be assumed supported or durable.
- No historical output was deleted, overwritten or merged.

## Not independently verified / remaining limitations

- The 251 real predictor-profile count was not recomputed; that would require
  loading observation rows. Only the dataset file hash was read.
- No real outer-test rows or labels were loaded or evaluated. The runtime
  validator was deliberately not run on historical result payloads.
- No full-budget execution benchmark exists. Earlier 56- and 141-minute
  diagnostic extrapolations are not reliable production measurements or
  guarantees.
- Colab filesystem behavior, crash recovery on mounted/cloud storage and
  long-run output persistence were not tested.
- The active compact primary evaluation metric still needs explicit
  methodology approval; MCC is named primary in the general legacy methodology
  but is not unambiguously designated as the compact experiment's sole primary
  endpoint.

## Workload recalculation

| Quantity | Calculation | Maximum / total |
|---|---:|---:|
| Outer units | 5 folds × 1 repeat | 5 |
| Optimizer method contexts | (3 inner folds + 1 outer-training context) × 6 optimizer/mode combinations × 5 folds | 120 |
| Optimizer runs | 120 contexts × 2 runs | 240 |
| Candidate requests | 240 runs × 100 requests | 24,000 |
| Fitness RF fits | 24,000 requests × 2 fitness folds, no cache misses assumed | 48,000 maximum |
| Inner-validation RF fits | 5 × 3 inner folds × (2 baselines + 12 optimizer-run validations) | 210 |
| Final RF fits | 5 × 8 methods | 40 |
| Maximum total RF fits | 48,000 + 210 + 40 | 48,250 |
| SHAP computations | 5 × 8 methods | 40 |

Actual fitness RF fits are `2 × unique candidate cache misses`; the cache-hit
rate at the full budget is unknown.

## Tests and checks

| Command/check | Result |
|---|---|
| `python -m pytest -p no:cacheprovider -q tests/test_compact_authorization_and_aggregation.py tests/test_compact_protocol.py tests/test_no_leakage.py tests/test_preflight.py` | 47 passed, 3 existing synthetic-statistics warnings, 869.76s |
| `python -m pytest -p no:cacheprovider -q` | 250 passed, 3 existing synthetic-statistics warnings, 997.89s |
| `python -m compileall -q src experiments tests` | Passed |
| Compact YAML load/config validation and `full_main_experiment_authorized is False` assertion | Passed |
| Synthetic manifest schema, checksum sidecar and aggregate checksum/reproduction tests | Passed in focused tests |
| Historical compact manifest SHA-256 sidecars | 4/4 valid; metadata-only inspection |
| Synthetic direct-fold authorization spy | Bypass reproduced to preprocessing with no permit; stopped before model fitting |
| Dataset SHA-256 | Matches pinned expected hash |
| `git diff --check` | Passed; existing LF/CRLF conversion warnings only |
| Git worktree inspection | Already dirty; preserved; no commit or push |

The focused command covered authorization, aggregation, protocol, leakage and
preflight tests. The full suite did not run the real compact loader or full-run
validator; test data used for execution paths were synthetic. No production
unit, diagnostic unit or full experiment was run.

### Commands run

```powershell
python -m pytest -p no:cacheprovider -q tests/test_compact_authorization_and_aggregation.py tests/test_compact_protocol.py tests/test_no_leakage.py tests/test_preflight.py
python -m pytest -p no:cacheprovider -q
python -m compileall -q src experiments tests
git diff --check
Get-FileHash -Algorithm SHA256 data\raw\Diabetes\diabetes_data_upload.csv
```

The YAML check was run with:

```powershell
python -c "import yaml; from pathlib import Path; from src.validation.compact_protocol import load_compact_config; p=Path('configs/diabetes_compact_v1.yaml'); c=load_compact_config(p); assert c['execution']['full_main_experiment_authorized'] is False; assert len(c['methods']) == 8; print('compile and compact YAML/config validation passed')"
```

The historical manifest check compared each `manifest.json` SHA-256 with its
`manifest.sha256` sidecar without opening result payloads. The synthetic direct
fold spy used `make_mixed()` data and stopped at the first patched
`fit_transform_fold()` call.

## Required next steps

1. Close the direct outer-fold authorization bypass so compact dataset calls
   cannot omit the protocol marker and proceed without a valid run-scoped
   permit; add a regression test that spies on the first production executor.
2. Explicitly designate the compact primary evaluation metric and make the
   compact reporting description consistent. Do not infer this decision from
   legacy protocol text.
3. Rerun the focused authorization tests, full suite and checks after any fix.
4. Obtain separate, explicit user approval before enabling production
   authorization or launching any production unit.

**Final verdict: `NOT_READY`**

---

# Historical Final Compact Research Preflight (before remediation)

The following is retained as the record of the earlier pre-remediation audit.
Its conclusions were superseded by the remediation snapshot and are now
superseded by the independent findings at the top of this report. This archived
section is not the current readiness decision.

**Audit date:** 2026-12-28
**Experiment:** `diabetes_compact_v1`
**Historical verdict:** **NOT_READY**

## Executive finding

The current compact YAML and runtime agree on the approved 50-tree RF
configuration, dataset identity, CV structure, methods, optimizer budgets,
population, alpha, and training-only selection flow. The pinned dataset file
exists and its SHA-256 matches. Synthetic manifest/split checks, focused tests,
the full test suite, compilation, and the CLI confirmation check passed.

There is one critical execution-safety blocker: the CLI requires
`--confirm-full-experiment`, but the callable `run("production")` path does not
enforce that confirmation or the YAML value
`execution.full_main_experiment_authorized: false`. A caller can invoke the
full five-fold experiment programmatically without either gate. No such call
was made during this audit. Readiness remains **NOT_READY** until the
authorization rule is enforced at the runner boundary and covered by tests.

No production unit or full experiment was run. This audit hashed the dataset
and read its header only; it did not parse or evaluate real Diabetes
observations or labels. Synthetic held-out fixtures were used only by safe
split/leakage and manifest tests.

## A. Authoritative protocol

| Item | Verified value | Evidence/status |
|---|---|---|
| Experiment and dataset | `diabetes_compact_v1`; `early_diabetes_uci_529` only | YAML, isolated runner and compact validator pin the dataset ID/path; the runner does not call the legacy primary/sensitivity runner. |
| Dataset SHA-256 | `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137` | Streamed hash matched; file size 34,682 bytes. |
| Outer CV | 5 folds × 1 repeat | YAML; runner creates five group-stratified outer folds. |
| Inner CV | 3 folds | YAML; compact nested path uses group-aware splits for Diabetes. |
| Fitness CV | 2 folds | YAML; used in each inner-training and outer-training fitness evaluator. |
| Methods | ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA | Config, dispatch and strict unit validator agree. |
| Optimizer runs | 2 per optimizer/mode/context | YAML and runtime loops. |
| Candidate request budget | 100 per optimizer run | YAML and runtime; diagnostic mode separately caps requests at 2. |
| Population | 10 | YAML and runtime call sites. |
| RF trees | 50 at fitness, inner validation and final outer-fold model | YAML values flow through the compact runner and nested evaluator; result validator checks stage records. Generic legacy defaults remain 300. |
| Alpha | 0.95 | YAML, runtime config and result validation. |
| Group split policy | Identical original-predictor profiles | `StratifiedGroupKFold` at outer, inner and fitness levels; split checks reject group overlap. |
| SHAP purpose | Post-selection explanation only | Called after outer-training selection and finalization; it is not consumed by selection or tuning. |

The config validator checks the principal values above. A consistency-hardening
gap remains: it does not assert every descriptive YAML field, including the
objective formula text, `mutual_information_eligibility`, and SHAP aggregation
details. Current values match the code inspected below, but edits to some of
those fields could be serialized into a manifest without changing runtime
behavior. This does not change the current run's behavior, but the validator
should be expanded before treating the YAML as a complete executable
specification.

## B. Protocol details and implementation

### Objective and eligibility

For canonical chromosome \(S\), `p=16`, mean fitness-fold MCC \(\bar M\), and
mean repaired/effective selected-feature count \(k_e\), the implementation
minimizes:

\[
J(S)=0.95(1-\bar M)+0.05(k_e/16).
\]

`FoldSpecificCVEvaluator` computes mean MCC across the two fitness folds and
averages the effective selected counts across those folds. Its chromosome
dimension/compactness denominator is the full 16-predictor space, including
hybrid searches.

- `ALL` uses all original predictors.
- `MI` selects the top `ceil(16/2) = 8` outer-training predictors.
- Non-hybrid wrappers search all 16 predictors.
- Hybrid wrappers use the top eight MI predictors calculated separately from
  each fitness-training partition; their final masks are projected onto the
  outer-training MI eligibility set.
- MI uses `mutual_info_classif` with seed-controlled estimation; numeric
  features are treated as continuous and categorical features as discrete.
  Rankings are descending MI, ties by lower original-column index.
- Empty optimizer chromosomes are repaired by setting a random candidate bit.
  If projection onto fold-specific MI eligibility is empty, the top eligible
  MI-ranked feature is used. Final hybrid projection has the same non-empty
  repair.

### Optimizers, stopping and accounting

The configured population is 10. Code defaults are BPSO with linearly
decreasing inertia, clipped velocities and sigmoid bit transfer; binary GWO
variant 2 with linear `a` schedule and sigmoid transfer; and generational BGA
with tournament-3 selection, uniform crossover (0.9), bit-flip mutation
probability `1/m`, and two elites. Each starts with Bernoulli(0.5) candidates
and repairs empty masks.

At production budget 100/population 10, each implementation schedules
100 candidate **requests** (10 initial, then nine batches of 10) and stops when
the request budget is consumed. The hard iteration cap is
`5 * ceil(budget/population)`; there is no convergence/patience stop. Cache
hits still consume requests. Unique cache misses, hits, requests and RF fits
are recorded; strict validation requires `unique + hits = requests` and
`RF_fits = 2 * unique`.

The exact fitted-model cache is disabled. The candidate-result cache is local
to each optimizer-run evaluator and keyed by canonical mask, partition and
fitness context, eligibility/ranking, alpha, RF seed/tree count, jobs and
scikit-learn version. There is no reuse between optimizer runs.

### Run aggregation, seeds and final subsets

For each of the six wrapper/hybrid method variants, the outer-training reruns
select the run with minimum two-fold merged fitness; exact ties prefer the
smaller canonical chromosome and then run 0. This selection uses no outer-test
metric. Inner validation evaluates every optimizer run, averages MCC by
hybrid optimizer family across the three inner folds, and records a descriptive
winner. It does not suppress any of the eight methods or select a method using
outer-test results.

The seed scheme is CRC32 of pipe-joined inputs (`crc32_pipe_join_v1`), with
global and outer seed 2026. A synthetic manifest simulation generated 240
distinct optimizer seeds and 40 distinct final-model seeds. Split identities
are also serialized and deterministically regenerated by the manifest
validator.

### SHAP and metrics

There are eight post-selection TreeExplainer calls per outer fold (40 across
five folds) and five multi-panel plots. Each call explains that fold's held-out
encoded rows using its final RF model. One-hot contributions are summed by
original predictor per sample, then absolute values are averaged. SHAP failure
is recorded explicitly and causes strict unit validation to fail. The
implementation calls `shap.TreeExplainer(model)` without an explicit
`feature_perturbation` argument; the configured tree-path-dependent behavior
currently relies on the installed SHAP default when no background data is
provided. The environment version is recorded in the manifest.

Outer-fold metrics use positive class 1 and a fixed 0.5 probability threshold:
MCC, F1, sensitivity, specificity, precision, ROC-AUC, average precision,
Brier score, accuracy, and confusion counts. Degenerate MCC is defined as
0.0; ROC-AUC/AP are null for a single-class evaluation partition.

**Aggregation remains unspecified in the compact execution path.** The runner
writes per-fold results; it does not produce a five-fold mean/SD, pooled
out-of-fold score, confidence interval, or final table. The legacy
`src/reporting/analyze.py` expects legacy result directories/filenames and
does not consume `experiments/diabetes_compact_v1_runs/results/fold_*.json`.
This does not prevent safely generating raw fold results, but the primary
outer metric and aggregation rule must be fixed before interpreting or
publishing outcomes.

## C. Dataset integrity and leakage

- Dataset exists at `data/raw/Diabetes/diabetes_data_upload.csv`; SHA-256 and
  byte length matched the pinned values.
- Header-only inspection showed the expected 16 predictors
  (`Age`, `Gender`, `Polyuria`, `Polydipsia`, `sudden weight loss`, `weakness`,
  `Polyphagia`, `Genital thrush`, `visual blurring`, `Itching`, `Irritability`,
  `delayed healing`, `partial paresis`, `muscle stiffness`, `Alopecia`,
  `Obesity`) and `class`.
- Loader code maps `Positive -> 1`, `Negative -> 0`, rejects other labels, and
  asserts 520 rows, 16 predictors, 320 positive and 200 negative. Those row
  and label assertions were inspected but not exercised in this audit.
- Predictor-profile IDs are constructed from all original predictors only
  (null-separated string values); target is not part of the key. Production
  split generation uses these groups with `StratifiedGroupKFold`. The split
  record validator checks index disjointness and group disjointness.
- Documented prior data audit reports 251 unique profiles and 107 duplicated
  groups. These counts were not recomputed because doing so would require
  processing real observation rows, which was out of scope here.
- No fitted imputer, encoder, MI ranking, scaling, or feature selection occurs
  before splitting. Numeric median and categorical mode/one-hot state are
  fitted on each training partition only; unseen validation/test categories
  map to all-zero one-hot values. MI matrices are likewise fitted from
  training-side values only.
- Outer-test data are not materialized in `run_outer_fold_protocol` until
  training-side MI, optimizer runs, run aggregation and final masks are
  complete. The vault allows one authorized materialization; synthetic tests
  check denial before authorization and denial of a second access.
- The vault is an architectural ordering guard, not a process/data sandbox:
  the orchestration function still has access to full `X`, `y` and indices.
  The current code order is safe, but future changes must preserve that order.
- Outer-test evaluation occurs only after selection; its metrics and SHAP are
  not fed back into feature/optimizer/model selection or reruns.

## D. Execution and historical-output safety

- Compact entry point is `experiments/run_diabetes_compact.py`; it derives
  repository paths from `__file__`, loads only the compact YAML and calls the
  compact nested-CV function. It is serial (`n_jobs=1`); it does not spawn the
  legacy worker system.
- New attempts use a unique timestamp/UUID child under
  `experiments/diabetes_compact_v1_runs/`. Results are written to that run
  directory; there is no automatic merge across sibling runs or legacy roots.
- Four pre-existing compact child directories were inspected through
  `manifest.json` metadata only (result JSONs were not opened): all are
  diagnostic, budget 2, and 100-tree historical runs; three say
  `diagnostic_complete`, one `failed_validation`. Their manifest checksums
  match their sidecars. No production-mode run was found. Current config/hash
  and validator require the new protocol, so those artifacts are not eligible
  as current production results. They were not changed or deleted.
- The compact lock was absent after the audit, and no compact/legacy Python
  runner was active at the final process check. Historical legacy lock and
  lifecycle files elsewhere in `experiments/` were left untouched.
- The runner uses exclusive lock-file creation and fails closed if a lock
  exists. A hard process kill can leave a stale lock; there is no automatic
  stale-lock recovery. Each retry creates a new run directory; there is no
  resume of an incomplete compact unit.
- Result JSON and manifest JSON are written through a same-directory temporary
  file, flushed and replaced. The manifest checksum sidecar is written
  separately; SHAP PNGs are not atomic, but artifact checksums and completion
  validation reject missing/partial artifacts. Exceptions while status is
  `running` record failure; interruption may leave an incomplete `running`
  manifest. Incomplete/failed statuses are rejected by the run validator.
- `validate_compact_run` reloads the real Diabetes dataset and compares
  serialized predictions with held-out labels. It was **not** run on existing
  result directories in this audit because that would read outer-test labels.
  A temporary synthetic manifest and its checksum were checked instead.
- Windows paths use `pathlib`, `os.replace` and Python 3.11+ syntax; no
  platform-specific worker is used by this runner. Colab/local-drive
  filesystem atomicity and lock semantics were not independently tested.

### Critical authorization blocker

The YAML pins `execution.full_main_experiment_authorized: false`, and the
config validator requires it to remain false. CLI `main()` rejects
`--execute` without `--confirm-full-experiment`; this was safely tested and
exited with argparse code 2 before entering `run()`.

However, `run(mode, config_path)` itself accepts `"production"` and starts all
five folds without checking a confirmation argument or the YAML authorization
setting. Therefore a direct programmatic call bypasses the only execution
gate. The fix is to define authorization semantics and enforce them inside
the runner boundary, then test direct calls fail when unauthorized. Do not
enable execution in the YAML until separately approved.

## E. Workload and runtime estimate

There are 5 outer-fold units and 8 methods per unit. Each outer-training
context has six optimizer-based variants (three algorithms × wrapper/hybrid);
each of the three inner folds has the same six variants.

| Workload item | Calculation | Total |
|---|---:|---:|
| Outer-fold units | 5 folds × 1 repeat | 5 |
| Methods per unit | Fixed list | 8 |
| Outer-training optimizer method invocations | 5 × 6 | 30 |
| Inner optimizer method invocations | 5 × 3 inner folds × 6 | 90 |
| Total optimizer method invocations | 30 + 90 | 120 |
| Outer-training optimizer runs | 30 × 2 | 60 |
| Inner optimizer runs | 90 × 2 | 180 |
| Total optimizer runs | 60 + 180 | 240 |
| Maximum candidate requests | 240 × 100 | 24,000 |
| Maximum fitness RF fits | 24,000 unique candidates × 2 fitness folds | 48,000 |
| Actual fitness RF fits | 2 × total unique candidate misses | Unknown; no full-budget hit-rate benchmark |
| Inner-validation RF fits | 5 × 3 folds × (2 baselines + 12 optimizer-run validations) | 210 |
| Final outer-fold RF fits | 5 × 8 methods | 40 |
| Maximum total RF fits | 48,000 + 210 + 40 | 48,250 |
| SHAP computations | 5 folds × 8 methods | 40 |
| SHAP summary plots | One per outer fold | 5 |

Candidate-cache hits consume the request budget but avoid two RF fits; hence
48,000 is a theoretical maximum, not a forecast of actual fits. The prior
2-request diagnostic had no candidate-cache hits, which does not establish a
100-request hit rate.

No reliable production-budget benchmark exists. Historical low-budget evidence
used one real outer-fold diagnostic at 100 trees, budget 2 per optimizer run:
96 requests/unique candidates, 192 fitness RF fits, 25.27 seconds optimizer
time, 33.96 seconds internal fold time and 41.15 seconds process wall time.
Using its measured RF time and assuming approximately linear scaling in
requests and tree count gives a rough stage-scaled estimate near 56 minutes
for this 50-tree protocol. Scaling the whole diagnostic fold more
conservatively without credit for halving tree count gives about 2 hours 21
minutes. Both are uncertain extrapolations: the old diagnostic was a single
fold, used 100 trees and a 2-request cap, and does not measure candidate-cache
behavior at production budget. Reserve additional time; neither value is a
guarantee.

## F. Safe preflight simulation

- Loaded and validated the compact YAML; YAML dump/load round-trip passed.
- Generated 60 split identities on a synthetic 80-profile/160-row fixture:
  5 outer, 15 inner, 30 inner-fitness and 10 outer-fitness. Group boundaries
  were disjoint.
- Generated 240 unique optimizer seeds and 40 unique final-model seeds.
- Built and wrote a manifest in a temporary directory using synthetic rows;
  verified schema version/required fields, all three 50-tree values and the
  manifest SHA-256 sidecar. The temporary directory was automatically removed.
- Ran a negative `validate_compact_unit` check on an incomplete synthetic
  payload; it was rejected as expected.
- Did not call `validate_compact_run` on real run outputs, execute `run()`,
  run diagnostic mode, load Diabetes rows, or create production results.

## G. Tests and repository integrity

- Focused suite: **148 passed, 3 warnings** in 332.30 seconds. It included
  compact config/manifest, leakage, synthetic preflight, strict-resume,
  crash-safety and staging tests.
- Full automated suite: **233 passed, 3 warnings** in 249.54 seconds. Warnings
  are existing one-sample synthetic-statistics/NumPy degrees-of-freedom
  warnings in `test_protocol_serialization_to_analysis`.
- Post-report compact configuration/manifest recheck: **15 passed** in
  19.42 seconds.
- `python -m compileall -q src experiments tests`: passed.
- YAML round-trip, config validation, synthetic split/manifest/checksum and
  seed uniqueness checks: passed.
- CLI gate check: `--execute` without confirmation exited 2 before running.
- `git diff --check`: passed; Git emitted only LF-to-CRLF working-copy warnings.
- No full experiment, production unit, commit, or push occurred.

The repository was already dirty before this audit. Pre-existing changes were
preserved. Tracked paths already modified included `.gitignore`,
`PROJECT_STATUS.md`, `QUICK_START.md`, `docs/research/methodology.md`,
`src/evaluation/nested_cv.py`, `src/feature_selection/optimizers.py`,
`tests/test_no_leakage.py`, `tests/test_optimizers.py`,
`tests/test_phase315_closure.py`, and `tests/test_preflight.py`. Existing
untracked data, pilot reports, diagnostic runs, scripts, and handover/audit
documents are listed in the JSON report. The compact diagnostic outputs and
dataset were not overwritten.

## H. Files changed in this audit

- `FINAL_PREFLIGHT_REPORT.md` — this report.
- `FINAL_PREFLIGHT_REPORT.json` — structured findings and command/test record.
- `PROJECT_STATUS.md` — current status updated to `NOT_READY`.
- `docs/FINAL_VALIDATION_REPORT.md` — marked as historical and superseded.
- `src/models/factory.py` — docstring corrected to distinguish legacy 300-tree
  defaults from compact YAML-passed values; no behavior changed.

No configuration, protocol behavior, dataset, pilot report, or historical
experiment output was changed.

### Commands executed

```text
Get-FileHash -LiteralPath 'data\raw\Diabetes\diabetes_data_upload.csv' -Algorithm SHA256
Get-Content -LiteralPath 'data\raw\Diabetes\diabetes_data_upload.csv' -TotalCount 1
pytest -q tests/test_compact_protocol.py tests/test_preflight.py tests/test_no_leakage.py tests/test_phase6a_strict_resume.py tests/test_phase6c_crash_safe.py tests/test_parallel_staging.py
pytest -q
pytest -q tests/test_compact_protocol.py
python -m compileall -q src experiments tests
git diff --check
python experiments\run_diabetes_compact.py --execute
git status --short
Get-Process -Name python,pythonw,py -ErrorAction SilentlyContinue
```

In addition, a PowerShell here-string piped to `python -` ran the synthetic
manifest/split/seed/negative-validation checks described in section F. The
production CLI command above was expected to fail at argument validation and
did so; it did not enter the runner.

## I. Required remediation before full execution

1. Make `run("production")` enforce explicit authorization internally and
   reconcile that check with `full_main_experiment_authorized: false`.
2. Add tests proving direct programmatic invocation is blocked when
   unauthorized and that an authorized invocation requires the intended
   approval path.
3. Before looking at full-run outcomes, approve the primary outer metric and
   five-fold aggregation/reporting rule; either add a compact-compatible
   aggregator or document the approved downstream process.
4. Optionally strengthen `validate_compact_config` to validate all descriptive
   protocol fields, especially objective, MI eligibility and SHAP policy, so
   the manifest cannot record settings the runtime ignores.

Until remediation 1–2 is complete and verified, the verdict remains
**NOT_READY**.
