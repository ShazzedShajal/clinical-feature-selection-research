# PILOT DIAGNOSTIC REPORT

## 1. Executive verdict

**DIAGNOSTIC FIX PARTIALLY VERIFIED**

The controlled Diabetes ALL unit completed through the integrated outer-fold protocol in 33.0 seconds and produced readable final output, disk progress logs, and checkpoints. Progress/checkpoint and interruption infrastructure is implemented, but safe in-process resume is not feasible for the monolithic protocol and the prior 25-minute bottleneck was not reproduced or uniquely identified.

## 2. Root-cause evidence, not speculation

The failed-pilot report establishes that the previous runner had no useful intermediate progress or persisted unit state, but it does not provide stage timings or a reproducible bottleneck. The prior run executed the full pilot matrix (not only ALL), and the runner did not record where time was spent.

The controlled ALL-only unit completed in 33.0165 seconds. Observed protocol stages:

- inner partitioning: 0.011 s;
- inner fold preprocessing/fitness CV: 1.469 s, 1.524 s, 1.332 s;
- inner validation: 4.539 s, 3.575 s, 3.528 s;
- training-side feature selection: 0.011 s;
- final fitting plus protected outer-test processing: 9.439 s (final fitting completion event) / 9.447 s (outer-test completion event);
- protocol result serialization: 0.012 s.

This evidence does not prove what caused the earlier 25-minute run. The earlier cause remains unidentified. The most defensible conclusion is that the prior matrix and lack of stage visibility prevented diagnosis, not that a specific known bottleneck was found. No algorithmic behavior was changed to accelerate it.

## 3. Files changed

- `src/evaluation/nested_cv.py`: ALL-only protocol support and stage-level `[PILOT]` events.
- `experiments/run_pilot_diagnostic.py`: isolated diagnostic runner, metadata, JSONL progress, atomic checkpoints, interruption handling, and one-unit execution.

The previous failed-pilot directory was not modified.

## 4. Progress-logging implementation

The diagnostic runner creates the output directory before execution and writes `progress.jsonl` throughout execution. It records run/dataset/method/outer-fold/stage/status/timestamp and sampled process RSS. Protocol callbacks emit dataset, outer fold, method, stage, inner fold where applicable, elapsed time, and status. Logs are flushed to disk per event.

## 5. Checkpoint and resume implementation

`run_metadata.json`, `dataset_integrity.json`, `preflight.json`, `pilot_checkpoint.json`, `progress.jsonl`, `units.json`, and the completed scientific result are separated. JSON writes use temporary-file replacement. Completed work and the last completed stage are recorded.

Safe resume is not implemented: `run_outer_fold_protocol` is monolithic and performs several stages whose partial in-memory products are not serialized in a restartable form. Restarting and replaying completed checkpoints could silently combine outputs generated under different states/configurations. A safe restart strategy is to rerun the isolated unit from the start only after strict run/config/dataset seed validation; do not splice partial protocol state into the result.

## 6. Stage-level runtime measurements

The controlled run total was 33.0165 s. Inner and final-model timings above are measured. Preprocessing is included in the logged inner fold and final model stages; no separate profiler package was added. The prior uninstrumented run has no comparable stage measurements.

## 7. Memory measurements and limitations

Sampled process RSS ranged from 150.87 MB at the start to 256.60 MB near completion. This is a sampled working set, not a peak-memory guarantee. `psutil` was already installed and was used where available. Tracemalloc was available but these measurements are RSS, not Python allocator traced memory.

## 8. Controlled retest result

One unit completed:

- Dataset: Early Stage Diabetes
- Method: ALL
- Outer splits: 1 split/unit (the first one of a 5-split partition)
- Inner CV: 3
- RF: 300/300/300
- Optimizers: none
- Alpha: 0.95

The completed result contains the ALL metric and protected outer-test access metadata. `units.json` marks the unit complete and `run_metadata.json` status is `COMPLETE`.

## 9. Test results

- Diagnostic runner and modified nested-CV module compile successfully.
- `tests/test_no_leakage.py`: 8 passed, 3 runtime warnings, 124.56 s.

## 10. Production configuration integrity

Production [protocol configuration](../../../../configs/protocol_config.yaml) and [expected-unit manifest](../../../../experiments/expected_unit_manifest.csv) were not modified. Current SHA-256:

- protocol config: `4474B8CE799CE9AD341281BA592C4273A3419FFF931001105BF1C4A635502CE6`
- expected-unit manifest: `63D5F90FBF3BAA1203AEA8CD0B5CD130471ED98CD8FCC958DFC24C5A0B4601C4`

Leakage safeguards remained enabled; `OuterTestVault` authorization/materialization is recorded in the result.

## 11. Remaining blockers

- The previous pilot's actual bottleneck remains unidentified because the failed run lacks stage timings.
- Safe resume is not implemented for the monolithic integrated protocol.
- This test is not evidence that optimizer or all-method runs are fast or ready.
- Cleveland and official provenance work were not included.

## 12. Recommended next action

Repeat only an instrumented, explicitly bounded ALL unit or the smallest relevant optimizer unit if needed to isolate the prior slowdown. Do not infer readiness from this single ALL test or launch primary/sensitivity experiments.
