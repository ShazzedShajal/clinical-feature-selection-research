# Three-Colab Concurrency Remediation Report

## Change summary

The runner now supports isolated per-worker staging for real-data execution.
It does not alter fold, repeat, candidate, optimizer, RF, CV, or alpha values.

Added:

- `src/execution/parallel_staging.py`
- Assignment manifest validation
- Worker-specific staging layout
- Offline strict merge
- Duplicate/conflict detection
- Worker, assignment, Git-commit, hostname, and runtime provenance in unit JSON
- `--worker-id`, `--units-file`, `--staging-root`, and `--merge-staging`

Canonical merge is no-replace: an existing canonical result is preserved unless
it is byte-identical to the staged result.

## Backward compatibility

Normal single-runtime execution remains available without staging flags.
Existing local unit locks, lifecycle files, strict validation, timeout cleanup,
and reconcile-only behavior remain unchanged.

## Recovery

Restart a worker with the same assignment and staging root. Rerun primary and
sensitivity commands:

- Existing valid staged unit JSON is skipped.
- Partial JSON/temp files are not accepted as completed units.
- A disconnected worker's local lock state is not used to coordinate another
  account; each worker has its own staging root and lock namespace.

After all workers finish, run the offline merge once from a single trusted
runtime. Then run reconciliation and strict validation.
