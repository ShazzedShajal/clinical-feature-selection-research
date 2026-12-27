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
import uuid
import subprocess
import socket
from pathlib import Path, PurePath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _manifest_path(path: Path, root: Path = ROOT) -> str:
    """Return a stable manifest path without changing an external staging path."""
    path = Path(path)
    try:
        return path.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _normalize_synthetic_protocol_result(res: dict) -> tuple[dict, bool]:
    """Fail closed if a synthetic protocol payload is incomplete or failed."""
    payload = dict(res) if isinstance(res, dict) else {}
    status = str(payload.get("status", "")).lower()
    complete = payload.get("complete") is True
    failed_status = status in {"failed", "timeout", "interrupted"}
    valid = complete and not failed_status and "error" not in payload
    if valid:
        payload["complete"] = True
        payload["status"] = "ok"
        return payload, True

    reason = payload.get("error") or "Synthetic protocol result is incomplete"
    payload["complete"] = False
    payload["status"] = "failed"
    payload["error"] = str(reason)
    return payload, False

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
from src.validation.strict_unit_validator import validate_strict_unit
from src.validation.provenance import (
    build_seed_provenance,
    configuration_fingerprint,
    dataset_provenance,
)
from src.execution.crash_safe import (
    UnitLock,
    atomic_commit_result,
    atomic_commit_or_preserve_valid,
    atomic_json,
    fsync_directory,
    detect_abandoned_running,
    find_orphan_temporaries,
    identity_tuple,
    infer_staging_root,
    process_alive,
    read_json,
    strict_identity_matches,
    update_lifecycle,
)


def _np(o):
    if isinstance(o, PurePath):
        return str(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


def _append_jsonl_atomic(path: Path, record: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(
        f".{path.name}.{uuid.uuid4().hex}.tmp"
    )
    try:
        existing = path.read_bytes() if path.exists() else b""
        line = (
            json.dumps(record, sort_keys=True, default=_np,
                       allow_nan=False) + "\n"
        ).encode("utf-8")
        with temporary.open("xb") as stream:
            stream.write(existing)
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        fsync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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


def run_unit(exp, ds, rep, fold, tr, te, cfg, out_path, log_dir, synthetic,
             pipeline="protocol", unit_timeout_minutes=300.0,
             lifecycle_root=None, lock_root=None,
             worker_id=None, assignment_sha256=None, git_commit=None,
             runtime_identity=None, results_root=None):
    t0 = time.perf_counter()
    effective_synthetic = bool(synthetic or str(ds).startswith("synthetic"))
    logf = log_dir / f"{exp}_{ds}_r{rep}_f{fold}.log"
    out_path = Path(out_path)
    log_dir = Path(log_dir)
    logf = log_dir / f"{exp}_{ds}_r{rep}_f{fold}.log"
    identity = identity_tuple(exp, ds, rep, fold, cfg.get("alpha_primary", 0.95))
    if lifecycle_root is None:
        lifecycle_root = (ROOT / "experiments" / "lifecycle"
                          if not effective_synthetic and out_path.is_relative_to(ROOT / "experiments" / "results_raw")
                          else out_path.parent / "lifecycle")
    if lock_root is None:
        lock_root = (ROOT / "experiments" / "locks"
                     if not effective_synthetic and out_path.is_relative_to(ROOT / "experiments" / "results_raw")
                     else out_path.parent / "locks")
    lifecycle_root = Path(lifecycle_root)
    lock_root = Path(lock_root)
    if results_root is None:
        results_root = None
    else:
        results_root = Path(results_root)

    if out_path.exists():
        existing = validate_strict_unit(
            out_path,
            (exp, ds, rep, fold, cfg.get("alpha_primary", 0.95)),
            results_root=results_root,
            repository_root=ROOT,
        )
        if existing.valid:
            return dict(status="already_complete", seconds=0.0)

    lifecycle_file = lifecycle_root / f"{identity[0]}__{identity[1]}__r{identity[2]}__f{identity[3]}__a{int(round(identity[4] * 100)):03d}.json"
    previous_lifecycle = {}
    if lifecycle_file.exists():
        try:
            previous_lifecycle = json.loads(lifecycle_file.read_text(encoding="utf-8"))
        except Exception:
            previous_lifecycle = {}
    attempt = int(previous_lifecycle.get("attempt_number", 0)) + 1 if isinstance(previous_lifecycle, dict) else 1
    lock = UnitLock(lock_root, identity)
    acquired, lock_reason, lock_record = lock.acquire()
    if not acquired:
        return dict(status="lock_rejected", seconds=0.0, reason=lock_reason)
    attempt_identity = lock.attempt_identity
    heartbeat_stop = threading.Event()
    heartbeat_thread = None
    heartbeat_started = False
    cleanup_failures = []
    result = dict(status="failed", seconds=0.0)
    unsafe_cleanup = False
    terminal_lifecycle_state = None

    def heartbeat_loop():
        while not heartbeat_stop.wait(5.0):
            try:
                update_lifecycle(
                    lifecycle_root, identity, "RUNNING", attempt,
                    attempt_identity, process_id=os.getpid(),
                )
            except Exception:
                return

    def stop_heartbeat():
        stopped_safely = True
        heartbeat_stop.set()
        if heartbeat_started and heartbeat_thread is not None:
            try:
                heartbeat_thread.join(timeout=1.0)
            except BaseException as exc:
                cleanup_failures.append(
                    f"heartbeat_shutdown_failed:{type(exc).__name__}:{exc}"
                )
                stopped_safely = False
            if heartbeat_thread.is_alive():
                cleanup_failures.append(
                    "heartbeat_shutdown_failed:thread_still_alive_after_join_timeout"
                )
                stopped_safely = False
        return stopped_safely

    def safe_lifecycle(state, reason=None, process_id=None):
        nonlocal terminal_lifecycle_state
        try:
            kwargs = {}
            if reason is not None:
                kwargs["reason"] = reason
            kwargs["process_id"] = os.getpid() if process_id is None else process_id
            kwargs["result_path"] = str(out_path)
            kwargs["log_path"] = str(logf)
            if worker_id:
                staging_root = infer_staging_root(
                    out_path, ROOT, exp, ds, results_root,
                )
                if staging_root is not None:
                    kwargs["staging_root"] = str(staging_root)
            update_lifecycle(
                lifecycle_root, identity, state, attempt,
                attempt_identity, **kwargs,
            )
            terminal_lifecycle_state = state
            return None
        except BaseException as exc:
            cleanup_failures.append(
                f"{state}_lifecycle_update_failed:{type(exc).__name__}:{exc}"
            )
            return exc

    try:
        running_error = safe_lifecycle("RUNNING")
        if running_error is not None:
            result = dict(
                status="failed",
                seconds=time.perf_counter() - t0,
                reason=f"RUNNING lifecycle update failed: {running_error}",
            )
        else:
            try:
                heartbeat_thread = threading.Thread(target=heartbeat_loop, daemon=True)
                heartbeat_thread.start()
                heartbeat_started = True
            except BaseException as exc:
                cleanup_failures.append(
                    f"heartbeat_start_failed:{type(exc).__name__}:{exc}"
                )
                safe_lifecycle("FAILED", f"Heartbeat startup failed: {exc}")
                result = dict(
                    status="failed",
                    seconds=time.perf_counter() - t0,
                    reason=f"Heartbeat startup failed: {exc}",
                )

            if heartbeat_started:
                X, y, ft = load_dataset(ds, synthetic)
                dataset_provenance_record = None
                if not effective_synthetic:
                    try:
                        dataset_provenance_record = dataset_provenance(ds, ROOT)
                    except (FileNotFoundError, ValueError):
                        if ds in {"early_diabetes_uci_529", "cleveland_uci_45"}:
                            raise
                lines = []
                progress_path = log_dir / f"{exp}_{ds}_r{rep}_f{fold}.progress.jsonl"
                resource_path = log_dir / f"{exp}_{ds}_r{rep}_f{fold}.resources.jsonl"
                diagnostics_path = log_dir / f"{exp}_{ds}_r{rep}_f{fold}.runtime_diagnostics.json"
                cfg = dict(cfg)
                cfg["instrument_bpso"] = True
                cfg["runtime_context"] = {
                    "diagnostics_path": str(diagnostics_path),
                    "progress_path": str(progress_path),
                    "resource_path": str(resource_path),
                }

                def durable_progress(message):
                    text = str(message)
                    lines.append(text)
                    try:
                        _append_jsonl_atomic(progress_path, {
                            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
                            "message": text,
                        })
                    except Exception:
                        pass

                if pipeline == "protocol":
                    fold_t0 = time.perf_counter()
                    if effective_synthetic:
                        res = run_outer_fold_protocol(
                            ds, X, y, ft, rep, fold, np.asarray(tr), np.asarray(te), cfg,
                            log=durable_progress,
                        )
                    else:
                        res, worker_elapsed = _run_protocol_with_timeout(
                            ds, X, y, ft, rep, fold, np.asarray(tr), np.asarray(te), cfg,
                            unit_timeout_minutes,
                            progress=durable_progress,
                        )
                    res["fold_runtime_s"] = time.perf_counter() - fold_t0
                else:
                    fold_t0 = time.perf_counter()
                    res = run_outer_fold(
                        ds, X, y, ft, rep, fold, np.asarray(tr), np.asarray(te), cfg,
                        log=lambda m: lines.append(m),
                    )
                    res["fold_runtime_s"] = time.perf_counter() - fold_t0

                synthetic_result_valid = True
                if effective_synthetic:
                    res, synthetic_result_valid = _normalize_synthetic_protocol_result(res)

                seed_info = res.get("runtime_instrumentation", {}).get("seed_information", {})
                seed_provenance = None
                if not effective_synthetic and ds in {"early_diabetes_uci_529", "cleveland_uci_45"}:
                    seed_provenance = build_seed_provenance(
                        exp, ds, rep, fold, cfg.get("alpha_primary", 0.95),
                        seed_info["inner_seed"], seed_info["mi_seed"],
                    )
                res.update(
                    experiment=exp,
                    complete=(res.get("complete") is True
                              and str(res.get("status", "")).lower() not in
                              {"failed", "timeout", "interrupted"}),
                    config=cfg,
                    config_fingerprint=configuration_fingerprint(),
                    dataset_provenance=dataset_provenance_record,
                    seed_provenance=seed_provenance,
                    finished_at=dt.datetime.now().isoformat(timespec="seconds"),
                    runtime_provenance={
                        "worker_id": worker_id,
                        "assignment_sha256": assignment_sha256,
                        "git_commit": git_commit,
                        "runtime_identity": runtime_identity,
                        "staging_mode": bool(worker_id),
                        "result_path": str(out_path.resolve()),
                        "result_manifest_path": _manifest_path(out_path),
                    },
                )
                if effective_synthetic:
                    try:
                        atomic_commit_result(out_path, res, default=_np)
                        commit_reason = "synthetic_atomic_commit"
                    except FileExistsError:
                        commit_reason = "synthetic_destination_already_exists"
                    logf.write_text("\n".join(lines))
                    if synthetic_result_valid:
                        completed_error = safe_lifecycle("COMPLETED", commit_reason)
                        if completed_error is not None:
                            safe_lifecycle("FAILED", f"COMPLETED lifecycle update failed: {completed_error}")
                            result = dict(
                                status="failed",
                                seconds=time.perf_counter() - t0,
                                reason=f"COMPLETED lifecycle update failed: {completed_error}",
                            )
                        else:
                            result = dict(status="ok", seconds=time.perf_counter() - t0)
                    else:
                        failed_reason = str(res.get("error", "Synthetic protocol result is incomplete"))
                        safe_lifecycle("FAILED", failed_reason)
                        logf.write_text(
                            (logf.read_text(encoding="utf-8") + "\n" if logf.exists() else "")
                            + failed_reason,
                            encoding="utf-8",
                        )
                        result = dict(
                            status="failed",
                            seconds=time.perf_counter() - t0,
                            reason=failed_reason,
                        )
                else:
                    committed, commit_reason = atomic_commit_or_preserve_valid(
                        out_path,
                        res,
                        lambda path: validate_strict_unit(
                            path,
                            (exp, ds, rep, fold, cfg.get("alpha_primary", 0.95)),
                            results_root=results_root,
                            repository_root=ROOT,
                        ),
                    )
                    strict = validate_strict_unit(
                        out_path,
                        (exp, ds, rep, fold, cfg.get("alpha_primary", 0.95)),
                        results_root=results_root,
                        repository_root=ROOT,
                    )
                    if committed and strict.valid:
                        completed_error = safe_lifecycle("COMPLETED", commit_reason)
                        if completed_error is not None:
                            safe_lifecycle("FAILED", f"COMPLETED lifecycle update failed: {completed_error}")
                            result = dict(
                                status="failed",
                                seconds=time.perf_counter() - t0,
                                reason=f"COMPLETED lifecycle update failed: {completed_error}",
                            )
                        else:
                            result = dict(status="ok", seconds=time.perf_counter() - t0)
                    else:
                        failed_reason = (
                            f"{commit_reason}; strict_validation_failed: "
                            + "; ".join(strict.reasons)
                        )
                        safe_lifecycle("FAILED", failed_reason)
                        logf.write_text("; ".join(strict.reasons))
                        result = dict(
                            status="failed",
                            seconds=time.perf_counter() - t0,
                            reason="strict_validation_failed",
                        )
                    logf.write_text("\n".join(lines))
    except _UnsafeProcessTermination as exc:
        unsafe_cleanup = True
        reason = (
            f"MANUAL RECOVERY REQUIRED: unverified process cleanup "
            f"for worker PID {exc.worker_pid}: {exc.reason}"
        )
        safe_lifecycle(
            "RUNNING",
            reason,
            process_id=exc.worker_pid,
        )
        try:
            logf.write_text(reason + "\n" + traceback.format_exc())
        except Exception as log_exc:
            cleanup_failures.append(
                f"log_write_failed:{type(log_exc).__name__}:{log_exc}"
            )
        result = dict(
            status="unsafe_cleanup",
            seconds=time.perf_counter() - t0,
            reason=reason,
        )
    except _PilotTimeout as exc:
        reason = f"{exc}\nworker_pid={exc.worker_pid}"
        if not effective_synthetic:
            try:
                runtime_context = dict(cfg.get("runtime_context") or {})
                diagnostics_path = runtime_context.get("diagnostics_path")
                if diagnostics_path:
                    path = Path(diagnostics_path)
                    if path.exists():
                        snapshot = json.loads(path.read_text(encoding="utf-8"))
                        reason += "\ndurable_diagnostics=" + json.dumps(
                            snapshot, sort_keys=True, default=_np
                        )
            except Exception as diagnostic_exc:
                reason += f"\ndurable_diagnostics_unavailable={type(diagnostic_exc).__name__}:{diagnostic_exc}"
        if not effective_synthetic:
            safe_lifecycle(
                "TIMEOUT", reason, process_id=exc.worker_pid or os.getpid(),
            )
        logf.write_text(traceback.format_exc())
        result = dict(
            status="timeout",
            seconds=time.perf_counter() - t0,
            reason=reason,
        )
    except KeyboardInterrupt:
        reason = "Execution interrupted"
        if not effective_synthetic:
            safe_lifecycle("INTERRUPTED", reason)
        logf.write_text(reason)
        result = dict(status="interrupted", seconds=time.perf_counter() - t0)
    except Exception as exc:
        tb = traceback.format_exc()
        if not effective_synthetic:
            safe_lifecycle("FAILED", tb)
        try:
            logf.write_text(tb)
        except Exception as log_exc:
            cleanup_failures.append(
                f"log_write_failed:{type(log_exc).__name__}:{log_exc}"
            )
        result = dict(
            status="failed",
            seconds=time.perf_counter() - t0,
            reason=str(exc),
        )
    finally:
        heartbeat_stopped = stop_heartbeat()
        if not heartbeat_stopped:
            unsafe_cleanup = True
            heartbeat_reason = (
                "MANUAL RECOVERY REQUIRED: heartbeat thread could not be "
                "stopped safely before lock release"
            )
            cleanup_failures.append(
                "heartbeat_lifecycle_writer_still_active"
            )
            safe_lifecycle(
                terminal_lifecycle_state or "RUNNING",
                heartbeat_reason,
            )
            if result.get("status") not in {"unsafe_cleanup", "timeout"}:
                result["status"] = "unsafe_cleanup"
                result["reason"] = (
                    str(result.get("reason", "execution failed"))
                    + "; " + heartbeat_reason
                )
        if not unsafe_cleanup:
            try:
                released, release_reason = lock.release()
                if not released:
                    cleanup_failures.append(f"lock_release_failed:{release_reason}")
            except BaseException as exc:
                cleanup_failures.append(
                    f"lock_release_exception:{type(exc).__name__}:{exc}"
                )
        else:
            cleanup_failures.append(
                "lock_retained:manual_recovery_required"
            )
        if cleanup_failures:
            result["cleanup_failures"] = list(cleanup_failures)
            try:
                existing_log = logf.read_text(encoding="utf-8") if logf.exists() else ""
                logf.write_text(
                    (existing_log + "\n" if existing_log else "")
                    + "Cleanup failures:\n"
                    + "\n".join(cleanup_failures),
                    encoding="utf-8",
                )
            except Exception:
                pass
    result["seconds"] = time.perf_counter() - t0
    return result


def _atomic_json(path: Path, value):
    atomic_json(path, value)


class _PilotTimeout(Exception):
    def __init__(self, elapsed_s: float, max_minutes: float, worker_pid=None,
                 durable_diagnostics=None):
        super().__init__(
            f"Production pilot exceeded the configured {max_minutes:g}-minute timeout")
        self.elapsed_s = float(elapsed_s)
        self.max_minutes = float(max_minutes)
        self.worker_pid = worker_pid
        self.durable_diagnostics = durable_diagnostics


class _UnsafeProcessTermination(RuntimeError):
    """Raised when worker or descendant process cleanup cannot be verified."""
    def __init__(self, worker_pid, reason):
        super().__init__(
            f"Unsafe process cleanup for worker PID {worker_pid}: {reason}")
        self.worker_pid = worker_pid
        self.reason = reason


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
        try:
            process = psutil.Process(pid)
        except psutil.NoSuchProcess:
            raise RuntimeError(
                f"Unable to verify process-tree termination: worker PID {pid} "
                "disappeared before descendant completeness could be established")
        except psutil.AccessDenied as exc:
            if os.name == "nt":
                psutil_error = exc
                process = None
            else:
                raise RuntimeError(
                    f"Unable to safely terminate process tree for PID {pid}: psutil access denied") from exc
        except Exception as exc:
            if os.name == "nt":
                psutil_error = exc
                process = None
            else:
                raise RuntimeError(
                    f"Unable to safely terminate process tree for PID {pid}: psutil inspection failed") from exc
        else:
            psutil_error = None

        if process is None:
            pass
        else:
            try:
                children = process.children(recursive=True)
            except psutil.NoSuchProcess:
                raise RuntimeError(
                    f"Unable to verify process-tree termination: worker PID {pid} "
                    "disappeared during descendant enumeration")
            except psutil.AccessDenied as exc:
                psutil_error = exc
            except Exception as exc:
                psutil_error = exc
            else:
                psutil_error = None

        if psutil_error is not None:
            if os.name == "nt":
                psutil_error = None
                # Fall through to native verification below.
            else:
                raise RuntimeError(
                    f"Unable to safely terminate process tree for PID {pid}: psutil inspection failed"
                ) from psutil_error

        if psutil_error is None and "children" in locals():
            for child in reversed(children):
                try:
                    child.terminate()
                except psutil.NoSuchProcess:
                    continue
                except psutil.AccessDenied as exc:
                    raise RuntimeError(
                        f"psutil cannot terminate child process {child.pid}: access denied") from exc
                except Exception as exc:
                    raise RuntimeError(
                        f"psutil could not terminate child process {child.pid}") from exc
            gone, alive = psutil.wait_procs(children, timeout=2.0)
            if alive:
                for child in alive:
                    try:
                        child.kill()
                    except psutil.NoSuchProcess:
                        continue
                    except psutil.AccessDenied as exc:
                        raise RuntimeError(
                            f"psutil cannot kill child process {child.pid}: access denied") from exc
                    except Exception as exc:
                        raise RuntimeError(
                            f"psutil could not kill child process {child.pid}") from exc
                gone, alive = psutil.wait_procs(alive, timeout=2.0)
            if alive:
                raise RuntimeError(
                    f"Unable to verify psutil termination for descendant PIDs: "
                    f"{[getattr(child, 'pid', '?') for child in alive]}")

            try:
                process.terminate()
            except psutil.NoSuchProcess:
                process_gone = True
            except psutil.AccessDenied as exc:
                raise RuntimeError(
                    f"psutil cannot terminate worker process {pid}: access denied") from exc
            except Exception as exc:
                raise RuntimeError(
                    f"psutil could not terminate worker process {pid}") from exc
            else:
                process_gone = False

            if not process_gone:
                try:
                    process.wait(timeout=2.0)
                except psutil.TimeoutExpired:
                    try:
                        process.kill()
                        process.wait(timeout=2.0)
                    except psutil.NoSuchProcess:
                        process_gone = True
                    except psutil.AccessDenied as exc:
                        raise RuntimeError(
                            f"psutil cannot kill worker process {pid}: access denied") from exc
                    except psutil.TimeoutExpired as exc:
                        raise RuntimeError(
                            f"Unable to verify psutil worker termination for PID {pid}") from exc
                except psutil.NoSuchProcess:
                    process_gone = True
                except psutil.AccessDenied as exc:
                    raise RuntimeError(
                        f"psutil cannot inspect worker process {pid}: access denied") from exc

            if not process_gone:
                try:
                    if process.is_running() and process.status() != psutil.STATUS_ZOMBIE:
                        raise RuntimeError(
                            f"Unable to verify psutil worker termination for PID {pid}")
                except psutil.NoSuchProcess:
                    process_gone = True
                except psutil.AccessDenied as exc:
                    raise RuntimeError(
                        f"psutil cannot verify worker process {pid}: access denied") from exc
            return
    except ImportError:
        pass
    except RuntimeError:
        raise

    if os.name == "nt":
        import ctypes
        import ctypes.wintypes
        PROCESS_TERMINATE = 0x0001
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        SYNCHRONIZE = 0x00100000
        STILL_ACTIVE = 259
        ERROR_ACCESS_DENIED = 5
        ERROR_INVALID_PARAMETER = 87
        ERROR_NOT_FOUND = 1168
        ERROR_NO_MORE_FILES = 18
        TH32CS_SNAPPROCESS = 0x00000002
        PROCESS_ALL_ACCESS = 0x001F0FFF

        class ProcessEntry32(ctypes.Structure):
            _fields_ = [
                ("dwSize", ctypes.wintypes.DWORD),
                ("cntUsage", ctypes.wintypes.DWORD),
                ("th32ProcessID", ctypes.wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", ctypes.wintypes.DWORD),
                ("cntThreads", ctypes.wintypes.DWORD),
                ("th32ParentProcessID", ctypes.wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", ctypes.wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        kernel32 = ctypes.windll.kernel32
        try:
            kernel32.Process32FirstW.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ProcessEntry32)
            ]
            kernel32.Process32FirstW.restype = ctypes.c_int
            kernel32.Process32NextW.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ProcessEntry32)
            ]
            kernel32.Process32NextW.restype = ctypes.c_int
            kernel32.OpenProcess.argtypes = [
                ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong
            ]
            kernel32.OpenProcess.restype = ctypes.c_void_p
            kernel32.TerminateProcess.argtypes = [
                ctypes.c_void_p, ctypes.c_uint
            ]
            kernel32.TerminateProcess.restype = ctypes.c_int
            kernel32.GetExitCodeProcess.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.DWORD)
            ]
            kernel32.GetExitCodeProcess.restype = ctypes.c_int
            kernel32.GetProcessTimes.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.FILETIME),
                ctypes.POINTER(ctypes.wintypes.FILETIME),
                ctypes.POINTER(ctypes.wintypes.FILETIME),
                ctypes.POINTER(ctypes.wintypes.FILETIME),
            ]
            kernel32.GetProcessTimes.restype = ctypes.c_int
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_int
            kernel32.SetLastError.argtypes = [ctypes.c_ulong]
            kernel32.SetLastError.restype = None
            kernel32.GetLastError.argtypes = []
            kernel32.GetLastError.restype = ctypes.c_ulong
        except (AttributeError, TypeError):
            # Deterministic platform mocks may expose plain Python methods.
            pass

        snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(
            TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == ctypes.c_void_p(-1).value:
            raise RuntimeError(
                f"Unable to inspect Windows process tree for PID {pid}: process snapshot unavailable")
        parent_map = {}
        entry = ProcessEntry32()
        entry.dwSize = ctypes.sizeof(ProcessEntry32)
        try:
            if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                kernel32.SetLastError(0)
                error = kernel32.GetLastError()
                raise RuntimeError(
                    f"Unable to inspect Windows process tree for PID {pid}: "
                    f"snapshot Process32FirstW failed (error={error})")
            while True:
                parent_map[entry.th32ProcessID] = entry.th32ParentProcessID
                kernel32.SetLastError(0)
                if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    error = kernel32.GetLastError()
                    if error == ERROR_NO_MORE_FILES:
                        break
                    raise RuntimeError(
                        f"Unable to inspect Windows process tree for PID {pid}: "
                        f"Process32NextW failed (error={error})")
        finally:
            kernel32.CloseHandle(snapshot)

        descendant_ids = []
        frontier = [int(pid)]
        while frontier:
            parent_id = frontier.pop()
            children = [
                child_id for child_id, parent_id_
                in parent_map.items() if parent_id_ == parent_id
            ]
            for child_id in children:
                if child_id not in descendant_ids:
                    descendant_ids.append(child_id)
                    frontier.append(child_id)

        targets = list(reversed(descendant_ids + [int(pid)]))
        handles = {}
        exited_ids = set()
        creation_times = {}
        try:
            for process_id in targets:
                handle = kernel32.OpenProcess(
                    PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE,
                    False,
                    int(process_id),
                )
                if not handle:
                    error = kernel32.GetLastError()
                    if error in (ERROR_INVALID_PARAMETER, ERROR_NOT_FOUND):
                        exited_ids.add(process_id)
                        continue
                    if error == ERROR_ACCESS_DENIED:
                        raise RuntimeError(
                            f"Unable to terminate Windows process {process_id}: "
                            "OpenProcess access denied")
                    raise RuntimeError(
                        f"Unable to inspect Windows process {process_id}: "
                        f"OpenProcess returned ambiguous state (error={error})")
                handles[process_id] = handle
                creation = (
                    ctypes.wintypes.FILETIME(),
                    ctypes.wintypes.FILETIME(),
                    ctypes.wintypes.FILETIME(),
                    ctypes.wintypes.FILETIME(),
                )
                identity_verified = kernel32.GetProcessTimes(
                    handle,
                    ctypes.byref(creation[0]),
                    ctypes.byref(creation[1]),
                    ctypes.byref(creation[2]),
                    ctypes.byref(creation[3]),
                )
                if not identity_verified:
                    error = kernel32.GetLastError()
                    raise RuntimeError(
                        f"Unable to verify Windows process identity for PID {process_id}: "
                        f"GetProcessTimes failed (error={error})")
                creation_part = creation[0]
                creation_times[process_id] = (
                    ((creation_part.dwLowDateTime & 0xFFFFFFFF) |
                     ((creation_part.dwHighDateTime & 0xFFFFFFFF) << 32))
                )

            for process_id in targets:
                if process_id in exited_ids:
                    continue
                handle = handles[process_id]
                terminated = kernel32.TerminateProcess(handle, 1)
                if not terminated:
                    error = kernel32.GetLastError()
                    raise RuntimeError(
                        f"TerminateProcess failed for Windows PID {process_id} "
                        f"(error={error})")

            end = time.perf_counter() + 3.0
            remaining = [
                process_id for process_id in targets
                if process_id not in exited_ids
            ]
        except BaseException:
            for handle in handles.values():
                try:
                    kernel32.CloseHandle(handle)
                except Exception:
                    pass
            raise

        while remaining and time.perf_counter() < end:
            still_running = []
            for process_id in remaining:
                handle = handles[process_id]
                current_creation = (
                    ctypes.wintypes.FILETIME(),
                    ctypes.wintypes.FILETIME(),
                    ctypes.wintypes.FILETIME(),
                    ctypes.wintypes.FILETIME(),
                )
                identity_verified = kernel32.GetProcessTimes(
                    handle,
                    ctypes.byref(current_creation[0]),
                    ctypes.byref(current_creation[1]),
                    ctypes.byref(current_creation[2]),
                    ctypes.byref(current_creation[3]),
                )
                if not identity_verified:
                    error = kernel32.GetLastError()
                    for retained_handle in handles.values():
                        try:
                            kernel32.CloseHandle(retained_handle)
                        except Exception:
                            pass
                    raise RuntimeError(
                        f"Unable to verify Windows process identity for PID {process_id}: "
                        f"GetProcessTimes failed (error={error})")
                current_creation_part = current_creation[0]
                current_values = (
                    ((current_creation_part.dwLowDateTime & 0xFFFFFFFF) |
                     ((current_creation_part.dwHighDateTime & 0xFFFFFFFF) << 32))
                )
                if current_values != creation_times[process_id]:
                    for retained_handle in handles.values():
                        try:
                            kernel32.CloseHandle(retained_handle)
                        except Exception:
                            pass
                    raise RuntimeError(
                        f"Unable to verify Windows process identity for PID {process_id}: "
                        "process identity changed while retained handle was held")
                exit_code = ctypes.wintypes.DWORD()
                exited = kernel32.GetExitCodeProcess(
                    handle, ctypes.byref(exit_code))
                if not exited:
                    error = kernel32.GetLastError()
                    for retained_handle in handles.values():
                        try:
                            kernel32.CloseHandle(retained_handle)
                        except Exception:
                            pass
                    raise RuntimeError(
                        f"Unable to verify Windows process {process_id}: GetExitCodeProcess failed "
                        f"(error={error})")
                if exit_code.value == STILL_ACTIVE:
                    still_running.append(process_id)
            remaining = still_running
            if remaining:
                time.sleep(0.05)
        for handle in handles.values():
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass
        if remaining:
            raise RuntimeError(
                f"Unable to verify Windows process termination for PIDs: {remaining}")
    else:
        import signal

        proc_root = Path("/proc")
        if not proc_root.is_dir():
            raise RuntimeError(
                f"Unable to verify POSIX process termination for PID {pid}: /proc unavailable")

        def _proc_stat(process_id):
            stat_path = proc_root / str(process_id) / "stat"
            try:
                stat = stat_path.read_text(encoding="utf-8")
            except FileNotFoundError:
                return None
            except (PermissionError, OSError) as exc:
                raise RuntimeError(
                    f"Unable to inspect POSIX process identity for PID {process_id}: "
                    f"{type(exc).__name__}") from exc
            close = stat.rfind(")")
            if close < 0:
                raise RuntimeError(
                    f"Unable to inspect POSIX process identity for PID {process_id}: malformed stat")
            fields = stat[close + 2:].split()
            if len(fields) < 20:
                raise RuntimeError(
                    f"Unable to inspect POSIX process identity for PID {process_id}: incomplete stat")
            state = fields[0]
            start_time = fields[19]
            return state, start_time

        def _proc_state(process_id):
            stat = _proc_stat(process_id)
            if stat is None:
                return "exited"
            state = stat[0]
            if state == "Z":
                return "exited"
            if state in {"R", "S", "D", "T", "t", "W", "I"}:
                return "alive"
            return f"ambiguous:unknown_state_{state}"

        def _children(process_id):
            task_root = proc_root / str(process_id) / "task"
            try:
                tasks = list(task_root.iterdir())
            except FileNotFoundError:
                if _proc_state(process_id) == "exited":
                    return []
                raise RuntimeError(
                    f"Unable to enumerate POSIX descendants for PID {process_id}: task directory unavailable")
            except (PermissionError, OSError) as exc:
                raise RuntimeError(
                    f"Unable to enumerate POSIX descendants for PID {process_id}: "
                    f"{type(exc).__name__}") from exc

            children = []
            for task in tasks:
                children_path = task / "children"
                try:
                    text = children_path.read_text(encoding="utf-8").strip()
                except FileNotFoundError:
                    continue
                except (PermissionError, OSError) as exc:
                    raise RuntimeError(
                        f"Unable to enumerate POSIX descendants for PID {process_id}: "
                        f"{type(exc).__name__}") from exc
                if not text:
                    continue
                try:
                    for value in text.split():
                        child = int(value)
                        if child not in children:
                            children.append(child)
                except ValueError as exc:
                    raise RuntimeError(
                        f"Unable to enumerate POSIX descendants for PID {process_id}: "
                        "malformed children data") from exc
            return children

        def _snapshot_tree(root_pid):
            state = _proc_state(root_pid)
            if state == "exited":
                raise RuntimeError(
                    f"Worker PID {root_pid} exited while process-tree completeness could not be established")
            if state.startswith("ambiguous"):
                raise RuntimeError(
                    f"Unable to verify POSIX process state for PID {root_pid}: {state}")

            identities = {}
            root_stat = _proc_stat(root_pid)
            if root_stat is None:
                raise RuntimeError(
                    f"Unable to verify POSIX process identity for worker PID {root_pid}")
            identities[root_pid] = root_stat

            descendants = []
            visited = set()
            frontier = [root_pid]
            while frontier:
                process_id = frontier.pop()
                if process_id in visited:
                    continue
                visited.add(process_id)
                for child in _children(process_id):
                    if child not in descendants:
                        descendants.append(child)
                    if child not in visited:
                        frontier.append(child)
                    child_stat = _proc_stat(child)
                    if child_stat is not None:
                        identities[child] = child_stat

            return descendants, identities

        descendants, identities = _snapshot_tree(pid)
        descendants_again, identities_again = _snapshot_tree(pid)

        known = set(descendants + [pid])
        known.update(descendants_again)
        identities.update(identities_again)

        def _terminate_pid(process_id):
            current_stat = _proc_stat(process_id)
            if current_stat is None:
                return
            if current_stat[0] == "Z":
                return
            expected = identities.get(process_id)
            if expected is None or current_stat != expected:
                raise RuntimeError(
                    f"POSIX PID identity mismatch or reuse detected for PID {process_id}")
            try:
                kill_signal = getattr(signal, "SIGKILL", getattr(signal, "SIGTERM", 15))
                os.kill(process_id, kill_signal)
            except ProcessLookupError:
                return
            except (PermissionError, OSError) as exc:
                raise RuntimeError(
                    f"Unable to terminate POSIX PID {process_id}: {exc}") from exc

        for process_id in [pid] + list(reversed(descendants)):
            current_stat = _proc_stat(process_id)
            if current_stat is not None and current_stat[0] != "Z":
                expected = identities.get(process_id)
                if expected is None or current_stat != expected:
                    raise RuntimeError(
                        f"POSIX PID identity mismatch or reuse detected for PID {process_id}")
                try:
                    os.kill(process_id, getattr(signal, "SIGTERM", 15))
                except ProcessLookupError:
                    pass
                except (PermissionError, OSError) as exc:
                    raise RuntimeError(
                        f"Unable to terminate POSIX PID {process_id}: {exc}") from exc

        graceful_end = time.perf_counter() + 2.0
        while time.perf_counter() < graceful_end:
            alive = []
            for process_id in known:
                stat = _proc_stat(process_id)
                if stat is not None and stat[0] != "Z":
                    alive.append(process_id)
            if not alive:
                return
            time.sleep(0.05)

        for process_id in [pid] + list(reversed(descendants)):
            _terminate_pid(process_id)

        end = time.perf_counter() + 3.0
        while time.perf_counter() < end:
            try:
                refreshed_descendants, refreshed_identites = _snapshot_tree(pid)
            except RuntimeError as exc:
                if "exited while" in str(exc):
                    worker_stat = _proc_stat(pid)
                    if worker_stat is not None and worker_stat[0] == "Z":
                        refreshed_descendants = list(known - {pid})
                        refreshed_identites = identities
                    else:
                        # The worker exiting may orphan descendants; never infer completeness.
                        raise RuntimeError(
                            f"Unable to establish POSIX process-tree completeness after "
                            f"worker PID {pid} exited") from exc

            new_ids = set(refreshed_descendants + [pid]) - known
            if new_ids:
                known.update(new_ids)
                for process_id, process_identity in refreshed_identites.items():
                    if process_id not in identities:
                        identities[process_id] = process_identity
                for process_id in reversed(sorted(new_ids)):
                    _terminate_pid(process_id)

            ambiguous = []
            alive = []
            for process_id in sorted(known):
                try:
                    stat = _proc_stat(process_id)
                except RuntimeError as exc:
                    ambiguous.append((process_id, str(exc)))
                    continue
                if stat is None:
                    continue
                expected = identities.get(process_id)
                if expected is not None and stat[1] != expected[1]:
                    raise RuntimeError(
                        f"POSIX PID identity mismatch or reuse detected for PID {process_id}")
                if stat[0] == "Z":
                    continue
                if stat[0] in {"R", "S", "D", "T", "t", "W", "I"}:
                    alive.append(process_id)
                else:
                    ambiguous.append((process_id, f"unknown_state_{stat[0]}"))
            if ambiguous:
                raise RuntimeError(
                    f"Unable to verify POSIX process state for PIDs "
                    f"{[item[0] for item in ambiguous]}")
            if not alive:
                return
            time.sleep(0.05)

        raise RuntimeError(
            f"Unable to verify POSIX process termination for PIDs: {alive}")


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


def _close_worker_ipc(result_queue):
    """Close multiprocessing IPC resources once, without waiting on a stuck feeder."""
    if result_queue is None:
        return
    try:
        result_queue.cancel_join_thread()
    except BaseException:
        pass
    try:
        result_queue.close()
    except BaseException:
        pass


def _join_worker_verified(process, timeout=5.0):
    """Reap a worker and verify both the handle and process-tree state."""
    pid = getattr(process, "pid", None)
    if pid is None:
        try:
            process.close()
        except (AttributeError, ValueError):
            pass
        return
    for phase in ("join", "terminate", "kill"):
        try:
            process.join(timeout=timeout)
        except BaseException as exc:
            raise RuntimeError(
                f"multiprocessing join failed for worker PID {pid}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        try:
            alive = process.is_alive()
        except BaseException as exc:
            raise RuntimeError(
                f"multiprocessing process state is ambiguous for worker PID {pid}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc
        if not alive:
            break
        if phase == "join":
            try:
                process.terminate()
            except (AttributeError, ProcessLookupError):
                pass
            except BaseException as exc:
                raise RuntimeError(
                    f"multiprocessing terminate failed for worker PID {pid}: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
        elif phase == "terminate":
            try:
                process.kill()
            except (AttributeError, ProcessLookupError):
                pass
            except BaseException as exc:
                raise RuntimeError(
                    f"multiprocessing kill failed for worker PID {pid}: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc
    else:
        try:
            import psutil
            if not psutil.pid_exists(pid):
                try:
                    process.close()
                except (AttributeError, ValueError):
                    pass
                return
        except ImportError:
            pass
        raise RuntimeError(
            f"worker PID {pid} remained alive after join, terminate, and kill fallbacks "
            f"(exitcode={getattr(process, 'exitcode', None)!r})"
        )

    exitcode = getattr(process, "exitcode", None)


def _cleanup_worker(process, result_queue):
    """Best-effort, idempotent process-tree cleanup with verified reaping."""
    pid = getattr(process, "pid", None)
    try:
        try:
            alive = process.is_alive()
        except BaseException:
            alive = True
        if alive:
            _terminate_process_tree(pid)
        _join_worker_verified(process, timeout=5.0)
    finally:
        _close_worker_ipc(result_queue)
        try:
            process.close()
        except (AttributeError, ValueError):
            pass
        except BaseException as exc:
            raise RuntimeError(
                f"could not close multiprocessing worker handle for PID {pid}: "
                f"{type(exc).__name__}: {exc}"
            ) from exc


def _run_protocol_with_timeout(ds, X, y, ft, repeat, fold, tr, te, cfg,
                               max_minutes, progress=None, worker_target=None):
    max_seconds = validate_max_minutes(max_minutes) * 60.0
    context = multiprocessing.get_context("spawn")
    result_queue = context.Queue()
    process = context.Process(
        target=worker_target or _protocol_worker,
        args=(ds, X, y, ft, repeat, fold, tr, te, dict(cfg), result_queue),
    )
    started = time.perf_counter()
    result = None
    error = None
    last_resource_sample = 0.0
    cleaned = False
    resource_path = (
        cfg.get("runtime_context", {}).get("resource_path")
        if isinstance(cfg.get("runtime_context"), dict)
        else None
    )

    try:
        process.start()
        while process.is_alive():
            elapsed = time.perf_counter() - started
            if elapsed - last_resource_sample >= 5.0:
                last_resource_sample = elapsed
                if resource_path:
                    try:
                        import psutil
                        worker_process = psutil.Process(process.pid)
                        descendants = worker_process.children(recursive=True)
                        worker_rss = worker_process.memory_info().rss
                        descendant_rss = 0
                        for descendant in descendants:
                            try:
                                descendant_rss += descendant.memory_info().rss
                            except psutil.Error:
                                pass
                        vm = psutil.virtual_memory()
                        _append_jsonl_atomic(Path(resource_path), {
                            "elapsed_s": round(elapsed, 3),
                            "worker_pid": process.pid,
                            "worker_rss_mb": round(worker_rss / (1024 * 1024), 3),
                            "descendant_rss_mb": round(descendant_rss / (1024 * 1024), 3),
                            "available_ram_mb": round(vm.available / (1024 * 1024), 3),
                            "memory_percent": vm.percent,
                            "cpu_percent": psutil.cpu_percent(interval=0.0),
                            "worker_alive": process.is_alive(),
                        })
                    except Exception:
                        pass
            if elapsed >= max_seconds:
                timeout_elapsed = elapsed
                try:
                    _terminate_process_tree(process.pid)
                    _join_worker_verified(process, timeout=5.0)
                except BaseException as exc:
                    raise _UnsafeProcessTermination(
                        process.pid,
                        f"verified termination failed: "
                        f"{type(exc).__name__}: {exc}",
                    ) from exc
                cleaned = True
                durable_diagnostics = None
                diagnostics_path = (
                    cfg.get("runtime_context", {}).get("diagnostics_path")
                    if isinstance(cfg.get("runtime_context"), dict)
                    else None
                )
                if diagnostics_path:
                    try:
                        durable_diagnostics = json.loads(
                            Path(diagnostics_path).read_text(encoding="utf-8")
                        )
                    except Exception:
                        durable_diagnostics = None
                raise _PilotTimeout(
                    timeout_elapsed,
                    max_minutes,
                    worker_pid=process.pid,
                    durable_diagnostics=durable_diagnostics,
                )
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

        _join_worker_verified(process, timeout=5.0)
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
            raise _PilotTimeout(elapsed, max_minutes, worker_pid=process.pid)
        if error is not None:
            raise RuntimeError(error["error"] + "\n" + error["traceback"])
        if result is None:
            raise RuntimeError(
                f"Pilot protocol process exited without a result "
                f"(exitcode={process.exitcode})")
        cleaned = True
        _close_worker_ipc(result_queue)
        try:
            process.close()
        except (AttributeError, ValueError):
            pass
        return result, elapsed
    except KeyboardInterrupt as exc:
        try:
            _cleanup_worker(process, result_queue)
            cleaned = True
        except BaseException as cleanup_exc:
            raise _UnsafeProcessTermination(
                process.pid,
                f"parent interruption cleanup failed: "
                f"{type(cleanup_exc).__name__}: {cleanup_exc}",
            ) from exc
        raise
    except _PilotTimeout:
        if not cleaned:
            try:
                _cleanup_worker(process, result_queue)
            except BaseException as cleanup_exc:
                raise _UnsafeProcessTermination(
                    process.pid,
                    f"timeout cleanup failed: "
                    f"{type(cleanup_exc).__name__}: {cleanup_exc}",
                ) from cleanup_exc
        else:
            _close_worker_ipc(result_queue)
            try:
                process.close()
            except (AttributeError, ValueError):
                pass
        raise
    except _UnsafeProcessTermination:
        if not cleaned:
            try:
                _cleanup_worker(process, result_queue)
            except BaseException:
                pass
        raise
    except BaseException as exc:
        try:
            _cleanup_worker(process, result_queue)
            cleaned = True
        except BaseException as cleanup_exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                try:
                    raise _UnsafeProcessTermination(
                        process.pid,
                        f"parent interruption cleanup failed: "
                        f"{type(cleanup_exc).__name__}: {cleanup_exc}",
                    ) from exc
                except _UnsafeProcessTermination:
                    raise
            raise
        raise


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


def _validate_isolated_pilot_result(path: Path, ds: str, repeat: int,
                                    fold: int, alpha: float):
    return validate_strict_unit(
        path,
        ("primary", ds, repeat, fold, alpha),
        manifest_path=ROOT / "experiments" / "expected_unit_manifest.csv",
        repository_root=ROOT,
    )


def add_isolated_pilot_provenance(result: dict, ds: str, repeat: int,
                                  fold: int, alpha: float,
                                  repository_root: Path = None) -> dict:
    """Add authoritative provenance without changing the scientific payload."""
    root = ROOT if repository_root is None else Path(repository_root)
    seed_information = result.get("runtime_instrumentation", {}).get(
        "seed_information", {}
    )
    try:
        inner_seed = seed_information["inner_seed"]
        mi_seed = seed_information["mi_seed"]
    except KeyError as exc:
        raise ValueError(
            f"Isolated pilot seed evidence is missing: {exc.args[0]}"
        ) from exc

    result.update(
        dataset_provenance=dataset_provenance(ds, root),
        config_fingerprint=configuration_fingerprint(),
        seed_provenance=build_seed_provenance(
            "primary",
            ds,
            repeat,
            fold,
            alpha,
            inner_seed,
            mi_seed,
        ),
    )
    return result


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
    diagnostics_path = output / "runtime_diagnostics.json"
    report_path = output / "PILOT_REPORT.json"
    progress_path.touch(exist_ok=True)
    rss_path.touch(exist_ok=True)
    cfg_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()
    dataset_path = ROOT / "data" / "raw" / "Diabetes" / "diabetes_data_upload.csv"
    dataset_hash = _sha256_file(dataset_path)
    production_config_hash = _sha256_file(ROOT / "configs" / "protocol_config.yaml")
    executable_hash = _sha256_file(Path(sys.executable))

    pilot_config = {
        "pilot": True,
        "isolated": True,
        "dataset": ds,
        "dataset_hash": dataset_hash,
        "executable": sys.executable,
        "executable_hash": executable_hash,
        "repeat": repeat,
        "fold": fold,
        "alpha": alpha,
        "config": cfg,
        "config_hash": cfg_hash,
        "production_config_hash": production_config_hash,
        "seed_information": {
            "global_seed": P["global_seed"],
            "outer_seed": P["validation"]["outer_seed"],
            "inner_splits": P["validation"]["inner_splits"],
            "fitness_splits": P["validation"]["fitness_splits"],
        },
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
        "production_config_hash": production_config_hash,
        "dataset_hash": dataset_hash,
        "executable": sys.executable,
        "executable_hash": executable_hash,
        "seed_information": pilot_config["seed_information"],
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
            dict(
                cfg,
                alpha_primary=alpha,
                runtime_context={
                    "production_config_hash": production_config_hash,
                    "dataset_hash": dataset_hash,
                    "diagnostics_path": str(diagnostics_path),
                }),
            max_minutes, progress=progress)
        result["fold_runtime_s"] = fold_runtime
        result.update(
            experiment="primary",
            complete=True,
            config=dict(cfg, alpha_primary=alpha),
            finished_at=dt.datetime.now().isoformat(timespec="seconds"),
        )
        add_isolated_pilot_provenance(
            result,
            ds,
            repeat,
            fold,
            alpha,
        )
        monitor.stop()
        runtime = time.perf_counter() - started
        _atomic_json(result_path, result)
        strict_validation = _validate_isolated_pilot_result(
            result_path, ds, repeat, fold, alpha,
        )
        if not strict_validation.valid:
            reason = "; ".join(strict_validation.reasons)
            report.update(
                status="VALIDATION_FAILED",
                complete=False,
                runtime_s=runtime,
                fold_runtime_s=fold_runtime,
                peak_rss_mb=monitor.peak_rss_mb,
                worker_pid=result.get("runtime_instrumentation", {}).get("worker", {}).get("pid"),
                strict_validation=strict_validation.as_dict(),
                error=f"Strict isolated pilot result validation failed: {reason}",
                finished_at=dt.datetime.now().isoformat(timespec="seconds"),
            )
            _atomic_json(report_path, report)
            failed_result = dict(result)
            failed_result.update(
                status="failed",
                complete=False,
                error=report["error"],
                strict_validation=strict_validation.as_dict(),
            )
            _atomic_json(result_path, failed_result)
            return dict(
                status="validation_failed",
                seconds=runtime,
                out=result_path,
                reasons=strict_validation.reasons,
            )
        report.update(
            status="COMPLETE",
            complete=True,
            runtime_s=runtime,
            fold_runtime_s=fold_runtime,
            peak_rss_mb=monitor.peak_rss_mb,
            worker_pid=result.get("runtime_instrumentation", {}).get("worker", {}).get("pid"),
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
        durable_diagnostics = None
        if diagnostics_path.exists():
            try:
                durable_diagnostics = json.loads(
                    diagnostics_path.read_text(encoding="utf-8"))
            except Exception:
                durable_diagnostics = None
        report.update(
            status="TIMEOUT",
            complete=False,
            runtime_s=runtime,
            elapsed_s=exc.elapsed_s,
            max_minutes=exc.max_minutes,
            fold_runtime_s=exc.elapsed_s,
            peak_rss_mb=monitor.peak_rss_mb,
            worker_pid=exc.worker_pid,
            diagnostic_counter_file=str(diagnostics_path),
            durable_diagnostics=durable_diagnostics,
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
            "worker_pid": exc.worker_pid,
            "executable_hash": executable_hash,
            "production_config_hash": production_config_hash,
            "dataset_hash": dataset_hash,
            "diagnostic_counter_file": str(diagnostics_path),
            "durable_diagnostics": durable_diagnostics,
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


def _probe_unit_lock_kernel(lock_file: Path) -> tuple[str, str | None]:
    if not lock_file.exists():
        return "absent", None
    if os.name == "nt":
        import ctypes
        import ctypes.wintypes
        kernel32 = ctypes.windll.kernel32
        GENERIC_READ = 0x80000000
        GENERIC_WRITE = 0x40000000
        OPEN_EXISTING = 3
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
        kernel32.CreateFileW.argtypes = [
            ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p
        ]
        kernel32.CreateFileW.restype = ctypes.c_void_p
        kernel32.SetLastError(0)
        handle = kernel32.CreateFileW(
            str(lock_file),
            GENERIC_READ | GENERIC_WRITE,
            0,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        if isinstance(handle, ctypes.c_void_p):
            handle = handle.value
        if not handle or handle == INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error()
            if error == 32:  # ERROR_SHARING_VIOLATION
                return "held", "windows_lock_held_sharing_violation"
            return "held", f"windows_lock_probe_held_or_denied_{error}"

        class OVERLAPPED(ctypes.Structure):
            _fields_ = [
                ("Internal", ctypes.c_void_p),
                ("InternalHigh", ctypes.c_void_p),
                ("Offset", ctypes.c_ulong),
                ("OffsetHigh", ctypes.c_ulong),
                ("hEvent", ctypes.c_void_p),
            ]
        overlapped = OVERLAPPED()
        kernel32.LockFileEx.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p
        ]
        kernel32.LockFileEx.restype = ctypes.c_int
        kernel32.UnlockFileEx.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_ulong, ctypes.c_void_p
        ]
        kernel32.UnlockFileEx.restype = ctypes.c_int
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        locked = kernel32.LockFileEx(
            handle, 0x00000002, 0, 1, 0, ctypes.byref(overlapped)
        )
        if not locked:
            error = ctypes.get_last_error()
            kernel32.CloseHandle(handle)
            return "held", f"windows_lock_held_{error}"
        kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped))
        kernel32.CloseHandle(handle)
        return "free", None

    try:
        import fcntl
        fd = os.open(str(lock_file), os.O_RDWR)
    except PermissionError as exc:
        return "manual_recovery", f"flock_probe_permission_{type(exc).__name__}"
    except Exception as exc:
        return "manual_recovery", f"flock_probe_error_{type(exc).__name__}"
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return "held", "flock_held"
    except Exception as exc:
        os.close(fd)
        return "manual_recovery", f"flock_probe_error_{type(exc).__name__}"
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
    return "free", None


def _valid_released_lock_record(record: dict, identity: tuple) -> bool:
    if not isinstance(record, dict):
        return False
    owner_pid = record.get("owner_pid")
    attempt_identity = record.get("attempt_identity")
    acquired_at = record.get("acquired_at")
    released_at = record.get("released_at")
    return (
        record.get("released") is True
        and strict_identity_matches(record.get("unit_identity"), identity)
        and isinstance(owner_pid, int)
        and not isinstance(owner_pid, bool)
        and owner_pid > 0
        and isinstance(attempt_identity, str)
        and bool(attempt_identity)
        and isinstance(acquired_at, str)
        and bool(acquired_at)
        and isinstance(released_at, str)
        and bool(released_at)
    )


def reconcile_canonical_units(results_root: Path, manifest_path: Path,
                              lifecycle_root: Path, lock_root: Path) -> dict:
    from src.reporting.analyze import validate_expected_unit_manifest

    manifest = validate_expected_unit_manifest(Path(manifest_path))
    rows = []
    for row in manifest.itertuples(index=False):
        identity = identity_tuple(
            row.experiment, row.dataset, row.repeat, row.fold, row.alpha,
        )
        suffix = "" if identity[0] == "primary" else f"_a{int(round(identity[4] * 100)):03d}"
        result_path = (Path(results_root) / identity[0] / identity[1]
                       / f"r{identity[2]}_f{identity[3]}{suffix}.json")
        validation = validate_strict_unit(
            result_path, identity,
            manifest_path=manifest_path,
            results_root=results_root,
            repository_root=ROOT,
        )
        if validation.valid:
            status = "completed_valid_skip"
            action = "skip"
        elif not result_path.exists():
            status = "missing_retryable"
            action = "retry"
        else:
            status = "invalid_retryable"
            action = "retry_after_lock_recovery"

        slug = (f"{identity[0]}__{identity[1]}__r{identity[2]}__f{identity[3]}"
                f"__a{int(round(identity[4] * 100)):03d}")
        lifecycle_file = Path(lifecycle_root) / f"{slug}.json"
        lifecycle = read_json(lifecycle_file) if lifecycle_file.exists() else None
        lifecycle_status = "missing"
        if isinstance(lifecycle, dict):
            lifecycle_status = lifecycle.get("state", "unknown")
            if lifecycle_status == "RUNNING":
                owner_status, alive = process_alive(lifecycle.get("process_id"))
                if alive:
                    action = "manual_recovery_live_owner"
                    status = "manual_recovery"
                elif owner_status == "dead":
                    owner_identity = lifecycle.get("process_identity")
                    if (isinstance(owner_identity, dict)
                            and owner_identity.get("pid") == lifecycle.get("process_id")):
                        action = "retry_abandoned_running"
                    else:
                        action = "manual_recovery_unverified_owner"
                        status = "manual_recovery"
                else:
                    action = "manual_recovery_ambiguous_owner"
                    status = "manual_recovery"

        lock_file = Path(lock_root) / f"{slug}.lock"
        lock_status = "absent"
        lock_owner_status = None
        if lock_file.exists():
            lock_record = read_json(lock_file)
            if not isinstance(lock_record, dict):
                kernel_state, kernel_detail = _probe_unit_lock_kernel(lock_file)
                if kernel_state == "held":
                    lock_status = "live_owner"
                    lock_owner_status = kernel_detail or "kernel_lock_held"
                    if status != "completed_valid_skip":
                        action = "manual_recovery_live_owner"
                else:
                    lock_status = "manual_recovery_ambiguous"
                    lock_owner_status = "unreadable"
                    action = "manual_recovery"
            else:
                recorded_identity = lock_record.get("unit_identity")
                identity_matches = strict_identity_matches(recorded_identity, identity)
                if not identity_matches:
                    lock_status = "manual_recovery_identity_mismatch"
                    lock_owner_status = "identity_mismatch"
                    action = "manual_recovery"
                elif lock_record.get("released") is True:
                    if not _valid_released_lock_record(lock_record, identity):
                        lock_status = "manual_recovery_malformed_released_record"
                        lock_owner_status = "malformed_released_record"
                        action = "manual_recovery"
                    else:
                        kernel_state, kernel_detail = _probe_unit_lock_kernel(lock_file)
                        if kernel_state == "held":
                            lock_status = "live_owner"
                            lock_owner_status = kernel_detail or "kernel_lock_held"
                            if status != "completed_valid_skip":
                                action = "manual_recovery_live_owner"
                        elif kernel_state == "free":
                            lock_status = "released"
                            lock_owner_status = "not_applicable_released"
                        else:
                            lock_status = "manual_recovery"
                            lock_owner_status = kernel_detail or "ambiguous_kernel_lock"
                            action = "manual_recovery"
                else:
                    lock_owner_status, alive = process_alive(lock_record.get("owner_pid"))
                    owner_identity = lock_record.get("owner_process_identity")
                    if alive:
                        lock_status = "live_owner"
                    elif lock_owner_status == "dead":
                        if (isinstance(owner_identity, dict)
                                and owner_identity.get("pid") == lock_record.get("owner_pid")):
                            lock_status = "stale_owner"
                        else:
                            lock_status = "manual_recovery"
                            lock_owner_status = "owner_process_identity_missing"
                    else:
                        lock_status = "manual_recovery"
                if lock_status == "live_owner" and status != "completed_valid_skip":
                    action = "manual_recovery_live_owner"
                elif lock_status.startswith("manual_recovery"):
                    action = "manual_recovery"

        rows.append({
            "identity": list(identity),
            "result_path": str(result_path),
            "strict_valid": validation.valid,
            "strict_reasons": validation.reasons,
            "status": status,
            "action": action,
            "lifecycle_status": lifecycle_status,
            "lock_status": lock_status,
            "lock_owner_status": lock_owner_status,
        })

    abandoned = detect_abandoned_running(Path(lifecycle_root))
    temporaries = find_orphan_temporaries(Path(results_root))
    report = {
        "generated_at": utc_now() if False else dt.datetime.now().isoformat(timespec="seconds"),
        "manifest_units": len(rows),
        "completed_valid": sum(row["strict_valid"] for row in rows),
        "retryable": sum(row["action"].startswith("retry") for row in rows),
        "manual_recovery": sum(row["action"].startswith("manual_recovery") or row["status"] == "manual_recovery" for row in rows),
        "units": rows,
        "abandoned_running": abandoned,
        "orphan_temporaries": temporaries,
    }
    if len(rows) != 40:
        raise RuntimeError("Reconciliation requires exactly 40 canonical manifest units")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", default="primary")
    ap.add_argument("--datasets", nargs="*")
    ap.add_argument("--config", default=str(ROOT / "configs" / "protocol_config.yaml"))
    ap.add_argument(
        "--max-minutes",
        type=float,
        default=300,
        help="per-unit wall-time limit; 300 minutes is the evidence-based production default",
    )
    ap.add_argument("--n-jobs", type=int, default=1)
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--pipeline", choices=["legacy", "protocol"], default="protocol")
    ap.add_argument("--budget", type=int)   # dry-run overrides only (synthetic)
    ap.add_argument("--runs", type=int)
    ap.add_argument("--production-pilot", action="store_true")
    ap.add_argument("--dataset")
    ap.add_argument("--repeat", type=int)
    ap.add_argument("--fold", type=int)
    ap.add_argument("--output")
    ap.add_argument("--unit-timeout-minutes", type=float, default=None,
                    help="per-canonical-unit timeout; defaults to --max-minutes")
    ap.add_argument("--reconcile-only", action="store_true",
                    help="inspect manifest, results, lifecycle, locks, and temporary files without launching units")
    ap.add_argument("--worker-id",
                    help="isolated parallel-worker identifier, for example worker_1")
    ap.add_argument("--units-file",
                    help="CSV containing the canonical unit subset assigned to this worker")
    ap.add_argument("--staging-root",
                    help="root for isolated parallel worker staging; workers must use separate roots")
    ap.add_argument("--merge-staging", nargs="+",
                    help="merge completed isolated worker roots after all workers finish")
    ap.add_argument("--dry-run", action="store_true",
                    help="validate isolated worker assignment without loading datasets or launching units")
    ap.add_argument("--validate-config", action="store_true",
                    help="validate and print the approved protocol configuration without running units")
    a = ap.parse_args()
    if a.unit_timeout_minutes is not None:
        try:
            validate_max_minutes(a.unit_timeout_minutes)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    unit_timeout_minutes = (
        float(a.unit_timeout_minutes) if a.unit_timeout_minutes is not None
        else float(a.max_minutes)
    )
    if a.merge_staging:
        if a.synthetic or a.production_pilot or a.reconcile_only or a.budget or a.runs:
            raise ValueError("--merge-staging is a post-execution offline operation")
        from src.execution.parallel_staging import merge_staged_results

        staged_roots = [Path(p) for p in a.merge_staging]
        report = merge_staged_results(
            staged_roots,
            ROOT / "experiments" / "expected_unit_manifest.csv",
            ROOT / "experiments" / "results_raw",
            ROOT,
        )
        report_path = ROOT / "experiments" / "parallel_merge_report.json"
        atomic_json(report_path, report)
        print(json.dumps(report, indent=2), flush=True)
        return 0 if not report["duplicates"] and not report["rejected"] else 1
    P = yaml.safe_load(open(a.config))
    if a.dry_run:
        if not (a.staging_root and a.worker_id and a.units_file):
            raise ValueError("--dry-run requires --staging-root, --worker-id, and --units-file")
        if a.synthetic or a.production_pilot or a.reconcile_only or a.budget or a.runs:
            raise ValueError("--dry-run accepts no execution or override options")
        from src.execution.parallel_staging import load_assignment, sha256_file

        assignment = load_assignment(
            ROOT / "experiments" / "expected_unit_manifest.csv",
            Path(a.units_file),
        )
        excluded = (
            (assignment["dataset"].astype(str) == "early_diabetes_uci_529")
            & (assignment["repeat"].astype(int) == 0)
            & (assignment["fold"].astype(int) == 0)
        )
        if bool(excluded.any()):
            raise ValueError("Worker assignment contains an excluded Diabetes repeat-0/fold-0 unit")

        primary = assignment.loc[assignment["experiment"].astype(str) == "primary"]
        sensitivity = assignment.loc[assignment["experiment"].astype(str) == "sens_alpha"]
        report = {
            "dry_run": True,
            "worker_id": a.worker_id,
            "staging_root": str(Path(a.staging_root)),
            "units_file": str(Path(a.units_file)),
            "assignment_sha256": sha256_file(Path(a.units_file)),
            "real_dataset_load": False,
            "outer_test_vault_access": False,
            "real_experiment_started": False,
            "assignment_units": len(assignment),
            "primary_units": len(primary),
            "sens_alpha_units": len(sensitivity),
            "selected_experiment": a.exp,
            "selected_units": len(
                assignment.loc[assignment["experiment"].astype(str) == str(a.exp)]
            ),
            "excluded_diabetes_r0_f0_units": 0,
        }
        print(json.dumps(report, indent=2), flush=True)
        return 0
    if a.reconcile_only:
        if a.synthetic or a.production_pilot or a.budget or a.runs:
            raise ValueError("--reconcile-only accepts no execution or synthetic options")
        results_root = ROOT / "experiments" / "results_raw"
        lifecycle_root = ROOT / "experiments" / "lifecycle"
        lock_root = ROOT / "experiments" / "locks"
        report = reconcile_canonical_units(
            results_root,
            ROOT / "experiments" / "expected_unit_manifest.csv",
            lifecycle_root,
            lock_root,
        )
        report_path = ROOT / "experiments" / "reconciliation_6c.json"
        atomic_json(report_path, report)
        print(json.dumps(report, indent=2), flush=True)
        return 0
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
               per_run_eval_model=P["models"]["per_run_eval_model"], shap_models=P["models"]["shap"],
               exact_fit_cache=False, n_jobs=1)
    if P["models"].get("fitness_rf_trees") != cfg["fitness_n_estimators"]:
        raise ValueError("models.fitness_rf_trees and feature_selection.fitness_n_estimators must match")
    if cfg["budget"] != 300:
        raise ValueError("Protocol candidate_requests must be 300")
    if cfg["inner_validation_rf_trees"] != 300 or cfg["final_rf_trees"] != 300:
        raise ValueError("Protocol inner/final RF roles must use 300 trees")
    if a.pipeline == "protocol" and a.n_jobs != 1:
        raise ValueError("Protocol execution requires --n-jobs 1")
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
    assignment = None
    worker_layout = None
    if a.staging_root or a.worker_id or a.units_file:
        if not (a.staging_root and a.worker_id and a.units_file):
            raise ValueError("--staging-root, --worker-id, and --units-file must be used together")
        if a.synthetic:
            raise ValueError("Parallel staging is restricted to real-data execution")
        from src.execution.parallel_staging import load_assignment, staging_layout, sha256_file

        assignment = load_assignment(
            ROOT / "experiments" / "expected_unit_manifest.csv",
            Path(a.units_file),
        )
        worker_layout = staging_layout(Path(a.staging_root), a.worker_id)
        worker_layout["root"].mkdir(parents=True, exist_ok=True)
        assignment.to_csv(worker_layout["assignment"], index=False)
        assignment_sha = sha256_file(worker_layout["assignment"])
        try:
            git_commit = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(ROOT),
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        except Exception:
            git_commit = "unknown"
        runtime_identity = {
            "hostname": socket.gethostname(),
            "python": sys.version.split()[0],
            "platform": sys.platform,
        }
    else:
        assignment_sha = None
        git_commit = None
        runtime_identity = None

    if worker_layout is not None:
        base = worker_layout["results"] / a.exp
        log_dir = worker_layout["logs"]
    else:
        base = ROOT / "experiments" / ("results_raw_synthetic" if a.synthetic else "results_raw") / a.exp
        log_dir = ROOT / "experiments" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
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
                if assignment is not None:
                    selected = (
                        (assignment["experiment"].astype(str) == str(a.exp))
                        & (assignment["dataset"].astype(str) == str(ds))
                        & (assignment["repeat"].astype(int) == int(rep))
                        & (assignment["fold"].astype(int) == int(fold))
                        & (assignment["alpha"].astype(float).map(lambda x: abs(x - float(alpha)) <= 1e-12))
                    )
                    if not bool(selected.any()):
                        continue
                unit_cfg = dict(cfg, alpha_primary=alpha)
                suffix = "" if a.exp == "primary" else f"_a{int(round(alpha * 100)):03d}"
                out = base / ds / f"r{rep}_f{fold}{suffix}.json"
                if out.exists():
                    if a.synthetic:
                        try:
                            if json.loads(out.read_text()).get("complete"):
                                continue
                        except Exception:
                            pass
                    else:
                        strict = validate_strict_unit(
                            out,
                            (a.exp, ds, rep, fold, alpha),
                            results_root=(worker_layout["results"] if worker_layout is not None
                                          else ROOT / "experiments" / "results_raw"),
                            repository_root=ROOT,
                        )
                        if strict.valid:
                            continue
                units.append((a.exp, ds, rep, fold, tr.tolist(), te.tolist(), unit_cfg,
                              out, log_dir, a.synthetic, a.pipeline,
                              unit_timeout_minutes,
                              (worker_layout["lifecycle"] if worker_layout is not None
                               else ROOT / "experiments" / "lifecycle"),
                              (worker_layout["locks"] if worker_layout is not None
                               else ROOT / "experiments" / "locks"),
                              a.worker_id if worker_layout is not None else None,
                              assignment_sha,
                              git_commit,
                              runtime_identity,
                              (worker_layout["results"] if worker_layout is not None
                               else ROOT / "experiments" / "results_raw")))
    print(f"{len(units)} units to run (config {cfg_hash})", flush=True)
    t_start = time.time()
    if worker_layout is not None:
        man = worker_layout["manifest"]
    else:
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
                                _manifest_path(u[7]), dt.datetime.now().isoformat(timespec="seconds")])
                    print(f"{u[0]} {u[1]} r{u[2]} f{u[3]}: {r['status']} {r['seconds']:.0f}s", flush=True)
            i += a.n_jobs


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
