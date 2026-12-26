"""Nested cross-validation for one outer fold.

Information flow (all learned steps use outer-training rows only):
  outer split -> inner StratifiedKFold on outer-train
    * inner preprocessing fitted per inner-train fold (fold_safe)
    * MI baseline: MI ranking fitted per inner-train fold; k chosen by inner MCC
    * hybrid pre-filter: MI ranking fitted on the outer-train partition
    * wrapper fitness: mean inner-CV MCC of the fitness RF
  -> refit preprocessing on full outer-train, train final classifiers on the
     selected predictors, predict the untouched outer-test fold once.
The outer-test rows are used only inside `fit_transform_fold(..., X_test)` as the
transform target and in the final predict/metrics/SHAP calls.
"""
from __future__ import annotations

import math
import time
import zlib
import os
import sys
import hashlib
import json
import tempfile

import numpy as np
from sklearn.model_selection import StratifiedKFold, StratifiedGroupKFold

from ..feature_selection.fitness import (InnerCVEvaluator, FoldSpecificCVEvaluator,
                                         make_fitness_classifier, safe_mcc)
from ..feature_selection.mi import k_grid, mi_scores, mi_rank, top_k_mask
from ..feature_selection.optimizers import OPTIMIZERS
from ..models.factory import make_final
from ..preprocessing.fold_safe import fit_transform_fold
from ..splits import partition_fingerprint
from .outer_test_guard import OuterTestVault
from .metrics import binary_metrics


def derive_seed(*parts) -> int:
    return zlib.crc32("|".join(map(str, parts)).encode()) % (2**31 - 1)


class _RuntimeTimeline:
    def __init__(self):
        self.events = {}
        self.active = {}

    def start(self, name, **attributes):
        record = {
            "name": name,
            "start_ns": time.time_ns(),
            "start_monotonic_ns": time.perf_counter_ns(),
            "attributes": attributes,
        }
        self.active[name] = record
        return record

    def end(self, name, **attributes):
        record = self.active.pop(name, None)
        if record is None:
            record = {"name": name, "attributes": {}}
        record["end_ns"] = time.time_ns()
        record["end_monotonic_ns"] = time.perf_counter_ns()
        record.setdefault("start_ns", record["end_ns"])
        record.setdefault("start_monotonic_ns", record["end_monotonic_ns"])
        record["elapsed_s"] = (
            record["end_monotonic_ns"] - record["start_monotonic_ns"]) / 1e9
        record["attributes"].update(attributes)
        self.events.setdefault(name, []).append(record)
        return record

    def add_interval(self, name, start_ns, end_ns, **attributes):
        self.events.setdefault(name, []).append({
            "name": name,
            "start_ns": start_ns,
            "start_monotonic_ns": start_ns,
            "end_ns": end_ns,
            "end_monotonic_ns": end_ns,
            "elapsed_s": max(0.0, (end_ns - start_ns) / 1e9),
            "attributes": attributes,
        })

    def snapshot(self):
        return {
            name: [dict(record) for record in records]
            for name, records in self.events.items()
        }


class _DurableDiagnostics:
    """Batched, atomic snapshots for timeout-preserved worker counters."""

    def __init__(self, path):
        self.path = path
        self.counters = {
            "candidate_requests": 0,
            "unique_evaluations": 0,
            "cache_hits": 0,
            "actual_rf_fits": 0,
            "cumulative_rf_fit_time_s": 0.0,
            "cumulative_cache_lookup_time_s": 0.0,
            "cumulative_fitness_aggregation_time_s": 0.0,
            "optimizer_run_elapsed_s": 0.0,
            "last_completed_stage": "worker_started",
        }
        self.events_since_snapshot = 0
        self.snapshot()

    def update(self, event):
        for key, value in event.items():
            if key.endswith("_delta_s"):
                target = {
                    "cache_lookup_delta_s": "cumulative_cache_lookup_time_s",
                    "cumulative_rf_fit_time_delta_s": "cumulative_rf_fit_time_s",
                    "fitness_aggregation_delta_s": "cumulative_fitness_aggregation_time_s",
                }[key]
                self.counters[target] = float(self.counters[target]) + float(value)
            elif key.endswith("_delta"):
                target = {
                    "candidate_requests_delta": "candidate_requests",
                    "unique_evaluations_delta": "unique_evaluations",
                    "cache_hits_delta": "cache_hits",
                    "actual_rf_fits_delta": "actual_rf_fits",
                }[key]
                self.counters[target] += int(value)
            elif key == "optimizer_run_elapsed_s":
                self.counters["optimizer_run_elapsed_s"] = (
                    float(self.counters["optimizer_run_elapsed_s"]) + float(value)
                )
            elif key == "last_completed_stage":
                self.counters["last_completed_stage"] = str(value)
        self.events_since_snapshot += 1
        if self.events_since_snapshot >= 25:
            self.snapshot()

    def complete_stage(self, stage):
        self.counters["last_completed_stage"] = str(stage)
        self.snapshot()

    def complete_optimizer(self, elapsed_s):
        self.counters["optimizer_run_elapsed_s"] = (
            float(self.counters["optimizer_run_elapsed_s"]) + float(elapsed_s)
        )
        self.snapshot()

    def snapshot(self):
        if self.path is None:
            return
        path = os.path.abspath(os.fspath(self.path))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, temp_path = tempfile.mkstemp(prefix=".runtime_diagnostics.",
                                         suffix=".tmp", dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(dict(self.counters), stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, path)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
        self.events_since_snapshot = 0


def _mask_names(mask, names):
    return [n for n, b in zip(names, mask) if b]


def _shap_by_original(model, fm, mask, X_explain):
    """Mean |SHAP| per original predictor (one-hot columns summed per sample
    before taking |.|) for the positive class, TreeExplainer (tree_path_dependent)."""
    import shap
    expl = shap.TreeExplainer(model)
    sv = expl.shap_values(X_explain)
    sv = np.asarray(sv)
    if sv.ndim == 3:            # (n, cols, classes) for sklearn RF
        sv = sv[:, :, 1]
    names = _mask_names(mask, fm.original_names)
    out, start = {}, 0
    for j in np.flatnonzero(mask):
        w = len(fm.groups[j])
        out[fm.original_names[j]] = float(np.abs(sv[:, start:start + w].sum(axis=1)).mean())
        start += w
    assert start == sv.shape[1] and len(out) == len(names)
    return out, sv


def _protocol_shap_by_original(model, fm, mask, X_outer_train, dataset, repeat, fold, method,
                               alpha=None):
    """Generate protocol SHAP only from outer-training observations."""
    base = {
        "dataset": dataset, "repeat": repeat, "fold": fold, "method": method, "alpha": alpha,
        "explainer_type": "shap.TreeExplainer(tree_path_dependent)",
        "background_provenance": "outer_training_encoded_matrix; TreeExplainer tree_path_dependent background not separately sampled",
        "explanation_provenance": "outer_training_encoded_matrix",
        "selected_features": _mask_names(mask, fm.original_names),
        "outer_test_observations_used": False,
    }
    try:
        import shap
        expl = shap.TreeExplainer(model)
        sv = expl.shap_values(X_outer_train)
        if isinstance(sv, list):
            sv = np.asarray(sv[1] if len(sv) > 1 else sv[0])
        else:
            sv = np.asarray(sv)
        if sv.ndim == 3:
            sv = sv[:, :, 1]
        imp = {}
        start = 0
        for j in np.flatnonzero(mask):
            w = len(fm.groups[j])
            imp[fm.original_names[j]] = float(np.abs(sv[:, start:start + w].sum(axis=1)).mean())
            start += w
        if start != sv.shape[1]:
            raise RuntimeError(f"SHAP column count mismatch: accounted={start}, returned={sv.shape[1]}")
        return {**base, "status": "complete", "mean_abs_shap": imp}
    except Exception as exc:
        return {**base, "status": "failed", "mean_abs_shap": {},
                "error": f"{type(exc).__name__}: {exc}"}


def run_outer_fold(ds, X, y, ftypes, rep, fold, tr_idx, te_idx, cfg, log=print):
    t_fold = time.perf_counter()
    gseed = cfg["global_seed"]
    names = list(X.columns)
    p = len(names)
    Xtr, Xte = X.iloc[tr_idx].reset_index(drop=True), X.iloc[te_idx].reset_index(drop=True)
    ytr, yte = y[tr_idx], y[te_idx]

    inner = StratifiedKFold(cfg["inner_splits"], shuffle=True,
                            random_state=derive_seed(gseed, ds, rep, fold, "inner"))
    inner_splits = list(inner.split(np.zeros(len(ytr)), ytr))
    inner_folds = [(fit_transform_fold(Xtr.iloc[a].reset_index(drop=True),
                                       Xtr.iloc[b].reset_index(drop=True), ftypes),
                    ytr[a], ytr[b]) for a, b in inner_splits]
    outer_fm = fit_transform_fold(Xtr, Xte, ftypes)
    clf_seed = derive_seed(gseed, ds, rep, fold, "fitness_clf")
    n_est = cfg["fitness_n_estimators"]

    selections = []   # one entry per (method, alpha, run) incl. chosen finals
    opt_runs = []

    # ---- ALL
    selections.append(dict(method="ALL", alpha=None, run="final", mask=np.ones(p, bool),
                           runtime_s=0.0, n_evals=0, extra={}))

    # ---- MI baseline: k selected by inner CV, MI fitted within inner-train folds
    t0 = time.perf_counter()
    ks = k_grid(p, cfg["mi_k_fractions"])
    mi_seed = derive_seed(gseed, ds, rep, fold, "mi")
    inner_mi = [mi_scores(Xtr.iloc[a].reset_index(drop=True), ytr[a], ftypes, mi_seed)
                for a, _ in inner_splits]
    k_scores = {}
    for k in ks:
        sc = []
        for (fm, y_a, y_b), s in zip(inner_folds, inner_mi):
            m_ = top_k_mask(s, k)
            a_, b_ = fm.subset(m_)
            clf = make_fitness_classifier(clf_seed, n_est).fit(a_, y_a)
            sc.append(safe_mcc(y_b, clf.predict(b_))[0])
        k_scores[k] = float(np.mean(sc))
    best_k = min(ks, key=lambda k: (-k_scores[k], k))      # ties -> smaller k
    outer_mi = mi_scores(Xtr, ytr, ftypes, mi_seed)
    selections.append(dict(method="MI", alpha=None, run="final", mask=top_k_mask(outer_mi, best_k),
                           runtime_s=time.perf_counter() - t0, n_evals=len(ks) * len(inner_folds),
                           extra={"k_grid": ks, "inner_mcc_by_k": k_scores, "k_selected": best_k,
                                  "mi_scores_outer_train": dict(zip(names, map(float, outer_mi)))}))

    # ---- hybrid candidate set: top ceil(frac * p) by MI on outer-train
    n_pref = max(cfg["prefilter_min"], math.ceil(cfg["prefilter_fraction"] * p))
    pref_mask = top_k_mask(outer_mi, min(n_pref, p))
    pref_idx = np.flatnonzero(pref_mask)

    # ---- wrappers
    for opt in cfg["optimizers"]:
        for hybrid in (False, True):
            cand = pref_idx if hybrid else np.arange(p)
            method = f"MI+{opt.upper()}" if hybrid else opt.upper()
            for alpha in cfg["alphas"]:
                runs = []
                for r in range(cfg["optimizer_runs"]):
                    ev = InnerCVEvaluator(inner_folds, None, cand, alpha, cfg["budget"],
                                          clf_seed, n_est)
                    oseed = derive_seed(gseed, ds, rep, fold, method, alpha, r)
                    t0 = time.perf_counter()
                    res = OPTIMIZERS[opt](ev, oseed, pop=cfg["pop"])
                    rt = time.perf_counter() - t0
                    full = ev.full_mask(res["best_mask"])
                    rec = dict(method=method, alpha=alpha, run=r, seed=oseed, runtime_s=rt,
                               mask=full, n_candidates=len(cand), **{k: v for k, v in res.items()
                                                                     if k != "best_mask"})
                    runs.append(rec); opt_runs.append(rec)
                    selections.append(dict(method=method, alpha=alpha, run=r, mask=full,
                                           runtime_s=rt, n_evals=res["n_evals"], extra={}))
                best = min(runs, key=lambda d: (d["best_fitness"], d["run"]))
                selections.append(dict(method=method, alpha=alpha, run="final", mask=best["mask"],
                                       runtime_s=sum(d["runtime_s"] for d in runs),
                                       n_evals=sum(d["n_evals"] for d in runs),
                                       extra={"chosen_run": best["run"],
                                              "rule": "lowest inner fitness among runs"}))
                log(f"  {ds} r{rep} f{fold} {method} a={alpha}: "
                    f"k={int(best['mask'].sum())} innerMCC={best['best_inner_mcc']:.3f} "
                    f"evals={[d['n_evals'] for d in runs]} t={sum(d['runtime_s'] for d in runs):.1f}s")

    # ---- outer evaluation (outer-test used only here)
    metrics_rows, pred_rows, shap_rows = [], [], []
    for sel in selections:
        Xa, Xb = outer_fm.subset(sel["mask"])
        for model_name in cfg["final_models"]:
            if sel["run"] != "final" and model_name != cfg["per_run_eval_model"]:
                continue
            mseed = derive_seed(gseed, ds, rep, fold, "final", model_name)
            model = make_final(model_name, mseed).fit(Xa, ytr)
            prob = model.predict_proba(Xb)[:, 1]
            pred = (prob >= 0.5).astype(int)
            mets = binary_metrics(yte, pred, prob)
            base = dict(dataset=ds, repeat=rep, fold=fold, method=sel["method"],
                        alpha=sel["alpha"], run=sel["run"], model=model_name)
            metrics_rows.append({**base, **mets, "n_selected": int(sel["mask"].sum()),
                                 "n_encoded": int(len(outer_fm.cols(sel["mask"]))),
                                 "p_total": p, "selection_runtime_s": sel["runtime_s"],
                                 "n_fitness_evals": sel["n_evals"]})
            if sel["run"] == "final":
                pred_rows.append({**base, "test_index": te_idx.tolist(), "y_true": yte.tolist(),
                                  "y_prob": prob.tolist(), "y_pred": pred.tolist()})
                if model_name in cfg["shap_models"]:
                    imp, _ = _shap_by_original(model, outer_fm, sel["mask"], Xb)
                    shap_rows.append({**base, "mean_abs_shap": imp})

    sel_rows = [dict(dataset=ds, repeat=rep, fold=fold, method=s["method"], alpha=s["alpha"],
                     run=s["run"], selected=_mask_names(s["mask"], names),
                     n_selected=int(s["mask"].sum()), extra=s["extra"]) for s in selections]
    for r in opt_runs:
        r["selected"] = _mask_names(r.pop("mask"), names)
        r.update(dataset=ds, repeat=rep, fold=fold)
    return dict(dataset=ds, repeat=rep, fold=fold, train_index=tr_idx.tolist(),
                test_index=te_idx.tolist(), prefilter=_mask_names(pref_mask, names),
                selections=sel_rows, optimizer_runs=opt_runs, metrics=metrics_rows,
                predictions=pred_rows, shap=shap_rows,
                fold_runtime_s=time.perf_counter() - t_fold)


def _fitness_fold_inputs(X_train, y_train, ftypes, n_splits, seed, groups=None):
    if groups is None:
        splitter = StratifiedKFold(n_splits, shuffle=True, random_state=seed)
        splits = list(splitter.split(np.zeros(len(y_train)), y_train))
    else:
        splitter = StratifiedGroupKFold(n_splits, shuffle=True, random_state=seed)
        splits = list(splitter.split(X_train, y_train, groups))
    folds = []
    for tr, va in splits:
        fm = fit_transform_fold(X_train.iloc[tr].reset_index(drop=True),
                                X_train.iloc[va].reset_index(drop=True), ftypes)
        folds.append((fm, y_train[tr], y_train[va]))
    return folds


def _mi_eligibility(X_train, y_train, ftypes, names, seed):
    scores = mi_scores(X_train.reset_index(drop=True), y_train, ftypes, seed)
    eligible = top_k_mask(scores, max(1, math.ceil(len(names) / 2)))
    return eligible, mi_rank(scores)


def run_outer_fold_protocol(ds, X, y, ftypes, rep, fold, tr_idx, te_idx, cfg,
                            log=print):
    """New protocol-nested outer fold with fitness-CV MI eligibility.

    This orchestration is separate from the legacy run_outer_fold() so protocol
    infrastructure can be verified before replacing experiment entry points.
    """
    fold_t0 = time.perf_counter()
    timeline = _RuntimeTimeline()
    timeline.start("outer_fold_setup", dataset=ds, repeat=rep, fold=fold)
    runtime_context = dict(cfg.get("runtime_context") or {})
    diagnostics = (_DurableDiagnostics(runtime_context["diagnostics_path"])
                   if runtime_context.get("diagnostics_path") else None)
    gseed = cfg["global_seed"]
    stage_started = {}
    pilot_method = cfg.get("pilot_method", "ALL")
    pilot_wrapper_only = bool(cfg.get("pilot_wrapper_only", False))

    def pilot_stage(stage, status="RUNNING", inner_fold=None, fitness_fold=None,
                    elapsed=None):
        now = time.perf_counter()
        if status == "RUNNING":
            stage_started[stage] = now
        elapsed_s = 0.0 if elapsed is not None else (
            now - stage_started.get(stage, now))
        fields = [
            "[PILOT]",
            f"Dataset: {ds}",
            f"Outer fold: {fold + 1}/1",
            f"Method: {pilot_method}",
            f"Stage: {stage}",
        ]
        if inner_fold is not None:
            fields.append(f"Inner fold: {inner_fold + 1}/{cfg['inner_splits']}")
        if fitness_fold is not None:
            fields.append(f"Fitness fold: {fitness_fold + 1}/{cfg['fitness_splits']}")
        fields.extend([
            f"Elapsed: {elapsed_s:.3f} seconds",
            f"Status: {status}",
        ])
        log(" | ".join(fields))

    pilot_stage("Protocol outer-fold execution")
    names = list(X.columns)
    p = len(names)
    Xtr = X.iloc[tr_idx].reset_index(drop=True)
    ytr = y[tr_idx]
    outer_test_vault = OuterTestVault(X, y, te_idx)

    inner_seed = derive_seed(gseed, ds, rep, fold, "protocol_inner")
    diabetes_groups = None
    if ds == "early_diabetes_uci_529":
        _, diabetes_groups = np.unique(
            Xtr.astype(str).agg("\0".join, axis=1).to_numpy(),
            return_inverse=True)
        inner = StratifiedGroupKFold(cfg["inner_splits"], shuffle=True,
                                     random_state=inner_seed)
        inner_splits = list(inner.split(Xtr, ytr, diabetes_groups))
    else:
        inner = StratifiedKFold(cfg["inner_splits"], shuffle=True,
                                random_state=inner_seed)
        inner_splits = list(inner.split(np.zeros(len(ytr)), ytr))
    mi_seed = derive_seed(gseed, ds, rep, fold, "protocol_mi")
    optimizer_results = {opt: [] for opt in cfg["optimizers"]}
    inner_val_records = []
    inner_mi_eligibility_records = []
    split_manifests = []
    split_manifests.append({
        "dataset": ds, "repeat": rep, "outer_fold": fold,
        "inner_fold": None, "fitness_fold": None, "partition_role": "outer_test",
        "seed": cfg["global_seed"], "train_row_identifiers": tr_idx.tolist(),
        "validation_row_identifiers": te_idx.tolist(),
        "train_partition_hash": partition_fingerprint(tr_idx),
        "validation_partition_hash": partition_fingerprint(te_idx),
    })

    pilot_stage("Inner CV partitioning")
    pilot_stage("Inner CV partitioning", "COMPLETED")
    timeline.end("outer_fold_setup")
    for inner_fold, (inner_tr, inner_va) in enumerate(inner_splits):
        timeline.start("inner_fold", inner_fold=inner_fold)
        timeline.start("preprocessing", inner_fold=inner_fold)
        pilot_stage("Inner fold preprocessing and fitness CV",
                    inner_fold=inner_fold)
        split_manifests.append({
            "dataset": ds, "repeat": rep, "outer_fold": fold,
            "inner_fold": inner_fold, "fitness_fold": None, "partition_role": "inner",
            "seed": inner_seed,
            "train_row_identifiers": tr_idx[inner_tr].tolist(),
            "validation_row_identifiers": tr_idx[inner_va].tolist(),
            "train_partition_hash": partition_fingerprint(tr_idx[inner_tr]),
            "validation_partition_hash": partition_fingerprint(tr_idx[inner_va]),
        })
        Xinner = Xtr.iloc[inner_tr].reset_index(drop=True)
        yinner = ytr[inner_tr]
        fitness_seed = derive_seed(gseed, ds, rep, fold, inner_fold, "fitness")
        if diabetes_groups is None:
            fitness_groups = None
        else:
            _, fitness_groups = np.unique(
                Xinner.astype(str).agg("\0".join, axis=1).to_numpy(),
                return_inverse=True)
        fitness_folds = _fitness_fold_inputs(Xinner, yinner, ftypes,
                                             cfg["fitness_splits"], fitness_seed,
                                             fitness_groups)
        if fitness_groups is None:
            fitness_splitter = StratifiedKFold(cfg["fitness_splits"], shuffle=True,
                                               random_state=fitness_seed)
            fitness_splits_indices = list(fitness_splitter.split(np.zeros(len(yinner)), yinner))
        else:
            fitness_splitter = StratifiedGroupKFold(cfg["fitness_splits"], shuffle=True,
                                                    random_state=fitness_seed)
            fitness_splits_indices = list(fitness_splitter.split(Xinner, yinner, fitness_groups))
        timeline.end("preprocessing", inner_fold=inner_fold)
        if diagnostics is not None:
            diagnostics.complete_stage(f"inner_fold={inner_fold}:preprocessing")
        timeline.start("mi_eligibility", inner_fold=inner_fold)
        for fitness_fold, (fit_tr, fit_va) in enumerate(fitness_splits_indices):
            split_manifests.append({
                "dataset": ds, "repeat": rep, "outer_fold": fold,
                "inner_fold": inner_fold, "fitness_fold": fitness_fold,
                "partition_role": "fitness",
                "seed": fitness_seed,
                "train_row_identifiers": tr_idx[inner_tr][fit_tr].tolist(),
                "validation_row_identifiers": tr_idx[inner_tr][fit_va].tolist(),
                "train_partition_hash": partition_fingerprint(tr_idx[inner_tr][fit_tr]),
                "validation_partition_hash": partition_fingerprint(tr_idx[inner_tr][fit_va]),
            })
        eligibility, ranks = [], []
        mi_fold_seed = derive_seed(gseed, ds, rep, fold, inner_fold, "fitness_mi")
        for fitness_fold, (fm, y_a, y_b) in enumerate(fitness_folds):
            Xa = Xinner.iloc[:0]
            # Recover the fitness-training partitions directly.
            if fitness_groups is None:
                splitter = StratifiedKFold(cfg["fitness_splits"], shuffle=True,
                                           random_state=fitness_seed)
                fit_splits = list(splitter.split(np.zeros(len(yinner)), yinner))
            else:
                splitter = StratifiedGroupKFold(cfg["fitness_splits"], shuffle=True,
                                                random_state=fitness_seed)
                fit_splits = list(splitter.split(Xinner, yinner, fitness_groups))
            fa, _ = fit_splits[fitness_fold]
            mask, rank = _mi_eligibility(Xinner.iloc[fa].reset_index(drop=True),
                                         yinner[fa], ftypes, names,
                                         derive_seed(mi_fold_seed, fitness_fold))
            eligibility.append(mask)
            ranks.append(rank)
        if any(not mask.any() for mask in eligibility):
            raise ValueError("Empty MI eligibility reached protocol nested-CV.")
        inner_mi_eligibility_records.append({
            "inner_fold": inner_fold,
            "fitness_masks": [_mask_names(mask, names) for mask in eligibility],
        })
        timeline.end("mi_eligibility", inner_fold=inner_fold)
        if diagnostics is not None:
            diagnostics.complete_stage(f"inner_fold={inner_fold}:mi_eligibility")

        all_eligibility = [np.ones(p, bool) for _ in fitness_folds]
        all_ranks = [np.arange(p)[::-1] for _ in fitness_folds]
        for opt in cfg["optimizers"]:
            hybrid_modes = (False,) if pilot_wrapper_only else (False, True)
            for hybrid in hybrid_modes:
                search_masks = eligibility if hybrid else all_eligibility
                search_ranks = ranks if hybrid else all_ranks
                for run in range(cfg["optimizer_runs"]):
                    optimizer_stage = (
                        f"optimizer_run:{opt}:hybrid={hybrid}:inner_fold={inner_fold}:run={run}")
                    timeline.start(optimizer_stage, inner_fold=inner_fold,
                                   optimizer=opt, hybrid=hybrid, run=run)
                    optimizer_t0 = time.perf_counter()
                    fitness_partition_hashes = [
                        "|".join((
                            partition_fingerprint(tr_idx[inner_tr][fa]),
                            partition_fingerprint(tr_idx[inner_tr][fv]),
                        ))
                        for fa, fv in fitness_splits_indices
                    ]
                    ev = FoldSpecificCVEvaluator(
                        fitness_folds, search_masks, search_ranks, cfg["alpha_primary"],
                        cfg["budget"], derive_seed(gseed, ds, rep, fold,
                                                   "fitness_clf"),
                        cfg["fitness_n_estimators"],
                        partition_id="|".join((
                            f"{ds}:{rep}:{fold}:{inner_fold}:{opt}:{hybrid}:{run}",
                            *fitness_partition_hashes,
                        )),
                        log=log if cfg.get("instrument_bpso") else None,
                        diagnostics=(diagnostics.update if diagnostics is not None else None),
                        exact_fit_cache=bool(cfg.get("exact_fit_cache", False)),
                        n_jobs=int(cfg.get("n_jobs", 1)))
                    seed = derive_seed(gseed, ds, rep, fold, inner_fold, opt, hybrid, run)
                    result = OPTIMIZERS[opt](ev, seed, pop=cfg["pop"])
                    optimizer_elapsed = time.perf_counter() - optimizer_t0
                    timeline.end(
                        optimizer_stage,
                        candidate_requests=result["n_requests"],
                        unique_evaluations=result["n_unique"],
                        cache_hits=result["n_cache_hits"],
                        rf_fit_count=result["n_classifier_fits"],
                        total_rf_fit_time_s=result["total_rf_fit_time_s"],
                        mean_rf_fit_time_s=result["mean_rf_fit_time_s"],
                        elapsed_s=optimizer_elapsed)
                    if diagnostics is not None:
                        diagnostics.complete_stage(
                            f"inner_fold={inner_fold}:optimizer={opt}:hybrid={hybrid}:run={run}")
                        diagnostics.complete_optimizer(optimizer_elapsed)
                    optimizer_results[opt].append({
                        "inner_fold": inner_fold,
                        "hybrid": hybrid,
                        "run": run,
                        "result": result,
                        "evaluator": ev,
                    })

        # Inner-validation candidate evaluation uses 300-tree final RF.
        pilot_stage("Inner fold preprocessing and fitness CV",
                    "COMPLETED", inner_fold=inner_fold)
        pilot_stage("Inner validation", inner_fold=inner_fold)
        timeline.start("inner_validation", inner_fold=inner_fold)
        complete_inner_fm = fit_transform_fold(Xinner, Xtr.iloc[inner_va].reset_index(drop=True),
                                               ftypes)
        complete_mask, complete_rank = _mi_eligibility(Xinner, yinner, ftypes, names,
                                                       derive_seed(mi_seed, inner_fold))
        if pilot_wrapper_only:
            baseline_methods = ()
        else:
            baseline_methods = (
                (("ALL", np.ones(p, bool)),)
                if cfg.get("methods") == ["ALL"]
                else (("ALL", np.ones(p, bool)), ("MI", complete_mask))
            )
        for baseline_method, baseline_mask in baseline_methods:
            Xa, Xva = complete_inner_fm.subset(baseline_mask)
            model = make_final(
                "random_forest",
                derive_seed(gseed, ds, rep, fold, inner_fold, baseline_method),
                n_estimators=cfg["inner_validation_rf_trees"])
            rf_stage = f"rf_fit:inner_validation:{inner_fold}:baseline:{baseline_method}"
            timeline.start(rf_stage, role="inner_validation", inner_fold=inner_fold,
                           method=baseline_method)
            model.fit(Xa, yinner)
            timeline.end(rf_stage, role="inner_validation", inner_fold=inner_fold,
                         method=baseline_method)
            mcc = safe_mcc(ytr[inner_va], model.predict(Xva))[0]
            inner_val_records.append({
                "optimizer": baseline_method, "inner_fold": inner_fold,
                "run": "baseline", "mcc": mcc,
                "n_requests": 0, "n_unique": 0, "n_cache_hits": 0,
                "n_classifier_fits": 1,
            })
        for opt in cfg["optimizers"]:
            for run_record in [r for r in optimizer_results[opt]
                               if r["inner_fold"] == inner_fold]:
                canonical = run_record["result"]["best_mask"]
                complete_projection_mask = (complete_mask if run_record["hybrid"]
                                            else np.ones(p, bool))
                projected = canonical & complete_projection_mask
                if not projected.any():
                    projected = np.zeros(p, bool)
                    eligible_rank_source = (complete_rank if run_record["hybrid"]
                                            else np.arange(p)[::-1])
                    eligible_ranks = eligible_rank_source[np.isin(
                        eligible_rank_source,
                        np.flatnonzero(complete_projection_mask))]
                    projected[int(eligible_ranks[0])] = True
                Xa, Xva = complete_inner_fm.subset(projected)
                model = make_final("random_forest",
                                   derive_seed(gseed, ds, rep, fold, inner_fold,
                                               opt, run_record["run"]),
                                   n_estimators=cfg["inner_validation_rf_trees"])
                rf_stage = (
                    f"rf_fit:inner_validation:{inner_fold}:{opt}:{run_record['run']}")
                timeline.start(rf_stage, role="inner_validation",
                               inner_fold=inner_fold, optimizer=opt,
                               run=run_record["run"])
                model.fit(Xa, yinner)
                timeline.end(rf_stage, role="inner_validation",
                             inner_fold=inner_fold, optimizer=opt,
                             run=run_record["run"])
                mcc = safe_mcc(ytr[inner_va], model.predict(Xva))[0]
                inner_val_records.append({
                    "optimizer": opt, "method": "MI+" + opt.upper() if run_record["hybrid"] else opt.upper(),
                    "hybrid": bool(run_record["hybrid"]), "inner_fold": inner_fold,
                    "run": run_record["run"], "mcc": mcc,
                    "n_requests": run_record["result"]["n_requests"],
                    "n_unique": run_record["result"]["n_unique"],
                    "n_cache_hits": run_record["result"]["n_cache_hits"],
                    "n_classifier_fits": run_record["result"]["n_classifier_fits"],
                })
        timeline.end("inner_validation", inner_fold=inner_fold)
        timeline.end("inner_fold", inner_fold=inner_fold)
        if diagnostics is not None:
            diagnostics.complete_stage(f"inner_fold={inner_fold}:inner_validation")
        pilot_stage("Inner validation", "COMPLETED", inner_fold=inner_fold)

    pilot_stage("Training-side feature selection")
    timeline.start("training_side_feature_selection")
    optimizer_scores = {}
    hybrid_optimizer_scores = {}
    for opt in cfg["optimizers"]:
        fold_values = []
        hybrid_required = not pilot_wrapper_only
        for inner_fold in range(cfg["inner_splits"]):
            values = [r["mcc"] for r in inner_val_records
                      if r.get("optimizer") == opt
                      and (r.get("hybrid") is True if hybrid_required else r.get("hybrid") is not True)
                      and r["inner_fold"] == inner_fold]
            fold_values.append(float(np.mean(values)) if values else np.nan)
        score = float(np.mean(fold_values))
        hybrid_optimizer_scores[opt] = score
        optimizer_scores[opt] = score
    selected_optimizer = (
        min((opt for opt in cfg["optimizers"]
             if not math.isnan(hybrid_optimizer_scores[opt])),
            key=lambda opt: (-hybrid_optimizer_scores[opt], opt))
        if cfg["optimizers"] else None
    )
    timeline.end("training_side_feature_selection",
                 selected_optimizer=selected_optimizer)
    pilot_stage("Training-side feature selection", "COMPLETED")
    if diagnostics is not None:
        diagnostics.complete_stage("training_side_feature_selection")

    # Complete outer-training fitness-CV and selected-optimizer rerun.
    timeline.start("outer_training_preprocessing")
    outer_fitness_seed = derive_seed(gseed, ds, rep, fold, "outer_fitness")
    if ds == "early_diabetes_uci_529":
        _, outer_fitness_groups = np.unique(
            Xtr.astype(str).agg("\0".join, axis=1).to_numpy(),
            return_inverse=True)
    else:
        outer_fitness_groups = None
    outer_fitness_folds = _fitness_fold_inputs(Xtr, ytr, ftypes,
                                               cfg["fitness_splits"],
                                               outer_fitness_seed,
                                               outer_fitness_groups)
    if outer_fitness_groups is None:
        outer_fitness_splitter = StratifiedKFold(
            cfg["fitness_splits"], shuffle=True, random_state=outer_fitness_seed)
        outer_fitness_splits = list(
            outer_fitness_splitter.split(np.zeros(len(ytr)), ytr))
    else:
        outer_fitness_splitter = StratifiedGroupKFold(
            cfg["fitness_splits"], shuffle=True, random_state=outer_fitness_seed)
        outer_fitness_splits = list(
            outer_fitness_splitter.split(Xtr, ytr, outer_fitness_groups))
    for fitness_fold, (fit_tr, fit_va) in enumerate(outer_fitness_splits):
        split_manifests.append({
            "dataset": ds,
            "repeat": rep,
            "outer_fold": fold,
            "inner_fold": None,
            "fitness_fold": fitness_fold,
            "partition_role": "outer_fitness",
            "seed": outer_fitness_seed,
            "train_row_identifiers": tr_idx[fit_tr].tolist(),
            "validation_row_identifiers": tr_idx[fit_va].tolist(),
            "train_partition_hash": partition_fingerprint(tr_idx[fit_tr]),
            "validation_partition_hash": partition_fingerprint(tr_idx[fit_va]),
        })
    timeline.end("outer_training_preprocessing")
    timeline.start("outer_training_mi_eligibility")
    eligibility, ranks = [], []
    for fitness_fold, (fm, y_a, y_b) in enumerate(outer_fitness_folds):
        if outer_fitness_groups is None:
            splitter = StratifiedKFold(cfg["fitness_splits"], shuffle=True,
                                       random_state=outer_fitness_seed)
            fit_splits = list(splitter.split(np.zeros(len(ytr)), ytr))
        else:
            splitter = StratifiedGroupKFold(cfg["fitness_splits"], shuffle=True,
                                            random_state=outer_fitness_seed)
            fit_splits = list(splitter.split(Xtr, ytr, outer_fitness_groups))
        fa, _ = fit_splits[fitness_fold]
        mask, rank = _mi_eligibility(Xtr.iloc[fa].reset_index(drop=True),
                                     ytr[fa], ftypes, names,
                                     derive_seed(mi_seed, "outer", fitness_fold))
        eligibility.append(mask); ranks.append(rank)
    if any(not mask.any() for mask in eligibility):
        raise ValueError("Empty MI eligibility reached outer-training fitness CV.")
    timeline.end("outer_training_mi_eligibility")
    outer_fitness_mi_eligibility = [_mask_names(mask, names) for mask in eligibility]
    if diagnostics is not None:
        diagnostics.complete_stage("outer_training:mi_eligibility")
    final_runs = []
    if selected_optimizer is not None:
        pilot_stage("Outer-training selected optimizer rerun")
        timeline.start("outer_training_reruns", rerun_type="selected_optimizer",
                       optimizer=selected_optimizer)
        for run in range(cfg["optimizer_runs"]):
            selected_stage = f"optimizer_run:{selected_optimizer}:selected_outer_training:run={run}"
            timeline.start(selected_stage, outer_training=True,
                           optimizer=selected_optimizer, rerun_type="selected",
                           run=run)
            selected_masks = ([np.ones(p, bool) for _ in outer_fitness_folds]
                              if pilot_wrapper_only else eligibility)
            selected_ranks = ([np.arange(p)[::-1] for _ in outer_fitness_folds]
                              if pilot_wrapper_only else ranks)
            outer_ev = FoldSpecificCVEvaluator(
                outer_fitness_folds, selected_masks, selected_ranks, cfg["alpha_primary"],
                cfg["budget"], derive_seed(gseed, ds, rep, fold, "outer_fitness_clf"),
                cfg["fitness_n_estimators"],
                partition_id=f"{ds}:{rep}:{fold}:outer:{run}",
                log=log if cfg.get("instrument_bpso") else None,
                diagnostics=(diagnostics.update if diagnostics is not None else None),
                exact_fit_cache=bool(cfg.get("exact_fit_cache", False)),
                n_jobs=int(cfg.get("n_jobs", 1)))
            selected_result = OPTIMIZERS[selected_optimizer](
                outer_ev, derive_seed(gseed, ds, rep, fold, selected_optimizer, run),
                pop=cfg["pop"])
            final_runs.append(selected_result)
            timeline.end(
                selected_stage,
                candidate_requests=selected_result["n_requests"],
                unique_evaluations=selected_result["n_unique"],
                cache_hits=selected_result["n_cache_hits"],
                rf_fit_count=selected_result["n_classifier_fits"],
                total_rf_fit_time_s=selected_result["total_rf_fit_time_s"],
                mean_rf_fit_time_s=selected_result["mean_rf_fit_time_s"])
            if diagnostics is not None:
                diagnostics.complete_stage(
                    f"outer_training:selected_optimizer={selected_optimizer}:run={run}")
        timeline.end("outer_training_reruns", rerun_type="selected_optimizer",
                     optimizer=selected_optimizer)
        pilot_stage("Outer-training selected optimizer rerun", "COMPLETED")

    # Final feature selection is completed from outer-training data before
    # outer-test observations are materialized.
    outer_mi_mask, outer_mi_rank = _mi_eligibility(Xtr, ytr, ftypes, names,
                                                   derive_seed(mi_seed, "outer_final"))

    if pilot_wrapper_only:
        method_masks = {}
    else:
        method_masks = (
            {"ALL": np.ones(p, bool)}
            if cfg.get("methods") == ["ALL"]
            else {"ALL": np.ones(p, bool), "MI": outer_mi_mask}
        )
    method_canonical = {}
    method_runs = []
    all_eligibility = [np.ones(p, bool) for _ in outer_fitness_folds]
    all_ranks = [np.arange(p)[::-1] for _ in outer_fitness_folds]

    # Wrapper-only and hybrid outer-training reruns for all three optimizers.
    for opt in cfg["optimizers"]:
        hybrid_modes = (False,) if pilot_wrapper_only else (False, True)
        for hybrid in hybrid_modes:
            method = f"MI+{opt.upper()}" if hybrid else opt.upper()
            search_masks = eligibility if hybrid else all_eligibility
            search_ranks = ranks if hybrid else all_ranks
            runs = []
            for run in range(cfg["optimizer_runs"]):
                optimizer_stage = (
                    f"optimizer_run:{opt}:hybrid={hybrid}:outer_training:run={run}")
                timeline.start(optimizer_stage, outer_training=True,
                               optimizer=opt, hybrid=hybrid, run=run)
                ev = FoldSpecificCVEvaluator(
                    outer_fitness_folds, search_masks, search_ranks, cfg["alpha_primary"],
                    cfg["budget"], derive_seed(gseed, ds, rep, fold,
                                               "outer_fitness_clf", opt, hybrid),
                    cfg["fitness_n_estimators"],
                    partition_id=f"{ds}:{rep}:{fold}:outer:{opt}:{hybrid}:{run}",
                    log=log if cfg.get("instrument_bpso") else None,
                    diagnostics=(diagnostics.update if diagnostics is not None else None),
                    exact_fit_cache=bool(cfg.get("exact_fit_cache", False)),
                    n_jobs=int(cfg.get("n_jobs", 1)))
                seed = derive_seed(gseed, ds, rep, fold, opt, hybrid, run)
                t0 = time.perf_counter()
                result = OPTIMIZERS[opt](ev, seed, pop=cfg["pop"])
                runs.append({**result, "_seed": seed, "_runtime_s": time.perf_counter() - t0})
                timeline.end(
                    optimizer_stage,
                    candidate_requests=result["n_requests"],
                    unique_evaluations=result["n_unique"],
                    cache_hits=result["n_cache_hits"],
                    rf_fit_count=result["n_classifier_fits"],
                    total_rf_fit_time_s=result["total_rf_fit_time_s"],
                    mean_rf_fit_time_s=result["mean_rf_fit_time_s"])
                if diagnostics is not None:
                    diagnostics.complete_stage(
                        f"outer_training:optimizer={opt}:hybrid={hybrid}:run={run}")
            result = min(enumerate(runs),
                         key=lambda item: (item[1]["best_fitness"],
                                           int(item[1]["best_mask"].sum()),
                                           item[0]))[1]
            method_canonical[method] = result["best_mask"].astype(bool)
            method_runs.append((method, runs))

    method_masks.update({
        method: (canonical & outer_mi_mask) if method.startswith("MI+")
        else canonical
        for method, canonical in method_canonical.items()
    })
    for method, canonical in method_canonical.items():
        projected = method_masks[method]
        if not projected.any():
            projected = np.zeros(p, bool)
            eligible = outer_mi_mask if method.startswith("MI+") else np.ones(p, bool)
            eligible_ranks = (outer_mi_rank if method.startswith("MI+")
                              else np.arange(p)[::-1])
            eligible_ranks = eligible_ranks[np.isin(eligible_ranks,
                                                    np.flatnonzero(eligible))]
            projected[int(eligible_ranks[0])] = True
        method_masks[method] = projected

    # Training-side finalization is complete; authorize and materialize outer test once.
    pilot_stage("Final model fitting")
    pilot_stage("Outer test protected evaluation")
    timeline.start("final_model_fitting")
    outer_test_vault.authorize()
    Xte, yte = outer_test_vault.materialize_once()
    outer_fm = fit_transform_fold(Xtr, Xte, ftypes)
    timeline.start("outer_test_evaluation")

    metrics_rows, pred_rows, selections, shap_rows = [], [], [], []
    for method, projected in method_masks.items():
        Xa, Xte_final = outer_fm.subset(projected)
        model = make_final("random_forest",
                           derive_seed(gseed, ds, rep, fold, "final_protocol", method),
                           n_estimators=cfg.get("final_rf_trees", 300))
        rf_stage = f"rf_fit:final_model:{method}"
        timeline.start(rf_stage, role="final_model", method=method)
        model.fit(Xa, ytr)
        timeline.end(rf_stage, role="final_model", method=method)
        prob = model.predict_proba(Xte_final)[:, 1]
        pred = (prob >= 0.5).astype(int)
        mets = binary_metrics(yte, pred, prob)
        metrics_rows.append({**mets, "dataset": ds, "repeat": rep, "fold": fold,
                             "method": method, "alpha": cfg["alpha_primary"],
                             "run": "final", "model": "random_forest",
                             "n_selected": int(projected.sum()), "p_total": p,
                             "n_encoded": int(outer_fm.cols(projected).size),
                             "selection_runtime_s": 0.0,
                             "n_fitness_evals": sum(r["n_requests"] for _, runs in method_runs
                                                    if _ == method for r in runs),
                             "mcc_degenerate_folds": int(mets.get("mcc_degenerate", False))})
        pred_rows.append({"dataset": ds, "repeat": rep, "fold": fold,
                          "method": method, "alpha": cfg["alpha_primary"],
                          "run": "final", "model": "random_forest",
                          "test_index": te_idx.tolist(), "y_true": yte.tolist(),
                          "y_prob": prob.tolist(), "y_pred": pred.tolist()})
        shap_rows.append(_protocol_shap_by_original(
            model, outer_fm, projected, Xa, ds, rep, fold, method,
            alpha=cfg["alpha_primary"]))
        canonical = method_canonical.get(method, projected)
        selections.append({"dataset": ds, "repeat": rep, "fold": fold,
                           "method": method, "alpha": cfg["alpha_primary"],
                           "run": "final", "canonical_selected": _mask_names(canonical, names),
                           "selected": _mask_names(projected, names)})
    timeline.end("final_model_fitting")
    timeline.end("outer_test_evaluation")
    if diagnostics is not None:
        diagnostics.complete_stage("outer_test_evaluation")
    pilot_stage("Final model fitting", "COMPLETED")
    pilot_stage("Outer test protected evaluation", "COMPLETED")
    pilot_stage("Result serialization")

    optimizer_runs = [{
        "dataset": ds, "repeat": rep, "fold": fold,
        "optimizer": method, "method": method, "alpha": cfg["alpha_primary"],
        "run": run_id,
        "seed": r["_seed"],
        "runtime_s": r["_runtime_s"],
        "convergence": r["convergence"],
        "best_so_far_fitness": r["convergence"][-1] if r["convergence"] else r["best_fitness"],
        "best_fitness": r["best_fitness"],
        "n_evals": r["n_evals"],
        "n_requests": r["n_requests"],
        "n_unique": r["n_unique"],
        "n_cache_hits": r["n_cache_hits"],
        "n_classifier_fits": r["n_classifier_fits"],
        "stop_reason": r["stop_reason"],
        "termination_reason": r["stop_reason"],
        "budget_exhausted": bool(r["n_requests"] >= cfg["budget"] or r["stop_reason"] == "budget"),
        "n_degenerate_mcc": r["n_degenerate_mcc"],
        "total_rf_fit_time_s": r["total_rf_fit_time_s"],
        "mean_rf_fit_time_s": r["mean_rf_fit_time_s"],
        "total_candidate_eval_time_s": r["total_candidate_eval_time_s"],
        "mean_candidate_eval_time_s": r["mean_candidate_eval_time_s"],
        "total_cache_lookup_time_s": r["total_cache_lookup_time_s"],
        "mean_cache_lookup_time_s": r["mean_cache_lookup_time_s"],
        "total_fitness_aggregation_time_s": r["total_fitness_aggregation_time_s"],
        "mean_fitness_aggregation_time_s": r["mean_fitness_aggregation_time_s"],
        "candidate_fitness_intervals_ns": r["candidate_fitness_intervals_ns"],
        "rf_fit_intervals_ns": r["rf_fit_intervals_ns"],
    } for method, runs in method_runs for run_id, r in enumerate(runs)]

    selected_method = selected_optimizer.upper() if selected_optimizer else None
    if selected_method:
        selected_projected = (method_masks.get(f"MI+{selected_method}")
                              if f"MI+{selected_method}" in method_masks
                              else method_masks.get(selected_method))
        if selected_projected is None and "ALL" in method_masks:
            selected_projected = method_masks["ALL"]
    else:
        selected_projected = method_masks.get("ALL")
    if selected_projected is None:
        raise RuntimeError("No selected pilot method mask available.")
    selected_canonical = (
        method_canonical.get(f"MI+{selected_method}",
                             method_canonical.get(selected_method, selected_projected))
        if selected_method else selected_projected
    )
    pilot_stage("Result serialization", "COMPLETED")
    executable_hash = hashlib.sha256()
    try:
        with open(sys.executable, "rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                executable_hash.update(chunk)
    except Exception:
        executable_hash.update(str(sys.executable).encode())
    seed_information = {
        "scheme": "crc32_pipe_join_v1",
        "base_seed": gseed,
        "outer_seed": cfg["global_seed"],
        "global_seed": gseed,
        "inner_seed": inner_seed,
        "mi_seed": mi_seed,
        "fitness_seed_prefix": "derive_seed(global_seed,dataset,repeat,fold,inner_fold,fitness)",
        "optimizer_seed_prefix": "derive_seed(global_seed,dataset,repeat,fold,inner_fold,opt,hybrid,run)",
        "final_model_seed_prefix": "derive_seed(global_seed,dataset,repeat,fold,final_protocol,method)",
        "derived_seeds": {
            **{
                f"final:{method}": derive_seed(
                    gseed, ds, rep, fold, "final_protocol", method
                )
                for method in (
                    "ALL", "MI", "BPSO", "BGWO", "BGA",
                    "MI+BPSO", "MI+BGWO", "MI+BGA",
                )
            },
            **{
                f"fitness:{inner_fold}": derive_seed(
                    gseed, ds, rep, fold, inner_fold, "fitness"
                )
                for inner_fold in range(cfg["inner_splits"])
            },
            **{
                f"outer_optimizer:{opt}:{hybrid}:{run}": derive_seed(
                    gseed, ds, rep, fold, opt, hybrid, run
                )
                for opt in cfg["optimizers"]
                for hybrid in (False, True)
                for run in range(cfg["optimizer_runs"])
            },
        },
    }
    if diagnostics is not None:
        diagnostics.complete_stage("result_serialization")
        diagnostics.snapshot()
    runtime_instrumentation = {
        "worker": {
            "pid": os.getpid(),
            "executable": sys.executable,
            "executable_hash": executable_hash.hexdigest(),
        },
        "production_config_hash": runtime_context.get("production_config_hash"),
        "dataset_hash": runtime_context.get("dataset_hash"),
        "seed_information": seed_information,
        "timeline": timeline.snapshot(),
        "durable_counters": dict(diagnostics.counters) if diagnostics is not None else None,
    }
    return {
        "dataset": ds, "repeat": rep, "fold": fold,
        "pipeline": "protocol",
        "complete": True,
        "train_index": tr_idx.tolist(), "test_index": te_idx.tolist(),
        "selected_optimizer": selected_optimizer,
        "optimizer_scores": optimizer_scores,
        "inner_validation": inner_val_records,
        "canonical_selected_chromosome": selected_canonical.astype(bool).tolist(),
        "canonical_selected_features": _mask_names(selected_canonical, names),
        "effective_selected_mask": selected_projected.astype(bool).tolist(),
        "effective_selected_features": _mask_names(selected_projected, names),
        "selected_mask": _mask_names(selected_projected, names),
        "metrics": metrics_rows,
        "predictions": pred_rows,
        "selections": selections,
        "optimizer_runs": optimizer_runs,
        "shap": shap_rows,
        "fold_runtime_s": time.perf_counter() - fold_t0,
        "outer_run_requests": [r["n_requests"] for r in final_runs],
        "split_manifests": split_manifests,
        "inner_mi_eligibility": inner_mi_eligibility_records,
        "outer_fitness_mi_eligibility": outer_fitness_mi_eligibility,
        "outer_mi_mask": _mask_names(outer_mi_mask, names),
        "finalization_status": "complete",
        "runtime_instrumentation": runtime_instrumentation,
        "outer_test_access": {
            "authorized": outer_test_vault.authorized,
            "materialized": outer_test_vault.materialized,
            "materialization_count": 1,
        },
        "budget": cfg["budget"],
    }
