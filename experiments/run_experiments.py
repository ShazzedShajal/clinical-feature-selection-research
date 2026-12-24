"""Resumable experiment runner (Phase 5).

  python experiments/run_experiments.py --exp primary --datasets ckd_uci_336 cleveland_uci_45 \
      --max-minutes 110 --n-jobs 2
  python experiments/run_experiments.py --exp primary --synthetic --budget 40 --runs 1   # dry run

One unit = (experiment, dataset, repeat, outer fold). Each finished unit is written
atomically to experiments/results_raw/<exp>/<dataset>/r<rep>_f<fold>.json and appended
to experiments/experiment_manifest.csv. Existing valid unit files are never
overwritten. Failures keep their traceback in experiments/logs/.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
import yaml
from joblib import Parallel, delayed
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedGroupKFold
import io
import urllib.request
import zipfile

from src.evaluation.nested_cv import run_outer_fold, run_outer_fold_protocol
from src.preflight import (diabetes_nested_preflight,
                           diabetes_repeated_nested_preflight,
                           cleveland_official_preflight,
                           cleveland_nested_preflight)
from src.splits import diabetes_outer_splits, cleveland_outer_splits


def _np(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


def load_dataset(name, synthetic):
    if synthetic:
        from src.data.synthetic import make_mixed
        X, y, ft = make_mixed(n=400, n_num=14, n_cat=10, seed=0)
        return X, y, ft
    if name == "early_diabetes_uci_529":
        df = pd.read_csv(ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv")
        ft = {c: ("numeric" if c == "Age" else "categorical")
              for c in df.columns if c != "class"}
        y = df.pop("class").map({"Positive": 1, "Negative": 0}).to_numpy(dtype=int)
        return df, y, ft
    if name == "cleveland_uci_45":
        from src.data.cleveland import load_cleveland_raw
        df, raw_num = load_cleveland_raw()
        y = raw_num.isin([1, 2, 3, 4]).astype(int).to_numpy()
        ft = {
            "age": "numeric", "sex": "categorical", "cp": "categorical",
            "trestbps": "numeric", "chol": "numeric", "fbs": "categorical",
            "restecg": "categorical", "thalach": "numeric",
            "exang": "categorical", "oldpeak": "numeric", "slope": "categorical",
            "ca": "categorical", "thal": "categorical",
        }
        return df, y, ft
    df = pd.read_csv(ROOT / "data" / "interim" / f"{name}.csv")
    ft = json.loads((ROOT / "data" / "interim" / f"{name}_types.json").read_text())
    y = df.pop("target").to_numpy().astype(int)
    for c, t in ft.items():
        if t != "numeric":
            df[c] = df[c].astype("object").where(df[c].notna(), np.nan)
            df[c] = df[c].map(lambda v: v if (isinstance(v, float) and np.isnan(v)) else str(v))
    return df, y, ft


def run_unit(exp, ds, rep, fold, tr, te, cfg, out_path, log_dir, synthetic, pipeline="protocol"):
    t0 = time.perf_counter()
    logf = log_dir / f"{exp}_{ds}_r{rep}_f{fold}.log"
    try:
        X, y, ft = load_dataset(ds, synthetic)
        lines = []
        if pipeline == "protocol":
            res = run_outer_fold_protocol(ds, X, y, ft, rep, fold,
                                          np.asarray(tr), np.asarray(te), cfg,
                                          log=lambda m: lines.append(m))
        else:
            res = run_outer_fold(ds, X, y, ft, rep, fold,
                                 np.asarray(tr), np.asarray(te), cfg,
                                 log=lambda m: lines.append(m))
        res.update(experiment=exp, complete=True, config=cfg,
                   finished_at=dt.datetime.now().isoformat(timespec="seconds"))
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(res, default=_np))
        os.replace(tmp, out_path)
        logf.write_text("\n".join(lines))
        return dict(status="ok", seconds=time.perf_counter() - t0)
    except Exception:
        tb = traceback.format_exc()
        logf.write_text(tb)
        failure = {"dataset": ds, "repeat": rep, "fold": fold, "pipeline": pipeline,
                   "status": "failed", "complete": False,
                   "error": tb}
        tmp = out_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(failure, default=_np))
        os.replace(tmp, out_path)
        return dict(status="failed", seconds=time.perf_counter() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="primary")
    ap.add_argument("--datasets", nargs="*")
    ap.add_argument("--config", default=str(ROOT / "configs" / "protocol_config.yaml"))
    ap.add_argument("--max-minutes", type=float, default=110)
    ap.add_argument("--n-jobs", type=int, default=2)
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--pipeline", choices=["legacy", "protocol"], default="protocol")
    ap.add_argument("--budget", type=int)   # dry-run overrides only (synthetic)
    ap.add_argument("--runs", type=int)
    ap.add_argument("--validate-config", action="store_true",
                    help="validate and print the approved protocol configuration without running units")
    a = ap.parse_args()
    P = yaml.safe_load(open(a.config))
    E = P["experiments"][a.exp]
    fs = P["feature_selection"]
    fs = P["feature_selection"]
    cfg = dict(global_seed=P["global_seed"], inner_splits=P["validation"]["inner_splits"],
               fitness_splits=P["validation"]["fitness_splits"],
               fitness_n_estimators=fs["fitness_n_estimators"],
               inner_validation_rf_trees=P["models"]["inner_validation_rf_trees"],
               final_rf_trees=P["models"]["final_rf_trees"],
               optimizers=fs["optimizers"], alphas=E["alphas"], optimizer_runs=E["optimizer_runs"],
               budget=fs["candidate_requests"], alpha_primary=fs["alpha_primary"],
               pop=fs["pop"], final_models=P["models"]["final"],
               per_run_eval_model=P["models"]["per_run_eval_model"], shap_models=P["models"]["shap"])
    if P["models"].get("fitness_rf_trees") != cfg["fitness_n_estimators"]:
        raise ValueError("models.fitness_rf_trees and feature_selection.fitness_n_estimators must match")
    if cfg["budget"] != 300:
        raise ValueError("Protocol candidate_requests must be 300")
    if cfg["inner_validation_rf_trees"] != 300 or cfg["final_rf_trees"] != 300:
        raise ValueError("Protocol inner/final RF roles must use 300 trees")
    if a.validate_config:
        if a.synthetic or a.budget or a.runs:
            raise ValueError("--validate-config accepts only an unmodified real-data approved protocol")
        approved = {
            "datasets": ["early_diabetes_uci_529", "cleveland_uci_45"],
            "outer_splits": 5,
            "outer_repeats": 2,
            "inner_splits": 3,
            "fitness_splits": 3,
            "optimizer_runs": 3,
            "budget": 300,
            "pop": 20,
            "alphas": {"primary": [0.95], "sensitivity": [0.90, 0.98]},
            "fitness_rf_trees": 300,
            "inner_validation_rf_trees": 300,
            "final_rf_trees": 300,
        }
        actual = {
            "datasets": P["datasets"],
            "outer_splits": P["validation"]["outer_splits"],
            "outer_repeats": P["validation"]["outer_repeats"],
            "inner_splits": P["validation"]["inner_splits"],
            "fitness_splits": P["validation"]["fitness_splits"],
            "optimizer_runs": P["feature_selection"]["optimizer_runs"],
            "budget": P["feature_selection"]["candidate_requests"],
            "pop": P["feature_selection"]["pop"],
            "alphas": {
                "primary": P["experiments"]["primary"]["alphas"],
                "sensitivity": P["experiments"]["sens_alpha"]["alphas"],
            },
            "fitness_rf_trees": P["models"]["fitness_rf_trees"],
            "inner_validation_rf_trees": P["models"]["inner_validation_rf_trees"],
            "final_rf_trees": P["models"]["final_rf_trees"],
        }
        if actual != approved:
            raise ValueError(
                "Approved protocol configuration mismatch:\n"
                f"actual={json.dumps(actual, sort_keys=True)}\n"
                f"approved={json.dumps(approved, sort_keys=True)}")
        if P["feature_selection"]["optimizers"] != ["bpso", "bgwo", "bga"]:
            raise ValueError("Approved optimizers must be bpso, bgwo, bga")
        if P["metrics"]["primary"] != "mcc" or P["metrics"]["threshold"] != 0.5:
            raise ValueError("Approved primary metric/threshold mismatch")
        print(json.dumps({
            "validated": True,
            "experiment": a.exp,
            "config": cfg,
            "protocol": P,
            "execution_authorized": False,
        }, indent=2, default=_np))
        return
    if a.budget or a.runs:
        assert a.synthetic, "budget/run overrides are allowed only for synthetic dry runs"
        cfg["budget"] = a.budget or cfg["budget"]; cfg["optimizer_runs"] = a.runs or cfg["optimizer_runs"]
    base = ROOT / "experiments" / ("results_raw_synthetic" if a.synthetic else "results_raw") / a.exp
    log_dir = ROOT / "experiments" / "logs"; log_dir.mkdir(parents=True, exist_ok=True)
    datasets = ["synthetic_ckdlike"] if a.synthetic else (a.datasets or P["datasets"])
    cfg_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    (ROOT / "experiments" / "configs").mkdir(exist_ok=True)
    (ROOT / "experiments" / "configs" / f"{a.exp}_{cfg_hash}.json").write_text(json.dumps(cfg, indent=2))

    units = []
    for ds in datasets:
        X, y, _ = load_dataset(ds, a.synthetic)
        if a.pipeline == "protocol" and not a.synthetic and ds == "early_diabetes_uci_529":
            raw = pd.read_csv(ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv")
            feasibility = diabetes_repeated_nested_preflight(
                raw, "class", [c for c in raw.columns if c != "class"],
                outer_seed=P["validation"]["outer_seed"],
                outer_splits=P["validation"]["outer_splits"],
                outer_repeats=P["validation"]["outer_repeats"],
                inner_splits=P["validation"]["inner_splits"],
                fitness_splits=P["validation"]["fitness_splits"],
                global_seed=P["global_seed"])
            if not feasibility.feasible:
                raise RuntimeError(
                    "Diabetes nested group-aware preflight failed: "
                    f"{feasibility.details.get('reason', 'see details')}")
        if a.pipeline == "protocol" and not a.synthetic and ds == "cleveland_uci_45":
            cleveland_official_preflight()
            cleveland_feasibility = cleveland_nested_preflight(
                outer_seed=P["validation"]["outer_seed"],
                outer_splits=P["validation"]["outer_splits"],
                outer_repeats=P["validation"]["outer_repeats"],
                inner_splits=P["validation"]["inner_splits"],
                fitness_splits=P["validation"]["fitness_splits"],
                global_seed=P["global_seed"])
            if not cleveland_feasibility.feasible:
                raise RuntimeError("Cleveland nested stratified preflight failed")
        if a.pipeline == "protocol" and ds == "early_diabetes_uci_529":
            outer_splits = diabetes_outer_splits(
                X, y, P["validation"]["outer_splits"],
                P["validation"]["outer_repeats"], P["validation"]["outer_seed"])
        elif a.pipeline == "protocol" and ds == "cleveland_uci_45":
            outer_splits = cleveland_outer_splits(
                y, P["validation"]["outer_splits"],
                P["validation"]["outer_repeats"], P["validation"]["outer_seed"])
        else:
            rskf = RepeatedStratifiedKFold(n_splits=P["validation"]["outer_splits"],
                                           n_repeats=P["validation"]["outer_repeats"],
                                           random_state=P["validation"]["outer_seed"])
            outer_splits = []
            for i, (tr, te) in enumerate(rskf.split(np.zeros(len(y)), y)):
                rep_id, fold_id = divmod(i, P["validation"]["outer_splits"])
                outer_splits.append((rep_id, fold_id, tr, te))
        (base / ds).mkdir(parents=True, exist_ok=True)
        for rep, fold, tr, te in outer_splits:
            if rep not in E["repeats"]:
                continue
            for alpha in E["alphas"]:
                unit_cfg = dict(cfg, alpha_primary=alpha)
                suffix = "" if a.exp == "primary" else f"_a{int(round(alpha * 100)):03d}"
                out = base / ds / f"r{rep}_f{fold}{suffix}.json"
                if out.exists():
                    try:
                        if json.loads(out.read_text()).get("complete"):
                            continue
                    except Exception:
                        pass
                units.append((a.exp, ds, rep, fold, tr.tolist(), te.tolist(), unit_cfg,
                              out, log_dir, a.synthetic, a.pipeline))
    print(f"{len(units)} units to run (config {cfg_hash})", flush=True)
    t_start = time.time()
    man = ROOT / "experiments" / ("experiment_manifest_synthetic.csv" if a.synthetic else "experiment_manifest.csv")
    new = not man.exists()
    with Parallel(n_jobs=a.n_jobs, backend="loky") as par:
        i = 0
        while i < len(units):
            if (time.time() - t_start) / 60 > a.max_minutes:
                print("time budget reached; stopping cleanly (rerun to resume)", flush=True)
                break
            batch = units[i:i + a.n_jobs]
            res = par(delayed(run_unit)(*u) for u in batch)
            with open(man, "a", newline="") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["experiment", "dataset", "repeat", "fold", "status", "seconds", "config_hash",
                                "result_file", "finished_at"]); new = False
                for u, r in zip(batch, res):
                    w.writerow([u[0], u[1], u[2], u[3], r["status"], round(r["seconds"], 1), cfg_hash,
                                str(u[7].relative_to(ROOT)), dt.datetime.now().isoformat(timespec="seconds")])
                    print(f"{u[0]} {u[1]} r{u[2]} f{u[3]}: {r['status']} {r['seconds']:.0f}s", flush=True)
            i += a.n_jobs


if __name__ == "__main__":
    main()
