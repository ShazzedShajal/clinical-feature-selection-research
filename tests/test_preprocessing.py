import numpy as np, pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder
from src.data.synthetic import make_mixed
from src.preprocessing.fold_safe import fit_transform_fold

def _ct(ftypes, cols):
    num = [c for c in cols if ftypes[c] == "numeric"]; cat = [c for c in cols if ftypes[c] != "numeric"]
    return ColumnTransformer([("n", SimpleImputer(strategy="median"), num),
        ("c", make_pipeline(SimpleImputer(strategy="most_frequent"),
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False)), cat)])

def test_matches_sklearn_and_subset_equivalence():
    X, y, ft = make_mixed(n=200, seed=1)
    X = X.astype({c: object for c in X.columns if ft[c] != "numeric"})
    tr, te = X.iloc[:150].reset_index(drop=True), X.iloc[150:].reset_index(drop=True)
    fm = fit_transform_fold(tr, te, ft)
    rng = np.random.default_rng(0)
    for _ in range(10):
        mask = rng.random(len(X.columns)) < 0.5; mask[0] = True
        cols = [c for c, b in zip(X.columns, mask) if b]
        ref = _ct(ft, cols).fit(tr[cols])
        a_ref, b_ref = ref.transform(tr[cols]), ref.transform(te[cols])
        a, b = fm.subset(mask)
        # same multiset of columns (ordering differs: CT groups numeric first)
        num_cols = [c for c in cols if ft[c] == "numeric"]; cat_cols = [c for c in cols if ft[c] != "numeric"]
        order = [fm.cols(np.isin(X.columns, [c])) for c in num_cols + cat_cols]
        perm = np.concatenate(order)
        np.testing.assert_allclose(fm.X_train[:, perm], a_ref)
        np.testing.assert_allclose(fm.X_test[:, perm], b_ref)

def test_test_rows_do_not_affect_fitted_state():
    X, y, ft = make_mixed(n=200, seed=2)
    tr, te = X.iloc[:150].reset_index(drop=True), X.iloc[150:].reset_index(drop=True)
    fm1 = fit_transform_fold(tr, te, ft)
    te2 = te.copy()
    for c in te2.columns:
        te2[c] = 1e6 if ft[c] == "numeric" else "UNSEEN"
    fm2 = fit_transform_fold(tr, te2, ft)
    np.testing.assert_array_equal(fm1.X_train, fm2.X_train)
    assert fm1.fitted_state == fm2.fitted_state
    # unseen categories -> all-zero one-hot block
    j = list(X.columns).index("cat0")
    assert fm2.X_test[:, fm2.groups[j]].sum() == 0
