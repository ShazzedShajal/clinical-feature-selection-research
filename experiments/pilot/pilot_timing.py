"""Compute pilot on SYNTHETIC data only (no research data available yet: blocker B1).
Measures wall time of one outer fold under candidate budgets."""
import json, sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import numpy as np
from sklearn.model_selection import StratifiedKFold
from src.data.synthetic import make_mixed
from src.evaluation.nested_cv import run_outer_fold
from src.feature_selection.fitness import InnerCVEvaluator
from src.preprocessing.fold_safe import fit_transform_fold

n, nn, nc = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
X, y, ft = make_mixed(n=n, n_num=nn, n_cat=nc, seed=0)
tr, te = next(StratifiedKFold(5, shuffle=True, random_state=0).split(X, y))
# per-evaluation cost
Xtr = X.iloc[tr].reset_index(drop=True); ytr = y[tr]
folds = [(fit_transform_fold(Xtr.iloc[a].reset_index(drop=True), Xtr.iloc[b].reset_index(drop=True), ft), ytr[a], ytr[b])
         for a, b in StratifiedKFold(3, shuffle=True, random_state=0).split(Xtr, ytr)]
res = {}
for ne in (50, 100):
    ev = InnerCVEvaluator(folds, None, np.arange(nn+nc), 0.95, 1000, 1, ne)
    rng = np.random.default_rng(0); t = time.perf_counter()
    for _ in range(20):
        ev(rng.random(nn+nc) < 0.5)
    res[f"sec_per_eval_rf{ne}"] = (time.perf_counter() - t) / 20
cfg = dict(global_seed=2026, inner_splits=3, fitness_n_estimators=50, mi_k_fractions=(0.25,0.5,0.75),
           prefilter_fraction=0.5, prefilter_min=3, optimizers=["bpso","bgwo","bga"], alphas=[0.95],
           optimizer_runs=1, budget=100, pop=20, final_models=["random_forest","xgboost"],
           per_run_eval_model="random_forest", shap_models=["random_forest"])
t = time.perf_counter()
r = run_outer_fold("syn", X, y, ft, 0, 0, tr, te, cfg, log=lambda *a: None)
res["outer_fold_sec_budget100_R1"] = time.perf_counter() - t
res["n"], res["p"] = n, nn+nc
print(json.dumps(res, indent=1))
