"""Isolated runner for the diabetes_compact_v1 nested-CV protocol."""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.evaluation.nested_cv import run_outer_fold_protocol
from src.execution.production_authorization import (
    FULL_EXPERIMENT_CONFIRMATION_PHRASE,
    ProductionAuthorization,
    authorize_compact_execution,
    issue_production_authorization,
)
from src.reporting.compact_aggregation import aggregate_compact_fold_payloads
from src.splits import diabetes_outer_splits
from src.validation.compact_protocol import (
    DATASET_ID,
    EXPERIMENT_ID,
    _atomic_json,
    build_run_manifest,
    load_compact_config,
    load_diabetes_dataset,
    predictor_group_ids,
    sha256_file,
    validate_compact_unit,
    validate_compact_run,
    write_manifest,
)
from src.validation.provenance import canonical_json_sha256


DEFAULT_CONFIG = ROOT / "configs" / "diabetes_compact_v1.yaml"
RUNS_ROOT = ROOT / "experiments" / "diabetes_compact_v1_runs"
def _protocol_settings(config: dict) -> dict:
    rf = config["models"]["random_forest"]
    feature_selection = config["feature_selection"]
    validation = config["validation"]
    return {
        "fitness_n_estimators": rf["fitness_cv_trees"],
        "inner_validation_rf_trees": rf["inner_validation_trees"],
        "final_rf_trees": rf["final_trees"],
        "optimizer_runs": feature_selection["optimizer_runs"],
        "candidate_budget": feature_selection["candidate_requests_per_run"],
        "population_size": feature_selection["population_size"],
        "fitness_splits": validation["fitness_splits"],
        "inner_splits": validation["inner_splits"],
        "exact_fit_cache": config["cache"]["exact_fit_model_cache"],
        "methods": list(config["methods"]),
        "optimizers": list(feature_selection["optimizers"]),
        "n_jobs": config["execution"]["n_jobs"],
    }


def _runtime_config(
    config: dict,
    effective_budget: int,
    execution_mode: str = "diagnostic",
) -> dict:
    settings = _protocol_settings(config)
    config_hash = canonical_json_sha256(config)
    return {
        "global_seed": config["global_seed"],
        "inner_splits": settings["inner_splits"],
        "fitness_splits": settings["fitness_splits"],
        "fitness_n_estimators": settings["fitness_n_estimators"],
        "inner_validation_rf_trees": settings["inner_validation_rf_trees"],
        "final_rf_trees": settings["final_rf_trees"],
        "optimizers": settings["optimizers"],
        "methods": settings["methods"],
        "alpha_primary": config["feature_selection"]["alpha"],
        "optimizer_runs": settings["optimizer_runs"],
        "budget": effective_budget,
        "pop": settings["population_size"],
        "exact_fit_cache": settings["exact_fit_cache"],
        "n_jobs": settings["n_jobs"],
        "compact_protocol_id": EXPERIMENT_ID,
        "compact_execution_mode": execution_mode,
        "runtime_context": {
            "compact_protocol_id": EXPERIMENT_ID,
            "compact_config_hash": config_hash,
            "dataset_sha256": config["experiment"]["dataset_sha256"],
        },
    }


def _render_shap_summary(shap_rows: list[dict], path: Path, diagnostic: bool) -> None:
    fig, axes = plt.subplots(2, 4, figsize=(18, 10), constrained_layout=True)
    for axis, row in zip(axes.flat, shap_rows):
        importance = row.get("mean_abs_shap", {})
        ordered = sorted(importance.items(), key=lambda item: (-item[1], item[0]))[:10]
        ordered.reverse()
        axis.barh([item[0] for item in ordered], [item[1] for item in ordered])
        axis.set_title(row["method"])
        axis.set_xlabel("Mean absolute SHAP value")
    title = "Mean absolute SHAP by method"
    if diagnostic:
        title += " — DIAGNOSTIC, NOT RESEARCH RESULTS"
    fig.suptitle(title)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _unit_payload(result: dict, fold: int, config_hash: str, dataset_hash: str,
                  diagnostic: bool, effective_budget: int,
                  protocol: dict) -> dict:
    for metric in result["metrics"]:
        metric["n_estimators"] = protocol["final_rf_trees"]
    result.update({
        "experiment": EXPERIMENT_ID,
        "dataset": DATASET_ID,
        "dataset_hash": dataset_hash,
        "configuration_hash": config_hash,
        "repeat": 0,
        "fold": fold,
        "status": "complete",
        "complete": True,
        "mode": "diagnostic" if diagnostic else "production",
        "research_result": not diagnostic,
        "alpha": 0.95,
        "protocol": dict(protocol),
        "effective_candidate_budget": effective_budget,
        "diagnostic_candidate_budget_override": (
            effective_budget if diagnostic else None
        ),
    })
    return result


def run(
    mode: str,
    config_path: Path = DEFAULT_CONFIG,
    *,
    authorization: ProductionAuthorization | None = None,
) -> dict:
    diagnostic = mode == "diagnostic"
    if mode not in {"diagnostic", "production"}:
        raise ValueError(f"Unsupported compact run mode: {mode}")

    config = load_compact_config(config_path)
    execution_permit = authorize_compact_execution(mode, config, authorization)
    dataset_path, X, y, feature_types, dataset_hash = load_diabetes_dataset(ROOT, config)
    if len(np.unique(predictor_group_ids(X))) != 251:
        raise ValueError("Verified Diabetes predictor-profile group count must equal 251")
    all_splits = diabetes_outer_splits(
        X, y, 5, 1, config["outer_seed"])
    if len(all_splits) != 5:
        raise ValueError(f"Compact outer split generator returned {len(all_splits)} folds")
    for repeat, fold, train, test in all_splits:
        groups = predictor_group_ids(X)
        if repeat != 0 or set(groups[train]) & set(groups[test]):
            raise ValueError(f"Outer group leakage detected in fold {fold}")

    RUNS_ROOT.mkdir(parents=True, exist_ok=True)
    lock_path = RUNS_ROOT / ".diabetes_compact_v1.lock"
    try:
        with lock_path.open("x", encoding="utf-8") as lock_stream:
            lock_stream.write(json.dumps({
                "pid": os.getpid(),
                "started_at_utc": datetime.now(timezone.utc).isoformat(),
            }))
            lock_stream.flush()
            os.fsync(lock_stream.fileno())
    except FileExistsError as exc:
        raise RuntimeError(
            f"Compact experiment lock exists at {lock_path}; do not remove it "
            "unless the owning process identity is verified."
        ) from exc

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ") + "_" + uuid.uuid4().hex[:8]
    output_dir = RUNS_ROOT / run_id
    manifest = None
    try:
        output_dir.mkdir(parents=False, exist_ok=False)
        config_hash = canonical_json_sha256(config)
        manifest = build_run_manifest(
            ROOT, config_path, config, dataset_hash, X, y, output_dir, run_id, mode)
        manifest["lifecycle"] = [
            {"status": "created"},
            {"status": "running", "at_utc": manifest["started_at_utc"]},
        ]
        manifest["effective_candidate_budget"] = 2 if diagnostic else 100
        manifest["diagnostic_scope"] = (
            "one real Diabetes outer fold; budget capped at 2 requests per optimizer run; "
            "outputs are isolated and not research results"
            if diagnostic else None
        )
        write_manifest(output_dir, manifest)
    except Exception:
        lock_path.unlink(missing_ok=True)
        raise

    try:
        folds = [0] if diagnostic else list(range(5))
        effective_budget = 2 if diagnostic else 100
        protocol = _protocol_settings(config)
        fold_payloads = []
        for fold in folds:
            matching = [item for item in all_splits
                        if item[0] == 0 and item[1] == fold]
            if len(matching) != 1:
                raise RuntimeError(f"Expected exactly one deterministic outer fold {fold}")
            repeat, _, train_indices, test_indices = matching[0]
            runtime_config = _runtime_config(
                config, effective_budget, execution_mode=mode)
            raw_result = run_outer_fold_protocol(
                DATASET_ID, X, y, feature_types, repeat, fold,
                np.asarray(train_indices, dtype=int),
                np.asarray(test_indices, dtype=int),
                runtime_config, log=lambda _message: None,
                production_permit=execution_permit,
            )
            result = _unit_payload(
                raw_result, fold, config_hash, dataset_hash, diagnostic,
                effective_budget, protocol)
            unit_reasons = validate_compact_unit(
                result, config, config_hash, dataset_hash, X, y,
                fold, "diagnostic" if diagnostic else "production",
                effective_budget)
            if unit_reasons:
                raise RuntimeError(
                    f"Compact fold {fold} failed strict validation: "
                    + "; ".join(unit_reasons)
                )
            fold_payloads.append(result)
            result_path = output_dir / "results" / f"fold_{fold}.json"
            _atomic_json(result_path, result)
            plot_path = output_dir / f"shap_summary_fold_{fold}.png"
            _render_shap_summary(result["shap"], plot_path, diagnostic)
            manifest["artifacts"][f"results/fold_{fold}.json"] = sha256_file(result_path)
            manifest["artifacts"][plot_path.name] = sha256_file(plot_path)

        if not diagnostic:
            aggregate = aggregate_compact_fold_payloads(
                fold_payloads,
                expected_folds=tuple(range(config["validation"]["outer_splits"])),
                expected_rows=len(X),
            )
            aggregate_path = output_dir / "results" / "aggregate_metrics.json"
            _atomic_json(aggregate_path, aggregate)
            manifest["artifacts"]["results/aggregate_metrics.json"] = sha256_file(
                aggregate_path
            )

        manifest["status"] = "diagnostic_complete" if diagnostic else "complete"
        manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        manifest["lifecycle"].append({
            "status": manifest["status"],
            "at_utc": manifest["completed_at_utc"],
        })
        write_manifest(output_dir, manifest)
        validation = validate_compact_run(output_dir, ROOT, config_path)
        if not validation["valid"]:
            manifest["status"] = "failed_validation"
            manifest["lifecycle"].append({
                "status": "failed_validation",
                "at_utc": datetime.now(timezone.utc).isoformat(),
                "reasons": validation["reasons"],
            })
            write_manifest(output_dir, manifest)
            raise RuntimeError(
                "Compact manifest/result verification failed: "
                + "; ".join(validation["reasons"])
            )
        return {
            "status": manifest["status"],
            "run_id": run_id,
            "output_dir": str(output_dir),
            "dataset": str(dataset_path),
            "dataset_sha256": dataset_hash,
            "configuration_hash": config_hash,
            "manifest_verified": True,
            "validation": validation,
        }
    except Exception as exc:
        if manifest is not None and manifest.get("status") == "running":
            manifest["status"] = "failed"
            manifest["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
            manifest["lifecycle"].append({
                "status": "failed",
                "at_utc": manifest["completed_at_utc"],
                "error": f"{type(exc).__name__}: {exc}",
            })
            write_manifest(output_dir, manifest)
        raise
    finally:
        lock_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true",
                      help="execute one isolated diagnostic outer fold with two requests/run")
    mode.add_argument("--execute", action="store_true",
                      help="execute the five-fold compact research experiment")
    parser.add_argument("--confirm-full-experiment", action="store_true",
                        help="explicitly authorize --execute; the YAML authorization must also be true")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args(argv)
    if args.execute and not args.confirm_full_experiment:
        parser.error("--execute requires --confirm-full-experiment")
    if args.dry_run and args.confirm_full_experiment:
        parser.error("--confirm-full-experiment cannot be used with --dry-run")
    authorization = None
    if args.execute:
        authorization = issue_production_authorization(
            FULL_EXPERIMENT_CONFIRMATION_PHRASE,
            source="cli",
        )
    result = run(
        "production" if args.execute else "diagnostic",
        args.config,
        authorization=authorization,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
