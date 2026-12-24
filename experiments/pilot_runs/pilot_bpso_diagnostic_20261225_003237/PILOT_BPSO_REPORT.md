# PILOT BPSO REPORT

## 1. Verdict

**SUCCESSFUL**

This run completed the reduced Diabetes BPSO pilot, protected outer-test evaluation, result persistence, and checkpoint persistence. It is a reduced pilot, not a final research result or a full BPSO convergence experiment.

## 2. Total execution time

- Runner metadata: **151.4556 seconds**.
- Recorded integrated BPSO protocol/final run runtime: **32.2703 seconds** (persisted optimizer run runtime).
- The 15-minute limit was not exceeded.

## 3. Stage-level execution time

- Inner CV partitioning: 0.008 s.
- Inner-fold preprocessing/fitness CV:
  - fold 1: 26.258 s;
  - fold 2: 27.320 s;
  - fold 3: 28.242 s.
- Inner validation: 0.452 s, 0.469 s, 0.606 s.
- Training-side feature selection: 0.028 s.
- Outer-training selected optimizer rerun: 30.783 s.
- Final model fitting: 2.638 s.
- Protected outer-test evaluation: 2.626 s.
- Result serialization: 0.155 s.
- Fitness RF-fit events observed approximately 0.32-0.38 s each. Candidate unique-event completion records in this run used a zero elapsed placeholder; the post-run implementation has been corrected to record candidate elapsed time, but no additional unit was run.

## 4. Candidate request accounting

Accounting reconstructed across the integrated protocol:

- Actual BPSO optimizer runs: **5** (3 inner-fold runs, 1 outer-training selected rerun, 1 final wrapper run).
- Persisted final `optimizer_runs` records: 1.
- Total candidate requests: **100**.
- Unique candidate evaluations: **100**.
- Cache hits: **0**.
- Failed evaluations: **0**.
- Completed fitness evaluations: **100**.
- Budget exhaustion: yes for all recorded 20-request runs.

The persisted `optimizer_accounting.json` distinguishes this reconstructed protocol scope from the 1 persisted final optimizer record.

## 5. Unique evaluations and cache hits

No cache hits were recorded in the 20-request runs. Unique evaluations equaled requests. The 20-request budget is an initialization batch or may be exhausted by subsequent requests; it should not be interpreted as a complete PSO generation.

## 6. RF fitting time

- Fitness RF fits reconstructed for the 5 protocol runs: **300** (20 unique candidates x 3 fitness folds x 5 runs), using 300 trees.
- One recorded final wrapper run reports 60 fitness RF classifier fits.
- Inner-validation/final RF trees remained 300 where applicable.
- Final model fitting and protected-test stage: 2.638 s and 2.626 s.

## 7. Memory observations

Sampled process RSS ranged from **150.76 MB to 212.54 MB**. Peak final RSS in progress logs was approximately 211.93 MB. These are process RSS samples, not a guaranteed peak-memory measurement.

## 8. Selected features

Age, Gender, Polyuria, Polydipsia, Genital thrush, visual blurring, Itching, and Alopecia (**8 features**).

## 9. Protected outer-test MCC

**0.8573059978222187**.

## 10. Checkpoint and result persistence

- Atomic JSON result persistence: completed.
- Atomic checkpoint persistence: completed.
- Run metadata and units: complete.
- `OuterTestVault` was authorized and materialized once.
- Safe in-process resume was not used.

## 11. Interruption or failure

No interruption or run failure occurred. The execution remained below the 15-minute limit.

## 12. Bottleneck understanding

The real BPSO pilot makes the runtime bottleneck more understandable: inner-fold and outer-training optimizer phases were the dominant recorded work (about 26-28 s per inner optimizer phase and 30.783 s for the outer-training rerun), with fitness RF work across many candidates being substantial. Because candidate and run accounting spans integrated protocol reruns, a 20-request budget is not the whole outer-fold cost. This does not identify a unique pre-existing 25-minute bottleneck and not enough evidence exists to generalize beyond this reduced pilot.
