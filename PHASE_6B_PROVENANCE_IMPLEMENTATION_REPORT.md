# Phase 6B - Provenance and Fingerprint Foundation

## Scope

Phase 6B strengthens the Phase 6A strict-resume validator with verifiable dataset,
configuration, seed, and split provenance. It does not execute a real-data unit,
production pilot, or the 40-unit experiment.

## Changed files

- `src/validation/provenance.py`: canonical configuration and approved dataset
  fingerprints, exact raw-file hashing, existing seed derivation, and partition
  fingerprint helpers.
- `src/validation/strict_unit_validator.py`: dataset, configuration, seed, and split
  provenance validation integrated with the Phase 6A strict checks.
- `experiments/run_experiments.py`: completed canonical units now receive immediate
  raw-dataset provenance, canonical configuration fingerprints, and seed provenance.
- `src/evaluation/nested_cv.py`: split manifests now include outer-training fitness
  partitions and seed provenance now records derivable inner, MI, fitness, final-model,
  and outer-optimizer seeds.
- `tests/test_phase6a_strict_resume.py`: synthetic temporary-fixture Phase 6A/6B tests.
- `tests/test_no_leakage.py`: updated the split-role manifest assertion to include
  the outer-training fitness role.
- `PHASE_6B_PROVENANCE_IMPLEMENTATION_REPORT.md`: this report.

No dataset, `experiments/expected_unit_manifest.csv`, or protocol configuration was
changed.

## Dataset fingerprint design

The implementation hashes the exact raw file bytes with SHA-256 at execution time.
Approved identities are recorded as:

- dataset identifier;
- canonical repository-relative source path;
- exact file size;
- exact SHA-256.

The approved fixture identities are the locally packaged Diabetes and Cleveland
raw files. Cleveland's local checksum is not treated as confirmation of independent
official Cleveland provenance.

The general runner resolves and hashes the exact raw file immediately after loading
the data and before protocol execution. A canonical real unit receives
`dataset_provenance` in the completed result. Strict validation rejects missing,
identity-mismatched, size-mismatched, or hash-mismatched provenance and also verifies
the repository file where available.

## Configuration canonicalization

The effective approved protocol fingerprint is a canonical JSON object serialized
with sorted keys, compact separators, UTF-8, and `allow_nan=False`. SHA-256 is
calculated over the serialized bytes.

The canonical object includes all eight methods, population 20, candidate budget
300, optimizer runs 3, fitness CV 3, inner CV 3, RF trees 300 for fitness, inner
validation, and final roles, primary alpha 0.95, sensitivity alpha 0.90/0.98,
outer CV 5 folds x 2 repeats, `exact_fit_cache=false`, `n_jobs=1`, and existing
base/outer seeds.

Every canonical completed unit records `config_fingerprint`. Strict validation
rejects missing or mismatched fingerprints.

## Seed provenance design

The existing implementation remains unchanged: seeds use
`crc32("|".join(parts)) % (2^31 - 1)` under scheme
`crc32_pipe_join_v1`.

`seed_provenance` records:

- scheme/version;
- base seed;
- experiment/dataset/repeat/fold/alpha identity inputs;
- outer seed;
- derived inner, MI, outer-fitness, and outer-fitness-classifier seeds;
- derived final-model seeds for all eight methods.

Optimizer rows also carry their existing derived `seed`. Strict validation
independently derives and compares recorded inner, MI, outer-fitness, final-model,
and outer-optimizer seeds.

Unsupported stage-specific seed inputs that are not emitted by the implementation
are not invented. The result reports that limitation explicitly.

## Split provenance design

The result's `split_manifests` contains materialized outer train/test indices,
inner train/validation indices, inner fitness indices, and outer-training fitness
indices. Stable partition fingerprints use sorted integer indices and SHA-256.
The validator verifies:

- exactly one outer-test row;
- exactly three inner rows;
- exactly nine inner fitness rows;
- exactly three outer-training fitness rows;
- train/validation lists against recomputed SHA-256 partition fingerprints;
- outer train/test lists against the result's `train_index` and `test_index`.

Diabetes predictor-tuple grouping remains unchanged and Cleveland repeated
stratified splitting remains unchanged. Existing fold-local preprocessing and
outer-test vault protections are unchanged.

Complete independent reconstruction is limited to evidence available in the result;
the validator reports this limitation rather than silently accepting missing data.

## Validator behavior

A canonical completed unit now requires all Phase 6A checks plus:

- approved dataset identity and exact raw fingerprint;
- canonical configuration fingerprint;
- internally consistent seed provenance;
- complete supported split-manifest evidence and internally consistent indices.

Historical results without these fields are not automatically accepted.

## Test results

- Focused Phase 6A/6B tests: `30 passed`.
- Final targeted compatibility and provenance tests: `32 passed`.
- Full test suite: `109 passed`, `3 warnings`.
- Python compilation: passed.
- Protocol configuration validation: passed.
- `git diff --check`: passed.
- Existing Phase 6A overwrite protection, strict skip behavior, all eight methods,
  optimizer accounting, and protocol parameter drift checks remain intact.

## Git status and diff summary

Final status contains pre-existing modified and untracked files plus the Phase 6B
implementation. Pre-existing work was preserved. The final diff summary reported
`981 insertions, 60 deletions` across all existing modified files, including
pre-existing changes in the worktree. The Phase 6B report and source/test changes
listed above are the scoped implementation.

## Limitations

- Independent reconstruction of every stage-specific split or seed is limited by
  fields not emitted by the current implementation.
- Split verification is based on materialized manifest indices and fingerprints,
  with no claim that the validator reconstructs every split from scratch.
- Cleveland independent official provenance remains unconfirmed.

## Final confirmation

- No real-data unit was launched.
- No production pilot was launched.
- The full 40-unit experiment was not launched.
- No dataset was modified.
- `experiments/expected_unit_manifest.csv` was unchanged.
- Scientific parameters and methodology were unchanged.
- Phase 6A safeguards remain enabled and tested.
