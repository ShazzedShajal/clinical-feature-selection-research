# Phase 7D - Final Single-Unit Pilot Pre-Execution Safety Check

Check timestamp: 2026-12-25 23:50:09 UTC+06:00

## 1. Git and working-tree status

- Branch: `main`
- Commit: `2d0fc79469c3d72a826b437543a69dcae27f21b0`
- The working tree contains the following tracked modifications:
  - `CHANGELOG.md`
  - `experiments/run_experiments.py`
  - `src/evaluation/nested_cv.py`
  - `src/feature_selection/fitness.py`
  - `src/feature_selection/optimizers.py`
  - `tests/test_no_leakage.py`
  - `tests/test_optimizers.py`
  - `tests/test_production_pilot_isolation.py`
- There are multiple untracked reports, pilot artifacts, source/validation modules, tests, and a reconciliation snapshot. The exact proposed output directory is not present.
- No uncommitted change was modified.

## 2. Protocol and manifest integrity

The exact proposed identity is present in `experiments/expected_unit_manifest.csv`:

- Experiment: `primary`
- Dataset: `early_diabetes_uci_529`
- Repeat: `0`
- Fold: `0`
- Alpha: `0.95`

The approved protocol config declares the primary alpha as `0.95`, two repeats, five outer folds, three inner/fitness splits, three optimizer runs, population 20, and candidate budget 300. Git reports no diff for either `configs/protocol_config.yaml` or `experiments/expected_unit_manifest.csv`, so both are unchanged from the current checkout.

Integrity hashes:

- Protocol config SHA-256: `4474B8CE799CE9AD341281BA592C4273A3419FFF931001105BF1C4A635502CE6`
- Expected manifest SHA-256: `63D5F90FBF3BAA1203AEA8DB0B5CD130471ED98CD8FCC958DFC24C5A0B4601C4`
- Diabetes dataset SHA-256: `7889D9D0BEB7DD1CCC58DA99F72763F16AFB259B5DBBAA086F8195366FF66137`
- Diabetes dataset size: `34682` bytes

The dataset hash and size match the approved dataset fingerprint in `src/validation/provenance.py`.

## 3. Existing canonical result, lock, and lifecycle state

Exact canonical path:

`experiments/results_raw/primary/early_diabetes_uci_529/r0_f0.json`

Findings:

- Canonical result: **absent**
- Strict validator result: `valid=false`, reason `Canonical result file is missing`
- Exact lifecycle record: **absent**
- Exact lifecycle directory: **absent**
- Exact lock record: **absent**
- Exact lock directory: **absent**
- Proposed isolated output directory: **absent**

There is no existing canonical result or exact record requiring released-lock verification. Kernel lock verification is implemented for Windows and uses `LockFileEx`/sharing state, but no exact lock file exists at this time. Therefore there is no active, released, stale, malformed, or ambiguous exact lock/lifecycle state to preserve or recover.

Relevant historical pilot artifacts exist under `experiments/pilot_runs/`, including a prior `production_pilot_r0_f0` timeout with `complete=false`, peak RSS `312.2109375 MB`, and a 240-minute timeout. They are not the proposed canonical result and were not modified.

## 4. Pilot output-isolation findings

The production-pilot implementation calls `validate_pilot_output()` and requires the output directory to be outside production result locations, empty/nonexistent, and then creates:

- `<output>/results_raw/primary/early_diabetes_uci_529/r0_f0.json`
- `<output>/logs/`
- `<output>/progress.jsonl`
- `<output>/rss_samples.jsonl`
- `<output>/runtime_diagnostics.json`
- `<output>/PILOT_REPORT.json`
- `<output>/pilot_config.json`

The proposed output path is outside the canonical production locations and is presently absent, so it would satisfy the initial isolation and empty-directory checks.

The pilot writes directly to its isolated `result_path`; source review found no write to `experiments/results_raw/primary/early_diabetes_uci_529/r0_f0.json`. It would preserve the canonical result if the canonical path later becomes populated because the result is written only under the isolated output root.

Timeout, interrupt, and failure paths write `complete=false` result artifacts and reports inside the isolated output directory. Those incomplete artifacts are preserved rather than deleted or cleaned up.

However, the production-pilot success path writes the result with `atomic_json` and marks `PILOT_REPORT` complete, but it does not call `validate_strict_unit` before accepting or reporting completion. Strict validation is used by normal canonical unit execution and reconciliation, not by this isolated production-pilot success path.

Therefore isolation and no-canonical-overwrite behavior are clear, but pilot completion acceptance is weaker than strict canonical validation.

## 5. Resource preflight

Measured values:

- Physical RAM: `8435576832` bytes, approximately `7.86 GiB`
- Visible memory: `8237868 KB`
- Currently free physical RAM: `399609856` bytes, approximately `381.13 MiB`
- Currently used visible RAM: `8035966976` bytes, approximately `95.2%` used
- Project drive: `C:`; free disk space `82653995008` bytes, approximately `76.98 GiB`
- Drive size: `238454976512` bytes, approximately `222.08 GiB`
- CPU: Intel(R) Core(TM) i3-8145U CPU @ 2.10 GHz
- Logical processor count: `4`

The machine does not meet a comfortable memory headroom condition. Only about 381 MiB is currently free, and full pilot memory requirements are uncertain. The historical 312.21 MiB peak RSS came from a prior incomplete timeout and is not proof of full-unit memory requirements. Disk capacity is adequate.

## 6. Command compatibility and execution semantics

The proposed command is compatible with the production-pilot argument guards:

- `--exp primary`: required
- `--pipeline protocol`: required
- `--production-pilot`: recognized
- `--dataset early_diabetes_uci_529`: allowed
- `--repeat 0`: approved
- `--fold 0`: inside approved five folds
- `--n-jobs 1`: required
- `--max-minutes 720`: compatible and used as the pilot overall/fold timeout
- `--unit-timeout-minutes 720`: accepted and validated, but the production-pilot branch uses `--max-minutes` as the timeout passed to `_run_protocol_with_timeout`
- `--output`: required and presently absent

Alpha is fixed to `0.95` by the production-pilot guard; it is not an independent CLI argument.

The output argument controls the isolated pilot artifacts and isolated result copy, not the canonical production result location.

## 7. Risks and unresolved issues

- **Memory risk:** only about 381 MiB of physical RAM is currently free on an 7.86-GiB machine. Memory sufficiency is uncertain.
- **Dirty execution code:** the runner, nested-CV implementation, optimizer/fitness code, and isolation tests contain uncommitted changes. Execution against this checkout may not match commit `2d0fc79469c3d72a826b437543a69dcae27f21b0`.
- **Strict acceptance gap:** the isolated pilot reports success without invoking the strict unit validator before completion.
- **Full-runtime uncertainty:** prior pilot artifacts only establish an incomplete timeout run, not successful full-unit memory or runtime characteristics.
- **No exact active state:** exact canonical/lifecycle/lock artifacts are absent, so this preflight is not blocked by an existing lock or result, but resource and code-state concerns remain.

## 8. Verdict

**BLOCKED**

This pilot must not be started until explicit user authorization and a safer resource/code state are established. The immediate blockers are uncertain memory sufficiency and dirty runner/protocol implementation code relative to the checked-out commit. Disk availability is adequate.

**NO EXPERIMENT WAS EXECUTED.**
