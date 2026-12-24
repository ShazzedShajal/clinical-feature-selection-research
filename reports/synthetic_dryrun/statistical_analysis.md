> **SYNTHETIC DRY RUN — NOT RESEARCH RESULTS.** Generated from `src/data/synthetic.py` with a reduced budget solely to verify that the pipeline runs end to end. Do not cite.

# Statistical analysis (auto-generated from raw unit files)

Source: `experiments/results_raw_synthetic`; completed primary units: 10.

Unit of analysis: outer test fold (J folds per dataset). Uncertainty: mean ± SD over folds, plus 95% CI from the corrected resampled t distribution (rho = n_test/n_train). These are fold-level means; pooled out-of-fold MCC per repeat is reported separately (`pooled_oof_mcc.csv`).

## Main performance (MCC primary)


### synthetic_ckdlike / random_forest

| Method | MCC mean ± SD [95% corr. CI] | ROC-AUC | PR-AUC | Sens | Spec | #features (reduction) | selection time (s) |
|---|---|---|---|---|---|---|---|
| ALL | 0.601 ± 0.068 [0.510, 0.692] | 0.901 | 0.934 | 0.901 | 0.673 | 24.0/24 (0%) | 0.0 |
| MI | 0.588 ± 0.061 [0.506, 0.670] | 0.891 | 0.928 | 0.880 | 0.691 | 13.2/24 (45%) | 0.6 |
| BPSO | 0.619 ± 0.045 [0.559, 0.679] | 0.898 | 0.929 | 0.882 | 0.722 | 12.4/24 (48%) | 11.2 |
| BGWO | 0.588 ± 0.042 [0.532, 0.645] | 0.892 | 0.922 | 0.882 | 0.688 | 13.1/24 (45%) | 11.1 |
| BGA | 0.626 ± 0.061 [0.544, 0.707] | 0.898 | 0.926 | 0.895 | 0.710 | 12.4/24 (48%) | 11.3 |
| MI+BPSO | 0.603 ± 0.056 [0.528, 0.677] | 0.884 | 0.913 | 0.855 | 0.741 | 6.6/24 (72%) | 10.9 |
| MI+BGWO | 0.628 ± 0.077 [0.524, 0.731] | 0.891 | 0.921 | 0.885 | 0.728 | 6.4/24 (73%) | 10.8 |
| MI+BGA | 0.597 ± 0.078 [0.493, 0.702] | 0.884 | 0.913 | 0.872 | 0.714 | 7.1/24 (70%) | 10.8 |

### synthetic_ckdlike / xgboost

| Method | MCC mean ± SD [95% corr. CI] | ROC-AUC | PR-AUC | Sens | Spec | #features (reduction) | selection time (s) |
|---|---|---|---|---|---|---|---|
| ALL | 0.656 ± 0.035 [0.610, 0.703] | 0.902 | 0.927 | 0.889 | 0.756 | 24.0/24 (0%) | 0.0 |
| MI | 0.630 ± 0.083 [0.518, 0.741] | 0.890 | 0.921 | 0.878 | 0.741 | 13.2/24 (45%) | 0.6 |
| BPSO | 0.638 ± 0.045 [0.578, 0.698] | 0.894 | 0.922 | 0.880 | 0.747 | 12.4/24 (48%) | 11.2 |
| BGWO | 0.605 ± 0.055 [0.532, 0.678] | 0.891 | 0.920 | 0.872 | 0.722 | 13.1/24 (45%) | 11.1 |
| BGA | 0.642 ± 0.041 [0.588, 0.697] | 0.900 | 0.928 | 0.893 | 0.734 | 12.4/24 (48%) | 11.3 |
| MI+BPSO | 0.618 ± 0.062 [0.535, 0.701] | 0.882 | 0.912 | 0.851 | 0.763 | 6.6/24 (72%) | 10.9 |
| MI+BGWO | 0.634 ± 0.085 [0.520, 0.747] | 0.892 | 0.920 | 0.878 | 0.744 | 6.4/24 (73%) | 10.8 |
| MI+BGA | 0.626 ± 0.075 [0.526, 0.727] | 0.883 | 0.911 | 0.861 | 0.760 | 7.1/24 (70%) | 10.8 |

## Paired comparisons (MCC; corrected resampled t-test, Holm within dataset × model)

Positive difference = first method better. With J = 10 folds and the Nadeau–Bengio correction, power is low; non-significance is not evidence of equivalence.


### synthetic_ckdlike / random_forest

| Comparison | ΔMCC [95% CI] | dz | W/T/L | p | p (Holm) |
|---|---|---|---|---|---|
| MI+BPSO - ALL | +0.002 [-0.107, +0.111] | 0.03 | 6/0/4 | 0.966 | 1.000 |
| MI+BGWO - ALL | +0.027 [-0.084, +0.138] | 0.32 | 6/1/3 | 0.596 | 1.000 |
| MI+BGA - ALL | -0.003 [-0.172, +0.165] | -0.03 | 5/1/4 | 0.964 | 1.000 |
| MI+BPSO - MI | +0.014 [-0.062, +0.091] | 0.25 | 5/1/4 | 0.682 | 1.000 |
| MI+BGWO - MI | +0.039 [-0.058, +0.136] | 0.54 | 7/1/2 | 0.385 | 1.000 |
| MI+BGA - MI | +0.009 [-0.093, +0.111] | 0.11 | 4/1/5 | 0.851 | 1.000 |
| MI+BPSO - BPSO | -0.016 [-0.068, +0.036] | -0.41 | 4/1/5 | 0.501 | 1.000 |
| MI+BGWO - BGWO | +0.039 [-0.053, +0.131] | 0.57 | 7/0/3 | 0.360 | 1.000 |
| MI+BGA - BGA | -0.028 [-0.151, +0.094] | -0.31 | 5/0/5 | 0.612 | 1.000 |
| BPSO - BGWO | +0.031 [-0.040, +0.102] | 0.58 | 8/0/2 | 0.355 | 1.000 |
| BPSO - BGA | -0.007 [-0.077, +0.063] | -0.13 | 4/2/4 | 0.834 | 1.000 |
| BGWO - BGA | -0.037 [-0.150, +0.075] | -0.45 | 4/0/6 | 0.471 | 1.000 |

### synthetic_ckdlike / xgboost

| Comparison | ΔMCC [95% CI] | dz | W/T/L | p | p (Holm) |
|---|---|---|---|---|---|
| MI+BPSO - ALL | -0.038 [-0.129, +0.052] | -0.57 | 2/0/8 | 0.362 | 1.000 |
| MI+BGWO - ALL | -0.023 [-0.143, +0.097] | -0.26 | 6/0/4 | 0.676 | 1.000 |
| MI+BGA - ALL | -0.030 [-0.128, +0.068] | -0.41 | 5/0/5 | 0.508 | 1.000 |
| MI+BPSO - MI | -0.012 [-0.130, +0.107] | -0.13 | 6/0/4 | 0.828 | 1.000 |
| MI+BGWO - MI | +0.004 [-0.123, +0.130] | 0.04 | 6/1/3 | 0.947 | 1.000 |
| MI+BGA - MI | -0.003 [-0.149, +0.143] | -0.03 | 5/0/5 | 0.961 | 1.000 |
| MI+BPSO - BPSO | -0.020 [-0.127, +0.087] | -0.25 | 4/0/6 | 0.685 | 1.000 |
| MI+BGWO - BGWO | +0.029 [-0.073, +0.131] | 0.38 | 8/0/2 | 0.542 | 1.000 |
| MI+BGA - BGA | -0.016 [-0.105, +0.073] | -0.24 | 3/2/5 | 0.694 | 1.000 |
| BPSO - BGWO | +0.033 [-0.039, +0.106] | 0.61 | 8/0/2 | 0.330 | 1.000 |
| BPSO - BGA | -0.004 [-0.067, +0.058] | -0.10 | 5/1/4 | 0.874 | 1.000 |
| BGWO - BGA | -0.038 [-0.118, +0.043] | -0.62 | 3/0/7 | 0.320 | 1.000 |

## Feature-selection stability (final subsets across outer folds)

| Dataset | Method | Jaccard mean ± SD | Nogueira Φ | Jaccard across seeds (within fold) |
|---|---|---|---|---|
| synthetic_ckdlike | ALL | 1.000 ± 0.000 | nan | nan |
| synthetic_ckdlike | BGA | 0.432 ± 0.079 | 0.173 | 0.417 |
| synthetic_ckdlike | BGWO | 0.434 ± 0.131 | 0.132 | 0.434 |
| synthetic_ckdlike | BPSO | 0.436 ± 0.111 | 0.177 | 0.429 |
| synthetic_ckdlike | MI | 0.546 ± 0.157 | 0.345 | nan |
| synthetic_ckdlike | MI+BGA | 0.467 ± 0.125 | 0.473 | 0.570 |
| synthetic_ckdlike | MI+BGWO | 0.439 ± 0.121 | 0.451 | 0.508 |
| synthetic_ckdlike | MI+BPSO | 0.404 ± 0.125 | 0.406 | 0.604 |

ALL selects every feature, so its stability is trivially 1 (Nogueira undefined). Stability is descriptive and says nothing about causal or clinical relevance.


## SHAP (TreeExplainer, RF, outer-test rows; one-hot columns summed per original variable)

Cross-fold variation: `shap_summary.csv` (mean, SD, CV per feature) and `shap_rank_variation_ALL.csv`. Spearman correlation between SHAP importance (ALL, mean over folds) and the hybrid selection frequency is descriptive only.

- synthetic_ckdlike: SHAP(ALL) vs selection frequency(MI+BPSO): Spearman ρ = 0.67
- synthetic_ckdlike: SHAP(ALL) vs selection frequency(MI+BGWO): Spearman ρ = 0.70
- synthetic_ckdlike: SHAP(ALL) vs selection frequency(MI+BGA): Spearman ρ = 0.64
- synthetic_ckdlike: SHAP(ALL) vs selection frequency(BPSO): Spearman ρ = 0.73
- synthetic_ckdlike: SHAP(ALL) vs selection frequency(BGWO): Spearman ρ = 0.56
- synthetic_ckdlike: SHAP(ALL) vs selection frequency(BGA): Spearman ρ = 0.57

## Runtime and evaluation budget (per optimizer run)

| Dataset | Method | unique evals (min) | requests | classifier fits | runtime s | best fitness at 13 / 26 / 40 evals | share stopped by budget |
|---|---|---|---|---|---|---|---|
| synthetic_ckdlike | BGA | 40 (40) | 42 | 120 | 5.6 | 0.4201 / 0.3979 / 0.3872 | 1.00 |
| synthetic_ckdlike | BGWO | 40 (40) | 41 | 120 | 5.6 | 0.4267 / 0.4026 / 0.3893 | 1.00 |
| synthetic_ckdlike | BPSO | 40 (40) | 41 | 120 | 5.6 | 0.4273 / 0.4103 / 0.4007 | 1.00 |
| synthetic_ckdlike | MI+BGA | 40 (40) | 45 | 120 | 5.4 | 0.4047 / 0.3919 / 0.3735 | 1.00 |
| synthetic_ckdlike | MI+BGWO | 40 (40) | 42 | 120 | 5.4 | 0.4085 / 0.3918 / 0.3802 | 1.00 |
| synthetic_ckdlike | MI+BPSO | 40 (40) | 42 | 120 | 5.4 | 0.4178 / 0.3973 / 0.3812 | 1.00 |

Total MCC-degenerate inner folds across all runs: 7 (MCC set to 0, logged).


## Sensitivity to alpha (repeat 0, optimizer run 0, RF; secondary/predeclared)

| Dataset | Method | alpha | MCC mean ± SD | #features | folds |
|---|---|---|---|---|---|
| synthetic_ckdlike | BGA | 0.90 | 0.595 ± 0.146 | 12.4 | 5 |
| synthetic_ckdlike | BGA | 0.95 | 0.630 ± 0.095 | 12.8 | 5 |
| synthetic_ckdlike | BGA | 0.98 | 0.575 ± 0.024 | 13.6 | 5 |
| synthetic_ckdlike | BGWO | 0.90 | 0.649 ± 0.052 | 11.8 | 5 |
| synthetic_ckdlike | BGWO | 0.95 | 0.564 ± 0.041 | 11.8 | 5 |
| synthetic_ckdlike | BGWO | 0.98 | 0.569 ± 0.092 | 12.4 | 5 |
| synthetic_ckdlike | BPSO | 0.90 | 0.567 ± 0.055 | 11.6 | 5 |
| synthetic_ckdlike | BPSO | 0.95 | 0.640 ± 0.024 | 12.0 | 5 |
| synthetic_ckdlike | BPSO | 0.98 | 0.597 ± 0.055 | 10.8 | 5 |
| synthetic_ckdlike | MI+BGA | 0.90 | 0.650 ± 0.037 | 5.8 | 5 |
| synthetic_ckdlike | MI+BGA | 0.95 | 0.625 ± 0.076 | 6.6 | 5 |
| synthetic_ckdlike | MI+BGA | 0.98 | 0.626 ± 0.091 | 8.0 | 5 |
| synthetic_ckdlike | MI+BGWO | 0.90 | 0.614 ± 0.074 | 6.0 | 5 |
| synthetic_ckdlike | MI+BGWO | 0.95 | 0.622 ± 0.059 | 7.6 | 5 |
| synthetic_ckdlike | MI+BGWO | 0.98 | 0.626 ± 0.057 | 7.4 | 5 |
| synthetic_ckdlike | MI+BPSO | 0.90 | 0.596 ± 0.106 | 5.4 | 5 |
| synthetic_ckdlike | MI+BPSO | 0.95 | 0.631 ± 0.047 | 6.2 | 5 |
| synthetic_ckdlike | MI+BPSO | 0.98 | 0.592 ± 0.061 | 7.0 | 5 |
