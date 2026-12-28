# Project Status

## Independent compact final preflight - 2026-12-28

- **Remediation status:** the direct fold authorization bypass is closed at the
  `run_outer_fold_protocol()` boundary. Compact identity is derived from
  validated runtime context and approved settings; missing markers, permits,
  invalid permits and reused permits fail closed before preprocessing.
- **Primary metric:** MCC is officially designated `primary_metric: mcc`.
  Pooled out-of-fold MCC is reported from pooled predictions; all other
  metrics remain secondary and preserve the existing aggregation rules.

- **Verdict:** `NOT_READY`.
- **Critical authorization blocker:** the compact production runner requires
  an explicit true YAML value and fresh one-use capability, but a direct
  `run_outer_fold_protocol()` call can omit the compact marker and proceed
  without its run-scoped permit. A synthetic spy reproduced entry into
  preprocessing; no model fit or test evaluation was run.
- **Reporting decision unresolved:** the general methodology names MCC primary
  for the legacy protocol. The active compact protocol describes multiple
  "primary row-level metrics" and does not unambiguously designate one primary
  endpoint. Do not silently inherit or invent the compact primary metric.
- **Aggregation:** pooled OOF row-level metrics, unweighted mean of defined
  fold ROC-AUC/AP, descriptive fold mean/sample SD, exact-once observation
  coverage, aggregate reproduction and checksum validation are implemented
  and covered by synthetic tests.
- **Verified configuration:** checked-in authorization remains `false`;
  dataset file hash matches the pinned SHA-256; protocol settings remain
  unchanged. Historical compact diagnostics remain isolated; no production
  run was found.
- **Validation:** focused tests 47 passed; full suite 250 passed; compilation,
  YAML/config checks and `git diff --check` passed. Three existing
  synthetic-statistics warnings remain.
- No production or diagnostic unit, full experiment, commit or push occurred.
  No real outer-test observations or labels were loaded or evaluated. The
  worktree was already dirty and unrelated changes were preserved.
- See [FINAL_PREFLIGHT_REPORT.md](FINAL_PREFLIGHT_REPORT.md) for evidence,
  commands, workload arithmetic and remaining limitations.

Production authorization must remain disabled until the direct-call bypass is
closed and the compact primary metric is explicitly approved. The user must
separately authorize any later production execution.

## Final RF configuration approval — 2026-12-28

- **Approved compact RF count:** 50 trees for fitness evaluation, inner
  validation, and final outer-fold models.
- **Decision basis:** three-seed matched pilot with production preprocessing;
  smallest candidate within 0.005 absolute mean validation F1 of the best.
- **Matched mean F1 (sample SD):** 50 = 0.9274 (0.0067), 100 = 0.9296
  (0.0123), 150 = 0.9308 (0.0140). Each candidate led on one seed; no
  statistical-significance or superiority claim is made.
- **Protocol changes:** none to CV, seeds, budgets, runs, population, objectives,
  methods, or preprocessing.
- **Execution:** no full five-fold experiment was run. Prior diagnostics and
  their manifests remain historical artifacts with their original 100-tree
  settings; the new config is separately verified by synthetic manifest tests.
- **Status at configuration approval:** `READY_FOR_FINAL_PREFLIGHT`; superseded
  by the final audit status above.

The earlier status entries below are archival snapshots from before the
approved 50-tree update and the authorization/aggregation remediation.

## Diabetes compact protocol status

- **Implementation status:** `IMPLEMENTATION_READY = YES` for the isolated compact
  runner and strict diagnostic validation.
- **Pilot status:** `PILOT_READY = NO` for a production tree-count justification:
  the original ordinal-encoded pilot recommended 100; a fold-safe
  preprocessing-aligned recheck recommended 50.
- **Configured RF:** 100 trees, retained as the user-confirmed setting; no claim
  of optimality is made.
- **Full experiment status:** `FULL_EXPERIMENT_READY = NO`; no full main experiment
  has been run.
- **Full experiment authorization:** not granted.
- **Diagnostic evidence:** one real Diabetes fold, 2 candidate requests/run,
  all 8 methods, 12 outer and 36 inner optimizer-run records, complete SHAP,
  strict unit validation passed, manifest and checksums verified.
- **Full test suite:** 226 passed, 3 existing synthetic-statistics warnings.
- **Dataset identity:** SHA-256
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`.
- **Configuration identity:** `30209cebc4ce51679568fb639e7fc7386c3faaaee9527a2fc082911d6bf8e4d1`.
- **Latest diagnostic:** `experiments/diabetes_compact_v1_runs/20261227T203523_446564Z_4ae12e08`.

The Phase 3 sections below are historical reports for the legacy two-dataset
protocol. They do not describe the active compact runner.

Verified compact pilot metrics:

| Trees | Mean F1 | Mean accuracy | Mean ROC-AUC |
|---:|---:|---:|---:|
| 50 | 0.9337 | 0.9119 | 0.9541 |
| 100 | 0.9429 | 0.9243 | 0.9675 |
| 150 | 0.9222 | 0.8964 | 0.9570 |

These are from the prior ordinal-encoded pilot. The production-preprocessing
aligned recheck yielded F1 0.9491, 0.9355, and 0.9342 for 50, 100, and 150
trees, respectively.

The first pilot used ordinal category codes; the production pipeline uses
fold-fitted one-hot encoding. The aligned check therefore changes the selected
candidate to 50. The 100-tree config remains only because of the confirmed
user decision. Resolve this methodological mismatch before calling the full
experiment ready.

**Scope:** UCI 529 Diabetes and UCI 45 Cleveland. CKD is excluded.

**Overall status:** Phase 3.7 implementation and verification audit complete. **NOT READY** for research experiments. Full research experiment authorization is not granted.

## Phase 3.9 status

**NOT READY**. Protocol split-manifest emission and later outer-test
materialization were implemented, and the full suite passed 51 tests with 3
visible synthetic warnings. Cleveland `processed.cleveland.data` is structurally
verified and locally integrated; independent official provenance remains
unconfirmed. Complete reporting/execution evidence remain critical blockers.

## Phase 3.11 status

**NOT READY**. Architecture-level outer-test vault protection and structured
expected-unit reporting were added. Controlled all-eight-method protocol tests
pass, but synthetic evidence is not complete real-data execution evidence.
Independent official Cleveland provenance and some statistical-insufficiency
integration remain unresolved.

## Phase 3.12 status

**NOT READY**. The actual protocol contains all eight controlled paths, and
metric edge handling was tightened, but synthetic execution evidence does not
prove full real-data execution. Complete protocol evidence and independent
Cleveland provenance remain unresolved.

## Phase 3.13 status

**NOT READY**. Minimal one-split-per-dataset real-data diagnostic smoke tests
completed through the integrated protocol for all eight methods. Diagnostic
splits/budgets/runs are reduced and not research results. Full approved
5x2/3/3/300-request evidence and independent Cleveland provenance remain
unresolved.

## Phase 3.14 status

**NOT READY**. Protocol implementation defects affecting wrapper/hybrid
eligibility and inner optimizer selection were corrected; approved
configuration construction is verified; targeted tests and the full suite pass.
Controlled real-data smoke evidence is updated. Full approved 5×2 real-data
execution, alpha sensitivity, optimizer benchmark, and SHAP evidence remain
unverified and no full experiment was run.

## Phase 3.15 status

**NOT READY**. The canonical 40-unit manifest, reconciliation/validation
helpers, controlled protocol SHAP metadata/generation and expanded protocol
optimizer accounting are implemented and targeted tests pass. Approved
execution evidence, independent Cleveland provenance and final reproducibility
closure remain incomplete. Explicit experiment authorization is required.

## Verified baseline

- 45-test baseline suite passed before Phase 3.6 baseline audit.
- The latest 3.5 report recorded 42 passes and 3 network-dependent Cleveland failures.
- Offline Cleveland-shaped test fixtures are now being used for ordinary tests; they are not UCI source data.

## Known blockers

- The protocol is not fully reconciled with every legacy module.
- The 300-request scheduler should be made deterministic rather than exception-driven.
- Phase 3.7 scheduler batches are implemented and focused tests pass; exact runner/three-optimizer accounting remains to be verified across real protocol units.
- All eight methods require complete protocol inner/outer execution evidence.
- Split manifests and exact preflight/runner partition hashes need stronger evidence.
- Reporting primary/sensitivity and failed/incomplete/missing units need verification.
- Official Cleveland data is not packaged locally; ordinary tests must remain offline.
- Phase 3.8 changed the active protocol to 300/300/300 after the approved RF
   decision. Remaining split-manifest, access-guard, reporting, and Cleveland
   source blockers are still unresolved.

## Phase 3.7 verification snapshot

- Full suite: 49 passed, 0 failed, 3 warnings.
- 300-request scheduler: verified in deterministic synthetic/counting and RF-focused tests.
- All eight method dispatch: partially verified; complete protocol evidence remains incomplete.
- Split manifests and exact runner identity: not verified.
- Outer-test access-order guards: partially verified; explicit guarded access mechanism remains incomplete.
- Reporting/failure handling: partially verified.
- Cleveland: blocked by absent local official source.
- RF mismatch: requires user decision.
- No full real-data nested-CV, optimizer benchmark, sensitivity run, or SHAP run was performed.

## Do not claim

- Full experiment readiness.
- Synthetic test results as research findings.
- Official Cleveland provenance from the local unverified CSV.
- The project as a complete reproducible official-data experiment before source acquisition and protocol lock.
