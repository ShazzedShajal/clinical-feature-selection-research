"""Final-evaluation classifiers (fixed hyperparameters, no tuning; see protocol).

The generic RF default is 300 trees for legacy callers. The compact Diabetes
runner passes its authoritative YAML tree count explicitly at every stage.
"""
from __future__ import annotations

from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier

FINAL_SETTINGS = {
    "random_forest": dict(n_estimators=300, max_features="sqrt", min_samples_leaf=1,
                          class_weight=None, n_jobs=1),
    "xgboost": dict(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8,
                    colsample_bytree=0.8, reg_lambda=1.0, objective="binary:logistic",
                    eval_metric="logloss", tree_method="hist", n_jobs=1, verbosity=0),
}


def make_final(name: str, seed: int, n_estimators: int | None = None):
    if name == "random_forest":
        settings = dict(FINAL_SETTINGS[name])
        if n_estimators is not None:
            settings["n_estimators"] = int(n_estimators)
        return RandomForestClassifier(random_state=seed, **settings)
    if name == "xgboost":
        return XGBClassifier(random_state=seed, **FINAL_SETTINGS[name])
    raise KeyError(name)
