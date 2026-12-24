# Phase 3.7 Final Verification Report

| Requirement | Status | Evidence | Remaining issue |
|---|---|---|---|
| 300-request scheduler | VERIFIED | `request_batches()` and optimizer execution tests cover 300, partial 25-request remainder, invalid budgets/population, cache accounting, and no overrun. | Confirmed only in synthetic mocked/counting and RF fixtures. |
| All eight method paths | PARTIALLY VERIFIED | Synthetic protocol dispatch tests emit ALL, MI, BPSO, BGWO, BGA, MI+BPSO, MI+BGWO, MI+BGA. | Full fold/run/eligibility/invocation evidence and all-method request accounting need completion. |
| Split manifests | NOT VERIFIED | Split helpers exist and partition fingerprint test exists. | No complete manifest for every outer/inner/fitness partition role and row identity. |
| Partition hashes | PARTIALLY VERIFIED | `partition_fingerprint()` is stable for reordering and differs for different index sets. | No demonstrated exact runner-partition manifest/hash correspondence across all roles. |
| Outer-test access guards | PARTIALLY VERIFIED | Outer-test corruption tests show selections are unchanged. | No explicit guarded object/access-order mechanism proves prohibited outer-test access at every stage. |
| Primary reporting | PARTIALLY VERIFIED | Analysis loads completed primary units and generates main performance/stability tables. | Complete all-method/dataset and insufficient/missing-unit warnings require stronger evidence. |
| Sensitivity reporting | PARTIALLY VERIFIED | Analysis has sensitivity-alpha aggregation. | Complete 0.90/0.98 separation and failure/incomplete handling evidence is incomplete. |
| Failure/incomplete handling | PARTIALLY VERIFIED | Runner writes failed unit records and analysis has protocol completion reporting. | Structured/complete failed/incomplete/missing tests and reporting need completion. |
| Cleveland official source handling | BLOCKED | Workspace contains only an alternate Heart_disease CSV and clearly labeled offline official-schema-shaped fixtures. No official `processed.cleveland.data`/archive found locally. | Official source acquisition and clear real-data failure behavior require source/authorization. |
| RF configuration consistency | REQUIRES USER DECISION | Protocol/configuration documents fitness RF=50 and inner/final RF=300. | Fitness objective versus 300-tree final model mismatch and implications require explicit methodological approval. |
| Full automated test suite | VERIFIED | `49 passed, 0 failed, 3 warnings` from `python -m pytest -p no:cacheprovider -q` in 315.17 s. | Warnings and synthetic/network limits remain explicitly reported. |

## RF mismatch assessment

- Fitness RF: 50 trees.
- Inner-validation RF: 300 trees.
- Final RF: 300 trees.

The fitness model is a surrogate for ranking feature subsets, while inner/final models evaluate or deliver estimates with a different computational setup. Whether this is defensible depends on whether tree count is treated as fixed nuisance implementation detail or as part of the learned model protocol. The 50-tree fitness can be rank-correlated yet not exactly predictive of 300-tree performance, creating a possible objective/procedure mismatch.

Consistent alternatives include:

1. retain 50-tree fitness and use 50-tree inner/final RF for a fully consistent model, or
2. use 300-tree RF for fitness/inner/final, or
3. retain the mismatch only with explicit sensitivity evidence and methodological approval.

The second alternative increases fitness classifier cost approximately 300/50 = 6x for the fitness RF component. Files potentially requiring change include `configs/protocol_config.yaml`, `protocol_v1.md`, `src/evaluation/nested_cv.py`, `src/feature_selection/fitness.py`, `experiments/run_experiments.py`, and their tests/reports.

**This is a methodological decision. No unapproved change was made.**

## Final readiness verdict

**NOT READY**

Critical split-manifest, access-guard, reporting/failure, official-source, and methodology issues remain. No full real-data research experiment or optimizer benchmark was run.
