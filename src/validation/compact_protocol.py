"""Identity, manifest, and strict result validation for diabetes_compact_v1."""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.model_selection import StratifiedGroupKFold

from .provenance import canonical_json_sha256, derive_seed, partition_fingerprint


EXPERIMENT_ID = "diabetes_compact_v1"
DATASET_ID = "early_diabetes_uci_529"
METHODS = ["ALL", "MI", "BPSO", "BGWO", "BGA",
           "MI+BPSO", "MI+BGWO", "MI+BGA"]
OPTIMIZER_METHODS = METHODS[2:]
OPTIMIZERS = ["bpso", "bgwo", "bga"]
REQUIRED_METRICS = (
    "mcc", "f1", "sensitivity", "specificity", "precision",
    "roc_auc", "average_precision",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_compact_config(path: Path) -> dict:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Compact configuration root must be a mapping")
    validate_compact_config(config)
    return config


def validate_compact_config(config: dict) -> None:
    expected = {
        ("experiment", "name"): EXPERIMENT_ID,
        ("experiment", "dataset"): DATASET_ID,
        ("experiment", "dataset_path"): "data/raw/Diabetes/diabetes_data_upload.csv",
        ("experiment", "dataset_sha256"):
            "7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137",
        ("global_seed",): 2026,
        ("outer_seed",): 2026,
        ("seed_derivation",): "crc32_pipe_join_v1",
        ("validation", "outer_splits"): 5,
        ("validation", "outer_repeats"): 1,
        ("validation", "inner_splits"): 3,
        ("validation", "fitness_splits"): 2,
        ("validation", "group_splitting"): "identical_predictor_profiles",
        ("methods",): METHODS,
        ("feature_selection", "optimizers"): OPTIMIZERS,
        ("feature_selection", "optimizer_runs"): 2,
        ("feature_selection", "candidate_requests_per_run"): 100,
        ("feature_selection", "population_size"): 10,
        ("feature_selection", "alpha"): 0.95,
        ("feature_selection", "objective", "compactness_denominator"): "p",
        ("feature_selection", "run_aggregation", "rule"):
            "lowest_training_side_fold_aggregated_fitness",
        ("feature_selection", "run_aggregation", "ties"):
            "smaller_canonical_feature_count_then_first_run",
        ("models", "random_forest", "pilot_candidates"): [50, 100, 150],
        ("models", "random_forest", "final_trees"): 50,
        ("models", "random_forest", "fitness_cv_trees"): 50,
        ("models", "random_forest", "inner_validation_trees"): 50,
        ("models", "random_forest", "pilot_requires_outer_test_isolation"): True,
        ("models", "random_forest", "matched_pilot_report"):
            "experiments/pilot_runs/rf_matched_pilot_20261227T211027Z/PILOT_REPORT.json",
        ("models", "random_forest", "selection_rule"):
            "smallest candidate within 0.005 absolute mean validation F1 of the best matched-pilot candidate",
        ("models", "random_forest", "fixed_tree_count_basis"):
            "user-approved 50-tree practical compactness choice from the three-seed production-preprocessing-aligned pilot; not a claim of statistical superiority",
        ("preprocessing", "fit_within_training_folds"): True,
        ("preprocessing", "encoding"): "categorical_and_numeric_fold_safe",
        ("cache", "exact_fit_model_cache"): False,
        ("cache", "candidate_request_cache"): True,
        ("reporting", "row_level_metric_aggregation"):
            "pooled_out_of_fold_predictions",
        ("reporting", "primary_metric"): "mcc",
        ("reporting", "secondary_metrics"): [
            "f1", "accuracy", "precision", "sensitivity",
            "specificity", "roc_auc", "average_precision", "brier",
        ],
        ("reporting", "ranking_metric_aggregation"):
            "unweighted_outer_fold_mean",
        ("reporting", "fold_dispersion"):
            "sample_standard_deviation_ddof1",
        ("reporting", "pooled_ranking_metrics"): False,
        ("reporting", "observation_weighting"):
            "row_weighted_duplicate_profiles_retained",
        ("reporting", "repeated_cv_aggregation"):
            "aggregate_within_repeat_then_average_repeat_summaries",
        ("shap", "explainer"): "shap.TreeExplainer",
        ("shap", "explanation_scope"): "held_out_outer_fold_observations",
        ("shap", "must_not_influence_selection"): True,
        ("execution", "n_jobs"): 1,
    }
    for path, wanted in expected.items():
        value = config
        try:
            for key in path:
                value = value[key]
        except (KeyError, TypeError):
            raise ValueError(f"Compact configuration is missing {'.'.join(path)}")
        if value != wanted:
            raise ValueError(
                f"Compact configuration mismatch at {'.'.join(path)}: "
                f"found {value!r}, expected {wanted!r}"
            )
    reporting = config.get("reporting")
    if not isinstance(reporting, dict):
        raise ValueError("Compact configuration reporting must be a mapping")
    if reporting.get("primary_metric") != "mcc":
        raise ValueError(
            "Compact configuration primary_metric must be exactly 'mcc'"
        )
    if "mcc" in reporting.get("secondary_metrics", []):
        raise ValueError(
            "Compact configuration must not list MCC as a secondary metric"
        )
    authorization = config.get("execution", {}).get(
        "full_main_experiment_authorized"
    )
    if type(authorization) is not bool:
        raise ValueError(
            "Compact configuration execution.full_main_experiment_authorized "
            "must be an explicit YAML boolean"
        )
    if "experiments" in config:
        raise ValueError("Compact configuration must not define legacy/sensitivity experiments")


def load_diabetes_dataset(repository_root: Path, config: dict):
    source = Path(repository_root) / config["experiment"]["dataset_path"]
    if not source.is_file():
        raise FileNotFoundError(f"Diabetes dataset is missing: {source}")
    actual_hash = sha256_file(source)
    expected_hash = config["experiment"]["dataset_sha256"]
    if actual_hash.lower() != expected_hash.lower():
        raise ValueError(
            f"Diabetes dataset SHA-256 mismatch: found {actual_hash}, "
            f"expected {expected_hash}"
        )
    raw = pd.read_csv(source)
    target_name = "class"
    if target_name not in raw or len(raw) != 520 or len(raw.columns) != 17:
        raise ValueError("Diabetes dataset must contain 520 rows, 16 predictors, and class")
    target = raw.pop(target_name)
    if set(target.unique()) != {"Positive", "Negative"}:
        raise ValueError("Diabetes target labels differ from Positive/Negative")
    y = target.map({"Positive": 1, "Negative": 0}).to_numpy(dtype=int)
    if int((y == 1).sum()) != 320 or int((y == 0).sum()) != 200:
        raise ValueError("Diabetes target class counts differ from the verified dataset")
    feature_types = {
        column: ("numeric" if column == "Age" else "categorical")
        for column in raw.columns
    }
    return source, raw, y, feature_types, actual_hash


def predictor_group_ids(X: pd.DataFrame) -> np.ndarray:
    profiles = X.astype(str).agg("\0".join, axis=1).to_numpy()
    return np.unique(profiles, return_inverse=True)[1]


def _record_split(rows, dataset, repeat, fold, inner_fold, fitness_fold, role,
                  seed, train_ids, validation_ids, groups):
    train_ids = np.asarray(train_ids, dtype=int)
    validation_ids = np.asarray(validation_ids, dtype=int)
    train_groups = set(groups[train_ids].tolist())
    validation_groups = set(groups[validation_ids].tolist())
    if train_groups & validation_groups:
        raise ValueError(
            f"Duplicate predictor-profile leakage in {role} split "
            f"repeat={repeat} fold={fold} inner={inner_fold} fitness={fitness_fold}"
        )
    rows.append({
        "dataset": dataset,
        "repeat": int(repeat),
        "outer_fold": int(fold),
        "inner_fold": inner_fold,
        "fitness_fold": fitness_fold,
        "partition_role": role,
        "seed": int(seed),
        "train_row_identifiers": train_ids.tolist(),
        "validation_row_identifiers": validation_ids.tolist(),
        "train_partition_hash": partition_fingerprint(train_ids),
        "validation_partition_hash": partition_fingerprint(validation_ids),
    })


def build_split_identities(X: pd.DataFrame, y: np.ndarray, config: dict) -> list[dict]:
    groups = predictor_group_ids(X)
    outer_rows = []
    outer_splitter = StratifiedGroupKFold(
        n_splits=5, shuffle=True, random_state=config["outer_seed"])
    for fold, (outer_train, outer_test) in enumerate(outer_splitter.split(X, y, groups)):
        _record_split(
            outer_rows, DATASET_ID, 0, fold, None, None, "outer_test",
            config["outer_seed"], outer_train, outer_test, groups)
        inner_seed = derive_seed(
            config["global_seed"], DATASET_ID, 0, fold, "protocol_inner")
        X_outer = X.iloc[outer_train].reset_index(drop=True)
        y_outer = y[outer_train]
        groups_outer = groups[outer_train]
        inner_splitter = StratifiedGroupKFold(
            n_splits=3, shuffle=True, random_state=inner_seed)
        for inner_fold, (inner_train, inner_valid) in enumerate(
                inner_splitter.split(X_outer, y_outer, groups_outer)):
            _record_split(
                outer_rows, DATASET_ID, 0, fold, inner_fold, None, "inner",
                inner_seed, outer_train[inner_train], outer_train[inner_valid], groups)
            fitness_seed = derive_seed(
                config["global_seed"], DATASET_ID, 0, fold, inner_fold, "fitness")
            X_inner = X_outer.iloc[inner_train].reset_index(drop=True)
            y_inner = y_outer[inner_train]
            groups_inner = groups_outer[inner_train]
            fitness_splitter = StratifiedGroupKFold(
                n_splits=2, shuffle=True, random_state=fitness_seed)
            for fitness_fold, (fitness_train, fitness_valid) in enumerate(
                    fitness_splitter.split(X_inner, y_inner, groups_inner)):
                _record_split(
                    outer_rows, DATASET_ID, 0, fold, inner_fold, fitness_fold,
                    "fitness", fitness_seed,
                    outer_train[inner_train][fitness_train],
                    outer_train[inner_train][fitness_valid], groups)

        fitness_seed = derive_seed(
            config["global_seed"], DATASET_ID, 0, fold, "outer_fitness")
        outer_fitness_splitter = StratifiedGroupKFold(
            n_splits=2, shuffle=True, random_state=fitness_seed)
        for fitness_fold, (fitness_train, fitness_valid) in enumerate(
                outer_fitness_splitter.split(
                    X.iloc[outer_train], y[outer_train], groups[outer_train])):
            _record_split(
                outer_rows, DATASET_ID, 0, fold, None, fitness_fold,
                "outer_fitness", fitness_seed,
                outer_train[fitness_train], outer_train[fitness_valid], groups)
    return outer_rows


def expected_optimizer_seed_inventory(config: dict) -> list[dict]:
    records = []
    for fold in range(5):
        for method in OPTIMIZER_METHODS:
            optimizer = method.removeprefix("MI+").lower()
            hybrid = method.startswith("MI+")
            for run in (0, 1):
                records.append({
                    "scope": "outer_training",
                    "repeat": 0,
                    "fold": fold,
                    "method": method,
                    "run": run,
                    "seed": derive_seed(
                        config["global_seed"], DATASET_ID, 0, fold,
                        optimizer, hybrid, run),
                })
                for inner_fold in range(3):
                    records.append({
                        "scope": "inner_validation",
                        "repeat": 0,
                        "fold": fold,
                        "inner_fold": inner_fold,
                        "method": method,
                        "run": run,
                        "seed": derive_seed(
                            config["global_seed"], DATASET_ID, 0, fold,
                            inner_fold, optimizer, hybrid, run),
                    })
    return records


def expected_final_model_seed_inventory(config: dict) -> list[dict]:
    return [
        {
            "repeat": 0,
            "fold": fold,
            "method": method,
            "seed": derive_seed(
                config["global_seed"], DATASET_ID, 0, fold,
                "final_protocol", method),
        }
        for fold in range(5)
        for method in METHODS
    ]


def _same_numeric(actual, expected) -> bool:
    try:
        return math.isfinite(float(actual)) and abs(float(actual) - expected) <= 1e-10
    except (TypeError, ValueError):
        return False


def validate_compact_unit(payload: dict, config: dict, config_hash: str,
                          dataset_hash: str, X: pd.DataFrame, y: np.ndarray,
                          fold: int, mode: str, effective_budget: int) -> list[str]:
    reasons = []
    if not isinstance(payload, dict):
        return ["Result root must be an object"]
    if payload.get("complete") is not True or payload.get("status") != "complete":
        reasons.append("Result must have complete=true and status=complete")
    if payload.get("experiment") != EXPERIMENT_ID:
        reasons.append("Experiment identity mismatch")
    if payload.get("dataset") != DATASET_ID or payload.get("dataset_hash") != dataset_hash:
        reasons.append("Dataset identity or hash mismatch")
    if payload.get("configuration_hash") != config_hash:
        reasons.append("Configuration hash mismatch")
    if payload.get("repeat") != 0 or payload.get("fold") != fold:
        reasons.append("Repeat/fold identity mismatch")
    if payload.get("mode") != mode or payload.get("research_result") is not (mode == "production"):
        reasons.append("Diagnostic/production result labeling is inconsistent")
    if payload.get("alpha") != 0.95:
        reasons.append("Alpha must be 0.95")

    rf_config = config["models"]["random_forest"]
    expected_rf_config = {
        "fitness_n_estimators": rf_config["fitness_cv_trees"],
        "inner_validation_rf_trees": rf_config["inner_validation_trees"],
        "final_rf_trees": rf_config["final_trees"],
        "optimizer_runs": 2,
        "candidate_budget": 100,
        "population_size": 10,
        "fitness_splits": 2,
        "inner_splits": 3,
        "exact_fit_cache": False,
        "methods": METHODS,
        "optimizers": OPTIMIZERS,
        "n_jobs": 1,
    }
    if payload.get("protocol") != expected_rf_config:
        reasons.append("Effective protocol settings differ from diabetes_compact_v1")
    if payload.get("effective_candidate_budget") != effective_budget:
        reasons.append("Effective diagnostic/production candidate budget is inconsistent")

    train_ids = payload.get("train_index")
    test_ids = payload.get("test_index")
    if not isinstance(train_ids, list) or not isinstance(test_ids, list):
        reasons.append("Outer train/test indices are missing")
        train_ids, test_ids = [], []
    if len(set(train_ids)) != len(train_ids) or len(set(test_ids)) != len(test_ids):
        reasons.append("Outer partition contains duplicate row identifiers")
    if set(train_ids) & set(test_ids) or set(train_ids) | set(test_ids) != set(range(len(X))):
        reasons.append("Outer train/test partitions are not a disjoint complete partition")

    groups = predictor_group_ids(X)
    split_rows = payload.get("split_manifests")
    if not isinstance(split_rows, list):
        reasons.append("Split manifest is missing")
        split_rows = []
    expected_roles = {"outer_test": 1, "inner": 3, "fitness": 6, "outer_fitness": 2}
    for role, count in expected_roles.items():
        if sum(isinstance(row, dict) and row.get("partition_role") == role
               for row in split_rows) != count:
            reasons.append(f"Split manifest must contain exactly {count} {role} records")
    seen_split_keys = set()
    outer_train_set = set(train_ids)
    inner_train_by_fold = {}
    for row in split_rows:
        if not isinstance(row, dict):
            reasons.append("Split manifest row must be an object")
            continue
        role = row.get("partition_role")
        train = row.get("train_row_identifiers")
        valid = row.get("validation_row_identifiers")
        if not isinstance(train, list) or not isinstance(valid, list):
            reasons.append("Split manifest row is missing partition indices")
            continue
        key = (role, row.get("inner_fold"), row.get("fitness_fold"))
        if key in seen_split_keys:
            reasons.append(f"Duplicate split-manifest identity: {key}")
        seen_split_keys.add(key)
        if set(train) & set(valid):
            reasons.append(f"Train/validation overlap in split {key}")
        if (row.get("train_partition_hash") != partition_fingerprint(train)
                or row.get("validation_partition_hash") != partition_fingerprint(valid)):
            reasons.append(f"Partition fingerprint mismatch in split {key}")
        if any(not isinstance(i, int) or i < 0 or i >= len(X) for i in train + valid):
            reasons.append(f"Out-of-range row identifier in split {key}")
            continue
        if set(groups[train].tolist()) & set(groups[valid].tolist()):
            reasons.append(f"Duplicate predictor-profile leakage in split {key}")
        if role == "outer_test":
            if train != train_ids or valid != test_ids:
                reasons.append("Outer split manifest does not match unit indices")
        elif role == "inner":
            if not set(train + valid) <= outer_train_set:
                reasons.append(f"Inner split escapes outer training data: {key}")
            inner_train_by_fold[row.get("inner_fold")] = set(train)
        elif role == "fitness":
            parent = inner_train_by_fold.get(row.get("inner_fold"))
            if parent is None or not set(train + valid) <= parent:
                reasons.append(f"Fitness split escapes its inner-training partition: {key}")
        elif role == "outer_fitness":
            if not set(train + valid) <= outer_train_set:
                reasons.append(f"Outer fitness split escapes outer training data: {key}")
    if {row.get("inner_fold") for row in split_rows
            if isinstance(row, dict) and row.get("partition_role") == "inner"} != {0, 1, 2}:
        reasons.append("Inner split identities must be exactly folds 0,1,2")
    if {(row.get("inner_fold"), row.get("fitness_fold")) for row in split_rows
            if isinstance(row, dict) and row.get("partition_role") == "fitness"} != {
                (inner, fitness) for inner in range(3) for fitness in range(2)}:
        reasons.append("Fitness split identities must cover all inner/fitness pairs")
    if {row.get("fitness_fold") for row in split_rows
            if isinstance(row, dict) and row.get("partition_role") == "outer_fitness"} != {0, 1}:
        reasons.append("Outer fitness split identities must be exactly folds 0,1")

    metrics = payload.get("metrics")
    if not isinstance(metrics, list) or len(metrics) != len(METHODS):
        reasons.append("Exactly eight method metric records are required")
        metrics = metrics if isinstance(metrics, list) else []
    metric_methods = [row.get("method") for row in metrics if isinstance(row, dict)]
    if len(metric_methods) != len(set(metric_methods)) or set(metric_methods) != set(METHODS):
        reasons.append("Metric method identities are missing, extra, or duplicated")
    for row in metrics:
        if not isinstance(row, dict):
            reasons.append("Metric record must be an object")
            continue
        if row.get("n_estimators") != rf_config["final_trees"]:
            reasons.append(
                f"Final RF tree count differs from configuration for {row.get('method')}"
            )
        if (row.get("dataset") != DATASET_ID or row.get("repeat") != 0
                or row.get("fold") != fold or row.get("alpha") != 0.95
                or row.get("model") != "random_forest"):
            reasons.append(f"Metric identity/configuration mismatch for {row.get('method')}")
        for metric in REQUIRED_METRICS:
            if metric not in row:
                reasons.append(f"Missing metric {metric} for {row.get('method')}")
            elif row[metric] is not None:
                bounds = (-1.0, 1.0) if metric == "mcc" else (0.0, 1.0)
                if not _finite_between(row[metric], *bounds):
                    reasons.append(f"Non-finite/out-of-range metric {metric} for {row.get('method')}")

    optimizer_runs = payload.get("optimizer_runs")
    if not isinstance(optimizer_runs, list) or len(optimizer_runs) != 12:
        reasons.append("Exactly 12 outer optimizer run records are required")
        optimizer_runs = optimizer_runs if isinstance(optimizer_runs, list) else []
    run_keys, seeds = set(), set()
    for row in optimizer_runs:
        if not isinstance(row, dict):
            reasons.append("Optimizer run record must be an object")
            continue
        method, run = row.get("method"), row.get("run")
        key = (method, run)
        if key in run_keys:
            reasons.append(f"Duplicate optimizer run identity {key}")
        run_keys.add(key)
        if method not in OPTIMIZER_METHODS or run not in (0, 1):
            reasons.append(f"Invalid outer optimizer method/run identity {key}")
            continue
        opt = method.removeprefix("MI+").lower()
        hybrid = method.startswith("MI+")
        expected_seed = derive_seed(2026, DATASET_ID, 0, fold, opt, hybrid, run)
        if row.get("seed") != expected_seed:
            reasons.append(f"Optimizer seed mismatch for {key}")
        seeds.add(row.get("seed"))
        requests, unique, hits = row.get("n_requests"), row.get("n_unique"), row.get("n_cache_hits")
        if (not isinstance(requests, int) or isinstance(requests, bool)
                or requests <= 0 or requests > effective_budget):
            reasons.append(f"Candidate requests violate budget for {key}")
        if (not isinstance(unique, int) or isinstance(unique, bool)
                or not isinstance(hits, int) or isinstance(hits, bool)
                or unique + hits != requests):
            reasons.append(f"Candidate request/cache accounting is inconsistent for {key}")
        if row.get("n_evals") != unique:
            reasons.append(f"Unique fitness-evaluation count mismatch for {key}")
        if row.get("n_classifier_fits") != unique * 2:
            reasons.append(f"Actual classifier-fit count mismatch for {key}")
        if row.get("n_estimators") != rf_config["fitness_cv_trees"]:
            reasons.append(f"Fitness RF tree count differs from configuration for {key}")
        expected_exhausted = requests >= effective_budget or row.get("stop_reason") == "budget"
        if row.get("budget_exhausted") is not expected_exhausted:
            reasons.append(f"Budget termination flag mismatch for {key}")
        if not _finite_between(row.get("best_fitness"), 0.0, 2.0):
            reasons.append(f"Invalid best fitness for {key}")
        if not _finite_between(row.get("best_inner_mcc"), -1.0, 1.0):
            reasons.append(f"Invalid best inner-CV MCC for {key}")
        if row.get("p_total") != 16:
            reasons.append(f"Objective predictor denominator is not p=16 for {key}")
        expected_fitness = (
            0.95 * (1.0 - float(row.get("best_inner_mcc", 0.0)))
            + 0.05 * float(row.get("best_effective_features_mean", 0.0)) / 16.0
        )
        if not _same_numeric(row.get("best_fitness"), expected_fitness):
            reasons.append(f"Merged objective does not reconcile for {key}")
    if run_keys != {(method, run) for method in OPTIMIZER_METHODS for run in (0, 1)}:
        reasons.append("Optimizer run identities do not cover every method/run pair exactly")
    if len(seeds) != 12:
        reasons.append("Optimizer seeds are not all distinct")

    inner_records = payload.get("inner_validation")
    if not isinstance(inner_records, list) or len(inner_records) != 42:
        reasons.append("Inner-validation records are missing")
        inner_records = []
    inner_optimizer_records = [row for row in inner_records
                               if isinstance(row, dict) and row.get("method") in OPTIMIZER_METHODS]
    if len(inner_optimizer_records) != 36:
        reasons.append("Exactly 36 inner optimizer validation records are required")
    inner_keys, inner_seeds = set(), set()
    for row in inner_optimizer_records:
        method, inner_fold, run = row["method"], row.get("inner_fold"), row.get("run")
        key = (method, inner_fold, run)
        if key in inner_keys:
            reasons.append(f"Duplicate inner optimizer identity {key}")
        inner_keys.add(key)
        expected_seed = derive_seed(
            2026, DATASET_ID, 0, fold, inner_fold,
            method.removeprefix("MI+").lower(), method.startswith("MI+"), run)
        if row.get("seed") != expected_seed:
            reasons.append(f"Inner optimizer seed mismatch for {key}")
        inner_seeds.add(row.get("seed"))
        requests = row.get("n_requests")
        if not isinstance(requests, int) or requests <= 0 or requests > effective_budget:
            reasons.append(f"Inner optimizer candidate budget violation for {key}")
        if row.get("n_unique", -1) + row.get("n_cache_hits", -1) != requests:
            reasons.append(f"Inner optimizer request accounting mismatch for {key}")
        if row.get("n_classifier_fits") != row.get("n_unique", -1) * 2:
            reasons.append(f"Inner optimizer RF fit accounting mismatch for {key}")
        if not _finite_between(row.get("mcc"), -1.0, 1.0):
            reasons.append(f"Invalid inner-validation MCC for {key}")
        if row.get("p_total") != 16:
            reasons.append(f"Inner validation predictor count mismatch for {key}")
        if row.get("n_estimators") != rf_config["inner_validation_trees"]:
            reasons.append(
                f"Inner-validation RF tree count differs from configuration for {key}"
            )
        if not _finite_between(row.get("best_inner_mcc"), -1.0, 1.0):
            reasons.append(f"Invalid inner optimizer fitness MCC for {key}")
        if row.get("p_total") != 16:
            reasons.append(f"Inner objective predictor denominator is not p=16 for {key}")
        expected_fitness = (
            0.95 * (1.0 - float(row.get("best_inner_mcc", 0.0)))
            + 0.05 * float(row.get("best_effective_features_mean", 0.0)) / 16.0
        )
        if not _same_numeric(row.get("best_fitness"), expected_fitness):
            reasons.append(f"Inner merged objective does not reconcile for {key}")
    expected_inner_keys = {
        (method, inner_fold, run)
        for method in OPTIMIZER_METHODS
        for inner_fold in range(3)
        for run in (0, 1)
    }
    if inner_keys != expected_inner_keys or len(inner_seeds) != 36:
        reasons.append("Inner optimizer run identities/seeds are incomplete or not independent")
    baselines = [row for row in inner_records
                 if isinstance(row, dict) and row.get("run") == "baseline"]
    expected_baselines = {
        (method, inner_fold) for method in ("ALL", "MI") for inner_fold in range(3)
    }
    if {(row.get("optimizer"), row.get("inner_fold")) for row in baselines} != expected_baselines:
        reasons.append("Inner-validation baseline records are missing or duplicated")
    if any(row.get("n_estimators") != rf_config["inner_validation_trees"]
           or row.get("n_classifier_fits") != 1
           for row in baselines):
        reasons.append("Baseline inner-validation RF configuration/accounting is inconsistent")

    shap_rows = payload.get("shap")
    if not isinstance(shap_rows, list) or len(shap_rows) != len(METHODS):
        reasons.append("Eight fold-specific SHAP artifacts are required")
        shap_rows = shap_rows if isinstance(shap_rows, list) else []
    shap_methods = [row.get("method") for row in shap_rows if isinstance(row, dict)]
    if len(shap_methods) != len(set(shap_methods)) or set(shap_methods) != set(METHODS):
        reasons.append("SHAP method identities are missing, extra, or duplicated")
    selections = payload.get("selections")
    selection_map = {
        row.get("method"): row for row in selections if isinstance(row, dict)
    } if isinstance(selections, list) else {}
    if set(selection_map) != set(METHODS) or len(selections or []) != len(METHODS):
        reasons.append("Exactly one selection record per method is required")
    optimizer_run_map = {
        (row.get("method"), row.get("run")): row
        for row in optimizer_runs if isinstance(row, dict)
    }
    for method in OPTIMIZER_METHODS:
        selection = selection_map.get(method)
        if selection is None:
            continue
        aggregation = selection.get("aggregation")
        if not isinstance(aggregation, dict):
            reasons.append(f"Optimizer aggregation evidence is missing for {method}")
            continue
        candidates = [
            optimizer_run_map.get((method, run)) for run in (0, 1)
        ]
        if any(candidate is None for candidate in candidates):
            continue
        best = min(candidates, key=lambda row: (
            float(row["best_fitness"]),
            len(row.get("selected_features", [])),
            int(row["run"]),
        ))
        if (aggregation.get("run") != best.get("run")
                or aggregation.get("seed") != best.get("seed")
                or not _same_numeric(aggregation.get("best_fitness"),
                                     float(best["best_fitness"]))
                or selection.get("canonical_selected") != best.get("selected_features")):
            reasons.append(f"Run aggregation policy does not reconcile for {method}")
    for method in ("ALL", "MI"):
        if method in selection_map and selection_map[method].get("aggregation") is not None:
            reasons.append(f"Non-optimizer method {method} must not claim optimizer aggregation")
    all_predictors = set(X.columns.tolist())
    mi_features = payload.get("outer_mi_mask")
    if not isinstance(mi_features, list) or len(mi_features) != 8 or len(set(mi_features)) != 8:
        reasons.append("Training-side MI eligibility must contain exactly eight unique predictors")
        mi_features = []
    for method, selection in selection_map.items():
        selected = selection.get("selected", [])
        canonical = selection.get("canonical_selected", [])
        if not isinstance(selected, list) or not selected:
            reasons.append(f"Selected feature list is missing/empty for {method}")
            continue
        if not set(selected) <= all_predictors or not set(canonical) <= all_predictors:
            reasons.append(f"Unknown selected feature identity for {method}")
        if method == "ALL" and set(selected) != all_predictors:
            reasons.append("ALL must retain every original predictor")
        elif method == "MI" and set(selected) != set(mi_features):
            reasons.append("MI final selection does not match outer-training MI ranking")
        elif method.startswith("MI+") and not set(selected) <= set(mi_features):
            reasons.append(f"Hybrid selected features escape MI eligibility for {method}")
        elif method in ("BPSO", "BGWO", "BGA") and set(selected) != set(canonical):
            reasons.append(f"Wrapper selected subset differs from canonical run for {method}")

    predictions = payload.get("predictions")
    if not isinstance(predictions, list) or len(predictions) != len(METHODS):
        reasons.append("Exactly eight held-out prediction records are required")
        predictions = predictions if isinstance(predictions, list) else []
    prediction_methods = [row.get("method") for row in predictions if isinstance(row, dict)]
    if len(prediction_methods) != len(set(prediction_methods)) or set(prediction_methods) != set(METHODS):
        reasons.append("Prediction method identities are missing, extra, or duplicated")
    for prediction in predictions:
        if not isinstance(prediction, dict):
            reasons.append("Prediction record must be an object")
            continue
        probabilities = prediction.get("y_prob")
        labels = prediction.get("y_true")
        predicted = prediction.get("y_pred")
        indices = prediction.get("test_index")
        if indices != test_ids or not isinstance(labels, list) or not isinstance(predicted, list) or not isinstance(probabilities, list):
            reasons.append(f"Prediction arrays or outer-test indices are incomplete for {prediction.get('method')}")
            continue
        expected_labels = y[np.asarray(test_ids, dtype=int)].tolist()
        if labels != expected_labels or len(predicted) != len(test_ids) or len(probabilities) != len(test_ids):
            reasons.append(f"Prediction arrays do not align with held-out rows for {prediction.get('method')}")
        if any(value not in (0, 1) for value in predicted):
            reasons.append(f"Invalid binary predictions for {prediction.get('method')}")
        if any(not _finite_between(value, 0.0, 1.0) for value in probabilities):
            reasons.append(f"Invalid prediction probabilities for {prediction.get('method')}")
    for row in shap_rows:
        if not isinstance(row, dict):
            reasons.append("SHAP artifact record must be an object")
            continue
        method = row.get("method")
        if row.get("status") != "complete":
            reasons.append(f"SHAP failed or is incomplete for {method}")
        if row.get("explanation_provenance") != "held_out_outer_fold_encoded_matrix":
            reasons.append(f"Wrong SHAP data provenance for {method}")
        if row.get("outer_test_observations_used") is not True:
            reasons.append(f"SHAP must explain held-out outer-fold rows for {method}")
        if row.get("explanation_sample_count") != len(test_ids):
            reasons.append(f"Wrong SHAP sample count for {method}")
        importances = row.get("mean_abs_shap")
        selected = selection_map.get(method, {}).get("selected", [])
        if not isinstance(importances, dict) or set(importances) != set(selected):
            reasons.append(f"SHAP feature outputs do not match selected features for {method}")
        elif any(not math.isfinite(float(value)) or float(value) < 0
                 for value in importances.values()):
            reasons.append(f"Invalid mean absolute SHAP value for {method}")

    vault = payload.get("outer_test_access")
    if (not isinstance(vault, dict) or vault.get("authorized") is not True
            or vault.get("materialized") is not True
            or vault.get("materialization_count") != 1):
        reasons.append("OuterTestVault completion evidence is invalid")
    if payload.get("finalization_status") != "complete":
        reasons.append("Training-side finalization status is incomplete")

    # Recompute the inner-CV method-family choice; it is descriptive only and does
    # not suppress any of the eight method evaluations.
    scores = {}
    for method in ("MI+BPSO", "MI+BGWO", "MI+BGA"):
        fold_means = []
        for inner_fold in range(3):
            values = [row["mcc"] for row in inner_optimizer_records
                      if row.get("method") == method and row.get("inner_fold") == inner_fold]
            if values:
                fold_means.append(sum(values) / len(values))
        if len(fold_means) == 3:
            scores[method.removeprefix("MI+").lower()] = sum(fold_means) / 3
    if scores:
        selected_optimizer = min(scores, key=lambda opt: (-scores[opt], opt))
        if payload.get("selected_optimizer") != selected_optimizer:
            reasons.append("Training-side selected optimizer does not match inner-validation MCC")
    return reasons


def _finite_between(value, low, high) -> bool:
    try:
        number = float(value)
        return math.isfinite(number) and low <= number <= high
    except (TypeError, ValueError):
        return False


def validate_compact_aggregate(
    aggregate: dict,
    fold_payloads: list[dict],
    expected_rows: int,
) -> list[str]:
    from ..reporting.compact_aggregation import aggregate_compact_fold_payloads

    try:
        expected = aggregate_compact_fold_payloads(
            fold_payloads,
            expected_folds=(0, 1, 2, 3, 4),
            expected_rows=expected_rows,
        )
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        return [f"Cannot reproduce aggregate metrics from outer folds: {exc}"]
    if aggregate != expected:
        return ["Aggregate metrics do not reproduce from the validated outer-fold predictions"]
    return []


def validate_compact_aggregate_artifact(
    aggregate_path: Path,
    expected_checksum: str,
    fold_payloads: list[dict],
    expected_rows: int,
) -> list[str]:
    path = Path(aggregate_path)
    if not path.is_file():
        return ["Required aggregate metrics artifact is missing"]
    if sha256_file(path) != expected_checksum:
        return ["Aggregate metrics artifact checksum mismatch"]
    try:
        aggregate = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Unable to read aggregate metrics artifact: {exc}"]
    return validate_compact_aggregate(aggregate, fold_payloads, expected_rows)


def _software_versions() -> dict:
    packages = ("numpy", "pandas", "scikit-learn", "PyYAML", "shap", "matplotlib")
    found = {}
    for package in packages:
        try:
            found[package] = version(package)
        except PackageNotFoundError:
            found[package] = None
    return found


def build_run_manifest(repository_root: Path, config_path: Path, config: dict,
                       dataset_hash: str, X: pd.DataFrame, y: np.ndarray,
                       output_dir: Path, run_id: str, mode: str) -> dict:
    root = Path(repository_root)
    pilot_path = root / config["models"]["random_forest"]["pilot_report"]
    if not pilot_path.is_file():
        raise FileNotFoundError(f"Required RF pilot report is missing: {pilot_path}")
    pilot = json.loads(pilot_path.read_text(encoding="utf-8"))
    if (pilot.get("outer_test_used") is not False
            or pilot.get("selected_n_estimators_recommendation") != 100
            or pilot.get("dataset", {}).get("sha256") != dataset_hash):
        raise ValueError("RF pilot report does not verify against compact configuration/data")
    alignment_path = root / config["models"]["random_forest"]["preprocessing_alignment_check"]
    if not alignment_path.is_file():
        raise FileNotFoundError(f"RF preprocessing-alignment check is missing: {alignment_path}")
    alignment = json.loads(alignment_path.read_text(encoding="utf-8"))
    if (alignment.get("preprocessing") != "src.preprocessing.fold_safe.fit_transform_fold"
            or alignment.get("dataset", {}).get("sha256") != dataset_hash):
        raise ValueError("RF preprocessing-alignment evidence does not match compact data")
    matched_path = root / config["models"]["random_forest"]["matched_pilot_report"]
    if not matched_path.is_file():
        raise FileNotFoundError(f"Matched RF pilot report is missing: {matched_path}")
    matched = json.loads(matched_path.read_text(encoding="utf-8"))
    if (
        matched.get("status") != "complete_training_side_only"
        or matched.get("outer_test_observations_or_labels_used") is not False
        or matched.get("outer_test_rows_parsed") != 0
        or matched.get("recommendation")
        != config["models"]["random_forest"]["final_trees"]
        or matched.get("dataset_provenance", {}).get("configured_sha256") != dataset_hash
        or matched.get("preprocessing", {}).get("implementation")
        != "src.preprocessing.fold_safe.fit_transform_fold"
        or matched.get("pilot", {}).get("candidates")
        != config["models"]["random_forest"]["pilot_candidates"]
        or len(matched.get("pilot", {}).get("seeds", [])) != 3
        or matched.get("pilot", {}).get(
            "same_validation_partition_for_all_candidates_within_seed"
        ) is not True
    ):
        raise ValueError("Matched RF pilot evidence does not verify the configured decision")
    source_paths = [
        "experiments/run_diabetes_compact.py",
        "src/execution/production_authorization.py",
        "src/evaluation/nested_cv.py",
        "src/feature_selection/fitness.py",
        "src/feature_selection/optimizers.py",
        "src/feature_selection/mi.py",
        "src/preprocessing/fold_safe.py",
        "src/evaluation/outer_test_guard.py",
        "src/evaluation/metrics.py",
        "src/splits.py",
        "src/models/factory.py",
        "src/validation/compact_protocol.py",
        "src/reporting/compact_aggregation.py",
        "experiments/run_matched_rf_pilot.py",
    ]
    implementation_hashes = {
        relative: sha256_file(root / relative) for relative in source_paths
    }
    return {
        "schema_version": 2,
        "experiment_id": EXPERIMENT_ID,
        "run_id": run_id,
        "mode": mode,
        "status": "running",
        "started_at_utc": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "completed_at_utc": None,
        "dataset": {
            "id": DATASET_ID,
            "path": config["experiment"]["dataset_path"],
            "sha256": dataset_hash,
            "rows": int(len(X)),
            "predictors": int(X.shape[1]),
            "target_counts": {"0": int((y == 0).sum()), "1": int((y == 1).sum())},
        },
        "config_path": str(Path(config_path).resolve()),
        "configuration_hash": canonical_json_sha256(config),
        "protocol": config,
        "seeds": {
            "global_seed": config["global_seed"],
            "outer_seed": config["outer_seed"],
            "derivation": config["seed_derivation"],
            "optimizer_seeds": expected_optimizer_seed_inventory(config),
            "final_model_seeds": expected_final_model_seed_inventory(config),
        },
        "software": {
            "python": platform.python_version(),
            "packages": _software_versions(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "logical_cpu_count": os.cpu_count(),
        },
        "split_identities": build_split_identities(X, y, config),
        "group_splitting_policy": config["validation"]["group_splitting"],
        "aggregation_policy": config["reporting"],
        "rf_pilot": {
            "path": config["models"]["random_forest"]["pilot_report"],
            "sha256": sha256_file(pilot_path),
            "selected_trees": config["models"]["random_forest"]["final_trees"],
            "fixed_tree_count_basis": config["models"]["random_forest"]["fixed_tree_count_basis"],
            "preprocessing_alignment_check": {
                "path": config["models"]["random_forest"]["preprocessing_alignment_check"],
                "sha256": sha256_file(alignment_path),
                "recommendation": alignment.get("selected_n_estimators_recommendation"),
                "preprocessing": alignment.get("preprocessing"),
                "status": "historical_preprocessing_alignment_evidence",
            },
            "matched_training_only_pilot": {
                "path": config["models"]["random_forest"]["matched_pilot_report"],
                "sha256": sha256_file(matched_path),
                "recommendation": matched.get("recommendation"),
                "seeds": matched["pilot"]["seeds"],
                "outer_test_rows_parsed": matched["outer_test_rows_parsed"],
                "status": "user_approved_practical_choice_not_statistical_superiority",
            },
        },
        "optimizer_runs": 2,
        "candidate_budget": 100,
        "cache_policy": config["cache"],
        "shap_policy": config["shap"],
        "output_directory": str(Path(output_dir).resolve()),
        "artifacts": {},
        "implementation_sha256": implementation_hashes,
        "lifecycle": [{"status": "created"}, {"status": "running"}],
    }


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def write_manifest(output_dir: Path, manifest: dict) -> None:
    path = Path(output_dir) / "manifest.json"
    _atomic_json(path, manifest)
    (Path(output_dir) / "manifest.sha256").write_text(
        sha256_file(path) + "\n", encoding="ascii")


def validate_compact_run(output_dir: Path, repository_root: Path,
                         config_path: Path) -> dict:
    output_dir, root = Path(output_dir).resolve(), Path(repository_root).resolve()
    reasons = []
    allowed_root = (root / "experiments" / "diabetes_compact_v1_runs").resolve()
    if allowed_root not in output_dir.parents:
        reasons.append("Output directory is outside the isolated compact results root")
    manifest_path = output_dir / "manifest.json"
    checksum_path = output_dir / "manifest.sha256"
    if not manifest_path.is_file() or not checksum_path.is_file():
        return {"valid": False, "reasons": reasons + ["Manifest or checksum sidecar is missing"]}
    manifest_bytes = manifest_path.read_bytes()
    if checksum_path.read_text(encoding="ascii").strip() != hashlib.sha256(manifest_bytes).hexdigest():
        reasons.append("Manifest checksum sidecar mismatch")
    try:
        manifest = json.loads(manifest_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {"valid": False, "reasons": reasons + [f"Invalid manifest JSON: {exc}"]}

    try:
        config = load_compact_config(config_path)
        source, X, y, _, dataset_hash = load_diabetes_dataset(root, config)
    except Exception as exc:
        return {"valid": False, "reasons": reasons + [f"Config/dataset validation failed: {exc}"]}
    config_hash = canonical_json_sha256(config)
    if manifest.get("schema_version") != 2:
        reasons.append("Unsupported manifest schema version")
    if manifest.get("experiment_id") != EXPERIMENT_ID:
        reasons.append("Manifest experiment ID mismatch")
    if manifest.get("configuration_hash") != config_hash:
        reasons.append("Manifest configuration hash mismatch")
    if manifest.get("dataset", {}).get("sha256") != dataset_hash:
        reasons.append("Manifest dataset hash mismatch")
    expected_dataset_record = {
        "id": DATASET_ID,
        "path": config["experiment"]["dataset_path"],
        "sha256": dataset_hash,
        "rows": 520,
        "predictors": 16,
        "target_counts": {"0": 200, "1": 320},
    }
    if manifest.get("dataset") != expected_dataset_record:
        reasons.append("Manifest dataset provenance details are inconsistent")
    if manifest.get("output_directory") != str(output_dir):
        reasons.append("Manifest output directory does not match its location")
    if manifest.get("status") not in {"diagnostic_complete", "complete"}:
        reasons.append("Manifest completion status is not complete")
    if manifest.get("mode") not in {"diagnostic", "production"}:
        reasons.append("Manifest mode must be diagnostic or production")
    expected_status = ("diagnostic_complete" if manifest.get("mode") == "diagnostic"
                       else "complete")
    if manifest.get("status") != expected_status:
        reasons.append("Manifest mode and completion status are inconsistent")
    if manifest.get("protocol") != config:
        reasons.append("Manifest protocol does not equal the verified compact configuration")
    seeds = manifest.get("seeds", {})
    if (seeds.get("global_seed") != config["global_seed"]
            or seeds.get("outer_seed") != config["outer_seed"]
            or seeds.get("derivation") != config["seed_derivation"]
            or seeds.get("optimizer_seeds") != expected_optimizer_seed_inventory(config)
            or seeds.get("final_model_seeds") != expected_final_model_seed_inventory(config)):
        reasons.append("Manifest random-seed inventory is incomplete or inconsistent")
    software = manifest.get("software", {})
    required_packages = {"numpy", "pandas", "scikit-learn", "PyYAML", "shap", "matplotlib"}
    if (not software.get("python") or not software.get("platform")
            or not required_packages <= set(software.get("packages", {}))):
        reasons.append("Manifest software/environment inventory is incomplete")
    if not manifest.get("started_at_utc") or not manifest.get("completed_at_utc"):
        reasons.append("Manifest run start/completion timestamps are required")
    if manifest.get("group_splitting_policy") != "identical_predictor_profiles":
        reasons.append("Manifest group-splitting policy mismatch")
    if manifest.get("aggregation_policy") != config["reporting"]:
        reasons.append("Manifest metric-aggregation policy mismatch")
    rf_config = config["models"]["random_forest"]
    pilot_metadata = manifest.get("rf_pilot", {})
    if pilot_metadata.get("sha256") != sha256_file(
            root / rf_config["pilot_report"]):
        reasons.append("RF pilot artifact hash mismatch")
    if pilot_metadata.get("selected_trees") != rf_config["final_trees"]:
        reasons.append("Manifest RF tree count differs from the authoritative configuration")
    alignment_path = root / rf_config["preprocessing_alignment_check"]
    alignment_record = pilot_metadata.get("preprocessing_alignment_check", {})
    if (not alignment_path.is_file()
            or alignment_record.get("sha256") != sha256_file(alignment_path)
            or alignment_record.get("recommendation") != 50
            or alignment_record.get("status")
            != "historical_preprocessing_alignment_evidence"):
        reasons.append("Preprocessing-alignment pilot evidence is missing or inconsistent")
    matched_path = root / rf_config["matched_pilot_report"]
    matched_record = pilot_metadata.get("matched_training_only_pilot", {})
    if (
        not matched_path.is_file()
        or matched_record.get("sha256") != sha256_file(matched_path)
        or matched_record.get("recommendation") != rf_config["final_trees"]
        or matched_record.get("outer_test_rows_parsed") != 0
        or matched_record.get("status")
        != "user_approved_practical_choice_not_statistical_superiority"
    ):
        reasons.append("Matched training-only RF pilot evidence is missing or inconsistent")
    expected_splits = build_split_identities(X, y, config)
    if manifest.get("split_identities") != expected_splits:
        reasons.append("Manifest split identities do not reproduce from dataset and seeds")
    expected_hashes = manifest.get("implementation_sha256", {})
    expected_source_paths = {
        "experiments/run_diabetes_compact.py",
        "src/execution/production_authorization.py",
        "src/evaluation/nested_cv.py",
        "src/feature_selection/fitness.py",
        "src/feature_selection/optimizers.py",
        "src/feature_selection/mi.py",
        "src/preprocessing/fold_safe.py",
        "src/evaluation/outer_test_guard.py",
        "src/evaluation/metrics.py",
        "src/splits.py",
        "src/models/factory.py",
        "src/validation/compact_protocol.py",
        "src/reporting/compact_aggregation.py",
        "experiments/run_matched_rf_pilot.py",
    }
    if set(expected_hashes) != expected_source_paths:
        reasons.append("Manifest implementation checksum inventory is incomplete or unexpected")
    for relative, expected_hash in expected_hashes.items():
        source_file = root / relative
        if not source_file.is_file() or sha256_file(source_file) != expected_hash:
            reasons.append(f"Implementation source hash mismatch: {relative}")

    mode = manifest.get("mode")
    expected_folds = [0] if mode == "diagnostic" else list(range(5))
    result_dir = output_dir / "results"
    result_paths = sorted(result_dir.glob("fold_*.json")) if result_dir.is_dir() else []
    all_json_paths = set(result_dir.glob("*.json")) if result_dir.is_dir() else set()
    aggregate_relative = "results/aggregate_metrics.json"
    expected_json_paths = {result_dir / f"fold_{fold}.json" for fold in expected_folds}
    if mode == "production":
        expected_json_paths.add(output_dir / aggregate_relative)
    if all_json_paths != expected_json_paths:
        reasons.append("Unexpected JSON files exist in compact result directory")
    found_folds = []
    for path in result_paths:
        try:
            fold = int(path.stem.removeprefix("fold_"))
        except ValueError:
            reasons.append(f"Invalid result filename: {path.name}")
            continue
        found_folds.append(fold)
    if found_folds != expected_folds:
        reasons.append(
            f"Result fold records are missing/duplicated: found {found_folds}, "
            f"expected {expected_folds}"
        )
    artifact_records = manifest.get("artifacts")
    expected_artifact_paths = {f"results/fold_{fold}.json" for fold in expected_folds}
    expected_plot_names = {f"shap_summary_fold_{fold}.png" for fold in expected_folds}
    expected_inventory = expected_artifact_paths | expected_plot_names
    if mode == "production":
        expected_inventory.add(aggregate_relative)
    if not isinstance(artifact_records, dict) or set(artifact_records) != expected_inventory:
        reasons.append("Manifest artifact inventory does not exactly match expected result files")
        artifact_records = artifact_records if isinstance(artifact_records, dict) else {}
    budget = 2 if mode == "diagnostic" else 100
    validated_payloads = []
    for fold in expected_folds:
        relative = f"results/fold_{fold}.json"
        path = output_dir / relative
        if not path.is_file():
            reasons.append(f"Required result artifact is missing: {relative}")
            continue
        if artifact_records.get(relative) != sha256_file(path):
            reasons.append(f"Result artifact checksum mismatch: {relative}")
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            reasons.append(f"Unable to read {relative}: {exc}")
            continue
        validated_payloads.append(payload)
        expected_unit_splits = [
            row for row in expected_splits
            if row["repeat"] == 0 and row["outer_fold"] == fold
        ]
        if payload.get("split_manifests") != expected_unit_splits:
            reasons.append(f"Result split identities do not match reproducible manifest for fold {fold}")
        reasons.extend(
            f"{relative}: {reason}" for reason in validate_compact_unit(
                payload, config, config_hash, dataset_hash, X, y,
                fold, mode, budget)
        )
        shap_plot = output_dir / f"shap_summary_fold_{fold}.png"
        if not shap_plot.is_file() or shap_plot.stat().st_size == 0:
            reasons.append(f"SHAP summary plot is missing or empty for fold {fold}")
        elif artifact_records.get(shap_plot.name) != sha256_file(shap_plot):
            reasons.append(f"SHAP plot checksum mismatch for fold {fold}")

    if mode == "production":
        aggregate_path = output_dir / aggregate_relative
        expected_aggregate_checksum = (
            artifact_records.get(aggregate_relative)
            if isinstance(artifact_records, dict) else ""
        )
        reasons.extend(validate_compact_aggregate_artifact(
            aggregate_path,
            expected_aggregate_checksum,
            validated_payloads,
            len(X),
        ))

    if isinstance(artifact_records, dict):
        result_inventory = {name for name in artifact_records if name.startswith("results/")}
        plot_inventory = {name for name in artifact_records if name.startswith("shap_summary")}
        if result_inventory != expected_artifact_paths or plot_inventory != expected_plot_names:
            reasons.append("Unexpected or missing checksummed artifacts")
    return {
        "valid": not reasons,
        "reasons": reasons,
        "experiment_id": manifest.get("experiment_id"),
        "mode": mode,
        "folds": found_folds,
        "dataset_sha256": dataset_hash,
        "configuration_hash": config_hash,
        "result_files": len(result_paths),
        "source_dataset": str(source),
    }
