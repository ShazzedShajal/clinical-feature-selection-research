from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import pandas as pd

from .provenance import (
    APPROVED_DATASETS,
    APPROVED_CONFIGURATION,
    SEED_DERIVATION_SCHEME,
    configuration_fingerprint,
    derive_seed,
    partition_fingerprint,
)


DEFAULT_MANIFEST = Path(__file__).resolve().parents[2] / "experiments" / "expected_unit_manifest.csv"

EXPECTED_METHODS = {"ALL", "MI", "BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"}
EXPECTED_METRICS = ("mcc", "f1", "sensitivity", "specificity", "precision", "roc_auc", "average_precision")
OPTIMIZER_METHODS = ("BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA")


@dataclass(frozen=True)
class StrictUnitValidation:
    valid: bool
    identity: tuple[str, str, int, int, float] | None = None
    path: str | None = None
    reasons: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "valid": self.valid,
            "identity": list(self.identity) if self.identity is not None else None,
            "path": self.path,
            "reasons": list(self.reasons),
            "limitations": list(self.limitations),
        }


def canonical_result_path(
    results_root: Path,
    experiment: str,
    dataset: str,
    repeat: int,
    fold: int,
    alpha: float,
) -> Path:
    suffix = "" if experiment == "primary" else f"_a{int(round(float(alpha) * 100)):03d}"
    return Path(results_root) / experiment / dataset / f"r{int(repeat)}_f{int(fold)}{suffix}.json"


def _same_float(actual, expected) -> bool:
    try:
        return abs(float(actual) - float(expected)) <= 1e-12
    except (TypeError, ValueError):
        return False


def _load_manifest(manifest_path: Path) -> pd.DataFrame:
    manifest = pd.read_csv(manifest_path)
    required = ["experiment", "dataset", "repeat", "fold", "alpha"]
    if list(manifest.columns) != required:
        raise ValueError("Expected-unit manifest columns must be experiment,dataset,repeat,fold,alpha")
    if len(manifest) != 40:
        raise ValueError("Expected-unit manifest must contain exactly 40 units")
    return manifest


def validate_strict_unit(
    path: str | Path,
    expected_identity: Iterable[object],
    manifest_path: str | Path = DEFAULT_MANIFEST,
    results_root: str | Path | None = None,
    repository_root: str | Path | None = None,
    approved_datasets: dict | None = None,
) -> StrictUnitValidation:
    identity = tuple(expected_identity)
    if len(identity) != 5:
        return StrictUnitValidation(False, reasons=["Expected identity must contain experiment,dataset,repeat,fold,alpha"])
    experiment, dataset, repeat, fold, alpha = identity
    repeat, fold, alpha = int(repeat), int(fold), float(alpha)
    identity_key = (str(experiment), str(dataset), repeat, fold, alpha)

    manifest = _load_manifest(Path(manifest_path))
    manifest_match = manifest[
        (manifest["experiment"].astype(str) == experiment)
        & (manifest["dataset"].astype(str) == dataset)
        & (manifest["repeat"].astype(int) == repeat)
        & (manifest["fold"].astype(int) == fold)
        & (manifest["alpha"].astype(float).map(lambda x: abs(x - alpha) <= 1e-12))
    ]
    reasons = []
    if manifest_match.empty:
        reasons.append("Identity is absent from the canonical expected-unit manifest")

    path = Path(path)
    if results_root is not None:
        canonical = canonical_result_path(Path(results_root), experiment, dataset, repeat, fold, alpha)
        if path.resolve() != canonical.resolve():
            reasons.append(
                f"Output path is not canonical: expected {canonical}, found {path}"
            )

    limitations = [
        "Outer and inner split reconstruction is limited to split manifests and materialized indices/groups present in the result; an independently rebuilt split is not accepted unless the evidence is complete.",
        "Seed provenance verifies the existing crc32 derivation for recorded inner, MI, outer-fitness, final-model, and outer-optimizer stages; stage-specific seed inputs not recorded by the implementation cannot be reconstructed.",
    ]

    if not path.exists():
        return StrictUnitValidation(False, identity_key, str(path), reasons + ["Canonical result file is missing"], limitations)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return StrictUnitValidation(False, identity_key, str(path), reasons + [f"Invalid JSON: {exc}"], limitations)
    except Exception as exc:
        return StrictUnitValidation(False, identity_key, str(path), reasons + [f"Unable to read JSON: {exc}"], limitations)
    if not isinstance(payload, dict):
        reasons.append("Result JSON root must be an object")
        return StrictUnitValidation(False, identity_key, str(path), reasons, limitations)

    if payload.get("status") == "failed" or str(payload.get("status", "")).lower() in {"failed", "timeout", "interrupted"}:
        reasons.append("Result has a failed/timeout/interrupted status")
    if "error" in payload:
        reasons.append("Result contains an error field")
    if payload.get("complete") is not True:
        reasons.append("complete=true is required")

    if payload.get("experiment") != experiment:
        reasons.append("Result experiment identity does not match the canonical identity")
    if payload.get("dataset") != dataset:
        reasons.append("Result dataset identity does not match the canonical identity")
    if payload.get("repeat") != repeat:
        reasons.append("Result repeat identity does not match the canonical identity")
    if payload.get("fold") != fold:
        reasons.append("Result fold identity does not match the canonical identity")

    config = payload.get("config")
    if not isinstance(config, dict):
        reasons.append("Result config evidence is missing")
        config = {}
    if "alpha_primary" in config:
        if not _same_float(config["alpha_primary"], alpha):
            reasons.append("Result alpha identity does not match the canonical identity")
    else:
        reasons.append("Result config.alpha_primary is missing")

    # Dataset provenance
    dataset_record = payload.get("dataset_provenance")
    if not isinstance(dataset_record, dict):
        reasons.append("Dataset fingerprint provenance is missing")
    else:
        if dataset_record.get("dataset_id") != dataset:
            reasons.append("Dataset fingerprint identity does not match the canonical dataset")
        spec = (approved_datasets or APPROVED_DATASETS).get(dataset)
        if spec is None:
            reasons.append(f"Dataset identity has no approved fingerprint: {dataset}")
        else:
            if dataset_record.get("canonical_source_path") != spec["canonical_source_path"]:
                reasons.append("Dataset canonical source path does not match the approved identity")
            if dataset_record.get("file_size") != spec["file_size"]:
                reasons.append("Dataset file size does not match the approved dataset")
            actual_hash = dataset_record.get("sha256")
            if not isinstance(actual_hash, str) or actual_hash.lower() != spec["sha256"].lower():
                reasons.append("Dataset SHA-256 fingerprint does not match the approved dataset")
            root = Path(repository_root) if repository_root is not None else DEFAULT_MANIFEST.parents[1]
            raw_path = root / spec["canonical_source_path"]
            if raw_path.is_file():
                import hashlib
                digest = hashlib.sha256(raw_path.read_bytes()).hexdigest()
                if digest.lower() != spec["sha256"].lower():
                    reasons.append("Raw dataset file on disk does not match the approved SHA-256")
            else:
                # Temporary-fixture validators may supply an explicit approved dataset mapping
                # without the repository root containing the raw file.
                if repository_root is not None:
                    reasons.append(f"Approved raw dataset file is missing: {raw_path}")

    # Canonical effective protocol fingerprint
    actual_config_hash = payload.get("config_fingerprint")
    expected_config_hash = configuration_fingerprint()
    if not isinstance(actual_config_hash, str):
        reasons.append("Configuration fingerprint is missing")
    elif actual_config_hash.lower() != expected_config_hash.lower():
        reasons.append("Configuration fingerprint does not match the effective approved protocol")

    # Deterministic seed provenance
    seed_provenance = payload.get("seed_provenance")
    if not isinstance(seed_provenance, dict):
        reasons.append("Seed provenance is missing")
    else:
        if seed_provenance.get("scheme") != SEED_DERIVATION_SCHEME:
            reasons.append("Seed derivation scheme/version is inconsistent")
        if seed_provenance.get("base_seed") != APPROVED_CONFIGURATION["base_seed"]:
            reasons.append("Seed base seed is inconsistent")
        if seed_provenance.get("outer_seed") != APPROVED_CONFIGURATION["outer_seed"]:
            reasons.append("Outer split seed provenance is inconsistent")
        seed_inputs = seed_provenance.get("inputs")
        if not isinstance(seed_inputs, dict):
            reasons.append("Seed identity inputs are missing")
        else:
            expected_inputs = {
                "experiment": experiment,
                "dataset": dataset,
                "repeat": repeat,
                "fold": fold,
                "alpha": alpha,
            }
            for key, expected in expected_inputs.items():
                if seed_inputs.get(key) != expected:
                    reasons.append(f"Seed provenance input {key} is inconsistent")
        derived = seed_provenance.get("derived_seeds")
        if not isinstance(derived, dict):
            reasons.append("Derived seed evidence is missing")
        else:
            derived_checks = {
                "inner_seed": derive_seed(
                    APPROVED_CONFIGURATION["base_seed"], dataset, repeat, fold, "protocol_inner"
                ),
                "mi_seed": derive_seed(
                    APPROVED_CONFIGURATION["base_seed"], dataset, repeat, fold, "protocol_mi"
                ),
                "outer_fitness_seed": derive_seed(
                    APPROVED_CONFIGURATION["base_seed"], dataset, repeat, fold, "outer_fitness"
                ),
                "outer_fitness_clf_seed": derive_seed(
                    APPROVED_CONFIGURATION["base_seed"], dataset, repeat, fold, "outer_fitness_clf"
                ),
            }
            for method in APPROVED_CONFIGURATION["methods"]:
                derived_checks[f"final:{method}"] = derive_seed(
                    APPROVED_CONFIGURATION["base_seed"], dataset, repeat, fold,
                    "final_protocol", method,
                )
            for key, expected in derived_checks.items():
                if derived.get(key) != expected:
                    reasons.append(f"Inconsistent derived seed: {key}")

    # Split provenance
    split_manifests = payload.get("split_manifests")
    if not isinstance(split_manifests, list) or not split_manifests:
        reasons.append("Split provenance is missing")
    else:
        outer_rows = [row for row in split_manifests
                      if isinstance(row, dict) and row.get("partition_role") == "outer_test"]
        inner_rows = [row for row in split_manifests
                      if isinstance(row, dict) and row.get("partition_role") == "inner"]
        fitness_rows = [row for row in split_manifests
                        if isinstance(row, dict) and row.get("partition_role") == "fitness"]
        outer_fitness_rows = [row for row in split_manifests
                              if isinstance(row, dict) and row.get("partition_role") == "outer_fitness"]
        if len(outer_rows) != 1:
            reasons.append("Outer train/test split provenance must contain exactly one row")
        if len(inner_rows) != 3:
            reasons.append("Inner split provenance must contain exactly three folds")
        if len(fitness_rows) != 9:
            reasons.append("Fitness split provenance must contain exactly nine inner-fold fitness partitions")
        if len(outer_fitness_rows) != 3:
            reasons.append("Outer-training fitness split provenance must contain exactly three folds")

        inner_fold_ids = {
            row.get("inner_fold") for row in inner_rows
            if isinstance(row, dict)
        }
        if inner_fold_ids != {0, 1, 2}:
            reasons.append("Inner split provenance must identify folds 0,1,2 exactly")
        fitness_fold_ids = {
            (row.get("inner_fold"), row.get("fitness_fold"))
            for row in fitness_rows
            if isinstance(row, dict)
        }
        expected_fitness_fold_ids = {
            (inner_fold, fitness_fold)
            for inner_fold in range(3)
            for fitness_fold in range(3)
        }
        if fitness_fold_ids != expected_fitness_fold_ids:
            reasons.append("Fitness split provenance must identify every inner-fold/fitness-fold pair exactly")
        outer_fitness_fold_ids = {
            row.get("fitness_fold") for row in outer_fitness_rows
            if isinstance(row, dict)
        }
        if outer_fitness_fold_ids != {0, 1, 2}:
            reasons.append("Outer-training fitness split provenance must identify folds 0,1,2 exactly")

        for row in split_manifests:
            if not isinstance(row, dict):
                reasons.append("Split provenance row must be an object")
                continue
            train = row.get("train_row_identifiers")
            validation = row.get("validation_row_identifiers")
            if not isinstance(train, list) or not isinstance(validation, list):
                reasons.append("Split provenance train/validation indices are missing")
                continue
            if row.get("train_partition_hash") != partition_fingerprint(train):
                reasons.append("Modified or inconsistent train split fingerprint")
            if row.get("validation_partition_hash") != partition_fingerprint(validation):
                reasons.append("Modified or inconsistent validation split fingerprint")
        if len(outer_rows) == 1:
            outer = outer_rows[0]
            if outer.get("train_row_identifiers") != payload.get("train_index"):
                reasons.append("Outer train split provenance does not match the result train indices")
            if outer.get("validation_row_identifiers") != payload.get("test_index"):
                reasons.append("Outer test split provenance does not match the result test indices")

    metrics = payload.get("metrics")
    if not isinstance(metrics, list):
        reasons.append("metrics must be a list")
        metrics = []
    methods = {row.get("method") for row in metrics if isinstance(row, dict)}
    missing_methods = sorted(EXPECTED_METHODS - methods)
    if missing_methods:
        reasons.append(f"Missing expected methods: {', '.join(missing_methods)}")
    extra_methods = sorted(methods - EXPECTED_METHODS)
    if extra_methods:
        reasons.append(f"Unexpected methods: {', '.join(extra_methods)}")
    for metric in EXPECTED_METRICS:
        if not any(isinstance(row, dict) and metric in row for row in metrics):
            reasons.append(f"Missing required metric: {metric}")

    optimizer_runs = payload.get("optimizer_runs")
    if not isinstance(optimizer_runs, list):
        reasons.append("optimizer_runs must be a list")
        optimizer_runs = []
    for method in OPTIMIZER_METHODS:
        records = [
            row for row in optimizer_runs
            if isinstance(row, dict) and row.get("method") == method
        ]
        if len(records) != 3:
            reasons.append(f"Insufficient optimizer-run accounting for {method}: found {len(records)}, expected 3")
        else:
            runs = {row.get("run") for row in records}
            if runs != {0, 1, 2}:
                reasons.append(f"Optimizer run identities for {method} must be 0,1,2")
            for row in records:
                if row.get("n_requests") != 300:
                    reasons.append(f"Optimizer run n_requests must be 300 for {method}")
                if row.get("budget_exhausted") is not True:
                    reasons.append(f"Optimizer run budget_exhausted evidence is missing for {method}")
                n_requests = row.get("n_requests")
                n_unique = row.get("n_unique")
                n_cache_hits = row.get("n_cache_hits")
                if (not isinstance(n_unique, int)
                        or isinstance(n_unique, bool)
                        or not isinstance(n_cache_hits, int)
                        or isinstance(n_cache_hits, bool)
                        or n_unique + n_cache_hits != n_requests
                        or n_unique > n_requests
                        or n_cache_hits > n_requests):
                    reasons.append(
                        f"Candidate accounting for {method}:{row.get('run')} "
                        "must satisfy n_unique + n_cache_hits == n_requests"
                    )
                if "seed" not in row:
                    reasons.append(f"Derived seed evidence is missing for optimizer run {method}:{row.get('run')}")
                if "seed" in row:
                    opt = method.removeprefix("MI+").lower()
                    hybrid = method.startswith("MI+")
                    run_id = row.get("run")
                    expected_seed = derive_seed(
                        APPROVED_CONFIGURATION["base_seed"], dataset, repeat, fold,
                        opt, hybrid, run_id,
                    )
                    if row.get("seed") != expected_seed:
                        reasons.append(f"Inconsistent derived seed for optimizer run {method}:{run_id}")

    approved_config = {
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
    }
    for key, expected in approved_config.items():
        if key not in config:
            reasons.append(f"Required approved configuration field is missing: config.{key}")
        elif config[key] != expected:
            reasons.append(f"Wrong {key}: found {config[key]!r}, expected {expected!r}")

    optimizers = config.get("optimizers")
    if optimizers != ["bpso", "bgwo", "bga"]:
        reasons.append("Approved optimizer identity must be [bpso,bgwo,bga]")

    outer_access = payload.get("outer_test_access")
    if not isinstance(outer_access, dict):
        reasons.append("OuterTestVault authorization/materialization evidence is missing")
    else:
        if outer_access.get("authorized") is not True:
            reasons.append("OuterTestVault authorized evidence is not true")
        if outer_access.get("materialized") is not True:
            reasons.append("OuterTestVault materialized evidence is not true")
        if outer_access.get("materialization_count") != 1:
            reasons.append("OuterTestVault materialization_count must be exactly 1")

    return StrictUnitValidation(
        valid=not reasons,
        identity=identity_key,
        path=str(path),
        reasons=reasons,
        limitations=limitations,
    )


def validate_unit_identity(
    path: str | Path,
    experiment: str,
    dataset: str,
    repeat: int,
    fold: int,
    alpha: float,
    manifest_path: str | Path = DEFAULT_MANIFEST,
    results_root: str | Path | None = None,
    repository_root: str | Path | None = None,
    approved_datasets: dict | None = None,
) -> StrictUnitValidation:
    return validate_strict_unit(
        path,
        (experiment, dataset, repeat, fold, alpha),
        manifest_path=manifest_path,
        results_root=results_root,
        repository_root=repository_root,
        approved_datasets=approved_datasets,
    )


def is_strictly_valid_completed_unit(
    path: str | Path,
    identity: Iterable[object],
    manifest_path: str | Path = DEFAULT_MANIFEST,
    results_root: str | Path | None = None,
    repository_root: str | Path | None = None,
    approved_datasets: dict | None = None,
) -> bool:
    return validate_strict_unit(
        path,
        identity,
        manifest_path=manifest_path,
        results_root=results_root,
        repository_root=repository_root,
        approved_datasets=approved_datasets,
    ).valid
