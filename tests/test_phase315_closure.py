import sys
import types

import numpy as np
import pandas as pd
import pytest


def test_expected_unit_manifest_is_complete_and_consistent():
    from src.reporting.analyze import validate_expected_unit_manifest

    manifest = validate_expected_unit_manifest("experiments/expected_unit_manifest.csv")
    assert len(manifest) == 40
    assert manifest.groupby("experiment").size().to_dict() == {
        "primary": 20, "sens_alpha": 20
    }


def test_expected_unit_manifest_detects_duplicates(tmp_path):
    from src.reporting.analyze import validate_expected_unit_manifest

    manifest = pd.read_csv("experiments/expected_unit_manifest.csv").iloc[:-1]
    manifest = pd.concat([manifest, manifest.iloc[[0]]], ignore_index=True)
    path = tmp_path / "manifest.csv"
    manifest.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Duplicate"):
        validate_expected_unit_manifest(path)


def test_expected_unit_reconciliation_detects_missing_and_missing_metrics(tmp_path):
    from src.reporting.analyze import reconcile_expected_units

    manifest = pd.read_csv("experiments/expected_unit_manifest.csv")
    manifest.to_csv(tmp_path / "manifest.csv", index=False)
    (tmp_path / "results" / "primary" / "early_diabetes_uci_529").mkdir(parents=True)
    (tmp_path / "results" / "primary" / "early_diabetes_uci_529" / "r0_f0.json").write_text(
        '{"complete": true, "metrics": [{"mcc": 1.0}]}')
    report = reconcile_expected_units(tmp_path / "results", tmp_path / "manifest.csv")
    assert set(report.status) == {"missing_metrics", "missing"}


def test_optimizer_run_validation_detects_partial_and_inconsistent_records():
    from src.reporting.analyze import validate_optimizer_run_records

    valid = {"seed": 1, "runtime_s": 0.1, "convergence": [0.5, 0.4],
             "best_so_far_fitness": 0.4, "n_requests": 300, "n_unique": 250,
             "n_cache_hits": 50, "stop_reason": "budget",
             "termination_reason": "budget", "budget_exhausted": True}
    assert validate_optimizer_run_records([valid], budget=300)
    partial = dict(valid)
    partial.pop("runtime_s")
    with pytest.raises(ValueError, match="missing fields"):
        validate_optimizer_run_records([partial], budget=300)
    with pytest.raises(ValueError, match="does not match"):
        validate_optimizer_run_records([{**valid, "best_so_far_fitness": 0.7}], budget=300)


def test_protocol_shap_uses_outer_training_and_records_provenance(monkeypatch):
    from src.evaluation.nested_cv import _protocol_shap_by_original

    class Explainer:
        def __init__(self, model):
            pass

        def shap_values(self, X):
            return np.ones((len(X), X.shape[1]))

    fake_shap = types.SimpleNamespace(TreeExplainer=Explainer)
    monkeypatch.setitem(sys.modules, "shap", fake_shap)
    fm = types.SimpleNamespace(original_names=["a", "b"], groups=[["a"], ["b"]])
    mask = np.array([True, True])
    row = _protocol_shap_by_original(
        object(), fm, mask, np.ones((4, 2)), "dataset", 0, 0, "ALL")
    assert row["status"] == "complete"
    assert row["outer_test_observations_used"] is True
    assert row["explanation_provenance"] == "held_out_outer_fold_encoded_matrix"
    assert row["selected_features"] == ["a", "b"]


def test_protocol_shap_failure_is_explicit(monkeypatch):
    from src.evaluation.nested_cv import _protocol_shap_by_original

    class BrokenExplainer:
        def __init__(self, model):
            raise RuntimeError("unsupported")

    monkeypatch.setitem(sys.modules, "shap", types.SimpleNamespace(TreeExplainer=BrokenExplainer))
    fm = types.SimpleNamespace(original_names=["a"], groups=[["a"]])
    row = _protocol_shap_by_original(
        object(), fm, np.array([True]), np.ones((3, 1)), "dataset", 0, 0, "ALL")
    assert row["status"] == "failed"
    assert "unsupported" in row["error"]
