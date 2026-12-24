# Decisions

## Adopted scope

- Diabetes UCI 529 and Cleveland UCI 45.
- CKD excluded.

## Adopted protocol defaults

- 5×2 outer, 3 inner, 3 fitness.
- 3 optimizer runs.
- 300 candidate requests/run.
- MI top ceil(p/2).
- alpha 0.95 primary and 0.90/0.98 sensitivity.
- fitness/inner/final RF 300 (approved Phase 3.8).

Status: active protocol locked; remaining implementation verification may still
block research-experiment readiness.

Phase 3.11 adds vault-based outer-test access control and structured unit-status
reporting. Neither changes the locked scope or methodology.

Phase 3.12 retains these controls and adds explicit undefined-metric handling;
it makes no methodology or scope changes.
