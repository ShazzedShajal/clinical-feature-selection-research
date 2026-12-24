# Changelog

## Phase 3.15

- Added canonical 40-unit manifest and reconciliation/validation.
- Added protocol SHAP outer-training generation and explicit status/provenance.
- Added protocol optimizer convergence and accounting fields.
- Added controlled Phase 3.15 tests and final NOT READY reports.

Unknown historical details are labeled unknown.

## 2026-12-24 Phase 3.14

- Corrected protocol wrapper/hybrid eligibility, repair, and hybrid
  inner-optimizer selection.
- Added read-only approved protocol configuration validation to the runner.
- Reverified targeted protocol tests and the full suite.
- Added Phase 3.14 implementation and verification reports.
- Project remains NOT READY; no full real-data experiment was run.

## 2026-12-23 Phase 3.13

- Added and ran a minimal real-data diagnostic smoke runner for Diabetes and
  Cleveland through the integrated protocol.
- Added machine-readable smoke evidence and protocol MI/outer-test status fields.
- Full suite: 56 passed, 0 failed, 3 warnings.
- Project remains NOT READY; no full research experiment was run.

## 2026-12-23 Phase 3.12

- Audited protocol eight-method control flow and tightened metric edge
  handling.
- Single-class ROC-AUC/AP now remain undefined rather than numeric
  placeholders.
- Full suite: 55 passed, 0 failed, 3 synthetic warnings.
- Project remains NOT READY.

## 2026-12-23 Phase 3.11

- Added vault-based outer-test access control and adversarial tests.
- Added structured expected-unit status reporting.
- Full suite: 54 passed, 0 failed, 3 synthetic warnings.
- Project remains NOT READY.

## 2026-12-23 Phase 3.10

- Added local Cleveland raw loader/checksum verification and integrated
  `processed.cleveland.data` with the experiment pipeline.
- Preserved raw `num` and applied locked binary target mapping.
- Updated Cleveland dataset documentation and provenance limitation.
- Full suite: 52 passed, 0 failed, 3 synthetic warnings.
- Project remains NOT READY.

## 2026-12-23 Phase 3.9

- Audited Cleveland local recovery: existing download archive is a binary
  0/1 modified CSV and not accepted as official UCI source.
- Protocol output now includes runner-corresponding split manifests for outer,
  inner, and fitness partitions.
- Outer-test materialization moved later in protocol orchestration.
- Full suite: 51 passed, 0 failed, 3 synthetic warnings.
- Project remains NOT READY.

## 2026-12-23

- Phase 3.8: active protocol and fitness RF defaults changed to 300 trees;
  inner/final remain at 300.
- Added deterministic split-manifest-row/hash helper and test.
- Full suite rerun: 50 passed, 0 failed, 3 synthetic statistical warnings.
- Added Phase 3.8 implementation and final verification reports.
- Official Cleveland source remains blocked; no external download was performed.
- Project remains NOT READY for research experiments.

## 2026-12-21/22

- Added protocol infrastructure, split/preflight helpers, protocol nested-CV scaffold, and request/cache counters.
- Added Diabetes/Cleveland read-only audit reports and handover-phase reports.
- Added offline official-schema-shaped Cleveland test support.
- No full real-data research experiment executed.

## 2026-12-22

- Phase 3.7 scheduler update: deterministic initial/follow-up/partial candidate-request batches for BPSO/BGWO/BGA, with BGA elite request accounting.
- Added optimizer schedule tests for 300 requests, partial batches, cache/request invariants, invalid budgets, and invalid populations.
- Full suite rerun: 49 passed, 0 failed, 3 synthetic statistical warnings.
- Added Phase 3.7 implementation and final verification reports; project remains NOT READY.
- RF 50/300/300 mismatch documented for explicit methodological decision.
- Phase 3.6 handover work started.
- Documentation and handover structure expanded.
