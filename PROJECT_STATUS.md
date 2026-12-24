# Project Status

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
