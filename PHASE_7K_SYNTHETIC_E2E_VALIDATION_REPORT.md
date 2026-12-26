# Phase 7K - Synthetic End-to-End Isolated Pilot Validation

## 1. Executive summary

The corrected isolated production-pilot lifecycle was validated with a synthetic fixture and the existing timeout, interruption, strict-validator, and crash-safety suites.

Verified outcomes:

- The synthetic isolated runner reached result assembly.
- `add_isolated_pilot_provenance()` added all three authoritative fields.
- The synthetic result was atomically serialized.
- The unmocked strict isolated-pilot validator accepted the synthetic result.
- Successful completion was marked only after strict validation passed.
- Missing runtime seed evidence failed closed.
- Independent missing-provenance fields remained invalid.
- Controlled atomic-write failure did not replace an existing artifact.
- Timeout and interruption regression coverage passed.
- Synthetic outputs remained under pytest temporary directories.

Final verdict:

`SYNTHETIC_E2E_PASS`

This verdict proves synthetic software lifecycle behavior only. It does not authorize real-data execution or production promotion.

## 2. Preflight and safety checks

Before test execution:

- Phase 7J report and implementation were inspected.
- `add_isolated_pilot_provenance()` remained present in `experiments/run_experiments.py`.
- The current working tree contained unrelated existing changes, which were preserved.
- All six recorded Phase 7H artifact hashes matched the Phase 7I values.
- Synthetic pytest outputs were confined to temporary directories.
- No test targeted canonical `experiments/results_raw/primary/`.
- No test modified the expected-unit manifest or production configuration.

## 3. Synthetic fixture design

The fixture was added to `tests/test_production_pilot_isolation.py`.

It used:

- The actual `run_production_pilot()` orchestration.
- A mocked `_run_protocol_with_timeout()` result assembly boundary.
- Mocked dataset/preflight/split inputs that did not execute the real pipeline.
- Synthetic payload metrics, predictions, selections, optimizer records, split manifests, and OuterTestVault evidence.
- The real `dataset_provenance`, `configuration_fingerprint`, `build_seed_provenance`, atomic JSON write, and strict unit validator implementations.

The synthetic outer-vault record explicitly contains:

```text
"fixture": "synthetic_phase7k"
```

It is not represented as clinical evidence.

## 4. End-to-end successful execution evidence

The synthetic lifecycle test verified:

- The runner returned `status="ok"`.
- The result was written below the dedicated temporary pytest output directory.
- The result remained `complete=true` after strict validation.
- The report was marked `COMPLETE`.
- No successful result was written to a canonical production location.

The result contained eight synthetic metric records and eight synthetic
prediction and selection records.

## 5. Provenance serialization evidence

The successful synthetic result contained:

- `dataset_provenance`
- `config_fingerprint`
- `seed_provenance`

Verified values were:

- Dataset identifier: `early_diabetes_uci_529`
- Canonical configuration fingerprint: `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`
- Seed scheme: `crc32_pipe_join_v1`
- Base/outer seed: 2026

The three fields were added before atomic serialization and strict validation.

## 6. Strict validation evidence

The synthetic result was checked through:

```text
_validate_isolated_pilot_result(...)
validate_strict_unit(...)
```

The real strict validator returned `valid=true`.

The independent missing-field tests removed each of:

- `dataset_provenance`
- `config_fingerprint`
- `seed_provenance`

Each removal was rejected by strict validation.

## 7. Failure and timeout behavior

### Missing runtime seed evidence

A synthetic result missing `runtime_instrumentation.seed_information.inner_seed`
and `mi_seed` was passed to the isolated runner.

Observed behavior:

- Provenance assembly raised a fail-closed `ValueError`.
- The runner result was marked failed/incomplete.
- Pilot report state remained incomplete.
- Pilot config, progress, and RSS files remained available.

### Atomic write failure

A controlled atomic commit test verified:

- Existing destination content was preserved.
- A controlled `OSError` prevented replacement.
- The temporary result artifact was cleaned.
- No controlled destination was committed.

### Timeout

The existing synthetic timeout tests in `tests/test_production_pilot_isolation.py`
and `tests/test_phase6c_crash_safe.py` passed.

They verify:

- `_PilotTimeout` status.
- Worker termination request.
- Short bounded worker completion.
- No false successful completion.

### Strict validation failure

The existing pilot-isolation validation-failure test confirmed:

- `status="VALIDATION_FAILED"` on the report.
- `complete=false`.
- Result `status="failed"`.
- Diagnostic artifacts remain present.

## 8. Interruption and recovery behavior

Existing interruption tests passed:

- Keyboard interruption remains incomplete.
- Interrupted unit and report status are not complete.
- Recovery/reconciliation suites continue to classify incomplete work safely.
- Lock and lifecycle regressions passed in the crash-safety suite.

No unrelated process was terminated.

## 9. Canonical path isolation evidence

The synthetic tests confirmed:

- Output remained under `tmp_path`.
- The runner's existing forbidden-production-location check remained active.
- No canonical result snapshot changed.
- No expected-unit manifest change occurred.
- No production configuration change occurred.
- No Phase 7H file changed.

## 10. Scientific payload integrity checks

Synthetic payload preservation was checked for:

- All eight method identities:
  `ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA`
- Metric records
- Prediction records
- Selection records
- Optimizer accounting
- Split manifests
- Synthetic OuterTestVault evidence

Provenance assembly changed no scientific key in the dedicated preservation test.

## 11. Resource measurements

Synthetic lifecycle RSS was fixed by the test to a bounded simulated 128 MiB,
and resource monitoring remained active.

A process-memory snapshot measured approximately:

- Current process RSS: 18,259,968 bytes
- Approximate machine memory usage: 94.9%

The system value is an environment observation, not a pilot resource benchmark.
No model search or real-data training was executed.

## 12. Test results

### Focused lifecycle, strict, timeout, and recovery suite

Command:

```text
python -m pytest tests/test_production_pilot_isolation.py tests/test_phase6a_strict_resume.py tests/test_phase6c_crash_safe.py -q
```

Result:

- 122 passed
- 0 failed

### Full test suite

Command:

```text
python -m pytest -q
```

Result:

- 189 passed
- 0 failed
- 3 NumPy runtime warnings

Warnings came from `test_no_leakage.py::test_protocol_serialization_to_analysis`:

- Degrees of freedom <= 0
- Invalid scalar divide
- Invalid variance/standard-deviation calculation

### Compile check

Command:

```text
python -m compileall -q experiments src tests
```

Result: no compile errors.

### Diff check

Command:

```text
git --no-pager diff --check
```

Result: no whitespace errors.

## 13. Phase 7H artifact hash verification

All Phase 7H hashes remained unchanged:

| Artifact | SHA-256 |
|---|---|
| `PILOT_REPORT.json` | `71641af6d7f62bc91b7e3aa7b0eb3951cf4100c12d1713492586b12615f2f49e` |
| `pilot_config.json` | `f915337065e2ae0a703146994373cd8b808f333f3bdebd5cf02983913025b4f5` |
| `runtime_diagnostics.json` | `40a69690ec1120efe5fe2626891da9914dd546df87462723bb84effe9c42480c` |
| `progress.jsonl` | `e6e5e68710287c99315aa1ff5a46f6672b43dec25a81d25a6300991976502832` |
| `rss_samples.jsonl` | `6358a4925ddf37aec250048be57ad6817d650431158623d2bdd24aff21784f33` |
| `r0_f0.json` | `d95307818128d0f40aca7a9275141ab6f68b8443bd1fa106c2a5ace9bcb28943` |

## 14. Exact modified files

Phase 7K changed:

- `tests/test_production_pilot_isolation.py`
- `PHASE_7K_SYNTHETIC_E2E_VALIDATION_REPORT.md`

The implementation source remains changed from Phase 7J:

- `experiments/run_experiments.py`

No Phase 7H artifact was modified.

## 15. Remaining limitations

- Synthetic success is not scientific evidence.
- Strict validation passing in synthetic fixtures does not authorize real-data execution.
- The timeout/interruption tests did not execute a real clinical optimizer or RF worker.
- The complete synthetic lifecycle did not load a clinical dataframe or evaluate a clinical outer test.
- The Phase 7H outer test remains exposed and must not be reused as untouched.
- The remaining 39 units remain unauthorized.
