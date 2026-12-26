# Phase 4 Optimization Feasibility Report

## Scope and revision

- Git revision: `2d0fc79469c3d72a826b437543a69dcae27f21b0`
- Branch: `main`
- Initial working tree: modified implementation/test/report files and existing isolated pilot artifacts were already present. No pre-existing change was reverted or overwritten.
- Phase 4 did not run a production pilot, Cleveland experiment, Diabetes production experiment, full experiment, or outer 5x2 production CV.

## Documentation and implementation verified

Reviewed the Phase 2 and Phase 3 runtime reports, timeout audit, instrumented pilot report, the RF fitness implementation, nested-CV orchestration, existing tests, split fingerprints, and the production-pilot isolation code.

The confirmed protocol baseline remains:

- All eight methods: ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA.
- Population 20; candidate request budget 300; optimizer runs 3.
- Fitness CV 3 folds; inner CV 3 folds.
- RF trees 300/300/300.
- Alpha 0.95, sensitivity 0.90 and 0.98.
- Outer CV 5 folds x 2 repeats.
- Existing deterministic seed derivation and fold-local preprocessing/MI eligibility.
- OuterTestVault remains protected.

No protocol invariant or manifest was changed.

## Optimization A - Exact fitted-model reuse

### Scientific and technical feasibility

Reuse of a fitted Random Forest is scientifically feasible only at the fold-local effective-mask level and only for an exact partition, effective feature matrix, labels, seed, tree count, implementation, and RF configuration context.

The implementation adds an isolated `exact_fit_cache` option, defaulting to `False`. It is not enabled in the protocol.

### Exact cache-key design

The candidate cache remains unchanged and continues to count every logical candidate request.

The separate physical-fit cache key contains:

- RF implementation identity: `RandomForestClassifier`
- scikit-learn version
- evaluator partition identity
- explicit partition fingerprint where supplied
- fitness fold index
- cryptographic fingerprints of the exact transformed training matrix
- cryptographic fingerprints of the exact transformed validation matrix
- cryptographic fingerprints of exact training and validation labels
- packed/effective feature mask fingerprint
- classifier random seed
- tree count
- `n_jobs`
- sorted complete RF `get_params(deep=True)` representation

The matrix/label fingerprints include dtype and shape as well as bytes. The fit cache does not reuse across partition, fold, effective mask, seed, tree count, or RF configuration changes.

### Counters

Logical candidates remain:

- one candidate request per optimizer call
- one unique candidate evaluation on a candidate-cache miss
- one candidate-cache hit on a candidate-cache hit

Physical RF fits are counted separately by `n_classifier_fits`. `n_fitted_model_reuses` records reuse hits. The fit cache does not change the request budget or candidate cache accounting.

### Prediction equivalence

The regression test compares a cache-disabled and cache-enabled evaluator for two different canonical masks that repair to the same effective fold masks. The fitness result and exact prediction-equivalence path were tested; no prediction path differs because the reused object is the exact fitted estimator and `predict(Xva)` is called normally.

### Scientific risks

- Cache key omission of an RF parameter or partition/fold fingerprint could alter predictions.
- Cross-run reuse would require an exact partition and matrix identity; the implementation uses matrix fingerprints and partition identity so it remains conservative.
- Candidate cache and physical model cache semantics must remain distinguishable.
- Outer-test data is never used in constructing fitness model cache keys or in cache-enabled fitness evaluation.

## Optimization B - Controlled RF parallelism

The bounded synthetic benchmark used:

- 600 samples
- 40 source features
- fixed feature mask selecting 20 features
- fixed partition and split seed `424242`
- fixed RF seed `424242`
- 300 trees
- `n_jobs=1` and `n_jobs=2`
- no nested parallelism
- scikit-learn 1.5.2

Artifact:

`experiments/pilot_runs/phase4_rf_parallelism_20261225_161333/benchmark.json`

### Baseline versus optimized

| Setting | Wall time | Process CPU user | Process CPU system | RSS change |
|---|---:|---:|---:|---:|
| n_jobs=1 | 2.070671 s | 1.250 s | 0.015625 s | +3.691406 MB |
| n_jobs=2 | 1.997085 s | 1.1875 s | 0.125 s | +0.726562 MB |

Observed wall-time change: `n_jobs=2` was approximately 3.56% faster in this single run.

Prediction arrays matched exactly. MCC matched exactly at `0.5103545438827408`.

RF fit count was 1 in each benchmark setting.

The benchmark environment reported four logical CPUs and 600x20 bounded data. Memory observations were process-RSS deltas; the benchmark did not measure system-wide CPU or total machine memory continuously.

### Inconclusive or failed tests

No benchmark test failed. The parallelism result is not enough to establish a robust production performance gain because it is one synthetic run and only 3.56% faster. No repeated-run variance, production dimensions, or production partition is claimed.

## Verdict

### Exact fitted-model reuse

**Safe for experimental use, not enabled.** The key and counter design passed focused tests and exact fitness-equivalence tests. Enablement should remain opt-in until a longer synthetic equivalence campaign and production-gate review are completed.

### RF `n_jobs=2`

**Promising but not safe to enable from this evidence alone.** The synthetic benchmark produced exact prediction and MCC equality, but the gain was small and there was no repeated production-scale evidence. Preserve `n_jobs=1`.

## Recommendation for next phase

Keep the protocol and production defaults unchanged. A future phase may enable exact-fit caching only behind an explicit experimental flag after a wider repeated synthetic campaign confirms that each physical-fit reuse key is exact and that counter fields remain correct.

No production pilot or full experiment is recommended based on this evidence alone.
