# Matched Training-Only Random Forest Pilot

This pilot read only saved outer-training rows. No outer-test observations or labels were parsed, evaluated, or used.

## Historical pilot audit

| Archived pilot | Preprocessing | 50 trees F1 | 100 trees F1 | 150 trees F1 |
|---|---|---:|---:|---:|
| original ordinal | ordinal (per handover) | 0.9337 | 0.9429 | 0.9222 |
| production preprocessing aligned | src.preprocessing.fold_safe.fit_transform_fold | 0.9491 | 0.9355 | 0.9342 |

The available aligned source/configuration reproduces every saved aligned fold metric exactly using seed 2026, strongly confirming that its folds match this pilot's seed-2026 partitions. Its original JSON still omits split fingerprints. The original ordinal report does not record target mapping, F1 implementation/aggregation, prediction threshold, RF parameters, exact seed provenance, or split identifiers, so it cannot be matched to either partition. The documented preprocessing difference is ordinal encoding versus fold-safe one-hot encoding, but additional split/seed differences cannot be ruled out. The original source snapshot is absent. The available aligned runner maps Positive to 1 and Negative to 0, uses a 0.5 probability threshold, averages fold-level F1 (zero_division=0), and sets RF random_state to pilot_seed + tree_count. It constructs its outer split from full X/y; it does not train on the outer test rows, but does access them while creating that split.

## Matched pilot results

Validation: 3 seeds (2026, 2027, 2028), two group-stratified folds per seed. Each candidate uses exactly the same fold partitions and the same model seed within each seed run.

| Trees | F1 mean (SD) | Accuracy mean (SD) | Precision mean (SD) | Recall mean (SD) | ROC-AUC mean (SD) | Runtime s mean (SD) |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 0.9274 (0.0067) | 0.9039 (0.0090) | 0.9159 (0.0086) | 0.9412 (0.0121) | 0.9607 (0.0017) | 0.922 (0.084) |
| 100 | 0.9296 (0.0123) | 0.9070 (0.0154) | 0.9200 (0.0045) | 0.9414 (0.0191) | 0.9612 (0.0049) | 1.301 (0.064) |
| 150 | 0.9308 (0.0140) | 0.9087 (0.0180) | 0.9232 (0.0100) | 0.9403 (0.0167) | 0.9633 (0.0049) | 1.909 (0.116) |

Seed-level F1 winners: [150, 50, 100] (50: 1/3 seeds, 100: 1/3 seeds, 150: 1/3 seeds). Best-to-worst candidate mean-F1 range: 0.0034. Three pilot seeds are descriptive evidence only; no statistical significance is claimed.

Recommendation under the documented compactness tie-break (smallest candidate within 0.005 of best mean F1): **50 trees**. This is not a protocol change; the main configuration remains untouched at its confirmed 100-tree value and the pilot result is not locked.

The highest mean-F1 candidate is not a consistent winner across seeds. The observed candidate range is below each candidate's across-seed sample SD. This is not evidence of statistical significance; differences appear practically small for this protocol.

Runtime covers preprocessing, fitting, and prediction for both validation folds per seed. Wall time is hardware-dependent.

JSON report: `C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research\experiments\pilot_runs\rf_matched_pilot_20261227T211027Z\PILOT_REPORT.json`  
Markdown report: `C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research\experiments\pilot_runs\rf_matched_pilot_20261227T211027Z\PILOT_REPORT.md`
