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

MCC primary; F1, sensitivity, specificity, precision, ROC-AUC and PR-AUC/AP secondary.

## Status

Implementation is partial and protocol-ready claims must be verified against source code and tests. Full research experiments have not been executed.

## Random Forest configuration

The active protocol uses 300 trees for fitness evaluation, inner validation,
and final model fitting. The 300 candidate-request budget is independent of
the RF tree count. Using 300 trees for fitness evaluation increases
computational cost compared with a smaller fitness RF; runtime must be
measured and reported.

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
