# Phase 7H - Single-Unit Pilot Execution Report

## Unit Identity

- Experiment: `primary`
- Pipeline: `protocol`
- Dataset: `early_diabetes_uci_529`
- Repeat: `0`
- Outer fold: `0`
- Alpha: `0.95`
- Population: `20`
- Candidate budget: `300`
- Optimizer runs: `3`
- Fitness CV: `3`
- Inner CV: `3`
- RF trees: `300/300/300`
- `n_jobs`: `1`
- `exact_fit_cache`: `false`
- Maximum timeout: `720` minutes
- Isolated output: `experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226`

## Outcome

**The pilot did not complete successfully.**

The execution reached result serialization and produced outer-test metrics, but strict validation failed. The unit is not scientifically reusable or promotion-ready.

## Resource Measurements

### Initial

- Timestamp: `2026-12-26T00:34:57.413+06:00`
- Total physical RAM: `7.856 GiB`
- Available physical RAM: `0.358 GiB`
- Used physical RAM: approximately `7.498 GiB`
- Memory usage: `95.45%`
- Project-drive free disk space: `77.690 GiB`

### End

- Timestamp: `2026-12-26T06:19:43.050+06:00`
- Total physical RAM: `7.856 GiB`
- Available physical RAM: `1.587 GiB`
- Used physical RAM: approximately `6.269 GiB`
- Memory usage: `79.80%`
- Project-drive free disk space: `77.265 GiB`

### Pilot RSS

- Worker PID: `9060`
- Initial RSS sample: `158.27734375 MiB` at `2026-12-26T00:37:19.179`
- Peak RSS: `415.59375 MiB`
- RSS sample count: `42,048`
- Final RSS sample: `163.6171875 MiB`

## Runtime

- Start timestamp: `2026-12-26T00:37:18` (local time)
- End timestamp: `2026-12-26T05:01:12` (local time)
- Reported runtime: `15,833.101662 seconds`
- Fold runtime: `15,827.3233449 seconds`
- Elapsed time: approximately `4 hours, 23 minutes, 53 seconds`
- The reported execution was within the `720`-minute maximum.

## Method-Level Results

All eight approved methods were represented in the generated metrics:

| Method | MCC | F1 | Sensitivity | Specificity | Precision | ROC-AUC | Average precision | Selected features |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ALL | 0.8757691440 | 0.9365079365 | 1.0000000000 | 0.8709677419 | 0.8805970149 | 0.9923455440 | 0.9921193280 | 16 |
| MI | 0.7572261758 | 0.8787878788 | 0.9830508475 | 0.7580645161 | 0.7945205479 | 0.9830508475 | 0.9853499300 | 8 |
| BPSO | 0.7850492813 | 0.8923076923 | 0.9830508475 | 0.7903225806 | 0.8169014085 | 0.9416347731 | 0.9024307086 | 8 |
| MI+BPSO | 0.7991737865 | 0.8992248062 | 0.9830508475 | 0.8064516129 | 0.8285714286 | 0.9682886823 | 0.9701838993 | 4 |
| BGWO | 0.7037054764 | 0.8549618321 | 0.9491525424 | 0.7419354839 | 0.7777777778 | 0.9548933844 | 0.9474701155 | 8 |
| MI+BGWO | 0.7991737865 | 0.8992248062 | 0.9830508475 | 0.8064516129 | 0.8285714286 | 0.9682886823 | 0.9701838993 | 4 |
| BGA | 0.8367069086 | 0.9180327869 | 0.9491525424 | 0.8870967742 | 0.8888888889 | 0.9539365774 | 0.9169981856 | 5 |
| MI+BGA | 0.7991737865 | 0.8992248062 | 0.9830508475 | 0.8064516129 | 0.8285714286 | 0.9682886823 | 0.9701838993 | 4 |

## Optimizer Accounting

Selected optimizer: `bgwo`

| Optimizer | Optimizer score |
|---|---:|
| BPSO | 0.6318958878289442 |
| BGWO | 0.6442872054628432 |
| BGA | 0.6333730083709909 |

Durable accounting:

- Candidate requests: `22,500`
- Unique evaluations: `15,253`
- Cache hits: `7,247`
- Actual RF fits: `45,759`
- Cumulative RF-fit time: `15,147.8692232 seconds`
- Cumulative cache lookup time: `0.5003927000 seconds`
- Cumulative fitness aggregation time: `0.5093213000 seconds`
- Optimizer-run elapsed time: `11,495.4668776 seconds`

The run configuration supplied the approved three optimizer runs and 300 candidate-budget requests per requested optimizer run context.

## Strict Validation

Strict isolated-pilot validation: **FAILED**

Reasons:

1. `Dataset fingerprint provenance is missing`
2. `Configuration fingerprint is missing`
3. `Seed provenance is missing`

The isolated pilot report contains its own dataset hash, production configuration hash, executable hash, and seed information. However, the strict validator could not find the required provenance records inside the serialized result payload.

The isolated result was not strictly valid and was not promoted.

## OuterTestVault Evidence

- Authorized: `true`
- Materialized: `true`
- Materialization count: `1`
- Progress evidence records final model fitting and outer-test protected evaluation as completed.
- Runtime instrumentation recorded the outer-test evaluation stage.

The vault evidence confirms one-time materialization and protected evaluation authorization, but it does not override the strict validation failure.

## Split and Seed Evidence

- Dataset SHA-256: `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
- Production configuration SHA-256: `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`
- Executable SHA-256: `737a7e3b71e3578f8432acc7dd88c452e593622c544bc13da4789d69c63da5ae`
- Global seed: `2026`
- Outer seed: `2026`
- Inner CV: `3`
- Fitness CV: `3`
- Seed derivation scheme: `crc32_pipe_join_v1`

The result contains outer train/test indices and nested validation evidence. Strict provenance validation still failed because the result lacked the required top-level dataset, configuration, and seed provenance records recognized by the validator.

## Lifecycle and Lock Status

- Canonical lifecycle directory: no lifecycle record was found for this unit.
- Lock directory: no lock record was found.
- No canonical result existed before execution.
- The isolated pilot report status is `VALIDATION_FAILED`.
- The result payload status is `failed`.
- The isolated result was not written to canonical production locations.

## Output Artifacts

- Pilot directory: [experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226)
- Pilot report: [PILOT_REPORT.json](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/PILOT_REPORT.json)
- Isolated result: [r0_f0.json](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/results_raw/primary/early_diabetes_uci_529/r0_f0.json)
- Progress log: [progress.jsonl](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/progress.jsonl)
- RSS samples: [rss_samples.jsonl](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/rss_samples.jsonl)
- Runtime diagnostics: [runtime_diagnostics.json](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/runtime_diagnostics.json)
- Pilot configuration: [pilot_config.json](C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/pilot_config.json)
- Total isolated-output size: `5.662 MiB`

## Scientific Reusability

The computational pipeline serialized an outer-test result and all eight method records, but strict validation failed. Therefore:

- Scientific execution: complete at the pipeline/stage level
- Strict unit validation: failed
- Unit reusable for production/canonical analysis: no
- Canonical promotion: none
- Additional unit or retry execution: none
