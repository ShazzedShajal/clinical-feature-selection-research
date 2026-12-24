"""Feature-selection stability."""
from __future__ import annotations

from itertools import combinations

import numpy as np


def jaccard(a, b) -> float:
    """|A∩B| / |A∪B|; defined as 1.0 when both sets are empty (identical selections)."""
    a, b = set(a), set(b)
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def pairwise_jaccard(subsets) -> np.ndarray:
    return np.array([jaccard(a, b) for a, b in combinations(subsets, 2)])


def selection_frequency(subsets, features) -> dict:
    n = len(subsets)
    return {f: sum(f in s for s in subsets) / n for f in features}


def nogueira_stability(subsets, features) -> float:
    """Nogueira, Sechidis & Brown (2018, JMLR) stability estimator
    Phi = 1 - mean_f(s_f^2) / ((kbar/d)(1 - kbar/d)), s_f^2 unbiased variance of
    the selection indicator of feature f over M subsets. NaN if kbar in {0, d}."""
    M, d = len(subsets), len(features)
    Z = np.array([[f in s for f in features] for s in subsets], dtype=float)
    kbar = Z.sum(1).mean()
    if M < 2 or kbar in (0, d):
        return float("nan")
    pf = Z.mean(0)
    s2 = M / (M - 1) * pf * (1 - pf)
    return float(1 - s2.mean() / ((kbar / d) * (1 - kbar / d)))
