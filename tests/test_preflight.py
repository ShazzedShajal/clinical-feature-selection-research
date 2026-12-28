import pandas as pd
import numpy as np

from src.data.synthetic import make_mixed
from src.preflight import (diabetes_nested_preflight,
                           diabetes_repeated_nested_preflight,
                           cleveland_official_preflight,
                           cleveland_nested_preflight)
from src.splits import partition_fingerprint, split_manifest_row
from src.data.cleveland import CLEVELAND_SHA256, load_cleveland_raw, verify_cleveland_checksum


def synthetic_diabetes_frame():
    X, y, _ = make_mixed(n=180, seed=3)
    frame = X.copy()
    frame["class"] = y
    return pd.concat([frame, frame.iloc[:12]], ignore_index=True)


def test_predictor_tuple_preflight_synthetic():
    X, y, _ = make_mixed(n=180, seed=3)
    df = X.copy()
    df["target"] = y
    result = diabetes_nested_preflight(df, "target", list(X.columns),
                                       seeds=(0, 1, 2),
                                       outer_splits=3, inner_splits=2,
                                       fitness_splits=2)
    assert "outer" in result.details


def test_split_manifest_row_has_stable_partition_hashes():
    row = split_manifest_row(
        "early_diabetes_uci_529", 0, 1, 2, 0, "fitness",
        [4, 1, 3], [8, 7],
        diabetes_group_keys=np.array(["g0", "g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8"]),
    )
    assert row["train_partition_hash"] == partition_fingerprint([4, 1, 3])
    assert row["validation_partition_hash"] == partition_fingerprint([8, 7])
    assert set(row["diabetes_group_keys"]) == {"train", "validation"}


def test_diabetes_nested_preflight_synthetic_groups():
    df = synthetic_diabetes_frame()
    target = "class"
    predictors = [c for c in df.columns if c != target]
    result = diabetes_nested_preflight(df, target, predictors)
    assert result.details["n_rows"] == 192
    assert result.details["n_groups"] == 180
    assert result.feasible


def test_cleveland_official_preflight():
    result = cleveland_official_preflight()
    assert result["shape"] == [303, 14]
    assert result["target_counts"] == {"0": 164, "1": 55, "2": 36, "3": 35, "4": 13}
    assert result["binary_counts"] == {"0": 164, "1": 139}
    assert result["missing_counts"] == {"ca": 4, "thal": 2}
    assert result["missing_overlap"] == 0
    assert result["complete_case_n"] == 297


def test_cleveland_local_source_checksum_and_raw_target():
    checksum = verify_cleveland_checksum()
    X, num = load_cleveland_raw()
    assert checksum == CLEVELAND_SHA256
    assert len(X) == 303
    assert num.value_counts().sort_index().to_dict() == {
        0: 164, 1: 55, 2: 36, 3: 35, 4: 13,
    }


def test_diabetes_repeated_nested_preflight():
    df = synthetic_diabetes_frame()
    result = diabetes_repeated_nested_preflight(
        df, "class", [c for c in df.columns if c != "class"])
    assert result.feasible
    assert len(result.details["outer_repeats"]) == 2


def test_cleveland_nested_preflight():
    result = cleveland_nested_preflight()
    assert result.feasible
    assert len(result.details["folds"]) == 10
