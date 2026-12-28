# Colab 2 Safe Execution Plan

## Final verdict

**READY_FOR_COLAB2_EXECUTION**

This is a pre-execution plan only. Colab 1 remains untouched.

## Colab 1 protection

Colab 1 is running the following isolated production-pilot unit:

- Commit: `e24a7ecc825559530086a25bb75a0e873e5d53b3`
- Identity: `primary / early_diabetes_uci_529 / repeat 0 / fold 2 / alpha 0.95`
- Output: `experiments/pilot_runs/unit2_fresh_r0_f2_20261226_integrity_policy`

This identity appears in `worker_2_units.csv`. It is not assigned to Colab 2.

## Assignment

- Source: `experiments/expected_unit_manifest.csv`
- Integrity filter: `FOLD0_OUTER_TEST_INTEGRITY_POLICY.md`
- Colab 2 file: `colab2_units.csv`
- Assigned units: 36
- Primary units: 18
- Sensitivity units: 18
- Alpha counts: 18 at 0.95, 9 at 0.90, 9 at 0.98
- Assignment SHA-256:
  `1e8750d2e0c9ed94ff3f01302e0b2d3d4bcf8c8bea0c85c6321697a190b4e586`
- Exact repository commit for Colab 2:
  `80c18d47c5177d3d84d2866cfc8b35aefd09545e`

The 36 assignments exclude:

- Colab 1's running Unit 2.
- The three Diabetes repeat-0/fold-0 units held by the integrity policy.

No unit duplicates exist in `colab2_units.csv`. No eligible manifest unit is
missing except the one currently running in Colab 1.

## Isolation

Colab 2 must use a persistent folder owned by the Colab 2 Google account:

```text
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226
```

Do not use Colab 1's output directory,
`/content/drive/MyDrive/Clinical_Feature_Selection_Research/parallel_runs`,
the old shared parallel staging folder, or `experiments/results_raw/`.

The staging layout is:

```text
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2/results
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2/logs
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2/lifecycle
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2/locks
/content/drive/MyDrive/Colab2_ClinicalFeatureSelection_20261226/staging/worker_colab2/experiment_manifest.csv
```

## Uploaded inputs

Before execution, upload these three files into the fresh Colab 2 clone:

- `colab2_units.csv`
- `data/raw/Diabetes/diabetes_data_upload.csv`
- `data/raw/Heart_Disease/processed.cleveland.data`

Also upload these plan helpers from the local project:

- `scripts/verify_colab2_preflight.py`
- `scripts/backup_colab2_results.py`

Verify with `scripts/verify_colab2_preflight.py`:

- Repository commit: `80c18d47c5177d3d84d2866cfc8b35aefd09545e`
- Assignment SHA-256: `1e8750d2e0c9ed94ff3f01302e0b2d3d4bcf8c8bea0c85c6321697a190b4e586`
- Diabetes SHA-256: `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
- Cleveland SHA-256: `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`

## Execution boundary

Do not start execution until:

1. The exact commit is checked out.
2. The dataset hashes match.
3. `--validate-config` succeeds.
4. Assignment verification succeeds.
5. Both primary and sensitivity dry-runs report no data load and no experiment start.

Do not access OuterTestVault during planning or dry-run.

## Download workflow

After Colab 2 execution is complete:

1. Verify result files with the strict validator.
2. Create a persistent backup with `scripts/backup_colab2_results.py`.
3. Download the timestamped ZIP from the Colab 2-owned Drive backup folder.
4. Copy it into a dedicated local directory, for example:
   `results_downloads/colab2_20261226/`.
5. Never copy it over the Colab 1 pilot directory or any canonical result.

Do not merge or reconcile while Colab 1 or Colab 2 is running.

## Recovery

If Colab 2 disconnects:

1. Reconnect.
2. Remount the Colab 2-owned Drive folder and keep the staging folder intact.
3. Verify the same commit and assignment hash.
4. Re-run the primary command, then the sensitivity command against the same
   persistent staging root.
5. Valid staged files are skipped by the runner.
6. Do not delete partial or lifecycle artifacts unless a manual recovery issue is confirmed.
7. Create a fresh backup before making any manual changes.

## Unresolved risks

- Colab resource limits have not been empirically verified for all 36 units.
- Google Drive visibility and mount consistency remain account-dependent.
- Runtime termination may require re-running primary/sensitivity commands.
- Persistent staging backup does not replace strict validation or offline reconciliation.
- Colab 1 Unit 2 must remain isolated until its separate result is collected and strictly validated.
