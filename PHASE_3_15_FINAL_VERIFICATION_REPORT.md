# Phase 3.15 Final Verification Report

## Strict verdict

**NOT READY**

Implementation-readiness work is substantially improved, but full research
authorization remains prohibited and required research evidence is absent.
Cleveland independent official provenance is also not resolved.

## Requirement classification

| Requirement | Classification | Evidence |
|---|---|---|
| 40-unit manifest/identity/status reconciliation | PARTIALLY VERIFIED | Canonical manifest and reconciliation/validation code added; actual approved 40-unit execution remains absent |
| Missing/duplicate/invalid/missing-metrics manifest tests | FULLY VERIFIED | `test_expected_unit_manifest_is_complete_and_consistent`, `test_expected_unit_manifest_detects_duplicates`, `test_expected_unit_reconciliation_detects_missing_and_missing_metrics` |
| Protocol SHAP integration | PARTIALLY VERIFIED | `src/evaluation/nested_cv.py:_protocol_shap_by_original`; controlled tests pass. Full final SHAP analysis was not run |
| SHAP outer-test isolation | PARTIALLY VERIFIED | Helper uses outer-training encoded matrix and records `outer_test_observations_used=false`; vault integration needs broader real-data verification |
| Optimizer accounting serialization | PARTIALLY VERIFIED | Protocol records include convergence/accounting fields; actual approved real-data records absent |
| Optimizer record tests | FULLY VERIFIED | `test_optimizer_run_validation_detects_partial_and_inconsistent_records` |
| Reproducibility audit | PARTIALLY VERIFIED | `--validate-config` and canonical config identity exist; environment/dataset/split/run provenance remain incomplete |
| Cleveland provenance | NOT VERIFIED | Local Cleveland file structurally usable; independent official provenance remains unverified |

## Exact code/test evidence

- Manifest/ reconciliation: `src/reporting/analyze.py`
- Protocol SHAP: `src/evaluation/nested_cv.py`
- Controlled tests: `tests/test_phase315_closure.py`
- Protocol serialization: `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`
- Configuration validation: `experiments/run_experiments.py --validate-config --exp primary`

## Cleveland provenance limitation

Verified locally: the packaged Cleveland-shaped processed file is structurally
loadable and an offline checksum can be recorded. Not verified: independent
official-source provenance, acquisition authorization and byte identity against
an independently authenticated official release. Resolving this requires an
authenticated official source artifact and/or authoritative provenance record,
the acquisition URL/checksum/signature, and comparison to the packaged file.
The dataset must not be silently replaced.

## Stop condition

No primary or sensitivity experiment will start. Explicit user authorization
is required even if future implementation-readiness checks pass.
