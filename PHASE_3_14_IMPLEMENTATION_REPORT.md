# Phase 3.14 Implementation Report

## Scope

Phase 3.14 reconciled the integrated protocol runner and read-only configuration
construction with the locked research protocol. No full real-data research
experiment was authorized or run.

## Implementation changes

- Corrected protocol outer reruns so wrapper-only and hybrid chromosomes use
  distinct eligibility/ranking inputs.
- Isolated hybrid inner-validation optimizer scores for inner optimizer
  selection.
- Preserved unrestricted wrapper-only eligibility and fold-specific MI
  eligibility for hybrids.
- Corrected hybrid empty-projection repair to use the MI ranking.
- Added `--validate-config` to the experiment runner for approved
  configuration construction without unit execution.

## Protocol and evidence status

The approved configuration constructs successfully with 5×2 outer splits,
3-fold inner CV, 3-fold fitness CV, 3 independent runs, population 20,
300 requests, 300 RF trees, and primary alpha 0.95. Targeted and full tests
pass. Phase 3.13 diagnostic real-data evidence was rerun after implementation.

This is not full 5×2/300-request research evidence.
