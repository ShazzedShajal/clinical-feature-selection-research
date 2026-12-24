"""Mutual-information filter at the original-predictor level (fitted on training data only)."""
from __future__ import annotations

import math

import numpy as np
from sklearn.feature_selection import mutual_info_classif

from ..preprocessing.fold_safe import mi_matrix


def mi_scores(X_train, y_train, feature_types, seed: int) -> np.ndarray:
    """sklearn mutual_info_classif (k-NN estimator, n_neighbors=3 for continuous;
    contingency-based for features flagged discrete). Input is fold-fitted
    imputed/integer-coded data from mi_matrix()."""
    Xm, _, disc = mi_matrix(X_train, None, feature_types)
    return mutual_info_classif(Xm, y_train, discrete_features=disc, n_neighbors=3,
                               random_state=seed)


def mi_rank(scores: np.ndarray) -> np.ndarray:
    """Descending MI; ties broken by lower column index (stable)."""
    return np.lexsort((np.arange(len(scores)), -scores))


def top_k_mask(scores: np.ndarray, k: int) -> np.ndarray:
    mask = np.zeros(len(scores), dtype=bool)
    mask[mi_rank(scores)[:k]] = True
    return mask


def k_grid(p: int, fractions=(0.25, 0.5, 0.75)) -> list[int]:
    return sorted({max(1, math.ceil(f * p)) for f in fractions})
