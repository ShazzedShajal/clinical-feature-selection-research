# Phase 7F - Final Single-Unit Pilot Authorization Preflight

Preflight timestamp: 2026-12-26 00:06:34 UTC+06:00

## 1. Working-copy reproducibility

- Branch: `main`
- Commit: `2d0fc79469c3d72a826b437543a69dcae27f21b0`

Tracked modified files:

- `CHANGELOG.md`
- `experiments/run_experiments.py`
- `src/evaluation/nested_cv.py`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `tests/test_no_leakage.py`
- `tests/test_optimizers.py`
- `tests/test_production_pilot_isolation.py`

The working copy also contains untracked report files, historical pilot artifacts, reconciliation output, crash-safe execution modules, strict-validation modules, additional tests, and a pilot benchmark script. No reset, stash, cleanup, deletion, or overwrite was performed.

Required implementation and test modules are present:

- `experiments/run_experiments.py`
- `src/validation/strict_unit_validator.py`
- `src/validation/provenance.py`
- `src/execution/crash_safe.py`
- `tests/test_production_pilot_isolation.py`
- `tests/test_phase6a_strict_resume.py`
- `tests/test_phase6c_crash_safe.py`

The exact current working copy can be preserved through its modified files and untracked files, but it is not reproducible by commit `2d0fc79469c3d72a826b437543a69dcae27f21b0` alone. A clean commit was not created and is not required for this read-only preflight.

## 2. Strict isolated-pilot validation

The Phase 7E gate is implemented in `_validate_isolated_pilot_result()` in `experiments/run_experiments.py`. It calls the existing `validate_strict_unit` with:

- Expected experiment `primary`
- Dataset `early_diabetes_uci_529`
- Repeat `0`
- Fold `0`
- Alpha `0.95`
- Manifest `experiments/expected_unit_manifest.csv`
- Repository root for approved dataset fingerprint verification

The gate executes after the isolated result is atomically written and before `PILOT_REPORT.json` is marked `COMPLETE`. If validation fails, the runner:

- Sets report status to `VALIDATION_FAILED`
- Sets `complete=false`
- Rewrites the isolated result with `status=failed`, `complete=false`, and strict validation reasons
- Returns `validation_failed`
- Never reaches `status=COMPLETE`

The existing strict validator verifies or rejects:

- Exact identity and expected-manifest membership
- Dataset ID, source path, size, and SHA-256
- Effective approved configuration fingerprint
- Seed derivation scheme, base/outer seed, seed inputs, and derived seeds
- Outer test, inner, fitness, and outer-fitness split manifests
- Split train/validation identifiers and partition fingerprints
- All eight methods
- All seven required metrics
- Three runs for each of the six optimizer methods
- 300 requests and derived seeds for optimizer-run records
- Approved population, budget, splits, RF trees, cache, and n_jobs configuration
- OuterTestVault authorization, materialization, and materialization count
- Invalid complete/error/status conditions

The strict validator was not weakened or duplicated.

Relevant bounded tests exist and passed:

- Valid isolated strict result
- Missing required fields
- Incorrect unit identity
- Missing methods
- Missing optimizer accounting
- Invalid completion state
- Validation-failure artifact preservation

Fresh bounded result: `20 passed`.

## 3. Scientific configuration

The approved values are unchanged:

- Eight methods: `ALL`, `MI`, `BPSO`, `BGWO`, `BGA`, `MI+BPSO`, `MI+BGWO`, `MI+BGA`
- Population: `20`
- Candidate budget: `300`
- Optimizer runs: `3`
- Fitness CV: `3`
- Inner CV: `3`
- RF trees: fitness `300`, inner validation `300`, final `300`
- Outer CV: `5` folds x `2` repeats
- Primary alpha: `0.95`
- Sensitivity alphas: `0.90` and `0.98`
- `n_jobs=1`
- `exact_fit_cache=false`

Verified protocol and manifest hashes:

- Protocol SHA-256: `4474B8CE799CE9AD341281BA592C4273A3419FFF931001105BF1C4A635502CE6`
- Manifest SHA-256: `63D5F90FBF3BAA1203AEA8DB0B5CD130471ED98CD8FCC958DFC24C5A0B4601C4`
- Dataset SHA-256: `7889D9D0BEB7DD1CCC58DA99F72763F16AFB259B5DBBAA086F8195366FF66137`
- Dataset size: `34682` bytes

Git reports no diff for `configs/protocol_config.yaml` or `experiments/expected_unit_manifest.csv`.

## 4. Fresh resource measurement

Fresh measurements:

- Total physical RAM: `8435576832` bytes, approximately `7.86 GiB`
- Available physical RAM: `1030328320` bytes, approximately `983 MiB` or `0.96 GiB`
- Used visible memory: `7405248512` bytes, approximately `6.90 GiB`
- Memory usage: approximately `87.77%` of visible memory used
- Free disk space on `C:`: `82720202752` bytes, approximately `77.03 GiB`
- CPU: Intel(R) Core(TM) i3-8145U CPU @ 2.10 GHz
- Logical processor count: `4`
- Active experiment/pilot Python processes: none detected
- The only matching Python-related process was the PowerShell inspection process; no `run_experiments.py`, `run_real_data_pilot`, pytest, or pilot worker was active.

The operational target is at least `2 GiB` available RAM immediately before execution. The fresh available-RAM result is approximately `0.96 GiB`, so it is below the target.

The historical partial-pilot peak RSS remains `312.2109375 MiB`, but that run timed out and did not establish full-run memory requirements. It does not provide evidence that the machine has sufficient headroom.

No attempt was made to manufacture free memory or terminate user applications.

## 5. Command safety

The proposed command is:

```text
python .\experiments\run_experiments.py --exp primary --pipeline protocol --production-pilot --dataset early_diabetes_uci_529 --repeat 0 --fold 0 --n-jobs 1 --max-minutes 720 --unit-timeout-minutes 720 --output ".\experiments\pilot_runs\authorized_phase7c_diabetes_r0_f0_20261225"
```

Source review confirms:

- Production-pilot mode rejects synthetic mode and parameter overrides.
- It requires `--exp primary` and `--pipeline protocol`.
- It requires `--n-jobs 1`.
- It accepts only `early_diabetes_uci_529`.
- Repeat `0` is approved.
- Fold `0` is within the approved five-fold outer CV.
- Alpha is forced to `0.95`.
- The proposed output directory is not a production location.
- `validate_pilot_output()` rejects repository root and production result/config/log/manifest locations.
- The pilot result is written under the isolated output root, not `experiments/results_raw`.
- Timeout, interruption, and failure artifacts remain inside the isolated output directory.
- Strict validation gates the isolated report's successful `COMPLETE` state.

The exact canonical result path is absent:

`experiments/results_raw/primary/early_diabetes_uci_529/r0_f0.json`

The exact lifecycle and lock records are also absent. The proposed output directory is absent.

## 6. Remaining risks

- Available RAM is below the 2-GiB operational reserve.
- The dirty working tree means the exact current implementation is not reproducible from commit alone.
- The full-run memory peak and runtime are not established by historical partial-pilot evidence.
- Disk capacity is adequate, but it does not offset memory insufficiency.
- No exact pilot authorization or canonical lock/lifecycle state currently exists.

## 7. Verdict

**BLOCKED**

Authorization is not ready because fresh available physical RAM is approximately `983 MiB`, below the required `2 GiB` operational reserve. Strict validation and command isolation evidence are present, but resource safety is not met.

**NO EXPERIMENT WAS EXECUTED.**
