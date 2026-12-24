"""Dependence-aware paired comparison of CV results.

Corrected resampled t-test (Nadeau & Bengio, 2003; as used for repeated k-fold
by Bouckaert & Frank, 2004): for J = k*r paired fold differences d_j,
    t = mean(d) / sqrt( (1/J + n_test/n_train) * var(d) ),  df = J - 1.
The correction term n_test/n_train inflates the variance to account for the
overlap of training sets across folds. Holm's step-down procedure adjusts
p-values within each predeclared comparison family.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def corrected_resampled_ttest(d, n_train: int, n_test: int, conf=0.95) -> dict:
    d = np.asarray(d, dtype=float)
    J = len(d)
    mean, var = d.mean(), d.var(ddof=1)
    se = np.sqrt((1.0 / J + n_test / n_train) * var)
    if se == 0:
        t, p = (0.0, 1.0) if mean == 0 else (np.inf * np.sign(mean), 0.0)
        half = 0.0
    else:
        t = mean / se
        p = 2 * stats.t.sf(abs(t), df=J - 1)
        half = stats.t.ppf(0.5 + conf / 2, df=J - 1) * se
    sd = d.std(ddof=1)
    return {"mean_diff": mean, "ci_low": mean - half, "ci_high": mean + half,
            "t": float(t), "df": J - 1, "p": float(p),
            "cohen_dz": float(mean / sd) if sd > 0 else float("nan"), "J": J,
            "n_wins": int((d > 0).sum()), "n_ties": int((d == 0).sum()), "n_losses": int((d < 0).sum())}


def holm(pvals) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(p) - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj
