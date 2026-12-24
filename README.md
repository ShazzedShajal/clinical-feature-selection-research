# Hybrid filter–wrapper feature selection for clinical tabular data (M.Sc. CSE, MIST)

Provisional title: *A Comparative Evaluation of Hybrid Filter-Wrapper Feature Selection for Reliable Clinical Machine Learning.* The master specification is `MASTER_PROMPT.docx`; a text conversion is in `spec/MASTER_PROMPT.txt`.

**Current status: implementation and verification in progress; full research experiments have not been authorized.** See `PROJECT_STATUS.md`, `AGENT_START_HERE.md`, `progress.md`, `decision_log.md`, and `PHASE_3_6_FINAL_VERIFICATION_REPORT.md`.

Active dataset scope: UCI Diabetes 529 and UCI Cleveland 45. CKD is excluded.

## Layout
```
configs/            project_config.yaml, protocol_config.yaml (draft v1)
data/raw/           diabetes official/raw files and any official Cleveland source acquired for research
data/interim/       parsed CSV + feature-type JSON (written by Phase 1)
literature/         search_log, screening_log, papers.csv, references.bib, extraction_matrix, review draft, gap synthesis
src/data/           registry (parsers, target rules, leakage notes), phase1 (download/ingest/audit), synthetic (tests only)
src/preprocessing/  fold-safe column-wise preprocessing
src/feature_selection/  MI filter, budgeted inner-CV fitness, BPSO/BGWO/BGA
src/models/         final classifiers (RF, XGBoost)
src/evaluation/     nested CV per outer fold, metrics, corrected resampled t-test, Holm
src/explainability/ Jaccard, selection frequency, Nogueira stability
src/reporting/      analyze.py (all tables/figures from raw unit files)
experiments/        run_experiments.py (resumable), pilot/, logs/, results_raw*/
tests/              unit + integration tests (incl. outer-test corruption leakage test)
reports/            tables/, figures/, synthetic_dryrun/ (pipeline check only, NOT research results)
```

## Reproduce (Linux/macOS; Windows equivalents in brackets)
```bash
python3 -m venv .venv                          # [py -m venv .venv]
.venv/bin/python -m pip install -r requirements.txt   # [.\.venv\Scripts\python.exe -m pip install -r requirements.txt]
.venv/bin/python -m pytest -q                   # all tests must pass
# Phase 1: either download (needs archive.ics.uci.edu reachable) ...
.venv/bin/python -m src.data.phase1 download
# ... or register official zips you downloaded yourself:
.venv/bin/python -m src.data.phase1 ingest ckd_uci_336 /path/to/chronic+kidney+disease.zip --source-note "downloaded by <name> on <date> from UCI"
.venv/bin/python -m src.data.phase1 audit
# Phase 5 (resumable; rerun the same command until all units are done)
.venv/bin/python experiments/run_experiments.py --exp primary --max-minutes 110 --n-jobs 2
.venv/bin/python experiments/run_experiments.py --exp sens_alpha --max-minutes 110 --n-jobs 2
# Phase 6
.venv/bin/python -m src.reporting.analyze --results experiments/results_raw --out reports
```
Expected run time on 2 CPU cores: about 4 h for Phase 5 (pilot estimate, see `protocol_v1.md` §8).

## Integrity rules followed
No fabricated data, citations or results. Synthetic data appear only in tests and the labelled dry run (`reports/synthetic_dryrun/`). Every learned step happens inside training folds. Deviations are logged in `decision_log.md`.
