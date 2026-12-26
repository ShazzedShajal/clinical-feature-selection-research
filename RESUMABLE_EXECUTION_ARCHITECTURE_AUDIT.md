# Resumable Execution Architecture Audit

**Audit scope:** Read-only architecture audit of the clinical feature-selection project.
**No source, configuration, dataset, manifest, or experiment artifact was modified.**
**No production pilot, full experiment, real-data unit, or benchmark was executed.**

## Executive Summary

The project has a partial unit-level resumption mechanism: the general runner reconstructs outer-fold units, writes each unit independently, and reruns only units whose output JSON reports `complete=true`. It also has a reconciliation module for the 40-unit expected manifest and strong timeout/isolation behavior in the isolated production-pilot path.

However, the general production runner does **not** use a canonical, strict completeness gate. A file containing `{"complete": true}` is skipped without validating expected identity, experiment/dataset/repeat/fold/alpha, all required metrics, all eight methods, optimizer-run accounting, configuration, or data provenance. The general runner can also run with `n_jobs=2` (its default), even though approved production execution requires `n_jobs=1`, and it has no per-unit timeout in the general `run_unit` path.

**Final verdict: NOT READY**

The existing mechanism is suitable for a best-effort rerun prototype, but it is not sufficient evidence of independently resumable, 40-unit production execution.

---

## 1. Verified Scientific and Execution Invariants

The approved protocol configuration declares:

- 8 methods: ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA
- Population 20
- Candidate budget 300
- Optimizer runs 3
- Fitness folds 3
- Inner folds 3
- Fitness RF 300
- Inner-validation RF 300
- Final RF 300
- Primary alpha 0.95
- Sensitivity alphas 0.90 and 0.98
- Outer CV 5 folds x 2 repeats

Evidence:

- [protocol_config.yaml](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/configs/protocol_config.yaml:1) declares outer/inner/fitness folds, optimizer budgets, population, runs, alphas, and RF trees.
- [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:710) loads this configuration into `cfg`.
- [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:733) rejects candidate budget not equal to 300 and RF inner/final settings not equal to 300.
- [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:39) and [splits.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/splits.py:11) provide deterministic seed derivation using CRC32 over labeled seed parts.
- [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:411) creates `OuterTestVault` before outer-test access.
- [outer_test_guard.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/outer_test_guard.py:1) permits exactly one materialization after authorization.
- [fitness.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/feature_selection/fitness.py:135) defaults `exact_fit_cache=False` and `n_jobs=1`; [factory.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/models/factory.py:12) sets final RF `n_jobs=1`.

`n_jobs=1` is preserved in the approved factory/evaluator defaults and isolated pilot mode. It is **not globally enforced** by the general runner.

---

## 2. Expected-Unit Manifest and Unit Identity

The canonical manifest is [expected_unit_manifest.csv](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/expected_unit_manifest.csv:1).

It contains exactly 40 rows:

- Primary: 20 rows
- 10 for each of the two datasets
- 2 repeats x 5 folds per dataset
- Alpha 0.95
- Sensitivity: 20 rows
- 10 for each dataset
- Repeat 0 only
- 5 folds x 2 alphas per dataset
- Alphas 0.90 and 0.98

The canonical unit key is:

`(experiment, dataset, repeat, fold, alpha)`

The key is validated in [analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py:67) and duplicate keys are rejected in [analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py:70).

The reconciliation filename rule is:

- Primary: `results_raw/primary/<dataset>/r<repeat>_f<fold>.json`
- Sensitivity: `results_raw/sens_alpha/<dataset>/r<repeat>_f<fold>_a090.json`
- Sensitivity 0.98: `.../r<repeat>_f<fold>_a098.json`

This naming rule is implemented in [analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py:100) and in the general runner in [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:876).

The real-data `experiment_manifest.csv` is absent. There is a synthetic manifest, but it is not evidence of real 40-unit production completion.

---

## 3. Complete Execution Path for a Unit

### 3.1 Unit selection

The general runner:

1. Loads the approved config.
2. Loads requested datasets or the protocol dataset list.
3. Generates deterministic outer splits.
4. Filters splits to experiment-approved repeats.
5. Filters by experiment alphas.
6. Constructs one output path per `(exp, dataset, repeat, fold, alpha)`.
7. Excludes a unit only if its current output can be parsed and `complete=true`.

Evidence: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:825) through [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:912).

### 3.2 Dataset/config validation

For protocol execution, the runner performs:

- Dataset loading
- Diabetes repeated nested preflight
- Cleveland official checksum and nested preflight
- Dataset-specific outer split generation
- Config construction and budget/RF invariant checks

Evidence: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:733), [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:844), and [preflight.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/preflight.py:139).

The general runner does not match the exact unit's identity and alpha against a canonical 40-row manifest before execution.

### 3.3 Execution

`run_unit` loads the dataset, calls `run_outer_fold_protocol`, and adds:

- `experiment`
- `complete=true`
- Config
- Finished timestamp

The protocol execution:

- Performs fold-local preprocessing
- Uses fold-local MI eligibility
- Uses 3 inner and 3 fitness folds
- Executes optimizer runs with 300 candidate-budget requests
- Evaluates 300-tree RF models with `n_jobs=1`
- Uses `OuterTestVault`
- Serializes the complete metrics, predictions, selections, optimizer records, SHAP, split manifests, and instrumentation

Evidence: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:113), [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:411), [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:788), [nested_cv.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/evaluation/nested_cv.py:981).

### 3.4 Timeout handling

The isolated production-pilot path:

- Runs the unit in a spawned process
- Polls the process for a configured wall-clock timeout
- Terminates the process and descendants
- Writes timeout status and `complete=false`

Evidence: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:220), [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:633), and timeout tests in [test_production_pilot_isolation.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/tests/test_production_pilot_isolation.py:296).

The general `run_unit` path has no per-unit timeout. It only has a global wall-clock budget check between batches. Evidence: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:895).

### 3.5 Result serialization

Both the general runner and pilot use temporary-suffix writes followed by `os.replace`:

- General success/failure: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:113)
- Pilot: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:141)

Atomic replacement prevents a reader from seeing an incomplete temp file at the destination, but it does not prove that an output is scientifically complete or that the unit identity/config is correct.

### 3.6 Completeness validation

The reconciliation module accepts a unit as complete only when:

- The canonical file exists
- It parses as JSON
- It has no `status=failed`
- It has no `error`
- `complete=true`
- Every required metric name appears in at least one metrics row

Evidence: [analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py:100).

It does **not** validate:

- Dataset/repeat/fold/alpha embedded in the JSON
- Canonical config hash
- Dataset/config/executable integrity
- Exactly eight final methods
- Three optimizer runs
- Candidate budget 300
- Population 20
- Inner/fitness/outer split identities
- OuterTestVault materialization count
- Deterministic seed fields
- `exact_fit_cache=false`
- `n_jobs=1`
- One and only one canonical result

The general runner's skip gate is weaker than reconciliation: it checks only JSON parse success and `complete=true`.

### 3.7 Rerun behavior

The general runner reconstructs units and skips a file only when `complete=true`.

All other files are scheduled and `run_unit` writes a success or failure JSON over the expected destination. Incomplete/failed/corrupt JSON files are retried.

The pilot path refuses to execute if its isolated result file already exists, even for a rerun. This is a safe guard for the pilot only.

---

## 4. Safe Skip and Rerun Analysis

### 4.1 Can completed units be skipped safely?

Verified for ordinary existing outputs:

- The general runner skips files where JSON parsing succeeds and `complete=true`.
- It does not skip based on manifest reconciliation or strict scientific validation.
- Therefore, a synthetically or accidentally corrupted file with `complete=true` can be skipped.
- A file from the wrong alpha, wrong dataset, wrong repeat/fold, wrong config, or with missing methods/records could be marked complete and skipped.

**Conclusion:** completed units are skipped, but not safely by scientific completeness criteria.

### 4.2 Can incomplete, timed-out, corrupt, or partially written units be treated complete?

- Incomplete: `complete=false` is not skipped.
- Timed out: pilot timeout writes `complete=false`; reconciliation treats timeout/incomplete as incomplete/failed.
- Corrupt JSON: general skip check catches parse failure and schedules rerun; reconciliation marks invalid JSON failed.
- Partial `.tmp`: never appears at the canonical output path and is not parsed as complete.
- Failure JSON: `complete=false` and/or `error/status=failed`; not treated complete.

Exception: if any corruption is self-consistent and includes `complete=true` but omits or falsely represents required data, both the general skip gate and reconciliation may currently classify it as complete. Reconciliation also requires metric names, but the metrics may be wrong/partial and still pass if all names exist.

### 4.3 Can rerunning one unit overwrite an existing completed result?

- General `run_unit` can overwrite any destination passed to it; it does not contain an overwrite guard.
- The general runner normally avoids this by pre-skipping only units whose output reports `complete=true`.
- If a complete output is moved to another path or supplied directly to `run_unit`, it can be overwritten.
- If a file has `complete=true` but is under a new or changed runner construction, it may be skipped rather than overwrite.
- The isolated production pilot rejects an existing result path in [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:478).

**Conclusion:** normal rerun is protected only by the permissive skip check, not by an atomic "completed, immutable" record. Direct/unit helper use can overwrite.

---

## 5. Primary/Sensitivity Isolation

Primary and sensitivity results are isolated at separate directory roots:

- `results_raw/primary/<dataset>/`
- `results_raw/sens_alpha/<dataset>/`

Sensitivity alpha is also included in filenames:

- `_a090.json`
- `_a098.json`

The reconciliation and runner both use this separation. Evidence: [analyze.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/src/reporting/analyze.py:100) and [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:876).

There is no observed collision between primary 0.95 and sensitivity 0.90/0.98. The two sensitivity alphas also have separate paths.

Remaining isolation risk:

- The general execution manifest CSV omits an explicit alpha column, although sensitivity filenames distinguish alpha.
- Unit reconciliation should verify embedded `config.alpha_primary` and `experiment`, not merely filename.
- Primary and sensitivity outputs could still be mislabeled by the JSON's `experiment` or config fields if produced by an incorrect call.

---

## 6. Crash and Windows-Restart Resumption

### Existing capabilities

- Unit outputs are isolated by canonical path.
- Completed units can be discovered on disk.
- A rerun reconstructs the remaining unit set deterministically.
- The runner stops cleanly at the global time budget and prints "rerun to resume."
- Atomic `os.replace` prevents visible partial destination JSON.
- The isolated pilot writes durable RUNNING/report/checkpoint-like diagnostics.

Evidence: [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:895), [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:519), [run_experiments.py](/C:/Users/Shajal/Projects%20and%20researchs/Clinical_Feature_Selection_Research/experiments/run_experiments.py:125).

### Verified limitation

This is **best-effort resumability**, not a canonical unit scheduler. It does not require a persisted complete-unit ledger, strict file validation, or a unit-level lease/lock.

After a crash or restart:

- Valid completed files reporting `complete=true` are skipped.
- Missing, failed, timed-out, and invalid JSON files are scheduled.
- Remaining units can generally be rerun if the canonical split/config/dataset generation remains unchanged.
- Partial `.tmp` files are ignored.

This supports resume at a basic level, but not safe automatic resume because the skip condition is not scientifically complete.

---

## 7. Missing Safeguards and Risks

1. **Weak skip gate:** `complete=true` alone is insufficient.
2. **No strict expected-manifest reconciliation in runner:** reconciliation exists but is post-run/off-execution.
3. **No embedded identity validation:** file names are not cross-checked to JSON identity/config.
4. **No canonical completion manifest:** the CSV execution manifest is append-only and does not carry alpha.
5. **No overwrite lock/guard for normal unit reruns:** direct `run_unit` accepts and replaces a path.
6. **No per-unit timeout in general execution:** only the isolated pilot has a spawned process timeout.
7. **No general `n_jobs=1` enforcement:** general runner defaults to 2 and Parallel may execute units concurrently.
8. **No result checksum/commit fingerprint:** the expected manifest does not bind to config hash, dataset hash, executable hash, split manifests, or git state.
9. **No strict method completeness validation:** reconciliation does not ensure all eight methods and their required run structure.
10. **No strict optimizer accounting validation at reconciliation time:** `validate_optimizer_run_records` exists but is not integrated into the canonical unit completion function.
11. **No unit lock/lease:** concurrent runner invocations could execute or replace the same unit.
12. **No explicit `.tmp` cleanup or orphan recovery:** orphan temp files are ignored rather than quarantined or resolved.
13. **No crash-state marker before execution:** a unit is not marked RUNNING/LEASED before work starts.

---

## 8. Minimal Safe Implementation Plan

This is a proposed plan only. It is not implemented.

### A. Add one canonical unit validator

Given `(exp, ds, repeat, fold, alpha)`, validate:

- Exact canonical JSON path
- Valid JSON
- `complete=true`
- Embedded identity matches manifest
- Experiment and sensitivity alpha match
- Config hash equals an approved current config hash
- Dataset hash matches approved local dataset provenance
- Required split indices and split-manifest fields
- Eight final methods
- Three optimizer runs per applicable optimizer/method
- Candidate budget 300
- Population 20
- RF 300 and `n_jobs=1`
- `exact_fit_cache=false`
- Seven required metrics and no false/missing run structures
- `OuterTestVault` materialization count 1
- Finalization status complete

Use the existing reconciliation and `validate_optimizer_run_records` helpers as building blocks; do not relax scientific limits.

### B. Add unit lifecycle files

Keep canonical result files immutable once valid. Per unit use:

- `<unit>.json.running`
- `<unit>.json.complete` or strict result envelope
- `<unit>.json` final canonical output
- optional `<unit>.json.tmp`

The smallest safe design is to write only the result plus a separate immutable completion record. The result itself can remain atomic.

Do not treat `.tmp`, `.running`, or manifest rows as complete.

### C. Add overwrite protection

Before execution:

- Revalidate existing canonical file.
- Valid complete: skip.
- Invalid/incomplete/failed: only rerun with an explicit `--rerun-unit` or `--retry-incomplete`.
- Direct `run_unit` calls must refuse to overwrite a strictly valid complete file.

### D. Enforce a unit CLI and n_jobs=1

Add one-unit execution arguments such as:

- `--exp`
- `--dataset`
- `--repeat`
- `--fold`
- `--alpha`
- `--manifest`

Reject any unit not in the canonical 40-row manifest. Reject `n_jobs != 1` in normal and protocol execution, not only isolated pilot mode.

### E. Add a per-unit timeout wrapper to the general runner

Reuse the existing spawned-process timeout mechanism rather than adding a different timeout implementation.

On timeout:

- Terminate process tree
- Write strict incomplete/timeout result
- Leave prior valid complete file unchanged
- Record timeout reason and PID

### F. Add unit manifest/checksum ledger

Add or enhance a CSV/JSON ledger with:

- Unit key
- Canonical file path
- Status
- Config hash
- Dataset hash
- Executable hash
- Started/finished timestamps
- Result SHA-256

The ledger must be append-safe and duplicate-resistant. Unit JSON remains the scientific payload, but strict validator output is authoritative.

### G. Add concurrency safety

Use a lock file per unit, with stale-lock recovery. Reject a second runner if the same unit is leased by a live process.

---

## 9. Tests Needed Before Any Production Authorization

All tests below should use synthetic or temporary fixtures except for read-only provenance checks. Do not authorize real-data execution until they pass.

1. **Canonical manifest test**
   - 40 rows
   - no duplicates
   - exact experiment/dataset/repeat/fold/alpha coverage

2. **Unit identity test**
   - mismatched embedded dataset/repeat/fold/alpha cannot pass
   - wrong alpha filename cannot satisfy another unit

3. **Strict completeness test**
   - missing methods rejected
   - missing/partial metrics rejected
   - fewer than three runs rejected
   - candidate budget not 300 rejected
   - population/config mismatch rejected
   - missing split manifest rejected

4. **Skip test**
   - valid complete file skipped
   - `complete=true` without valid payload reruns
   - invalid JSON reruns
   - failure/timeout/incomplete reruns
   - orphan temp file reruns canonical unit

5. **Overwrite test**
   - rerun valid unit does not alter existing result
   - direct `run_unit` refuses overwrite of valid complete result
   - retry can replace incomplete/failed result but not complete result

6. **Primary/sensitivity isolation test**
   - primary 0.95 never matches sensitivity 0.90 or 0.98
   - sensitivity two alpha files remain separate

7. **Crash/resume test**
   - simulate each interrupt stage
   - rerun sees remaining units
   - no complete unit is rerun
   - no partial output is considered complete

8. **Windows restart test**
   - stop process and child workers
   - restart runner
   - strict reconciliation yields exact remaining set

9. **Timeout test**
   - general-run unit timeout writes false/timeout
   - process tree ends
   - valid prior complete file remains unchanged

10. **n_jobs/config test**
    - reject general-run `n_jobs=2`
    - verify RF and evaluator fit calls use `n_jobs=1`
    - reject exact-fit cache enabled

11. **Atomic write test**
    - simulate crash during temp write
    - canonical file remains unchanged or absent
    - temp/orphan is never complete

12. **Concurrent runner test**
    - two runners cannot execute the same unit
    - stale lock recovery does not rerun a valid complete unit

Existing tests cover parts of timeout, process termination, manifest shape, metric-name reconciliation, optimizer record shape, OuterTestVault, and isolation. They do not cover strict unit rerun overwrite or general-run canonical resume end-to-end.

---

## 10. Evidence Classification

### Verified

- Manifest shape and identity fields
- Primary/sensitivity directories and filename suffixes
- General skip behavior based on `complete`
- Atomic replacement and timeout/failure JSON behavior
- Reconciliation classifications
- Pilot overwrite refusal
- Existing unit isolation and timeout tests
- Scientific configuration values
- OuterTestVault exactly-once behavior
- Deterministic seed derivation
- `n_jobs=1` factory/evaluator defaults

### Assumptions / Not Directly Verified

- Whether any real-data 40-unit result set exists: no production canonical result directory was found in this audit.
- Whether a future crash would leave no valid output due to process termination before `os.replace`: atomic write behavior makes this unlikely to produce a visible partial destination, but crash timing has not been end-to-end tested for the general runner.
- Whether concurrent runners are currently used: no unit lease/lock is present, so concurrent use is possible but not shown.
- Whether an existing `complete=true` file in repository history is scientifically valid: existing synthetic artifacts and pilot artifacts are not a real-data 40-unit result set.
