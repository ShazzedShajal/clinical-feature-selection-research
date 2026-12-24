"""Outer-fold metrics. Positive class = 1 (disease present) for every dataset."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score)

from ..feature_selection.fitness import safe_mcc


def binary_metrics(y_true, y_pred, y_prob) -> dict:
    y_true, y_pred, y_prob = np.asarray(y_true), np.asarray(y_pred), np.asarray(y_prob)
    if y_true.size == 0 or y_pred.size != y_true.size or y_prob.size != y_true.size:
        raise ValueError("Metric inputs must be non-empty and have equal lengths.")
    if set(np.unique(y_true)) - {0, 1} or set(np.unique(y_pred)) - {0, 1}:
        raise ValueError("Ground truth and predictions must be binary 0/1.")
    if not np.isfinite(y_prob).all():
        raise ValueError("Prediction probabilities must be finite.")
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    mcc, deg = safe_mcc(y_true, y_pred)
    return {
        "mcc": mcc, "mcc_degenerate": deg,
        "f1": f1_score(y_true, y_pred, pos_label=1, zero_division=0),
        "sensitivity": recall_score(y_true, y_pred, pos_label=1, zero_division=0),
        "specificity": tn / (tn + fp) if (tn + fp) else 0.0,
        "precision": precision_score(y_true, y_pred, pos_label=1, zero_division=0),
        "roc_auc": roc_auc_score(y_true, y_prob) if len(np.unique(y_true)) == 2 else None,
        # sklearn average_precision_score: step-wise AP (no interpolation), positive class 1
        "average_precision": (average_precision_score(y_true, y_prob, pos_label=1)
                              if len(np.unique(y_true)) == 2 else None),
        "brier": brier_score_loss(y_true, y_prob, pos_label=1),
        "accuracy": (tp + tn) / len(y_true),
        "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn),
    }
