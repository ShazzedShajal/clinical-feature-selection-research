"""Dataset registry and parsers for the official UCI files.

Cleaning rules (all applied identically and logged, never silent):
  R1  Leading/trailing whitespace and tab characters are stripped from every token
      (the UCI CKD ARFF is known to contain tokens such as '\tno' and 'ckd\t').
  R2  Missing-value markers: '?', '' (after R1), 'NA', 'null', 'nan' (case-insensitive)
      become NaN. Zero is never treated as missing.
  R3  A data row with more fields than declared attributes is accepted only if
      removing *empty* tokens yields exactly the declared count; the row number and
      raw text are logged. Any other malformed row is NOT repaired: it is reported
      and parsing fails loudly (blocker for human review).
  R4  No rows or columns are dropped by the parser. Duplicates are reported by the
      audit, not removed.
Target encodings (positive class = disease present = 1) are documented per dataset.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MISSING = {"?", "", "na", "null", "nan"}


@dataclass
class DatasetSpec:
    key: str
    uci_id: int
    name: str
    landing: str
    download: str
    expected_rows: int
    target: str
    positive_label: str
    target_rule: str
    feature_types: dict
    file_glob: list
    leakage_notes: dict = field(default_factory=dict)
    role: str = "candidate"


def _tok(x: str):
    t = x.strip().strip("\t").strip()
    return np.nan if t.lower() in MISSING else t


CKD_NUMERIC = ["age", "bp", "bgr", "bu", "sc", "sod", "pot", "hemo", "pcv", "wc", "rc"]
CKD_NOMINAL = ["sg", "al", "su", "rbc", "pc", "pcc", "ba", "htn", "dm", "cad", "appet", "pe", "ane"]
CLEV_COLS = ["age", "sex", "cp", "trestbps", "chol", "fbs", "restecg", "thalach", "exang",
             "oldpeak", "slope", "ca", "thal", "num"]
CLEV_NUMERIC = ["age", "trestbps", "chol", "thalach", "oldpeak", "ca"]
CLEV_NOMINAL = ["sex", "cp", "fbs", "restecg", "exang", "slope", "thal"]

SPECS = {
    "ckd_uci_336": DatasetSpec(
        "ckd_uci_336", 336, "Chronic Kidney Disease",
        "https://archive.ics.uci.edu/dataset/336/chronic+kidney+disease",
        "https://archive.ics.uci.edu/static/public/336/chronic+kidney+disease.zip",
        400, "class", "ckd", "ckd -> 1, notckd -> 0",
        {**{c: "numeric" for c in CKD_NUMERIC}, **{c: "categorical" for c in CKD_NOMINAL}},
        ["*full*.arff", "*.arff"],
        leakage_notes={
            "sc": "serum creatinine: direct input to eGFR-based CKD definitions -> possible target proxy",
            "bu": "blood urea: kidney-function marker closely tied to diagnosis",
            "al": "albuminuria is a CKD diagnostic criterion -> possible target proxy",
            "sg": "urine specific gravity: kidney concentrating ability, diagnosis-related",
            "hemo": "anaemia is a CKD consequence (reverse direction)",
            "pcv": "correlated with hemo; consequence of CKD",
            "rc": "red cell count; consequence of CKD",
        }),
    "cleveland_uci_45": DatasetSpec(
        "cleveland_uci_45", 45, "Heart Disease (Cleveland processed)",
        "https://archive.ics.uci.edu/dataset/45/heart+disease",
        "https://archive.ics.uci.edu/static/public/45/heart+disease.zip",
        303, "num", "1-4", "num in {1,2,3,4} -> 1 (presence), 0 -> 0 (absence); per UCI page",
        {**{c: "numeric" for c in CLEV_NUMERIC}, **{c: "categorical" for c in CLEV_NOMINAL}},
        ["processed.cleveland.data"],
        leakage_notes={
            "thal": "thallium scan result: obtained during diagnostic work-up (timing relative to prediction)",
            "ca": "number of vessels by fluoroscopy: diagnostic procedure close to angiographic target",
        }),
    "early_diabetes_uci_529": DatasetSpec(
        "early_diabetes_uci_529", 529, "Early Stage Diabetes Risk Prediction",
        "https://archive.ics.uci.edu/dataset/529/early+stage+diabetes+risk+prediction",
        "https://archive.ics.uci.edu/static/public/529/early+stage+diabetes+risk+prediction+dataset.zip",
        520, "class", "Positive", "Positive -> 1, Negative -> 0",
        {},  # filled from header: Age numeric, all others categorical
        ["diabetes_data_upload.csv", "*.csv"],
        leakage_notes={"Polyuria": "symptom; classic diabetes symptom (not a proxy, but strong)",
                       "Polydipsia": "symptom; classic diabetes symptom"}),
    "ckd_risk_factor_uci_857": DatasetSpec(
        "ckd_risk_factor_uci_857", 857, "CKD Risk Factor (reserve)",
        "https://archive.ics.uci.edu/dataset/857/ckd+risk+factor",
        "https://archive.ics.uci.edu/static/public/857/risk+factor+prediction+of+chronic+kidney+disease.zip",
        200, "", "", "reserve: audit 'stage'/'affected' fields before any use", {}, ["*.csv", "*.arff"],
        role="reserve"),
}


def parse_arff(text: str):
    """Minimal ARFF reader honouring rules R1-R3. Returns (DataFrame of raw string
    tokens with NaN for missing, attribute names, log list)."""
    names, data_lines, in_data, log = [], [], False, []
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        if not in_data:
            m = re.match(r"@attribute\s+'?([^'\s]+)'?\s+(.*)", s, flags=re.I)
            if m:
                names.append(m.group(1))
            elif s.lower().startswith("@data"):
                in_data = True
        else:
            data_lines.append((i, line))
    rows = []
    for i, line in data_lines:
        toks = line.split(",")
        if len(toks) != len(names):
            nonempty = [t for t in toks if t.strip() != ""]
            if len(toks) > len(names) and len(nonempty) == len(names):
                log.append({"rule": "R3", "line": i, "raw": line, "fields": len(toks)})
                toks = nonempty
            else:
                raise ValueError(f"Malformed ARFF row at line {i} ({len(toks)} fields, "
                                 f"expected {len(names)}): {line!r}")
        rows.append([_tok(t) for t in toks])
    return pd.DataFrame(rows, columns=names), names, log


def raw_token_variants(text_rows: pd.DataFrame) -> dict:
    return {c: sorted(map(repr, text_rows[c].dropna().unique()))[:50] for c in text_rows.columns}


def load(spec_key: str, file_path) -> tuple[pd.DataFrame, np.ndarray, dict, dict]:
    """Returns X (features, typed), y (0/1), feature_types, parse_log."""
    spec = SPECS[spec_key]
    raw = open(file_path, "rb").read().decode("utf-8", errors="strict")
    plog = {"rules_applied": [], "file": str(file_path)}
    if spec_key == "ckd_uci_336":
        df, names, r3 = parse_arff(raw)
        plog["rules_applied"] += r3
        alias = {"wbcc": "wc", "rbcc": "rc"}   # ARFF header names vs UCI variable table
        ren = {a: b for a, b in alias.items() if a in df.columns}
        if ren:
            df = df.rename(columns=ren)
            plog["rules_applied"].append({"rule": "column alias (documented)", "renamed": ren})
        expected = set(spec.feature_types) | {spec.target}
        if set(df.columns) != expected:
            raise ValueError(f"CKD columns differ from registry: extra={set(df.columns)-expected}, "
                             f"missing={expected-set(df.columns)}")
        ftypes = dict(spec.feature_types)
        y_raw = df.pop(spec.target)
    elif spec_key == "cleveland_uci_45":
        rows = []
        for i, line in enumerate(raw.splitlines(), 1):
            if not line.strip():
                continue
            toks = line.split(",")
            if len(toks) != 14:
                raise ValueError(f"Malformed Cleveland row {i}: {line!r}")
            rows.append([_tok(t) for t in toks])
        df = pd.DataFrame(rows, columns=CLEV_COLS)
        ftypes = dict(spec.feature_types)
        y_raw = df.pop("num")
    elif spec_key == "early_diabetes_uci_529":
        df = pd.read_csv(io.StringIO(raw), dtype=str, keep_default_na=False)
        df = df.apply(lambda c: c.map(_tok))
        y_raw = df.pop("class")
        ftypes = {c: ("numeric" if c.lower() == "age" else "categorical") for c in df.columns}
    else:
        raise NotImplementedError(f"{spec_key}: reserve dataset; audit before writing a parser")

    for c, t in ftypes.items():
        if t == "numeric":
            num = pd.to_numeric(df[c], errors="coerce")
            bad = df[c].notna() & num.isna()
            if bad.any():
                plog["rules_applied"].append({"rule": "non-numeric token in numeric column (kept as NaN, logged)",
                                              "column": c, "values": sorted(df.loc[bad, c].unique().tolist())})
            df[c] = num
        else:
            df[c] = df[c].astype("object")
    if spec_key == "cleveland_uci_45":
        num = pd.to_numeric(y_raw, errors="raise")
        y = (num > 0).astype(int).to_numpy()
        plog["target_raw_counts"] = num.value_counts().sort_index().to_dict()
    else:
        labs = y_raw.astype(str)
        unexpected = set(labs.unique()) - {spec.positive_label, {"ckd_uci_336": "notckd",
                                                                "early_diabetes_uci_529": "Negative"}[spec_key]}
        if unexpected:
            raise ValueError(f"Unexpected target labels {unexpected} in {spec_key}")
        y = (labs == spec.positive_label).astype(int).to_numpy()
        plog["target_raw_counts"] = labs.value_counts().to_dict()
    return df.reset_index(drop=True), y, ftypes, plog
