from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import sys
import time
import tracemalloc
from datetime import datetime
from pathlib import Path

import psutil
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_experiments import load_dataset
from src.evaluation.nested_cv import derive_seed, run_outer_fold_protocol
from src.preflight import diabetes_nested_preflight
from src.splits import diabetes_outer_splits


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, value) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, default=str))
    os.replace(tmp, path)


def memory_mb() -> float | None:
    try:
        return float(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024))
    except Exception:
        return None


def main() -> int:
    run_id = datetime.now().strftime("pilot_diagnostic_%Y%m%d_%H%M%S")
    out = ROOT / "experiments" / "pilot_runs" / run_id
    out.mkdir(parents=True, exist_ok=False)

    production = yaml.safe_load((ROOT / "configs" / "protocol_config.yaml").read_text())
    pilot_cfg = {
        "global_seed": production["global_seed"],
        "methods": ["ALL"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": [],
        "alpha_primary": 0.95,
        "optimizer_runs": 1,
        "budget": 20,
        "pop": 20,
    }
    cfg_hash = hashlib.sha256(
        json.dumps(pilot_cfg, sort_keys=True).encode()).hexdigest()
    metadata = {
        "run_id": run_id,
        "pilot": True,
        "label": "PILOT - NOT FOR FINAL RESEARCH ANALYSIS",
        "dataset": "early_diabetes_uci_529",
        "method": "ALL",
        "outer_splits_requested": 1,
        "status": "RUNNING",
        "config": pilot_cfg,
        "config_hash": cfg_hash,
        "random_seeds": {
            "global_seed": production["global_seed"],
            "protocol_inner": derive_seed(production["global_seed"], "early_diabetes_uci_529", 0, 0, "protocol_inner"),
            "protocol_mi": derive_seed(production["global_seed"], "early_diabetes_uci_529", 0, 0, "protocol_mi"),
            "final_protocol_ALL": derive_seed(production["global_seed"], "early_diabetes_uci_529", 0, 0, "final_protocol", "ALL"),
        },
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "production_config_unchanged": True,
    }
    atomic_json(out / "run_metadata.json", metadata)

    dataset_path = ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv"
    dataset_hash = sha256(dataset_path)
    atomic_json(out / "dataset_integrity.json", {
        "dataset": "early_diabetes_uci_529",
        "path": str(dataset_path),
        "sha256": dataset_hash,
        "expected_hash": "7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137",
    })

    progress_path = out / "progress.jsonl"
    checkpoint = {
        "run_id": run_id,
        "dataset": "Early Stage Diabetes",
        "method": "ALL",
        "outer_fold": "1/1",
        "status": "RUNNING",
        "last_completed_stage": None,
        "completed_stages": [],
    }

    def write_checkpoint() -> None:
        checkpoint["memory_rss_mb"] = memory_mb()
        checkpoint["updated_at"] = datetime.now().isoformat(timespec="seconds")
        atomic_json(out / "pilot_checkpoint.json", checkpoint)

    write_checkpoint()

    def progress(message: str) -> None:
        now = datetime.now().isoformat(timespec="milliseconds")
        record = {
            "timestamp": now,
            "run_id": run_id,
            "dataset": "Early Stage Diabetes",
            "method": "ALL",
            "outer_fold": "1/1",
            "text": message,
            "memory_rss_mb": memory_mb(),
        }
        stage_match = re.search(r"Stage:\s*([^|]+)", message)
        status_match = re.search(r"Status:\s*(\w+)", message)
        elapsed_match = re.search(r"Elapsed:\s*([\d.]+)", message)
        if stage_match:
            stage = stage_match.group(1).strip()
            record["stage"] = stage
            checkpoint["current_stage"] = stage
            if status_match:
                record["status"] = status_match.group(1)
                checkpoint["status"] = record["status"]
            if elapsed_match:
                record["elapsed_s"] = float(elapsed_match.group(1))
            if status_match and status_match.group(1) == "COMPLETED":
                checkpoint["last_completed_stage"] = stage
                if stage not in checkpoint["completed_stages"]:
                    checkpoint["completed_stages"].append(stage)
        with progress_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, default=str) + "\n")
            stream.flush()
        write_checkpoint()

    X, y, ftypes = (None, None, None)
    tracemalloc.start()
    started = time.perf_counter()
    try:
        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Data loading | Status: RUNNING")
        X, y, ftypes = load_dataset("early_diabetes_uci_529", False)
        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Data loading | Status: COMPLETED")

        raw = __import__("pandas").read_csv(dataset_path)
        preflight = diabetes_nested_preflight(
            raw, "class", [c for c in raw.columns if c != "class"],
            outer_splits=5, inner_splits=3, fitness_splits=3)
        atomic_json(out / "preflight.json", {
            "feasible": preflight.feasible,
            "details": preflight.details,
        })
        if not preflight.feasible:
            raise RuntimeError("Diabetes preflight infeasible")

        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Outer split generation | Status: RUNNING")
        splits = diabetes_outer_splits(
            X, y, 5, 1, production["validation"]["outer_seed"])
        rep, fold, tr, te = splits[0]
        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Outer split generation | Status: COMPLETED")

        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Integrated outer-fold execution | Status: RUNNING")
        result = run_outer_fold_protocol(
            "early_diabetes_uci_529", X, y, ftypes, rep, fold, tr, te,
            pilot_cfg, log=progress)
        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Integrated outer-fold execution | Status: COMPLETED")

        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Result serialization | Status: RUNNING")
        result["_pilot"] = "PILOT - NOT FOR FINAL RESEARCH ANALYSIS"
        result["dataset_hash"] = dataset_hash
        result["pilot_config_hash"] = cfg_hash
        result["complete"] = True
        atomic_json(out / "early_diabetes_uci_529_result.json", result)
        progress("[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Result serialization | Status: COMPLETED")

        atomic_json(out / "units.json", {
            "units": [{
                "dataset": "early_diabetes_uci_529",
                "method": "ALL",
                "status": "complete",
                "complete": True,
            }],
        })
        metadata["status"] = "COMPLETE"
        metadata["finished_at"] = datetime.now().isoformat(timespec="seconds")
        metadata["runtime_s"] = time.perf_counter() - started
        atomic_json(out / "run_metadata.json", metadata)
        checkpoint["status"] = "COMPLETE"
        checkpoint["last_completed_stage"] = "Result serialization"
        write_checkpoint()
        print(out)
        return 0
    except KeyboardInterrupt:
        status = "INTERRUPTED"
        error = "KeyboardInterrupt"
    except BaseException as exc:
        status = "FAILED"
        error = f"{type(exc).__name__}: {exc}"

    progress(f"[PILOT] Dataset: Early Stage Diabetes | Outer fold: 1/1 | Method: ALL | Stage: Interruption handling | Status: {status}")
    atomic_json(out / "interruption.json", {
        "status": status,
        "error": error,
        "last_completed_stage": checkpoint.get("last_completed_stage"),
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    })
    atomic_json(out / "units.json", {
        "units": [{
            "dataset": "early_diabetes_uci_529",
            "method": "ALL",
            "status": "incomplete" if status == "INTERRUPTED" else "failed",
            "complete": False,
        }],
    })
    metadata["status"] = status
    metadata["finished_at"] = datetime.now().isoformat(timespec="seconds")
    metadata["runtime_s"] = time.perf_counter() - started
    metadata["error"] = error
    atomic_json(out / "run_metadata.json", metadata)
    checkpoint["status"] = status
    write_checkpoint()
    print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
