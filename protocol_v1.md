# Protocol v1: DRAFT (not yet locked)

*Version 1.0-draft, 2026-12-21. Machine-readable twin: `configs/protocol_config.yaml`.*
**Lock condition (gate G3):** official raw files obtained, hashed and audited (Phase 1), and the dataset acceptance decisions recorded. Until then the protocol may be revised; every revision goes into `decision_log.md`. After locking, changes are deviations and must be timestamped and justified.

## 1. Research question (unchanged from master spec)
How reliably can hybrid filter–wrapper feature selection identify compact, stable and predictive feature subsets in small clinical tabular datasets under leakage-resistant evaluation?

Primary hypothesis, tested and not assumed: MI + wrapper selects fewer predictors while maintaining or improving MCC relative to ALL, MI-only and wrapper-only.

## 2. Datasets and targets (subject to the Phase 1 audit)
Each dataset is a separate task. Diseases are never pooled. Positive class = disease present.

| Key | Target rule | Inclusion status |
|---|---|---|
| ckd_uci_336 | `ckd` → 1, `notckd` → 0 | pending audit (B1) |
| cleveland_uci_45 | `num` ∈ {1,2,3,4} → 1, 0 → 0 (documented on the UCI page) | pending audit (B1) |
| early_diabetes_uci_529 | `Positive` → 1, `Negative` → 0 | pending audit (B1); check the repository's missing-value discrepancy |
| ckd_risk_factor_uci_857 | — | reserve only; not used unless a primary dataset fails |

Leakage-risk features flagged a priori (`src/data/registry.py`): CKD `sc`, `bu`, `al`, `sg` (possible target proxies, since CKD diagnosis is defined partly through these measures) and `hemo`, `pcv`, `rc` (consequences of CKD); Cleveland `thal` and `ca` (diagnostic work-up timing). **Primary analysis keeps all predictors**, because the task is a retrospective benchmark, not a deployable screening model. **This decision needs supervisor review** (decision D010).

## 3. Validation (nested)
- Outer: RepeatedStratifiedKFold(5 splits, 2 repeats, random_state = 2026) → J = 10 outer test folds per dataset.
- Inner: StratifiedKFold(3, shuffle; seed = crc32 of dataset/repeat/fold), shared by every method within an outer fold.
- Every learned step is fitted on training rows only: imputation, one-hot categories, MI ranking, pre-filter, wrapper search, k and seed choices. Verified by `tests/test_no_leakage.py`: corrupting outer-test X and y leaves every selection unchanged.
- The outer-test fold is used once, for final predictions, metrics and SHAP.
- Minimum-class check: before locking, confirm each inner validation fold has ≥10 minority cases (audit field `min_minority_in_inner_validation_fold`).

## 4. Preprocessing
Column-wise: numeric → training median; categorical → training mode, then one-hot (unseen levels → all zeros). No scaling (trees only), no resampling, no class weights. Selection works at the **original-variable** level: a one-hot group is selected or dropped as a whole. Counts are reported at both original and encoded level.

## 5. Methods (identical interface)
| ID | Definition |
|---|---|
| ALL | all predictors |
| MI | top-k by MI; k ∈ {⌈.25p⌉, ⌈.5p⌉, ⌈.75p⌉} chosen by inner-CV MCC, with MI refitted in each inner-train fold; ties → smaller k |
| BPSO / BGWO / BGA | wrapper over all p predictors |
| MI+BPSO / MI+BGWO / MI+BGA | wrapper over the top ⌈0.5p⌉ (min 3) predictors by MI fitted on the outer-train partition |

**Optimizers** (`src/feature_selection/optimizers.py`):
- **BPSO** (Kennedy–Eberhart 1997 form): w 0.9→0.4 linear, c1 = c2 = 2, |v| ≤ 6, S-shaped sigmoid.
- **BGWO** (bGWO2, Emary et al. 2016): a 2→0, sigmoid(10(x−0.5)).
- **BGA**: tournament (size 3), uniform crossover (0.9), bit-flip mutation (1/m), elitism 2.

All three use population 20 and Bernoulli(0.5) initialisation. Empty subsets are repaired by switching on one random bit.

**Budget:** 300 *unique* classifier evaluations per run, equal for all optimizers. Each evaluation is 3 inner RF fits. Cache hits are free and counted separately. Hard stop at 5 × ⌈B/pop⌉ iterations; the actual evaluation counts are always reported.

**Fitness:** F(S) = α(1 − MCC_innerCV(S)) + (1 − α)|S|/m, where m = candidate count after any pre-filter. This is a weighted *single-objective* fitness, **not** multi-objective optimisation. Primary α = 0.95. Degenerate MCC (constant predictions) is set to 0 and logged.

**Seeds:** 3 independent optimizer runs per outer fold. The final subset is the run with the lowest inner fitness, which uses inner information only. All runs are also evaluated on the outer fold as a secondary result, not used for any decision.

**α choice (decision D007):** choosing α by inner CV is circular, because the fitness value depends on α. Doing it properly needs a third nested level, which is computationally infeasible. α = 0.95 is therefore fixed in advance, and {0.90, 0.98} are run as a **predeclared sensitivity analysis** (repeat 0, one run). This is a documented narrowing of spec 6.5, which allowed the grid to be assessed inside inner CV.

## 6. Classifiers
- **Fitness classifier:** RF with 300 trees.
- **Final classifiers:** RF with 300 trees, and XGBoost (300 rounds, depth 3, η 0.05, subsample 0.8, colsample 0.8).

Hyperparameters are fixed and not tuned (spec 6.6 asks for limited tuning). Subsets are found with RF fitness, so they may not transfer to XGBoost; reporting both quantifies this.

## 7. Metrics and analysis
- **Primary metric:** MCC at a fixed 0.5 threshold.
- **Secondary metrics:** F1, sensitivity, specificity, precision, ROC-AUC, average precision (sklearn step-wise AP, positive class 1), Brier score.
- **Estimand:** mean over the J = 10 outer folds, with SD and a corrected-t 95% CI. Pooled out-of-fold MCC per repeat is reported separately and labelled as such.
- **Paired comparisons:** corrected resampled t-test (Nadeau & Bengio 2003; Bouckaert & Frank 2004) on fold-level MCC differences. Holm adjustment within each dataset × model over the predeclared family of 12 comparisons: hybrid vs ALL, hybrid vs MI, hybrid vs its wrapper-only counterpart, and the 3 optimizer pairs among wrapper-only methods. Effect sizes are reported as ΔMCC with CI, Cohen dz, and win/tie/loss counts.
- **Stability:** pairwise Jaccard across outer folds and across seeds within a fold, per-feature frequency, and the Nogueira Φ estimator.
- **SHAP:** RF TreeExplainer on outer-test rows, one-hot groups summed per variable, with cross-fold SD/CV and rank variation.
- **Exploratory, labelled as such:** convergence curves (budget sensitivity), MI-k choices, and SHAP-vs-frequency correlation.

## 8. Compute plan (from the synthetic pilot)
0.13 s per fitness evaluation (n = 400, p = 24) gives about 12 min per outer fold for the primary experiment: ≈ 6.1 CPU-h primary + 2.0 CPU-h sensitivity ≈ 4 h wall time on 2 cores. If the real data give a materially different per-evaluation cost, the budget is re-estimated **before** any outer result is inspected, and any change is logged as a deviation.
