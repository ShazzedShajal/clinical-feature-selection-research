# Final Consolidated Remediation Report

## A. Executive verdict

**Both original blockers are resolved.** The compact outer-fold boundary now
fails closed when compact identity or a valid run-scoped production permit is
missing, and MCC is bound as the singular primary compact metric.

**Repository technical verdict: READY_FOR_FULL_EXPERIMENT**, subject to a
separate explicit future production authorization decision.

**Production execution remains disabled:** 
`execution.full_main_experiment_authorized: false`. No production or
diagnostic experiment unit was launched during remediation.

## B. Authorization remediation

### Root cause

The original outer-fold authorization function treated a missing compact
protocol marker as legacy execution and returned before requiring a
run-scoped permit. Consequently, a direct call could omit compact marker fields
and reach fold setup and preprocessing.

### Implementation

- `run_outer_fold_protocol()` now passes the dataset identity and runtime
  context to `authorize_compact_outer_fold()`.
- Compact identity is established from the protocol marker, trusted runtime
  context, or approved compact settings. A caller cannot create compact identity
  from a simple boolean.
- Missing compact markers are rejected for compact executions.
- Missing, invalid, expired, or reused `ProductionAuthorization` capabilities
  are rejected.
- Production execution permits are one-use for the run and limited to repeat 0,
  folds 0 through 4 in exact order.
- Diagnostic compact execution does not accept a production permit.
- Legacy protocol calls remain valid when compact identity is not present.

### Regression evidence

The tests cover direct compact fold invocation without a marker or capability,
production executor and preprocessing/model-fitting spies, missing and invalid
capabilities, reused capabilities, expired capabilities, legitimate authorized
compact doubles, ordered fold permits, and legacy protocol behavior.

## C. Primary metric remediation

### Official designation

The active compact YAML declares:

```yaml
reporting:
  primary_metric: mcc
```

MCC is the only primary metric. F1, accuracy, precision, sensitivity,
specificity, ROC-AUC, average precision, and Brier score are secondary.

### Configuration and validator

The compact validator rejects missing or conflicting `primary_metric`
declarations and rejects MCC if it is also declared secondary.

### Aggregation and reporting

- Threshold-based row-level metrics, including pooled MCC, are recomputed from
  pooled out-of-fold predictions.
- Every observation is required exactly once across the five outer folds.
- ROC-AUC and average precision remain unweighted means of defined fold values.
- Fold means and sample standard deviation (`ddof=1`) remain descriptive.
- Pooled out-of-fold MCC is reported from pooled predictions, not as a mean
  of fold MCC values.
- Existing secondary metric calculations were not changed.
- All eight methods use the same schema and primary metric definition.

## D. Verification evidence

### Commands

- Focused compact tests:
  `python -m pytest -q tests/test_compact_authorization_and_aggregation.py tests/test_compact_protocol.py`
- Authorization, metric, leakage and compact preflight tests:
  `python -m pytest -q tests/test_compact_authorization_and_aggregation.py tests/test_compact_protocol.py tests/test_preflight.py tests/test_no_leakage.py`
- Full suite: `python -m pytest -q`
- Python compile: `python -m compileall -q src experiments tests`
- YAML/configuration: loaded `configs/diabetes_compact_v1.yaml` through
  `load_compact_config()` and confirmed `full_main_experiment_authorized` is false.
- Whitespace: `git diff --check`

### Results

- Final focused compact tests: 37 passed.
- Authorization/compact/leakage/preflight set: 51 passed, 3 existing
  synthetic-statistics runtime warnings.
- Final full suite: 255 passed, 3 existing synthetic-statistics runtime warnings.
- Python compile checks passed.
- YAML and compact configuration validation passed.
- Metric aggregation schema and reproducibility tests passed.
- `git diff --check` passed, with only normal CRLF conversion warnings.

## E. Preservation audit

- The CV configuration, methods, seed policy, RF stage counts, alpha,
  optimizer run count, population size, objective formula and candidate budget
  were not changed.
- The dataset bytes and pinned SHA-256
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
  were not changed.
- Existing historical diagnostic and pilot outputs were not rewritten or
  deleted.
- Pre-existing dirty and untracked working-tree files were preserved.
- No real outer-fold production unit was executed.
- No real outer-test observations or labels were accessed for remediation.
- No production experiment output files or manifests were generated.
- No commit or push was created.
- Production authorization remains false.

## F. Remaining risks

- Full real-data production evidence has not been generated.
- The repository's existing synthetic-statistics warnings remain and are not
  failures.
- A separate explicit user decision is still required before production
  authorization can be enabled or any production experiment launched.
