# Phase 7I - Read-Only Pilot Result Provenance Forensic Audit

## 1. Executive summary

The Phase 7H Diabetes pilot is a **source serialization defect confirmed** case.

- The pipeline executed and preserved an outer-test result containing all eight approved methods, predictions, selections, outer train/test indices, nested split manifests, optimizer-run records, and OuterTestVault evidence.
- Strict isolated-pilot validation failed only because the serialized result omitted three top-level provenance fields:
  - `dataset_provenance`
  - `config_fingerprint`
  - `seed_provenance`
- The implementation that assembles these fields for the normal execution path does exist, but the isolated pilot wrapper calls `run_outer_fold_protocol()` and adds only `experiment`, `complete`, `config`, and `finished_at` to the result. It does not add the three fields.
- After strict validation failed, the isolated pilot wrapper rewrote the result with `status="failed"`, `complete=false`, and an error/validation object. It did not remove or replace the scientific metric/prediction/selection content.
- Original immutable artifacts independently support the dataset, executable, configuration identity, seed scheme/base/derived seeds, and split partitions. Subject to the limitations stated below, a future metadata-only repair is theoretically justifiable.
- This result is not scientifically accepted or production-ready, and no remaining unit is authorized.

## 2. Audit scope and read-only guarantees

The audit covered the exact isolated pilot directory:

`experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226`

Methods used were read-only JSON/line-log inspection, hashing, timestamp inspection, and deterministic in-memory JSON/accounting checks. No experiment, unit, optimizer, model training, outer-fold evaluation, or outer-test evaluation was executed.

No pilot artifact or source file was modified. No report was overwritten. The only file created by this audit is this report.

The original r0/f0 result was already exposed by the Phase 7H outer-test evaluation and must not be reused as an untouched test set.

## 3. Artifact inventory

All timestamps below are UTC from filesystem metadata. The Phase 7H report timestamps are local timestamps without explicit UTC offset except the separate resource section, which is marked `+06:00`.

| Artifact | Size | Creation (UTC) | Modification (UTC) | SHA-256 |
|---|---:|---|---|---|
| `experiments/pilot_runs/authorized_phase7h_diabetes_r0_f0_20261226/PILOT_REPORT.json` | 2,720 bytes | 2026-12-25T23:01:12.1056232Z | 2026-12-25T23:01:12.1056232Z | `71641af6d7f62bc91b7e3aa7b0eb3951cf4100c12d1713492586b12615f2f49e` |
| `.../pilot_config.json` | 1,312 bytes | 2026-12-25T18:37:18.7862057Z | 2026-12-25T18:37:18.7872000Z | `f915337065e2ae0a703146994373cd8b808f333f3bdebd5cf02983913025b4f5` |
| `.../runtime_diagnostics.json` | 360 bytes | 2026-12-25T23:01:11.0043108Z | 2026-12-25T23:01:11.0059931Z | `40a69690ec1120efe5fe2626891da9914dd546df87462723bb84effe9c42480c` |
| `.../progress.jsonl` | 7,034 bytes | 2026-12-25T18:37:18.7772006Z | 2026-12-25T23:01:11.0103165Z | `e6e5e68710287c99315aa1ff5a46f6672b43dec25a81d25a6300991976502832` |
| `.../rss_samples.jsonl` | 3,907,009 bytes | 2026-12-25T18:37:18.7792008Z | 2026-12-25T23:01:11.5899135Z | `6358a4925ddf37aec250048be57ad6817d650431158623d2bdd24aff21784f33` |
| `.../results_raw/primary/early_diabetes_uci_529/r0_f0.json` | 2,019,029 bytes | 2026-12-25T23:01:11.9924581Z | 2026-12-25T23:01:12.2008039Z | `d95307818128d0f40aca7a9275141ab6f68b8443bd1fa106c2a5ace9bcb28943` |
| `data/raw/Diabetes/diabetes_data_upload.csv` | 34,682 bytes | 2026-12-21T11:21:47.0378416Z | 2023-05-22T09:20:26.0000000Z | `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137` |
| `experiments/run_experiments.py` | 91,120 bytes | 2026-12-21T07:50:00.0000000Z | 2026-12-25T18:01:47.8784991Z | `2d9f3f97b569ea81ea63bdfaa07f5259ee6aa1e28535b389be5544b2dec0510f` |
| `src/validation/provenance.py` | 4,882 bytes | 2026-12-25T11:38:35.0188521Z | 2026-12-25T11:40:20.9611464Z | `74665f973629e394cff7529a636d1b43d318e65ab3e163949253c1e4c9673f68` |
| `src/validation/strict_unit_validator.py` | 19,427 bytes | Not separately recorded in the artifact inventory pass | 2026-12-25T11:40:29.9124196Z | `eba33b9023928bacec9ad73681d31f1998a61fa79d25503ef25175ba6fb75a51` |

The reported SHA-256 values above for the implementation and validator are the actual values observed during this read-only audit.

No lifecycle record or lock record was found under the pilot directory, and no worker log or separate execution manifest was present beyond the files inventoried above.

## 4. Provenance serialization trace

### Provenance generation

`src/validation/provenance.py` generates:

- `dataset_provenance()` at lines 72-103.
- `configuration_fingerprint()` at lines 54-55.
- `build_seed_provenance()` at lines 108-148.
- `partition_fingerprint()` at lines 105-106.

The strict schema is in `src/validation/strict_unit_validator.py`:

- Dataset field: `dataset_provenance`, lines 152-181.
- Configuration field: `config_fingerprint`, lines 183-189.
- Seed field: `seed_provenance`, lines 191-241.
- Split field: `split_manifests`, lines 243-279.
- Metrics and optimizer accounting: lines 281-333.
- OuterTestVault: lines 355-363.

### Normal runner serialization

The normal execution path in `experiments/run_experiments.py` imports `dataset_provenance`, `configuration_fingerprint`, and `build_seed_provenance` at lines 48-52.

At lines 276-288 it derives seed provenance and then calls `res.update(...)`, supplying:

- `experiment`
- `complete=True`
- `config`
- `config_fingerprint`
- `dataset_provenance`
- `seed_provenance`
- `finished_at`

This is the expected serialization pattern.

### Isolated pilot defect

The isolated pilot wrapper is `run_production_pilot()` in `experiments/run_experiments.py`, lines 1291-1475.

After `_run_protocol_with_timeout()` returns, it calls `result.update(...)` at lines 1437-1441. That update adds `experiment`, `complete`, `config`, and `finished_at`, but **does not add** `config_fingerprint`, `dataset_provenance`, or `seed_provenance`.

The isolated pilot then validates the result at lines 1445-1469. The result is committed to r0/f0.json and after failure is rewritten with `status="failed"`, `complete=false`, `error`, and `strict_validation`, but the three missing top-level fields are not generated or inserted.

### Root-cause conclusion

This is a **source serialization defect**, not a schema mismatch:

- The strict validator and the isolated payload use the same field names in the implementation.
- The normal runner does generate the fields and passes them to `res.update()`.
- The isolated runner omitted the equivalent additions.
- The pilot report already contains several provenance values, but strict validation reads only the result payload.

The defect is in isolated-pilot result assembly, not in the provenance-generation helpers.

## 5. Dataset, configuration, executable, seed, and split evidence

### A. Dataset provenance

Verified:

- Dataset identifier: `early_diabetes_uci_529`
- Exact raw path: `data/raw/Diabetes/diabetes_data_upload.csv`
- Actual file size: 34,682 bytes
- Actual SHA-256:
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`

This matches the approved Phase 6B identity and the expected Diabetes SHA-256.

The result's runtime instrumentation and the isolated pilot report both independently record the same dataset hash.

### B. Configuration provenance

The isolated `pilot_config.json` and `PILOT_REPORT.json` record:

- Local `config_hash`: `d33ae357a260c1e3482f0e37a4fbbad0fa5b6dc1ae1d1ddba7505d9f80a21250`
- Production/config protocol hash: `4474b8ce799ce9ad341281ba592c4273a3419fff931001105bf1c4a635502ce6`

The `config` object in the result and pilot configuration shows the exact approved values: population 20, budget 300, three optimizer runs, fitness CV 3, inner CV 3, RF trees 300/300/300, `n_jobs=1`, `exact_fit_cache=false`, and alpha 0.95.

The production configuration hash is embedded in both the pilot report and the result runtime instrumentation. Thus the evidence supports that the fingerprint belongs to the configuration/protocol used, not merely a current unrelated file.

### C. Executable provenance

The executable path and hash are independently supported by:

- `pilot_config.json`
- `PILOT_REPORT.json`
- r0/f0 runtime instrumentation worker record

All identify:

- Python executable: `C:\Users\Shajal\AppData\Local\Programs\Python\Python312\python.exe`
- SHA-256: `737a7e3b71e3578f8432acc7dd88c452e593622c544bc13da4789d69c63da5ae`

### D. Seed provenance

Verified fields and records:

- Global seed: 2026
- Outer seed: 2026
- Scheme: `crc32_pipe_join_v1`
- Inner seed: `1391782161`
- MI seed: `1780621941`

The runtime seed-information record contains the inner seed, MI seed, fitness seeds, outer optimizer seeds, and final-model seed values. All 18 serialized optimizer records were checked against the deterministic `crc32_pipe_join_v1` derivation for their method/run inputs; no mismatch was found.

The available evidence is sufficient to verify the recorded inner, MI, fitness, outer-optimizer, and final-model derived seed values. The strict validator itself notes that stage-specific seed inputs not recorded by the implementation cannot be reconstructed; in this pilot, no contradiction is present in the available records.

### E. Split provenance

The raw dataframe has 520 rows. The serialized outer partition contains:

- 399 train indices
- 121 test indices
- No duplicate indices
- No overlap
- Complete coverage of all 520 dataframe positions
- Matching outer split manifest train/test arrays
- Matching train and validation partition hashes

The result contains exactly:

- 1 outer-test manifest
- 3 inner manifests
- 9 fitness manifests
- 3 outer-fitness manifests
- 16 manifest rows total

A read-only verification found no mismatch between every stored train/validation partition fingerprint and the partition values. The manifest structure is complete for the strict validator's inner/fitness requirements.

The dataset name contains `529`, but the raw dataframe loaded by `load_dataset()` is 520 rows. This is consistent with the actual CSV and with the observed 399+121 partition, not evidence of a missing split row.

## 6. Scientific result integrity

The serialized result is structurally intact at the scientific level:

- 8 approved methods present:
  `ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA`
- 8 metric records
- Required metrics present: MCC, F1, sensitivity, specificity, precision, ROC-AUC, average precision
- 8 prediction records
- 8 selection records
- 18 optimizer-run records: 3 runs for each of BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, and MI+BGA
- Outer and nested indices/manifests present
- Selected-feature accounting is present in metric and selection records

The metric table reported in the Phase 7H report is consistent with the metric records that remain in r0/f0.json.

The wrapper's failure rewrite changed only top-level status/completion/error fields and did not replace the metric, prediction, selection, split, or optimizer arrays. Scientific values remain in the original payload.

## 7. OuterTestVault exposure findings

The original result records:

- `authorized=true`
- `materialized=true`
- `materialization_count=1`
- `finalization_status="complete"`

The progress log records final-model fitting and protected outer-test evaluation as completed. Runtime instrumentation records `result_serialization` as the final durable stage.

This evidence confirms that the outer test was already materialized and evaluated during Phase 7H. It must be treated as exposed and must not be reused as an untouched test set.

## 8. Candidate accounting reconciliation

The aggregate runtime diagnostics report:

- Candidate requests: 22,500
- Unique evaluations: 15,253
- Cache hits: 7,247
- Actual RF fits: 45,759
- Cumulative RF-fit time: 15,147.8692232 seconds
- Cache lookup time: 0.5003927 seconds
- Fitness aggregation time: 0.5093213 seconds
- Optimizer elapsed time: 11,495.4668776 seconds

The basic identity holds:

`22500 = 15253 + 7247`

The apparent `6 optimizer families x 3 runs x 300` arithmetic equals only 5,400 requests and is not the whole-pilot request count.

The original stage evidence reconciles 22,500 as:

- 54 inner optimizer contexts: `3 inner folds x 6 optimizer/hybrid families x 3 runs x 300 = 16,200`
- 18 outer-training optimizer rerun contexts: `6 optimizer/hybrid families x 3 runs x 300 = 5,400`
- 3 final selected optimizer rerun contexts: `3 x 300 = 900`
- Total: `16,200 + 5,400 + 900 = 22,500`

This difference is explained by original inner-fold and outer-training/final reruns, not assumed to be an accounting error.

The serialized inner-validation accounting contains 16,200 requests. The 18 optimizer-run result records sum to 5,400. The outer selected-rerun list contains 900. These values reconcile the aggregate.

## 9. Runtime timestamp reconciliation

Evidence boundaries:

- Phase 7H report start: `2026-12-26T00:37:18`
- Fold/progress completion: `2026-12-26T05:01:12`
- RSS first sample: `2026-12-26T00:37:19.179`
- RSS last/final sample: `2026-12-26T05:01:11.589`
- Final resource-sample timestamp: `2026-12-26T06:19:43.050+06:00`
- RSS sample count: 42,048

The RSS and progress timelines end with result serialization at approximately 05:01:11-12. The separate final resource sample occurs approximately 78 minutes 31 seconds later.

The original artifacts do not contain evidence identifying whether this later sample reflects post-run monitoring, delayed cleanup, report generation, or an external resource snapshot. No cause can be inferred from the artifacts.

## 10. Metadata-only repair feasibility

A future repair would add only top-level provenance and normalize top-level wrapper status/completion fields. It could preserve all scientific arrays.

Repair could be considered only if a future implementation:

- Preserves metrics, predictions, selections, outer indices, nested split manifests, optimizer records, and OuterTestVault evidence byte-for-value.
- Adds the exact independently supported dataset provenance.
- Adds the exact canonical configuration fingerprint.
- Adds the exact seed provenance and derived seed records.
- Adds no new predictions or metrics.
- Does not rerun or reevaluate the outer fold.
- Retains original result identity.

The immutable evidence presently supports every essential fact:

- Dataset identifier/path/size/hash
- Exact pilot configuration fields
- Canonical configuration fingerprint identity
- Executable path/hash
- Base/global/outer seeds
- Inner/MI/fitness/final/outer-optimizer derived seed values
- Split manifests and partition hashes
- Scientific arrays and OuterTestVault materialization evidence

Therefore metadata-only repair is **theoretically justified** only as a future operation, because the evidence is independently present and no scientific recalculation is required.

It is not performed here. The repair is not evidence that the unit becomes scientifically accepted or reusable merely by passing strict validation.

## 11. Exact unresolved limitations

1. The only new file created by this audit is this report.
2. No independent worker log or lifecycle record was found.
3. The artifact timestamps do not explain the 78-minute resource-sample gap.
4. The strict validator limitation remains: stage-specific seed inputs not recorded by the implementation cannot be reconstructed; however, no contradiction was found in the available seed evidence.
5. The result payload status and completion fields were rewritten after failure. The original pre-rewrite payload state cannot be recovered from a second immutable copy; the nested result itself and PILOT_REPORT/progress evidence establish that scientific execution reached completion.
6. The outer test is already exposed and cannot be treated as untouched for later reuse.

## 12. Recommended next step

Do not authorize or execute the remaining 39 units.

The appropriate next step is an implementation-and-validation remediation process for the isolated pilot runner:

- Correct result assembly so the three top-level provenance fields are serialized by the isolated runner.
- Rebuild or validate strict isolated-pilot handling using synthetic or newly isolated data without touching this exposed pilot.
- Do not modify or repopulate r0/f0.json for this Phase 7H pilot.
- If a metadata-only repair is later considered, require a separate immutable provenance snapshot and strict validator pass while preserving every original scientific value and outer-test exposure record.

## 13. Final verdict

`SOURCE_SERIALIZATION_DEFECT_CONFIRMED`

The defect is confirmed because the isolated pilot assembly omits the provenance fields that the normal execution path adds, while the result and external reports independently preserve the underlying evidence.
