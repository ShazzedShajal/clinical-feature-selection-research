# Phase 3.11 Implementation Report

## Priority 1: outer-test access guard

Added `OuterTestVault` in `src/evaluation/outer_test_guard.py`. Outer-test
materialization requires explicit authorization and is limited to exactly one
materialization. The protocol finalizes outer-training MI and wrapper rerun
masks before authorization and materialization.

Adversarial tests reject unauthorized access and second materialization.

## Priority 2: unit reporting

Added `protocol_unit_status()` to enumerate primary/sensitivity expected units
and classify missing, failed, incomplete, missing-metrics, and complete units.
Tests cover failed, incomplete, missing metrics, and missing files.

## Priority 3: eight-method control flow

The controlled protocol fixture executes the integrated protocol and emits ALL,
MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, and MI+BGA metrics. This is synthetic
controlled evidence, not real research execution or complete real-data
verification.

## Priority 4: Cleveland provenance

Structural/integrity verification and SHA-256 evidence are preserved.
Independent official provenance remains unconfirmed and is not claimed.

No full real-data nested-CV, optimizer benchmark, sensitivity run, or SHAP
analysis was run.
