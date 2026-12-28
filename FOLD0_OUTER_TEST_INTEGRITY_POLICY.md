# Fold 0 Outer-Test Evaluation Integrity Policy

## Decision

Treat the previously executed `primary / early_diabetes_uci_529 / repeat 0 /
outer fold 0 / alpha 0.95` unit as **development/exploratory evidence only**.

The result was pipeline-complete but strict validation failed. It also recorded
one OuterTestVault authorization and materialization. The outer test for that
split is therefore exposed and cannot be counted as untouched confirmatory
evidence.

## Fold-0 handling

The isolated Phase 7H artifact may be retained only for:

- implementation debugging,
- pipeline-stage diagnostics,
- source and provenance audit,
- documentation of prior exposure.

It must not be:

- rerun,
- repaired or promoted to canonical status,
- pooled into confirmatory metrics,
- used for method selection,
- used for hyperparameter or alpha selection,
- used in SHAP confirmation,
- reused as an independent outer-test estimate.

The existing artifact is not canonical production evidence because strict
validation failed and `complete=false`.

## Partition-wide hold

The compromised unit's outer-test partition is repeat 0 / fold 0. The hold
therefore applies to every alpha or sensitivity unit using that same partition:

- `primary / early_diabetes_uci_529 / r0 / f0 / alpha 0.95`
- `sens_alpha / early_diabetes_uci_529 / r0 / f0 / alpha 0.90`
- `sens_alpha / early_diabetes_uci_529 / r0 / f0 / alpha 0.98`

Those units must not be rerun or treated as confirmatory. No fold-0 test
information may be incorporated into later training or result selection.

## Remaining independent evaluations

The existing split generation must remain unchanged:

- 5 folds x 2 repeats
- repeat seeds are `2026 + repeat`
- Diabetes outer splitting remains `StratifiedGroupKFold`
- group-aware split manifests remain unchanged

For Diabetes primary analysis, the valid remaining partitions are:

- repeat 0: folds 1, 2, 3, 4
- repeat 1: folds 0, 1, 2, 3, 4

This provides 9 outer-fold estimates from repeat 0/fold 0 onward, subject to
strict validation of each fresh unit. It is not a 10-fold untouched repeated
CV sample.

For sensitivity analysis, use the remaining primary-repeat 0 and repeat 1
partitions:

- repeat 0: folds 1, 2, 3, 4
- repeat 1: folds 0, 1, 2, 3, 4

at alpha 0.90 and 0.98. Both sensitivity folds 0 under repeat 0 are held,
even though no fold-0 sensitivity result was previously executed.

All remaining units must satisfy the strict validator and must not receive
feature-selection, model-selection, or threshold decisions from the
development/exploratory fold-0 artifact.

## Reporting implications

Reports must state:

- full 5 x 2 completion was not achieved,
- repeat 0/fold 0 was exposed and excluded from confirmatory inference,
- fold-0 data is retained only as nonconfirmatory exploratory evidence,
- the primary confirmatory Diabetes estimate is based on at most 9 fresh
  strict-valid outer folds,
- sensitivity estimates exclude repeat 0/fold 0 at both sensitivity alphas,
- no denominator or pooled repeated-CV sample is silently described as 10
  untouched folds,
- repeated-CV dependence, overlapping repeated test sets, and the reduced
  confirmatory sample are limitations.

Do not use the exposed result to make post hoc changes to:

- candidate budget,
- population,
- optimizer runs,
- RF trees,
- alpha,
- folds,
- split seeds,
- manifest,
- preprocessing,
- metric selection,
- train/test membership.

## Protocol and execution scope

This policy changes neither the scientific configuration nor split manifests.
It changes reporting and the eligible confirmatory unit set after a documented
outer-test exposure.

Unit 2 is `primary / early_diabetes_uci_529 / repeat 0 / fold 2 / alpha 0.95`.
It is in the remaining valid confirmatory set. It may proceed only after explicit
execution authorization and a Colab resource preflight. Starting it does not
authorize or rerun fold 0.

## Unit 2 execution decision

**PERMITTED FOR FRESH EXECUTION**, subject to Colab execution authorization.

Execution prerequisites already verified:

- committed HEAD: `e24a7ecc825559530086a25bb75a0e873e5d53b3`
- protocol SHA-256:
  `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`
- manifest SHA-256:
  `63d5f90fbf3baa1203aea8db0b5cd130471ed98cd8fcc958dfc24c5a0b4601c4`
- Diabetes dataset SHA-256:
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
- Colab RAM: 12.67 GiB total, 11.27 GiB available
- CPU: 2 cores
- `n_jobs=1`

Unit 2 is fresh because no canonical `r0_f2.json` exists and the released lock
was verified reacquirable.

## Exact nonautomatic Colab command

```bash
cd /content/drive/MyDrive/Clinical_Feature_Selection_Research
python experiments/run_experiments.py \
  --exp primary \
  --pipeline protocol \
  --production-pilot \
  --dataset early_diabetes_uci_529 \
  --repeat 0 \
  --fold 2 \
  --n-jobs 1 \
  --max-minutes 300 \
  --unit-timeout-minutes 300 \
  --output "/content/drive/MyDrive/Clinical_Feature_Selection_Research/experiments/pilot_runs/unit2_fresh_r0_f2_20261226_integrity_policy"
```

The output directory must be absent before launch. The command writes an isolated
pilot artifact and must not write or overwrite:

- `experiments/results_raw`
- the canonical Unit 2 result
- the Phase 7H fold-0 artifact
- smoke artifacts
- previous failed artifacts
