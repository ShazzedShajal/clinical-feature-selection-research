# Three-Colab Assignment Summary

## Eligibility

The 40-unit canonical manifest was filtered using the documented
`FOLD0_OUTER_TEST_INTEGRITY_POLICY.md`. Excluded are:

- `primary / early_diabetes_uci_529 / repeat 0 / fold 0 / alpha 0.95`
- `sens_alpha / early_diabetes_uci_529 / repeat 0 / fold 0 / alpha 0.90`
- `sens_alpha / early_diabetes_uci_529 / repeat 0 / fold 0 / alpha 0.98`

Eligible confirmatory units: **37**.

## Assignment hashes

| Worker | Units | SHA-256 |
|---|---:|---|
| `worker_1_units.csv` | 13 | `f95e743a7168c0e9d248e05dd8ebf167951d08090db6b4d576cab5104117fff0` |
| `worker_2_units.csv` | 12 | `b0fbb23cbe517d4f6aa2593bf706fbc84f6e77af70bafc63d19a0427aad67ff0` |
| `worker_3_units.csv` | 12 | `a584ec50023f03fbfb8f914737f5108d2126d34a571b154cd8dc897a73f5a67d` |

## Counts

| Worker | Primary | Sensitivity | Diabetes | Cleveland | Alpha 0.90 | 0.95 | 0.98 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Worker 1 | 7 | 6 | 5 | 8 | 3 | 7 | 3 |
| Worker 2 | 6 | 6 | 6 | 6 | 4 | 6 | 2 |
| Worker 3 | 6 | 6 | 6 | 6 | 2 | 6 | 4 |

## Repeat counts

| Worker | Repeat 0 | Repeat 1 |
|---|---:|---:|
| Worker 1 | 10 | 3 |
| Worker 2 | 9 | 3 |
| Worker 3 | 8 | 4 |

## Fold counts

| Worker | Fold 0 | Fold 1 | Fold 2 | Fold 3 | Fold 4 |
|---|---:|---:|---:|---:|---:|
| Worker 1 | 2 | 3 | 2 | 3 | 3 |
| Worker 2 | 1 | 3 | 3 | 2 | 3 |
| Worker 3 | 2 | 2 | 3 | 3 | 2 |

The Fold-0 entries are independent eligible Cleveland units or non-Diabetes
units. No assigned Diabetes repeat-0/fold-0 identity is present.
