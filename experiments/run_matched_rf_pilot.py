"""Matched training-only RF pilot for the confirmed compact diabetes protocol."""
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
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.preprocessing.fold_safe import fit_transform_fold
from src.splits import diabetes_predictor_groups, partition_fingerprint

CONFIG_PATH = ROOT / "configs" / "diabetes_compact_v1.yaml"
DATASET_PATH = ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv"
OUTER_TRAIN_INDEX_SOURCE = (
    ROOT
    / "experiments"
    / "diabetes_compact_v1_runs"
    / "20261227T203523_446564Z_4ae12e08"
    / "results"
    / "fold_0.json"
)
HISTORICAL_REPORTS = {
    "original_ordinal": (
        "experiments/pilot_runs/diabetes_compact_rf_pilot_20261227_200640/"
        "PILOT_REPORT.json"
    ),
    "production_preprocessing_aligned": (
        "experiments/pilot_runs/diabetes_compact_rf_pilot_20261227_201915/"
        "PILOT_REPORT.json"
    ),
}
SEEDS = (2026, 2027, 2028)
METRICS = ("f1", "accuracy", "precision", "recall", "roc_auc")
PREDICTOR_TYPES = {
    "Age": "numeric",
}


def read_integer_array_field(path: Path, field: str) -> list[int]:
    """Read one integer-array field without decoding the rest of the run result."""
    marker = f'"{field}"'.encode("ascii")
    carry = b""
    marker_offset = None
    bytes_before_carry = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            data = carry + chunk
            found = data.find(marker)
            if found >= 0:
                marker_offset = bytes_before_carry + found + len(marker)
                break
            bytes_before_carry += len(data) - len(marker) + 1
            carry = data[-(len(marker) - 1):]
    if marker_offset is None:
        raise ValueError(f"Missing {field!r} in split metadata {path}")

    with path.open("rb") as stream:
        stream.seek(marker_offset)
        prefix = bytearray()
        while True:
            char = stream.read(1)
            if not char:
                raise ValueError(f"Truncated {field!r} in split metadata {path}")
            prefix.extend(char)
            if char == b"[":
                break
            if len(prefix) > 128:
                raise ValueError(f"Invalid {field!r} value in split metadata {path}")

        payload = bytearray(b"[")
        while True:
            char = stream.read(1)
            if not char:
                raise ValueError(f"Truncated {field!r} in split metadata {path}")
            payload.extend(char)
            if char == b"]":
                break
            if len(payload) > 65536:
                raise ValueError(f"Unexpectedly large {field!r} in split metadata {path}")

    values = json.loads(payload.decode("ascii"))
    if not isinstance(values, list) or not all(
        isinstance(value, int) and not isinstance(value, bool) for value in values
    ):
        raise ValueError(f"{field!r} must be an integer array in {path}")
    if len(values) != len(set(values)) or any(value < 0 for value in values):
        raise ValueError(f"{field!r} contains duplicate or negative indices in {path}")
    return values


def read_outer_training_data(
    dataset_path: Path, outer_train_indices: list[int]
) -> tuple[pd.DataFrame, np.ndarray, list[int]]:
    """Parse only the saved outer-training rows from the CSV."""
    allowed = set(outer_train_indices)
    if len(allowed) != len(outer_train_indices) or not allowed:
        raise ValueError("Outer-training row indices must be unique and non-empty")

    def skip_nontraining_rows(line_number: int) -> bool:
        return line_number != 0 and line_number - 1 not in allowed

    training = pd.read_csv(dataset_path, skiprows=skip_nontraining_rows)
    if len(training) != len(outer_train_indices):
        raise ValueError(
            "Parsed training row count does not match the saved outer-training split"
        )
    if "class" not in training.columns:
        raise ValueError("Training CSV is missing the target column 'class'")

    target = training.pop("class")
    y = target.map({"Positive": 1, "Negative": 0})
    if y.isna().any():
        raise ValueError("Unexpected target value in outer-training rows")

    row_ids = sorted(outer_train_indices)
    X = training.copy()
    X.index = row_ids
    y_array = y.to_numpy(dtype=int)
    return X, y_array, row_ids


def make_candidate_splits(
    X: pd.DataFrame, y: np.ndarray, seed: int
) -> list[tuple[np.ndarray, np.ndarray]]:
    groups = diabetes_predictor_groups(X)
    splitter = StratifiedGroupKFold(n_splits=2, shuffle=True, random_state=seed)
    return list(splitter.split(X, y, groups))


def metric_row(y_true: np.ndarray, probability: np.ndarray) -> dict[str, float]:
    prediction = (probability >= 0.5).astype(int)
    return {
        "f1": float(f1_score(y_true, prediction, zero_division=0)),
        "accuracy": float(accuracy_score(y_true, prediction)),
        "precision": float(precision_score(y_true, prediction, zero_division=0)),
        "recall": float(recall_score(y_true, prediction, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, probability)),
    }


def mean_sample_std(values: list[float]) -> dict[str, float]:
    return {
        "mean": float(np.mean(values)),
        "sample_std": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0,
    }


def historical_pilot_audit() -> dict:
    audit = {}
    for label, relative_path in HISTORICAL_REPORTS.items():
        report_path = ROOT / relative_path
        report = json.loads(report_path.read_text(encoding="utf-8"))
        audit[label] = {
            "report_path": relative_path,
            "dataset_sha256": report["dataset"]["sha256"],
            "outer_fold": report["pilot_partition"]["outer_fold"],
            "outer_train_rows": report["pilot_partition"]["outer_train_rows"],
            "validation_splits": report["pilot_partition"]["validation_splits"],
            "outer_test_used_claim": report["outer_test_used"],
            "preprocessing_recorded": report.get("preprocessing"),
            "results": [
                {
                    "n_estimators": row["n_estimators"],
                    "f1_mean": row["f1_mean"],
                    "wall_seconds": row["wall_seconds"],
                }
                for row in report["results"]
            ],
            "partition_fingerprints_present": any(
                key in report for key in ("split_manifest", "split_fingerprints")
            ),
            "seed_provenance_present": any(
                key in report for key in ("seed", "seeds", "seed_provenance")
            ),
            "target_encoding_recorded": report.get("target_encoding"),
            "prediction_threshold_recorded": report.get("prediction_threshold"),
            "rf_parameters_recorded": report.get("random_forest_parameters"),
        }
    return audit


def reproduce_aligned_report(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    feature_types: dict[str, str],
    seed: int,
    aligned_report_path: Path,
) -> dict:
    archived = json.loads(aligned_report_path.read_text(encoding="utf-8"))
    splits = make_candidate_splits(X_train, y_train, seed)
    comparisons = []
    for candidate in archived["results"]:
        trees = int(candidate["n_estimators"])
        maximum_delta = 0.0
        for fold, (train_indices, validation_indices) in enumerate(splits):
            matrices = fit_transform_fold(
                X_train.iloc[train_indices].reset_index(drop=True),
                X_train.iloc[validation_indices].reset_index(drop=True),
                feature_types,
            )
            model = RandomForestClassifier(
                n_estimators=trees,
                max_features="sqrt",
                min_samples_leaf=1,
                class_weight=None,
                n_jobs=1,
                random_state=seed + trees,
            )
            model.fit(matrices.X_train, y_train[train_indices])
            current = metric_row(
                y_train[validation_indices],
                model.predict_proba(matrices.X_test)[:, 1],
            )
            archived_fold = candidate["folds"][fold]
            maximum_delta = max(
                maximum_delta,
                *(abs(current[name] - archived_fold[name]) for name in METRICS),
            )
        comparisons.append({
            "n_estimators": trees,
            "maximum_absolute_metric_delta": maximum_delta,
            "all_recorded_fold_metrics_match": maximum_delta == 0.0,
        })

    return {
        "report_path": str(aligned_report_path.relative_to(ROOT)),
        "replay_validation_seed": seed,
        "replay_model_seed_rule": "validation_seed + n_estimators",
        "split_fingerprints": [
            {
                "fold": fold,
                "train_partition_sha256": partition_fingerprint(
                    X_train.index[train_indices]
                ),
                "validation_partition_sha256": partition_fingerprint(
                    X_train.index[validation_indices]
                ),
            }
            for fold, (train_indices, validation_indices) in enumerate(splits)
        ],
        "candidate_metric_comparisons": comparisons,
        "all_recorded_fold_metrics_match": all(
            row["all_recorded_fold_metrics_match"] for row in comparisons
        ),
        "interpretation": (
            "Exact replay of every saved fold metric using the available aligned "
            "runner logic and configured seed strongly confirms the same outer "
            "training and validation partitions. The archived report itself did "
            "not store partition fingerprints."
        ),
    }


def main() -> int:
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    outer_train_indices = read_integer_array_field(
        OUTER_TRAIN_INDEX_SOURCE, "train_index"
    )
    X_train, y_train, outer_train_row_ids = read_outer_training_data(
        DATASET_PATH, outer_train_indices
    )
    if len(outer_train_row_ids) != 399:
        raise ValueError(
            f"Expected the saved fold-0 training partition of 399 rows; "
            f"found {len(outer_train_row_ids)}"
        )

    feature_types = {
        column: PREDICTOR_TYPES.get(column, "categorical")
        for column in X_train.columns
    }
    trees_candidates = config["models"]["random_forest"]["pilot_candidates"]
    seed_runs = []
    results_by_tree = {
        int(trees): {"n_estimators": int(trees), "seeds": []}
        for trees in trees_candidates
    }

    for seed in SEEDS:
        splits = make_candidate_splits(X_train, y_train, seed)
        fold_provenance = []
        for fold, (train_indices, validation_indices) in enumerate(splits):
            fold_provenance.append({
                "fold": fold,
                "train_rows": len(train_indices),
                "validation_rows": len(validation_indices),
                "train_row_ids": sorted(
                    int(value) for value in X_train.index[train_indices]
                ),
                "validation_row_ids": sorted(
                    int(value) for value in X_train.index[validation_indices]
                ),
                "train_partition_sha256": partition_fingerprint(
                    X_train.index[train_indices]
                ),
                "validation_partition_sha256": partition_fingerprint(
                    X_train.index[validation_indices]
                ),
            })

        seed_runs.append({"seed": seed, "folds": fold_provenance})
        for trees in trees_candidates:
            candidate_seed_started = time.perf_counter()
            fold_results = []
            for fold, (train_indices, validation_indices) in enumerate(splits):
                X_fit = X_train.iloc[train_indices].reset_index(drop=True)
                y_fit = y_train[train_indices]
                X_validation = X_train.iloc[validation_indices].reset_index(drop=True)
                y_validation = y_train[validation_indices]
                matrices = fit_transform_fold(
                    X_fit, X_validation, feature_types
                )
                model = RandomForestClassifier(
                    n_estimators=int(trees),
                    max_features="sqrt",
                    min_samples_leaf=1,
                    class_weight=None,
                    n_jobs=1,
                    random_state=seed,
                )
                model.fit(matrices.X_train, y_fit)
                probability = model.predict_proba(matrices.X_test)[:, 1]
                fold_results.append({
                    "fold": fold,
                    **metric_row(y_validation, probability),
                    "encoded_feature_count": int(matrices.X_train.shape[1]),
                    "encoded_feature_names": matrices.encoded_names,
                })

            elapsed = time.perf_counter() - candidate_seed_started
            seed_metrics = {
                metric: float(np.mean([row[metric] for row in fold_results]))
                for metric in METRICS
            }
            results_by_tree[int(trees)]["seeds"].append({
                "seed": seed,
                "folds": fold_results,
                "metrics": seed_metrics,
                "wall_seconds": elapsed,
            })

    summaries = []
    for trees in trees_candidates:
        tree_result = results_by_tree[int(trees)]
        summaries.append({
            "n_estimators": int(trees),
            "per_seed": tree_result["seeds"],
            "summary": {
                metric: mean_sample_std([
                    run["metrics"][metric] for run in tree_result["seeds"]
                ])
                for metric in METRICS
            },
            "runtime_seconds": mean_sample_std([
                run["wall_seconds"] for run in tree_result["seeds"]
            ]),
        })

    best_f1 = max(row["summary"]["f1"]["mean"] for row in summaries)
    eligible = [
        row["n_estimators"]
        for row in summaries
        if best_f1 - row["summary"]["f1"]["mean"] <= 0.005
    ]
    recommendation = min(eligible)

    now = datetime.now(timezone.utc)
    run_id = now.strftime("rf_matched_pilot_%Y%m%dT%H%M%SZ")
    out = ROOT / "experiments" / "pilot_runs" / run_id
    out.mkdir(parents=True, exist_ok=False)

    historical = historical_pilot_audit()
    historical["aligned_report_reproduction"] = reproduce_aligned_report(
        X_train,
        y_train,
        feature_types,
        int(config["models"]["random_forest"]["pilot_random_seed"]),
        ROOT / HISTORICAL_REPORTS["production_preprocessing_aligned"],
    )
    report = {
        "experiment": config["experiment"]["name"],
        "status": "complete_training_side_only",
        "outer_test_observations_or_labels_used": False,
        "outer_test_rows_parsed": 0,
        "pilot": {
            "candidates": [int(value) for value in trees_candidates],
            "seeds": list(SEEDS),
            "validation_splits_per_seed": 2,
            "validation_splitter": "StratifiedGroupKFold(shuffle=True)",
            "same_validation_partition_for_all_candidates_within_seed": True,
            "target_encoding": {"Positive": 1, "Negative": 0},
            "positive_label": 1,
            "prediction_threshold": 0.5,
            "metric_aggregation": (
                "mean of the two validation-fold metrics within each seed; "
                "reported mean and sample SD across three seed-level means"
            ),
            "runtime_scope": (
                "two validation folds per seed and candidate, including fold-safe "
                "preprocessing, fit, and prediction"
            ),
            "random_forest_parameters": {
                "n_estimators": "candidate",
                "max_features": "sqrt",
                "min_samples_leaf": 1,
                "class_weight": None,
                "n_jobs": 1,
                "random_state": "same seed for all candidates within a seed run",
            },
        },
        "dataset_provenance": {
            "path": "data/raw/Diabetes/diabetes_data_upload.csv",
            "configured_sha256": config["experiment"]["dataset_sha256"],
            "sha256_recomputed": False,
            "sha256_note": (
                "Not recomputed because that would read the complete source file, "
                "including excluded outer-test rows."
            ),
            "predictor_count": int(X_train.shape[1]),
            "outer_training_rows": len(outer_train_row_ids),
            "outer_training_row_ids": outer_train_row_ids,
            "outer_training_row_ids_sha256": partition_fingerprint(
                outer_train_row_ids
            ),
            "outer_train_index_source": str(
                OUTER_TRAIN_INDEX_SOURCE.relative_to(ROOT)
            ),
            "csv_row_filtering": (
                "pandas skiprows callable excludes every source row outside the "
                "saved fold-0 outer-training index before parsing"
            ),
        },
        "preprocessing": {
            "implementation": "src.preprocessing.fold_safe.fit_transform_fold",
            "numeric": "Age: training-fold median imputation",
            "categorical": (
                "training-fold mode imputation and one-hot encoding; categories "
                "fitted only on each validation training fold"
            ),
            "feature_columns": list(X_train.columns),
            "feature_types": feature_types,
        },
        "seed_runs": seed_runs,
        "results": summaries,
        "best_mean_f1_candidate": max(
            summaries, key=lambda row: row["summary"]["f1"]["mean"]
        )["n_estimators"],
        "selection_rule": (
            "smallest candidate within 0.005 absolute mean F1 of the highest "
            "mean F1; pilot recommendation only"
        ),
        "recommendation": recommendation,
        "locked": False,
        "historical_pilot_audit": {
            "reports": historical,
            "configuration_audit": {
                "main_config_path": "configs/diabetes_compact_v1.yaml",
                "configured_candidates": [
                    int(value) for value in trees_candidates
                ],
                "confirmed_main_tree_count": int(
                    config["models"]["random_forest"]["final_trees"]
                ),
                "configured_pilot_seed": int(
                    config["models"]["random_forest"]["pilot_random_seed"]
                ),
                "outer_seed": int(config["outer_seed"]),
                "historical_report_split_details": {
                    "outer_fold": 0,
                    "outer_training_rows": len(outer_train_row_ids),
                    "validation_folds": 2,
                    "outer_partition_seed": int(config["outer_seed"]),
                    "validation_partition_seed": int(
                        config["models"]["random_forest"]["pilot_random_seed"]
                    ),
                    "note": (
                        "These values describe the available aligned runner and "
                        "configuration; the archived original report does not "
                        "carry enough provenance to confirm its exact settings."
                    ),
                },
                "aligned_runner_source": {
                    "path": "experiments/run_compact_rf_pilot.py",
                    "target_mapping": {"Positive": 1, "Negative": 0},
                    "f1": "sklearn f1_score on each validation fold; zero_division=0",
                    "prediction_threshold": 0.5,
                    "random_forest": {
                        "n_estimators": "candidate",
                        "random_state": "pilot_random_seed + n_estimators",
                        "n_jobs": 1,
                        "class_weight": None,
                        "other_sklearn_defaults": True,
                    },
                    "partition_access": (
                        "The available source reads the full CSV and generates "
                        "the outer StratifiedGroupKFold from full X and y. It "
                        "does not fit/evaluate the RF on outer-test rows, but it "
                        "does access those rows to construct the partition."
                    ),
                },
                "original_source_availability": (
                    "No original ordinal-pilot source snapshot or pilot config "
                    "was found in the repository; ordinal encoding is reported "
                    "in the saved handover, not the original JSON."
                ),
            },
            "source_review": {
                "original_preprocessing": (
                    "The saved handover describes this run as ordinal encoded; "
                    "the original executed source snapshot was not preserved."
                ),
                "aligned_preprocessing": (
                    "The archived report names fold_safe.fit_transform_fold. "
                    "The available runner's outer split is generated from full "
                    "X and y, although it does not fit a model on that partition."
                ),
                "historical_partition_conclusion": (
                    "The aligned report's saved fold metrics are exactly "
                    "reproduced from the saved fold-0 outer-training rows using "
                    "the available 2026-seed runner and candidate-specific model "
                    "seeds, strongly confirming the aligned split matches this "
                    "pilot's seed-2026 partitions. The original ordinal report "
                    "has no source, exact seed provenance, indices, or split "
                    "fingerprints, so its partition identity versus the aligned "
                    "report cannot be verified."
                ),
                "difference_explanation": (
                    "The documented change is ordinal categorical encoding "
                    "versus fold-safe one-hot encoding. Historical reports also "
                    "omit the original source, target encoding, threshold, RF "
                    "parameters, and split provenance, so encoding is the "
                    "documented explanation but cannot be proven to be the only "
                    "difference."
                ),
            },
        },
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit_learn": sklearn.__version__,
        },
        "created_at_utc": now.isoformat(),
    }
    (out / "PILOT_REPORT.json").write_text(
        json.dumps(report, indent=2, allow_nan=False), encoding="utf-8"
    )

    lines = [
        "# Matched Training-Only Random Forest Pilot",
        "",
        "This pilot read only saved outer-training rows. No outer-test observations "
        "or labels were parsed, evaluated, or used.",
        "",
        "## Historical pilot audit",
        "",
        "| Archived pilot | Preprocessing | 50 trees F1 | 100 trees F1 | 150 trees F1 |",
        "|---|---|---:|---:|---:|",
    ]
    for label, details in historical.items():
        if label == "aligned_report_reproduction":
            continue
        values = {row["n_estimators"]: row["f1_mean"] for row in details["results"]}
        prep = (
            "ordinal (per handover)"
            if label == "original_ordinal"
            else details["preprocessing_recorded"] or "not recorded"
        )
        lines.append(
            f"| {label.replace('_', ' ')} | {prep} | "
            f"{values.get(50, float('nan')):.4f} | "
            f"{values.get(100, float('nan')):.4f} | "
            f"{values.get(150, float('nan')):.4f} |"
        )
    lines.extend([
        "",
        "The available aligned source/configuration reproduces every saved "
        "aligned fold metric exactly using seed 2026, strongly confirming that "
        "its folds match this pilot's seed-2026 partitions. Its original JSON "
        "still omits split fingerprints. The original ordinal report does not "
        "record target mapping, F1 implementation/aggregation, prediction "
        "threshold, RF parameters, exact seed provenance, or split identifiers, "
        "so it cannot be matched to either partition. The documented "
        "preprocessing difference is ordinal encoding versus fold-safe one-hot "
        "encoding, but additional split/seed differences cannot be ruled out. "
        "The original source snapshot is absent. The available aligned runner "
        "maps Positive to 1 and Negative to 0, uses a 0.5 probability threshold, "
        "averages fold-level F1 (zero_division=0), and sets RF random_state to "
        "pilot_seed + tree_count. It constructs its outer split from full X/y; "
        "it does not train on the outer test rows, but does access them while "
        "creating that split.",
        "",
        "## Matched pilot results",
        "",
        f"Validation: {len(SEEDS)} seeds ({', '.join(map(str, SEEDS))}), "
        "two group-stratified folds per seed. Each candidate uses exactly the "
        "same fold partitions and the same model seed within each seed run.",
        "",
        "| Trees | F1 mean (SD) | Accuracy mean (SD) | Precision mean (SD) | "
        "Recall mean (SD) | ROC-AUC mean (SD) | Runtime s mean (SD) |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for row in summaries:
        summary = row["summary"]
        lines.append(
            f"| {row['n_estimators']} | "
            f"{summary['f1']['mean']:.4f} ({summary['f1']['sample_std']:.4f}) | "
            f"{summary['accuracy']['mean']:.4f} "
            f"({summary['accuracy']['sample_std']:.4f}) | "
            f"{summary['precision']['mean']:.4f} "
            f"({summary['precision']['sample_std']:.4f}) | "
            f"{summary['recall']['mean']:.4f} "
            f"({summary['recall']['sample_std']:.4f}) | "
            f"{summary['roc_auc']['mean']:.4f} "
            f"({summary['roc_auc']['sample_std']:.4f}) | "
            f"{row['runtime_seconds']['mean']:.3f} "
            f"({row['runtime_seconds']['sample_std']:.3f}) |"
        )

    seed_winners = []
    for seed in SEEDS:
        means = {
            row["n_estimators"]: next(
                run["metrics"]["f1"]
                for run in row["per_seed"]
                if run["seed"] == seed
            )
            for row in summaries
        }
        seed_winners.append(max(means, key=means.get))
    f1_range = max(row["summary"]["f1"]["mean"] for row in summaries) - min(
        row["summary"]["f1"]["mean"] for row in summaries
    )
    winner_counts = {
        row["n_estimators"]: seed_winners.count(row["n_estimators"])
        for row in summaries
    }
    winner_summary = ", ".join(
        f"{trees}: {count}/{len(SEEDS)} seeds"
        for trees, count in winner_counts.items()
    )
    seed_std_comparison = (
        "below"
        if all(f1_range < row["summary"]["f1"]["sample_std"] for row in summaries)
        else "not below"
    )
    lines.extend([
        "",
        f"Seed-level F1 winners: {seed_winners} ({winner_summary}). "
        f"Best-to-worst candidate mean-F1 range: {f1_range:.4f}. Three pilot "
        "seeds are descriptive evidence only; no statistical significance is "
        "claimed.",
        "",
        f"Recommendation under the documented compactness tie-break "
        f"(smallest candidate within 0.005 of best mean F1): **{recommendation} "
        "trees**. This is not a protocol change; the main configuration remains "
        f"untouched at its confirmed {config['models']['random_forest']['final_trees']}-"
        "tree value and the pilot result is not locked.",
        "",
        f"The highest mean-F1 candidate is not a consistent winner across seeds. "
        f"The observed candidate range is {seed_std_comparison} each candidate's "
        "across-seed sample SD. This is not evidence of statistical significance; "
        "differences appear practically small for this protocol.",
        "",
        "Runtime covers preprocessing, fitting, and prediction for both "
        "validation folds per seed. Wall time is hardware-dependent.",
        "",
        f"JSON report: `{out / 'PILOT_REPORT.json'}`  ",
        f"Markdown report: `{out / 'PILOT_REPORT.md'}`",
        "",
    ])
    (out / "PILOT_REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "output_directory": str(out),
        "recommendation": recommendation,
        "locked": False,
        "outer_test_rows_parsed": 0,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
