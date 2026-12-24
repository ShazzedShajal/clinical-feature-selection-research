# Phase 3.15 Implementation Report

## Scope

Phase 3.15 closes implementation-readiness gaps for unit reconciliation,
protocol SHAP, optimizer accounting and reproducibility closure. No primary or
sensitivity experiment, nested-CV research run, optimizer benchmark or final
SHAP analysis was started.

## Implemented

- Added canonical 40-unit manifest:
  `experiments/expected_unit_manifest.csv` (20 primary, 20 sensitivity).
- Added manifest validation and actual-versus-expected reconciliation in
  `src/reporting/analyze.py`.
- Added protocol SHAP generation from outer-training encoded observations,
  with explicit provenance/status and outer-test-use guard metadata in
  `src/evaluation/nested_cv.py`.
- Added actual optimizer convergence/accounting serialization for protocol
  wrapper and hybrid reruns, including seed, runtime, requests, unique
  evaluations, cache hits, termination and budget exhaustion.
- Added controlled SHAP, manifest and optimizer-record tests.

## Not claimed

The implementation changes do not constitute full research evidence. Cleveland
independent official provenance remains unverified and no 5x2 approved
execution is claimed.
