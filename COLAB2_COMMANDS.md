# Colab 2 Copy-Paste Commands

Run these cells in Colab 2. Use a folder owned by the Colab 2 Google account.
Do not use Colab 1's pilot folder or `/content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs`.

## 1. Checkout exact repository commit

```bash
cd /content
rm -rf /content/Clinical_Feature_Selection_Research
git clone https://github.com/ShazzedShajal/clinical-feature-selection-research.git Clinical_Feature_Selection_Research
cd /content/Clinical_Feature_Selection_Research
git fetch origin
git checkout 80c18d47c5177d3d84d2866cfc8b35aefd09545e
test "$(git rev-parse HEAD)" = "80c18d47c5177d3d84d2866cfc8b35aefd09545e"
git rev-parse HEAD
```

Do not use the Colab 1 commit for Colab 2 execution.

## 2. Install dependencies

```bash
python -m pip install -r requirements.txt
```

## 2A. Upload the assignment and approved datasets

In this fresh clone, run the upload widget and select these local files:

- `colab2_units.csv`
- `diabetes_data_upload.csv`
- `processed.cleveland.data`
- `scripts/verify_colab2_preflight.py`
- `scripts/backup_colab2_results.py`

```python
from google.colab import files

uploaded = files.upload()
print(sorted(uploaded))
```

Copy the uploaded files into the exact repository locations:

```bash
cp -f /content/colab2_units.csv /content/Clinical_Feature_Selection_Research/colab2_units.csv
cp -f /content/diabetes_data_upload.csv /content/Clinical_Feature_Selection_Research/data/raw/Diabetes/diabetes_data_upload.csv
cp -f /content/processed.cleveland.data /content/Clinical_Feature_Selection_Research/data/raw/Heart_Disease/processed.cleveland.data
mkdir -p /content/Clinical_Feature_Selection_Research/scripts
cp -f /content/verify_colab2_preflight.py /content/Clinical_Feature_Selection_Research/scripts/verify_colab2_preflight.py
cp -f /content/backup_colab2_results.py /content/Clinical_Feature_Selection_Research/scripts/backup_colab2_results.py
```

The uploaded widget files may appear in `/content`. If the browser reports a
different location, use `mv` from the displayed file path to the exact target
shown above. Do not continue until all three targets exist.

## 3. Verify dataset hashes

```bash
sha256sum data/raw/Diabetes/diabetes_data_upload.csv
sha256sum data/raw/Heart_Disease/processed.cleveland.data
sha256sum colab2_units.csv
```

Expected:

```text
7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137
a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8
1e8750d2e0c9ed94ff3f01302e0b2d3d4bcf8c8bea0c85c6321697a190b4e586
```

Stop if either hash differs.

## 4. Validate configuration

```bash
python experiments/run_experiments.py --validate-config
```

This command does not run experiments.

Run the repository helper against the exact uploaded files:

```bash
python scripts/verify_colab2_preflight.py --root /content/Clinical_Feature_Selection_Research
```

## 4A. Mount the Colab 2-owned persistent Drive folder

Mount only the Colab 2 account's own Drive. Do not mount or access Colab 1's
Google Drive folder.

```python
from google.colab import drive
drive.mount("/content/drive")

from pathlib import Path
base = Path("/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226")
staging = base / "staging" / "worker_colab2"
backup = base / "backups"
staging.mkdir(parents=True, exist_ok=True)
backup.mkdir(parents=True, exist_ok=True)
print("COLAB2_STAGING", staging)
print("COLAB2_BACKUP", backup)
```

Required paths:

```text
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/backups
```

These paths must not be under `Clinical_Feature_Selection_Research/parallel_runs`,
`parallel_runs`, or any Colab 1 pilot/output path.

## 5. Verify assignment

```bash
python -c "import pandas as pd, hashlib; c=pd.read_csv('colab2_units.csv'); cols=['experiment','dataset','repeat','fold','alpha']; ids=c[cols].astype(str).agg('|'.join,axis=1); assert len(c)==36; assert not ids.duplicated().any(); assert 'primary|early_diabetes_uci_529|0|2|0.95' not in set(ids); assert set(c.loc[c.experiment=='primary','alpha'])=={0.95}; assert set(c.loc[c.experiment=='sens_alpha','alpha'])=={0.9,0.98}; assert not ((c.dataset=='early_diabetes_uci_529')&(c.repeat==0)&(c.fold==0)).any(); print('COLAB2_ASSIGNMENT=PASS', hashlib.sha256(open('colab2_units.csv','rb').read()).hexdigest())"
```

Expected SHA-256:

```text
1e8750d2e0c9ed94ff3f01302e0b2d3d4bcf8c8bea0c85c6321697a190b4e586
```

## 6. Dry-run primary

```bash
python experiments/run_experiments.py --dry-run --exp primary --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging --worker-id colab2 --units-file colab2_units.csv
```

## 7. Dry-run sensitivity

```bash
python experiments/run_experiments.py --dry-run --exp sens_alpha --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging --worker-id colab2 --units-file colab2_units.csv
```

Both reports must show:

```text
real_dataset_load = false
outer_test_vault_access = false
real_experiment_started = false
```

## 8. Primary execution

```bash
python experiments/run_experiments.py --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging --worker-id colab2 --units-file colab2_units.csv
```

## 9. Sensitivity execution

```bash
python experiments/run_experiments.py --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging --worker-id colab2 --units-file colab2_units.csv
```

Do not run Unit 2. Colab 1 already owns `primary / early_diabetes_uci_529 / r0 / f2 / 0.95`.

## 10. Strict validate staged results

```python
import pandas as pd
from pathlib import Path
from src.validation.strict_unit_validator import canonical_result_path, validate_strict_unit

root = Path("/content/Clinical_Feature_Selection_Research")
staged = Path("/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2/results")
assignment = pd.read_csv(root / "colab2_units.csv")
bad = []

for row in assignment.itertuples(index=False):
    identity = (
        row.experiment,
        row.dataset,
        int(row.repeat),
        int(row.fold),
        float(row.alpha),
    )
    path = canonical_result_path(
        staged, row.experiment, row.dataset,
        int(row.repeat), int(row.fold), float(row.alpha),
    )
    validation = validate_strict_unit(
        path,
        identity,
        manifest_path=root / "experiments/expected_unit_manifest.csv",
        results_root=staged,
        repository_root=root,
    )
    if not validation.valid:
        bad.append((str(path), validation.reasons))

print("COLAB2_STRICT_VALIDATION", "PASS" if not bad else "FAIL")
for path, reasons in bad:
    print(path)
    print(*reasons, sep="\n")

if bad:
    raise RuntimeError("One or more staged Colab 2 results failed strict validation")
```

This does not merge or reconcile.

## 11. ZIP and download

Create a persistent backup and then download it:

```bash
python scripts/backup_colab2_results.py \
  --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2 \
  --backup-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/backups \
  --assignment /content/Clinical_Feature_Selection_Research/colab2_units.csv
```

Download the generated ZIP through the Colab file browser or explicitly:

```python
from google.colab import files
from pathlib import Path

archives = sorted(
    Path("/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/backups").glob("colab2_results_*.zip")
)
if not archives:
    raise RuntimeError("No Colab 2 backup ZIP found")
files.download(str(archives[-1]))
```

After download, place the ZIP in a dedicated local directory:

```text
results_downloads/colab2_20261226/
```

Do not overwrite Colab 1 files.

## 12. Disconnect and resume

Disconnect/reconnect does not require repeating dry-run or re-uploading
datasets. Reopen the fresh clone or a new clone, remount the Colab 2-owned
folder, restore/verify the exact commit and files, then rerun:

```bash
python scripts/verify_colab2_preflight.py --root /content/Clinical_Feature_Selection_Research
python experiments/run_experiments.py --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging --worker-id colab2 --units-file colab2_units.csv
python experiments/run_experiments.py --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging --worker-id colab2 --units-file colab2_units.csv
```

The runner skips valid completed staged JSON and leaves partial/failed units
distinguishable. Do not delete staged results or move individual JSON files.
