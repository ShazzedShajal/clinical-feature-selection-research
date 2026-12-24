# Reproduction instructions

1. **Environment.** Python 3.13 (tested 3.13.18).
   - Linux/macOS: `python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`
   - Windows: `py -m venv .venv` then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. If PowerShell blocks activation, call the venv python directly; do not weaken the execution policy.
   - Exact versions of every installed package: `requirements.lock.txt`.
2. **Tests:** `python -m pytest -q`. Expect 22 passed.
3. **Data (Phase 1).** Use `python -m src.data.phase1 download` if archive.ics.uci.edu is reachable. Otherwise download the official zips manually from the UCI pages listed in `configs/project_config.yaml` and register each one: `python -m src.data.phase1 ingest <key> <path> --source-note "<who/when>"`. Then run `python -m src.data.phase1 audit`, which writes `data/raw_data_manifest.json` (SHA-256), `data/data_dictionary.csv`, `reports/tables/dataset_audit.csv` and the plots under `reports/interim/dataset_audit/`.
4. **Lock the protocol (Phase 3).** Review the audit, record dataset decisions in `decision_log.md`, set `protocol_version: "1.0"` in `configs/protocol_config.yaml`, and commit.
5. **Experiments (Phase 5).** Run `python experiments/run_experiments.py --exp primary --max-minutes 110 --n-jobs 2`, rerunning until no units remain, then do the same with `--exp sens_alpha`. Each finished unit is skipped on rerun; the manifest is `experiments/experiment_manifest.csv`. Expected total: about 4 h on 2 cores.
6. **Analysis (Phase 6):** `python -m src.reporting.analyze --results experiments/results_raw --out reports`
7. **Seeds.** Global seed 2026. Outer splits use RepeatedStratifiedKFold(random_state=2026). All other seeds come from crc32 of (global seed, dataset, repeat, fold, method, α, run); see `src/evaluation/nested_cv.py:derive_seed`.
