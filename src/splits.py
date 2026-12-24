"""Shared split-generation helpers for runner and preflight."""
from __future__ import annotations

import zlib
import hashlib

import numpy as np
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedGroupKFold


def derive_seed(*parts):
    return zlib.crc32("|".join(map(str, parts)).encode()) % (2**31 - 1)


def diabetes_predictor_groups(X: object) -> np.ndarray:
    values = X.astype(str).agg("\0".join, axis=1).to_numpy()
    return np.unique(values, return_inverse=True)[1]


def diabetes_outer_splits(X, y, outer_splits: int, outer_repeats: int,
                          outer_seed: int):
    groups = diabetes_predictor_groups(X)
    out = []
    for repeat in range(outer_repeats):
        splitter = StratifiedGroupKFold(n_splits=outer_splits, shuffle=True,
                                        random_state=outer_seed + repeat)
        for fold, (tr, va) in enumerate(splitter.split(X, y, groups)):
            out.append((repeat, fold, tr, va))
    return out


def cleveland_outer_splits(y, outer_splits: int, outer_repeats: int,
                           outer_seed: int):
    splitter = RepeatedStratifiedKFold(n_splits=outer_splits,
                                       n_repeats=outer_repeats,
                                       random_state=outer_seed)
    out = []
    for i, (tr, va) in enumerate(splitter.split(np.zeros(len(y)), y)):
        repeat, fold = divmod(i, outer_splits)
        out.append((repeat, fold, tr, va))
    return out


def partition_fingerprint(indices) -> str:
    canonical = ",".join(str(int(i)) for i in sorted(map(int, indices)))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def split_manifest_row(dataset: str, repeat: int, outer_fold: int,
                       inner_fold: int | None, fitness_fold: int | None,
                       role: str, train_indices, validation_indices,
                       diabetes_group_keys=None, seed: int | None = None) -> dict:
    """Build one deterministic, serialized split-manifest record."""
    train = np.asarray(train_indices, dtype=int)
    validation = np.asarray(validation_indices, dtype=int)
    row = {
        "dataset": dataset,
        "repeat": int(repeat),
        "outer_fold": int(outer_fold),
        "inner_fold": None if inner_fold is None else int(inner_fold),
        "fitness_fold": None if fitness_fold is None else int(fitness_fold),
        "partition_role": role,
        "seed": None if seed is None else int(seed),
        "train_indices": train.tolist(),
        "validation_indices": validation.tolist(),
        "train_row_identifiers": train.tolist(),
        "validation_row_identifiers": validation.tolist(),
        "train_partition_hash": partition_fingerprint(train),
        "validation_partition_hash": partition_fingerprint(validation),
    }
    if diabetes_group_keys is not None:
        row["diabetes_group_keys"] = {
            "train": [str(x) for x in np.asarray(diabetes_group_keys)[train].tolist()],
            "validation": [str(x) for x in np.asarray(diabetes_group_keys)[validation].tolist()],
        }
    return row
