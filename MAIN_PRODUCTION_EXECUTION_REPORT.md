# MAIN_PRODUCTION_EXECUTION_REPORT

## Status

The main production execution was started only after Stage 1 preflight and then stopped safely after repeated Windows launcher failures.

- Git revision: `658cb89337a63ce907a377d1bb380206227b3d30`
- Working tree before execution: clean
- Manifest units: 40
- Exposed Phase 7H unit excluded: 1
- Eligible untouched units: 39
- Completed valid units: 0
- Failed or timed-out scientific units: 0 completed pipeline failures; the execution wrapper produced 113 failed launcher events
- Interrupted: execution was stopped by the operator after the launcher defect was identified
- Remaining eligible units: 39

No unit received a completed, strict-valid result.

## Execution blocker

The first direct-runner launcher loaded the runner under a dynamic module name. Under Windows multiprocessing spawn, `_protocol_worker` could not be pickled/imported, and the child process then attempted to bootstrap the launcher before `__main__`. This prevented the scientific pipeline from starting.

The launcher was stopped to avoid repeated futile attempts and possible evidence corruption. It was subsequently corrected with a normal runner module identity and spawn guard, but it was not used to execute or retry units after the stop.

Strict reconciliation identified one additional eligible-unit lock as manual recovery required:

- `sens_alpha / early_diabetes_uci_529 / repeat 0 / fold 2 / alpha 0.98`
- Lock file: malformed/unreadable trailing bytes
- Recorded lock owner PID `13428`: dead
- Existing lifecycle state: `FAILED`

The reconciliation result did not authorize automatic lock recovery, and the run was stopped rather than modifying or overwriting evidence.

## Eligible unit identities

1. `primary / early_diabetes_uci_529 / r0 / f1 / alpha 0.95`
2. `primary / early_diabetes_uci_529 / r0 / f2 / alpha 0.95`
3. `primary / early_diabetes_uci_529 / r0 / f3 / alpha 0.95`
4. `primary / early_diabetes_uci_529 / r0 / f4 / alpha 0.95`
5. `primary / early_diabetes_uci_529 / r1 / f0 / alpha 0.95`
6. `primary / early_diabetes_uci_529 / r1 / f1 / alpha 0.95`
7. `primary / early_diabetes_uci_529 / r1 / f2 / alpha 0.95`
8. `primary / early_diabetes_uci_529 / r1 / f3 / alpha 0.95`
9. `primary / early_diabetes_uci_529 / r1 / f4 / alpha 0.95`
10. `primary / cleveland_uci_45 / r0 / f0 / alpha 0.95`
11. `primary / cleveland_uci_45 / r0 / f1 / alpha 0.95`
12. `primary / cleveland_uci_45 / r0 / f2 / alpha 0.95`
13. `primary / cleveland_uci_45 / r0 / f3 / alpha 0.95`
14. `primary / cleveland_uci_45 / r0 / f4 / alpha 0.95`
15. `primary / cleveland_uci_45 / r1 / f0 / alpha 0.95`
16. `primary / cleveland_uci_45 / r1 / f1 / alpha 0.95`
17. `primary / cleveland_uci_45 / r1 / f2 / alpha 0.95`
18. `primary / cleveland_uci_45 / r1 / f3 / alpha 0.95`
19. `primary / cleveland_uci_45 / r1 / f4 / alpha 0.95`
20. `sens_alpha / early_diabetes_uci_529 / r0 / f0 / alpha 0.90`
21. `sens_alpha / early_diabetes_uci_529 / r0 / f1 / alpha 0.90`
22. `sens_alpha / early_diabetes_uci_529 / r0 / f2 / alpha 0.90`
23. `sens_alpha / early_diabetes_uci_529 / r0 / f3 / alpha 0.90`
24. `sens_alpha / early_diabetes_uci_529 / r0 / f4 / alpha 0.90`
25. `sens_alpha / early_diabetes_uci_529 / r0 / f0 / alpha 0.98`
26. `sens_alpha / early_diabetes_uci_529 / r0 / f1 / alpha 0.98`
27. `sens_alpha / early_diabetes_uci_529 / r0 / f2 / alpha 0.98`
28. `sens_alpha / early_diabetes_uci_529 / r0 / f3 / alpha 0.98`
29. `sens_alpha / early_diabetes_uci_529 / r0 / f4 / alpha 0.98`
30. `sens_alpha / cleveland_uci_45 / r0 / f0 / alpha 0.90`
31. `sens_alpha / cleveland_uci_45 / r0 / f1 / alpha 0.90`
32. `sens_alpha / cleveland_uci_45 / r0 / f2 / alpha 0.90`
33. `sens_alpha / cleveland_uci_45 / r0 / f3 / alpha 0.90`
34. `sens_alpha / cleveland_uci_45 / r0 / f4 / alpha 0.90`
35. `sens_alpha / cleveland_uci_45 / r0 / f0 / alpha 0.98`
36. `sens_alpha / cleveland_uci_45 / r0 / f1 / alpha 0.98`
37. `sens_alpha / cleveland_uci_45 / r0 / f2 / alpha 0.98`
38. `sens_alpha / cleveland_uci_45 / r0 / f3 / alpha 0.98`
39. `sens_alpha / cleveland_uci_45 / r0 / f4 / alpha 0.98`

## Excluded exposed unit

The following unit was explicitly excluded and was not rerun:

`primary / early_diabetes_uci_529 / r0 / f0 / alpha 0.95`

No Phase 7H scientific result artifact or directory was accessed or modified.

## Preflight validation

- Approved protocol configuration validation: passed
- Manifest shape and exact 40-unit count: passed
- Exact eligible 39-unit subtraction: passed
- Strict reconciliation: zero completed valid units before execution
- Focused lifecycle, strict-validator, and pilot-isolation tests: 125 passed
- Python compile check: passed
- Git revision: `658cb89337a63ce907a377d1bb380206227b3d30`
- Working tree: pre-existing tracked reconciliation output and newly created lifecycle/lock evidence remain uncommitted

## Resource usage

Preflight:

- Total RAM: 7.856 GiB
- Available RAM: 0.498 GiB
- CPU load: 45%
- CPU count: 4
- Disk free: 77.207 GiB

Post-failure:

- Available RAM: 2.027 GiB
- Memory utilization: 74.2%
- CPU load: 24.9%
- Disk free: 77.203 GiB

Recorded launcher peak process RSS ranged from approximately 154 to 632 MB. These are wrapper-only samples, not scientific pipeline measurements.

## Runtime and candidate accounting

No scientific unit completed, so:

- Per-unit scientific runtime is unavailable
- Candidate requests are unavailable
- Unique candidates are unavailable
- Cache hits are unavailable
- Actual RF fits are unavailable
- No strict-valid eight-method result exists

The execution ledger contains 114 wrapper-attempt records for 27 observed identities, with 113 records marked as launch failures and zero strict-valid results. Repeated entries arose from the stopped faulty launcher and are not scientific retries or confirmatory evidence.

## Strict validation outcomes

- Completed valid: 0
- Missing canonical results: 39 eligible units remained missing after reconciliation
- Manual recovery: 1
- Abandoned/running lifecycle reconciliation entries: 3
- Orphan temporary files: 0
- Invalid completed result: 0

## Provenance and split verification

- The 39-unit run did not reach outer-fold scientific execution.
- No split reconstruction, outer-test materialization, seed provenance, or eight-method metrics were validated as production evidence.
- No result was marked `COMPLETED`.
- The exposed Phase 7H unit was not rerun.

## Unresolved limitations

Main production execution did not complete. The Windows multiprocessing launch wrapper was defective and the strict reconciliation found a malformed lock plus stale lifecycle evidence that requires manual recovery. The execution was stopped without altering protocol or manifest values and without claiming a production result.
