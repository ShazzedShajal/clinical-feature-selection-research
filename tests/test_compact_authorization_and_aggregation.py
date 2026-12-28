import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from experiments import run_diabetes_compact as compact_runner
from src.evaluation.metrics import binary_metrics
from src.execution.production_authorization import (
    FULL_EXPERIMENT_CONFIRMATION_PHRASE,
    ProductionAuthorizationError,
    authorize_compact_outer_fold,
    authorize_compact_execution,
    issue_production_authorization,
)
from src.reporting.compact_aggregation import aggregate_compact_fold_payloads
from src.validation.compact_protocol import (
    METHODS,
    load_compact_config,
    validate_compact_aggregate,
    validate_compact_aggregate_artifact,
    sha256_file,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "diabetes_compact_v1.yaml"


def _authorized_config(tmp_path, value=True):
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    config["execution"]["full_main_experiment_authorized"] = value
    path = tmp_path / "authorized_compact.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return path


def _authorization(source="python_api"):
    return issue_production_authorization(
        FULL_EXPERIMENT_CONFIRMATION_PHRASE,
        source=source,
    )


def test_cli_without_confirmation_rejects_before_runner(monkeypatch):
    invoked = []
    monkeypatch.setattr(compact_runner, "run", lambda *args, **kwargs: invoked.append(args))

    with pytest.raises(SystemExit) as exc:
        compact_runner.main(["--execute", "--config", str(CONFIG_PATH)])

    assert exc.value.code == 2
    assert invoked == []


def test_cli_confirmation_passes_gate_without_starting_production_unit(
    monkeypatch, tmp_path
):
    config_path = _authorized_config(tmp_path)
    loaded = []
    executed_units = []

    class GateReached(Exception):
        pass

    def dataset_loader(*args, **kwargs):
        loaded.append(True)
        raise GateReached

    monkeypatch.setattr(compact_runner, "load_diabetes_dataset", dataset_loader)
    monkeypatch.setattr(
        compact_runner,
        "run_outer_fold_protocol",
        lambda *args, **kwargs: executed_units.append(True),
    )

    with pytest.raises(GateReached):
        compact_runner.main([
            "--execute",
            "--confirm-full-experiment",
            "--config",
            str(config_path),
        ])

    assert loaded == [True]
    assert executed_units == []


def test_direct_production_run_rejects_without_capability_before_data_access(
    monkeypatch
):
    data_access = []
    production_units = []
    monkeypatch.setattr(
        compact_runner,
        "load_diabetes_dataset",
        lambda *args, **kwargs: data_access.append(True),
    )
    monkeypatch.setattr(
        compact_runner,
        "run_outer_fold_protocol",
        lambda *args, **kwargs: production_units.append(True),
    )

    with pytest.raises(ProductionAuthorizationError, match="disabled"):
        compact_runner.run("production", CONFIG_PATH)

    assert data_access == []
    assert production_units == []


def test_direct_production_api_authorization_passes_gate_only(
    monkeypatch, tmp_path
):
    config_path = _authorized_config(tmp_path)
    loaded = []
    production_units = []

    class GateReached(Exception):
        pass

    def dataset_loader(*args, **kwargs):
        loaded.append(True)
        raise GateReached

    monkeypatch.setattr(compact_runner, "load_diabetes_dataset", dataset_loader)
    monkeypatch.setattr(
        compact_runner,
        "run_outer_fold_protocol",
        lambda *args, **kwargs: production_units.append(True),
    )

    with pytest.raises(GateReached):
        compact_runner.run(
            "production", config_path, authorization=_authorization()
        )

    assert loaded == [True]
    assert production_units == []


def test_yaml_false_cannot_be_bypassed_by_valid_capability(tmp_path, monkeypatch):
    false_config = _authorized_config(tmp_path, value=False)
    data_access = []
    monkeypatch.setattr(
        compact_runner,
        "load_diabetes_dataset",
        lambda *args, **kwargs: data_access.append(True),
    )

    with pytest.raises(ProductionAuthorizationError, match="is false"):
        compact_runner.run(
            "production", false_config, authorization=_authorization()
        )

    assert data_access == []


@pytest.mark.parametrize("value", [None, "true", 1])
def test_missing_or_malformed_yaml_authorization_fails_closed(tmp_path, value):
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    if value is None:
        del config["execution"]["full_main_experiment_authorized"]
    else:
        config["execution"]["full_main_experiment_authorized"] = value
    path = tmp_path / "malformed_authorization.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    with pytest.raises(ValueError, match="full_main_experiment_authorized"):
        load_compact_config(path)


def test_missing_capability_and_wrong_confirmation_fail_closed(tmp_path):
    config = load_compact_config(_authorized_config(tmp_path))

    with pytest.raises(ProductionAuthorizationError, match="one-use"):
        authorize_compact_execution("production", config)
    with pytest.raises(ProductionAuthorizationError, match="exact explicit"):
        issue_production_authorization("yes", source="python_api")


def test_expired_authorization_and_invalid_capability_fail_closed(
    monkeypatch, tmp_path
):
    from src.execution import production_authorization

    config = load_compact_config(_authorized_config(tmp_path))
    now = [1000.0]
    monkeypatch.setattr(production_authorization, "time", lambda: now[0])
    token = _authorization()
    now[0] += production_authorization.AUTHORIZATION_MAX_AGE_SECONDS + 1
    with pytest.raises(ProductionAuthorizationError, match="expired"):
        authorize_compact_execution("production", config, token)
    with pytest.raises(ProductionAuthorizationError, match="one-use"):
        authorize_compact_execution("production", config, object())


def test_resume_and_reused_authorization_cannot_start_execution(
    monkeypatch, tmp_path
):
    config_path = _authorized_config(tmp_path)
    token = _authorization()
    authorize_compact_execution(
        "production", load_compact_config(config_path), token
    )
    production_units = []
    monkeypatch.setattr(
        compact_runner,
        "run_outer_fold_protocol",
        lambda *args, **kwargs: production_units.append(True),
    )

    with pytest.raises(ProductionAuthorizationError, match="already used"):
        compact_runner.run("production", config_path, authorization=token)
    with pytest.raises(ValueError, match="Unsupported compact run mode"):
        compact_runner.run("resume", config_path, authorization=_authorization())

    assert production_units == []


def test_compact_outer_fold_orchestrator_rejects_missing_run_permit(monkeypatch):
    from src.evaluation import nested_cv

    started = []
    monkeypatch.setattr(nested_cv, "make_final", lambda *args, **kwargs: started.append(True))
    with pytest.raises(ProductionAuthorizationError, match="run-scoped permit"):
        nested_cv.run_outer_fold_protocol(
            "early_diabetes_uci_529",
            None,
            None,
            None,
            0,
            0,
            None,
            None,
            {
                "compact_protocol_id": "diabetes_compact_v1",
                "compact_execution_mode": "production",
            },
        )
    assert started == []


def test_compact_fold_without_marker_or_capability_never_reaches_downstream(monkeypatch):
    from src.evaluation import nested_cv

    production_preprocessing = []
    model_fitting = []
    prediction = []
    monkeypatch.setattr(
        nested_cv, "fit_transform_fold",
        lambda *args, **kwargs: production_preprocessing.append(True),
    )
    monkeypatch.setattr(
        nested_cv, "make_final",
        lambda *args, **kwargs: model_fitting.append(True),
    )

    compact_config = {
        "global_seed": 2026,
        "inner_splits": 3,
        "fitness_splits": 2,
        "alpha_primary": 0.95,
        "optimizer_runs": 2,
        "pop": 10,
        "budget": 100,
        "methods": list(METHODS),
    }
    with pytest.raises(
        ProductionAuthorizationError,
        match="identity marker is missing",
    ):
        nested_cv.run_outer_fold_protocol(
            "early_diabetes_uci_529",
            None,
            None,
            None,
            0,
            0,
            None,
            None,
            compact_config,
        )
    assert production_preprocessing == []
    assert model_fitting == []
    assert prediction == []


def test_production_permit_is_limited_to_ordered_five_outer_folds(tmp_path):
    config = load_compact_config(_authorized_config(tmp_path))
    permit = authorize_compact_execution(
        "production", config, _authorization()
    )
    for fold in range(5):
        authorize_compact_outer_fold(
            "diabetes_compact_v1", "production", 0, fold, permit
        )
    with pytest.raises(ProductionAuthorizationError, match="exactly once in order"):
        authorize_compact_outer_fold(
            "diabetes_compact_v1", "production", 0, 0, permit
        )


def test_diagnostic_gate_remains_available_without_production_authorization():
    config = load_compact_config(CONFIG_PATH)
    assert config["execution"]["full_main_experiment_authorized"] is False
    assert authorize_compact_execution("diagnostic", config) is None


def _fold_payload(fold, indices, labels, predictions, probabilities):
    metrics = []
    prediction_rows = []
    for method in METHODS:
        values = binary_metrics(labels, predictions, probabilities)
        metrics.append({"method": method, **values})
        prediction_rows.append({
            "method": method,
            "test_index": list(indices),
            "y_true": list(labels),
            "y_pred": list(predictions),
            "y_prob": list(probabilities),
        })
    return {
        "repeat": 0,
        "fold": fold,
        "status": "complete",
        "complete": True,
        "metrics": metrics,
        "predictions": prediction_rows,
    }


def test_oof_row_level_metrics_and_fold_macro_ranking_metrics_are_distinct():
    fold_payloads = [
        _fold_payload(0, [0, 1], [1, 1], [1, 0], [0.9, 0.8]),
        _fold_payload(1, [2, 3], [1, 0], [0, 0], [0.4, 0.3]),
    ]

    aggregate = aggregate_compact_fold_payloads(
        fold_payloads, expected_folds=(0, 1), expected_rows=4
    )
    all_method = aggregate["methods"]["ALL"]
    assert aggregate["primary_metric"] == "mcc"
    assert all_method["primary_metric"] == "mcc"
    pooled_mcc = binary_metrics(
        [1, 1, 1, 0], [1, 0, 0, 0], [0.9, 0.8, 0.4, 0.3]
    )["mcc"]
    assert all_method["primary_metrics"]["mcc"] == pytest.approx(pooled_mcc)
    assert all_method["secondary_metrics"]["f1"] == pytest.approx(0.5)
    assert all_method["outer_fold_summary"]["f1"]["mean"] == pytest.approx(1 / 3)
    assert all_method["outer_fold_summary"]["f1"]["sample_sd"] == pytest.approx(
        np.std([2 / 3, 0], ddof=1)
    )
    assert "roc_auc" not in all_method["pooled_oof_row_level_metrics"]
    assert aggregate["aggregation_policy"]["pooled_roc_auc_or_average_precision"] == (
        "not_reported"
    )
    assert all(
        method["secondary_metrics"]["f1"] == pytest.approx(0.5)
        for method in aggregate["methods"].values()
    )


def test_roc_auc_uses_unweighted_fold_mean_not_pooled_ranking():
    fold_payloads = [
        _fold_payload(0, [0, 1], [1, 0], [1, 0], [0.6, 0.5]),
        _fold_payload(1, [2, 3], [1, 0], [1, 0], [0.4, 0.7]),
    ]

    aggregate = aggregate_compact_fold_payloads(
        fold_payloads, expected_folds=(0, 1), expected_rows=4
    )
    assert aggregate["methods"]["ALL"]["secondary_metrics"]["roc_auc"] == pytest.approx(0.5)
    assert "roc_auc" not in aggregate["methods"]["ALL"]["pooled_oof_row_level_metrics"]


def test_aggregate_rejects_repeated_observations_and_altered_metrics():
    folds = [
        _fold_payload(fold, [fold * 2, fold * 2 + 1], [1, 0], [1, 0], [0.8, 0.2])
        for fold in range(5)
    ]
    aggregate = aggregate_compact_fold_payloads(folds, expected_rows=10)
    assert aggregate["observation_count"] == 10
    assert validate_compact_aggregate(aggregate, folds, expected_rows=10) == []

    altered = json.loads(json.dumps(aggregate))
    altered["methods"]["ALL"]["secondary_metrics"]["f1"] = 0.0
    assert validate_compact_aggregate(altered, folds, expected_rows=10)

    repeated = list(folds)
    repeated[-1] = _fold_payload(4, [0, 9], [1, 0], [1, 0], [0.8, 0.2])
    with pytest.raises(ValueError, match="repeat held-out"):
        aggregate_compact_fold_payloads(repeated, expected_rows=10)


def test_aggregate_artifact_validator_checks_checksum_and_reproducibility(tmp_path):
    folds = [
        _fold_payload(fold, [fold * 2, fold * 2 + 1], [1, 0], [1, 0], [0.8, 0.2])
        for fold in range(5)
    ]
    aggregate = aggregate_compact_fold_payloads(folds, expected_rows=10)
    path = tmp_path / "aggregate_metrics.json"
    path.write_text(json.dumps(aggregate), encoding="utf-8")
    checksum = sha256_file(path)

    assert validate_compact_aggregate_artifact(path, checksum, folds, 10) == []
    assert validate_compact_aggregate_artifact(path, "0" * 64, folds, 10) == [
        "Aggregate metrics artifact checksum mismatch"
    ]

    altered = json.loads(path.read_text(encoding="utf-8"))
    altered["methods"]["ALL"]["secondary_metrics"]["f1"] = 0.0
    path.write_text(json.dumps(altered), encoding="utf-8")
    assert validate_compact_aggregate_artifact(
        path, sha256_file(path), folds, 10
    ) == ["Aggregate metrics do not reproduce from the validated outer-fold predictions"]
