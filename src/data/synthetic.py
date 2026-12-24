"""Synthetic mixed-type data used ONLY for unit tests and compute pilots.
Never used for any reported research result."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.datasets import make_classification


def make_mixed(n=400, n_num=14, n_cat=10, n_informative=6, missing_rate=0.08, seed=0):
    X, y = make_classification(n_samples=n, n_features=n_num + n_cat, n_informative=n_informative,
                               n_redundant=4, weights=[0.4, 0.6], flip_y=0.03, random_state=seed)
    rng = np.random.default_rng(seed)
    df, ftypes = {}, {}
    for j in range(n_num):
        df[f"num{j}"] = X[:, j]; ftypes[f"num{j}"] = "numeric"
    for j in range(n_cat):
        col = X[:, n_num + j]
        levels = 2 if j % 2 == 0 else 3
        cuts = np.quantile(col, np.linspace(0, 1, levels + 1)[1:-1])
        df[f"cat{j}"] = pd.Series(np.digitize(col, cuts)).map(lambda v: f"L{v}").astype(object)
        ftypes[f"cat{j}"] = "categorical"
    df = pd.DataFrame(df)
    for c in df.columns:
        miss = rng.random(n) < missing_rate
        df.loc[miss, c] = np.nan
    return df, y.astype(int), ftypes
