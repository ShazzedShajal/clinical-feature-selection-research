# Quick Start

Run commands from the repository root in Windows PowerShell.

## Environment and tests

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m compileall -q src experiments scripts tests
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
```

## Dataset verification

```powershell
Get-FileHash -Algorithm SHA256 .\data\raw\Diabetes\diabetes_data_upload.csv
python -c "import pandas as pd, numpy as np; d=pd.read_csv('data/raw/Diabetes/diabetes_data_upload.csv'); X=d.drop(columns=['class']); g=np.unique(X.astype(str).agg(chr(92).join,axis=1).to_numpy(),return_inverse=True)[1]; print(d.shape,d['class'].value_counts().to_dict(),len(np.unique(g)))"
```

Expected SHA-256:
`7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`.

## Training-only Random Forest pilot

```powershell
.\.venv\Scripts\python.exe .\experiments\run_matched_rf_pilot.py
```

This matched pilot compares 50, 100, and 150 trees on saved outer-training rows
only; it excludes other CSV rows before parsing. It uses three training-side
seeds, production fold-safe preprocessing, and paired validation partitions.
Its JSON and Markdown reports are written to a unique `experiments/pilot_runs/`
directory. Historical pilot reports are preserved.

The approved compact configuration now uses 50 trees consistently for fitness,
inner validation, and final outer-fold models. The choice follows the documented
smallest-within-0.005 F1 rule and runtime/compactness trade-off; it is not proof
of statistical superiority. The prior ordinal and aligned pilot values remain
archived for comparison.

## Compact diagnostic dry run

```powershell
.\.venv\Scripts\python.exe .\experiments\run_diabetes_compact.py --dry-run
```

This executes one real Diabetes outer fold in a unique isolated directory,
with candidate requests capped at 2 per optimizer run. It exercises all eight
methods, 2-run identity, group-aware splits, final 50-tree models, held-out
SHAP, strict validation, checksummed manifest, and SHAP plot generation. Its
outputs are labelled diagnostic and are not research results.

Results and manifests are written under
`experiments\diabetes_compact_v1_runs\<run_id>\`; legacy `results_raw` and
Colab artifacts are not used or overwritten.

## Compact protocol status

The approved RF setting is ready for final preflight. The full main experiment
has not been authorized or run.

The full-experiment command is gated and must not be used without explicit
authorization. The checked-in YAML keeps
`execution.full_main_experiment_authorized: false`; leave it false unless the
full run has been separately approved. After approval, an authorized copy of
the compact YAML must set that field to the boolean `true`, and the CLI still
requires the explicit confirmation flag. A direct Python API caller must pass
a fresh, one-use authorization capability; setting the YAML field alone is
insufficient. There is no compact resume mode; every restart requires fresh
authorization.

```powershell
.\.venv\Scripts\python.exe .\experiments\run_diabetes_compact.py --execute --confirm-full-experiment
```
