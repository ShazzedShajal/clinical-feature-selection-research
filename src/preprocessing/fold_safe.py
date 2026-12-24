"""Fold-safe, column-wise preprocessing.

Every transformer used here is *column-wise*: its fitted state for an original
predictor depends only on that predictor's training values (median imputation,
most-frequent imputation, one-hot categories). Therefore

    preprocess(X_train[:, S]) == preprocess(X_train)[:, cols(S)]

for any subset S of original predictors. We exploit this to preprocess a fold
once and slice columns during the wrapper search. The equivalence is verified
against an sklearn ColumnTransformer in tests/test_preprocessing.py.

All state is fitted on the training partition passed in; the held-out partition
is only transformed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class FoldMatrices:
    X_train: np.ndarray
    X_test: np.ndarray
    # groups[j] = list of encoded column indices belonging to original predictor j
    groups: list[list[int]]
    encoded_names: list[str]
    original_names: list[str]
    fitted_state: dict = field(default_factory=dict)

    def cols(self, mask) -> np.ndarray:
        idx = np.flatnonzero(np.asarray(mask, dtype=bool))
        if len(idx) == 0:
            return np.array([], dtype=int)
        return np.concatenate([self.groups[j] for j in idx]).astype(int)

    def subset(self, mask):
        c = self.cols(mask)
        return self.X_train[:, c], self.X_test[:, c]


def _is_missing(s: pd.Series) -> np.ndarray:
    return s.isna().to_numpy()


def fit_transform_fold(X_train: pd.DataFrame, X_test: pd.DataFrame,
                       feature_types: dict[str, str]) -> FoldMatrices:
    """feature_types: name -> 'numeric' | 'categorical' (nominal/binary/ordinal-as-category).

    numeric: median imputation (training median). No scaling (tree models only).
    categorical: most-frequent imputation (training mode, ties -> lexicographically
    smallest), then one-hot with categories seen in training; unseen test levels
    map to all-zero (handle_unknown='ignore' semantics).
    """
    names = list(X_train.columns)
    tr_blocks, te_blocks, groups, enc_names, state = [], [], [], [], {}
    col = 0
    for name in names:
        ftype = feature_types[name]
        s_tr, s_te = X_train[name], X_test[name]
        if ftype == "numeric":
            v_tr = pd.to_numeric(s_tr, errors="coerce").to_numpy(dtype=float)
            v_te = pd.to_numeric(s_te, errors="coerce").to_numpy(dtype=float)
            med = np.nanmedian(v_tr) if np.isfinite(v_tr).any() else 0.0
            v_tr = np.where(np.isnan(v_tr), med, v_tr)
            v_te = np.where(np.isnan(v_te), med, v_te)
            tr_blocks.append(v_tr[:, None]); te_blocks.append(v_te[:, None])
            groups.append([col]); enc_names.append(name); col += 1
            state[name] = {"type": "numeric", "median": float(med)}
        elif ftype == "categorical":
            a_tr = s_tr.astype("object").where(~s_tr.isna(), None)
            a_te = s_te.astype("object").where(~s_te.isna(), None)
            vc = a_tr.dropna().astype(str).value_counts()
            if len(vc):
                top = vc.max()
                mode = sorted(vc[vc == top].index)[0]
            else:
                mode = "__missing__"
            f_tr = a_tr.astype(str).where(a_tr.notna(), mode).to_numpy()
            f_te = a_te.astype(str).where(a_te.notna(), mode).to_numpy()
            cats = sorted(set(f_tr))
            b_tr = np.stack([(f_tr == c).astype(float) for c in cats], axis=1)
            b_te = np.stack([(f_te == c).astype(float) for c in cats], axis=1)
            tr_blocks.append(b_tr); te_blocks.append(b_te)
            groups.append(list(range(col, col + len(cats))))
            enc_names.extend(f"{name}={c}" for c in cats); col += len(cats)
            state[name] = {"type": "categorical", "mode": mode, "categories": cats}
        else:
            raise ValueError(f"Unknown feature type {ftype!r} for {name}")
    return FoldMatrices(np.hstack(tr_blocks), np.hstack(te_blocks), groups,
                        enc_names, names, state)


def mi_matrix(X_train: pd.DataFrame, X_other: pd.DataFrame | None,
              feature_types: dict[str, str]):
    """Original-variable-level matrix for MI: numeric median-imputed; categorical
    mode-imputed and integer-coded by sorted training categories (unseen -> -1).
    Returns (Xtr, Xother_or_None, discrete_mask). Fitted on X_train only."""
    out_tr, out_ot, disc = [], [], []
    for name in X_train.columns:
        if feature_types[name] == "numeric":
            v = pd.to_numeric(X_train[name], errors="coerce").to_numpy(float)
            med = np.nanmedian(v) if np.isfinite(v).any() else 0.0
            out_tr.append(np.where(np.isnan(v), med, v)); disc.append(False)
            if X_other is not None:
                w = pd.to_numeric(X_other[name], errors="coerce").to_numpy(float)
                out_ot.append(np.where(np.isnan(w), med, w))
        else:
            a = X_train[name].astype("object")
            vc = a.dropna().astype(str).value_counts()
            mode = sorted(vc[vc == vc.max()].index)[0] if len(vc) else "__missing__"
            f = a.astype(str).where(a.notna(), mode)
            cats = {c: i for i, c in enumerate(sorted(set(f)))}
            out_tr.append(f.map(cats).to_numpy(float)); disc.append(True)
            if X_other is not None:
                b = X_other[name].astype("object")
                g = b.astype(str).where(b.notna(), mode)
                out_ot.append(g.map(cats).fillna(-1).to_numpy(float))
    Xtr = np.column_stack(out_tr)
    Xot = np.column_stack(out_ot) if X_other is not None else None
    return Xtr, Xot, np.array(disc)
