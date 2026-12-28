# Matched Training-Only Random Forest Pilot

This pilot read only saved outer-training rows. No outer-test observations or labels were parsed, evaluated, or used.

## Historical pilot audit

| Archived pilot | Preprocessing | 50 trees F1 | 100 trees F1 | 150 trees F1 |
|---|---|---:|---:|---:|
| original ordinal | ordinal (per handover) | 0.9337 | 0.9429 | 0.9222 |
| production preprocessing aligned | src.preprocessing.fold_safe.fit_transform_fold | 0.9491 | 0.9355 | 0.9342 |

The archived reports omit split fingerprints and exact seed provenance; their historical partition identity cannot be verified. The documented preprocessing difference is ordinal encoding versus fold-safe one-hot encoding, but additional split/seed differences cannot be ruled out.

## Matched pilot results

Validation: 3 seeds (2026, 2027, 2028), two group-stratified folds per seed. Each candidate uses exactly the same fold partitions and the same model seed within each seed run.

| Trees | F1 mean (SD) | Accuracy mean (SD) | Precision mean (SD) | Recall mean (SD) | ROC-AUC mean (SD) | Runtime s mean (SD) |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 0.9274 (0.0067) | 0.9039 (0.0090) | 0.9159 (0.0086) | 0.9412 (0.0121) | 0.9607 (0.0017) | 0.776 (0.006) |
| 100 | 0.9296 (0.0123) | 0.9070 (0.0154) | 0.9200 (0.0045) | 0.9414 (0.0191) | 0.9612 (0.0049) | 1.409 (0.300) |
| 150 | 0.9308 (0.0140) | 0.9087 (0.0180) | 0.9232 (0.0100) | 0.9403 (0.0167) | 0.9633 (0.0049) | 2.017 (0.109) |

Seed-level F1 winners: [150, 50, 100]. Best-to-worst candidate mean-F1 range: 0.0034. Three pilot seeds are descriptive evidence only; no statistical significance is claimed.

Recommendation under the predeclared compactness tie-break (smallest candidate within 0.005 of best mean F1): **50 trees**. This is not a protocol change; the main configuration remains untouched and the result is not locked.

Runtime covers preprocessing, fitting, and prediction for both validation folds per seed. Wall time is hardware-dependent.

JSON report: `C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research\experiments\pilot_runs\rf_matched_pilot_20261227T210110Z\PILOT_REPORT.json`  
Markdown report: `C:\Users\Shajal\Projects and researchs\Clinical_Feature_Selection_Research\experiments\pilot_runs\rf_matched_pilot_20261227T210110Z\PILOT_REPORT.md`
