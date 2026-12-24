from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
import tracemalloc
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_experiments import load_dataset
from src.evaluation.nested_cv import run_outer_fold_protocol
from src.preflight import (cleveland_official_preflight, cleveland_nested_preflight,
                           diabetes_nested_preflight)
from src.splits import cleveland_outer_splits, diabetes_outer_splits

METHODS = ["ALL", "MI", "BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"]
CLEVELAND_SHA256 = "a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    run_id = datetime.now().strftime("pilot_%Y%m%d_%H%M%S")
    out = ROOT / "experiments" / "pilot_runs" / run_id
    out.mkdir(parents=True, exist_ok=False)

    production = yaml.safe_load((ROOT / "configs" / "protocol_config.yaml").read_text())
    pilot_cfg = {
        "global_seed": production["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "alpha_primary": 0.95,
        "optimizer_runs": 1,
        "budget": 20,
        "pop": 20,
    }
    pilot_cfg_hash = hashlib.sha256(
        json.dumps(pilot_cfg, sort_keys=True).encode()).hexdigest()
    (out / "pilot_config.json").write_text(json.dumps({
        "pilot": True,
        "label": "PILOT - NOT FOR FINAL RESEARCH ANALYSIS",
        "run_id": run_id,
        "config": pilot_cfg,
        "config_hash": pilot_cfg_hash,
    }, indent=2))

    diabetes_path = ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv"
    cleveland_path = ROOT / "data" / "raw" / "Heart_Disease" / "processed.cleveland.data"
    hashes = {
        "early_diabetes_uci_529": sha256(diabetes_path),
        "cleveland_uci_45": sha256(cleveland_path),
    }
    integrity = {
        "early_diabetes_uci_529": {
            "path": str(diabetes_path),
            "sha256": hashes["early_diabetes_uci_529"],
            "expected_hash": "7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137",
        },
        "cleveland_uci_45": {
            "path": str(cleveland_path),
            "sha256": hashes["cleveland_uci_45"],
            "expected_hash": CLEVELAND_SHA256,
        },
        "cleveland_official_provenance_confirmed": False,
    }
    if hashes["cleveland_uci_45"].lower() != CLEVELAND_SHA256:
        raise SystemExit("Cleveland checksum mismatch; pilot stopped")

    raw_diabetes = pd.read_csv(diabetes_path)
    diabetes_preflight = diabetes_nested_preflight(
        raw_diabetes, "class", [c for c in raw_diabetes.columns if c != "class"],
        outer_splits=5, inner_splits=3, fitness_splits=3)
    cleveland_preflight = cleveland_official_preflight(cleveland_path)
    cleveland_split_preflight = cleveland_nested_preflight(
        cleveland_path, outer_splits=5, outer_repeats=2, inner_splits=3,
        fitness_splits=3, global_seed=production["global_seed"])
    (out / "preflight.json").write_text(json.dumps({
        "integrity": integrity,
        "diabetes": diabetes_preflight.details,
        "diabetes_feasible": diabetes_preflight.feasible,
        "cleveland": cleveland_preflight,
        "cleveland_feasible": cleveland_split_preflight.feasible,
        "cleveland_split_details": cleveland_split_preflight.details,
    }, indent=2, default=str))
    if not diabetes_preflight.feasible:
        raise SystemExit("Diabetes preflight infeasible; pilot stopped")
    if not cleveland_split_preflight.feasible:
        raise SystemExit("Cleveland split preflight infeasible; pilot stopped")

    units = []
    started_total = time.perf_counter()
    tracemalloc.start()
    dataset_times = {}
    try:
        for dataset in ("early_diabetes_uci_529", "cleveland_uci_45"):
            dataset_started = time.perf_counter()
            X, y, ftypes = load_dataset(dataset, False)
            if dataset == "early_diabetes_uci_529":
                rep, fold, tr, te = diabetes_outer_splits(
                    X, y, 5, 2, production["validation"]["outer_seed"])[0]
            else:
                rep, fold, tr, te = cleveland_outer_splits(
                    y, 5, 2, production["validation"]["outer_seed"])[0]
            try:
                result = run_outer_fold_protocol(
                    dataset, X, y, ftypes, rep, fold, tr, te,
                    pilot_cfg, log=lambda _m: None)
                result["_pilot"] = "PILOT - NOT FOR FINAL RESEARCH ANALYSIS"
                result["dataset_hash"] = hashes[dataset]
                result["pilot_config_hash"] = pilot_cfg_hash
                (out / f"{dataset}_r{rep}_f{fold}.json").write_text(
                    json.dumps(result, indent=2, default=lambda o:
                               o.tolist() if hasattr(o, "tolist") else str(o)))
                metrics = {m["method"]: m for m in result["metrics"]
                           if m.get("run") == "final"}
                selections = {s["method"]: s.get("selected", [])
                              for s in result["selections"] if s.get("run") == "final"}
                for method in METHODS:
                    metric = metrics.get(method)
                    units.append({
                        "dataset": dataset,
                        "method": method,
                        "status": "complete" if metric is not None else "missing",
                        "mcc": metric.get("mcc") if metric is not None else None,
                        "runtime_s": result.get("fold_runtime_s"),
                        "selected_features": selections.get(method, []),
                    })
            except Exception as exc:
                (out / f"{dataset}_r{rep}_f{fold}_failure.json").write_text(json.dumps({
                    "status": "failed",
                    "dataset": dataset,
                    "repeat": rep,
                    "fold": fold,
                    "error": f"{type(exc).__name__}: {exc}",
                    "pilot": "PILOT - NOT FOR FINAL RESEARCH ANALYSIS",
                }, indent=2))
                for method in METHODS:
                    units.append({
                        "dataset": dataset, "method": method, "status": "failed",
                        "mcc": None, "runtime_s": None, "selected_features": [],
                    })
            dataset_times[dataset] = time.perf_counter() - dataset_started
    finally:
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    environment = {
        "platform": platform.platform(),
        "python": sys.version,
    }
    (out / "environment.json").write_text(json.dumps(environment, indent=2))
    (out / "units.json").write_text(json.dumps({
        "pilot": "PILOT - NOT FOR FINAL RESEARCH ANALYSIS",
        "units": units,
        "dataset_runtime_s": dataset_times,
        "total_runtime_s": time.perf_counter() - started_total,
        "peak_traced_memory_bytes": peak,
    }, indent=2))
    print(out)


if __name__ == "__main__":
    main()
