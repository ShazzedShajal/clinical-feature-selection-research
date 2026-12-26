from __future__ import annotations

import hashlib
import json
import zlib
from pathlib import Path


SEED_DERIVATION_SCHEME = "crc32_pipe_join_v1"

APPROVED_CONFIGURATION = {
    "methods": ["ALL", "MI", "BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"],
    "population": 20,
    "candidate_budget": 300,
    "optimizer_runs": 3,
    "fitness_cv": {"folds": 3},
    "inner_cv": {"folds": 3},
    "rf_trees": {
        "fitness": 300,
        "inner_validation": 300,
        "final": 300,
    },
    "alpha": {
        "primary": 0.95,
        "sensitivity": [0.90, 0.98],
    },
    "outer_cv": {"folds": 5, "repeats": 2},
    "exact_fit_cache": False,
    "n_jobs": 1,
    "base_seed": 2026,
    "outer_seed": 2026,
    "seed_derivation": SEED_DERIVATION_SCHEME,
}

APPROVED_DATASETS = {
    "early_diabetes_uci_529": {
        "canonical_source_path": "data/raw/Diabetes/diabetes_data_upload.csv",
        "file_size": 34682,
        "sha256": "7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137",
    },
    "cleveland_uci_45": {
        "canonical_source_path": "data/raw/Heart_Disease/processed.cleveland.data",
        "file_size": 18461,
        "sha256": "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8",
    },
}


def canonical_json_sha256(value: dict) -> str:
    serialized = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def configuration_fingerprint() -> str:
    return canonical_json_sha256(APPROVED_CONFIGURATION)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_provenance(dataset_id: str, repository_root: Path) -> dict:
    spec = APPROVED_DATASETS.get(dataset_id)
    if spec is None:
        raise ValueError(f"No approved raw-dataset identity for {dataset_id}")
    path = repository_root / spec["canonical_source_path"]
    if not path.is_file():
        raise FileNotFoundError(f"Approved raw dataset file is missing: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != spec["file_size"]:
        raise ValueError(
            f"Raw dataset size mismatch for {dataset_id}: found {size}, "
            f"expected {spec['file_size']}"
        )
    if digest.lower() != spec["sha256"].lower():
        raise ValueError(
            f"Raw dataset SHA-256 mismatch for {dataset_id}: found {digest}, "
            f"expected {spec['sha256']}"
        )
    return {
        "dataset_id": dataset_id,
        "canonical_source_path": spec["canonical_source_path"],
        "file_size": size,
        "sha256": digest,
    }


def derive_seed(*parts: object) -> int:
    return zlib.crc32("|".join(map(str, parts)).encode("utf-8")) % (2**31 - 1)


def partition_fingerprint(indices) -> str:
    canonical = ",".join(str(int(i)) for i in sorted(int(i) for i in indices))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def build_seed_provenance(
    experiment: str,
    dataset: str,
    repeat: int,
    fold: int,
    alpha: float,
    inner_seed: int,
    mi_seed: int,
) -> dict:
    base_seed = APPROVED_CONFIGURATION["base_seed"]
    derived = {
        "inner_seed": derive_seed(
            base_seed, dataset, repeat, fold, "protocol_inner"
        ),
        "mi_seed": derive_seed(
            base_seed, dataset, repeat, fold, "protocol_mi"
        ),
        "outer_fitness_seed": derive_seed(
            base_seed, dataset, repeat, fold, "outer_fitness"
        ),
        "outer_fitness_clf_seed": derive_seed(
            base_seed, dataset, repeat, fold, "outer_fitness_clf"
        ),
        **{
            f"final:{method}": derive_seed(
                base_seed, dataset, repeat, fold, "final_protocol", method
            )
            for method in (
                "ALL", "MI", "BPSO", "BGWO", "BGA",
                "MI+BPSO", "MI+BGWO", "MI+BGA",
            )
        },
    }
    if inner_seed != derived["inner_seed"] or mi_seed != derived["mi_seed"]:
        raise ValueError("Derived seed does not match existing seed derivation")
    return {
        "scheme": SEED_DERIVATION_SCHEME,
        "base_seed": base_seed,
        "inputs": {
            "experiment": experiment,
            "dataset": dataset,
            "repeat": int(repeat),
            "fold": int(fold),
            "alpha": float(alpha),
        },
        "outer_seed": APPROVED_CONFIGURATION["outer_seed"],
        "derived_seeds": derived,
    }
