# Methodology

See [docs/research/methodology.md](docs/research/methodology.md) for the active
project methodology. The locked scope is UCI 529 Diabetes and UCI 45 Cleveland;
CKD is excluded. The approved nested-CV, optimizer, alpha, RF, and split
configuration is in [configs/protocol_config.yaml](configs/protocol_config.yaml).
Diagnostic reductions must never be represented as research results.

## Phase 3.15 closure

SHAP is explanatory only: protocol generation uses only outer-training fitted
models and outer-training encoded observations; outer-test observations must not
fit or determine explanations. Canonical unit reconciliation covers 20 primary
and 20 sensitivity units. These closures do not authorize or replace experiment
execution.
