# Phase 6A Strict Resume Implementation Report

## Scope completed

Phase 6A implemented the bounded strict-resume foundation. It did not start any
experiment unit or production pilot.

## Changed files

- `src/validation/strict_unit_validator.py`: canonical strict unit validator and
  structured validation result.
- `src/validation/__init__.py`: validation package exports.
- `experiments/run_experiments.py`: strict completed-unit skip gate, direct
  `run_unit` valid-output protection, retry artifact preservation, protocol
  `n_jobs=1` enforcement, and execution configuration recording.
- `src/evaluation/nested_cv.py`: protocol fitness evaluators receive
  `exact_fit_cache=False` and `n_jobs=1` from approved execution configuration.
- `tests/test_phase6a_strict_resume.py`: synthetic temporary-fixture tests for
  strict validation, skip protection, overwrite protection, and protocol
  execution constraints.
- `PHASE_6A_STRICT_RESUME_IMPLEMENTATION_REPORT.md`: this report.

No dataset, protocol configuration, or expected-unit manifest file was changed.

## Validator behavior

The authoritative validator uses
`experiments/expected_unit_manifest.csv` for the
`(experiment, dataset, repeat, fold, alpha)` identity.

It validates:

- Manifest membership and canonical output path.
- Valid JSON object.
- `complete=true`.
- Absence of failed/timeout/interrupted status and `error`.
- Embedded experiment, dataset, repeat, fold, and alpha identity.
- All seven required metrics.
- Exactly the eight expected method names.
- Three accounting records for each of BPSO, BGWO, BGA, MI+BPSO, MI+BGWO,
  and MI+BGA, with run identities and candidate-budget evidence.
- Population 20, candidate budget 300, optimizer runs 3, fitness folds 3,
  inner folds 3, RF trees 300/300/300.
- Approved optimizer identity.
- `exact_fit_cache=false` and `n_jobs=1`.
- OuterTestVault `authorized=true`, `materialized=true`, and exactly one
  materialization.

Rejection returns a structured result containing `valid`, identity, path,
reasons, and explicit limitations.

## Overwrite protection

- The general runner now schedules an existing unit only when strict validation
  fails.
- A strictly valid completed unit is skipped.
- Invalid JSON, `complete=true` alone, failed, timed-out, incomplete, or
  scientifically invalid payloads are not skipped.
- `run_unit` refuses to execute when the destination is strictly valid.
- A retry failure does not overwrite an existing invalid or incomplete
  artifact. Success is committed atomically only after execution completes.
- Existing isolated production-pilot overwrite protection remains intact.
- Synthetic diagnostic behavior remains separate and is not converted into
  canonical real-unit validation.

## Execution constraints

Protocol execution through the general runner requires `n_jobs=1`. Values other
than 1 are rejected. The execution configuration records
`exact_fit_cache=false` and `n_jobs=1`, and protocol fitness evaluators use those
values. The RF factory remains on the existing 300-tree, `n_jobs=1` settings.

No unrelated synthetic or diagnostic workflow was changed.

## Test results

- Focused Phase 6A tests: `20 passed`.
- Full test suite: `99 passed`, with 3 existing numerical warnings.
- Python compilation: passed.
- Protocol configuration validation: passed.
- Protocol/implementation diff reviewed.

## Limitations

The result schema does not provide a single approved-manifest or protocol
configuration hash value that can prove exact executable/configuration identity
against the 40-row manifest. The validator therefore reports this as an explicit
limitation and validates all supported approved configuration fields.

Deterministic seed derivation inputs and fold-local split materialization are
recorded only partially. The validator does not independently reconstruct
dataset hashes, seed derivation, or every fold-local split from the current
schema and reports this limitation explicitly.

## Final verification and verdict

- No production pilot or real-data unit was launched.
- No dataset, protocol configuration, or expected-unit manifest changed.
- No existing completed result was overwritten.
- No scientific parameter was changed.
- Pre-existing working-tree modifications and untracked files were preserved.
- Phase 6A safeguards are implemented and tested.

This is a strict-resume foundation, not a claim of end-to-end production
readiness or successful 40-unit completion.
