import hashlib
import importlib.util
import json
import copy
import os
import queue
import subprocess
import sys
import time
import pathlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import psutil

from src.validation.provenance import (
    APPROVED_CONFIGURATION,
    APPROVED_DATASETS,
    configuration_fingerprint,
    derive_seed,
    partition_fingerprint,
)


def test_durable_diagnostics_use_atomic_snapshot(tmp_path):
    from src.evaluation.nested_cv import _DurableDiagnostics
    path = tmp_path / "runtime_diagnostics.json"
    sink = _DurableDiagnostics(path)
    sink.update({"candidate_requests_delta": 1})
    sink.update({"unique_evaluations_delta": 1})
    sink.update({"actual_rf_fits_delta": 3})
    sink.update({"cumulative_rf_fit_time_delta_s": 1.25})
    sink.complete_stage("inner_fold=0:mi_eligibility")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    assert snapshot["candidate_requests"] == 1
    assert snapshot["unique_evaluations"] == 1
    assert snapshot["actual_rf_fits"] == 3
    assert snapshot["cumulative_rf_fit_time_s"] == 1.25
    assert snapshot["last_completed_stage"] == "inner_fold=0:mi_eligibility"


def load_runner():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "production_pilot_run_experiments",
        root / "experiments" / "run_experiments.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sleeping_protocol_worker(*args):
    time.sleep(30)


def test_json_serializer_handles_paths_and_numpy_types():
    runner = load_runner()
    paths = [Path("isolated-pilot"), pathlib.PureWindowsPath(r"C:\pilots\output")]
    if hasattr(pathlib, "WindowsPath"):
        try:
            paths.append(pathlib.WindowsPath(r"C:\pilots\output"))
        except NotImplementedError:
            pass

    value = {
        "paths": paths,
        "integer": np.int64(7),
        "floating": np.float64(1.25),
        "boolean": np.bool_(True),
        "array": np.array([1, 2, 3]),
    }
    encoded = json.dumps(value, default=runner._np)
    decoded = json.loads(encoded)

    assert decoded["paths"] == [
        str(paths[0]),
        r"C:\pilots\output",
        *([r"C:\pilots\output"] if len(paths) == 3 else []),
    ]
    assert decoded["integer"] == 7
    assert decoded["floating"] == 1.25
    assert decoded["boolean"] is True
    assert decoded["array"] == [1, 2, 3]


def _file_snapshot(root: Path):
    paths = [
        root / "experiments" / "experiment_manifest.csv",
        root / "experiments" / "expected_unit_manifest.csv",
        root / "experiments" / "expected_unit_manifest.csv",
    ]
    snapshot = {}
    for path in paths:
        if path.exists():
            snapshot[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
        else:
            snapshot[path.relative_to(root).as_posix()] = None
    return snapshot


def _production_result_snapshot(root: Path):
    base = root / "experiments" / "results_raw"
    if not base.exists():
        return {}
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in base.rglob("*.json")
    }


def test_isolated_pilot_executes_exactly_one_unit(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    manifest_before = _file_snapshot(root)
    results_before = _production_result_snapshot(root)
    output = tmp_path / "isolated-pilot"

    monkeypatch.setattr(runner, "_rss_mb", lambda: 128.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 128.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [
            (0, 0, [0], [1]),
            (0, 1, [0], [1]),
        ],
    )

    calls = []

    def fake_protocol(ds, X, y, ft, repeat, fold, tr, te, cfg, log=None):
        calls.append((ds, repeat, fold, cfg["alpha_primary"]))
        log("[PILOT] test stage")
        return {
            "complete": True,
            "dataset": ds,
            "repeat": repeat,
            "fold": fold,
            "metrics": [],
            "runtime_instrumentation": {
                "seed_information": {
                    "inner_seed": derive_seed(
                        2026, ds, repeat, fold, "protocol_inner",
                    ),
                    "mi_seed": derive_seed(
                        2026, ds, repeat, fold, "protocol_mi",
                    ),
                },
            },
        }

    monkeypatch.setattr(runner, "run_outer_fold_protocol", fake_protocol)
    def run_direct(ds, X, y, ft, repeat, fold, tr, te, cfg,
                   max_minutes, progress=None):
        result = fake_protocol(ds, X, y, ft, repeat, fold, tr, te, cfg,
                               log=progress)
        return result, 0.01

    monkeypatch.setattr(runner, "_run_protocol_with_timeout", run_direct)
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "alphas": [0.95],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }
    monkeypatch.setattr(
        runner,
        "_validate_isolated_pilot_result",
        lambda *args: SimpleNamespace(
            valid=True,
            reasons=[],
            as_dict=lambda: {"valid": True, "reasons": []},
        ),
    )

    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output)

    assert result["status"] == "ok"
    assert calls == [("early_diabetes_uci_529", 0, 0, 0.95)]
    target = output / "results_raw" / "primary" / "early_diabetes_uci_529" / "r0_f0.json"
    assert target.exists()
    unit = json.loads(target.read_text())
    assert unit["complete"] is True
    assert unit["dataset_provenance"]["dataset_id"] == "early_diabetes_uci_529"
    assert unit["config_fingerprint"] == configuration_fingerprint()
    assert unit["seed_provenance"]["scheme"] == "crc32_pipe_join_v1"

    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["status"] == "COMPLETE"
    assert report["complete"] is True
    assert report["runtime_s"] >= 0
    assert report["fold_runtime_s"] >= 0
    assert report["peak_rss_mb"] >= 128.0
    assert (output / "rss_samples.jsonl").exists()
    assert (output / "progress.jsonl").exists()
    assert (output / "pilot_config.json").exists()
    assert not (root / "experiments" / "experiment_manifest.csv").exists() or \
        _file_snapshot(root)["experiments/experiment_manifest.csv"] == \
        manifest_before["experiments/experiment_manifest.csv"]
    assert _file_snapshot(root)["experiments/expected_unit_manifest.csv"] == \
        manifest_before["experiments/expected_unit_manifest.csv"]
    assert _production_result_snapshot(root) == results_before


def test_failed_and_interrupted_pilots_cannot_be_complete(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }

    monkeypatch.setattr(runner, "_rss_mb", lambda: 96.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 96.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )

    def fail(*args, **kwargs):
        raise RuntimeError("mock failure")

    monkeypatch.setattr(runner, "run_outer_fold_protocol", fail)
    monkeypatch.setattr(
        runner,
        "_run_protocol_with_timeout",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("mock failure")),
    )
    failed_output = tmp_path / "failed"
    failed = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, failed_output)
    assert failed["status"] == "failed"
    failed_unit = json.loads(
        (failed_output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text())
    assert failed_unit["complete"] is False
    failed_report = json.loads(
        (failed_output / "PILOT_REPORT.json").read_text())
    assert failed_report["complete"] is False
    assert failed_report["status"] == "FAILED"

    interrupted_output = tmp_path / "interrupted"

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(runner, "run_outer_fold_protocol", interrupt)
    monkeypatch.setattr(
        runner,
        "_run_protocol_with_timeout",
        lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    interrupted = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, interrupted_output)
    assert interrupted["status"] == "interrupted"
    interrupted_unit = json.loads(
        (interrupted_output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text())
    assert interrupted_unit["complete"] is False
    interrupted_report = json.loads(
        (interrupted_output / "PILOT_REPORT.json").read_text())
    assert interrupted_report["complete"] is False
    assert interrupted_report["status"] == "INTERRUPTED"


def _strict_valid_isolated_payload():
    exp, ds, repeat, fold, alpha = (
        "primary", "early_diabetes_uci_529", 0, 0, 0.95,
    )
    train = list(range(423))
    test = list(range(423, 529))
    split_manifests = [{
        "dataset": ds,
        "repeat": repeat,
        "outer_fold": fold,
        "inner_fold": None,
        "fitness_fold": None,
        "partition_role": "outer_test",
        "train_row_identifiers": train,
        "validation_row_identifiers": test,
        "train_partition_hash": partition_fingerprint(train),
        "validation_partition_hash": partition_fingerprint(test),
    }]
    for inner_fold in range(3):
        inner_train = [i for i in train if i % 3 != inner_fold]
        inner_validation = [i for i in train if i % 3 == inner_fold]
        split_manifests.append({
            "dataset": ds,
            "repeat": repeat,
            "outer_fold": fold,
            "inner_fold": inner_fold,
            "fitness_fold": None,
            "partition_role": "inner",
            "train_row_identifiers": inner_train,
            "validation_row_identifiers": inner_validation,
            "train_partition_hash": partition_fingerprint(inner_train),
            "validation_partition_hash": partition_fingerprint(inner_validation),
        })
    for inner_fold in range(3):
        for fitness_fold in range(3):
            fitness_train = [
                i for i in train
                if i % 3 != (inner_fold + fitness_fold) % 3
            ]
            fitness_validation = [
                i for i in train
                if i % 3 == (inner_fold + fitness_fold) % 3
            ]
            split_manifests.append({
                "dataset": ds,
                "repeat": repeat,
                "outer_fold": fold,
                "inner_fold": inner_fold,
                "fitness_fold": fitness_fold,
                "partition_role": "fitness",
                "train_row_identifiers": fitness_train,
                "validation_row_identifiers": fitness_validation,
                "train_partition_hash": partition_fingerprint(fitness_train),
                "validation_partition_hash": partition_fingerprint(fitness_validation),
            })
    for fitness_fold in range(3):
        fitness_train = [i for i in train if i % 3 != fitness_fold]
        fitness_validation = [i for i in train if i % 3 == fitness_fold]
        split_manifests.append({
            "dataset": ds,
            "repeat": repeat,
            "outer_fold": fold,
            "inner_fold": None,
            "fitness_fold": fitness_fold,
            "partition_role": "outer_fitness",
            "train_row_identifiers": fitness_train,
            "validation_row_identifiers": fitness_validation,
            "train_partition_hash": partition_fingerprint(fitness_train),
            "validation_partition_hash": partition_fingerprint(fitness_validation),
        })

    derived = {
        "inner_seed": derive_seed(2026, ds, repeat, fold, "protocol_inner"),
        "mi_seed": derive_seed(2026, ds, repeat, fold, "protocol_mi"),
        "outer_fitness_seed": derive_seed(2026, ds, repeat, fold, "outer_fitness"),
        "outer_fitness_clf_seed": derive_seed(
            2026, ds, repeat, fold, "outer_fitness_clf",
        ),
    }
    for method in APPROVED_CONFIGURATION["methods"]:
        derived[f"final:{method}"] = derive_seed(
            2026, ds, repeat, fold, "final_protocol", method,
        )

    metric_names = [
        "mcc", "f1", "sensitivity", "specificity",
        "precision", "roc_auc", "average_precision",
    ]
    metrics = []
    for method in APPROVED_CONFIGURATION["methods"]:
        row = {"method": method}
        row.update({name: 0.5 for name in metric_names})
        metrics.append(row)

    optimizer_runs = []
    for method in ("BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"):
        opt = method.removeprefix("MI+").lower()
        hybrid = method.startswith("MI+")
        for run in range(3):
            optimizer_runs.append({
                "method": method,
                "run": run,
                "n_requests": 300,
                "n_unique": 250,
                "n_cache_hits": 50,
                "budget_exhausted": True,
                "seed": derive_seed(2026, ds, repeat, fold, opt, hybrid, run),
            })

    dataset_spec = APPROVED_DATASETS[ds]
    return {
        "status": "complete",
        "complete": True,
        "experiment": exp,
        "dataset": ds,
        "repeat": repeat,
        "fold": fold,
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
        "config_fingerprint": configuration_fingerprint(),
        "dataset_provenance": {
            "dataset_id": ds,
            "canonical_source_path": dataset_spec["canonical_source_path"],
            "file_size": dataset_spec["file_size"],
            "sha256": dataset_spec["sha256"],
        },
        "seed_provenance": {
            "scheme": "crc32_pipe_join_v1",
            "base_seed": 2026,
            "outer_seed": 2026,
            "inputs": {
                "experiment": exp,
                "dataset": ds,
                "repeat": repeat,
                "fold": fold,
                "alpha": alpha,
            },
            "derived_seeds": derived,
        },
        "train_index": train,
        "test_index": test,
        "split_manifests": split_manifests,
        "metrics": metrics,
        "predictions": [
            {"method": method, "test_index": test, "prediction": [1] * len(test)}
            for method in APPROVED_CONFIGURATION["methods"]
        ],
        "selections": [
            {"method": method, "selected_features": ["synthetic_feature"]}
            for method in APPROVED_CONFIGURATION["methods"]
        ],
        "optimizer_runs": optimizer_runs,
        "outer_test_access": {
            "authorized": True,
            "materialized": True,
            "materialization_count": 1,
        },
    }


def _validate_payload(tmp_path, payload):
    from src.validation.strict_unit_validator import validate_strict_unit

    path = tmp_path / "isolated" / "r0_f0.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return validate_strict_unit(
        path,
        ("primary", "early_diabetes_uci_529", 0, 0, 0.95),
        manifest_path=Path(__file__).resolve().parents[1]
        / "experiments" / "expected_unit_manifest.csv",
        repository_root=Path(__file__).resolve().parents[1],
    )


def test_valid_isolated_strict_result(tmp_path):
    validation = _validate_payload(tmp_path, _strict_valid_isolated_payload())
    assert validation.valid


def test_synthetic_isolated_runner_complete_strict_lifecycle(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "alphas": [0.95],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
        "exact_fit_cache": False,
        "n_jobs": 1,
        "per_run_eval_model": "random_forest",
        "shap_models": ["random_forest"],
        "final_models": ["random_forest"],
    }

    monkeypatch.setattr(runner, "_rss_mb", lambda: 128.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 128.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    real_read_csv = runner.pd.read_csv
    def synthetic_read_csv(path, *args, **kwargs):
        if str(path).endswith("expected_unit_manifest.csv"):
            return real_read_csv(path, *args, **kwargs)
        return SimpleNamespace(columns=["class", "synthetic_feature"])
    monkeypatch.setattr(runner.pd, "read_csv", synthetic_read_csv)

    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )

    fixture = _strict_valid_isolated_payload()
    fixture["pipeline"] = "protocol"
    fixture["runtime_instrumentation"] = {
        "worker": {"pid": os.getpid(), "executable": sys.executable,
                   "executable_hash": "synthetic-fixture"},
        "seed_information": {
            "inner_seed": derive_seed(
                2026, "early_diabetes_uci_529", 0, 0, "protocol_inner",
            ),
            "mi_seed": derive_seed(
                2026, "early_diabetes_uci_529", 0, 0, "protocol_mi",
            ),
        },
    }
    fixture["outer_test_access"] = {
        "authorized": True,
        "materialized": True,
        "materialization_count": 1,
        "fixture": "synthetic_phase7k",
    }
    for field in ("dataset_provenance", "config_fingerprint",
                  "seed_provenance", "strict_validation", "status", "error"):
        fixture.pop(field, None)

    def synthetic_protocol(*args, **kwargs):
        progress = kwargs.get("progress")
        if progress is not None:
            progress("[PILOT] synthetic fixture only")
        return copy.deepcopy(fixture), 0.01

    monkeypatch.setattr(runner, "_run_protocol_with_timeout", synthetic_protocol)

    output = tmp_path / "phase7k-synthetic"
    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output,
    )

    assert result["status"] == "ok"
    target = (
        output / "results_raw" / "primary" /
        "early_diabetes_uci_529" / "r0_f0.json"
    )
    assert target.exists()
    unit = json.loads(target.read_text())
    assert unit["complete"] is True
    assert unit.get("status") != "failed"
    assert unit["dataset_provenance"]["dataset_id"] == "early_diabetes_uci_529"
    assert unit["config_fingerprint"] == configuration_fingerprint()
    assert unit["seed_provenance"]["scheme"] == "crc32_pipe_join_v1"
    assert len(unit["metrics"]) == 8
    assert len(unit["predictions"]) == 8
    assert len(unit["selections"]) == 8
    assert unit["outer_test_access"]["fixture"] == "synthetic_phase7k"

    validation = runner._validate_isolated_pilot_result(
        target,
        "early_diabetes_uci_529",
        0,
        0,
        0.95,
    )
    assert validation.valid
    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["status"] == "COMPLETE"
    assert report["complete"] is True


def test_synthetic_missing_seed_evidence_fails_closed(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "optimizer_runs": 3,
        "budget": 300,
        "pop": 20,
    }
    monkeypatch.setattr(runner, "_rss_mb", lambda: 96.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 96.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    real_read_csv = runner.pd.read_csv
    def synthetic_read_csv(path, *args, **kwargs):
        if str(path).endswith("expected_unit_manifest.csv"):
            return real_read_csv(path, *args, **kwargs)
        return SimpleNamespace(columns=["class", "synthetic_feature"])
    monkeypatch.setattr(runner.pd, "read_csv", synthetic_read_csv)

    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )
    monkeypatch.setattr(
        runner,
        "_run_protocol_with_timeout",
        lambda *args, **kwargs: (
            {
                "complete": True,
                "dataset": "early_diabetes_uci_529",
                "repeat": 0,
                "fold": 0,
                "runtime_instrumentation": {"seed_information": {}},
            },
            0.01,
        ),
    )

    output = tmp_path / "phase7k-missing-seed"
    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output,
    )
    assert result["status"] == "failed"
    unit = json.loads(
        (output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text()
    )
    assert unit["complete"] is False
    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["complete"] is False
    assert (output / "progress.jsonl").exists()
    assert (output / "rss_samples.jsonl").exists()
    assert (output / "pilot_config.json").exists()


def test_atomic_write_failure_preserves_existing_artifact(tmp_path, monkeypatch):
    from src.execution.crash_safe import atomic_commit_result
    import src.execution.crash_safe as crash_safe

    destination = tmp_path / "existing.json"
    existing = {"complete": True, "fixture": "existing-valid"}
    destination.write_text(json.dumps(existing), encoding="utf-8")
    before = destination.read_bytes()

    try:
        atomic_commit_result(
            destination,
            {"complete": True, "fixture": "replacement"},
            default=None,
        )
    except FileExistsError:
        pass
    else:
        raise AssertionError("Existing destination should not be replaced")

    assert destination.read_bytes() == before
    assert not list(tmp_path.glob(".*.tmp"))

    controlled_destination = tmp_path / "controlled-failure.json"

    def controlled_move(*args, **kwargs):
        raise OSError("synthetic controlled write failure")

    monkeypatch.setattr(crash_safe, "atomic_move_noreplace", controlled_move)
    try:
        atomic_commit_result(
            controlled_destination,
            {"complete": True, "fixture": "synthetic-failed-write"},
        )
    except OSError as exc:
        assert "controlled write failure" in str(exc)
    else:
        raise AssertionError("Controlled write failure was not raised")

    assert not controlled_destination.exists()
    assert not list(tmp_path.glob(".controlled-failure.json.*.tmp"))


def test_isolated_pilot_provenance_is_authoritative_and_complete():
    runner = load_runner()
    payload = _strict_valid_isolated_payload()
    payload.pop("dataset_provenance")
    payload.pop("config_fingerprint")
    payload.pop("seed_provenance")
    payload["runtime_instrumentation"] = {
        "seed_information": {
            "inner_seed": derive_seed(
                2026, "early_diabetes_uci_529", 0, 0, "protocol_inner",
            ),
            "mi_seed": derive_seed(
                2026, "early_diabetes_uci_529", 0, 0, "protocol_mi",
            ),
        },
    }

    scientific_keys = (
        "metrics", "predictions", "selections", "optimizer_runs",
        "split_manifests", "outer_test_access",
    )
    before = copy.deepcopy({
        key: payload[key]
        for key in scientific_keys
        if key in payload
    })

    runner.add_isolated_pilot_provenance(
        payload,
        "early_diabetes_uci_529",
        0,
        0,
        0.95,
    )

    assert payload["dataset_provenance"] == {
        "dataset_id": "early_diabetes_uci_529",
        "canonical_source_path":
            APPROVED_DATASETS["early_diabetes_uci_529"]["canonical_source_path"],
        "file_size": APPROVED_DATASETS["early_diabetes_uci_529"]["file_size"],
        "sha256": APPROVED_DATASETS["early_diabetes_uci_529"]["sha256"],
    }
    assert payload["config_fingerprint"] == configuration_fingerprint()
    seed = payload["seed_provenance"]
    assert seed["scheme"] == "crc32_pipe_join_v1"
    assert seed["base_seed"] == 2026
    assert seed["outer_seed"] == 2026
    assert seed["inputs"] == {
        "experiment": "primary",
        "dataset": "early_diabetes_uci_529",
        "repeat": 0,
        "fold": 0,
        "alpha": 0.95,
    }
    assert seed["derived_seeds"]["inner_seed"] == derive_seed(
        2026, "early_diabetes_uci_529", 0, 0, "protocol_inner",
    )
    assert seed["derived_seeds"]["mi_seed"] == derive_seed(
        2026, "early_diabetes_uci_529", 0, 0, "protocol_mi",
    )
    after = {
        key: payload[key]
        for key in scientific_keys
        if key in payload
    }
    assert after == before


def test_each_missing_provenance_field_is_strictly_invalid(tmp_path):
    for field in ("dataset_provenance", "config_fingerprint", "seed_provenance"):
        payload = _strict_valid_isolated_payload()
        del payload[field]
        validation = _validate_payload(tmp_path / field, payload)
        assert not validation.valid


def test_missing_required_fields_is_strictly_invalid(tmp_path):
    payload = _strict_valid_isolated_payload()
    del payload["seed_provenance"]
    validation = _validate_payload(tmp_path, payload)
    assert not validation.valid
    assert any("Seed provenance is missing" in reason for reason in validation.reasons)


def test_incorrect_unit_identity_is_strictly_invalid(tmp_path):
    payload = _strict_valid_isolated_payload()
    payload["fold"] = 1
    validation = _validate_payload(tmp_path, payload)
    assert not validation.valid
    assert any("fold identity" in reason for reason in validation.reasons)


def test_missing_methods_is_strictly_invalid(tmp_path):
    payload = _strict_valid_isolated_payload()
    payload["metrics"] = [
        row for row in payload["metrics"] if row["method"] != "ALL"
    ]
    validation = _validate_payload(tmp_path, payload)
    assert not validation.valid
    assert any("Missing expected methods: ALL" in reason for reason in validation.reasons)


def test_missing_optimizer_accounting_is_strictly_invalid(tmp_path):
    payload = _strict_valid_isolated_payload()
    payload["optimizer_runs"] = [
        row for row in payload["optimizer_runs"] if row["method"] != "BPSO"
    ]
    validation = _validate_payload(tmp_path, payload)
    assert not validation.valid
    assert any("BPSO" in reason and "expected 3" in reason
               for reason in validation.reasons)


def test_invalid_completion_state_is_strictly_invalid(tmp_path):
    payload = _strict_valid_isolated_payload()
    payload["complete"] = False
    validation = _validate_payload(tmp_path, payload)
    assert not validation.valid
    assert "complete=true is required" in validation.reasons


def test_validation_failure_preserves_pilot_artifacts(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "alphas": [0.95],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }
    monkeypatch.setattr(runner, "_rss_mb", lambda: 96.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 96.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True
    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )
    monkeypatch.setattr(
        runner,
        "_run_protocol_with_timeout",
        lambda *args, **kwargs: (
            {"complete": True, "dataset": "early_diabetes_uci_529",
             "repeat": 0, "fold": 0, "metrics": [],
             "runtime_instrumentation": {
                 "seed_information": {
                     "inner_seed": derive_seed(
                         2026, "early_diabetes_uci_529", 0, 0,
                         "protocol_inner",
                     ),
                     "mi_seed": derive_seed(
                         2026, "early_diabetes_uci_529", 0, 0,
                         "protocol_mi",
                     ),
                 },
             }},
            0.01,
        ),
    )
    monkeypatch.setattr(
        runner,
        "_validate_isolated_pilot_result",
        lambda *args: SimpleNamespace(
            valid=False,
            reasons=["Missing required metric: mcc"],
            as_dict=lambda: {
                "valid": False,
                "reasons": ["Missing required metric: mcc"],
            },
        ),
    )

    output = tmp_path / "validation-failed"
    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output,
    )
    assert result["status"] == "validation_failed"
    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["status"] == "VALIDATION_FAILED"
    assert report["complete"] is False
    assert (output / "pilot_config.json").exists()
    assert (output / "progress.jsonl").exists()
    assert (output / "rss_samples.jsonl").exists()
    unit = json.loads(
        (output / "results_raw" / "primary" / "early_diabetes_uci_529"
         / "r0_f0.json").read_text()
    )
    assert unit["complete"] is False
    assert unit["status"] == "failed"


def test_pilot_output_cannot_target_production_locations(tmp_path):
    runner = load_runner()
    forbidden = [
        runner.ROOT,
        runner.ROOT / "experiments" / "results_raw",
        runner.ROOT / "experiments" / "logs",
        runner.ROOT / "experiments" / "configs",
    ]
    for output in forbidden:
        try:
            runner.validate_pilot_output(output)
        except ValueError:
            continue
        raise AssertionError(f"Production location accepted: {output}")


def test_timeout_status_and_no_false_completion(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }
    manifest_before = _file_snapshot(root)
    results_before = _production_result_snapshot(root)

    monkeypatch.setattr(runner, "_rss_mb", lambda: 64.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 64.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )

    def timeout(*args, **kwargs):
        raise runner._PilotTimeout(0.125, 0.0020833333333333333)

    monkeypatch.setattr(runner, "_run_protocol_with_timeout", timeout)
    output = tmp_path / "timeout-pilot"
    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output,
        max_minutes=0.0020833333333333333)

    assert result["status"] == "timeout"
    unit = json.loads(
        (output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text())
    assert unit["complete"] is False
    assert unit["status"] == "timeout"
    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["status"] == "TIMEOUT"
    assert report["complete"] is False
    assert report["elapsed_s"] >= 0
    assert report["runtime_s"] >= 0
    assert report["dataset_hash"]
    assert report["production_config_hash"]
    assert report["executable_hash"]
    assert report["seed_information"]["global_seed"] == P["global_seed"]
    assert (output / "PILOT_REPORT.json").exists()
    assert (output / "pilot_config.json").exists()
    assert (output / "progress.jsonl").exists()
    assert (output / "rss_samples.jsonl").exists()
    assert _file_snapshot(root) == manifest_before
    assert _production_result_snapshot(root) == results_before


def test_invalid_pilot_timeout_values():
    runner = load_runner()
    for value in (0, -1, float("inf"), float("nan"), "invalid"):
        try:
            runner.validate_max_minutes(value)
        except ValueError:
            continue
        raise AssertionError(f"Invalid timeout accepted: {value}")
    assert runner.validate_max_minutes("1.5") == 1.5


def test_runtime_timeline_uses_monotonic_intervals():
    from src.evaluation.nested_cv import _RuntimeTimeline

    timeline = _RuntimeTimeline()
    timeline.start("instrumentation_accuracy_test", outer_fold=0)
    time.sleep(0.002)
    record = timeline.end("instrumentation_accuracy_test", status="complete")

    assert record["elapsed_s"] >= 0.001
    assert record["end_monotonic_ns"] >= record["start_monotonic_ns"]
    snapshot = timeline.snapshot()
    assert snapshot["instrumentation_accuracy_test"][0]["attributes"]["status"] == "complete"


def test_process_timeout_terminates_active_protocol(monkeypatch):
    runner = load_runner()

    class FakeQueue:
        def put(self, value):
            pass

        def get(self, timeout=None):
            raise queue.Empty

    class FakeProcess:
        pid = 43210
        exitcode = None

        def __init__(self, *args, **kwargs):
            self.alive = True

        def start(self):
            pass

        def is_alive(self):
            return self.alive

        def join(self, timeout=None):
            pass

        def kill(self):
            self.alive = False

    class FakeContext:
        Queue = staticmethod(FakeQueue)
        Process = staticmethod(FakeProcess)

    monkeypatch.setattr(
        runner.multiprocessing,
        "get_context",
        lambda method: FakeContext(),
    )
    terminated = []
    monkeypatch.setattr(
        runner,
        "_terminate_process_tree",
        lambda pid: terminated.append(pid),
    )

    try:
        runner._run_protocol_with_timeout(
            "early_diabetes_uci_529",
            object(),
            object(),
            {},
            0,
            0,
            [0],
            [1],
            {"global_seed": 2026},
            0.0001,
        )
    except runner._PilotTimeout as exc:
        assert exc.elapsed_s >= 0
    else:
        raise AssertionError("Expected pilot timeout")
    assert terminated == [43210]


def test_atomic_progress_jsonl_is_append_preserved(tmp_path):
    runner = load_runner()
    path = tmp_path / "progress.jsonl"
    runner._append_jsonl_atomic(path, {"sequence": 1, "message": "started"})
    runner._append_jsonl_atomic(path, {"sequence": 2, "message": "running"})
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["sequence"] == 1
    assert json.loads(lines[1])["sequence"] == 2
    assert not list(tmp_path.glob("*.tmp"))


def test_timeout_preserves_durable_diagnostics_and_resource_path(tmp_path):
    runner = load_runner()
    diagnostics_path = tmp_path / "runtime_diagnostics.json"
    resource_path = tmp_path / "resources.jsonl"
    diagnostics_path.write_text(
        json.dumps({
            "candidate_requests": 300,
            "unique_evaluations": 250,
            "cache_hits": 50,
            "actual_rf_fits": 200,
            "last_completed_stage": "inner_fold=2:optimizer=bpso",
        }),
        encoding="utf-8",
    )
    cfg = {
        "global_seed": 2026,
        "runtime_context": {
            "diagnostics_path": str(diagnostics_path),
            "resource_path": str(resource_path),
        },
    }
    try:
        runner._run_protocol_with_timeout(
            "early_diabetes_uci_529",
            object(),
            object(),
            {},
            0,
            2,
            [0],
            [1],
            cfg,
            0.002,
            worker_target=_sleeping_protocol_worker,
        )
    except runner._PilotTimeout as exc:
        assert exc.durable_diagnostics["candidate_requests"] == 300
        assert exc.durable_diagnostics["last_completed_stage"] == \
            "inner_fold=2:optimizer=bpso"
    else:
        raise AssertionError("Expected pilot timeout")


def test_real_sleeping_worker_is_terminated_within_short_timeout():
    runner = load_runner()
    wall_started = time.perf_counter()
    try:
        runner._run_protocol_with_timeout(
            "early_diabetes_uci_529",
            object(),
            object(),
            {},
            0,
            0,
            [0],
            [1],
            {"global_seed": 2026},
            0.002,
            worker_target=_sleeping_protocol_worker,
        )
    except runner._PilotTimeout as exc:
        worker_elapsed = exc.elapsed_s
    else:
        raise AssertionError("Expected a sleeping worker to exceed the timeout")

    wall_elapsed = time.perf_counter() - wall_started
    assert 0.08 <= worker_elapsed <= 1.5
    assert wall_elapsed <= 5.0


def _spawn_parent_with_child(tmp_path):
    child_pid_path = tmp_path / "child.pid"
    parent_code = (
        "import pathlib, subprocess, sys, time\n"
        f"child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        f"pathlib.Path({str(child_pid_path)!r}).write_text(str(child.pid))\n"
        "time.sleep(30)\n"
    )
    return (
        subprocess.Popen([sys.executable, "-c", parent_code]),
        child_pid_path,
    )


def _wait_for_process_exit(pid, timeout_s=3.0):
    end = time.perf_counter() + timeout_s
    while time.perf_counter() < end:
        if not psutil.pid_exists(pid):
            return True
        try:
            process = psutil.Process(pid)
            if process.status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.05)
    return False


def test_real_process_tree_termination_with_psutil(tmp_path):
    runner = load_runner()
    parent, child_pid_path = _spawn_parent_with_child(tmp_path)
    end = time.perf_counter() + 3.0
    while not child_pid_path.exists() and time.perf_counter() < end:
        time.sleep(0.05)
    assert child_pid_path.exists()
    child_pid = int(child_pid_path.read_text())

    runner._terminate_process_tree(parent.pid)
    parent.wait(timeout=3.0)

    assert _wait_for_process_exit(parent.pid)
    assert _wait_for_process_exit(child_pid)


def test_real_process_tree_access_denied_falls_back(monkeypatch, tmp_path):
    if os.name != "nt":
        import pytest
        pytest.skip("Windows access-denied fallback is Windows-specific")

    runner = load_runner()
    parent, child_pid_path = _spawn_parent_with_child(tmp_path)
    end = time.perf_counter() + 3.0
    while not child_pid_path.exists() and time.perf_counter() < end:
        time.sleep(0.05)
    assert child_pid_path.exists()
    child_pid = int(child_pid_path.read_text())

    real_process = psutil.Process
    def access_denied(*args, **kwargs):
        raise psutil.AccessDenied(pid=parent.pid)
    monkeypatch.setattr(psutil, "Process", access_denied)

    runner._terminate_process_tree(parent.pid)
    monkeypatch.setattr(psutil, "Process", real_process)
    parent.wait(timeout=3.0)
    assert _wait_for_process_exit(parent.pid)
    assert _wait_for_process_exit(child_pid)


def test_real_process_tree_termination_with_windows_fallback(monkeypatch, tmp_path):
    if os.name != "nt":
        import pytest
        pytest.skip("Windows process-tree fallback is Windows-specific")

    import builtins
    real_import = builtins.__import__

    def import_without_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError("psutil intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_psutil)
    runner = load_runner()
    parent, child_pid_path = _spawn_parent_with_child(tmp_path)
    end = time.perf_counter() + 3.0
    while not child_pid_path.exists() and time.perf_counter() < end:
        time.sleep(0.05)
    assert child_pid_path.exists()
    child_pid = int(child_pid_path.read_text())

    runner._terminate_process_tree(parent.pid)
    parent.wait(timeout=3.0)

    assert _wait_for_process_exit(parent.pid)
    assert _wait_for_process_exit(child_pid)
