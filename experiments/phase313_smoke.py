from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_experiments import load_dataset
from src.evaluation.nested_cv import run_outer_fold_protocol
from src.splits import cleveland_outer_splits, diabetes_outer_splits, partition_fingerprint
from src.splits import diabetes_predictor_groups


def diabetes_smoke():
    X, y, ft = load_dataset("early_diabetes_uci_529", False)
    splits = diabetes_outer_splits(X, y, 5, 2, 2026)
    rep, fold, tr, te = splits[0]
    return X, y, ft, rep, fold, tr, te


def cleveland_smoke():
    X, y, ft = load_dataset("cleveland_uci_45", False)
    splits = cleveland_outer_splits(y, 5, 2, 2026)
    rep, fold, tr, te = splits[0]
    return X, y, ft, rep, fold, tr, te


def main():
    cfg = dict(
        global_seed=2026,
        inner_splits=2,
        fitness_splits=2,
        fitness_n_estimators=300,
        inner_validation_rf_trees=300,
        final_rf_trees=300,
        optimizers=["bpso", "bgwo", "bga"],
        alpha_primary=0.95,
        optimizer_runs=1,
        budget=6,
        pop=4,
    )
    evidence = {
        "phase": "3.13",
        "category": "minimal_real_data_smoke",
        "diagnostic_deviations": {
            "inner_splits": "2 instead of 3",
            "fitness_splits": "2 instead of 3",
            "optimizer_runs": "1 instead of 3",
            "candidate_request_budget": "6 instead of 300",
            "population": "4 instead of 20",
            "scope": "one outer split per dataset instead of 5x2",
        },
        "rf_config": {"fitness": 300, "inner_validation": 300, "final": 300},
        "units": [],
    }

    for ds, factory in (
        ("early_diabetes_uci_529", diabetes_smoke),
        ("cleveland_uci_45", cleveland_smoke),
    ):
        X, y, ft, rep, fold, tr, te = factory()
        started = time.perf_counter()
        try:
            result = run_outer_fold_protocol(
                ds, X, y, ft, rep, fold, tr, te, cfg, log=lambda _m: None)
            methods = sorted({m["method"] for m in result["metrics"]})
            group_checks = None
            if ds == "early_diabetes_uci_529":
                groups = diabetes_predictor_groups(X)
                manifest_checks = []
                for manifest in result["split_manifests"]:
                    train_ids = manifest.get("train_row_identifiers")
                    validation_ids = (manifest.get("validation_row_identifiers")
                                      or manifest.get("test_row_identifiers"))
                    if train_ids is not None and validation_ids is not None:
                        train_groups = set(groups[np.asarray(train_ids, dtype=int)].tolist())
                        validation_groups = set(groups[np.asarray(validation_ids, dtype=int)].tolist())
                        manifest_checks.append({
                            "role": manifest["partition_role"],
                            "inner_fold": manifest.get("inner_fold"),
                            "fitness_fold": manifest.get("fitness_fold"),
                            "train_group_count": len(train_groups),
                            "validation_group_count": len(validation_groups),
                            "group_overlap": len(train_groups & validation_groups),
                        })
                group_checks = {
                    "outer_train_groups": len(set(groups[tr].tolist())),
                    "outer_test_groups": len(set(groups[te].tolist())),
                    "outer_group_overlap": len(set(groups[tr].tolist()) & set(groups[te].tolist())),
                    "manifest_checks": manifest_checks,
                }
            evidence["units"].append({
                "dataset": ds,
                "status": "complete",
                "repeat": rep,
                "fold": fold,
                "train_rows": len(tr),
                "test_rows": len(te),
                "train_hash": partition_fingerprint(tr),
                "test_hash": partition_fingerprint(te),
                "methods": methods,
                "rf_config": {
                    "fitness": cfg["fitness_n_estimators"],
                    "inner_validation": cfg["inner_validation_rf_trees"],
                    "final": cfg["final_rf_trees"],
                },
                "optimizer_runs": result["optimizer_runs"],
                "selections": result["selections"],
                "split_manifests": result["split_manifests"],
                "diabetes_group_checks": group_checks,
                "inner_mi_eligibility": result.get("inner_mi_eligibility"),
                "outer_fitness_mi_eligibility": result.get("outer_fitness_mi_eligibility"),
                "outer_mi_mask": result.get("outer_mi_mask"),
                "finalization_status": result["finalization_status"],
                "outer_test_access": result["outer_test_access"],
                "metric_availability": {
                    m["method"]: sorted(k for k in (
                        "mcc", "f1", "sensitivity", "specificity", "precision",
                        "roc_auc", "average_precision") if k in m)
                    for m in result["metrics"]
                },
                "runtime_s": time.perf_counter() - started,
                "reason": "",
            })
        except Exception as exc:
            evidence["units"].append({
                "dataset": ds,
                "status": "failed",
                "repeat": rep,
                "fold": fold,
                "train_rows": len(tr),
                "test_rows": len(te),
                "runtime_s": time.perf_counter() - started,
                "reason": f"{type(exc).__name__}: {exc}",
            })

    out = ROOT / "experiments" / "phase313_smoke_evidence.json"
    out.write_text(json.dumps(evidence, indent=2, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
    print(out)


if __name__ == "__main__":
    main()
