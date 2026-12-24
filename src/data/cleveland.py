from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CLEVELAND_PATH = ROOT / "data" / "raw" / "Heart_Disease" / "processed.cleveland.data"
CLEVELAND_SHA256 = "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8"
COLUMNS = ["age", "sex", "cp", "trestbps", "chol", "fbs", "restecg",
           "thalach", "exang", "oldpeak", "slope", "ca", "thal", "num"]


def verify_cleveland_checksum(path: Path | str = CLEVELAND_PATH) -> str:
    path = Path(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != CLEVELAND_SHA256:
        raise ValueError(
            f"Cleveland SHA-256 mismatch for {path}: expected {CLEVELAND_SHA256}, got {digest}")
    return digest


def load_cleveland_raw(path: Path | str | None = None) -> tuple[pd.DataFrame, pd.Series]:
    path = CLEVELAND_PATH if path is None else Path(path)
    verify_cleveland_checksum(path)
    df = pd.read_csv(path, header=None, na_values="?", keep_default_na=True)
    if df.shape != (303, 14):
        raise ValueError(f"Unexpected Cleveland shape: {df.shape}; expected (303, 14)")
    df.columns = COLUMNS
    raw_num = df["num"].copy()
    expected_counts = {0: 164, 1: 55, 2: 36, 3: 35, 4: 13}
    counts = raw_num.value_counts().sort_index().to_dict()
    if counts != expected_counts:
        raise ValueError(f"Unexpected Cleveland target distribution: {counts}")
    if df["ca"].isna().sum() != 4 or df["thal"].isna().sum() != 2:
        raise ValueError("Unexpected Cleveland missing counts")
    return df.drop(columns=["num"]), raw_num
