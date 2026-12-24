# Decision Support Report

**Project:** A Comparative Evaluation of Hybrid Filter-Wrapper Feature Selection for Reliable Clinical Machine Learning

**Status:** Draft decision support only. No implementation changes are recommended until supervisor approval. This report uses evidence visible in the workspace. It does not assert unsourced clinical or bibliographic facts and does not report experimental results.

**Scope:** This report addresses the five approval gates:

1. strict nested cross-validation;
2. CKD proxy variables;
3. class imbalance;
4. statistical testing; and
5. literature provenance.

The project is also currently blocked on official data: the official raw/interim datasets are absent from the workspace snapshot, and the completed experiments are synthetic dry runs.

---

## Executive recommendations

| Decision | Recommended working position | Confidence | Supervisor decision needed |
|---|---|---|---|
| Nested CV for hybrid MI | Refit the MI prefilter within every inner-training partition. Each inner fold then evaluates wrappers using candidates learned only from that inner-training partition. Keep outer-test rows completely separate. | High, subject to protocol cost/interpretability review | Yes |
| CKD variables `sc`, `bu`, `al`, `sg` | Do not include or exclude based on the audit alone. Define the clinical prediction timing/task, obtain authoritative dataset-variable and measurement-time documentation, and then make a predeclared inclusion/exclusion policy. | High for “do not decide yet”; clinical evidence required | Yes |
| Class imbalance | Keep no resampling and no cost weighting as the primary, prespecified model-comparison strategy unless a clinical deployment cost or class-weight policy is independently justified. Use fold-local class weighting and threshold/calibration analyses as prespecified sensitivity analyses, not silent replacements. | Moderate; supervisor/clinical-policy input matters | Yes |
| Statistical testing | Keep fold-level paired effect estimates and corrected resampled t-test as a secondary prespecified comparison, but do not treat it as an ideal repeated-CV inferential solution. Report paired differences, corrected intervals, effect sizes, fold/repeat counts, and multiplicity. Consider a dependence-aware repeated-CV mixed model or cluster/bootstrap procedure where assumptions permit. | Moderate | Yes |
| Literature provenance | Treat P23, P26, P27, P28, P35 and also P22/P29/P34/P11/P05 caveats as unresolved until the stated publisher, DOI, catalogue, or full-text evidence is obtained. Do not use unresolved records to support strong bibliographic or substantive claims. | High | Yes, as to thesis inclusion |

---

# 1. Strict nested cross-validation design

## 1.1 Current hybrid MI feature-selection workflow

For each outer training partition, [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py) performs:

1. one outer split into outer-train and outer-test;
2. inner `StratifiedKFold` splits of outer-train;
3. fold-safe preprocessing matrices for inner folds;
4. for MI baseline:
   - MI is computed in each inner-training partition;
   - k-grid values are evaluated on inner validation partitions;
   - k is selected;
   - a final MI model is fit on outer-train;
5. for the hybrid:
   - `outer_mi = mi_scores(Xtr, ytr, ...)` is fit on **all outer-training rows**;
   - top `ceil(prefilter_fraction * p)` features are retained;
   - wrapper searches candidates for budgeted inner-CV fitness;
6. the chosen final mask is applied to an outer-train/outer-test preprocessing fit;
7. outer-test is used for the final metric, prediction, and SHAP calls.

Relevant locations:

- inner splits: [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:66-70)
- inner MI baseline: [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:87-100)
- hybrid outer MI and candidate set: [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:99-108)
- wrapper fitness: [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:118)
- outer test: [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:139-166)

The [protocol](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml) defines 5 outer splits, 2 repeats, and 3 inner splits.

## 1.2 Exactly where inner-validation optimism occurs

The main concern is not outer-test leakage. The concern is that `outer_mi` is learned from **all outer-training observations**, including observations held out in individual inner splits.

At [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:99), MI is fit using outer-train `ytr`. Then [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:106-108) uses the resulting ranking to construct `pref_idx`. That candidate set is subsequently used for inner-CV wrapper fitness at [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:118).

Therefore, inner-validation observations influence the hybrid candidate set before their performance is used in the inner wrapper estimate. This produces:

- a search-space selection step that is shared across inner folds;
- possible in-sample selection of the candidate set;
- optimistic inner wrapper estimates relative to a pipeline that would be fully refitted on each inner-training partition;
- not necessarily biased outer-test estimates, because outer test remains untouched, but potentially biased inner-CV model/feature-set selection.

It is distinct from the outer-test corruption test. The existing [test_no_leakage.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_no_leakage.py) corrupts outer-test data and is useful for detecting outer-test influence, but it does not test inner-fold candidate-set independence.

## 1.3 Leakage-resistant alternatives

### Recommended: strict per-inner-fold hybrid prefilter

For each outer fold:

1. Create inner folds.
2. For each inner fold \(i\):
   1. fit preprocessing on inner-train \(i\);
   2. fit MI on inner-train \(i\);
   3. choose candidate set \(C_i\) using the fixed prefilter rule (or, if tuned, a fully nested rule);
   4. run wrapper-only or wrapper fitness only within \(C_i\);
   5. evaluate on inner-validation \(i\).
3. Use inner-fold results to select a policy (fixed k/prefilter fraction, or an explicitly reported rule).
4. Refit the selected policy on full outer-train.
5. Evaluate once on outer-test.

For the wrapper to be strictly nested, candidate sets should not be learned using inner-validation rows. If candidate sets differ across inner folds, inner-CV wrapper estimates should be compared carefully because the candidate spaces differ. The outer-train refit should remain possible and the fixed final rule must be explicitly defined.

### Alternative A: outer-train fixed prefilter

Fit MI once on outer-train and use that fixed candidate set for all inner folds. This is more like a fixed preprocessing/prefilter stage. It is simpler and avoids inner-validation influence **within the outer fold** only if the candidate set is genuinely not tuned using outer-train inner-validation performance. Its inner estimate is still not a fully nested pipeline refit, but it can be defensible if the candidate set is predeclared and fixed independently of outer-train labels.

This alternative should not be described as strictly nested merely because preprocessing is outside inner-CV.

### Alternative B: nested MI k/prefilter tuning

At each inner fold:

- candidate-set fraction/k is selected using data nested within inner-train;
- outer wrapper and/or final policy are reported using an additional nested loop.

This is stronger but substantially more complex and can multiply MI and inner-CV work.

### Alternative C: prespecify candidate set

Use literature-, clinical-, or protocol-derived candidate variables and/or a fixed universal prefilter fraction independent of labels. This avoids data-driven MI in the inner loop but is less data-adaptive.

## 1.4 Computational implications

The current hybrid prefilter MI fit is once per outer fold. Strict per-inner-fold refitting adds, in the current 3-inner-fold design:

- approximately 3 MI fits for each outer fold instead of 1;
- a candidate set for each inner fold;
- no change to wrapper “unique subset” budget if each inner fold's wrapper is separately scored, although the number of candidate matrices and RF fits remains the same count per evaluation;
- inner MI computation is usually much smaller than wrapper RF/CV cost.

Using the current nominal outer 5 x 2 design, 3 optimizers, hybrid and wrapper-only arms, and 300 unique evaluations:

- one inner wrapper evaluation can fit an inner-fold classifier 3 times;
- therefore 300 unique subsets correspond to 900 fold/classifier fits per optimizer run if all 300 are scored (before cache effects);
- hybrid strict nested prefiltering can multiply MI preprocessing but should not be assumed to multiply wrapper 300-evaluation budgets unless candidate-set-specific runs are independently executed;
- 3 optimizer runs and outer folds can dominate runtime.

The exact project estimate cannot be reported from workspace evidence; only synthetic/pilot estimates are present and should not be generalized to official data or hardware.

## 1.5 Required code changes

If strict per-inner-fold prefiltering is approved:

- move hybrid MI candidate derivation into an inner-fold loop;
- represent candidate sets for each inner fold and outer fold in output;
- separate:
  - MI rank fit;
  - prefilter candidate set;
  - wrapper search;
  - inner fold validation;
- preserve and log candidate-set size and selected features;
- retain outer-train refitting policy;
- ensure outer MI is not used for hybrid candidate sets unless an explicit fixed-policy alternative is approved;
- update runtime and budget tables to distinguish MI operations from classifier wrapper fits;
- update [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py) and [test_no_leakage.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_no_leakage.py).

## 1.6 Required tests

- Corrupt inner-validation labels and verify that inner-fold MI candidate sets do not change.
- Corrupt inner-validation predictors and verify the same.
- Vary inner-training partitions and verify candidate sets are refitted consistently.
- Synthetic known-label experiment that demonstrates whether the current outer-MI prefilter produces optimistic inner wrapper fitness.
- Test candidate-set differences and ensure wrapper only searches permitted candidates.
- Test every inner fold has preprocessing/MI state fitted only on its inner-train rows.
- Test outer-test corruption leaves selection decisions unchanged.
- Test 1, 2, and 3 inner folds if protocol edge cases are supported.
- Verify reported n_evals, n_classifier_fits, and MI operations are internally consistent.

## 1.7 Supervisor approval requirement

Approval should cover:

- per-inner-fold MI versus a fixed outer-train prefilter;
- whether prefilter fraction can remain fixed or must be nested/tuned;
- whether final feature-set policy is based on inner-fold consensus or outer-train refit;
- acceptable extra computational cost;
- interpretation of candidate sets that vary by inner fold.

---

# 2. CKD proxy variables: `sc`, `bu`, `al`, `sg`

The workspace identifies these variables in [registry.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/data/registry.py):

- `sc`: serum creatinine;
- `bu`: blood urea;
- `al`: albumin;
- `sg`: urine specific gravity.

The registry also contains leakage notes. It is not sufficient to classify these variables solely from names; authoritative dataset documentation and a statement of measurement timing are required.

## 2.1 Clinical meanings and possible relationship with CKD

These are clinical interpretations based on general domain knowledge, not workspace-cited evidence:

| Variable | General meaning | Relationship to CKD/target | Leakage concern |
|---|---|---|---|
| `sc` | Serum creatinine, a blood marker of kidney filtration and muscle metabolism. | Strongly kidney-disease relevant and often used in estimated kidney function. It may be near a diagnostic or staging pathway rather than an independent pre-disease risk predictor. | Could be a target proxy if CKD status or eGFR-derived diagnosis was established using creatinine or related kidney measures. |
| `bu` | Blood urea/urea nitrogen (wording and units depend on dataset and source). | Blood urea can rise with impaired kidney clearance and is associated with kidney dysfunction. It is affected by nonrenal factors, so it is not kidney-function-specific. | Could be strongly associated with diagnosis, but its position relative to target ascertainment must be established. |
| `al` | In the UCI CKD dataset context, likely urinary albumin/albumin level (often represented as urine albumin categories). | Albuminuria is a central CKD assessment/damage marker. | If classed/diagnosed using albuminuria or kidney damage criteria, may be a direct part of the target/diagnostic work-up. |
| `sg` | Urine specific gravity, a measure of urine concentration. | Can reflect renal concentrating ability and hydration, and is kidney/disease relevant but less specific than creatinine or albumin. | Not automatically leakage, but timing and relationship to diagnosis matter. |

No inclusion/exclusion conclusion should rely on these brief meanings alone.

## 2.2 Evidence needed before deciding

Required evidence:

1. official UCI CKD data dictionary and variable definitions;
2. units and possible encoded values for `sc`, `bu`, `al`, and `sg`;
3. original source/collection protocol;
4. whether samples were diagnostic cases/controls and whether variables were collected before or after diagnosis;
5. whether CKD target labels derive from creatinine, eGFR, albuminuria, diagnostic criteria, or specialist diagnosis;
6. whether `al` means urine albumin/albuminuria in this dataset and how it is encoded;
7. prediction timing intended by the thesis: screening, risk assessment, diagnostic support, or post-test classification;
8. clinical policy regarding whether laboratory testing variables are available at deployment time;
9. sensitivity analysis estimates should not be used as the sole reason to include or exclude; clinical and temporal validity should dominate.

The workspace [FINAL_HANDOVER_REPORT.md](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/FINAL_HANDOVER_REPORT.md) specifically flags D010 and possible near-ceiling performance. That is not evidence of leakage or poor validity; it is a reason to audit.

## 2.3 Analytical options

- **Full planned feature set:** use all variables except those definitively excluded.
- **Restricted screening set:** remove only variables established to be unavailable or inappropriate at the stated prediction time.
- **Leakage-aware diagnostic support set:** include variables appropriate to the diagnostic task while documenting that the task is not pre-diagnostic screening.
- **Proxy-sensitivity analysis:** run predeclared full-versus-restricted sets, but do not posthoc select the better set and call it primary.
- **No automatic exclusion:** if variables are appropriate for a post-test diagnostic-support task, document rather than remove.

## 2.4 Required code changes

- add dataset-level variable policy to configuration;
- block wrapper/MI/SHAP if excluded variables appear;
- record included/excluded variables in every result unit;
- support alternative prespecified CKD feature manifests;
- add target-as-proxy audit checks only after authoritative evidence is obtained;
- add explicit clinical task/prediction timing in protocol metadata.

## 2.5 Required tests

- policy manifest test ensuring excluded variables cannot enter masks;
- two prespecified CKD configurations (full/restricted) produce separate, correctly labeled runs;
- no silent fallback if a policy is missing;
- parser test verifies `sc`, `bu`, `al`, `sg` are mapped to the correct variables and units/categories;
- official dataset audit test validates values/domains and missingness;
- report that full/restricted results are sensitivity analyses, not interchangeable primary outcomes.

## 2.6 Supervisor approval requirement

A clinical supervisor or domain expert should approve:

- intended prediction task and time;
- available-at-deployment variables;
- any variable exclusion; and
- whether a proxy-sensitivity study or separate clinical task is required.

This is not an ML-only exclusion decision.

---

# 3. Class imbalance

The current:

- final RF [factory.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/models/factory.py) uses `class_weight=None`;
- final XGBoost [factory.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/models/factory.py) has no imbalance parameter;
- fixed 0.5 threshold is in [protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml);
- MCC is primary.

## 3.1 Comparison

| Approach | Advantages | Risks | Fold-safety requirements |
|---|---|---|---|
| No resampling | Preserves observed prevalence; simplest and least intrusive; often appropriate for natural deployment prevalence; fixed-threshold metrics can be interpreted directly. | Minority-class performance may be poor; MCC/fixed threshold can reflect prevalence and operating-point mismatch. | None, but no dataset-wide prevalence manipulation. |
| Class weighting | Less synthetic data; relatively simple; can increase minority sensitivity; can be applied inside training. | Changes effective objective and possibly calibration/threshold; RF and XGBoost implementations are not fully equivalent; choosing weights can be tuned on validation or made prevalence-aware. | Weights derived only from inner/outer-train labels, algorithm-specific mapping, no outer-test use. |
| SMOTE or oversampling | Can add minority examples or synthetic diversity for flexible classifiers. | Adds a synthetic-data pipeline stage; risks leakage if fit globally; can distort calibration and neighborhood structure; unsuitable for some categorical or mixed-type encodings; nearest-neighbor synthesis can leak fold-local relationships. | Fit only on inner-train; apply same transform to inner validation; no global SMOTE. Then refit outer-train and validate outer-test. |

## 3.2 Recommended primary strategy

**Recommended primary:** no resampling and no cost weighting, unless a clinical deployment policy specifically defines differential costs.

Reasons:

- it preserves the observed clinical prevalence and avoids unverified synthetic samples;
- it is easier to compare across feature-selection methods;
- class weighting would introduce algorithm-specific objectives and potentially change 0.5-threshold interpretation;
- SMOTE adds substantial pipeline and categorical/mixed-type complexity for limited tabular evidence.

This does not mean imbalance should be ignored. The primary should include:

- class counts;
- MCC, sensitivity, specificity, precision, AP/PR-AUC and ROC-AUC;
- confusion matrices;
- threshold-independent metrics;
- calibration/Brier score;
- an explicitly prespecified imbalance sensitivity analysis.

A supervisor/clinical stakeholder may reasonably prefer class weighting or threshold-adjustment if false negatives have defined clinical cost. In that case class weighting or threshold selection should be formally incorporated and validated, not chosen posthoc.

## 3.3 Alternative approaches

### Class weighting as primary

Use balanced training weights derived solely from training partitions. For RF, `class_weight="balanced"` or explicit fold-local weights; for XGBoost, a documented `scale_pos_weight` policy. Verify notional equivalence is explicitly stated; implementation defaults are not inherently identical.

This is useful when sensitivity for the minority class is a priority. It changes threshold semantics and calibration, so report more than MCC.

### SMOTE as primary or sensitivity

Apply SMOTE only inside inner training. One-hot/categorical treatment must be explicit. If official tabular variables are mixed, nearest-neighbor synthesis and categorical encoding require careful validation. It should not be used across outer or inner test partitions.

### Threshold/cost adjustment

No resampling, with a prespecified threshold or cost rule chosen on inner-CV training only. It is a different operating-point choice and not simply a fixed 0.5 classification.

## 3.4 Required code changes

- add one explicit imbalance policy to experiment configuration;
- implement one policy consistently at fold training time;
- if no resampling, explicitly log `none`;
- if weighting, derive weights from training partition and log counts/weights;
- if SMOTE, integrate as a training-only pipeline step with encoded-category policy;
- ensure final outer-train fit and inner fitness use the approved policy consistently;
- do not tune primary imbalance policy on outer-test.

## 3.5 Required tests

- test 90:10 and 99:1 synthetic imbalance;
- verify resampling/weight fitting never sees validation or test rows;
- verify SMOTE support/unsupported categorical values;
- verify no resampling changes sample counts;
- verify class-weight values from inner-train labels;
- test fixed 0.5, threshold-independent, and prespecified threshold alternatives;
- test XGBoost and RF policies remain comparable and explicitly documented;
- test that corrupting a validation partition cannot change training imbalance parameters.

## 3.6 Supervisor approval requirement

Supervisor/clinical approval is needed for:

- primary no-resampling strategy;
- whether a false-negative/false-positive cost or minority sensitivity target exists;
- whether deployed prevalence should be preserved;
- whether class weighting or threshold adjustment is clinically preferable.

---

# 4. Statistical testing

## 4.1 Current corrected resampled t-test

[stats.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/stats.py) implements:

\[
t = mean(d) / sqrt((1/J + n_test/n_train) var(d))
\]

for paired fold differences, with J-1 degrees of freedom and Holm-adjusted p-values.

This is the commonly described corrected resampled t-test/Nadeau-Bengio correction. [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py) and [protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml) predeclare corrected resampled t for fold-level MCC differences.

## 4.2 Limitations

- Repeated-CV fold estimates are not independent: training sets overlap and the same observations occur across training/test partitions.
- The correction is an approximation and can be inappropriate if assumptions or resampling overlap structure are substantially violated.
- J=10 in the nominal protocol has low power and variable fold estimates; nonsignificance is not equivalence.
- Variance can be dominated by a few folds or repeated splits.
- Paired differences can be affected by feature-selection/model stochasticity.
- The corrected test is not necessarily valid for arbitrary estimands or pooled OOF metrics.
- Holm controls within the predeclared family under relevant assumptions, but not all protocol-wide or exploratory comparisons.
- P-values do not convey effect magnitude or fold/repeat structure.
- Pooled OOF MCC across repeats should not be silently substituted for the fold-level estimand.

## 4.3 Recommended reporting strategy

### Primary descriptive analysis

For each dataset/model:

- paired fold/repeat MCC differences;
- mean and median paired difference;
- empirical fold/repeat distribution;
- corrected 95% confidence interval or a predeclared robust interval;
- Cohen dz or another method comparison effect size;
- number of wins/ties/losses;
- J, n_train, n_test;
- multiplicity family and adjusted p-values.

The project should label corrected resampled t-test results as approximate and secondary unless a stronger validation is prespecified.

### Pooled OOF analysis

Keep pooled OOF MCC secondary/exploratory or explicitly justify the estimand. Do not present it as independent from fold-level analysis.

### Dependence-aware alternatives

Possible alternatives:

- a repeated-CV mixed-effects model with method fixed effect and fold/repeat/dataset structure;
- cluster/bootstrap or paired fold-based bootstrap with repeat/fold resampling appropriately structured;
- a permutation test with paired method assignments, if the resampling and null structure can be justified;
- Bayesian hierarchical models, if priors and reporting are scientifically/clinically justified.

Any alternative must account for repeated-CV dependence and should be prespecified. No method can be selected simply because it gives significance.

## 4.4 Recommended use of corrected resampled t-test

Keep it as a **prespecified secondary/diagnostic test** only if:

- the exact resampling correction assumptions are documented;
- n_train/n_test and J are recorded;
- paired differences, not independent model summaries, are tested;
- Holm family is exact;
- result is presented with CI/effect size and low-power caveat.

It should not be the sole basis for claiming superiority.

## 4.5 Required code changes

- store repeat and fold identifiers in paired analysis inputs;
- prevent accidental pooling of repeat/fold observations;
- validate J and n_train/n_test dimensions;
- report effect size and CI even when p is missing;
- implement the chosen primary/dependence-aware analysis only after approval;
- explicitly label pooled OOF vs fold-level analyses;
- ensure Holm families are read from protocol and no undeclared comparisons enter them.

## 4.6 Required tests

- exact reference examples for corrected t and Holm;
- known null/synthetic paired folds to assess calibration;
- simulations of repeated-CV overlap/dependence;
- test J=1, constant differences, zero variance, very small J;
- verify repeat/fold identifiers are not lost in pivoting;
- verify pooled OOF is not mistaken for J independent observations;
- test multiplicity family boundaries.

## 4.7 Supervisor approval requirement

Approval should cover:

- fold-level versus pooled OOF primary estimand;
- use of corrected t-test as secondary;
- whether a mixed model/bootstrap/permutation is feasible and accepted;
- wording for non-significant and low-power results;
- prespecified multiplicity family.

---

# 5. Literature provenance

## 5.1 Provenance status

The workspace's bibliographic data should be divided into:

- **verified from the sources stated in papers.csv,** subject to institutional/full-text checks;
- **verified only partially or through abstract/landing-page metadata;**
- **unresolved/unverified for thesis use.**

The workspace [search_log.md](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/literature/search_log.md) states that the search was limited, general-web, non-exhaustive, and not systematic. The [FINAL_HANDOVER_REPORT.md](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/FINAL_HANDOVER_REPORT.md) flags unresolved fields.

## 5.2 Resolved/verified references that should remain subject to normal citation checking

No record should be called definitively verified solely by a workspace label. Normal publisher/PDF/crossref checks should still be performed for:

- P01-P21, P25, P30-P34, P36-P37, except where [papers.csv](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/literature/papers.csv) contains a specific unresolved caveat.

The workspace's stronger provenance notes include FT-auto records P21/P23/P24/P25 and source-page/PDF checks for many others. “Verified” below means only “apparently source-checked in workspace,” not “guaranteed correct citation.”

## 5.3 Every unresolved record visible in the workspace

| Record | Unresolved issue | Evidence needed to verify | Status |
|---|---|---|---|
| P23 | Exact title not captured; [papers.csv](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/literature/papers.csv) contains only “title not captured verbatim.” | Publisher HTML/PDF title page, full author list, exact year/volume/article number, DOI 10.1038/s41598-023-49962-w, and full-text methods/results. | Unverified for title/citation; methodological extraction must not be used without full-text verification. |
| P26 | Journal name is inferred from DOI/publisher rather than independently verified. | Springer/doi record and PDF header for exact article title, authors, year, journal, volume, issue/pages/article number. | Partial metadata only. |
| P27 | Co-authors are not captured (`et al.`). | Emerald/DOI publisher record and PDF for exact full author list, title, year, journal, volume/pages/article number. | Unverified/incomplete. |
| P28 | Publication year uncertain (UCI lists dataset 2019; chapter first online 2019/2020; record says 2020). | Springer DOI/page metadata, chapter copyright/first-online date, and exact proceedings/book volume. | Unverified year/status. |
| P35 | Dataset creators/author entity not captured; DOI absent; intro Detrano citation DOI not verified. | Official UCI page/API, dataset citation block/DOI, Cleveland provenance and creators/contributors, and independently verified Detrano et al. citation/DOI if used. | Unverified dataset citation; contents may be used only with cautious source wording. |
| P22 | Full-text fetch failed; P22 status is abstract/landing-page and CKD relationship in extraction is partially inferred. | Full-text PDF/publisher page, exact title/authors/year, dataset actually used, preprocessing/validation methods, and results. | Unverified substantive extraction. |
| P29 | Venue quality uncertain and volume_pages has `1-?`; venue not robust. | Publisher/database record, article PDF, exact journal title, volume/issue/pages, publication status and indexing/peer-review context. | Unverified/incomplete. |
| P34 | UCI metadata conflict: repository summary says missing values “Yes,” while variable table may say no. | Official UCI API/data dictionary and actual downloaded official file; reconcile metadata with missing-value tokens and dataset release. | Dataset metadata unresolved. |
| P11 | Workspace handover says pages are 4765-4774 in NeurIPS metadata, while a later Nature paper is said to cite 4768-4777; pages should be checked. | NeurIPS record/PDF page labels and publisher metadata for exact page range and citation. | Citation details require final check. |
| P05 | Correction notice 10.1136/bmj.q902 noted, mainly affiliations. | BMJ current HTML/PDF and correction notice; exact statement of whether citation details/authorship require amendment. | Mostly verified, one correction check remains. |
| P20 | Pages from a KSEM reference list plus repository header; exact bibliography should be reconciled. | Publisher/IEEE record and PDF for exact pages and bibliographic fields. | Partial provenance; not explicitly “verify” in papers.csv but should be checked. |
| P33/P34/P35 dataset records | Dataset creators/DOI/citation metadata should be reconciled. P33 has a DOI in [papers.csv](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/literature/papers.csv), P34 DOI, P35 DOI absent. | Official UCI citation export/API and downloaded official dataset metadata. | P33/P34 apparently source-linked, P35 unresolved; P34 conflict. |

Additional unresolved or weak records:

- P36 is a preprint and should not be presented as peer-reviewed evidence.
- P37 is an arXiv preprint and background-only.
- P13 is MD evidence and Scilit/Crossref-derived provenance, so it should not exceed the support of its metadata.
- P29 and P32/P30/P37/P36 should have venue/preprint status explicitly stated where cited.

The “verify fields still marked in papers.csv” should be treated as unresolved for thesis citation. P23, P26, P27, P28, P35 are the clearest explicit incomplete records.

## 5.4 Separate verified and unverified references

### Workspace-source-checked / generally usable with final publisher verification

Examples include P01-P10, P12-P19, P21, P24, P25, P30-P34, subject to the caveats above and normal DOI/PDF verification.

P21 and P24 are FT-auto and should be checked against PDF for numerical claims. P25 is FT-auto and full-text extraction should be checked for numerical and methodological claims.

### Unverified or incomplete, not for strong thesis claims

- P23: title incomplete.
- P26: venue inferred.
- P27: authors incomplete.
- P28: year ambiguous.
- P35: dataset authors/citation incomplete.
- P22: substantive extraction incomplete.
- P29: venue/bibliography incomplete.
- P34: official missing-value metadata conflict.

P36/P37 are identifiable preprints and can be cited only for appropriate preprint/background purposes.

## 5.5 Required code/document changes

No literature code change is strictly required until approval, but the following documentation controls are recommended:

- add a provenance status field: verified / source-partial / unresolved / preprint;
- do not call FT-auto “fully verified”;
- add DOI/title/author metadata check script or a manual checklist;
- generate bibliography only from an approved source of truth;
- distinguish “included in literature map” from “used as supporting evidence”;
- add a human-verification date and checker.

## 5.6 Required tests/checks

- parse every DOI/ISBN/URL and ensure each resolves or is recorded as unavailable;
- cross-check title, author, year, venue and volume/pages against publisher/PDF/Crossref;
- compile bibliography and fail on placeholder text such as “et al.” or “not captured” in citation-critical fields;
- ensure unresolved records are absent from claims marked “established,” “first,” or “gap”;
- separate full-text, abstract, preprint, and dataset provenance evidence levels;
- run a human spot-check of all included records.

## 5.7 Supervisor approval requirement

Supervisor approval should determine:

- which unresolved records may remain as background-only references;
- whether P23/P26/P27/P28/P35 should be excluded or retained after verification;
- whether literature-search limitations require thesis wording changes;
- whether the review remains “non-systematic / inspected sample” or should be upgraded.

---

# Cross-cutting approval and implementation sequence

No implementation should begin until the requested approval report is approved. If all decisions are approved, a defensible sequence would be:

1. approve protocol decisions and lock dates/versions;
2. obtain official datasets and source checksums;
3. implement strict hybrid nested-CV design;
4. implement CKD variable policy only after evidence review;
5. implement or explicitly preserve the imbalance policy;
6. implement the primary/dependence-aware statistical analysis;
7. resolve and separate literature records;
8. rerun parser, unit, integration, and official-data tests;
9. rerun official experiments only after protocol lock.

No experimental result should be reported as research evidence until official data, real-data audits, code tests, and literature provenance checks are complete.
