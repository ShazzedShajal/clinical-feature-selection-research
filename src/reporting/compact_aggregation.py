"""Predeclared fold and pooled out-of-fold metrics for the compact protocol."""
from __future__ import annotations

import math

import numpy as np

from ..evaluation.metrics import binary_metrics


FOLD_METRICS = (
    "mcc", "f1", "sensitivity", "specificity", "precision",
    "roc_auc", "average_precision", "brier", "accuracy",
)
POOLED_ROW_LEVEL_METRICS = (
    "mcc", "f1", "sensitivity", "specificity", "precision", "accuracy", "brier",
)
POOLED_COUNTS = ("tp", "fp", "tn", "fn")


def _same_metric(actual, expected) -> bool:
    if actual is None or expected is None:
        return actual is None and expected is None
    try:
        return math.isclose(float(actual), float(expected), rel_tol=1e-10, abs_tol=1e-12)
    except (TypeError, ValueError):
        return False


def aggregate_compact_fold_payloads(
    fold_payloads: list[dict],
    *,
    expected_folds: tuple[int, ...] = (0, 1, 2, 3, 4),
    expected_rows: int = 520,
) -> dict:
    """Aggregate already serialized outer-fold outputs without refitting models."""
    from ..validation.compact_protocol import METHODS

    by_fold = {}
    for payload in fold_payloads:
        if not isinstance(payload, dict):
            raise ValueError("Aggregate input fold record must be an object.")
        fold = payload.get("fold")
        if (type(fold) is not int or payload.get("repeat") != 0
                or fold not in expected_folds
                or fold in by_fold):
            raise ValueError("Aggregate input has an invalid or duplicate fold identity.")
        if payload.get("complete") is not True or payload.get("status") != "complete":
            raise ValueError(f"Fold {fold} is incomplete and cannot be aggregated.")
        by_fold[fold] = payload
    if tuple(sorted(by_fold)) != tuple(sorted(expected_folds)):
        raise ValueError("Aggregate input does not contain every expected outer fold.")

    fold_values = {method: {metric: [] for metric in FOLD_METRICS} for method in METHODS}
    pooled = {method: {"y_true": [], "y_pred": [], "y_prob": []} for method in METHODS}
    seen_indices = set()

    for fold in sorted(expected_folds):
        payload = by_fold[fold]
        metric_rows = payload.get("metrics")
        prediction_rows = payload.get("predictions")
        if not isinstance(metric_rows, list) or not isinstance(prediction_rows, list):
            raise ValueError(f"Fold {fold} is missing metric or prediction records.")
        if (not all(isinstance(row, dict) for row in metric_rows)
                or not all(isinstance(row, dict) for row in prediction_rows)):
            raise ValueError(f"Fold {fold} metric and prediction records must be objects.")
        if ({row.get("method") for row in metric_rows}
                != set(METHODS) or len(metric_rows) != len(METHODS)):
            raise ValueError(f"Fold {fold} must contain exactly one metric row per method.")
        if ({row.get("method") for row in prediction_rows}
                != set(METHODS) or len(prediction_rows) != len(METHODS)):
            raise ValueError(f"Fold {fold} must contain exactly one prediction row per method.")
        metric_map = {row["method"]: row for row in metric_rows}
        prediction_map = {row["method"]: row for row in prediction_rows}

        reference_indices = None
        reference_labels = None
        for method in METHODS:
            prediction = prediction_map[method]
            indices = prediction.get("test_index")
            labels = prediction.get("y_true")
            predicted = prediction.get("y_pred")
            probabilities = prediction.get("y_prob")
            if (not isinstance(indices, list) or not isinstance(labels, list)
                    or not isinstance(predicted, list) or not isinstance(probabilities, list)
                    or not (len(indices) == len(labels) == len(predicted) == len(probabilities))):
                raise ValueError(f"Fold {fold} has malformed prediction arrays for {method}.")
            if (not indices or any(type(i) is not int or i < 0 or i >= expected_rows
                                   for i in indices)
                    or len(set(indices)) != len(indices)):
                raise ValueError(f"Fold {fold} has an invalid observation index.")
            if reference_indices is None:
                reference_indices = indices
                reference_labels = labels
            elif indices != reference_indices or labels != reference_labels:
                raise ValueError(
                    f"Fold {fold} methods do not share identical held-out rows and labels."
                )

            model_metrics = binary_metrics(labels, predicted, probabilities)
            stored = metric_map[method]
            for name in (*FOLD_METRICS, *POOLED_COUNTS):
                if name in model_metrics and not _same_metric(stored.get(name), model_metrics[name]):
                    raise ValueError(
                        f"Fold {fold} stored {name} does not match predictions for {method}."
                    )
            for name in FOLD_METRICS:
                fold_values[method][name].append(model_metrics[name])

            pooled[method]["y_true"].extend(labels)
            pooled[method]["y_pred"].extend(predicted)
            pooled[method]["y_prob"].extend(probabilities)

        if reference_indices is None:
            raise ValueError(f"Fold {fold} has no held-out observations.")
        overlap = seen_indices.intersection(reference_indices)
        if overlap:
            raise ValueError(f"Outer folds repeat held-out observation indices: {sorted(overlap)}")
        seen_indices.update(reference_indices)

    if seen_indices != set(range(expected_rows)):
        raise ValueError("Outer-fold predictions do not cover every observation exactly once.")

    results = {}
    for method in METHODS:
        metric_summary = {}
        for metric, values in fold_values[method].items():
            defined = [float(value) for value in values if value is not None]
            metric_summary[metric] = {
                "mean": float(np.mean(defined)) if defined else None,
                "sample_sd": float(np.std(defined, ddof=1)) if len(defined) > 1 else None,
                "folds_included": len(defined),
            }
        pooled_metrics = binary_metrics(
            pooled[method]["y_true"],
            pooled[method]["y_pred"],
            pooled[method]["y_prob"],
        )
        primary_metrics = {
            "mcc": float(pooled_metrics["mcc"]),
        }
        secondary_metrics = {
            metric: float(pooled_metrics[metric])
            for metric in POOLED_ROW_LEVEL_METRICS
            if metric != "mcc"
        }
        secondary_metrics.update({
            metric: metric_summary[metric]["mean"]
            for metric in ("roc_auc", "average_precision")
        })
        results[method] = {
            "primary_metric": "mcc",
            "primary_metrics": primary_metrics,
            "secondary_metrics": secondary_metrics,
            "outer_fold_summary": metric_summary,
            "pooled_oof_row_level_metrics": {
                **{metric: float(pooled_metrics[metric])
                   for metric in POOLED_ROW_LEVEL_METRICS},
                **{count: int(pooled_metrics[count]) for count in POOLED_COUNTS},
            },
        }

    return {
        "schema_version": 1,
        "primary_metric": "mcc",
        "secondary_metrics": [
            "f1", "accuracy", "precision", "sensitivity",
            "specificity", "roc_auc", "average_precision", "brier",
        ],
        "aggregation_policy": {
            "row_level_metrics": "pooled_out_of_fold_predictions",
            "ranking_metrics": "unweighted_mean_of_outer_fold_metrics",
            "fold_dispersion": "sample_standard_deviation_ddof1",
            "pooled_roc_auc_or_average_precision": "not_reported",
            "observation_weighting": "row_weighted; duplicate profiles retained as observations",
            "repeat_policy": "aggregate within each repeat; this protocol has one repeat",
        },
        "repeat": 0,
        "folds": list(sorted(expected_folds)),
        "observation_count": len(seen_indices),
        "methods": results,
    }
