# Methodology

## Purpose

Describe the intended and implemented comparative feature-selection methodology.

## Scope

- Diabetes UCI 529.
- Cleveland UCI 45.
- CKD excluded.

## Methods

ALL, MI-only, BPSO-only, BGWO-only, BGA-only, MI+BPSO, MI+BGWO, MI+BGA.

## Phase 3.15 protocol closure

The canonical expected-unit manifest has 20 primary units and 20 sensitivity
units. Protocol SHAP is explanatory only and must use only outer-training fitted
models and outer-training observations. SHAP must not affect feature, optimizer
or model selection. Cleveland official independent provenance remains
unverified. No implementation-readiness closure authorizes research execution.

## Validation

Primary protocol: 5×2 outer CV, 3-fold inner CV, 3-fold fitness CV, 3 optimizer runs.

## Metrics

For `diabetes_compact_v1`, MCC is the singular primary evaluation metric
(`primary_metric: mcc`). F1, accuracy, precision, sensitivity, specificity,
ROC-AUC, average precision and Brier score are secondary. The pooled
out-of-fold MCC is computed once from row-level predictions; it is not a mean
of fold MCC values. Fold metrics and ranking means remain descriptive.

## Status

Implementation is partial and protocol-ready claims must be verified against source code and tests. Full research experiments have not been executed.

## Random Forest configuration

The legacy primary protocol described here uses 300 trees for fitness
evaluation, inner validation, and final model fitting. The 300 candidate-request
budget is independent of the RF tree count. The separately configured
`diabetes_compact_v1` protocol uses 50 trees at all three stages; see the
[compact research protocol](../COMPACT_RESEARCH_PROTOCOL.md). The shared
generic RF defaults remain 300 for legacy callers, while the compact runner
passes its authoritative YAML counts explicitly. Runtime must be measured and
reported for each protocol.

## Split-manifest and outer-test controls

The protocol runner records outer-test, inner, and fitness partition
identities and deterministic hashes in each unit record. Outer-test predictors
and labels are materialized only after training-side feature selection and
outer-training reruns; final outer-test evaluation is the terminal protocol
stage. An `OuterTestVault` architecture object denies unauthorized access and
permits exactly one materialization after explicit training-side finalization.

Metric undefinedness is not silently replaced with zero. Single-class
ROC-AUC/AP and invalid metric inputs are recorded or rejected distinctly.

Phase 3.13 real-data smoke tests are diagnostic only: reduced inner/fitness
splits, run count and request budget are explicitly labeled and must not be
cited as research performance results.

## Phase 3.14 implementation reconciliation

Wrapper-only optimizers use unrestricted predictor eligibility. Hybrid methods
use fold-specific MI eligibility during fitness evaluation and project final
hybrid chromosomes to the outer-training MI mask. Empty projections are repaired
from the MI ranking. Inner-validation optimizer selection is isolated to
hybrid method records. Approved configuration construction can be checked
without execution using:

`python experiments/run_experiments.py --exp primary --validate-config`
