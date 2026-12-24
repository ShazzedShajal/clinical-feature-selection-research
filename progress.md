# Progress log

## Phase 3.15

- Added the canonical 40-unit expected-unit manifest and reconciliation
  validation.
- Added protocol SHAP outer-training generation/status/provenance.
- Expanded protocol optimizer-run accounting fields.
- Targeted Phase 3.15 tests pass; complete suite verification remains subject
  to rerun/final evidence capture.
- Strict verdict: NOT READY; no research experiment authorized. log

All times Asia/Dhaka (UTC+06:00).

## 2026-12-24 Phase 3.14
- Reconciled wrapper/hybrid eligibility and repair semantics in the integrated
  protocol runner.
- Isolated hybrid inner-validation records for optimizer selection.
- Added read-only approved-config construction validation.
- Targeted: 37 passed, 0 failed, 3 warnings (125.29 s).
- Full suite: 56 passed, 0 failed, 3 warnings (125.56 s).
- Controlled real-data smoke rerun completed for both datasets; it remains
  diagnostic/reduced and is not research evidence.
- NOT READY; no full experiment was run.

## 2026-12-23 Phase 3.13
- Ran one controlled real-data outer diagnostic split per dataset through the
  integrated protocol, with explicitly labeled reduced inner/fitness/run/budget
  settings and 300/300/300 RF.
- Diabetes 399/121 complete; Cleveland 244/59 complete; both emitted all eight
  methods.
- Smoke evidence: `experiments/phase313_smoke_evidence.json`.
- Targeted 8 passed, 3 warnings; full suite 56 passed, 3 warnings.
- NOT READY: full approved protocol evidence remains incomplete.

## 2026-12-23 Phase 3.12
- Audited actual protocol eight-method orchestration.
- Tightened binary metric input validation and single-class ROC-AUC/AP
  undefined handling.
- Targeted suite: 14 passed, 3 warnings.
- Full suite: 55 passed, 3 warnings.
- NOT READY: real-data execution evidence and other protocol evidence remain
  incomplete; no research experiment run.

## 2026-12-23 Phase 3.11
- Added architecture-level OuterTestVault and adversarial tests.
- Added expected-unit enumeration/reporting for missing, failed, incomplete,
  missing-metrics, and complete states.
- Targeted suite: 20 passed, 3 warnings.
- Full suite: 54 passed, 3 warnings.
- NOT READY: real-data eight-method evidence and statistical-insufficiency
  integration remain incomplete; no research experiment run.

## 2026-12-23 Phase 3.10
- Integrated structurally verified Cleveland `processed.cleveland.data` into
  the local loader and preflight pipeline.
- Added checksum enforcement and preserved raw `num` source loading.
- Binary mapping 0/1 remains in the experiment loader.
- Targeted suite: 18 passed, 3 synthetic warnings.
- Full suite: 52 passed, 3 synthetic warnings.
- Independent official provenance remains unconfirmed.
- NOT READY: remaining critical blockers unresolved; no full real-data
  experiment or benchmark run.

## 2026-12-23 Phase 3.9
- Audited Phase 3.8 blockers and current protocol code.
- Inspected existing Cleveland downloaded archive; it contains a 303×14
  binary 0/1 modified CSV, not the raw UCI 0–4 source.
- Protocol runner now emits outer-test, inner, and fitness split manifests
  with deterministic partition hashes.
- Protocol outer-test materialization was moved after training-side reruns
  and outer-training final MI selection.
- Targeted suite: 33 passed, 3 synthetic warnings.
- Full suite: 51 passed, 3 synthetic warnings.
- Final status: NOT READY. No full real-data experiment or benchmark run.

## 2026-12-23
- Phase 3.8 audit implemented approved RF 300/300/300 active-protocol
  configuration and updated fitness constructors/defaults.
- Added split-manifest-row serialization/hash support and a focused test.
- Full suite rerun: 50 passed, 0 failed, 3 synthetic small-fold warnings.
- Local official Cleveland archive/data search found no
  `processed.cleveland.data` or official UCI archive; Cleveland remains
  BLOCKED pending source acquisition authorization.
- Split manifests/runner identities, explicit integrated outer-test guards,
  and complete reporting/failure evidence remain unresolved.
- No full real-data nested-CV, optimizer benchmark, sensitivity experiment,
  or final SHAP analysis was run.

## 2026-12-22
- Phase 3.7: audited mandatory documents and implementation. Added explicit deterministic optimizer request batches and invalid-budget/population guards/tests.
- Optimizer-focused suite: 22 passed.
- Full suite: 49 passed, 0 failed, 3 warnings in 315.17 s.
- Split manifests, exact runner partition identity, explicit outer-test access-order guards, complete reporting/failure handling, and official Cleveland source verification remain incomplete.
- RF 50/300/300 tree mismatch documented as requiring explicit methodological approval.
- No full real-data nested-CV, optimizer benchmark, sensitivity experiment, or SHAP analysis run.

## 2026-12-21
- 2026-12-22 Phase 3.6: handover structure, offline Cleveland test strategy, project-status and quick-start docs added. 45 tests pass; full research experiment not run.
- Phase 3.5 implementation: 42 tests pass, 3 UCI Cleveland network-DNS failures, 3 warnings. Consolidated implementation report written.
- Phase 3.3 protocol outer unit now emits all eight methods in synthetic execution; 43 tests pass. Full real-data/sensitivity/split-hash evidence remains incomplete.
- Phase 3.2 shared runner split helpers, protocol completion/sensitivity reporting guards and split identity tests added; 42 tests pass. Full experiment authorization remains blocked by incomplete all-method/sensitivity/real-unit evidence.
- Phase 3.1 repeat-aware Diabetes/Cleveland preflight and RF-role runner validation added; 40 tests pass. Full experiment authorization remains blocked pending reporting/sensitivity/real-unit integration.
- Phase 3 protocol schema/reporting compatibility, real-data preflight and synthetic serialization→analysis smoke completed. 37 tests pass; no full real-data experiments run.
- Phase 2 protocol runner integration started: active protocol dispatch, two-dataset official/ raw loaders, Diabetes/Cleveland preflight gates, and protocol config updated. 35 tests pass; no full real-data experiments run.
- Phase 1 implementation infrastructure/preflight started. Request/cache counters, fold-specific eligibility
  evaluator, protocol nested-CV scaffold, and Diabetes/Cleveland preflight helpers were added. Existing
  synthetic unit/integration tests and new preflight tests pass (31 tests); no real-data experiments or
  full optimizer experiments were run.
- 13:31 Received master specification (DOCX); converted to text with pandoc (spec/MASTER_PROMPT.txt) and read in full (1069 lines).
- 13:35 Phase 0 started. Environment inspected (see environment_report.md).
- 13:36 BLOCKER B1: proxy refuses archive.ics.uci.edu (HTTP 403, `connect_rejected`). Official datasets cannot be downloaded from this workspace. User informed and asked to allow the domain or attach the official zips. Linked Mac has no connected folder; its shell shares the account allowlist.
- 13:38 Per spec section 15, continuing with unaffected tasks: Phase 0, Phase 2 (literature), Phase 4 (implementation/tests on synthetic data).
- 13:45 Phase 0 complete (G0 PASS): skeleton, venv, pinned requirements (requirements.txt + requirements.lock.txt), configs/project_config.yaml, environment_report.md, git repo.
- 13:50 Phase 4 core implemented early (unaffected by B1): fold-safe preprocessing, MI, budgeted fitness, BPSO/BGWO/BGA, nested CV. 17 tests passed. BPSO boolean-arithmetic bug found by tests and fixed.
- 13:55 Synthetic compute pilot: 0.13 s/fitness evaluation; 97.5 s per outer fold at budget 100.
- 14:00-14:40 Phase 2: 28 web-search queries, 95 records screened, 37 verified records (31 included + 6 background/provenance), 4 full texts extracted (automated). Database APIs unavailable (D011). Deliverables in literature/. G2: PASS WITH LIMITATIONS (non-exhaustive search; gap stated as not observed in sample).
- 14:45 Phase 1 code (download/ingest/parse/audit) written; parsers tested on fixtures (22 tests total pass). Download retried: all 4 refused by proxy (experiments/logs/download_attempts.json). G1: BLOCKED (B1).
- 14:50 Phase 3: protocol_v1.md + configs/protocol_config.yaml written as DRAFT; decisions D004-D011 logged. G3: NOT LOCKED (requires audit of official files).
- 15:00-15:35 Synthetic end-to-end dry run (primary 10/10, sens_alpha 5/5 units) and full analysis pipeline verified; outputs watermarked in reports/synthetic_dryrun/. Pilot report and test report written. G4: PASS (pending first parse of real files).
- 15:40 Phases 5-7 not started on research data (blocked by B1). Handover written.
