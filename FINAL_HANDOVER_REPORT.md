# Handover report

## Phase 3.14 addendum (2026-12-24)

Phase 3.14 implementation reconciliation and controlled verification are complete.
The project remains NOT READY for full research execution: approved 5×2,
300-request real-data units and sensitivity/SHAP evidence are not run, and
Cleveland independent official provenance is unconfirmed. The approved
configuration is constructible and validated read-only. No full experiment was
started.

## Phase 3.15 addendum

The project remains **NOT READY**. Phase 3.15 adds the canonical 40-unit
manifest/reconciliation, protocol SHAP outer-training generation/status
provenance and expanded optimizer accounting. It does not provide approved
research execution evidence or resolve Cleveland independent provenance.
Explicit authorization is required before any experiment.

**Project status: PARTIALLY COMPLETED — BLOCKED on data access (B1).**
Date: 2026-12-21 (Asia/Dhaka). Spec: `MASTER_PROMPT.docx` v1.0, read in full (1069 lines after conversion).

## 1. Executive summary
- The workspace cannot reach `archive.ics.uci.edu` (proxy HTTP 403, logged 4 times in `experiments/logs/download_attempts.json`). The spec forbids unofficial copies (4.1, 11), so **no research data were used and no research results exist**.
- Everything that does not depend on the data is done and tested: environment, literature review, full implementation, unit and leakage tests, a draft protocol, a compute pilot, and an end-to-end dry run on synthetic data that exercises every planned table and figure.
- **To finish:** allow the domain (claude.ai → Settings → Capabilities → add `archive.ics.uci.edu`) or attach the official zips. After that the remaining phases are about 4 h of compute plus review: audit → lock → run → analyse → report.

## 2. Phase / gate status
| Phase | Gate | Status | Evidence |
|---|---|---|---|
| 0 Environment | G0 | **PASS** | `environment_report.md`, `requirements*.txt`, tests 22/22 |
| 1 Data audit | G1 | **BLOCKED (B1)** | pipeline ready: `src/data/phase1.py`, `src/data/registry.py` |
| 2 Literature | G2 | **PASS with limitations** | `literature/*` (see §4) |
| 3 Protocol | G3 | **DRAFT, not locked** | `protocol_v1.md`, `configs/protocol_config.yaml`, `decision_log.md` |
| 4 Code/tests/pilot | G4 | **PASS** (parsers not yet run on real files) | `test_report.md`, `pilot_report.md` |
| 5 Experiments | G5 | not started (B1) | runner `experiments/run_experiments.py` |
| 6 Analysis | G6 | not started on real data; pipeline verified on synthetic | `src/reporting/analyze.py`, `reports/synthetic_dryrun/` |
| 7 Reporting | — | not started (needs results). Methods are fully specified in `protocol_v1.md` | — |
| 8 Handover | G7 | this document (interim) | `artifact_manifest.csv`, `reproduction_instructions.md` |

## 3. Datasets
None used yet. Planned: UCI CKD (336), Cleveland (45), Early-Stage Diabetes (529). CKD Risk Factor (857) is the reserve. Target rules and a priori leakage flags are in `src/data/registry.py`. Points to check during the audit:
- the CKD ARFF format quirks (handled by logged rules R1–R3);
- the diabetes repository metadata says "Has Missing Values? Yes" while its variable table says no;
- CKD `sc`/`bu`/`al`/`sg` as possible target proxies (D010).

## 4. Literature
- 28 queries (general web search, top 10 each), 95 records screened, 37 verified records (31 included, 6 background/provenance), 4 full texts read through automated extraction (P21, P23, P24, P25).
- **Limitation:** bibliographic databases (Scopus, IEEE, Crossref, Semantic Scholar, Europe PMC APIs) were unreachable or rate-limited, so there are no hit counts and the search is not exhaustive (D011).
- All seven Appendix C references were verified. Two have caveats: Barrera-García is vol. 9 (2024), published online 2023-12-25; Lundberg & Lee pages are 4765–4774 per the NeurIPS metadata (a later Nature paper cites 4768–4777).
- Records with fields still marked "verify": P23 (title not captured verbatim), P26 (journal inferred from DOI), P27 (co-authors), P28 (year), P35 (dataset creators/DOI).
- **Main finding (sample-limited):** none of the 4 applied studies read in full reports nested validation. Several apply feature selection or preprocessing before splitting, and none run budget-matched wrapper-only baselines or stability-aware statistical comparison. The candidate gap is in `literature/gap_synthesis.md` and is stated as "not observed in the inspected sample". No "first" claim is made.

## 5. Code and environment
- Python 3.13.18, scikit-learn 1.10.0, xgboost 3.4.1, shap 0.54.1 (full list in `requirements.lock.txt`). Linux container with 2 CPUs and 7–8 GB RAM, instead of Windows 11 (D001).
- Architecture: see `README.md`.
- Key properties: original-variable selection; exact budget accounting (unique evaluations / requests / fits); deterministic seeds; atomic, resumable unit files; leakage integration test.

## 6. Experiment completion matrix
Research experiments: 0 of 30 primary units and 0 of 15 sensitivity units (blocked). Synthetic dry run: 10/10 primary and 5/5 sensitivity (`experiments/experiment_manifest_synthetic.csv`). Failed runs: none. Bugs fixed during testing are listed in `pilot_report.md`.

## 7. Results
**None. No research results are reported.** The numbers in `reports/synthetic_dryrun/` come from generated data and must not be cited.

## 8. Decisions requiring student / supervisor review
1. **D010:** keep or exclude possible CKD target proxies (`sc`, `bu`, `al`, `sg`). This changes the dataset definition, and CKD is likely near ceiling with them included.
2. **D007:** α fixed at 0.95, with {0.90, 0.98} as a sensitivity analysis instead of inner-CV selection. This narrows spec 6.5.
3. **D008:** the hybrid MI pre-filter is fitted on outer-train, which makes inner fitness mildly optimistic. Outer estimates are unaffected. The alternative is per-inner-fold candidate sets.
4. **D006:** a budget of 300 unique evaluations is small relative to typical literature settings. Cost-driven, from the pilot.
5. **D009:** no hyperparameter tuning of the final classifiers.
6. **D011:** rerun the literature search in Scopus / Web of Science / IEEE Xplore through MIST access and record hit counts. Check the "verify" fields in `literature/papers.csv` before citing.
7. Pre-filter fraction (0.5) and MI k grid {25, 50, 75}% are predeclared but arbitrary. Consider whether a sensitivity analysis is needed.
8. Whether TRIPOD+AI should be applied formally as a checklist in the thesis.

## 9. Known issues and threats to validity (anticipated)
Small datasets (J = 10 folds gives low statistical power); near-ceiling performance on CKD; selected subsets depend on the classifier (RF fitness); the literature search is non-exhaustive; parsers have been verified on fixtures only; Windows execution is untested (Linux used).

## 10. Next steps once data are available (exact commands)
```bash
python -m src.data.phase1 download        # or: ingest <key> <zip> --source-note "..."
python -m src.data.phase1 audit
# review audit -> record dataset decisions -> lock protocol (decision_log.md, protocol_version "1.0")
python experiments/run_experiments.py --exp primary --max-minutes 110 --n-jobs 2     # repeat until done (~3 h)
python experiments/run_experiments.py --exp sens_alpha --max-minutes 110 --n-jobs 2  # (~1 h)
python -m src.reporting.analyze --results experiments/results_raw --out reports
```
Then Phase 7: write the technical report from `reports/statistical_analysis.md` and the tables, cross-checking every number against the raw unit files.

**This project is not ready for thesis submission and must not be presented as such without a human academic review.**
