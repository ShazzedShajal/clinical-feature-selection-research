# Three-Colab Concurrency Audit Report

## Executive verdict

The repository is **READY_WITH_ISOLATED_STAGING_ONLY**. It is not
`THREE_COLAB_READY` because independent Google Drive cross-runtime behavior
has not been executed and distributed locking semantics remain unverified.

The original unit-lock mechanism is **UNSAFE/UNVERIFIED** as a cross-runtime
distributed lock. It must not be used to coordinate separate Colab runtimes.

## Concurrent resources

| Resource/component | Behavior | Race/impact | Existing prevention |
|---|---|---|---|
| `experiments/results_raw/**.json` | Multiple runtimes can write the same canonical unit | Overwrite, duplicate work, provenance mismatch | Local unit lock only; no distributed guarantee |
| `experiments/experiment_manifest.csv` | Runtimes append CSV rows | Interleaved/corrupt rows or duplicate accounting | None across runtimes |
| `experiments/locks/**.lock` | Lock file plus OS handle | PID identity is local; `fcntl`/`flock` and local handles do not coordinate independent machines | Local fail-safe tests only |
| `experiments/lifecycle/**.json` | Atomic lifecycle writes and heartbeat updates | Stale/inconsistent ownership evidence across runtimes | Local PID/lifecycle checks only |
| `experiments/logs/**` | Unit logs/progress/resources | Same-unit shared writes or conflicting diagnostics | Unit lock only |
| `experiments/configs/**.json` | Hash-named config snapshots | Normally no conflicting content, but shared canonical state | Protocol validation |
| Reconciliation/report | Reads canonical results and writes report | Concurrent reconciliation can observe active execution | Operationally reconcile only after workers finish |
| Manifest/selection | Runtimes independently rebuild units | Duplicate execution or duplicate claims | Local unit lock only |
| Temporary files | UUID temp names | No normal name collision, orphan detection exists | Local UUID/strict validation |

## Google Drive/FUSE assessment

- **Acquisition:** `O_EXCL`, OS handles, `flock`, `LockFileEx`, and
  `os.replace()` are not established as distributed atomic transactions on
  Google Drive FUSE.
- **Ownership:** A local PID or local OS handle is not portable ownership
  evidence for a process in another runtime.
- **Stale recovery:** Safe enough for verified local dead-PID tests only.
- **Heartbeat:** Durable local lifecycle evidence, not a distributed lease.
- **Disconnection:** Abrupt disconnect and stale-lock semantics across
  accounts are unverified.
- **Partial writes:** UUID temporary files are not accepted as completed;
  strict unit validation is required.
- **Manifest/reconciliation:** Shared canonical manifest/reconciliation writes
  are unsuitable for active concurrent runtimes.
- **Output collisions:** Isolated staging prevents them only when assignments
  are disjoint and merge is offline.
- **Cross-account permissions:** Not assumed. The shared folder must be mounted
  read/write by all accounts, or staging must be on account-owned storage.

## Safe remediation

- Canonical manifest remains read-only during execution.
- Workers receive disjoint assignment CSVs.
- Worker `1/2/3` use separate staging directories with separate results, logs,
  lifecycle, locks, and worker manifest.
- Workers never modify canonical result JSON or reconcile globally.
- Merge runs only after all workers finish.
- Merge validates strict identity, provenance, configuration, dataset,
  seed/split evidence, and no-replace collision behavior.
- Merge rejects duplicate/conflicting staged identities.

Code evidence:

- Lock implementation: `src/execution/crash_safe.py`
- Runner lifecycle/result logic: `experiments/run_experiments.py`
- Strict validation: `src/validation/strict_unit_validator.py`
- Isolated staging/merge: `src/execution/parallel_staging.py`

## Limitation

Deterministic tests prove local concurrency and merge behavior. They do **not**
simulate or prove actual Google Drive distributed-lock safety.
