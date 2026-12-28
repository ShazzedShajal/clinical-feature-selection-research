"""Training-only 50/100/150-tree Random Forest pilot for diabetes_compact_v1.

This pilot uses only an outer-training partition. It never materializes or
evaluates the corresponding outer-test partition.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
import yaml
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.preprocessing.fold_safe import fit_transform_fold

DATASET_PATH = ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv"
CONFIG_PATH = ROOT / "configs" / "diabetes_compact_v1.yaml"
OUT_ROOT = ROOT / "experiments" / "pilot_runs"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def predictor_groups(X: pd.DataFrame) -> list[int]:
    profiles = X.astype(str).agg("\0".join, axis=1).to_numpy()
    _, groups = np.unique(profiles, return_inverse=True)
    return groups


def main() -> int:
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    actual_hash = sha256(DATASET_PATH)
    if actual_hash.lower() != config["experiment"]["dataset_sha256"].lower():
        raise SystemExit(
            f"Dataset hash mismatch: found {actual_hash}, "
            f"expected {config['experiment']['dataset_sha256']}"
        )

    raw = pd.read_csv(DATASET_PATH)
    y = raw["class"].map({"Positive": 1, "Negative": 0}).to_numpy(dtype=int)
    X = raw.drop(columns=["class"])
    feature_types = {
        column: ("numeric" if column == "Age" else "categorical")
        for column in X.columns
    }

    groups = predictor_groups(X)
    outer = StratifiedGroupKFold(
        n_splits=5,
        shuffle=True,
        random_state=config["outer_seed"],
    )
    outer_train, outer_test = next(outer.split(X, y, groups))
    X_train = X.iloc[outer_train].reset_index(drop=True)
    y_train = y[outer_train]

    train_groups = predictor_groups(X_train)
    splitter = StratifiedGroupKFold(
        n_splits=2,
        shuffle=True,
        random_state=config["models"]["random_forest"]["pilot_random_seed"],
    )
    splits = list(splitter.split(X_train, y_train, train_groups))

    candidates = config["models"]["random_forest"]["pilot_candidates"]
    results = []
    started = time.perf_counter()
    for trees in candidates:
        fold_results = []
        candidate_started = time.perf_counter()
        for fold, (train_indices, validation_indices) in enumerate(splits):
            X_fit = X_train.iloc[train_indices].reset_index(drop=True)
            y_fit = y_train[train_indices]
            X_val = X_train.iloc[validation_indices].reset_index(drop=True)
            y_val = y_train[validation_indices]
            matrices = fit_transform_fold(X_fit, X_val, feature_types)
            model = RandomForestClassifier(
                n_estimators=trees,
                random_state=config["models"]["random_forest"]["pilot_random_seed"] + trees,
                n_jobs=1,
                class_weight=None,
            )
            model.fit(matrices.X_train, y_fit)
            probability = model.predict_proba(matrices.X_test)[:, 1]
            prediction = (probability >= 0.5).astype(int)
            row = {
                "fold": fold,
                "accuracy": float(accuracy_score(y_val, prediction)),
                "f1": float(f1_score(y_val, prediction, zero_division=0)),
                "precision": float(precision_score(y_val, prediction, zero_division=0)),
                "recall": float(recall_score(y_val, prediction, zero_division=0)),
            }
            try:
                row["roc_auc"] = float(roc_auc_score(y_val, probability))
            except ValueError:
                row["roc_auc"] = None
            fold_results.append(row)

        metric_names = ["accuracy", "f1", "precision", "recall", "roc_auc"]
        summary = {}
        for metric in metric_names:
            values = [row[metric] for row in fold_results if row[metric] is not None]
            summary[f"{metric}_mean"] = float(sum(values) / len(values)) if values else None
        results.append({
            "n_estimators": trees,
            "wall_seconds": time.perf_counter() - candidate_started,
            "folds": fold_results,
            **summary,
        })

    best = max(results, key=lambda row: row["f1_mean"])
    tied = [
        row["n_estimators"] for row in results
        if best["f1_mean"] - row["f1_mean"] <= 0.005
    ]
    selected = min(tied)

    run_id = datetime.now(timezone.utc).strftime("diabetes_compact_rf_pilot_%Y%m%d_%H%M%S")
    out = OUT_ROOT / run_id
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "experiment": "diabetes_compact_v1",
        "status": "complete_training_side_only",
        "outer_test_used": False,
        "dataset": {
            "path": "data/raw/Diabetes/diabetes_data_upload.csv",
            "sha256": actual_hash,
            "rows": int(len(raw)),
            "predictors": int(X.shape[1]),
        },
        "pilot_partition": {
            "outer_fold": 0,
            "outer_splits": 5,
            "outer_repeats": 1,
            "validation_splits": 2,
            "outer_train_rows": int(len(X_train)),
            "outer_test_rows": int(len(outer_test)) if "outer_test" in locals() else None,
            "note": "Outer-test indices are not materialized or used.",
        },
        "preprocessing": "src.preprocessing.fold_safe.fit_transform_fold",
        "selection_rule": "smallest candidate within 0.005 absolute F1 of the highest mean validation F1",
        "best_f1_candidate": best["n_estimators"],
        "selected_n_estimators_recommendation": selected,
        "locked": False,
        "results": results,
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "sklearn": sklearn.__version__,
        },
        "total_wall_seconds": time.perf_counter() - started,
    }
    (out / "PILOT_REPORT.json").write_text(
        json.dumps(report, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    lines = [
        "# Diabetes Compact RF Pilot",
        "",
        "Training-side only. The outer-test partition was not read or used.",
        "",
        "| Trees | Mean accuracy | Mean F1 | Mean precision | Mean recall | Mean ROC-AUC | Wall seconds |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in results:
        lines.append(
            f"| {row['n_estimators']} | {row['accuracy_mean']:.4f} | "
            f"{row['f1_mean']:.4f} | {row['precision_mean']:.4f} | "
            f"{row['recall_mean']:.4f} | "
            f"{row['roc_auc_mean'] if row['roc_auc_mean'] is not None else 'N/A'} | "
            f"{row['wall_seconds']:.3f} |"
        )
    lines.extend([
        "",
        f"Recommended candidate: **{selected} trees**.",
        "This is a pilot recommendation only and must be reviewed before locking.",
        "",
    ])
    (out / "PILOT_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"output": str(out), "selected_n_estimators_recommendation": selected,
                      "locked": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
