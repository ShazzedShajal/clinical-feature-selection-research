# AI Agent Handover

## Project

M.Sc. CSE comparative hybrid filter-wrapper feature-selection project.

## Current status

Implementation and verification in progress. Full research experiments have not been authorized/executed.

## Critical boundaries

- Two datasets only.
- No CKD.
- No full real-data optimization or sensitivity run.
- No synthetic result as research evidence.
- No protocol-ready claim without source code/test evidence.

## Entry points

## Phase 3.15 handover

- Canonical unit manifest: `experiments/expected_unit_manifest.csv`.
- Strict project verdict: NOT READY.
- Protocol SHAP implementation is controlled and explanatory only; full SHAP
  analysis remains unauthorized.
- Do not start experiments from implementation-readiness tests. Explicit user
  authorization is mandatory even after future readiness checks pass.

- `experiments/run_experiments.py`
- `src/evaluation/nested_cv.py`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `src/reporting/analyze.py`
- `configs/protocol_config.yaml`

## Tests

Run from repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q
```

## Next tasks

1. Resolve remaining request-scheduler contract.
2. Complete all eight protocol method inner/outer semantics.
3. Complete split manifests and exact partition hashes.
4. Complete reporting/sensitivity/error-unit handling.
5. Obtain/attach official Cleveland source for research execution.

## Phase 3.14 status

Implemented protocol reconciliation and read-only approved-config validation.
NOT READY for full research execution; full 5×2/300-request real-data units,
primary/sensitivity reporting evidence and independent Cleveland provenance
remain blockers. No full experiment was run.
