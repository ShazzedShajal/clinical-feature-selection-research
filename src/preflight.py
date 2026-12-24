"""Read-only protocol preflight helpers.

This module performs split feasibility checks and dataset integrity checks without
writing or transforming project/dataset files.
"""
from __future__ import annotations

from dataclasses import dataclass
import io
import urllib.request
import zipfile

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
import zlib
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold
from pathlib import Path
from .data.cleveland import load_cleveland_raw


def _derive_seed(*parts):
    return zlib.crc32("|".join(map(str, parts)).encode()) % (2**31 - 1)


@dataclass
class SplitFeasibility:
    feasible: bool
    details: dict


def predictor_tuple_groups(df: pd.DataFrame, predictor_columns) -> tuple[np.ndarray, pd.DataFrame]:
    """Assign one provisional group id per identical predictor tuple."""
    predictors = df.loc[:, list(predictor_columns)].astype(str).agg("\0".join, axis=1)
    _, groups = np.unique(predictors.to_numpy(), return_inverse=True)
    summary = pd.DataFrame({
        "group": groups,
        "target": df.iloc[:, -1].to_numpy(),
    }).groupby("group").agg(n_rows=("target", "size"),
                            n_targets=("target", "nunique"),
                            targets=("target", lambda s: sorted(set(s))))
    return groups, summary


def validate_partitions(X, y, groups, n_splits: int, seed: int,
                        name: str) -> dict:
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True,
                                    random_state=seed)
    rows = []
    both = True
    for fold, (tr, va) in enumerate(splitter.split(X, y, groups)):
        tr_y, va_y = np.asarray(y)[tr], np.asarray(y)[va]
        tr_groups, va_groups = set(np.asarray(groups)[tr]), set(np.asarray(groups)[va])
        overlap = tr_groups & va_groups
        tr_classes = set(np.unique(tr_y))
        va_classes = set(np.unique(va_y))
        both &= len(tr_classes) == 2 and len(va_classes) == 2 and not overlap
        rows.append({
            "fold": fold,
            "train_rows": len(tr),
            "test_rows": len(va),
            "train_groups": len(tr_groups),
            "test_groups": len(va_groups),
            "train_counts": {str(k): int(v) for k, v in
                             zip(*np.unique(tr_y, return_counts=True))},
            "test_counts": {str(k): int(v) for k, v in
                            zip(*np.unique(va_y, return_counts=True))},
            "group_overlap": len(overlap),
        })
    return {"name": name, "feasible": both, "folds": rows}


def diabetes_nested_preflight(df: pd.DataFrame,
                              target_column: str,
                              predictor_columns,
                              seeds=(2026, 2027, 2028),
                              outer_splits=5, inner_splits=3,
                              fitness_splits=3) -> SplitFeasibility:
    """Report whether nominal Diabetes nested group-aware splits satisfy invariants.

    This function does not write files or retain/modify data partitions.
    """
    y = df[target_column].to_numpy()
    X = df[list(predictor_columns)]
    groups, summary = predictor_tuple_groups(df, predictor_columns)
    if summary["n_targets"].max() > 1:
        return SplitFeasibility(False, {
            "reason": "identical predictor groups have conflicting targets",
            "group_summary": summary.to_dict("index"),
        })

    outer = validate_partitions(X, y, groups, outer_splits, seeds[0], "outer")
    details = {
        "n_rows": len(df),
        "n_groups": len(summary),
        "n_duplicate_groups": int((summary.n_rows > 1).sum()),
        "n_rows_in_duplicate_groups": int(summary.loc[summary.n_rows > 1, "n_rows"].sum()),
        "n_excess_duplicate_copies": int((summary.n_rows - 1).sum()),
        "outer": outer,
    }
    if not outer["feasible"]:
        return SplitFeasibility(False, details)

    splitter = StratifiedGroupKFold(n_splits=outer_splits, shuffle=True,
                                    random_state=seeds[0])
    inner_results = []
    fitness_results = []
    feasible = True
    for outer_fold, (outer_tr, outer_va) in enumerate(splitter.split(X, y, groups)):
        inner_X = X.iloc[outer_tr]
        inner_y = y[outer_tr]
        inner_groups = groups[outer_tr]
        inner = validate_partitions(inner_X, inner_y, inner_groups,
                                    inner_splits, seeds[1] + outer_fold,
                                    f"outer_{outer_fold}_inner")
        inner_results.append(inner)
        if not inner["feasible"]:
            feasible = False
            continue
        inner_splitter = StratifiedGroupKFold(n_splits=inner_splits, shuffle=True,
                                              random_state=seeds[1] + outer_fold)
        for inner_fold, (inner_tr, _inner_va) in enumerate(
                inner_splitter.split(inner_X, inner_y, inner_groups)):
            fit_X = inner_X.iloc[inner_tr]
            fit_y = inner_y[inner_tr]
            fit_groups = inner_groups[inner_tr]
            fitness = validate_partitions(fit_X, fit_y, fit_groups,
                                          fitness_splits,
                                          seeds[2] + outer_fold * inner_splits + inner_fold,
                                          f"outer_{outer_fold}_inner_{inner_fold}_fitness")
            fitness_results.append(fitness)
            if not fitness["feasible"]:
                feasible = False

    details.update({"inner": inner_results, "fitness": fitness_results,
                    "feasible": feasible})
    return SplitFeasibility(feasible, details)


def diabetes_repeated_nested_preflight(df: pd.DataFrame, target_column: str,
                                      predictor_columns,
                                      outer_seed: int = 2026,
                                      outer_splits: int = 5,
                                      outer_repeats: int = 2,
                                      inner_splits: int = 3,
                                      fitness_splits: int = 3,
                                      global_seed: int = 2026,
                                      dataset: str = "early_diabetes_uci_529") -> SplitFeasibility:
    """Run the exact repeat-aware runner split preflight without modifying data."""
    y = df[target_column].to_numpy()
    X = df[list(predictor_columns)]
    groups, summary = predictor_tuple_groups(df, predictor_columns)
    if summary["n_targets"].max() > 1:
        return SplitFeasibility(False, {
            "reason": "identical predictor groups have conflicting targets",
        })

    repeats = []
    feasible = True
    for repeat in range(outer_repeats):
        outer_splitter = StratifiedGroupKFold(
            n_splits=outer_splits, shuffle=True,
            random_state=outer_seed + repeat)
        repeat_outer = []
        for fold, (tr, va) in enumerate(outer_splitter.split(X, y, groups)):
            tr_y, va_y = y[tr], y[va]
            tr_groups, va_groups = set(groups[tr]), set(groups[va])
            inner_seed = _derive_seed(global_seed, dataset, repeat, fold,
                                      "protocol_inner")
            inner_splitter = StratifiedGroupKFold(
                n_splits=inner_splits, shuffle=True, random_state=inner_seed)
            inner_splits_result = []
            fitness_splits_result = []
            inner_ok = True
            for inner_fold, (i_tr, i_va) in enumerate(
                    inner_splitter.split(X.iloc[tr], tr_y, groups[tr])):
                i_tr_y, i_va_y = tr_y[i_tr], tr_y[i_va]
                i_tr_groups = set(groups[tr][i_tr])
                i_va_groups = set(groups[tr][i_va])
                inner_ok &= (not i_tr_groups & i_va_groups and
                             len(set(i_tr_y)) == 2 and len(set(i_va_y)) == 2)
                fitness_ok = True
                fitness_splitter = StratifiedGroupKFold(
                    n_splits=fitness_splits, shuffle=True,
                    random_state=_derive_seed(global_seed, dataset, repeat, fold,
                                              inner_fold, "fitness"))
                for fit_tr, fit_va in fitness_splitter.split(
                        X.iloc[tr].iloc[i_tr], i_tr_y, groups[tr][i_tr]):
                    fit_tr_y, fit_va_y = i_tr_y[fit_tr], i_tr_y[fit_va]
                    fit_tr_groups = set(groups[tr][i_tr][fit_tr])
                    fit_va_groups = set(groups[tr][i_tr][fit_va])
                    fitness_ok &= (not fit_tr_groups & fit_va_groups and
                                   len(set(fit_tr_y)) == 2 and
                                   len(set(fit_va_y)) == 2)
                fitness_splits_result.append(fitness_ok)
                inner_splits_result.append({
                    "inner_fold": inner_fold,
                    "train_rows": len(i_tr),
                    "validation_rows": len(i_va),
                    "train_groups": len(i_tr_groups),
                    "validation_groups": len(i_va_groups),
                    "group_overlap": len(i_tr_groups & i_va_groups),
                    "train_counts": {str(k): int(v) for k, v in
                                     zip(*np.unique(i_tr_y, return_counts=True))},
                    "validation_counts": {str(k): int(v) for k, v in
                                          zip(*np.unique(i_va_y, return_counts=True))},
                    "fitness_feasible": fitness_ok,
                })
            row = {"feasible": inner_ok and all(fitness_splits_result),
                   "folds": inner_splits_result}
            repeat_outer.append({
                "fold": fold,
                "train_rows": len(tr),
                "test_rows": len(va),
                "train_groups": len(tr_groups),
                "test_groups": len(va_groups),
                "train_counts": {str(k): int(v) for k, v in
                                 zip(*np.unique(tr_y, return_counts=True))},
                "test_counts": {str(k): int(v) for k, v in
                                zip(*np.unique(va_y, return_counts=True))},
                "group_overlap": len(tr_groups & va_groups),
                "inner_feasible": row["feasible"],
                "inner": inner_splits_result,
            })
            if (tr_groups & va_groups or
                    len(set(np.unique(tr_y))) < 2 or
                    len(set(np.unique(va_y))) < 2 or
                    not row["feasible"]):
                feasible = False
        repeats.append(repeat_outer)

    return SplitFeasibility(feasible, {
        "n_rows": len(df),
        "n_groups": len(summary),
        "outer_repeats": repeats,
    })


def cleveland_official_preflight(path=None) -> dict:
    """Audit the locally verified Cleveland processed file and checksum."""
    from .data.cleveland import CLEVELAND_SHA256, CLEVELAND_PATH, verify_cleveland_checksum
    resolved = Path(path) if path is not None else CLEVELAND_PATH
    checksum = verify_cleveland_checksum(resolved)
    X, num = load_cleveland_raw(resolved)
    df = X.copy()
    df["num"] = num
    binary = df["num"].isin([1, 2, 3, 4]).astype(int)
    complete = df.dropna()
    complete_binary = binary.loc[complete.index]
    return {
        "source_path": str(resolved),
        "sha256": checksum,
        "official_provenance_confirmed": False,
        "shape": list(df.shape),
        "target_counts": {str(k): int(v) for k, v in df["num"].value_counts().sort_index().items()},
        "binary_counts": {str(k): int(v) for k, v in binary.value_counts().sort_index().items()},
        "missing_counts": {k: int(v) for k, v in df.isna().sum().items() if v},
        "missing_overlap": int((df["ca"].isna() & df["thal"].isna()).sum()),
        "complete_case_n": len(complete),
        "complete_case_binary_counts": {
            str(k): int(v) for k, v in complete_binary.value_counts().sort_index().items()
        },
    }


def cleveland_nested_preflight(path=None,
                               outer_seed: int = 2026,
                               outer_splits: int = 5,
                               outer_repeats: int = 2,
                               inner_splits: int = 3,
                               fitness_splits: int = 3,
                               global_seed: int = 2026,
                               dataset: str = "cleveland_uci_45") -> SplitFeasibility:
    X, num = load_cleveland_raw(path)
    y = num.isin([1, 2, 3, 4]).astype(int).to_numpy()
    rskf = RepeatedStratifiedKFold(n_splits=outer_splits,
                                   n_repeats=outer_repeats,
                                   random_state=outer_seed)
    repeats = []
    feasible = True
    for i, (tr, va) in enumerate(rskf.split(np.zeros(len(y)), y)):
        repeat, fold = divmod(i, outer_splits)
        tr_y, va_y = y[tr], y[va]
        inner_seed = _derive_seed(global_seed, dataset, repeat, fold, "protocol_inner")
        inner_splitter = StratifiedKFold(inner_splits, shuffle=True,
                                         random_state=inner_seed)
        inner_rows = []
        inner_ok = True
        for j, (i_tr, i_va) in enumerate(
                inner_splitter.split(np.zeros(len(tr_y)), tr_y)):
            i_tr_y, i_va_y = tr_y[i_tr], tr_y[i_va]
            inner_ok &= len(set(i_tr_y)) == 2 and len(set(i_va_y)) == 2
            fitness_seed = _derive_seed(global_seed, dataset, repeat, fold, j, "fitness")
            fitness_splitter = StratifiedKFold(fitness_splits, shuffle=True,
                                               random_state=fitness_seed)
            fitness_ok = True
            for f_tr, f_va in fitness_splitter.split(np.zeros(len(i_tr_y)), i_tr_y):
                fitness_ok &= (len(set(i_tr_y[f_tr])) == 2 and
                               len(set(i_tr_y[f_va])) == 2)
            inner_rows.append({
                "inner_fold": j,
                "train_rows": len(i_tr),
                "validation_rows": len(i_va),
                "fitness_feasible": fitness_ok,
            })
            inner_ok &= fitness_ok
        outer_ok = (len(set(tr_y)) == 2 and len(set(va_y)) == 2 and inner_ok)
        feasible &= outer_ok
        repeats.append({
            "repeat": repeat, "fold": fold,
            "train_rows": len(tr), "test_rows": len(va),
            "train_counts": {str(k): int(v) for k, v in
                             zip(*np.unique(tr_y, return_counts=True))},
            "test_counts": {str(k): int(v) for k, v in
                            zip(*np.unique(va_y, return_counts=True))},
            "inner": inner_rows,
        })
    return SplitFeasibility(feasible, {"folds": repeats})
