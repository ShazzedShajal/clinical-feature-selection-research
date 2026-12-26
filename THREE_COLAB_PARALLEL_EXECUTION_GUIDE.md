# Three-Colab Parallel Execution Guide

This guide is for isolated staging only. Do not run all workers against the
original shared canonical result tree.

## 1. Prepare each Colab account

On each account:

1. Mount the same approved Google Drive folder.
2. Open a terminal or Colab notebook.
3. Install repository dependencies.
4. Mount Google Drive and change to the shared repository folder.

Notebook cell for each account:

```python
from google.colab import drive
drive.mount("/content/drive")

import os
os.chdir("/content/drive/MyDrive/Clinical_Feature_Selection_Research")
print(os.getcwd())
```

The shared staging path is exactly:

```text
/content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs
```

Assignment files are committed at the repository root:

```text
worker_1_units.csv
worker_2_units.csv
worker_3_units.csv
```

Use the same validated commit:

```bash
git clone https://github.com/ShazzedShajal/clinical-feature-selection-research.git
cd clinical-feature-selection-research
git checkout e24a7ecc825559530086a25bb75a0e873e5d53b3
git rev-parse HEAD
```

Confirm the hash is `e24a7ecc825559530086a25bb75a0e873e5d53b3`.

## 2. Assign units exactly once

The committed files were generated exclusively from
`experiments/expected_unit_manifest.csv`. They contain 37 eligible units:
three Diabetes repeat-0/fold-0 units are excluded by
`FOLD0_OUTER_TEST_INTEGRITY_POLICY.md`. Do not regenerate or alter these files.

```python
import pandas as pd

from pathlib import Path
for worker in ("worker_1", "worker_2", "worker_3"):
    print(worker, len(pd.read_csv(f"{worker}_units.csv")))
```

Each identity must occur in exactly one assignment file.

## 3. Mount and execute

Set the staging root to a shared folder, for example:

```text
/content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs
```

### Worker 1

```bash
cd /content/drive/MyDrive/Clinical_Feature_Selection_Research

python experiments/run_experiments.py --dry-run --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_1 --units-file worker_1_units.csv

python experiments/run_experiments.py --dry-run --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_1 --units-file worker_1_units.csv

python experiments/run_experiments.py --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_1 --units-file /content/drive/MyDrive/Clinical_Feature_Selection_Research/worker_1_units.csv

python experiments/run_experiments.py --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_1 --units-file /content/drive/MyDrive/Clinical_Feature_Selection_Research/worker_1_units.csv
```

### Worker 2

```bash
cd /content/drive/MyDrive/Clinical_Feature_Selection_Research

python experiments/run_experiments.py --dry-run --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_2 --units-file worker_2_units.csv

python experiments/run_experiments.py --dry-run --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_2 --units-file worker_2_units.csv

python experiments/run_experiments.py --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_2 --units-file /content/drive/MyDrive/Clinical_Feature_Selection_Research/worker_2_units.csv

python experiments/run_experiments.py --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_2 --units-file /content/drive/MyDrive/Clinical_Feature_Selection_Research/worker_2_units.csv
```

### Worker 3

```bash
cd /content/drive/MyDrive/Clinical_Feature_Selection_Research

python experiments/run_experiments.py --dry-run --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_3 --units-file worker_3_units.csv

python experiments/run_experiments.py --dry-run --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_3 --units-file worker_3_units.csv

python experiments/run_experiments.py --exp primary --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_3 --units-file /content/drive/MyDrive/Clinical_Feature_Selection_Research/worker_3_units.csv

python experiments/run_experiments.py --exp sens_alpha --datasets early_diabetes_uci_529 cleveland_uci_45 --pipeline protocol --n-jobs 1 --staging-root /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs --worker-id worker_3 --units-file /content/drive/MyDrive/Clinical_Feature_Selection_Research/worker_3_units.csv
```

Worker results are stored at:

```text
parallel_runs/worker_1/
parallel_runs/worker_2/
parallel_runs/worker_3/
```

No worker writes canonical `experiments/results_raw/`.

## 4. Disconnect/recovery

If a runtime disconnects:

1. Reconnect the same account.
2. Remount the same Drive folder.
3. Confirm the repository commit.
4. Re-run that worker's primary command, then sensitivity command.
5. Do not copy or rename staged result JSON manually.

Valid completed files are skipped. Invalid/partial files are not treated as
complete and must be retried without canonical acceptance.

## 5. Collect and merge

Only after all three workers finish, run merge once from a trusted runtime:

```bash
python experiments/run_experiments.py --merge-staging \
  /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs/worker_1 \
  /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs/worker_2 \
  /content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs/worker_3
```

The merge does not overwrite a conflicting canonical result. It produces
`experiments/parallel_merge_report.json`.

## 6. Reconcile and validate

```bash
python experiments/run_experiments.py --reconcile-only
python -m pytest -q
```

No real experiment should be launched until reconciliation shows 40 completed
valid units and no duplicate/conflicting staged results.
