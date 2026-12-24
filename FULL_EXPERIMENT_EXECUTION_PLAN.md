# Final Full-Experiment Execution Plan and Runtime Feasibility Assessment

## Executive verdict

**NOT FEASIBLE within four days on the stated hardware.**

The approved protocol requires 40 outer-fold units. The only directly comparable optimizer evidence is a reduced 20-candidate-request BPSO pilot: it completed 300 fitness RF fits and 5 optimizer/protocol runs in 151.4556 seconds. Scaling that measured run to the approved 300-request budget, 3 optimizer runs, and all three optimizers/hybrid modes indicates several days even for a single unit. A conservative RF-fit-only lower estimate is already more than four days for all 40 units.

This plan does not reduce or alter the approved protocol.

## 1. Pilot evidence

### Measured evidence

| Evidence | Measured result |
|---|---:|
| Diabetes ALL one-fold diagnostic | 33.0165 s |
| Diabetes BPSO reduced pilot | 151.4556 s wall time |
| BPSO recorded integrated protocol/final runtime | 32.2703 s |
| BPSO inner-fold optimizer phases | 26.258 s, 27.320 s, 28.242 s |
| BPSO outer-training selected rerun | 30.783 s |
| BPSO final model fitting | 2.638 s |
| BPSO protected outer-test evaluation | 2.626 s |
| BPSO fitness RF fit events | approximately 0.32-0.38 s each |
| BPSO reduced-pilot RF fits | 300 |
| BPSO reduced-pilot candidate requests | 100 |
| BPSO reduced-pilot cache hits | 0 |
| Failed evaluations | 0 |
| Prior real-data 16-method pilot | exceeded 25-minute bounded wait; no unit completed |

The ALL diagnostic used one outer fold, 3 inner folds, 3 fitness folds, and 300 trees but no optimizer. It is useful only as a baseline.

The BPSO pilot used a 20-request budget and was not the production protocol. Its 100 requests covered 3 inner-fold runs, 1 outer-training rerun, and 1 persisted wrapper run. The pilot contained no cache hits. It is the measured evidence for the extrapolation, not proof of full-experiment convergence.

The prior uninstrumented pilot was interrupted after more than 25 minutes and produced no runtime or checkpoint per unit. It provides evidence of bounded-wait risk but no reliable extrapolation.

### Extrapolated runtime

The fixed protocol gives 40 units:

- Primary: 2 datasets x 2 repeats x 5 folds = 20 units.
- Sensitivity: 2 datasets x 1 repeat x 5 folds x 2 alphas = 20 units.

For each outer-fold unit, the protocol executes the requested workload below.

| Optimizer activity | Runs per unit |
|---|---:|
| 3 inner folds x 3 optimizers x 2 modes x 3 runs | 54 |
| 3 optimizers x 2 modes x 3 outer-training runs | 18 |
| Selected-optimizer outer-training rerun x 3 runs | 3 |
| **Total optimizer-run work** | **75** |

One optimizer run allows 300 candidate requests. With no cache hits, each unique candidate requires 3 fitness RF fits (3 fitness folds), so one run can require:

- 300 unique candidate evaluations
- 300 RF fits per candidate evaluation layer x 3 fitness folds = 900 fitness RF fits
- Inner/outer final 300-tree RF fits are additional

Worst-case/no-cache maximum for all optimizer runs:

- 75 runs x 900 fitness RF fits = **67,500 optimizer fitness RF fits per unit**
- 67,500 x 40 = **2,700,000 optimizer fitness RF fits for the full experiment**

Using only the measured 0.32-0.38 seconds for individual fitness RF fitting:

- 67,500 x 0.32 s = 21,600 s = **6.00 hours per unit**
- 67,500 x 0.38 s = 25,650 s = **7.13 hours per unit**
- Full 40-unit RF-fit-only estimate = **240-285 hours / 10.0-11.9 days**

Using the full BPSO reduced-pilot wall time as a linear rough model is less conservative: 300 RF fits in 151.4556 s implies 67,500 fits per unit would scale to about 34.0 hours per unit, or about 56.7 days for 40 units. This wall-time scaling includes pilot overhead and is not a measured full-unit rate.

Both extrapolations are more than the 96-hour deadline. They should be treated as broad scaling estimates, not claims of exact runtime.

## 2. Computational workload

- 40 unit result files, not 40 independent small jobs.
- 20 primary units use both repeats and 5 folds.
- 20 sensitivity units use repeat 0 and 5 folds at two alpha values.
- 75 optimizer runs per unit before inner-validation/final RF evaluation in the worst-case run structure.
- Up to 300 candidate requests per optimizer run.
- Up to 300 x 3 = 900 300-tree fitness RF fits per optimizer run.
- 300-tree inner-validation and final random forests are additional.
- MI/BPSO and MI/BGWO/MI/BGA hybrids and wrapper models both execute.
- Cleveland is likely a bottleneck candidate because the data is 13-feature raw Cleveland, but no Cleveland optimizer pilot runtime exists. It must not be assumed faster or slower than Diabetes.

The exact runtime depends on cache hits and evaluator behavior. The pilot had zero cache hits for 100 requests. No evidence establishes that cache behavior under the 300-request budget is materially better.

## 3. CPU, memory, and overhead

- Direct hardware information in the repository does not include a measured benchmark on the specified i3-8th/8 GB machine.
- Measured pilot process RSS samples remained approximately 151-212 MB, with 256 MB in an earlier ALL diagnostic. These are working-set samples, not guaranteed peaks.
- 8 GB RAM is likely sufficient for one protocol unit; the greater risk is CPU throughput and Windows/joblib multiprocessing overhead.
- The runner defaults to `--n-jobs 2`, starting two parallel loky units. On a 2-core-class i3, this can reduce wall throughput through contention and increase memory pressure.
- RF classifiers already use `n_jobs=1`; additional unit-level parallelism should be conservative.
- Checkpoint writes are JSON and atomic, but the protocol is monolithic. Completed outer-fold units can be resumed/skipped, but partial state inside a unit is not restartable.
- Windows process startup, loky worker creation, antivirus/indexing, thermal throttling, page faults, and checkpoint/serialization cost are not included in fit-time scaling.
- Repeated state or worker preparation may add substantial overhead to each unit, especially if restarting many times.

## 4. Safe runtime optimization

The following are safe only because they do not change the scientific protocol:

- Run one unit at a time with `--n-jobs 1` to avoid memory contention and loky startup instability.
- Keep RF fit internals at `n_jobs=1` rather than nesting parallelism.
- Prefer a normal 110-minute runner batch but allow repeated invocations to resume by existing complete JSON files.
- Disable unnecessary antivirus scanning for the repository/output directories if organizational policy permits.
- Place outputs on a local SSD, not a network or USB volume.
- Keep Windows plugged in and in a High Performance/maximum-performance power plan.
- Close browsers, IDE analyzers, and background scientific jobs before launch.
- Preserve progress logging and atomic JSON writes; do not replace them with shared mutable state.
- Batch restarts by dataset/fold and verify the manifest/result file before continuing.
- Do not alter candidate budget, population, optimizer runs, splits, RF trees, alpha, or methods.
- Do not raise unit parallelism above 2 without a measured low-memory pilot on this exact machine.

## 5. Sequential execution schedule

1. Complete a clean preflight and exact configuration validation.
2. Run one complete Diabetes primary unit at the production 300-request budget and instrument wall time.
3. Run one complete Cleveland primary unit and one sensitivity unit only after the primary probe is successful.
4. Compare measured runtime and RF-fit accounting across those units.
5. Update this plan with measured rather than extrapolated estimates.
6. Execute primary Diabetes units in repeat/fold order:
   `r0/f0` through `r1/f4`.
7. Execute primary Cleveland units similarly.
8. Execute sensitivity Diabetes units:
   alpha 0.90 and 0.98, repeat 0, folds 0-4.
9. Execute sensitivity Cleveland units:
   alpha 0.90 and 0.98, repeat 0, folds 0-4.
10. For a 110-minute runner batch, rerun the remaining units; the runner skips valid complete result JSON files.
11. Reconcile the completed JSON files and experiment manifest only after all 40 units exist.

The four-day run may be split into days, but the schedule is realistic only if measured full-unit runtime is under 2.4 hours and 40 units complete within 96 hours. There is no pilot evidence supporting that threshold.

## 6. Checkpoint and recovery

- A unit is complete only if `complete: true` is present in the atomic result JSON.
- The runner appends successful/failed unit records to `experiments/experiment_manifest.csv`.
- On restart, existing valid result files are skipped.
- Failed units leave a traceback and atomic failure JSON in the result directory.
- Do not claim a failed unit as recovered; rerun it only after correcting the logged failure.
- Reusing a result from the wrong config, dataset, repeat, fold, alpha, or config hash is prohibited.
- Because partial in-memory protocol state is not serialized, do not splice checkpoint state into a rerun.
- Rerun the entire outer-fold unit after interruption.
- Preserve preflight, run metadata, logs, and the original manifest until a post-run integrity check passes.
- Run data/config/hash and `complete`-field checks before any analysis.

## 7. Remaining blockers

- Cleveland official independent provenance remains unresolved.
- No full-production-budget pilot exists.
- No Cleveland optimizer runtime measurement exists.
- The prior 25-minute pilot had no per-unit result and no reliable bottleneck evidence.
- Safe in-process resume inside `run_outer_fold_protocol` is not implemented.
- The exact cache-hit count and runtime for 300 requests per optimizer run are unknown.
- The exact full-unit cost on the stated i3/8 GB hardware is not measured.
- The production manifest `experiments/experiment_manifest.csv` was not present in the inspected workspace.

## 8. Exact launch conditions

The full experiment may be launched only when all of the following are satisfied:

1. `python experiments/run_experiments.py --validate-config --exp primary` passes under the unmodified approved protocol.
2. The Diabetes and Cleveland dataset hashes and official-provenance requirements are verified.
3. Diabetes repeated nested preflight and Cleveland nested preflight both pass.
4. A complete full-budget, 300-request, 300-tree outer-fold pilot is measured on the exact target hardware.
5. The pilot successfully restores or skips correctly and writes complete `complete: true` JSON.
6. Estimated wall time from at least one Diabetes and one Cleveland measured unit supports 40-unit completion within 96 hours.
7. Memory remains stable over the pilot with no paging spike or worker crash.
8. No production config or expected-unit manifest changes are pending.
9. The 40 expected units are enumerated exactly as 20 primary and 20 sensitivity units.
10. An uninterrupted power source, adequate disk space, and a recovery time for failures are available.

## Final go/no-go recommendation

**NO-GO.**

The evidence supports `NOT FEASIBLE`, not `FEASIBLE WITH RISKS`, for a four-day deadline. Before revisiting the launch decision, run only the smallest bounded full-budget production unit on the exact hardware and update the runtime estimates from measured data.
