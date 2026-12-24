# Phase 3.14 Final Verification Report

## Final verdict

**PARTIALLY VERIFIED**

Implementation and controlled integration are substantially verified, but
Phase 3.14 is not READY for full research execution because approved 5×2
300-request real-data units have not been run and Cleveland independent
official provenance remains unconfirmed.

## Verification summary

| Item | Status | Evidence |
|---|---|---|
| Approved config constructs | FULLY VERIFIED | `run_experiments.py --validate-config --exp primary` exited successfully |
| Targeted protocol tests | FULLY VERIFIED | 37 passed, 0 failed, 3 warnings |
| Full suite | FULLY VERIFIED | 56 passed, 0 failed, 3 warnings |
| Controlled real-data smoke | FULLY VERIFIED | Both datasets completed all eight methods; diagnostics remain reduced |
| Dataset integrity | FULLY VERIFIED locally | Diabetes 520×17; Cleveland raw local file checksum recorded |
| Full approved real-data experiment | NOT VERIFIED | Explicitly not authorized/run |
| Cleveland official provenance | NOT VERIFIED | Project loader records provenance as unconfirmed |

## Test and execution evidence

- Targeted: 37 passed, 0 failed, 3 warnings, 125.29 s.
- Full: 56 passed, 0 failed, 3 warnings, 125.56 s.
- Skipped: 0.
- Warnings: three corrected-resampled-t/Numpy degrees-of-freedom warnings in
  synthetic small-fold reporting tests.
- Real-data smoke: Diabetes runtime 112.97 s and Cleveland runtime 77.63 s
  in the existing diagnostic evidence; settings were reduced (not research).

## Dataset hashes

- Diabetes SHA-256:
  `7889d9d0beb7dd1ccc58da99f72763f16afb259b5dbbaa086f8195366ff66137`
- Cleveland processed file SHA-256:
  `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`

## Remaining blockers

- Full 5×2, 3/3, three-run, 300-request real-data execution.
- Primary and sensitivity alpha execution and reporting.
- Independent official Cleveland provenance/source authorization.
- Full experiment, optimizer benchmark, sensitivity and SHAP evidence.

No full experiment was started.
