# Pilot report (Phase 4)

**All pilot runs used synthetic data** (`src/data/synthetic.py`: make_classification, n = 400, 14 numeric + 10 categorical predictors, 8% MCAR missingness), because the official data are blocked (B1). They measure cost and check that the pipeline runs. They say nothing about the research question.

## Cost measurements
| Measurement | Value | Source |
|---|---|---|
| Fitness evaluation (3 inner RF fits, 50 trees) | 0.131 s | `experiments/pilot/pilot_timing_ckdlike.json` |
| Same with 100 trees | 0.255 s | same |
| One outer fold, budget 100, 1 run, all 8 methods + RF/XGB final + SHAP | 97.5 s | same |
| One outer fold, budget 40, 2 runs (dry run, 10 folds) | 73–77 s | `experiments/experiment_manifest_synthetic.csv` |

Derived (`protocol_v1.md` §8): primary experiment (budget 300, 3 runs, α = 0.95) ≈ 12 min per outer fold → 30 folds ≈ 6.1 CPU-h. Sensitivity (α ∈ {0.90, 0.98}, 1 run, 5 folds × 3 datasets) ≈ 2.0 CPU-h. ≈ 4 h wall time on 2 cores. The 50-tree fitness RF was chosen over 100 trees for cost (about 2× cheaper).

## End-to-end dry run
- `run_experiments.py --synthetic --budget 40 --runs 2`: 10/10 primary units ok. `--exp sens_alpha`: 5/5 ok.
- `src.reporting.analyze` produced every planned table and figure: main performance with corrected CIs, paired tests with Holm, stability (Jaccard / Nogueira / seed-level), SHAP by fold and rank variation, runtime/budget, α sensitivity, trade-off, convergence, ROC/PR, and pooled confusion matrices. Output: `reports/synthetic_dryrun/` (watermarked as synthetic).
- Two defects found and fixed during the pilot: BPSO used boolean subtraction (TypeError, caught by a test), and the budget-checkpoint table used the configured rather than the actual budget. Figure colours were also made consistent across panels.

## Observations relevant to protocol locking (synthetic, indicative only)
- All optimizer runs hit the evaluation budget (stop_reason = budget). Cache hit rates were low at budget 40.
- Convergence curves were still falling at 40 evaluations. With the real budget (300), check whether curves plateau. If not, report this as a limitation, not a reason to change the budget after seeing outer results.
