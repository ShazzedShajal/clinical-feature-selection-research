# Timeout and Runtime Engineering Audit

## Scope

Read-only forensic analysis plus focused regression-test changes. This audit did
not run a production experiment, change the protocol, production configuration,
or any existing pilot artifact.

The primary evidence is `PILOT_TIMEOUT_FORENSIC_REPORT.md`, the isolated
production-pilot artifacts under `experiments/pilot_runs/production_pilot_r0_f0`,
and the timeout, fitness, optimizer, preprocessing, and nested-CV
implementations.

## Executive findings

1. The production unit consumed 29,060.147 seconds (484.34 minutes) in the
   protocol worker and 29,068.201 seconds (484.47 minutes) overall.
2. The configured deadline was 240 minutes. The artifacts show the first inner
   fold remained in "Inner fold preprocessing and fitness CV" with no scientific
   stage completion.
3. The current timeout implementation uses a spawned protocol process and polls
   every 50 ms. The timer origin has been corrected to start after
   `process.start()`, rather than before it.
4. The ~484-minute artifact is not evidence that the current loop adds 244
   minutes to a 240-minute deadline. It is inconsistent with the current
   implementation: the current loop should raise near 240 minutes after startup.
   It most likely reflects execution under an earlier or differently instrumented
   implementation; the repository and artifact do not contain sufficient process
   launch/build identity to prove the exact historical mismatch. This inconsistency
   is now a required release invariant, not a runtime explanation.
5. No single bottleneck is proved because the timeout produced no optimizer,
   candidate, cache, or per-fit accounting. Code establishes that the full
   protocol has tens of thousands of potential 300-tree RF fits, but not the
   identity or runtime of the fit that consumed the 484-minute interval.
6. Peak sampled RSS was 312.2109375 MB, versus the stated 7-8 GB machine
   capacity. Memory exhaustion is not supported by the evidence.

## Task A - Timeout enforcement

### Parent, worker, deadline, polling, and termination

- The CLI validates `--max-minutes` and accepts pilot mode only with
  `--production-pilot`, `--exp primary`, `--pipeline protocol`, `--n-jobs 1`,
  the Diabetes dataset, repeat/fold, and an isolated output
  (`experiments/run_experiments.py:148-192`, `:680-711`).
- `run_production_pilot()` creates the isolated report/result, starts the RSS
  monitor, loads the one exact outer split, and calls
  `_run_protocol_with_timeout()` (`experiments/run_experiments.py:403-565`).
- `_run_protocol_with_timeout()` uses `multiprocessing.get_context("spawn")`.
  It creates a queue and a spawned `_protocol_worker`, which calls
  `run_outer_fold_protocol()` and returns a result or exception to the parent
  (`experiments/run_experiments.py:211-260`).
- The parent polls `process.is_alive()` and calls `queue.get(timeout=0.05)` in
  a loop. The 50 ms queue poll is not the elapsed-time resolution only, but
  elapsed wall time is checked before each queue read.
- The current timer is initialized after `process.start()`. Therefore the
  protocol-worker deadline starts after successful Windows spawn, so spawn
  startup is outside the 240-minute protocol deadline. The previous
  implementation initialized `started` immediately before `process.start()`;
  that timer also included startup by only a small amount, not the 244-minute
  excess.
- At expiry, `_terminate_process_tree()` enumerates descendants with `psutil`,
  terminates the parent and children, waits two seconds, hard-kills survivors,
  and performs a Windows `TerminateProcess` fallback when `psutil` is absent
  (`experiments/run_experiments.py:160-192`).
- The parent then joins for two seconds, calls `process.kill()` if needed,
  joins again, and raises `_PilotTimeout`. Timeout handling writes
  `complete=false`, status `"timeout"`, elapsed seconds, and max minutes
  (`experiments/run_experiments.py:228-233`, `:540-565`).

### Why the observed pilot exceeded 240 minutes

The measured facts are:

- Reported protocol elapsed: 29,060.147 seconds, or 484.34 minutes.
- Reported overall runtime: 29,068.201 seconds, or 484.47 minutes.
- Configured timeout: 240.0 minutes.
- Excess beyond the configured limit: 244.34 worker minutes.

The last progress record states only:

`Inner fold preprocessing and fitness CV`, `Inner fold: 1/3`, `RUNNING`.

This proves the stage and inner fold that were active. It does not prove which
optimizer, candidate, RF fit, or operation consumed the time.

The current code should enforce the deadline near 240 minutes. Consequently,
the 484-minute artifact cannot be explained as "the timeout being applied after
startup plus 244 minutes of startup." It is a release-history anomaly or
evidence of a previously different executable/implementation. The existing
artifact is not sufficient to identify an older code hash or launch command
without those fields. For this reason, it is unsafe to claim that the 484-minute
value was necessarily an enforcement bug or a pure workload effect. The
scientifically important conclusion is that no scientific result completed.

### Windows process-tree termination

With `psutil` installed, the implementation:

1. discovers recursive children;
2. terminates the protocol parent;
3. waits for parent exit;
4. terminates each discovered child;
5. waits for children;
6. hard-kills alive children and the parent.

If `psutil` is unavailable, Windows uses `OpenProcess` +
`TerminateProcess` against the protocol PID only. This is a reliable fallback
for the main worker, but it is weaker than recursive `psutil` child termination
and does not discover descendants if `psutil` fails. `process.kill()` after the
join is the final parent-level safeguard.

Potential Windows caveats are access-denied, privilege, orphaned descendants,
and a process already exited. No current evidence shows an orphan or
termination failure in this pilot; the timeout record itself proves the parent
raised the timeout path but does not prove every descendant was gone.

### Regression tests

Existing tests cover:

- timeout status and `complete=false`;
- invalid timeout values;
- mocked active-process termination;
- isolated output and production snapshot protection.

The process test still used a fake process and only verified that termination
was invoked. A real short-timeout test is now added:

- `_sleeping_protocol_worker` sleeps for 30 seconds;
- `_run_protocol_with_timeout()` is called with 0.002 minutes (120 ms);
- the test requires `_PilotTimeout`;
- worker elapsed must remain between 80 ms and 1.5 seconds;
- total wall time, including spawn and termination, must remain under 5 seconds.

The test passed: 8 focused pilot-isolation tests passed in 5.21 seconds.

Additional tests needed before relying on production pilots:

1. On Windows, start a sleeping protocol worker plus a real child; assert both
   PIDs exit after timeout.
2. Add the executable/config hash and process/PID to the timeout report.
3. Re-run a short timeout smoke test from the same CLI entry point, not only
   the private function.
4. Test termination with `psutil` absent and with an inaccessible or already
   exited process.

## Task B - Computational bottleneck

### Fitness evaluation

`FoldSpecificCVEvaluator` is the protocol fitness implementation
(`src/feature_selection/fitness.py:116-225`).

For each unique candidate request:

1. canonical and packed cache key construction;
2. fold-specific MI eligibility and repair;
3. one slice of each precomputed fitness fold matrix;
4. one new 300-tree RF fitted and predicted for each of three fitness folds;
5. mean MCC and fitness calculation;
6. cache insertion and accounting.

For a full 300-request run, the no-cache upper bound is 300 candidate requests
times 3 fitness folds times one 300-tree RF fit = 900 classifier fits.

The code already has a per-evaluator subset cache. Cache hits increment request
and hit counters and do not train an RF. The timeout artifact contains no cache
accounting, so cache hit rate is unknown.

### Repeated computations and redundant work

Measured or code-established facts:

- `_fitness_fold_inputs()` preprocesses and encodes three fitness folds once per
  inner fold (`src/evaluation/nested_cv.py:323-341`). Candidate scoring only
  slices `FoldMatrices`; it does not re-run preprocessing for every RF fit.
- `_mi_eligibility()` calls `mi_matrix()` and `mutual_info_classif()` separately
  for each fitness fold (`src/evaluation/nested_cv.py:352-370`,
  `src/feature_selection/mi.py:1-38`). This is repeated work, but not a model fit.
- Preprocessing itself is column-wise and the code explicitly avoids preprocessing
  each candidate subset (`src/preprocessing/fold_safe.py:1-32`).
- The protocol runs three optimizer runs for both wrapper/hybrid modes and three
  optimizer types in inner folds and outer training.
- Inner fold 1 alone creates 18 per-mode/method/run evaluators
  (3 optimizers x 2 modes x 3 runs). Up to 16,200 fitness RF fits can occur in
  that inner fold with no cache hits.
- Across three inner folds, the no-cache inner-fitness upper bound is 48,600
  300-tree RF fits.
- Outer-training reruns add up to 3 selected-optimizer runs and 18 all-wrapper/
  hybrid optimizer runs, for another 18,900 potential 300-tree RF fits:
  67,500 inner-plus-outer fitness fits total.
- Inner-validation creates an additional final 300-tree RF per eligible completed
  baseline/optimizer record. Outer finalization creates one 300-tree RF per
  method (8 methods).
- In the fitness implementation, `clf.predict(Xva)` is needed once per fitness
  fold and is not repeated. `full_mask`, effective-mask repair, and cache key
  construction are overhead but small relative to RF fitting.
- No candidate result is serialized until protocol completion. At timeout, only
  stage progress and the timeout record are written.

### Parallelism

- Every fitness RF is constructed with `n_jobs=1`
  (`src/feature_selection/fitness.py:38-40`). This avoids nested thread/process
  contention but also avoids RF-internal parallelism.
- The production pilot sets `n_jobs=1`, and the protocol worker itself is
  process-based. Thus the Windows pilot is serial across protocol units and
  RF fits.
- The machine report identifies 2 CPU cores and 7 GB RAM. Measured peak RSS was
  only about 312 MB, so memory pressure is not supported. Under-utilization
  versus CPU saturation cannot be distinguished without CPU/process timing
  measurements.
- No claim that parallelism alone is the bottleneck is justified. A serial fit
  workload is likely important, but candidate accounting and CPU utilization
  evidence are missing.

### Avoidable serialization

The protocol does not serialize candidate results or preprocessors per candidate.
The main avoidable I/O is:

- progress queue/log writes for every candidate when instrumentation is enabled;
- per-candidate and per-RF `log` calls in `FoldSpecificCVEvaluator`;
- repeated partition manifests only for split accounting, not RF data;
- large final result JSON serialization once.

The pilot's current `instrument_bpso` path is opt-in. If enabled, it writes
candidate and RF progress, including hard-coded BPSO labels inside the fitness
class for every method; this can add queue, JSON-line, and disk overhead. It
does not explain the current timeout because no RF-stage record was emitted.

### Safe caching opportunities

The following are safe only after controlled benchmark/identity tests:

1. **Exact-transform fit cache within a run:** retain the existing cache as-is,
   but reuse an already fitted RF across repeated exact effective masks when
   scientifically equivalent. This must preserve request, unique, cache-hit,
   and 300-fit accounting fields as currently defined.
2. **Cross-run exact-fit cache:** if two runs share the same inner partition,
   fitness fold matrices, effective mask, classifier seed, and tree count,
   predictions are deterministically identical. Sharing an immutable fit could
   reduce repeated fits, but the cache key and scientific accounting must
   distinguish physical cache hits from candidate requests and per-run unique
   evaluations.
3. **Preprocessed fitness-fold reuse:** already implemented. Preserve this
   representation and benchmark candidate slicing rather than refitting
   preprocessing.
4. **MI result reuse:** MI is deterministic for a fixed training partition and
   seed. Reusing by partition fingerprint and seed can remove repeated MI
   computation when multiple configurations genuinely share the same input.
   It must not reuse outer/inner or fitness partitions incorrectly.
5. **Preprocessing state cache:** cache fold-safe matrices by exact partition
   fingerprint and feature-type mapping. It must remain fold-local and never
   include outer-test rows.

Not safe without explicit scientific review:

- sharing cache entries across different partitions or seeds;
- sharing across MI eligibility masks or repair ranks;
- reducing RF trees or candidate requests;
- skipping inner folds or inner-validation fits;
- skipping outer-test guard/materialization.

## Task C - Safe optimization proposal

No protocol reduction is proposed. Preserved invariants are:

- all 8 methods;
- 300 candidate requests per configured optimizer run;
- population 20;
- 3 optimizer runs;
- 3 fitness folds;
- 3 inner folds;
- RF 300/300/300 for fitness, inner validation, and final models;
- 5 x 2 outer CV;
- alpha 0.95;
- OuterTestVault and leakage prevention;
- deterministic seed derivation;
- complete budget, cache, unique-evaluation, and RF-fit accounting.

### Proposed implementation sequence

**Phase 1 - instrument, do not optimize**

1. Emit a monotonic stage timestamp, active worker PID, and executable/config
   hash at worker start and timeout.
2. Record candidate request, unique evaluation, cache hit, classifier-fit,
   elapsed RF-fit, and mean fit time for each run. Do not write every row through
   the final JSON queue in real time.
3. Capture CPU time and process RSS for parent/worker only. Keep the existing
   250 ms RSS design or add it as separate telemetry.
4. Run only bounded diagnostic/synthetic smoke workloads, or a new short
   benchmark subset authorized by the protocol, never a production experiment.

**Phase 2 - low-risk engineering changes**

1. Keep the existing per-fold preprocessing matrices and exact subset slicing.
2. Add immutable fit-cache entries keyed by partition identity, effective mask,
   classifier seed, tree count, and implementation/library version.
3. Preserve visible candidate budget semantics; a physical fit reuse is a cache
   hit by fit identity, while candidate requests continue to count every optimizer
   request.
4. Batch progress writes to stage boundaries and aggregate counters rather than
   emitting one queue message per candidate/RF.
5. Make process termination return a structured termination result and verify
   the process tree is gone before writing timeout.

**Phase 3 - benchmark-controlled variants**

Potential CPU improvement is `n_jobs` tuning for RF, but only after:

- fixed partition/seed benchmark with 300 trees;
- no protocol reduction;
- repeat runs on the same machine;
- comparison of wall time and RSS;
- proof that results are identical for deterministic seeds.

Potential memory improvement is avoiding repeated keep-alive objects and storing
only required matrices. Peak RSS is low, so this is not currently a justified
runtime fix.

Do not begin parallel RF trees or parallel outer folds with one process if it
can oversubscribe 2 cores or change memory/seed behavior. The pilot is serial
and currently has no measurement that RF thread limits are a bottleneck.

### Scientific implications

- MI fit caching is safe only for exact training partitions and seeds.
- RF fit caching is safe for exact effective mask and 300-tree deterministic fit,
  but accounting must continue to distinguish requested candidates, unique
  evaluations, and physical cache hits.
- A new fit cache must not alter convergence, best-so-far state, tie-breaking,
  or optimizer RNG.
- Preprocessing and MI reuse must remain within outer/inner/fitness training
  partitions and must never inspect OuterTestVault materialization.
- Any parallel implementation must preserve deterministic seeds and must not
  permit duplicate workers to generate or consume shared RNG state.

## Tests needed

### Already passing

`python -m pytest -q tests/test_production_pilot_isolation.py`

Result: **8 passed in 5.21 seconds**, including the real short-timeout worker
test.

### Required release gates

1. Short CLI timeout under 1-2 minutes, with real Windows process and child.
2. Process-tree exit verification and structured timeout report.
3. Artifact/config hash written before worker start.
4. Candidate/cache/fit accounting benchmark without changing 300/300/300.
5. Determinism test for every cache/parallelism variant.
6. Leakage tests continue to pass, especially OuterTestVault materialization
   count and outer-test zero-materialization before finalization.
7. Small local timing benchmark for RF fit vs subset slicing vs MI vs result I/O.
8. Full production protocol suite only when the normal authorized execution
   gate is active; this audit does not authorize such execution.
