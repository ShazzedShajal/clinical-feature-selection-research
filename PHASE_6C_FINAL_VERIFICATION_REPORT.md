# Phase 6C Final Independent Verification Report

Audit date: 2026-12-25

## 1. Scope and restrictions

This was an independent source-level and synthetic-test audit of the Phase 6C implementation after remediation and lock-release hardening. It did not execute real datasets, a production pilot, or a 40-unit experiment. It made no protocol, dataset, manifest, seed, scientific-method, cache, or parallelism changes.

The audit used:

- Existing synthetic pytest fixtures and temporary directories.
- Source inspection of lock ownership, atomic commit, timeout termination, reconciliation, strict validation, and scientific guards.
- Git status and diff inspection.
- No antivirus changes or security exclusions.

## 2. Prior reports reviewed

- `PHASE_6C_FINAL_SAFETY_AUDIT_REPORT.md`
- `PHASE_6C_REMEDIATION_REPORT.md`
- `PHASE_6C_LOCK_RELEASE_HARDENING_REPORT.md`

## 3. Previous findings and disposition

| Previous finding | Disposition | Evidence |
|---|---|---|
| Unit-lock release could unlink a replacement or another attempt's lock | Resolved in source | Release is descriptor/handle based and the lock file is retained; no unlink is used in normal release or stale recovery. |
| Valid-result commit used a check/replacement race | Resolved for real-data commit callers | `atomic_move_noreplace()` is used by real-data commit and compatibility commit helpers. Linux uses `renameat2(RENAME_NOREPLACE)`, macOS uses `renamex_np(RENAME_EXCL)`, and Windows uses `MoveFileExW` without replace-existing. |
| Windows `psutil` access-denied could bypass native fallback | Partially remediated, not fully verified | Access-denied/generic `psutil` failures now fall through to the native Windows or POSIX fallback, but source-level verification gaps remain in both branches. |
| Stale lock POSIX unlink/recreate race | Resolved | POSIX stale recovery obtains `flock` on an existing inode, rechecks descriptor/path identity, and rewrites it in place. |
| Reconciliation needs retained released-file handling | Not fully resolved | Reconciliation does not inspect `released: true` before assigning lock status and does not classify it explicitly as released. |

## 4. Source files inspected

- `src/execution/crash_safe.py`
- `experiments/run_experiments.py`
- `src/validation/strict_unit_validator.py`
- `src/validation/provenance.py`
- `src/evaluation/outer_test_guard.py`
- `src/evaluation/nested_cv.py`
- `src/preflight.py`
- `src/splits.py`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `src/models/factory.py`
- `src/reporting/analyze.py`
- `configs/protocol_config.yaml`
- `experiments/expected_unit_manifest.csv`
- `tests/test_phase6c_crash_safe.py`
- `tests/test_phase6a_strict_resume.py`
- `tests/test_production_pilot_isolation.py`

## 5. OS-level lock ownership

### POSIX

For a new lock, `UnitLock` uses `O_RDWR | O_CREAT | O_EXCL` and then `fcntl.flock(..., LOCK_EX | LOCK_NB)` (`src/execution/crash_safe.py:181-188`). The descriptor remains open in `_fd` for the lifetime of the owner object.

For an existing lock, it opens the same path and attempts non-blocking exclusive `flock` before reading or changing the record (`src/execution/crash_safe.py:190-216`). This means a live advisory owner rejects concurrent acquisition even if an attempt also knows the pathname. Descriptor/path inode identity is rechecked with `fstat` and `stat` before recovery or reuse (`src/execution/crash_safe.py:216-226`).

Crash behavior is consistent with POSIX: process termination closes the descriptor and kernel `flock` ownership is released. A later acquisition obtains the lock and, if the prior record has a dead PID, rewrites the retained inode as stale recovery (`src/execution/crash_safe.py:326-349`). Invalid JSON and identity mismatch fail closed (`src/execution/crash_safe.py:211-226, 326-349`).

### Windows

New lock files are created with `CreateFileW(CREATE_NEW)` and sharing mode `FILE_SHARE_READ`, which denies ordinary write/delete sharing while the handle is live (`src/execution/crash_safe.py:432-455`). Existing lock files are opened with sharing mode zero and exclusive `LockFileEx` (`src/execution/crash_safe.py:456-489, 491-515`).

The lock handle is retained in `_windows_handle` and closed/unlocked on release or cleanup (`src/execution/crash_safe.py:172-179, 520-558`). Process crash closes the handle; stale or released files can then be reopened and recovered.

Windows access-denied or lock failure is returned as manual-recovery/live-owner rather than replacing or deleting the file. This is fail-closed for ordinary repository callers.

### Handle lifetime and release

Release reads the record through the held descriptor/handle, verifies the acquired snapshot and owner/attempt/unit fields, then writes `released: true` in place and closes/unlocks the OS owner (`src/execution/crash_safe.py:520-558`). It does not unlink or replace the lock file.

On POSIX, the implementation also verifies descriptor/path device/inode equality before writing the released transition. A second release reports `already_released`; a mismatched attempt reports lock ownership mismatch rather than modifying it (`src/execution/crash_safe.py:520-558`).

### Concurrent and stale behavior

The source and synthetic tests cover duplicate acquisition, live-owner protection, replacement-attempt rejection, stale recovery races, process crash recovery, malformed ownership, and repeated release (`tests/test_phase6c_crash_safe.py:67-238, 380-445`).

The actual OS lock remains advisory and not protection against arbitrary processes that ignore `UnitLock`, deliberately bypass sharing, or rewrite lock files with sufficient filesystem rights. This limitation is explicitly acknowledged in `PHASE_6C_LOCK_RELEASE_HARDENING_REPORT.md`.

Every repository execution caller found uses `UnitLock`: `experiments/run_experiments.py:158-160`. No alternate repository lock owner was found.

## 6. Lock reconciliation and lifecycle

Lifecycle state is only metadata. Strict validation is authoritative in:

- Commit-time validation in `experiments/run_experiments.py:237-268`.
- Reconciliation in `experiments/run_experiments.py:888-958`.
- Strict validation in `src/validation/strict_unit_validator.py:84-370`.

Normal release and stale recovery retain the lock path; reconciliation does not delete lock or result paths.

Independent finding: reconciliation does not correctly classify retained released lock files. In `experiments/run_experiments.py:920-939`, every existing lock record is classified solely by `process_alive(owner_pid)`. It does not first inspect `lock_record.get("released")`. Consequently:

- A retained released record whose PID is dead is classified `stale_owner`, although it is released.
- A retained released record whose PID is reused/alive is classified `live_owner`, although it is released.
- Invalid JSON is classified ambiguous, and PID ambiguity is fail-closed, but valid released state is not represented.

This is a requirement-level reconciliation gap, although it does not elevate a lifecycle record into scientific completion.

Reconciliation also checks the lock record via `read_json()` rather than acquiring `UnitLock`; it cannot independently verify the kernel `flock`/`LockFileEx` owner. It uses PID/process status as best-effort evidence. A process/PID ambiguity remains manual recovery; see `process_alive()` at `src/execution/crash_safe.py:198-212`.

Abandoned `RUNNING` lifecycle records are separated from lock ownership and require dead PID or manual recovery (`experiments/run_experiments.py:909-919`; `src/execution/crash_safe.py:622-638`). Orphan temporary files are found and preserved, not deleted (`src/execution/crash_safe.py:640-651`).

## 7. Atomic no-overwrite result commit

`atomic_move_noreplace()` is implemented in `src/execution/crash_safe.py:47-103`:

- Linux: `renameat2(..., RENAME_NOREPLACE)`.
- macOS: `renamex_np(..., RENAME_EXCL)`.
- Windows: `MoveFileExW` with `MOVEFILE_WRITE_THROUGH` and no `MOVEFILE_REPLACE_EXISTING`.
- Unsupported POSIX platforms: `ENOTSUP` fail closed.

No hard-link workaround is used. Source and temporary files are opened in the destination directory with unique names and `fsync` before native no-replace move (`src/execution/crash_safe.py:140-179`). `finally` cleanup removes a remaining temporary path.

Real-data `run_unit()` uses `atomic_commit_or_preserve_valid()` and strict validation (`experiments/run_experiments.py:237-268`). It rechecks an existing destination for strict validity before commit and then relies on native no-replacement semantics for the concurrent destination race.

The compatibility `atomic_commit_result()` helper also performs a destination existence precheck and native no-replace move (`src/execution/crash_safe.py:140-158`). No caller of that helper was found outside `src/execution/__init__.py`, so it is not an active canonical real-data commit path.

Independent finding: the synthetic branch in `experiments/run_experiments.py:233-236` still uses `os.replace(tmp, out_path)`, which can replace an existing synthetic destination. This branch is explicitly synthetic-only and is not used for strict real-data result publication, but it is not itself a no-overwrite primitive. Strict real-data publication is protected.

## 8. Windows process-tree termination

The timeout path starts a spawned worker, observes elapsed time, invokes `_terminate_process_tree()`, joins the worker, and then uses `process.kill()` if needed (`experiments/run_experiments.py:447-490`).

The remediated `psutil` branch now raises on child or worker access-denied and generic exceptions fall through to native fallback (`experiments/run_experiments.py:341-373`). The native Windows branch snapshots process IDs and derives only descendants by parent IDs, then terminates descendants and the target worker (`experiments/run_experiments.py:375-421`).

Independent source-level gaps remain:

- The `psutil` branch terminates children and then the process, but after `process.kill()` it does not perform a final `wait()` or verify the process and descendants are gone. It also can return after `process.is_running()` becomes true and `kill()` raises `NoSuchProcess`/`AccessDenied` (`experiments/run_experiments.py:359-373`). This does not establish process-tree termination verification.
- The Windows verification loop treats failure to obtain a `PROCESS_QUERY_LIMITED_INFORMATION`/`SYNCHRONIZE`-capable handle as no longer present: a handle that cannot be opened is omitted from `remaining` rather than added as ambiguous or access-denied (`experiments/run_experiments.py:418-438`). Thus denied/ambiguous process handles are not fail-closed.
- Native `TerminateProcess()` return values are not checked. The subsequent verification may catch a live process, but an access-denied handle can be silently omitted.
- The snapshot is one-time and only known descendants present in that snapshot are targeted. The implementation does not continuously track processes spawned during termination.

Only target descendants are derived from the supplied parent PID, and no arbitrary PID list is used. The timeout caller performs a 2-second worker join and hard-kill fallback, but that fallback only gives direct worker verification, not a verified descendant tree.

## 9. Scientific integrity

No weakening was found in source or protected configuration/manifest diffs.

- OuterTestVault denies materialization before authorization and permits exactly one materialization (`src/evaluation/outer_test_guard.py:8-43`). Nested CV records authorization/materialization evidence after training-side finalization (`src/evaluation/nested_cv.py:786-788, 1047-1052`).
- Strict validation requires manifest identity, canonical path, result status, `complete=true`, dataset provenance, configuration fingerprint, seed provenance, split provenance, eight methods, required metrics, optimizer accounting, and OuterTestVault evidence (`src/validation/strict_unit_validator.py:84-370`).
- Approved scientific constants remain in provenance: population 20, candidate budget 300, optimizer runs 3, fitness CV 3, inner CV 3, RF trees 300/300/300, outer CV 5 folds × 2 repeats, primary/sensitivity alpha values, `exact_fit_cache=False`, and `n_jobs=1` (`src/validation/provenance.py:11-30`, `src/validation/strict_unit_validator.py:333-364`).
- Outer and inner splits remain 5 and 3 respectively; the split implementation remains 5 folds × 2 repeats (`src/splits.py:20-39`; `src/preflight.py:143-235`).
- Method code remains eight-method accounting and three optimizer runs (`src/validation/strict_unit_validator.py:272-332`).
- Synthetic commit mode bypasses strict validation and writes synthetic payloads only. It is not a scientific completion path.

The strict validator documents existing limitations: split reconstruction is limited to recorded split evidence, and some stage-specific seed inputs cannot be reconstructed (`src/validation/strict_unit_validator.py:109-112`). These are unchanged and do not constitute newly introduced scientific weakening.

## 10. Tests and exact results

### Relevant synthetic/bounded suite

Command:

`python -m pytest -q tests/test_phase6c_crash_safe.py tests/test_phase6a_strict_resume.py tests/test_production_pilot_isolation.py`

Result:

- **65 passed**
- Duration: **32.99 seconds**

This covers synthetic lock, stale recovery, atomic commit, strict reconciliation, timeout, and process-isolation behavior.

### Full suite

Command:

`python -m pytest -q`

Result:

- **132 passed**
- **3 warnings**
- Duration: **364.69 seconds**

Warnings were existing statistical warnings in `tests/test_no_leakage.py::test_protocol_serialization_to_analysis`:

- RuntimeWarning: Degrees of freedom <= 0 for slice.
- RuntimeWarning: invalid value encountered in scalar divide.
- RuntimeWarning: invalid value in numpy standardization.

No real-data workflow or expensive scientific workflow was executed.

## 11. Git integrity

Final status showed unrelated modified files and untracked reports/pilot artifacts. The protected scientific files had no diff:

- `configs/protocol_config.yaml`: no diff.
- `experiments/expected_unit_manifest.csv`: no diff.

No dataset files or explicit seed-definition files were changed by this audit.

No implementation or test source was modified during this audit. The only file created by this audit is `PHASE_6C_FINAL_VERIFICATION_REPORT.md`.

Final diff summary showed eight modified tracked files:

- `CHANGELOG.md`
- `experiments/run_experiments.py`
- `src/evaluation/nested_cv.py`
- `src/feature_selection/fitness.py`
- `src/feature_selection/optimizers.py`
- `tests/test_no_leakage.py`
- `tests/test_optimizers.py`
- `tests/test_production_pilot_isolation.py`

The prior git state was already dirty and contained unrelated scientific and pilot artifacts. The audit did not revert or overwrite it.

## 12. Remaining risks and limitations

1. Reconciliation misclassifies valid released lock records as stale or live because it ignores `released: true`. This must be fixed to provide the required explicit released state.
2. Reconciliation has no kernel-lock acquisition check; it relies on PID/process classification rather than directly verifying `flock` or `LockFileEx` ownership.
3. Windows process termination verification is not fail-closed for failed `OpenProcess` calls and does not verify `TerminateProcess` return values.
4. `psutil` termination is not fully verified after `kill()` and does not wait/verify every descendant.
5. The synthetic-only commit path uses overwriting `os.replace`; although not scientific, it does not satisfy the general no-overwrite commit requirement.
6. No Windows runtime or real crash/reboot process was available in this Linux environment. Windows behavior is source-inspected and synthetic-test-categorized only.
7. Strict split and seed validation limitations remain as explicitly documented in the strict validator.

## 13. Final verdict

**FAIL**

The primary remediation fixes are present: lock release no longer unlinks, real-data publication uses native no-replace operations, and strict validation remains authoritative. However, the independent audit found unresolved required behavior:

- Released lock records are not correctly reconciled.
- Windows process handle/termination failure does not consistently fail closed.
- `psutil` process-tree termination is not fully verified after kill.
- The synthetic commit caller still uses an overwriting primitive.

Successful synthetic tests are evidence of common paths, not evidence that these source-level requirements are fully met. Therefore, this audit does not authorize Phase 7 or the 40-unit experiment.
