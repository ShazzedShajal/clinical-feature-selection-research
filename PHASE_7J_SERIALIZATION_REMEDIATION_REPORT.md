# Phase 7J - Isolated Pilot Provenance Serialization Remediation

## 1. Root cause

The Phase 7I-confirmed defect was in `run_production_pilot()` in
`experiments/run_experiments.py`.

The normal execution path correctly updated results with:

- `dataset_provenance`
- `config_fingerprint`
- `seed_provenance`

The isolated pilot wrapper added `experiment`, `complete`, `config`, and
`finished_at`, but did not add those three provenance fields before strict
validation. It therefore serialized the scientific payload without the fields
required by `validate_strict_unit()`.

## 2. Exact source changes

### `experiments/run_experiments.py`

Added `add_isolated_pilot_provenance()` as a small result-assembly helper.

The helper:

1. Reads `inner_seed` and `mi_seed` from the existing runtime instrumentation.
2. Calls `dataset_provenance(ds, repository_root)` from
   `src/validation/provenance.py`.
3. Calls `configuration_fingerprint()`.
4. Calls `build_seed_provenance("primary", ds, repeat, fold, alpha,
   inner_seed, mi_seed)`.
5. Adds the three authoritative top-level fields to the result.

It raises `ValueError` when inner or MI seed evidence is unavailable. This
causes the isolated runner's existing outer exception path to record a failed,
incomplete result instead of proceeding as if provenance were complete.

`run_production_pilot()` now calls the helper immediately after the normal
scientific/configuration result update and before atomic serialization and
strict validation.

No strict validator requirement was weakened.

### `tests/test_production_pilot_isolation.py`

Added focused synthetic coverage for:

- Presence and correctness of all three provenance fields.
- Independent seed derivation checks.
- Preservation of metrics, predictions, selections, optimizer records, split
  manifests, and OuterTestVault evidence during provenance assembly.
- Independent removal of each required provenance field.
- Success-path assertions that the isolated result contains the fields.
- Runtime seed evidence in synthetic success and validation-failure fixtures.

## 3. Provenance-generation and serialization flow

The corrected isolated-pilot flow is:

1. `_run_protocol_with_timeout()` produces the scientific result.
2. `run_production_pilot()` adds identity/configuration/finalization fields.
3. `add_isolated_pilot_provenance()` obtains dataset, configuration, and seed
   records through the existing authoritative helper functions.
4. The result is atomically written to the isolated `r0_f0.json`.
5. `_validate_isolated_pilot_result()` performs strict validation.
6. Invalid results remain failed/incomplete and are not marked successful.

The helper does not recalculate metrics, predictions, selections, splits,
optimizer accounting, or OuterTestVault evidence.

## 4. Regression tests added

Focused tests cover:

- `test_isolated_pilot_provenance_is_authoritative_and_complete`
- `test_each_missing_provenance_field_is_strictly_invalid`
- Existing strict-validator valid-payload test
- Existing missing-seed strict-validation test
- Existing validation-failure artifact-preservation test
- Existing isolated-pilot success-path presence checks

The synthetic fixture includes metrics, predictions, selections, optimizer
records, split manifests, and OuterTestVault evidence. It does not use the
Phase 7H real-data result.

## 5. Test results

### Focused isolated-pilot and strict-validator suite

Command:

```text
python -m pytest tests/test_production_pilot_isolation.py tests/test_phase6a_strict_resume.py -q
```

Result:

- 52 passed
- 0 failed
- 0 warnings reported

### Full test suite

Command:

```text
python -m pytest -q
```

Result:

- 186 passed
- 0 failed
- 3 warnings

The warnings were existing NumPy degrees-of-freedom/runtime warnings from
`test_no_leakage.py::test_protocol_serialization_to_analysis`.

## 6. Compile and diff-check results

Command:

```text
python -m compileall -q experiments src tests
```

Result: no compile errors.

Command:

```text
git --no-pager diff --check
```

Result: no whitespace errors.

The source diff also showed the exact result assembly change and test additions
listed above.

## 7. Protocol-invariant verification

No protocol configuration, approved manifest, seed scheme, split helper,
dataset file, or strict validator requirement was changed.

The implementation remains consistent with:

- 8 methods
- Population 20
- Candidate budget 300
- 3 optimizer runs
- 3 fitness folds
- 3 inner folds
- 300 RF trees for all applicable roles
- Primary alpha 0.95
- Sensitivity alphas 0.90 and 0.98
- 5 outer folds x 2 repeats
- `n_jobs=1`
- `exact_fit_cache=false`
- `crc32_pipe_join_v1`

## 8. Phase 7H artifact preservation evidence

The Phase 7H files were not modified. Read-only re-hashing matched the hashes
recorded in Phase 7I:

| Artifact | SHA-256 |
|---|---|
| `PILOT_REPORT.json` | `71641af6d7f62bc91b7e3aa7b0eb3951cf4100c12d1713492586b12615f2f49e` |
| `pilot_config.json` | `f915337065e2ae0a703146994373cd8b808f333f3bdebd5cf02983913025b4f5` |
| `runtime_diagnostics.json` | `40a69690ec1120efe5fe2626891da9914dd546df87462723bb84effe9c42480c` |
| `progress.jsonl` | `e6e5e68710287c99315aa1ff5a46f6672b43dec25a81d25a6300991976502832` |
| `rss_samples.jsonl` | `6358a4925ddf37aec250048be57ad6817d650431158623d2bdd24aff21784f33` |
| `r0_f0.json` | `d95307818128d0f40aca7a9275141ab6f68b8443bd1fa106c2a5ace9bcb28943` |

No Phase 7H artifact was rewritten, moved, renamed, repaired, or promoted.

## 9. Remaining limitations

- Passing tests does not authorize real-data execution.
- This phase did not rerun or evaluate the Phase 7H outer test.
- The Phase 7H outer test remains exposed and must not be reused as an
  untouched test set.
- The remediation is source and synthetic-fixture bounded; real isolated
  pilot execution was not performed.
- The outer 39 units remain unauthorized.

## 10. Final verdict

`REMEDIATION_PASS`

The isolated runner now obtains dataset, configuration, and complete seed
provenance from the same authoritative helpers used by the normal execution
path before strict validation. Synthetic regressions confirm field presence,
correctness, independent missing-field rejection, failure preservation, and
scientific-payload preservation.
