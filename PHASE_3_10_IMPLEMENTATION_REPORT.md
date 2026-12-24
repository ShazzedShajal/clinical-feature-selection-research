# Phase 3.10 Implementation Report

## Cleveland integration

Accepted as a structurally verified local source:
`data/raw/Heart_Disease/processed.cleveland.data`

The loader and preflight verify SHA-256
`a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`
before use. Raw `num` values are preserved during source loading; binary
mapping is applied by the experiment loader:

- `0 -> 0`
- `1,2,3,4 -> 1`

The pipeline continues to use fold-local preprocessing from
`fit_transform_fold`, including training-partition median/mode imputation and
one-hot encoding. `Heart_disease_cleveland_new.csv` is not used.

Independent official provenance confirmation remains unconfirmed.

## Code

- Added `src/data/cleveland.py`.
- Updated `experiments/run_experiments.py`.
- Updated Cleveland preflight helpers to use and checksum the local file.
- Updated dataset documentation.

No full real-data experiment or optimizer benchmark was run.
