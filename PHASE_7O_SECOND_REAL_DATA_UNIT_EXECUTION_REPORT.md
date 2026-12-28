# Phase 7O - Authorized Second Real-Data Unit Execution Report

## Classification

**BLOCKED_PREFLIGHT**

No scientific computation was started. The unit was not retried because available RAM remained below the mandatory 1.5 GiB safety threshold.

## 1. Exact unit identity

- Experiment: `primary`
- Dataset: `early_diabetes_uci_529`
- Repeat: `0`
- Outer fold: `2`
- Alpha: `0.95`
- Canonical output: `experiments/results_raw/primary/early_diabetes_uci_529/r0_f2.json`
- Unit timeout: `300` minutes, as explicitly authorized and supported by the existing launcher

## 2. Execution timestamps

- Preflight start: `2026-12-26T13:20:23+06:00`
- Final preflight measurement: `2026-12-26T13:22:16+06:00`
- Scientific computation start: not started
- Scientific computation end: not started
- Total runtime: `0` seconds

## 3. Source and working tree

- Source commit: `738c9b368396f1de124cf773539d938219167077`
- Working tree at preflight: clean; `git status --short` returned no output
- Final working tree: one untracked report file, `PHASE_7O_SECOND_REAL_DATA_UNIT_EXECUTION_REPORT.md`
- Working-tree changes to source/protocol: none
- No source or protocol file was changed for this execution.

## 4. Fingerprints and identity evidence

- Diabetes dataset SHA-256: `7889D9D0BEB7DD1CCC58DA99F72763F16AFB259B5DBBAA086F8195366FF66137`
- Protocol/configuration SHA-256: `4474B8CE799CE9AD341281BA592C4273A3419FFF931001105BF1C4A635502CE6`
- Expected-unit manifest SHA-256: `63D5F90FBF3BAA1203AEA8DB0B5CD130471ED98CD8FCC958DFC24C5A0B4601C4`
- Effective approved configuration fingerprint reported by Phase 7N: `9178ebaba9789ba3ed6f53ed2f70282ec1cf4e49830101617474b0ae7ba8b1cc`
- Seed: `2026`
- Approved manifest row: `primary,early_diabetes_uci_529,0,2,0.95`

The official `--validate-config` check passed and returned `"validated": true` with the approved production protocol:

- Outer CV: 5 folds x 2 repeats
- Inner CV: 3 folds
- Fitness CV: 3 folds
- Population: 20
- Candidate budget: 300
- Optimizer runs: 3
- Fitness/inner/final RF trees: 300/300/300
- Alpha: `0.95`
- Optimizers: BPSO, BGWO, BGA
- `exact_fit_cache`: `false`
- Production `n_jobs`: `1`

## 5. Preflight resource measurements

| Measurement | Value |
|---|---:|
| Total RAM | 7.856 GiB |
| Initial available RAM | 1.229 GiB |
| Later/updated available RAM | 1.102 GiB |
| Initial memory utilization | 84.4% |
| Final memory utilization | 86.0% |
| CPU utilization | 41% |
| C: free disk | 77.17 GiB |
| E: free disk | 181.76 GiB |
| F: free disk | 236.24 GiB |
| G: free disk | 0.04 GiB |

Minimum available RAM observed during preflight: `1.102 GiB`.

The mandatory minimum was `1.5 GiB`. Therefore this run is blocked by resource preflight. The protocol was not changed or reduced.

## 6. Previous attempt and lifecycle state

The target lifecycle is terminal:

- Lifecycle state: `TIMEOUT`
- Attempt identity: `11319720db524b2292166e4c4f74254c`
- Worker PID: `16760`
- Lock owner PID: `13680`
- Start: `2026-12-26T04:06:17+00:00`
- End: `2026-12-26T06:27:51+00:00`
- Runtime: `6600.659` seconds
- Lock status: released
- Release time: `2026-12-26T06:27:51+00:00`
- Canonical target result: absent

The worker PID and lock owner PID are not live. No Python or PythonW process was found during preflight.

## 7. Protected artifact and lock checks

- Phase 7H exposed fold-0 artifact remains present and untouched:
  - `experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/results_raw/primary/early_diabetes_uci_529/r0_f0.json`
  - SHA-256: `D95307818128D0F40ACA7A9275141AB6F68B8443BD1FA106C2A5ACE9BCB28943`
- The unrelated malformed sensitivity lock remains present and untouched:
  - `experiments/locks/sens_alpha__early_diabetes_uci_529__r0__f0__a090.lock`
- The target lock is released and contains `"released": true`.
- No target canonical result exists.
- No target Python process exists.
- No active target unit or stale target lock was found that could compromise a run.

## 8. Phase 7N remediation verification

Verified in the current source:

- 300-minute default timeout
- unit-specific progress JSONL path
- unit-specific resource telemetry JSONL path
- runtime diagnostics JSON path
- periodic resource supervision
- durable diagnostics integration
- Windows process isolation support
- strict validation and lifecycle locking remain in the normal production path

## 9. Scientific completion evidence

Because execution was blocked before launch:

- All eight methods: not started
- Candidate requests: `not started`
- Unique evaluations: `not started`
- Cache hits: `not started`
- Actual RF fits: `not started`
- Per-stage timing: unavailable
- Peak worker/descendant RSS: unavailable
- Minimum available RAM: preflight `1.102 GiB`
- Last completed execution stage: no fresh execution stage
- Strict result validation: not applicable; no canonical result exists
- Lifecycle: remained previous `TIMEOUT` state
- Lock: remained released

## 10. Strict validator output

- Approved configuration validator: **passed**
- Canonical unit validator: **not run**
- Reason: mandatory RAM preflight failed before the production launcher was invoked
- Canonical result strict verdict: **not applicable**

## 11. Warnings and limitations

- Available RAM was below 1.5 GiB throughout the final resource measurements.
- The previous target lifecycle was already terminal and its lock was released.
- This report does not claim scientific success.
- No partial or diagnostic result is presented as scientific evidence.
- No real-data unit was executed and no protocol parameter was changed.
