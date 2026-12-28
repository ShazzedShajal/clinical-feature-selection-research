# Diabetes Compact Research Protocol

## Confirmed scope

- Experiment: `diabetes_compact_v1`
- Dataset: UCI Early Stage Diabetes Risk Prediction
- Dataset only: 520 records, 16 predictors, one binary target
- Cleveland and CKD excluded
- No alpha sensitivity experiment

## Dataset identity

The canonical file is
`data/raw/Diabetes/diabetes_data_upload.csv`, SHA-256
`7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`.

Identical predictor profiles are grouped before splitting. There are 251
unique profiles and 107 duplicated profile groups.

## Cross-validation

- Outer CV: 5-fold, 1 repeat
- Inner CV: 3-fold
- Fitness CV: 2-fold
- All Diabetes splits use `StratifiedGroupKFold`.
- Identical predictor profiles do not cross training/validation boundaries.

Outer test observations are isolated in `OuterTestVault` until all
training-side feature selection and model selection decisions are complete.

## Random Forest pilot

A three-seed, training-only matched pilot compares 50, 100, and 150 trees using
the production fold-safe preprocessing, the same two group-stratified
validation folds for every candidate within each seed, a 0.5 probability
threshold, and the same model seed across candidates within a seed. The report
records F1, accuracy, precision, recall, ROC-AUC, and runtime.

| Trees | F1 mean (sample SD) | Accuracy | Precision | Recall | ROC-AUC | Runtime seconds |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 0.9274 (0.0067) | 0.9039 (0.0090) | 0.9159 (0.0086) | 0.9412 (0.0121) | 0.9607 (0.0017) | 0.922 (0.084) |
| 100 | 0.9296 (0.0123) | 0.9070 (0.0154) | 0.9200 (0.0045) | 0.9414 (0.0191) | 0.9612 (0.0049) | 1.301 (0.064) |
| 150 | 0.9308 (0.0140) | 0.9087 (0.0180) | 0.9232 (0.0100) | 0.9403 (0.0167) | 0.9633 (0.0049) | 1.909 (0.116) |

150 had the highest mean F1, but each candidate led on one of the three seeds.
The best-to-worst mean-F1 range was 0.0034, below the documented 0.005
smallest-candidate tie-break and below each candidate's across-seed sample SD.
The practical compactness choice is therefore 50 trees, not a claim that 50 is
statistically superior or universally optimal. Three pilot seeds do not support
a statistical-significance claim.

The approved compact configuration sets all three stages to 50 trees:
`fitness_cv_trees`, `inner_validation_trees`, and `final_trees`. The optimizer
budgets, CV folds, seeds, methods, and objectives are unchanged.
Shared generic RF factory/evaluator defaults remain at 300 for legacy callers;
the compact runner passes all three YAML-configured values explicitly and its
strict validator checks the resulting stage records.

Historical reports are preserved. The original ordinal-encoded pilot reported
F1 values 0.9337, 0.9429, and 0.9222 for 50, 100, and 150 trees. The
production-preprocessing-aligned pilot reported 0.9491, 0.9355, and 0.9342.
The aligned report can be reproduced exactly with the saved seed-2026 folds;
the original report has no source snapshot or split fingerprints, so its
partition identity relative to the aligned report cannot be verified.

## Feature-selection methods

ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, and MI+BGA remain in scope.

For hybrid methods, MI is fitted only on training-side data and is used to
restrict the wrapper search space. Empty subsets are repaired.

## Optimizer configuration

- Optimizers: BPSO, BGWO, BGA
- Independent runs: 2
- Population size: 10
- Candidate requests per run: 100
- Alpha: 0.95

Each run uses a distinct derived seed. Candidate request 100 and actual
unique model-evaluation 100 may differ because cache hits do not create unique
model evaluations.

For each optimizer method, two independent runs are evaluated on each inner
training fold and again on the outer-training partition. For final feature
subsets, choose the outer-training run with lower merged fitness; ties prefer
the smaller canonical chromosome, then run 0. This is training-only and does
not use outer-test metrics. The runner does not repeat an extra, redundant
selected-optimizer search.

Inner validation reports the mean validation MCC by hybrid optimizer family
and records a descriptive winning optimizer. All six wrapper/hybrid methods
are still retained and evaluated; that ranking does not remove methods or
choose among outer-test results.

## Merged objective

For canonical selected feature mask \(S\), alpha \(\alpha=0.95\), mean inner-CV
MCC \(\bar{M}\), effective selected feature count \(k_e\), and total predictor
count \(p\):

\[
J(S)=\alpha(1-\bar{M})+(1-\alpha)\frac{k_e}{p}
\]

Lower is better. The first term rewards predictive performance; MCC is mapped
from \([-1,1]\) toward a lower-is-better error. The second term rewards
compactness. The denominator is always the complete predictor count \(p=16\),
not the MI-reduced candidate count.

## Cache policy

The exact-fitted-model cache is disabled. Per-run candidate-result caching
remains enabled. Candidate cache keys include partition identity, canonical
subset, fitness CV/eligibility/ranking context, alpha, RF seed/tree count,
software version, and job configuration.

Candidate requests, cache hits, unique evaluations, and actual RF fits are
recorded separately.

Initialization candidates count when requested from the evaluator. Repaired
non-empty candidates count as requests. A cache-hit request consumes the
request budget; it is not a unique fitness evaluation or RF model fit. Each
fitness cache is confined to its optimizer run and exact training partition.

## SHAP

TreeExplainer explains held-out outer-fold observations using each fold-specific
final Random Forest model after feature selection and outer-test finalization.
SHAP is not used for feature selection, tuning, optimizer search, or model
choice. Fold explanations aggregate mean absolute SHAP values by original
feature.

The compact runner writes one checksummed, multi-panel mean-absolute-SHAP bar
plot per outer fold and records per-method explanation sample counts.

## Outer-fold metric aggregation

MCC is the single primary evaluation metric for all eight methods
(`primary_metric: mcc`). F1, accuracy, precision, sensitivity, specificity,
ROC-AUC, average precision, and Brier score remain secondary metrics.

The row-level metrics (threshold-based MCC, F1, sensitivity,
specificity, precision and accuracy, plus Brier score) are calculated once from pooled
out-of-fold predictions. This gives each original observation one contribution
to the confusion counts and probability score. Duplicate predictor profiles
are retained as distinct dataset rows; group-aware splitting prevents a
profile from crossing folds, but does not collapse repeated records.

ROC-AUC and average precision are ranking metrics and are reported as the
unweighted arithmetic mean of their per-fold values. Scores from different
fold-specific models are not pooled for ranking because their scales are not
guaranteed to be comparable. Pooled ROC-AUC and pooled average precision are
therefore omitted.

For every metric, the report also records the unweighted outer-fold mean and
sample standard deviation (`ddof=1`) across defined fold values. These
fold-level summaries are descriptive; they are not confidence intervals or
tests of statistical significance. Degenerate single-class fold ranking
metrics are excluded from that metric's fold summary and the included-fold
count is recorded. With the approved single repeat, there is no cross-repeat
averaging; if repeats are introduced in a separately approved protocol, the
configured rule is to summarize within each repeat before averaging repeat
summaries. The same aggregation policy applies to all eight methods.

Production runs write `results/aggregate_metrics.json`, which is reproduced
from the per-fold prediction records and included in the manifest checksum
inventory. Diagnostic runs do not emit a cross-fold aggregate.

## Execution identity and diagnostic

The isolated runner loads only this configuration; it does not invoke the
legacy primary/sensitivity runner. Its manifest hashes the semantic YAML
configuration, raw dataset, pilot reports, implementation files, split
identities, and output artifacts. Diagnostic mode runs fold 0 with a 2-request
per-run cap, marks all outputs as non-research diagnostics, and does not
overwrite legacy results. Full execution requires the explicit CLI confirmation
gate plus a one-use execution capability and
`execution.full_main_experiment_authorized: true`. The checked-in config
remains false; neither ordinary config loading nor a caller-provided boolean
creates authorization. Direct API production calls are subject to the same
gate. The nested outer-fold orchestrator also requires a private run-scoped
permit for compact production calls. The compact runner has no resume mode,
and a fresh confirmation is required for every run or restart. No production
execution was started during validation.

## Confirmed, implementation, pilot, and limitation distinctions

- Confirmed: dataset scope, CV, runs, budget, population, alpha, objective,
  cache policy, and SHAP purpose.
- Implementation decisions: 10 population, two-run lowest-fitness aggregation,
  exact-fit cache disabled.
- Approved pilot-based practical choice: 50 RF trees in fitness, inner
  validation, and final outer-fold modeling.
- Limitation: neither small pilot establishes a universally optimal tree count
  or statistical superiority for 50 trees.
