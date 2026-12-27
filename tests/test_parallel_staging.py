import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def valid_payload():
    sys.path.insert(0, str(ROOT))
    from tests.test_phase6a_strict_resume import valid_payload as helper
    return helper()


def test_assignment_rejects_duplicates_and_unknown_units(tmp_path):
    from src.execution.parallel_staging import load_assignment

    canonical = ROOT / "experiments" / "expected_unit_manifest.csv"
    frame = pd.read_csv(canonical).head(2)
    duplicate = tmp_path / "duplicate.csv"
    pd.concat([frame, frame.iloc[[0]]], ignore_index=True).to_csv(duplicate, index=False)
    with pytest.raises(ValueError, match="duplicate"):
        load_assignment(canonical, duplicate)

    unknown = frame.copy()
    unknown.loc[0, "fold"] = 99
    unknown_path = tmp_path / "unknown.csv"
    unknown.to_csv(unknown_path, index=False)
    with pytest.raises(ValueError, match="absent"):
        load_assignment(canonical, unknown_path)


def test_three_worker_assignments_are_unique_and_cover_no_duplicate_unit(tmp_path):
    from src.execution.parallel_staging import load_assignment

    canonical = ROOT / "experiments" / "expected_unit_manifest.csv"
    frame = pd.read_csv(canonical)
    assignments = []
    for worker in range(3):
        subset = frame.iloc[worker::3].copy()
        path = tmp_path / f"worker_{worker + 1}.csv"
        subset.to_csv(path, index=False)
        assignments.append(load_assignment(canonical, path))
    keys = pd.concat(assignments)[["experiment", "dataset", "repeat", "fold", "alpha"]]
    assert len(keys) == 40
    assert not keys.duplicated().any()


def test_output_directory_isolation_and_assignment_hash(tmp_path):
    from src.execution.parallel_staging import sha256_file, staging_layout

    first = staging_layout(tmp_path / "parallel_runs", "worker_1")
    second = staging_layout(tmp_path / "parallel_runs", "worker_2")
    first["results"].mkdir(parents=True)
    second["results"].mkdir(parents=True)
    first["assignment"].write_text("one", encoding="utf-8")
    second["assignment"].write_text("two", encoding="utf-8")
    assert first["root"] != second["root"]
    assert sha256_file(first["assignment"]) != sha256_file(second["assignment"])


def test_external_staging_manifest_path_and_local_path(tmp_path):
    from experiments.run_experiments import ROOT, _manifest_path

    external = tmp_path / "Colab2_Staging" / "worker_1" / "results" / "primary" / "dataset" / "r0_f1.json"
    assert _manifest_path(external) == str(external.resolve())

    local = ROOT / "experiments" / "results_raw" / "primary" / "dataset" / "r0_f1.json"
    assert _manifest_path(local) == "experiments/results_raw/primary/dataset/r0_f1.json"


def test_infer_staging_root_external_and_local_layouts(tmp_path):
    from src.execution.crash_safe import infer_staging_root

    repository_root = tmp_path / "repository"
    local_out = (
        repository_root / "experiments" / "results_raw" / "primary"
        / "early_diabetes_uci_529" / "r0_f1.json"
    )
    assert infer_staging_root(
        local_out, repository_root, "primary", "early_diabetes_uci_529",
    ) == (repository_root / "experiments").resolve()

    external_root = tmp_path / "drive" / "worker_1"
    external_out = (
        external_root / "results" / "primary"
        / "early_diabetes_uci_529" / "r0_f1.json"
    )
    assert infer_staging_root(
        external_out, repository_root, "primary", "early_diabetes_uci_529",
    ) == external_root.resolve()

    explicit_results = external_root / "results"
    assert infer_staging_root(
        external_out, repository_root, "primary", "early_diabetes_uci_529",
        explicit_results,
    ) == external_root.resolve()


def test_partial_and_duplicate_staged_results_are_not_merged(tmp_path):
    from src.execution.parallel_staging import merge_staged_results

    canonical = ROOT / "experiments" / "expected_unit_manifest.csv"
    staged_one = tmp_path / "worker_1"
    staged_two = tmp_path / "worker_2"
    source = staged_one / "results" / "primary" / "early_diabetes_uci_529"
    source.mkdir(parents=True)
    payload = valid_payload()
    payload["runtime_provenance"] = {
        "worker_id": "worker_1",
        "assignment_sha256": "a" * 64,
        "git_commit": "e24a7ecc825559530086a25bb75a0e873e5d53b3",
        "runtime_identity": {"hostname": "test", "platform": "test"},
    }
    source.joinpath("r0_f0.json").write_text(json.dumps(payload), encoding="utf-8")

    staged_two.mkdir(parents=True)
    report = merge_staged_results(
        [staged_one, staged_two],
        canonical,
        tmp_path / "canonical",
        ROOT,
    )
    assert report["merged"] == 1
    assert not report["duplicates"]
    assert not report["rejected"]

    staged_two_result = staged_two / "results" / "primary" / "early_diabetes_uci_529"
    staged_two_result.mkdir(parents=True)
    payload["runtime_provenance"]["worker_id"] = "worker_2"
    staged_two_result.joinpath("r0_f0.json").write_text(json.dumps(payload), encoding="utf-8")
    duplicate_report = merge_staged_results(
        [staged_one, staged_two],
        canonical,
        tmp_path / "canonical2",
        ROOT,
    )
    assert duplicate_report["duplicates"]


def test_worker_dry_run_never_loads_data_or_starts_units(tmp_path):
    canonical = ROOT / "experiments" / "expected_unit_manifest.csv"
    frame = pd.read_csv(canonical)
    eligible = frame[
        ~(
            (frame["dataset"].astype(str) == "early_diabetes_uci_529")
            & (frame["repeat"].astype(int) == 0)
            & (frame["fold"].astype(int) == 0)
        )
    ].iloc[0:10]
    assignment = tmp_path / "worker_1_units.csv"
    eligible.to_csv(assignment, index=False)

    completed = subprocess.run(
        [
            sys.executable,
            "experiments/run_experiments.py",
            "--dry-run",
            "--staging-root",
            str(tmp_path / "parallel_runs"),
            "--worker-id",
            "worker_1",
            "--units-file",
            str(assignment),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["dry_run"] is True
    assert report["real_dataset_load"] is False
    assert report["outer_test_vault_access"] is False
    assert report["real_experiment_started"] is False
    assert report["selected_experiment"] == "primary"
