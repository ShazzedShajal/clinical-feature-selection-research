# Phase 3.8 Implementation Report

## Scope

Phase 3.8 audited the Phase 3.7 baseline and implemented the approved RF
300/300/300 configuration. No real-data research experiment or optimizer
benchmark was run.

## RF configuration

- Active protocol fitness RF: 300 trees.
- Inner-validation RF: 300 trees.
- Final RF: 300 trees.
- Updated fitness RF constructors and defaults to 300 trees.
- Added/updated automated checks for active-protocol and factory settings.
- The 300-request candidate budget remains independent of RF tree count.

## Split manifests

Added `split_manifest_row()` in `src/splits.py` to serialize dataset/repeat/
outer-fold/inner-fold/fitness-fold role, train and validation identities,
stable partition hashes, and Diabetes group identities. A focused test was
added. Exact runner-produced inner and fitness manifests remain incomplete.

## Other audit outcomes

- Protocol synthetic/fixture tests continue to exercise all eight method
  names and nested-workflow serialization.
- Outer-test corruption tests exist, but an explicit integrated guarded-access
  mechanism is not complete.
- Reporting/failure handling remains only partially verified.
- Local Cleveland archive search found no official UCI
  `processed.cleveland.data` or official `heart+disease.zip`; ordinary tests
  remain offline and Cleveland real-data verification is blocked.

## Computational implication

Using 300 fitness RF trees increases fitness-stage compute relative to a
smaller fitness RF. Runtime and request/cache accounting must remain
independent and must be reported.
