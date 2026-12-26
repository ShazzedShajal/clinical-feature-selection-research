from __future__ import annotations

import json
import os
import platform
import time
from datetime import datetime
from pathlib import Path

import psutil
import numpy as np
import sklearn
from sklearn.datasets import make_classification
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import matthews_corrcoef
from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    run_id = datetime.now().strftime("phase4_rf_parallelism_%Y%m%d_%H%M%S")
    out = ROOT / "experiments" / "pilot_runs" / run_id
    out.mkdir(parents=True, exist_ok=False)

    seed = 424242
    n_samples = 600
    n_features = 40
    n_estimators = 300
    feature_mask = np.ones(n_features, dtype=bool)
    feature_mask[20:] = False

    X, y = make_classification(
        n_samples=n_samples,
        n_features=n_features,
        n_informative=20,
        n_redundant=8,
        n_repeated=2,
        class_sep=1.0,
        flip_y=0.03,
        random_state=seed,
    )
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=seed, stratify=y)
    X_train = X_train[:, feature_mask]
    X_test = X_test[:, feature_mask]

    results = []
    predictions = {}
    process = psutil.Process(os.getpid())
    for n_jobs in (1, 2):
        rss_before = process.memory_info().rss
        cpu_before = process.cpu_times()
        wall_start = time.perf_counter()
        clf = RandomForestClassifier(
            n_estimators=n_estimators,
            random_state=seed,
            n_jobs=n_jobs,
            max_features="sqrt",
            min_samples_leaf=1,
            class_weight=None,
        )
        clf.fit(X_train, y_train)
        pred = clf.predict(X_test)
        wall_seconds = time.perf_counter() - wall_start
        cpu_after = process.cpu_times()
        rss_after = process.memory_info().rss
        mcc = float(matthews_corrcoef(y_test, pred))
        predictions[str(n_jobs)] = pred.tolist()
        results.append({
            "n_jobs": n_jobs,
            "wall_seconds": wall_seconds,
            "cpu_user_seconds": cpu_after.user - cpu_before.user,
            "cpu_system_seconds": cpu_after.system - cpu_before.system,
            "rss_before_mb": rss_before / (1024 * 1024),
            "rss_after_mb": rss_after / (1024 * 1024),
            "rss_delta_mb": (rss_after - rss_before) / (1024 * 1024),
            "mcc": mcc,
            "prediction_count": int(len(pred)),
        })

    pred_equal = predictions["1"] == predictions["2"]
    mcc_equal = results[0]["mcc"] == results[1]["mcc"]
    record = {
        "run_id": run_id,
        "scope": "bounded synthetic RF parallelism benchmark",
        "production_protocol_not_run": True,
        "nested_parallelism": False,
        "fixed_seed": seed,
        "train_test_split_seed": seed,
        "data": {
            "n_samples": n_samples,
            "n_features_full": n_features,
            "n_features_selected": int(feature_mask.sum()),
            "selected_feature_indices": np.flatnonzero(feature_mask).tolist(),
        },
        "rf": {
            "n_estimators": n_estimators,
            "random_state": seed,
            "max_features": "sqrt",
            "min_samples_leaf": 1,
            "class_weight": None,
            "n_jobs_values": [1, 2],
        },
        "environment": {
            "python": platform.python_version(),
            "sklearn": sklearn.__version__,
            "platform": platform.platform(),
            "logical_cpu_count": os.cpu_count(),
        },
        "results": results,
        "prediction_exact_equality": pred_equal,
        "mcc_exact_equality": mcc_equal,
    }
    (out / "benchmark.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
