# Phase 3 Runtime Bottleneck Report

## Scope and restriction compliance

This investigation used the repository at revision `2d0fc79469c3d72a826b437543a69dcae27f21b0`
and did not launch a production pilot, Cleveland run, full experiment, or change
production manifests. Existing pilot artifacts were preserved. Validation was
limited to unit tests and a bounded synthetic BPSO diagnostic.

The research budgets remain unchanged: all eight methods, population 20,
candidate budget 300, three optimizer runs, three fitness folds, three inner
folds, RF 300/300/300, alpha 0.95 primary, alpha 0.90 and 0.98 sensitivity,
outer CV 5 x 2, OuterTestVault protection, and deterministic seed derivation.

## Evidence reviewed

- `PHASE_2_RUNTIME_VALIDATION_REPORT.md`
- `INSTRUMENTED_PRODUCTION_PILOT_REPORT.md`
- `TIMEOUT_AND_RUNTIME_ENGINEERING_AUDIT.md`
- `RUNTIME_INSTRUMENTATION_IMPLEMENTATION_REPORT.md`
- The implementation files that correspond to these reports

The most important pilot facts are:

- Worker timeout elapsed: 14,400.0187 seconds.
- Pilot wall elapsed: 14,405.6388 seconds.
- Inner fold 1 remained in "Inner fold preprocessing and fitness CV" for
  4,009.148 seconds.
- Inner fold 1 inner validation then completed in 6.939 seconds.
- Inner folds 2 and 3 and training-side reruns did not complete.
- The old pilot artifact has no aggregate candidate, cache, RF-fit, RF-time,
  or optimizer-run counters.

The 484-minute worker figure in the older forensic artifact is not used as a
runtime estimate because its implementation identity is not sufficient. The
current instrumented pilot at 240 minutes is the applicable timeout evidence.

## Exact execution path

### Inner-fold preprocessing

For each inner fold:

1. The inner-train partition is reset and copied.
2. Its fitness partition seed is derived.
3. `_fitness_fold_inputs()` fits three fold-safe preprocessors and transforms
   the three fitness train/validation matrices.
4. The fitness split indices are reconstructed for MI eligibility.

This preprocessor state is reused across candidates in that inner fold.
Preprocessing is not rerun for each candidate or RF fit.

### MI calculation and eligibility

For each fitness fold, `_mi_eligibility()` computes MI on only that fitness
training partition and derives the top-half mask and ranking. The same
partition seed is derived per fitness fold. The MI result is supplied to every
hybrid evaluator in that inner fold.

Wrapper-only evaluators use all predictors and descending all-predictor ranks,
so there is no MI repair at that mode.

### BPSO and optimizer initialization

All three optimizer types derive independent seeds. BPSO initializes velocity
and population deterministically. Initial population candidates are requested
through the evaluator before later batches.

Per inner fold, the protocol has:

- Three optimizer types.
- Wrapper and hybrid modes.
- Three runs.
- One independent evaluator per mode/run.

Population and request budget remain 20 and 300.

### Candidate generation and cache lookup

The optimizer generates repaired Boolean candidates. `FoldSpecificCVEvaluator`
constructs a canonical packed cache key and:

1. Counts every request.
2. Counts a hit if the exact key is already cached.
3. Counts a unique evaluation on a miss.
4. Runs effective-mask repair separately for every fitness fold on misses.

No candidate is sent to RF fitting on a cache hit.

### Fitness evaluation

A unique candidate is scored once over three fitness folds:

1. Repair against each fold's MI eligibility.
2. Slice the precomputed fitness matrix.
3. Construct and fit one 300-tree RF.
4. Predict the fitness validation matrix.
5. Calculate MCC and its degenerate case.
6. Repeat for the remaining fitness folds.
7. Aggregate the three MCC values and mean selected size.
8. Cache the fitness and MCC.

The RF fit count invariant is `n_classifier_fits == 3 * n_unique` for a
complete fitness-CV miss set.

### Inner validation

After inner-fold optimizer runs complete, the protocol fits 300-tree validation
models for baseline and best-result methods on the complete inner-train
partition and validates once on the held-out inner-validation partition.
These are additional actual RF fits and are not fitness-cache entries.

### Training-side reruns

The protocol first aggregates inner-validation scores, then:

- Reprocesses and recomputes MI for outer-training fitness folds.
- Reruns the selected optimizer three times.
- Reruns every optimizer wrapper and hybrid mode three times.
- Builds all method masks before touching the outer-test vault.
- Fits final 300-tree models for the eight methods.
- Authorizes and materializes OuterTestVault once.
- Fits outer-test models and predicts once.

## Fine-grained timing

The implementation now separates:

- Inner preprocessing: timeline `preprocessing`.
- MI eligibility: timeline `mi_eligibility`.
- Candidate cache lookup: per-evaluator `cache_lookup_times_s`.
- Actual 300-tree RF fit: per-fit wall time and interval.
- Unique fitness evaluation: per-candidate wall time.
- Fitness aggregation: mean-size and final fitness calculation time.
- Optimizer run elapsed: monotonic wall time around the optimizer call.
- Candidate-generation/algorithm overhead: optimizer elapsed minus unique
  candidate evaluation time and cache lookup time.

The optimizer result now exposes cache lookup and fitness aggregation totals,
and every RF-fit interval remains associated with its actual fit. The timeout
path can preserve these counters in a periodic atomic snapshot.

## Cache correctness

The existing per-evaluator cache key includes:

- The partition/role identity.
- The packed canonical candidate mask.
- Per-fold eligibility masks.
- Per-fold repair ranks.
- Alpha.
- Classifier seed.
- Tree count.
- RF implementation identity and `n_jobs=1`.

Inner cache instances are also given inner-fold and fitness-partition
fingerprints in their partition identity. Outer-training instances remain
separate and include their outer partition and mode/run identity.

Correctness conclusions:

- No cache entry is shared across evaluator instances.
- No cache entry crosses outer fold or inner fold.
- No cache entry crosses MI eligibility or repair ranking.
- Different seeds and tree counts create different keys.
- Candidate mask dimensions and effective repair remain evaluated fold-locally.

This is safe at the current protocol level; it does not justify a future
cross-evaluator fit cache until an exact partition fingerprint and model
configuration test are added.

## Bottleneck diagnosis

### Confirmed bottleneck

The dominant computational bottleneck is the volume of serial 300-tree Random
Forest fitting in inner fitness CV. This is supported by:

- The stage ran 4,009.148 seconds for inner fold 1.
- The implementation constructs a new 300-tree RF for every unique candidate
  on every of three fitness folds.
- A no-hit inner-fold run can require 48,600 300-tree RF fits across the inner
  folds.
- The outer-training reruns add further 300-tree fitness fits.
- One inner-validation or final model is a 300-tree fit, but its count is small
  relative to fitness CV.
- Preprocessing and MI operate on matrices or a single MI call per partition;
  they are not repeated per candidate.
- Cache lookup and fitness aggregation are in-memory and are not expected to
  explain hours of runtime.

The exact share of inner-fold wall time attributable to RF fitting remains
quantitative rather than proven from the old timeout artifact because that
artifact lacked per-fit counters.

### Repeated work

1. Three optimizer types are each run in wrapper and hybrid modes.
2. Three runs repeat each optimizer configuration.
3. Fitness matrices are reused, but each unique candidate still performs three
   separate RF fits.
4. The outer-training phase repeats optimizer runs after inner validation.
5. Inner-validation refits the best candidate set once per optimizer/run.
6. Finalization refits every method once.
7. MI is recalculated for fitness folds and outer-training partitions but never
   incorrectly across OuterTestVault rows.

### Synthetic evidence

A bounded synthetic 300-request BPSO run produced:

- 300 candidate requests.
- 260 unique evaluations.
- 40 cache hits.
- 780 actual RF fits.
- 9.748 seconds in RF fitting for 10-tree RFs.
- 11.307 seconds candidate evaluation.
- 0.006 seconds cache lookup.
- 0.007 seconds fitness aggregation.

This demonstrates the instrumentation and shows RF fitting dominates in that
synthetic workload, while preprocessing and cache aggregation are negligible.
Tree count and Diabetes dimensions were not treated as a direct production
time estimate.

## Safe optimization candidates

### Safe after correctness benchmarks

1. Reuse exact fitted 300-tree models across identical effective masks and
   partitions if the key includes partition, effective mask, seed, tree count,
   and all RF configuration. This would reduce physical fits but not candidate
   accounting.
2. Batch candidate and stage snapshot writes only; no scientific computation
   should be removed.
3. Benchmark `n_jobs=1` versus controlled RF internal parallelism on fixed
   partition/seed, 300 trees, and 2 cores. Reuse existing deterministic seed
   policy and verify identical predictions.
4. Reuse immutable fit matrices and MI eligibility tables within an existing
   inner/outer partition. Preprocessing-fold reuse is already present.

### Expected impact

- Exact effective-mask fit reuse can reduce fit count in repeated chromosomes.
- Internal RF parallelism may reduce elapsed wall time on two cores, but nested
  process/solver parallelism is unsafe to test without oversubscription tests.
- Batched progress and diagnostics reduce I/O overhead but are unlikely to
  change hours-scale runtime materially.
- MI reuse is low-risk within exact partitions but has low likely impact
  compared with RF volume.

### Scientific risks

- Any cross-partition cache reuse may leak or introduce invalid OuterTestVault
  or inner/outer partition dependence.
- Cross-seed reuse may alter all stochastic fits.
- Cross-mode reuse must not change effective MI repair or tie-breaking.
- Changed RF thread scheduling must be verified deterministic and identical.
- Progressive snapshots must not alter optimizer RNG or the request budget.

### Not safe or not justified

- Reducing candidate budgets or population.
- Reducing optimizer runs.
- Reducing fitness or inner folds.
- Reducing RF trees.
- Skipping inner validation or outer reruns.
- Skipping baseline or hybrid methods.
- Changing alpha sensitivity values.
- Sharing cache entries across seeds or partitions.

## Remaining uncertainties

1. The old pilot lacks actual RF-fit and cache counters, so its exact RF share
   is not measurable.
2. CPU utilization during the timeout was not recorded.
3. Candidate-generation versus RF-fit wall time is not available for the old
   pilot.
4. The 484-minute older artifact cannot be matched to a verified executable and
   implementation identity.
5. The first inner-fold timeout combined preprocessing and fitness stage in the
   pilot report; the implementation now separates timeline fields.

## Conclusion

**Confirmed bottleneck:** serial 300-tree RF fitting across the large fitness
CV candidate workload is the dominant computational source.

**Evidence:** the 4,009-second inner-fold fitness stage, three-fold RF CV on
every unique candidate, 48,600 potential inner-fitness RF fits without cache
hits, additional outer reruns, and negligible synthetic cache/aggregation time.

**Safe optimization candidates:** exact fit reuse within an explicitly
fingerprinted partition/seed/model context, guarded RF parallelism benchmarks,
and batched diagnostics.

**Remaining uncertainties:** old-pilot RF/candidate proportions and CPU
saturation.

**Another production pilot justified?** No not now. First run bounded synthetic
benchmark and a unit-tested exact-fit cache/parallelism variant only. A new
production pilot is justified only after scientific determinism and cache-key
tests pass and a short authorized smoke workload demonstrates a real gain
without changing protocol budgets.
