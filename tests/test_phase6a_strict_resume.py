import importlib.util
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "experiments" / "expected_unit_manifest.csv"


def valid_payload(experiment="primary", dataset="early_diabetes_uci_529",
                  repeat=0, fold=0, alpha=0.95):
    from src.validation.provenance import (
        APPROVED_DATASETS,
        build_seed_provenance,
        configuration_fingerprint,
        derive_seed,
        partition_fingerprint,
    )
    methods = ["ALL", "MI", "BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"]
    metrics = []
    for method in methods:
        metrics.append({
            "dataset": dataset,
            "repeat": repeat,
            "fold": fold,
            "method": method,
            "alpha": alpha,
            "mcc": 0.5,
            "f1": 0.5,
            "sensitivity": 0.5,
            "specificity": 0.5,
            "precision": 0.5,
            "roc_auc": 0.5,
            "average_precision": 0.5,
        })
    optimizer_runs = []
    for method in ("BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"):
        for run in range(3):
            optimizer_runs.append({
                "dataset": dataset,
                "repeat": repeat,
                "fold": fold,
                "method": method,
                "alpha": alpha,
                "run": run,
                "n_requests": 300,
                "budget_exhausted": True,
                "n_unique": 250,
                "n_cache_hits": 50,
                "seed": derive_seed(
                    2026, dataset, repeat, fold,
                    method.removeprefix("MI+").lower(),
                    method.startswith("MI+"),
                    run,
                ),
            })
    split_manifests = []
    split_manifests.append({
        "dataset": dataset,
        "repeat": repeat,
        "outer_fold": fold,
        "inner_fold": None,
        "fitness_fold": None,
        "partition_role": "outer_test",
        "seed": 2026,
        "train_row_identifiers": [0, 1, 2, 3],
        "validation_row_identifiers": [4],
        "train_partition_hash": partition_fingerprint([0, 1, 2, 3]),
        "validation_partition_hash": partition_fingerprint([4]),
    })
    for inner_fold in range(3):
        split_manifests.append({
            "partition_role": "inner",
            "inner_fold": inner_fold,
            "fitness_fold": None,
            "train_row_identifiers": [0, 1],
            "validation_row_identifiers": [2, 3],
            "train_partition_hash": partition_fingerprint([0, 1]),
            "validation_partition_hash": partition_fingerprint([2, 3]),
        })
        for fitness_fold in range(3):
            split_manifests.append({
                "partition_role": "fitness",
                "inner_fold": inner_fold,
                "fitness_fold": fitness_fold,
                "train_row_identifiers": [0],
                "validation_row_identifiers": [1],
                "train_partition_hash": partition_fingerprint([0]),
                "validation_partition_hash": partition_fingerprint([1]),
            })
    for fitness_fold in range(3):
        split_manifests.append({
            "partition_role": "outer_fitness",
            "inner_fold": None,
            "fitness_fold": fitness_fold,
            "train_row_identifiers": [0, 1, 2],
            "validation_row_identifiers": [3],
            "train_partition_hash": partition_fingerprint([0, 1, 2]),
            "validation_partition_hash": partition_fingerprint([3]),
        })
    spec = APPROVED_DATASETS[dataset] if dataset in APPROVED_DATASETS else APPROVED_DATASETS["early_diabetes_uci_529"]
    payload = {
        "experiment": experiment,
        "dataset": dataset,
        "repeat": repeat,
        "fold": fold,
        "train_index": [0, 1, 2, 3],
        "test_index": [4],
        "complete": True,
        "pipeline": "protocol",
        "status": "complete",
        "config": {
            "alpha_primary": alpha,
            "pop": 20,
            "budget": 300,
            "optimizer_runs": 3,
            "fitness_splits": 3,
            "inner_splits": 3,
            "fitness_n_estimators": 300,
            "inner_validation_rf_trees": 300,
            "final_rf_trees": 300,
            "exact_fit_cache": False,
            "n_jobs": 1,
            "optimizers": ["bpso", "bgwo", "bga"],
        },
        "metrics": metrics,
        "optimizer_runs": optimizer_runs,
        "config_fingerprint": configuration_fingerprint(),
        "dataset_provenance": {
            "dataset_id": dataset,
            "canonical_source_path": spec["canonical_source_path"],
            "file_size": spec["file_size"],
            "sha256": spec["sha256"],
        },
        "seed_provenance": build_seed_provenance(
            experiment, dataset, repeat, fold, alpha,
            derive_seed(2026, dataset, repeat, fold, "protocol_inner"),
            derive_seed(2026, dataset, repeat, fold, "protocol_mi"),
        ),
        "split_manifests": split_manifests,
        "outer_test_access": {
            "authorized": True,
            "materialized": True,
            "materialization_count": 1,
        },
    }
    return payload


def write_unit(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def validate(path, identity=("primary", "early_diabetes_uci_529", 0, 0, 0.95),
             repository_root=None, approved_datasets=None):
    from src.validation.strict_unit_validator import validate_strict_unit
    return validate_strict_unit(
        path, identity, manifest_path=MANIFEST,
        repository_root=repository_root,
        approved_datasets=approved_datasets,
    )


def test_correct_valid_unit_passes(tmp_path):
    path = write_unit(tmp_path / "r0_f0.json", valid_payload())
    result = validate(path)
    assert result.valid, result.reasons


@pytest.mark.parametrize("payload,identity,reason", [
    (valid_payload(dataset="cleveland_uci_45"), ("primary", "early_diabetes_uci_529", 0, 0, 0.95), "dataset"),
    (valid_payload(repeat=1), ("primary", "early_diabetes_uci_529", 0, 0, 0.95), "repeat"),
    (valid_payload(fold=1), ("primary", "early_diabetes_uci_529", 0, 0, 0.95), "fold"),
    (valid_payload(alpha=0.98), ("primary", "early_diabetes_uci_529", 0, 0, 0.95), "alpha"),
])
def test_wrong_identity_is_rejected(tmp_path, payload, identity, reason):
    path = write_unit(tmp_path / "wrong.json", payload)
    result = validate(path, identity)
    assert not result.valid
    assert any(reason in item.lower() for item in result.reasons)


def test_missing_method_is_rejected(tmp_path):
    payload = valid_payload()
    payload["metrics"] = [row for row in payload["metrics"] if row["method"] != "MI"]
    result = validate(write_unit(tmp_path / "missing_method.json", payload))
    assert not result.valid
    assert any("Missing expected methods" in reason for reason in result.reasons)


def test_missing_required_metric_is_rejected(tmp_path):
    payload = valid_payload()
    for row in payload["metrics"]:
        row.pop("roc_auc")
    result = validate(write_unit(tmp_path / "missing_metric.json", payload))
    assert not result.valid
    assert any("roc_auc" in reason for reason in result.reasons)


def test_insufficient_optimizer_run_accounting_is_rejected(tmp_path):
    payload = valid_payload()
    payload["optimizer_runs"] = [
        row for row in payload["optimizer_runs"] if row["method"] != "BPSO"
    ]
    result = validate(write_unit(tmp_path / "missing_runs.json", payload))
    assert not result.valid
    assert any("BPSO" in reason and "found 0" in reason for reason in result.reasons)


@pytest.mark.parametrize("key,value", [
    ("pop", 10),
    ("budget", 200),
    ("fitness_n_estimators", 100),
    ("inner_validation_rf_trees", 100),
    ("final_rf_trees", 100),
])
def test_wrong_population_budget_or_rf_settings_are_rejected(tmp_path, key, value):
    payload = valid_payload()
    payload["config"][key] = value
    result = validate(write_unit(tmp_path / f"{key}.json", payload))
    assert not result.valid
    assert any(key in reason for reason in result.reasons)


def test_complete_true_alone_cannot_cause_skip(tmp_path):
    path = write_unit(tmp_path / "weak.json", {"complete": True})
    result = validate(path)
    assert not result.valid


def test_invalid_json_cannot_cause_skip(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text("{not json", encoding="utf-8")
    result = validate(path)
    assert not result.valid


def test_valid_completed_output_is_never_overwritten_by_general_logic(tmp_path, monkeypatch):
    path = write_unit(tmp_path / "r0_f0.json", valid_payload())
    original = path.read_bytes()
    result = validate(path)
    assert result.valid
    assert path.read_bytes() == original


def load_runner():
    spec = importlib.util.spec_from_file_location(
        "phase6a_run_experiments",
        ROOT / "experiments" / "run_experiments.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_direct_run_unit_cannot_overwrite_valid_completed_output(tmp_path, monkeypatch):
    runner = load_runner()
    out = tmp_path / "r0_f0.json"
    write_unit(out, valid_payload())
    original = out.read_bytes()
    monkeypatch.setattr(runner, "load_dataset", lambda *args: (_ for _ in ()).throw(AssertionError("must not execute")))

    result = runner.run_unit(
        "primary", "early_diabetes_uci_529", 0, 0,
        [0], [1],
        {"alpha_primary": 0.95},
        out, tmp_path, False, "protocol",
    )
    assert result["status"] == "already_complete"
    assert out.read_bytes() == original


def test_retry_of_invalid_unit_preserves_artifact_until_success(tmp_path, monkeypatch):
    runner = load_runner()
    out = tmp_path / "r0_f0.json"
    invalid = b'{"complete": false}'
    out.write_bytes(invalid)
    monkeypatch.setattr(runner, "load_dataset", lambda *args: (_ for _ in ()).throw(RuntimeError("boom")))

    result = runner.run_unit(
        "primary", "early_diabetes_uci_529", 0, 0,
        [0], [1],
        {"alpha_primary": 0.95},
        out, tmp_path, False, "protocol",
    )
    assert result["status"] == "failed"
    assert out.read_bytes() == invalid


def test_general_protocol_execution_rejects_n_jobs_not_one(monkeypatch):
    runner = load_runner()
    monkeypatch.setattr(sys, "argv", [
        "run_experiments.py", "--exp", "primary",
        "--pipeline", "protocol", "--n-jobs", "2",
    ])
    with pytest.raises(ValueError, match="requires --n-jobs 1"):
        runner.main()


def test_primary_and_sensitivity_identities_cannot_be_confused(tmp_path):
    primary = write_unit(tmp_path / "primary.json", valid_payload(
        experiment="primary", alpha=0.95,
    ))
    sensitivity_as_primary = write_unit(tmp_path / "sensitive.json", valid_payload(
        experiment="sens_alpha", alpha=0.95,
    ))
    assert validate(primary).valid
    assert not validate(
        sensitivity_as_primary,
        ("primary", "early_diabetes_uci_529", 0, 0, 0.95),
    ).valid


def provenance_fixture(tmp_path, dataset="early_diabetes_uci_529"):
    import hashlib
    raw = tmp_path / "data" / "raw" / "fixture.csv"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"synthetic,dataset,fixture\n1,2,3\n")
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()
    mapping = {
        dataset: {
            "canonical_source_path": "data/raw/fixture.csv",
            "file_size": raw.stat().st_size,
            "sha256": digest,
        },
    }
    payload = valid_payload(dataset=dataset)
    payload["dataset_provenance"] = {
        "dataset_id": dataset,
        "canonical_source_path": "data/raw/fixture.csv",
        "file_size": raw.stat().st_size,
        "sha256": digest,
    }
    return raw, mapping, payload


def test_correct_temporary_dataset_fingerprint_is_accepted(tmp_path):
    raw, mapping, payload = provenance_fixture(tmp_path)
    path = write_unit(tmp_path / "unit.json", payload)
    result = validate(path, repository_root=tmp_path, approved_datasets=mapping)
    assert result.valid, result.reasons


def test_modified_temporary_dataset_is_rejected(tmp_path):
    raw, mapping, payload = provenance_fixture(tmp_path)
    raw.write_bytes(raw.read_bytes() + b"modified")
    path = write_unit(tmp_path / "unit.json", payload)
    result = validate(path, repository_root=tmp_path, approved_datasets=mapping)
    assert not result.valid
    assert any("SHA-256" in reason or "size" in reason for reason in result.reasons)


def test_missing_dataset_fingerprint_is_rejected(tmp_path):
    payload = valid_payload()
    payload.pop("dataset_provenance")
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Dataset fingerprint provenance" in reason for reason in result.reasons)


def test_correct_configuration_fingerprint_is_accepted(tmp_path):
    result = validate(write_unit(tmp_path / "unit.json", valid_payload()))
    assert result.valid, result.reasons


def test_modified_configuration_fingerprint_is_rejected(tmp_path):
    payload = valid_payload()
    payload["config_fingerprint"] = "0" * 64
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Configuration fingerprint" in reason for reason in result.reasons)


def test_missing_configuration_fingerprint_is_rejected(tmp_path):
    payload = valid_payload()
    payload.pop("config_fingerprint")
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Configuration fingerprint" in reason for reason in result.reasons)


def test_missing_seed_provenance_is_rejected(tmp_path):
    payload = valid_payload()
    payload.pop("seed_provenance")
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Seed provenance" in reason for reason in result.reasons)


def test_false_budget_exhaustion_is_rejected(tmp_path):
    payload = valid_payload()
    payload["optimizer_runs"][0]["budget_exhausted"] = False
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("budget_exhausted" in reason for reason in result.reasons)


def test_inconsistent_candidate_accounting_is_rejected(tmp_path):
    payload = valid_payload()
    payload["optimizer_runs"][0]["n_cache_hits"] = 51
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Candidate accounting" in reason for reason in result.reasons)


def test_inconsistent_derived_seed_is_rejected(tmp_path):
    payload = valid_payload()
    payload["seed_provenance"]["derived_seeds"]["inner_seed"] += 1
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Inconsistent derived seed" in reason for reason in result.reasons)


def test_missing_split_provenance_is_rejected(tmp_path):
    payload = valid_payload()
    payload.pop("split_manifests")
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Split provenance" in reason for reason in result.reasons)


def test_incomplete_inner_fold_split_accounting_is_rejected(tmp_path):
    payload = valid_payload()
    payload["split_manifests"] = [
        row for row in payload["split_manifests"]
        if not (row.get("partition_role") == "inner" and row.get("inner_fold") == 2)
    ]
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("Inner split provenance" in reason for reason in result.reasons)


def test_modified_split_fingerprint_is_rejected(tmp_path):
    payload = valid_payload()
    payload["split_manifests"][0]["validation_partition_hash"] = "0" * 64
    result = validate(write_unit(tmp_path / "unit.json", payload))
    assert not result.valid
    assert any("split fingerprint" in reason.lower() for reason in result.reasons)
