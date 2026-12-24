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
import threading
import multiprocessing
import math
import queue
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
            fold_t0 = time.perf_counter()
            res = run_outer_fold_protocol(ds, X, y, ft, rep, fold,
                                          np.asarray(tr), np.asarray(te), cfg,
                                          log=lambda m: lines.append(m))
            res["fold_runtime_s"] = time.perf_counter() - fold_t0
        else:
            fold_t0 = time.perf_counter()
            res = run_outer_fold(ds, X, y, ft, rep, fold,
                                 np.asarray(tr), np.asarray(te), cfg,
                                 log=lambda m: lines.append(m))
            res["fold_runtime_s"] = time.perf_counter() - fold_t0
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


def _atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, default=_np))
    os.replace(tmp, path)


class _PilotTimeout(Exception):
    def __init__(self, elapsed_s: float, max_minutes: float):
        super().__init__(
            f"Production pilot exceeded the configured {max_minutes:g}-minute timeout")
        self.elapsed_s = float(elapsed_s)
        self.max_minutes = float(max_minutes)


def validate_max_minutes(value):
    if value is None:
        raise ValueError("--max-minutes is required for production pilot mode")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("--max-minutes must be a positive finite number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError("--max-minutes must be a positive finite number")
    return parsed


def _terminate_process_tree(pid: int):
    try:
        import psutil
        process = psutil.Process(pid)
        children = process.children(recursive=True)
        process.terminate()
        process.wait(timeout=2.0)
        for child in reversed(children):
            if child.is_running():
                child.terminate()
        gone, alive = psutil.wait_procs(children, timeout=2.0)
        for child in alive:
            child.kill()
        if process.is_running():
            process.kill()
        return
    except ImportError:
        pass
    except Exception:
        pass

    if os.name == "nt":
        import ctypes
        import ctypes.wintypes
        PROCESS_TERMINATE = 0x0001
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_TERMINATE, False, int(pid))
        if handle:
            ctypes.windll.kernel32.TerminateProcess(handle, 1)
            ctypes.windll.kernel32.CloseHandle(handle)
    else:
        os.kill(pid, 9)


def _protocol_worker(ds, X, y, ft, repeat, fold, tr, te, cfg, result_queue):
    def log(message):
        result_queue.put(("log", str(message)))

    try:
        result = run_outer_fold_protocol(
            ds, X, y, ft, repeat, fold, np.asarray(tr), np.asarray(te),
            cfg, log=log)
        result_queue.put(("result", result))
    except BaseException as exc:
        result_queue.put((
            "error",
            f"{type(exc).__name__}: {exc}",
            traceback.format_exc(),
        ))


def _run_protocol_with_timeout(ds, X, y, ft, repeat, fold, tr, te, cfg,
                               max_minutes, progress=None):
    max_seconds = validate_max_minutes(max_minutes) * 60.0
    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()
    process = context.Process(
        target=_protocol_worker,
        args=(ds, X, y, ft, repeat, fold, tr, te, dict(cfg), result_queue),
    )
    started = time.perf_counter()
    process.start()
    result = None
    error = None

    while process.is_alive():
        elapsed = time.perf_counter() - started
        if elapsed >= max_seconds:
            _terminate_process_tree(process.pid)
            process.join(timeout=2.0)
            if process.is_alive():
                process.kill()
                process.join(timeout=2.0)
            raise _PilotTimeout(elapsed, max_minutes)
        try:
            message = result_queue.get(timeout=0.05)
            if message[0] == "log" and progress is not None:
                progress(message[1])
            elif message[0] == "result":
                result = message[1]
            elif message[0] == "error":
                error = {"error": message[1], "traceback": message[2]}
        except queue.Empty:
            pass

    process.join(timeout=2.0)
    while True:
        try:
            message = result_queue.get(timeout=0.05)
            if message[0] == "log" and progress is not None:
                progress(message[1])
            elif message[0] == "result":
                result = message[1]
            elif message[0] == "error":
                error = {"error": message[1], "traceback": message[2]}
        except queue.Empty:
            break

    elapsed = time.perf_counter() - started
    if elapsed >= max_seconds:
        raise _PilotTimeout(elapsed, max_minutes)
    if error is not None:
        raise RuntimeError(error["error"] + "\n" + error["traceback"])
    if result is None:
        raise RuntimeError(
            f"Pilot protocol process exited without a result "
            f"(exitcode={process.exitcode})")
    return result, elapsed


def _rss_mb():
    try:
        import psutil
        return float(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024))
    except ImportError:
        pass
    except Exception as exc:
        raise RuntimeError(f"Unable to read process RSS with psutil: {exc}") from exc

    if os.name == "nt":
        import ctypes
        import ctypes.wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        get_info = ctypes.windll.psapi.GetProcessMemoryInfo
        get_info.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.POINTER(ProcessMemoryCounters),
            ctypes.wintypes.DWORD,
        ]
        get_info.restype = ctypes.wintypes.BOOL
        if not get_info(ctypes.windll.kernel32.GetCurrentProcess(),
                        ctypes.byref(counters), ctypes.sizeof(counters)):
            raise RuntimeError("Unable to read Windows process working set")
        return float(counters.WorkingSetSize / (1024 * 1024))
    raise RuntimeError("Live RSS monitoring requires psutil or Windows process APIs")


def _rss_tree_mb():
    try:
        import psutil
        process = psutil.Process(os.getpid())
        current = [process] + process.children(recursive=True)
        rss_bytes = sum(
            item.memory_info().rss
            for item in current
            if item.is_running()
        )
        return float(rss_bytes / (1024 * 1024))
    except ImportError:
        return _rss_mb()
    except Exception:
        return _rss_mb()


class _RSSMonitor:
    def __init__(self, path: Path, interval: float = 0.25):
        self.path = path
        self.interval = interval
        self.peak_rss_mb = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self.peak_rss_mb = max(self.peak_rss_mb, _rss_tree_mb())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._thread.start()

    def _run(self):
        while not self._stop.wait(self.interval):
            try:
                rss_mb = _rss_tree_mb()
                self.peak_rss_mb = max(self.peak_rss_mb, rss_mb)
                with self.path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps({
                        "timestamp": dt.datetime.now().isoformat(timespec="milliseconds"),
                        "rss_mb": rss_mb,
                        "peak_rss_mb": self.peak_rss_mb,
                    }) + "\n")
                    stream.flush()
            except Exception:
                break

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=2.0)
        try:
            final_rss_mb = _rss_tree_mb()
            self.peak_rss_mb = max(self.peak_rss_mb, final_rss_mb)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({
                    "timestamp": dt.datetime.now().isoformat(timespec="milliseconds"),
                    "rss_mb": final_rss_mb,
                    "peak_rss_mb": self.peak_rss_mb,
                    "final": True,
                }) + "\n")
        except Exception:
            pass


def _is_path_within(path: Path, parent: Path):
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def validate_pilot_output(output: Path):
    output = output.resolve()
    forbidden = (
        ROOT / "experiments" / "results_raw",
        ROOT / "experiments" / "results_raw_synthetic",
        ROOT / "experiments" / "configs",
        ROOT / "experiments" / "logs",
        ROOT / "experiments" / "experiment_manifest.csv",
        ROOT / "experiments" / "experiment_manifest_synthetic.csv",
    )
    if output == ROOT:
        raise ValueError("Pilot output must not be the repository root")
    for protected in forbidden:
        if output == protected or _is_path_within(output, protected):
            raise ValueError(
                f"Pilot output must be outside all production locations: {output}")
    return output


def run_production_pilot(ds, repeat, fold, alpha, cfg, P, output: Path,
                         max_minutes=110.0):
    max_minutes = validate_max_minutes(max_minutes)
    output = validate_pilot_output(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            f"Pilot output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    result_dir = output / "results_raw" / "primary" / ds
    result_dir.mkdir(parents=True, exist_ok=True)
    result_path = result_dir / f"r{repeat}_f{fold}.json"
    if result_path.exists():
        raise ValueError(f"Pilot result already exists; refusing to reuse or overwrite it: {result_path}")

    log_dir = output / "logs"
    log_dir.mkdir(exist_ok=True)
    progress_path = output / "progress.jsonl"
    rss_path = output / "rss_samples.jsonl"
    report_path = output / "PILOT_REPORT.json"
    progress_path.touch(exist_ok=True)
    rss_path.touch(exist_ok=True)
    cfg_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()

    pilot_config = {
        "pilot": True,
        "isolated": True,
        "dataset": ds,
        "repeat": repeat,
        "fold": fold,
        "alpha": alpha,
        "config": cfg,
        "config_hash": cfg_hash,
    }
    _atomic_json(output / "pilot_config.json", pilot_config)

    monitor = _RSSMonitor(rss_path)
    started = time.perf_counter()
    report = {
        "status": "RUNNING",
        "complete": False,
        "dataset": ds,
        "repeat": repeat,
        "fold": fold,
        "alpha": alpha,
        "result_file": str(result_path),
        "progress_file": str(progress_path),
        "rss_file": str(rss_path),
        "config_hash": cfg_hash,
        "started_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    _atomic_json(report_path, report)

    try:
        initial_rss = _rss_tree_mb()
        monitor.peak_rss_mb = initial_rss
        monitor.start()
    except Exception as exc:
        report.update(status="FAILED", complete=False, error=str(exc),
                      runtime_s=time.perf_counter() - started,
                      peak_rss_mb=None)
        _atomic_json(report_path, report)
        failure = {
            "dataset": ds, "repeat": repeat, "fold": fold,
            "status": "failed", "complete": False, "error": str(exc),
        }
        _atomic_json(result_path, failure)
        return dict(status="failed", seconds=report["runtime_s"], out=result_path)

    def progress(message):
        record = {
            "timestamp": dt.datetime.now().isoformat(timespec="milliseconds"),
            "dataset": ds,
            "repeat": repeat,
            "fold": fold,
            "message": message,
        }
        with progress_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record) + "\n")
            stream.flush()

    try:
        X, y, ft = load_dataset(ds, False)
        if ds == "early_diabetes_uci_529":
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
                raise RuntimeError("Diabetes nested preflight failed")
            outer_splits = diabetes_outer_splits(
                X, y, P["validation"]["outer_splits"],
                P["validation"]["outer_repeats"], P["validation"]["outer_seed"])
        else:
            raise ValueError("Production pilot is restricted to early_diabetes_uci_529")

        selected = [s for s in outer_splits if s[0] == repeat and s[1] == fold]
        if len(selected) != 1:
            raise ValueError(
                f"Expected exactly one outer split, found {len(selected)} "
                f"for repeat={repeat}, fold={fold}")
        _, _, tr, te = selected[0]

        fold_started = time.perf_counter()
        result, fold_runtime = _run_protocol_with_timeout(
            ds, X, y, ft, repeat, fold, tr, te,
            dict(cfg, alpha_primary=alpha), max_minutes, progress=progress)
        result["fold_runtime_s"] = fold_runtime
        result.update(
            experiment="primary",
            complete=True,
            config=dict(cfg, alpha_primary=alpha),
            finished_at=dt.datetime.now().isoformat(timespec="seconds"),
        )
        monitor.stop()
        runtime = time.perf_counter() - started
        _atomic_json(result_path, result)
        report.update(
            status="COMPLETE",
            complete=True,
            runtime_s=runtime,
            fold_runtime_s=fold_runtime,
            peak_rss_mb=monitor.peak_rss_mb,
            finished_at=dt.datetime.now().isoformat(timespec="seconds"),
        )
        _atomic_json(report_path, report)
        progress_lines = []
        for line in progress_path.read_text(encoding="utf-8").splitlines():
            if line:
                progress_lines.append(json.loads(line).get("message", ""))
        (log_dir / f"primary_{ds}_r{repeat}_f{fold}.log").write_text(
            "\n".join(progress_lines), encoding="utf-8")
        return dict(status="ok", seconds=runtime, out=result_path)
    except _PilotTimeout as exc:
        monitor.stop()
        runtime = time.perf_counter() - started
        report.update(
            status="TIMEOUT",
            complete=False,
            runtime_s=runtime,
            elapsed_s=exc.elapsed_s,
            max_minutes=exc.max_minutes,
            fold_runtime_s=exc.elapsed_s,
            peak_rss_mb=monitor.peak_rss_mb,
            error=str(exc),
            finished_at=dt.datetime.now().isoformat(timespec="seconds"),
        )
        _atomic_json(report_path, report)
        failure = {
            "dataset": ds, "repeat": repeat, "fold": fold,
            "pipeline": "protocol", "status": "timeout",
            "complete": False, "error": str(exc),
            "elapsed_s": exc.elapsed_s,
            "max_minutes": exc.max_minutes,
        }
        _atomic_json(result_path, failure)
        (log_dir / f"primary_{ds}_r{repeat}_f{fold}.log").write_text(
            str(exc), encoding="utf-8")
        return dict(status="timeout", seconds=runtime, out=result_path)
    except BaseException as exc:
        monitor.stop()
        runtime = time.perf_counter() - started
        if isinstance(exc, KeyboardInterrupt):
            status, error = "INTERRUPTED", "KeyboardInterrupt"
        else:
            status, error = "FAILED", f"{type(exc).__name__}: {exc}"
        report.update(
            status=status,
            complete=False,
            runtime_s=runtime,
            peak_rss_mb=monitor.peak_rss_mb,
            error=error,
            finished_at=dt.datetime.now().isoformat(timespec="seconds"),
        )
        _atomic_json(report_path, report)
        failure = {
            "dataset": ds, "repeat": repeat, "fold": fold,
            "pipeline": "protocol", "status": status.lower(),
            "complete": False, "error": traceback.format_exc(),
        }
        _atomic_json(result_path, failure)
        (log_dir / f"primary_{ds}_r{repeat}_f{fold}.log").write_text(
            traceback.format_exc(), encoding="utf-8")
        return dict(status=status.lower(), seconds=runtime, out=result_path)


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
    ap.add_argument("--production-pilot", action="store_true")
    ap.add_argument("--dataset")
    ap.add_argument("--repeat", type=int)
    ap.add_argument("--fold", type=int)
    ap.add_argument("--output")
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
    if a.production_pilot:
        if a.synthetic or a.budget or a.runs or a.datasets:
            raise ValueError(
                "Production pilot mode does not permit synthetic or parameter overrides")
        try:
            max_minutes = validate_max_minutes(a.max_minutes)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        if a.exp != "primary" or a.pipeline != "protocol":
            raise ValueError(
                "Production pilot mode requires --exp primary --pipeline protocol")
        if a.n_jobs != 1:
            raise ValueError("Production pilot mode requires --n-jobs 1")
        if a.dataset != "early_diabetes_uci_529":
            raise ValueError(
                "Production pilot mode is restricted to early_diabetes_uci_529")
        if a.repeat is None or a.fold is None or not a.output:
            raise ValueError(
                "Production pilot mode requires --repeat, --fold, and --output")
        if a.repeat not in P["experiments"]["primary"]["repeats"]:
            raise ValueError("Repeat is not approved by the primary experiment")
        if a.fold not in range(P["validation"]["outer_splits"]):
            raise ValueError("Fold is outside the approved 5-fold outer CV")
        if abs(float(P["experiments"]["primary"]["alphas"][0]) - 0.95) > 1e-12:
            raise ValueError("Production pilot requires the approved primary alpha")
        cfg["alpha_primary"] = 0.95
        result = run_production_pilot(
            a.dataset, a.repeat, a.fold, 0.95, cfg, P, Path(a.output),
            max_minutes=max_minutes)
        print(json.dumps(result, indent=2, default=_np), flush=True)
        return 0 if result["status"] == "ok" else 1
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
