"""Phase 6 analysis: aggregation, uncertainty, paired statistics, stability, SHAP,
sensitivity, figures. Every table is computed from the raw unit JSON files.

  python -m src.reporting.analyze --results experiments/results_raw --out reports
  python -m src.reporting.analyze --results experiments/results_raw_synthetic --out reports/synthetic_dryrun
"""
from __future__ import annotations

import argparse
import json
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats

from ..evaluation.stats import corrected_resampled_ttest, holm
from ..explainability.stability import jaccard, nogueira_stability, pairwise_jaccard, selection_frequency

ROOT = Path(__file__).resolve().parents[2]
METHODS = ["ALL", "MI", "BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"]
COLORS = dict(zip(["ALL", "MI", "BPSO", "BGWO", "BGA", "MI+BPSO", "MI+BGWO", "MI+BGA"],
              ["#4C4C4C", "#8C8C8C", "#1f77b4", "#2ca02c", "#d62728", "#7fb2e0", "#98df8a", "#ff9896"]))
METRICS = ["mcc", "f1", "sensitivity", "specificity", "precision", "roc_auc", "average_precision", "brier"]


def load_units(d: Path):
    units = []
    for f in sorted(d.rglob("r*_f*.json")):
        u = json.loads(f.read_text())
        if u.get("complete"):
            u["_file"] = str(f)
            units.append(u)
    return units


def protocol_completion_report(results: Path) -> pd.DataFrame:
    """Summarize protocol units without treating missing/failed units as results."""
    rows = []
    for exp in ("primary", "sens_alpha"):
        d = results / exp
        if not d.exists():
            continue
        for f in sorted(d.rglob("r*_f*.json")):
            try:
                u = json.loads(f.read_text())
            except Exception:
                rows.append({"experiment": exp, "file": str(f), "status": "failed",
                             "reason": "invalid JSON"})
                continue
            status = "complete" if u.get("complete") else u.get("status", "incomplete")
            rows.append({
                "experiment": exp,
                "file": str(f),
                "status": status,
                "dataset": u.get("dataset"),
                "repeat": u.get("repeat"),
                "fold": u.get("fold"),
                "pipeline": u.get("pipeline"),
                "alpha": u.get("config", {}).get("alpha_primary"),
            })
    return pd.DataFrame(rows)


EXPECTED_UNIT_COLUMNS = ["experiment", "dataset", "repeat", "fold", "alpha"]


def validate_expected_unit_manifest(path) -> pd.DataFrame:
    """Validate the canonical 40-unit manifest and return it if consistent."""
    manifest = pd.read_csv(path)
    if list(manifest.columns) != EXPECTED_UNIT_COLUMNS:
        raise ValueError(f"Unexpected expected-unit manifest columns: {list(manifest.columns)}")
    if len(manifest) != 40:
        raise ValueError(f"Expected 40 manifest units, found {len(manifest)}")
    keys = manifest[EXPECTED_UNIT_COLUMNS].astype(str).agg("|".join, axis=1)
    if keys.duplicated().any():
        raise ValueError("Duplicate expected-unit identities in manifest")
    if set(manifest.experiment) != {"primary", "sens_alpha"}:
        raise ValueError("Manifest experiments must be primary and sens_alpha")
    if set(manifest.dataset) != {"early_diabetes_uci_529", "cleveland_uci_45"}:
        raise ValueError("Manifest contains invalid dataset identity")
    counts = manifest.groupby("experiment").size().to_dict()
    if counts != {"primary": 20, "sens_alpha": 20}:
        raise ValueError(f"Inconsistent manifest unit counts: {counts}")
    if set(manifest.loc[manifest.experiment == "primary", "alpha"].astype(float)) != {0.95}:
        raise ValueError("Primary manifest alpha must be 0.95")
    if set(manifest.loc[manifest.experiment == "sens_alpha", "alpha"].astype(float)) != {0.90, 0.98}:
        raise ValueError("Sensitivity manifest alphas must be 0.90 and 0.98")
    if set(manifest.loc[manifest.experiment == "primary", "repeat"]) != {0, 1}:
        raise ValueError("Primary manifest repeats must include 0 and 1")
    if set(manifest.loc[manifest.experiment == "sens_alpha", "repeat"]) != {0}:
        raise ValueError("Sensitivity manifest repeat must be 0")
    if set(manifest.fold) != {0, 1, 2, 3, 4}:
        raise ValueError("Manifest folds must be 0 through 4")
    return manifest


def reconcile_expected_units(results: Path, manifest_path) -> pd.DataFrame:
    """Reconcile actual result files against a validated canonical manifest."""
    manifest = validate_expected_unit_manifest(manifest_path)
    rows = []
    for r in manifest.itertuples(index=False):
        suffix = "" if r.experiment == "primary" else f"_a{int(round(float(r.alpha) * 100)):03d}"
        f = results / r.experiment / r.dataset / f"r{int(r.repeat)}_f{int(r.fold)}{suffix}.json"
        row = {"experiment": r.experiment, "dataset": r.dataset, "repeat": int(r.repeat),
               "fold": int(r.fold), "alpha": float(r.alpha), "file": str(f)}
        if not f.exists():
            row.update(status="missing", reason="expected unit file absent", missing_metrics="")
            rows.append(row); continue
        try:
            u = json.loads(f.read_text())
        except Exception as exc:
            row.update(status="failed", reason=f"invalid JSON: {exc}", missing_metrics="")
            rows.append(row); continue
        if u.get("status") == "failed" or "error" in u:
            row.update(status="failed", reason=u.get("error", "failed unit"), missing_metrics="")
        elif not u.get("complete", False):
            row.update(status="incomplete", reason=u.get("reason", "complete=false"), missing_metrics="")
        else:
            metrics = u.get("metrics", [])
            required = ("mcc", "f1", "sensitivity", "specificity", "precision",
                        "roc_auc", "average_precision")
            missing = [m for m in required if not any(m in metric for metric in metrics)]
            if missing:
                row.update(status="missing_metrics",
                           reason="completed unit lacks expected metrics",
                           missing_metrics=",".join(missing))
            else:
                row.update(status="complete", reason="", missing_metrics="")
        rows.append(row)
    return pd.DataFrame(rows)


def validate_optimizer_run_records(records, budget=300):
    """Validate serialized optimizer accounting without reconstructing histories."""
    required = ("seed", "runtime_s", "convergence", "best_so_far_fitness",
                "n_requests", "n_unique", "n_cache_hits", "stop_reason",
                "termination_reason", "budget_exhausted")
    for i, record in enumerate(records):
        missing = [field for field in required if field not in record]
        if missing:
            raise ValueError(f"Optimizer record {i} missing fields: {missing}")
        history = record["convergence"]
        if not isinstance(history, (list, tuple)) or not history:
            raise ValueError(f"Optimizer record {i} has no actual convergence history")
        if record["n_requests"] > budget:
            raise ValueError(f"Optimizer record {i} exceeds candidate budget")
        if record["n_unique"] > record["n_requests"]:
            raise ValueError(f"Optimizer record {i} has unique evaluations above requests")
        if record["n_cache_hits"] > record["n_requests"]:
            raise ValueError(f"Optimizer record {i} has cache hits above requests")
        if record["stop_reason"] != record["termination_reason"]:
            raise ValueError(f"Optimizer record {i} has inconsistent termination reasons")
        budget_exhausted = record["n_requests"] >= budget or record["stop_reason"] == "budget"
        if bool(record["budget_exhausted"]) != bool(budget_exhausted):
            raise ValueError(f"Optimizer record {i} has inconsistent budget exhaustion")
        if float(record["best_so_far_fitness"]) != float(history[-1]):
            raise ValueError(f"Optimizer record {i} best-so-far value does not match convergence history")
    return True


def protocol_unit_status(results: Path,
                         datasets=("early_diabetes_uci_529", "cleveland_uci_45"),
                         repeats=(0, 1), folds=range(5),
                         sensitivity_alphas=(0.90, 0.98)) -> pd.DataFrame:
    """Enumerate expected units and classify present/failed/incomplete/missing units."""
    rows = []
    for exp in ("primary", "sens_alpha"):
        alpha_specs = ((0.95,), sensitivity_alphas) if exp == "primary" else ((0.90, 0.98),)
        if exp == "primary":
            alphas = (0.95,)
        else:
            alphas = sensitivity_alphas
        exp_repeats = repeats if exp == "primary" else (0,)
        for ds in datasets:
            for rep in exp_repeats:
                for fold in folds:
                    for alpha in alphas:
                        suffix = "" if exp == "primary" else f"_a{int(round(alpha * 100)):03d}"
                        f = results / exp / ds / f"r{rep}_f{fold}{suffix}.json"
                        row = {"experiment": exp, "dataset": ds, "repeat": rep,
                               "fold": fold, "alpha": alpha, "file": str(f)}
                        if not f.exists():
                            row.update(status="missing", reason="expected unit file absent",
                                       missing_metrics="")
                            rows.append(row); continue
                        try:
                            u = json.loads(f.read_text())
                        except Exception as exc:
                            row.update(status="failed", reason=f"invalid JSON: {exc}",
                                       missing_metrics="")
                            rows.append(row); continue
                        if u.get("status") == "failed" or "error" in u:
                            row.update(status="failed", reason=u.get("error", "failed unit"),
                                       missing_metrics="")
                        elif not u.get("complete", False):
                            row.update(status="incomplete", reason=u.get("reason", "complete=false"),
                                       missing_metrics="")
                        else:
                            metrics = u.get("metrics", [])
                            missing = [m for m in ("mcc", "f1", "sensitivity", "specificity",
                                                   "precision", "roc_auc", "average_precision")
                                       if not any(m in r for r in metrics)]
                            if missing:
                                row.update(status="missing_metrics",
                                           reason="completed unit lacks expected metrics",
                                           missing_metrics=",".join(missing))
                            else:
                                row.update(status="complete", reason="", missing_metrics="")
                        rows.append(row)
    return pd.DataFrame(rows)


def corrected_mean_ci(x, n_tr, n_te, conf=0.95):
    x = np.asarray(x, float); J = len(x)
    if J < 2:
        return np.nan, np.nan
    se = np.sqrt((1 / J + n_te / n_tr) * x.var(ddof=1))
    h = stats.t.ppf(0.5 + conf / 2, J - 1) * se
    return x.mean() - h, x.mean() + h


def main(results: Path, out: Path, alpha_primary=0.95):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tabs, figs = out / "tables", out / "figures"
    tabs.mkdir(parents=True, exist_ok=True); figs.mkdir(parents=True, exist_ok=True)
    P = yaml.safe_load(open(ROOT / "configs" / "protocol_config.yaml"))
    prim = load_units(results / "primary")
    if not prim:
        raise SystemExit(f"no completed primary units in {results}")
    M = pd.DataFrame([r for u in prim for r in u["metrics"]])
    M["alpha"] = M["alpha"].astype(float)
    nsz = pd.DataFrame([dict(dataset=u["dataset"], repeat=u["repeat"], fold=u["fold"],
                             n_train=len(u["train_index"]), n_test=len(u["test_index"])) for u in prim])
    ntr = nsz.groupby("dataset")[["n_train", "n_test"]].mean()
    final = M[(M.run == "final") & ((M.alpha.isna()) | (np.isclose(M.alpha, alpha_primary)))].copy()
    md = ["# Statistical analysis (auto-generated from raw unit files)\n",
          f"Source: `{results.relative_to(ROOT) if results.is_relative_to(ROOT) else results}`; "
          f"completed primary units: {len(prim)}.\n",
          "Unit of analysis: outer test fold (J folds per dataset). Uncertainty: mean ± SD over folds, plus "
          "95% CI from the corrected resampled t distribution (rho = n_test/n_train). These are fold-level means; "
          "pooled out-of-fold MCC per repeat is reported separately (`pooled_oof_mcc.csv`).\n"]
    if "synthetic" in str(results):
        md.insert(0, "> **SYNTHETIC DRY RUN — NOT RESEARCH RESULTS.** Generated from `src/data/synthetic.py` with a reduced "
                     "budget solely to verify that the pipeline runs end to end. Do not cite.\n")
    # ---- completion matrix
    comp = M[M.run == "final"].groupby(["dataset", "method", "model"]).size().unstack("model")
    comp.to_csv(tabs / "completion_matrix.csv")
    # ---- main performance table
    rows = []
    for (ds, model, meth), g in final.groupby(["dataset", "model", "method"]):
        r = dict(dataset=ds, model=model, method=meth, J=len(g))
        for m in METRICS:
            lo, hi = corrected_mean_ci(g[m], ntr.loc[ds, "n_train"], ntr.loc[ds, "n_test"])
            r[f"{m}_mean"], r[f"{m}_sd"], r[f"{m}_ci_lo"], r[f"{m}_ci_hi"] = g[m].mean(), g[m].std(ddof=1), lo, hi
        r["n_selected_mean"], r["n_selected_sd"] = g.n_selected.mean(), g.n_selected.std(ddof=1)
        r["p_total"] = int(g.p_total.iloc[0])
        r["reduction_pct_mean"] = 100 * (1 - g.n_selected / g.p_total).mean()
        r["n_encoded_mean"] = g.n_encoded.mean()
        r["selection_runtime_s_mean"], r["selection_runtime_s_sd"] = g.selection_runtime_s.mean(), g.selection_runtime_s.std(ddof=1)
        r["fitness_evals_mean"] = g.n_fitness_evals.mean()
        r["mcc_degenerate_folds"] = int(g.mcc_degenerate.sum())
        rows.append(r)
    perf = pd.DataFrame(rows)
    perf["method"] = pd.Categorical(perf.method, METHODS, ordered=True)
    perf = perf.sort_values(["dataset", "model", "method"])
    perf.to_csv(tabs / "main_performance.csv", index=False)
    md.append("## Main performance (MCC primary)\n")
    for (ds, model), g in perf.groupby(["dataset", "model"], observed=True):
        md.append(f"\n### {ds} / {model}\n\n| Method | MCC mean ± SD [95% corr. CI] | ROC-AUC | PR-AUC | Sens | Spec | #features (reduction) | selection time (s) |\n|---|---|---|---|---|---|---|---|")
        for _, r in g.iterrows():
            md.append(f"| {r.method} | {r.mcc_mean:.3f} ± {r.mcc_sd:.3f} [{r.mcc_ci_lo:.3f}, {r.mcc_ci_hi:.3f}] | "
                      f"{r.roc_auc_mean:.3f} | {r.average_precision_mean:.3f} | {r.sensitivity_mean:.3f} | "
                      f"{r.specificity_mean:.3f} | {r.n_selected_mean:.1f}/{r.p_total} ({r.reduction_pct_mean:.0f}%) | "
                      f"{r.selection_runtime_s_mean:.1f} |")
    # ---- pooled OOF MCC per repeat (secondary estimand)
    from sklearn.metrics import matthews_corrcoef
    pr = pd.DataFrame([p for u in prim for p in u["predictions"]])
    pr["alpha"] = pr["alpha"].astype(float)
    pr = pr[(pr.alpha.isna()) | np.isclose(pr.alpha, alpha_primary)]
    pooled = []
    for (ds, model, meth, rep), g in pr.groupby(["dataset", "model", "method", "repeat"]):
        yt = np.concatenate(g.y_true.tolist()); yp = np.concatenate(g.y_pred.tolist())
        pooled.append(dict(dataset=ds, model=model, method=meth, repeat=rep, n=len(yt), pooled_mcc=matthews_corrcoef(yt, yp)))
    pd.DataFrame(pooled).to_csv(tabs / "pooled_oof_mcc.csv", index=False)
    # ---- paired statistics
    srows = []
    for (ds, model), g in final.groupby(["dataset", "model"]):
        piv = g.pivot_table(index=["repeat", "fold"], columns="method", values="mcc")
        fam = []
        for a_, b_ in P["analysis"]["family"]:
            if a_ in piv and b_ in piv:
                d = (piv[a_] - piv[b_]).dropna()
                res = corrected_resampled_ttest(d, ntr.loc[ds, "n_train"], ntr.loc[ds, "n_test"])
                fam.append(dict(dataset=ds, model=model, comparison=f"{a_} - {b_}", **res))
        if fam:
            adj = holm([f["p"] for f in fam])
            for f, pa in zip(fam, adj):
                f["p_holm"] = pa
            srows += fam
    S = pd.DataFrame(srows); S.to_csv(tabs / "statistical_comparisons.csv", index=False)
    md.append("\n## Paired comparisons (MCC; corrected resampled t-test, Holm within dataset × model)\n")
    md.append("Positive difference = first method better. With J = 10 folds and the Nadeau–Bengio correction, "
              "power is low; non-significance is not evidence of equivalence.\n")
    if not S.empty:
        for (ds, model), g in S.groupby(["dataset", "model"]):
            md.append(f"\n### {ds} / {model}\n\n| Comparison | ΔMCC [95% CI] | dz | W/T/L | p | p (Holm) |\n|---|---|---|---|---|---|")
            for _, r in g.iterrows():
                md.append(f"| {r.comparison} | {r.mean_diff:+.3f} [{r.ci_low:+.3f}, {r.ci_high:+.3f}] | {r.cohen_dz:.2f} | "
                          f"{r.n_wins}/{r.n_ties}/{r.n_losses} | {r.p:.3f} | {r.p_holm:.3f} |")
    # ---- stability
    sel = pd.DataFrame([s for u in prim for s in u["selections"]])
    sel["alpha"] = sel["alpha"].astype(float)
    st_rows, freq_rows = [], []
    feats = {u["dataset"]: None for u in prim}
    for u in prim:
        if u.get("pipeline") == "protocol":
            feats[u["dataset"]] = sorted({
                f for s in u.get("selections", []) for f in s.get("selected", [])
            })
        else:
            feats[u["dataset"]] = sorted({f for s in u["selections"] if s["method"] == "ALL" for f in s["selected"]})
    for (ds, meth), g in sel[(sel.run == "final") & ((sel.alpha.isna()) | np.isclose(sel.alpha, alpha_primary))].groupby(["dataset", "method"]):
        subsets = [set(s) for s in g.selected]
        pj = pairwise_jaccard(subsets)
        r = dict(dataset=ds, method=meth, n_subsets=len(subsets), jaccard_folds_mean=pj.mean() if len(pj) else np.nan,
                 jaccard_folds_sd=pj.std(ddof=1) if len(pj) > 1 else np.nan,
                 nogueira=nogueira_stability(subsets, feats[ds]))
        runs = sel[(sel.dataset == ds) & (sel.method == meth) & (sel.run != "final")]
        if len(runs):
            within = [pairwise_jaccard([set(s) for s in gg.selected]).mean()
                      for _, gg in runs.groupby(["repeat", "fold"]) if len(gg) > 1]
            r["jaccard_seeds_within_fold_mean"] = float(np.mean(within)) if within else np.nan
        st_rows.append(r)
        for f, v in selection_frequency(subsets, feats[ds]).items():
            freq_rows.append(dict(dataset=ds, method=meth, feature=f, selection_frequency=v))
    ST = pd.DataFrame(st_rows); ST.to_csv(tabs / "stability.csv", index=False)
    FQ = pd.DataFrame(freq_rows); FQ.to_csv(tabs / "selection_frequency.csv", index=False)
    md.append("\n## Feature-selection stability (final subsets across outer folds)\n\n| Dataset | Method | Jaccard mean ± SD | Nogueira Φ | Jaccard across seeds (within fold) |\n|---|---|---|---|---|")
    for _, r in ST.iterrows():
        md.append(f"| {r.dataset} | {r.method} | {r.jaccard_folds_mean:.3f} ± {r.jaccard_folds_sd:.3f} | "
                  f"{r.nogueira:.3f} | {r.get('jaccard_seeds_within_fold_mean', np.nan):.3f} |")
    md.append("\nALL selects every feature, so its stability is trivially 1 (Nogueira undefined). Stability is descriptive and "
              "says nothing about causal or clinical relevance.\n")
    # ---- SHAP
    SH = pd.DataFrame([dict(dataset=s["dataset"], method=s["method"], repeat=s["repeat"], fold=s["fold"],
                            feature=k, mean_abs_shap=v)
                       for u in prim for s in u["shap"] for k, v in s["mean_abs_shap"].items()
                       if s.get("alpha") is None or np.isclose(float(s["alpha"]), alpha_primary)])
    SH.to_csv(tabs / "shap_by_fold.csv", index=False)
    if len(SH):
        agg = SH.groupby(["dataset", "method", "feature"]).mean_abs_shap.agg(["mean", "std", "count"]).reset_index()
        agg["cv"] = agg["std"] / agg["mean"]
        agg.to_csv(tabs / "shap_summary.csv", index=False)
        # rank variability for ALL (every feature present in every fold)
        rk = SH[SH.method == "ALL"].copy()
        rk["rank"] = rk.groupby(["dataset", "repeat", "fold"]).mean_abs_shap.rank(ascending=False)
        rk.groupby(["dataset", "feature"])["rank"].agg(["mean", "std", "min", "max"]).reset_index().to_csv(
            tabs / "shap_rank_variation_ALL.csv", index=False)
        md.append("\n## SHAP (TreeExplainer, RF, outer-test rows; one-hot columns summed per original variable)\n")
        md.append("Cross-fold variation: `shap_summary.csv` (mean, SD, CV per feature) and `shap_rank_variation_ALL.csv`. "
                  "Spearman correlation between SHAP importance (ALL, mean over folds) and the hybrid selection frequency "
                  "is descriptive only.\n")
        for ds in SH.dataset.unique():
            a1 = agg[(agg.dataset == ds) & (agg.method == "ALL")].set_index("feature")["mean"]
            for meth in ["MI+BPSO", "MI+BGWO", "MI+BGA", "BPSO", "BGWO", "BGA"]:
                fq = FQ[(FQ.dataset == ds) & (FQ.method == meth)].set_index("feature").selection_frequency
                if len(fq) and len(a1):
                    rho, p = stats.spearmanr(a1.reindex(fq.index), fq)
                    md.append(f"- {ds}: SHAP(ALL) vs selection frequency({meth}): Spearman ρ = {rho:.2f}")
    # ---- convergence / budget (descriptive budget sensitivity)
    OR = pd.DataFrame([r for u in prim for r in u["optimizer_runs"]])
    if len(OR) and all(all(k in r for k in ("n_evals", "convergence", "runtime_s",
                                            "n_classifier_fits", "n_requests",
                                            "stop_reason", "n_degenerate_mcc"))
                       for r in OR.to_dict("records")):
        OR["alpha"] = OR["alpha"].astype(float)
        OR = OR[np.isclose(OR.alpha, alpha_primary)]
        B = int(OR.n_evals.max())  # actual budget used in these runs
        chk = sorted({max(1, B // 3), max(1, 2 * B // 3), B})
        crow = []
        for _, r in OR.iterrows():
            h = r.convergence
            crow.append(dict(dataset=r.dataset, method=r.method, **{f"best_at_{c}": h[min(c, len(h)) - 1] for c in chk},
                             n_evals=r.n_evals, stop_reason=r.stop_reason, runtime_s=r.runtime_s,
                             n_classifier_fits=r.n_classifier_fits, n_requests=r.n_requests,
                             degenerate_mcc=r.n_degenerate_mcc))
        CV = pd.DataFrame(crow); CV.to_csv(tabs / "optimizer_runs_budget.csv", index=False)
        bud = CV.groupby(["dataset", "method"]).agg(evals_mean=("n_evals", "mean"), evals_min=("n_evals", "min"),
                                                     runtime_mean=("runtime_s", "mean"), fits_mean=("n_classifier_fits", "mean"),
                                                     requests_mean=("n_requests", "mean"),
                                                     **{f"best_at_{c}": (f"best_at_{c}", "mean") for c in chk},
                                                     stopped_by_budget=("stop_reason", lambda s: (s == "budget").mean())).reset_index()
        bud.to_csv(tabs / "runtime_budget.csv", index=False)
        md.append("\n## Runtime and evaluation budget (per optimizer run)\n\n| Dataset | Method | unique evals (min) | requests | classifier fits | runtime s | best fitness at " +
                  " / ".join(map(str, chk)) + " evals | share stopped by budget |\n|---|---|---|---|---|---|---|---|")
        for _, r in bud.iterrows():
            md.append(f"| {r.dataset} | {r.method} | {r.evals_mean:.0f} ({r.evals_min}) | {r.requests_mean:.0f} | {r.fits_mean:.0f} | "
                      f"{r.runtime_mean:.1f} | " + " / ".join(f"{r[f'best_at_{c}']:.4f}" for c in chk) + f" | {r.stopped_by_budget:.2f} |")
        md.append(f"\nTotal MCC-degenerate inner folds across all runs: {int(CV.degenerate_mcc.sum())} (MCC set to 0, logged).\n")
    # ---- MI k choices
    mi = sel[(sel.method == "MI")]
    if len(mi) and "extra" in mi.columns and mi.extra.notna().any():
        kk = pd.DataFrame([dict(dataset=r.dataset, k=r.extra["k_selected"])
                           for _, r in mi.iterrows()
                           if isinstance(r.extra, dict) and "k_selected" in r.extra])
        kk.value_counts().rename("folds").reset_index().to_csv(tabs / "mi_k_selected.csv", index=False)
    # ---- alpha sensitivity
    sens = load_units(results / "sens_alpha")
    if sens:
        SM = pd.DataFrame([r for u in sens for r in u["metrics"]])
        if not SM.empty:
            SM["alpha"] = SM["alpha"].astype(float)
        base = M[(M.repeat == 0) & np.isclose(M.alpha.fillna(-1), alpha_primary)]
        both = pd.concat([base, SM], ignore_index=True, sort=False)
        both = both[both.alpha.notna()]
        sa = both.groupby(["dataset", "method", "alpha"], dropna=False).agg(
            mcc_mean=("mcc", "mean"),
            mcc_sd=("mcc", "std"),
            n_sel=("n_selected", "mean"),
            folds=("mcc", "size")).reset_index()
        sa.to_csv(tabs / "sensitivity_alpha.csv", index=False)
        md.append("\n## Sensitivity to alpha (repeat 0, optimizer run 0, RF; secondary/predeclared)\n\n| Dataset | Method | alpha | MCC mean ± SD | #features | folds |\n|---|---|---|---|---|---|")
        for _, r in sa.iterrows():
            md.append(f"| {r.dataset} | {r.method} | {r.alpha:.2f} | {r.mcc_mean:.3f} ± {r.mcc_sd:.3f} | {r.n_sel:.1f} | {r.folds} |")
    (out / "statistical_analysis.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---- figures
    for (ds, model), g in final.groupby(["dataset", "model"]):
        fig, ax = plt.subplots(figsize=(8, 3.6))
        data = [g[g.method == m].mcc.values for m in METHODS]
        ax.boxplot(data, tick_labels=METHODS, showmeans=True)
        for i, d in enumerate(data, 1):
            ax.scatter(np.random.default_rng(i).normal(i, 0.04, len(d)), d, s=8, alpha=.5, color="k")
        ax.set_ylabel("outer-fold MCC"); ax.set_title(f"{ds} / {model}"); ax.tick_params(axis="x", rotation=30)
        fig.tight_layout(); fig.savefig(figs / f"mcc_box_{ds}_{model}.png", dpi=130); plt.close(fig)
    for ds, g in perf[perf.model == "random_forest"].groupby("dataset"):
        fig, axs = plt.subplots(1, 3, figsize=(13, 3.8))
        for _, r in g.iterrows():
            c_ = COLORS[r.method]
            axs[0].errorbar(r.n_selected_mean, r.mcc_mean, xerr=r.n_selected_sd, yerr=r.mcc_sd, fmt="o", capsize=3, color=c_)
            axs[0].annotate(r.method, (r.n_selected_mean, r.mcc_mean), fontsize=7, xytext=(3, 3), textcoords="offset points")
            axs[1].errorbar(max(r.selection_runtime_s_mean, 0.01), r.mcc_mean, yerr=r.mcc_sd, fmt="o", capsize=3, color=c_)
            axs[1].annotate(r.method, (max(r.selection_runtime_s_mean, 0.01), r.mcc_mean), fontsize=7, xytext=(3, 3), textcoords="offset points")
            s_ = ST[(ST.dataset == ds) & (ST.method == r.method)]
            if len(s_) and r.method != "ALL":
                axs[2].scatter(s_.jaccard_folds_mean, r.mcc_mean, color=c_)
                axs[2].annotate(r.method, (s_.jaccard_folds_mean.iloc[0], r.mcc_mean), fontsize=7, xytext=(3, 3), textcoords="offset points")
        axs[0].set_xlabel("selected original features"); axs[1].set_xlabel("selection wall time per outer fold (s, log)"); axs[1].set_xscale("log")
        axs[2].set_xlabel("Jaccard stability across folds"); [a.set_ylabel("MCC (RF)") for a in axs]
        fig.suptitle(f"{ds}: trade-offs (mean ± SD over outer folds)"); fig.tight_layout()
        fig.savefig(figs / f"tradeoffs_{ds}.png", dpi=130); plt.close(fig)
    if len(SH):
        for ds in SH.dataset.unique():
            a_ = SH[(SH.dataset == ds) & (SH.method == "ALL")].groupby("feature").mean_abs_shap.agg(["mean", "std"]).sort_values("mean")
            fig, ax = plt.subplots(figsize=(6, 0.28 * len(a_) + 1.2))
            ax.barh(a_.index, a_["mean"], xerr=a_["std"], color="#4C72B0", capsize=2)
            ax.set_xlabel("mean |SHAP| (RF, ALL) ± SD across outer folds"); ax.set_title(f"{ds}: global SHAP importance")
            fig.tight_layout(); fig.savefig(figs / f"shap_global_ALL_{ds}.png", dpi=130); plt.close(fig)
            fq = FQ[FQ.dataset == ds].pivot(index="feature", columns="method", values="selection_frequency")
            fq = fq[[m for m in METHODS if m in fq.columns and m != "ALL"]].reindex(a_.index[::-1])
            fig, ax = plt.subplots(figsize=(6, 0.28 * len(fq) + 1.5))
            im = ax.imshow(fq.values, vmin=0, vmax=1, cmap="viridis", aspect="auto")
            ax.set_xticks(range(fq.shape[1]), fq.columns, rotation=40); ax.set_yticks(range(len(fq)), fq.index, fontsize=7)
            fig.colorbar(im, label="selection frequency (outer folds)"); ax.set_title(f"{ds}: selection frequency")
            fig.tight_layout(); fig.savefig(figs / f"selection_frequency_{ds}.png", dpi=130); plt.close(fig)
    if len(OR) and {"dataset", "method", "convergence"}.issubset(OR.columns):
        for ds, g in OR.groupby("dataset"):
            fig, ax = plt.subplots(figsize=(6, 3.6))
            for meth, gg in g.groupby("method"):
                L = max(len(h) for h in gg.convergence)
                H = np.array([h + [h[-1]] * (L - len(h)) for h in gg.convergence])
                ax.plot(np.arange(1, L + 1), H.mean(0), label=meth, color=COLORS.get(meth))
            ax.set_xlabel("unique fitness evaluations"); ax.set_ylabel("best inner fitness (mean over runs)")
            ax.set_title(f"{ds}: convergence under equal budget"); ax.legend(fontsize=7)
            fig.tight_layout(); fig.savefig(figs / f"convergence_{ds}.png", dpi=130); plt.close(fig)
    # pooled ROC / PR and confusion matrices for ALL vs hybrids (RF)
    from sklearn.metrics import confusion_matrix, precision_recall_curve, roc_curve
    for ds, g in pr[pr.model == "random_forest"].groupby("dataset"):
        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        for meth in ["ALL", "MI", "MI+BPSO", "MI+BGWO", "MI+BGA"]:
            gg = g[(g.method == meth) & (g.repeat == 0)]
            if not len(gg):
                continue
            yt = np.concatenate(gg.y_true.tolist()); yp = np.concatenate(gg.y_prob.tolist())
            f_, t_, _ = roc_curve(yt, yp); axs[0].plot(f_, t_, label=meth)
            p_, r_, _ = precision_recall_curve(yt, yp); axs[1].plot(r_, p_, label=meth)
        axs[0].plot([0, 1], [0, 1], "k:"); axs[0].set_xlabel("FPR"); axs[0].set_ylabel("TPR"); axs[0].legend(fontsize=7)
        axs[1].set_xlabel("recall"); axs[1].set_ylabel("precision"); fig.suptitle(f"{ds}: pooled OOF curves, repeat 0, RF")
        fig.tight_layout(); fig.savefig(figs / f"roc_pr_{ds}.png", dpi=130); plt.close(fig)
        cms = []
        for meth in METHODS:
            gg = g[(g.method == meth) & (g.repeat == 0)]
            if len(gg):
                cm = confusion_matrix(np.concatenate(gg.y_true.tolist()), np.concatenate(gg.y_pred.tolist()), labels=[0, 1])
                cms.append(dict(dataset=ds, method=meth, tn=cm[0, 0], fp=cm[0, 1], fn=cm[1, 0], tp=cm[1, 1]))
        pd.DataFrame(cms).to_csv(tabs / f"confusion_pooled_repeat0_{ds}.csv", index=False)
    print(f"analysis written to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "experiments" / "results_raw"))
    ap.add_argument("--out", default=str(ROOT / "reports"))
    a = ap.parse_args()
    main(Path(a.results).resolve(), Path(a.out).resolve())
