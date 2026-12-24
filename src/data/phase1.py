"""Phase 1: acquisition, provenance, parsing and audit.

Usage:
  python -m src.data.phase1 download            # try official UCI downloads (needs network)
  python -m src.data.phase1 ingest  <key> <file> [--source-note TEXT]
                                                # register a user-supplied official file
  python -m src.data.phase1 audit               # parse + audit everything in data/raw/
Raw files under data/raw/<key>/ are never modified.
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .registry import SPECS, load

ROOT = Path(__file__).resolve().parents[2]
RAW, INTERIM = ROOT / "data" / "raw", ROOT / "data" / "interim"
AUD = ROOT / "reports" / "interim" / "dataset_audit"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=6))).isoformat(timespec="seconds")


def _write_source(key, fname, url, note):
    d = RAW / key
    src = d / "SOURCE.json"
    meta = json.loads(src.read_text()) if src.exists() else {}
    meta[fname] = {"url": url, "registered_at": now(), "note": note}
    src.write_text(json.dumps(meta, indent=2))


def download():
    import requests
    results = {}
    for key, spec in SPECS.items():
        d = RAW / key; d.mkdir(parents=True, exist_ok=True)
        fname = spec.download.rsplit("/", 1)[-1]
        try:
            r = requests.get(spec.download, timeout=60)
            r.raise_for_status()
            (d / fname).write_bytes(r.content)
            _write_source(key, fname, spec.download, "downloaded by src.data.phase1 download")
            results[key] = "ok"
        except Exception as e:  # record, never fabricate
            results[key] = f"FAILED: {type(e).__name__}: {e}"
    (ROOT / "experiments" / "logs" / "download_attempts.json").write_text(
        json.dumps({"at": now(), "results": results}, indent=2))
    print(json.dumps(results, indent=2))


def ingest(key, file, note=""):
    d = RAW / key; d.mkdir(parents=True, exist_ok=True)
    dst = d / Path(file).name
    shutil.copy2(file, dst)
    _write_source(key, dst.name, SPECS[key].landing, note or "user-supplied file (attached to session)")
    print(f"registered {dst} sha256={sha256(dst)}")


def _extract(key):
    out = INTERIM / key / "extracted"
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted((RAW / key).iterdir()):
        if f.suffix.lower() == ".zip":
            with zipfile.ZipFile(f) as z:
                z.extractall(out)
                for inner in out.rglob("*.zip"):          # nested archives
                    with zipfile.ZipFile(inner) as z2:
                        z2.extractall(inner.parent / inner.stem)
        elif f.suffix.lower() == ".rar":
            if shutil.which("bsdtar"):
                subprocess.run(["bsdtar", "-xf", str(f), "-C", str(out)], check=True)
            else:
                raise RuntimeError(f"{f.name}: .rar needs bsdtar/unrar (not installed) -> blocker")
        elif f.name != "SOURCE.json":
            shutil.copy2(f, out / f.name)
    return out


def _find(out: Path, globs):
    files = [p for p in out.rglob("*") if p.is_file()]
    for g in globs:
        hits = sorted(p for p in files if fnmatch.fnmatch(p.name.lower(), g.lower()))
        if hits:
            return hits[0], [str(h.relative_to(out)) for h in files]
    return None, [str(h.relative_to(out)) for h in files]


def _cramers_v(a, b):
    t = pd.crosstab(a, b)
    if t.shape[0] < 2 or t.shape[1] < 2:
        return np.nan
    from scipy.stats import chi2_contingency
    chi2 = chi2_contingency(t, correction=False)[0]
    n = t.values.sum()
    return float(np.sqrt(chi2 / n / (min(t.shape) - 1)))


def audit_one(key):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    spec = SPECS[key]
    out = _extract(key)
    path, listing = _find(out, spec.file_glob)
    a_dir = AUD / key; a_dir.mkdir(parents=True, exist_ok=True)
    if path is None:
        raise FileNotFoundError(f"{key}: no file matching {spec.file_glob}; archive contains {listing}")
    X, y, ftypes, plog = load(key, path)
    df = X.copy(); df["target"] = y
    df.to_csv(INTERIM / f"{key}.csv", index=False)
    (INTERIM / f"{key}_types.json").write_text(json.dumps(ftypes, indent=2))
    (a_dir / "parse_log.json").write_text(json.dumps(plog, indent=2, default=str))

    n, p = X.shape
    dup_rows = int(df.duplicated().sum())
    dup_feat = int(X.duplicated().sum())
    conflicting = int(df[X.duplicated(keep=False)].groupby(list(X.columns), dropna=False)["target"]
                      .nunique().gt(1).sum()) if dup_feat else 0
    dic, aud = [], []
    for c in X.columns:
        s = X[c]
        row = {"dataset": key, "variable": c, "type": ftypes[c], "n_missing": int(s.isna().sum()),
               "pct_missing": round(100 * s.isna().mean(), 2), "n_unique": int(s.nunique(dropna=True)),
               "leakage_note": spec.leakage_notes.get(c, "")}
        if ftypes[c] == "numeric":
            row.update(min=s.min(), q1=s.quantile(.25), median=s.median(), q3=s.quantile(.75), max=s.max(),
                       n_zero=int((s == 0).sum()), n_negative=int((s < 0).sum()))
            row["mi_or_assoc_with_target"] = round(float(pd.Series(s).corr(pd.Series(y), method="spearman")), 3)
            row["assoc_measure"] = "Spearman"
        else:
            vc = s.value_counts(dropna=True)
            row["levels"] = "; ".join(f"{k}:{v}" for k, v in vc.items())
            row["mi_or_assoc_with_target"] = round(_cramers_v(s.fillna("NA"), y), 3)
            row["assoc_measure"] = "Cramer V (NA as level)"
        aud.append(row)
        dic.append({"dataset": key, "variable": c, "type": ftypes[c], "role": "predictor",
                    "classification": ("numeric" if ftypes[c] == "numeric" else
                                       "binary" if row["n_unique"] == 2 else "nominal"),
                    "possible_target_proxy": bool(spec.leakage_notes.get(c, "").find("proxy") >= 0),
                    "note": spec.leakage_notes.get(c, "")})
    dic.append({"dataset": key, "variable": "target", "type": "binary", "role": "target",
                "classification": "binary", "possible_target_proxy": False, "note": spec.target_rule})
    summary = {"dataset": key, "file": str(path.relative_to(ROOT)), "rows": n, "predictors": p,
               "expected_rows": spec.expected_rows, "rows_match_expected": n == spec.expected_rows,
               "class_counts": {"1": int(y.sum()), "0": int((1 - y).sum())},
               "class_prop_positive": round(float(y.mean()), 4),
               "minority_count": int(min(y.sum(), (1 - y).sum())),
               "n_numeric": sum(t == "numeric" for t in ftypes.values()),
               "n_categorical": sum(t != "numeric" for t in ftypes.values()),
               "cells_missing_pct": round(100 * float(X.isna().values.mean()), 2),
               "rows_with_any_missing": int(X.isna().any(axis=1).sum()),
               "duplicate_rows_incl_target": dup_rows, "duplicate_feature_vectors": dup_feat,
               "duplicate_groups_with_conflicting_labels": conflicting,
               "parse_rules_logged": len(plog["rules_applied"]), "target_raw_counts": plog["target_raw_counts"],
               "archive_listing": listing}
    # minority-per-fold check for 5x3 nested CV
    summary["min_minority_in_inner_validation_fold"] = int(summary["minority_count"] * 0.8 / 3)
    (a_dir / "audit_summary.json").write_text(json.dumps(summary, indent=2, default=str))

    # plots
    fig, ax = plt.subplots(figsize=(8, 3.2))
    miss = X.isna().mean().sort_values(ascending=False) * 100
    ax.bar(miss.index, miss.values, color="#4C72B0"); ax.set_ylabel("% missing"); ax.set_title(f"{key}: missingness")
    ax.tick_params(axis="x", rotation=90); fig.tight_layout(); fig.savefig(a_dir / "missingness.png", dpi=120); plt.close(fig)
    fig, ax = plt.subplots(figsize=(3.2, 3))
    ax.bar(["0", "1"], [int((1 - y).sum()), int(y.sum())], color=["#999999", "#C44E52"])
    ax.set_title("class balance (1 = disease)"); fig.tight_layout(); fig.savefig(a_dir / "class_balance.png", dpi=120); plt.close(fig)
    nums = [c for c in X.columns if ftypes[c] == "numeric"]
    if nums:
        k = len(nums); cols = 4; rows_ = int(np.ceil(k / cols))
        fig, axs = plt.subplots(rows_, cols, figsize=(12, 2.4 * rows_)); axs = np.atleast_1d(axs).ravel()
        for a_, c in zip(axs, nums):
            a_.hist(X[c].dropna(), bins=25, color="#55A868"); a_.set_title(c, fontsize=9)
        for a_ in axs[k:]:
            a_.axis("off")
        fig.tight_layout(); fig.savefig(a_dir / "numeric_distributions.png", dpi=110); plt.close(fig)
        if len(nums) > 1:
            cm = X[nums].corr(method="spearman")
            fig, ax = plt.subplots(figsize=(0.45 * len(nums) + 2, 0.45 * len(nums) + 1.5))
            im = ax.imshow(cm, vmin=-1, vmax=1, cmap="RdBu_r"); ax.set_xticks(range(len(nums)), nums, rotation=90)
            ax.set_yticks(range(len(nums)), nums); fig.colorbar(im); ax.set_title("Spearman (numeric)")
            fig.tight_layout(); fig.savefig(a_dir / "numeric_correlation.png", dpi=110); plt.close(fig)
    cats = [c for c in X.columns if ftypes[c] != "numeric"]
    if cats:
        k = len(cats); cols = 4; rows_ = int(np.ceil(k / cols))
        fig, axs = plt.subplots(rows_, cols, figsize=(12, 2.2 * rows_)); axs = np.atleast_1d(axs).ravel()
        for a_, c in zip(axs, cats):
            vc = X[c].fillna("NA").astype(str).value_counts()
            a_.bar(vc.index, vc.values, color="#8172B2"); a_.set_title(c, fontsize=9); a_.tick_params(axis="x", labelsize=7)
        for a_ in axs[k:]:
            a_.axis("off")
        fig.tight_layout(); fig.savefig(a_dir / "categorical_frequencies.png", dpi=110); plt.close(fig)
    return summary, aud, dic


def audit_all():
    manifest, summaries, aud_rows, dic_rows = [], [], [], []
    for key in SPECS:
        d = RAW / key
        if not d.exists() or not any(f.name != "SOURCE.json" for f in d.iterdir()):
            summaries.append({"dataset": key, "status": "NO RAW FILE (blocker B1)"}); continue
        src = json.loads((d / "SOURCE.json").read_text()) if (d / "SOURCE.json").exists() else {}
        for f in sorted(d.iterdir()):
            if f.name == "SOURCE.json":
                continue
            manifest.append({"dataset": key, "file": str(f.relative_to(ROOT)), "bytes": f.stat().st_size,
                             "sha256": sha256(f), **src.get(f.name, {"url": "UNKNOWN", "note": "no SOURCE.json entry"})})
        try:
            s, a, dct = audit_one(key)
            s["status"] = "parsed"; summaries.append(s); aud_rows += a; dic_rows += dct
        except Exception as e:
            summaries.append({"dataset": key, "status": f"FAILED: {type(e).__name__}: {e}"})
    (ROOT / "data" / "raw_data_manifest.json").write_text(json.dumps(
        {"generated_at": now(), "files": manifest}, indent=2))
    AUD.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(aud_rows).to_csv(ROOT / "reports" / "tables" / "dataset_audit.csv", index=False)
    pd.DataFrame(dic_rows).to_csv(ROOT / "data" / "data_dictionary.csv", index=False)
    (AUD / "audit_summaries.json").write_text(json.dumps(summaries, indent=2, default=str))
    print(json.dumps([{k: v for k, v in s.items() if k != "archive_listing"} for s in summaries], indent=1, default=str))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "download":
        download()
    elif cmd == "ingest":
        ingest(sys.argv[2], sys.argv[3], " ".join(sys.argv[5:]) if "--source-note" in sys.argv else "")
    elif cmd == "audit":
        audit_all()
