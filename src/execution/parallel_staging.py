from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

import pandas as pd

from src.execution.crash_safe import atomic_move_noreplace
from src.validation.strict_unit_validator import canonical_result_path, validate_strict_unit


COLUMNS = ["experiment", "dataset", "repeat", "fold", "alpha"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_assignment(canonical_manifest: Path, assignment: Path) -> pd.DataFrame:
    canonical = pd.read_csv(canonical_manifest)
    assigned = pd.read_csv(assignment)
    if list(canonical.columns) != COLUMNS or list(assigned.columns) != COLUMNS:
        raise ValueError("Assignment and canonical manifests must use experiment,dataset,repeat,fold,alpha")
    if assigned.empty:
        raise ValueError("Worker assignment is empty")
    if len(assigned) != len(assigned.drop_duplicates(COLUMNS)):
        raise ValueError("Worker assignment contains duplicate unit identities")

    canonical_keys = set(canonical[COLUMNS].astype(str).agg("|".join, axis=1))
    assigned_keys = assigned[COLUMNS].astype(str).agg("|".join, axis=1)
    unknown = assigned_keys[~assigned_keys.isin(canonical_keys)].tolist()
    if unknown:
        raise ValueError(f"Worker assignment contains units absent from the canonical manifest: {unknown}")
    return assigned


def staging_layout(root: Path, worker_id: str) -> dict[str, Path]:
    root = Path(root) / worker_id
    return {
        "root": root,
        "results": root / "results",
        "logs": root / "logs",
        "lifecycle": root / "lifecycle",
        "locks": root / "locks",
        "manifest": root / "experiment_manifest.csv",
        "assignment": root / "unit_assignment.csv",
    }


def merge_staged_results(
    staged_roots: list[Path],
    canonical_manifest: Path,
    canonical_results: Path,
    repository_root: Path,
) -> dict:
    import src.reporting.analyze as analyze

    canonical = analyze.validate_expected_unit_manifest(canonical_manifest)
    staged_roots = [Path(root) for root in staged_roots]
    merged = []
    duplicates = []
    rejected = []
    identity_matches = {}

    for _, row in canonical.iterrows():
        identity = (
            str(row["experiment"]),
            str(row["dataset"]),
            int(row["repeat"]),
            int(row["fold"]),
            float(row["alpha"]),
        )
        candidates = []
        for staged_root in staged_roots:
            staged_results = staged_root / "results"
            path = canonical_result_path(staged_results, *identity)
            if path.is_file():
                candidates.append(path)

        if len(candidates) == 0:
            continue
        if len(candidates) > 1:
            duplicates.append({
                "identity": list(identity),
                "reason": "unit identity appears in more than one worker staging root",
                "candidates": [str(path) for path in candidates],
            })
            continue
        hashes = {sha256_file(path): path for path in candidates}
        if len(hashes) > 1:
            duplicates.append({
                "identity": list(identity),
                "reason": "multiple staged results disagree",
                "candidates": [str(path) for path in candidates],
            })
            continue

        source = candidates[0]
        validation = validate_strict_unit(
            source,
            identity,
            manifest_path=canonical_manifest,
            results_root=next(
                (root / "results" for root in staged_roots
                 if source.is_relative_to(root / "results")),
                staged_roots[0] / "results",
            ),
            repository_root=repository_root,
        )
        if not validation.valid:
            rejected.append({
                "identity": list(identity),
                "reason": validation.reasons,
                "source": str(source),
            })
            continue

        destination = canonical_result_path(canonical_results, *identity)
        if destination.exists():
            if sha256_file(destination) == sha256_file(source):
                merged.append({"identity": list(identity), "status": "already_identical", "path": str(destination)})
            else:
                duplicates.append({
                    "identity": list(identity),
                    "reason": "canonical result differs from staged result",
                    "source": str(source),
                    "destination": str(destination),
                })
            continue

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.merge-tmp")
        try:
            shutil.copyfile(source, temporary)
            with temporary.open("rb") as stream:
                digest = hashlib.sha256(stream.read()).hexdigest()
            with temporary.open("rb") as stream:
                stream.close()
            atomic_move_noreplace(temporary, destination)
            merged.append({"identity": list(identity), "status": "merged", "path": str(destination), "sha256": digest})
        finally:
            if temporary.exists():
                temporary.unlink()

    return {
        "merged": len(merged),
        "rejected": rejected,
        "duplicates": duplicates,
        "entries": merged,
    }
