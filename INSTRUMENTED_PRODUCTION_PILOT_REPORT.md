# Instrumented Production Pilot Report

**PILOT TIMEOUT**

**READY / NOT READY for full production execution: NOT READY**

## Pilot identity

- Dataset: `early_diabetes_uci_529`
- Experiment: `primary`
- Pipeline: `protocol`
- Repeat: `0`
- Outer fold: `0`
- Method under test: BPSO pilot configuration
- Population: `20`
- Candidate request budget: `300`
- Optimizer runs: `3`
- Fitness CV: `3` folds
- Random Forest: `300` trees
- `n_jobs`: `1`
- Maximum runtime: `240` minutes
- Output: `experiments/pilot_runs/phase2_instrumented_production_pilot_20261225`

The pilot config confirms:

- alpha: `0.95`
- fitness RF trees: `300`
- inner-validation RF trees: `300`
- final RF trees: `300`
- population: `20`
- candidate budget: `300`
- optimizer runs: `3`
- fitness folds: `3`

## Hashes and process identity

- Worker PID: `24180`
- Executable:
  `C:\Users\Shajal\AppData\Local\Programs\Python\Python312\python.exe`
- Executable hash:
  `737a7e3b71e3578f8432acc7dd88c452e593622c544bc13da4789d69c63da5ae`
- Production config hash:
  `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`
- Dataset hash:
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
- Pilot/config hash:
  `d16ba5fad38dc3a3e7b21a1efa843f22248fb50ed66bd4b46d50e799563b984a`

## Runtime and memory

- Pilot wall runtime: `14405.638764199997` seconds
- Worker timeout elapsed: `14400.018712699995` seconds
- Maximum runtime: `240` minutes
- Peak RSS: `326.12109375` MB

The timeout was enforced by process termination at the configured worker
deadline. The timeout report and unit result both have `complete=false`.

## Candidate and cache instrumentation

The protocol did not return a complete result JSON, so the pilot's aggregate
candidate counters were not materialized. They are therefore reported as
**not available**, not zero:

- Candidate requests: not available
- Unique candidate evaluations: not available
- Cache hits: not available
- Actual RF fits: not available
- RF fitting time: not available
- Optimizer runtime: not available
- Stage-level runtime after timeout: only completed progress stages are listed
  below

No missing measurement was silently fabricated or converted to zero.

## Stage status

Completed:

- Protocol outer-fold execution started
- Inner CV partitioning completed
- Inner fold 1 preprocessing and fitness CV completed in `4009.148` seconds
- Inner fold 1 inner validation completed in `6.939` seconds

Incomplete/running at timeout:

- Inner fold 2 preprocessing and fitness CV was running
- Inner fold 3 preprocessing and fitness CV was not completed
- Inner validation stages after inner fold 2 were incomplete
- Training-side selected-model reruns were incomplete
- Final model fitting was incomplete
- Protected outer-test evaluation was **not completed**
- Result serialization was not completed

## Protected outer-test evaluation

**NOT COMPLETED.** The timeout occurred while inner-fold fitness work was still
running. OuterTestVault-protected outer-test evaluation was therefore not
authorized or materialized.

## Isolation and scientific reuse

- The production pilot was isolated in a new, empty output directory.
- The unit result and pilot report remain `complete=false`.
- The pilot produced failure/timeout artifacts and RSS/progress artifacts.
- Pilot isolation did not modify the experiment manifest, expected-unit
  manifest, protocol configuration, or production result directory.
- No remaining Python process was observed after timeout.

The pilot is **not scientifically complete** and is **not reusable as a
completed BPSO production pilot**. It is reusable only as timeout evidence.

## Final verdict

- **VALIDATION PASSED**
- **PILOT TIMEOUT**
- **NOT READY** for full production execution

Exactly one instrumented production pilot was started. No Cleveland pilot,
full production experiment, or additional production unit was launched.
