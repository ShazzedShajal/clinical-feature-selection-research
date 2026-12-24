# Phase 3.13 Final Verification Report

| Critical requirement | Status | Evidence | Remaining issue |
|---|---|---|---|
| Real-data integrated eight-method smoke | FULLY VERIFIED | Both real-data units completed all eight methods through `run_outer_fold_protocol()`; evidence JSON. | Reduced diagnostic configuration, not full research execution. |
| Diabetes 520 rows/group separation | FULLY VERIFIED | Smoke loaded 520 rows; outer split train/test groups overlap = 0 and manifests reported zero overlap. | Only one diagnostic outer split. |
| Cleveland source/checksum/splitting | FULLY VERIFIED | Local loader/checksum used; stratified diagnostic split completed. | Independent official provenance remains unconfirmed. |
| RF 300/300/300 | FULLY VERIFIED | Smoke evidence records 300/300/300 and actual protocol final RF 300. | Full 300-request run not executed. |
| Optimizer accounting | FULLY VERIFIED | Diagnostic evidence records requests, unique evaluations and cache hits. | Diagnostic budget 6, not approved 300. |
| Outer-test finalization/protection | FULLY VERIFIED | Vault evidence is authorized/materialized exactly once after finalization. | Controlled and smoke integration only. |
| Complete protocol/research evidence | PARTIALLY VERIFIED | Split, MI, selection and accounting evidence exists for smoke units. | Full 5x2, 3/3/3, 300-request evidence is not run. |
| Full suite | VERIFIED | 56 passed, 0 failed, 3 warnings in 161.12 s. | Three synthetic small-fold warnings remain. |

## Smoke results

- Diabetes: complete, 399 train / 121 test, 88.19 s.
- Cleveland: complete, 244 train / 59 test, 91.37 s.
- Both units: all eight methods.

## Final verdict

**NOT READY**

The minimal real-data smoke establishes integrated runner execution, but full
research protocol evidence remains incomplete. No full research experiment was
run.
