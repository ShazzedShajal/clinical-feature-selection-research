import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from sklearn.model_selection import StratifiedGroupKFold

from experiments.run_diabetes_compact import (
    _protocol_settings,
    _runtime_config,
    _unit_payload,
)
from src.validation.compact_protocol import (
    build_run_manifest,
    build_split_identities,
    load_compact_config,
    sha256_file,
    validate_compact_config,
    validate_compact_unit,
    predictor_group_ids,
    write_manifest,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "diabetes_compact_v1.yaml"


def compact_synthetic_data(n_groups=40, copies=2):
    profile = np.repeat(np.arange(n_groups), copies)
    X = pd.DataFrame({
        "Age": 20 + profile,
        "Symptom": np.where(profile % 3 == 0, "Yes", "No"),
    })
    y = (profile % 2).astype(int)
    return X, y


def test_compact_configuration_identity_and_yaml_round_trip():
    config = load_compact_config(CONFIG_PATH)
    assert config["experiment"]["name"] == "diabetes_compact_v1"
    assert config["experiment"]["dataset"] == "early_diabetes_uci_529"
    assert config["validation"]["outer_splits"] == 5
    assert config["validation"]["outer_repeats"] == 1
    assert config["validation"]["inner_splits"] == 3
    assert config["validation"]["fitness_splits"] == 2
    assert config["feature_selection"]["optimizer_runs"] == 2
    assert config["feature_selection"]["candidate_requests_per_run"] == 100
    assert config["feature_selection"]["population_size"] == 10
    assert config["feature_selection"]["alpha"] == 0.95
    assert config["models"]["random_forest"]["pilot_candidates"] == [50, 100, 150]
    rf = config["models"]["random_forest"]
    assert rf["fitness_cv_trees"] == 50
    assert rf["inner_validation_trees"] == 50
    assert rf["final_trees"] == 50
    validate_compact_config(yaml.safe_load(yaml.safe_dump(config, sort_keys=False)))
    assert config["cache"]["exact_fit_model_cache"] is False
    assert config["reporting"]["primary_metric"] == "mcc"
    assert set(config["reporting"]["secondary_metrics"]) == {
        "f1", "accuracy", "precision", "sensitivity",
        "specificity", "roc_auc", "average_precision", "brier",
    }


def test_dataset_identity_is_pinned_without_loading_dataset_rows():
    config = load_compact_config(CONFIG_PATH)
    assert config["experiment"]["dataset_path"] == (
        "data/raw/Diabetes/diabetes_data_upload.csv"
    )
    assert config["experiment"]["dataset_sha256"] == (
        "7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137"
    )
    X, _ = compact_synthetic_data()
    assert len(np.unique(predictor_group_ids(X))) == 40


def test_compact_outer_and_inner_groups_do_not_leak_on_synthetic_data():
    config = load_compact_config(CONFIG_PATH)
    X, y = compact_synthetic_data()
    groups = predictor_group_ids(X)

    outer = StratifiedGroupKFold(
        n_splits=config["validation"]["outer_splits"],
        shuffle=True,
        random_state=config["outer_seed"],
    )
    train, validation = next(outer.split(X, y, groups))
    assert not set(groups[train]) & set(groups[validation])

    inner = StratifiedGroupKFold(
        n_splits=config["validation"]["inner_splits"],
        shuffle=True,
        random_state=2026,
    )
    inner_train, inner_validation = next(
        inner.split(X.iloc[train], y[train], groups[train])
    )
    assert not set(groups[train][inner_train]) & set(
        groups[train][inner_validation]
    )


@pytest.mark.parametrize(
    "path,value",
    [
        (("validation", "outer_repeats"), 2),
        (("validation", "fitness_splits"), 3),
        (("feature_selection", "optimizer_runs"), 3),
        (("feature_selection", "candidate_requests_per_run"), 300),
        (("models", "random_forest", "final_trees"), 100),
        (("models", "random_forest", "inner_validation_trees"), 100),
        (("models", "random_forest", "fitness_cv_trees"), 100),
        (("cache", "exact_fit_model_cache"), True),
    ],
)
def test_compact_config_rejects_legacy_or_incompatible_settings(path, value):
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    target = config
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError, match="Compact configuration mismatch"):
        validate_compact_config(config)


@pytest.mark.parametrize(
    "primary,value",
    [
        (None, None),
        ("reporting.primary_metric", "f1"),
        ("reporting.primary_metric", None),
    ],
)
def test_compact_config_rejects_missing_invalid_or_conflicting_primary_metric(
    primary, value
):
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    if primary is None:
        pass
    elif value is None:
        del config["reporting"]["primary_metric"]
    else:
        config["reporting"]["primary_metric"] = value
    if primary is None:
        config["reporting"]["primary_metric"] = "accuracy"
    with pytest.raises(ValueError, match="primary_metric|primary"):
        validate_compact_config(config)


def test_all_production_rf_stages_are_resolved_from_config():
    config = load_compact_config(CONFIG_PATH)
    protocol = _protocol_settings(config)
    runtime = _runtime_config(config, effective_budget=100)

    assert protocol["fitness_n_estimators"] == 50
    assert protocol["inner_validation_rf_trees"] == 50
    assert protocol["final_rf_trees"] == 50
    assert runtime["fitness_n_estimators"] == 50
    assert runtime["inner_validation_rf_trees"] == 50
    assert runtime["final_rf_trees"] == 50
    assert runtime["budget"] == 100
    assert runtime["optimizer_runs"] == 2
    assert runtime["pop"] == 10

    payload = _unit_payload(
        {"metrics": [{"method": "ALL"}]},
        fold=0,
        config_hash="config-hash",
        dataset_hash=config["experiment"]["dataset_sha256"],
        diagnostic=False,
        effective_budget=100,
        protocol=protocol,
    )
    assert payload["protocol"] == protocol
    assert payload["metrics"][0]["n_estimators"] == 50


def test_split_manifest_covers_existing_cv_protocol_with_synthetic_data():
    config = load_compact_config(CONFIG_PATH)
    X, y = compact_synthetic_data()
    identities = build_split_identities(X, y, config)
    assert len(identities) == 60
    assert sum(row["partition_role"] == "outer_test" for row in identities) == 5
    assert sum(row["partition_role"] == "inner" for row in identities) == 15
    assert sum(row["partition_role"] == "fitness" for row in identities) == 30
    assert sum(row["partition_role"] == "outer_fitness" for row in identities) == 10


def test_manifest_records_approved_tree_count_and_matched_pilot(tmp_path):
    config = load_compact_config(CONFIG_PATH)
    X, y = compact_synthetic_data()
    manifest = build_run_manifest(
        ROOT,
        CONFIG_PATH,
        config,
        config["experiment"]["dataset_sha256"],
        X,
        y,
        tmp_path,
        "synthetic-config-check",
        "diagnostic",
    )

    assert manifest["rf_pilot"]["selected_trees"] == 50
    assert manifest["rf_pilot"]["matched_training_only_pilot"][
        "recommendation"
    ] == 50
    assert manifest["rf_pilot"]["matched_training_only_pilot"][
        "outer_test_rows_parsed"
    ] == 0
    assert manifest["protocol"]["models"]["random_forest"]["fitness_cv_trees"] == 50
    assert manifest["protocol"]["models"]["random_forest"]["inner_validation_trees"] == 50
    assert manifest["protocol"]["models"]["random_forest"]["final_trees"] == 50
    assert manifest["schema_version"] == 2
    assert manifest["aggregation_policy"] == config["reporting"]
    write_manifest(tmp_path, manifest)
    persisted = tmp_path / "manifest.json"
    assert json.loads(persisted.read_text(encoding="utf-8"))["schema_version"] == 2
    assert (tmp_path / "manifest.sha256").read_text(encoding="ascii").strip() == (
        sha256_file(persisted)
    )


def test_compact_strict_unit_rejects_incomplete_and_incompatible_result():
    config = load_compact_config(CONFIG_PATH)
    X, y = compact_synthetic_data()
    reasons = validate_compact_unit(
        {"complete": True},
        config,
        "0" * 64,
        config["experiment"]["dataset_sha256"],
        X,
        y,
        fold=0,
        mode="diagnostic",
        effective_budget=2,
    )
    assert any("status=complete" in reason for reason in reasons)
    assert any("Configuration hash mismatch" in reason for reason in reasons)
    assert any("optimizer run records" in reason for reason in reasons)
