# Data Directory

## Scope

Research datasets:

- Diabetes UCI 529.
- Cleveland UCI 45.

CKD is excluded.

## Raw data

Diabetes official CSV should be placed/provided under `data/raw/Diabetes/`.

Cleveland research loading uses
`data/raw/Heart_Disease/processed.cleveland.data`. The file is structurally
verified against the locked Cleveland checks, but independent official UCI
provenance/official archive checksum confirmation remains unconfirmed.

Do not use `Heart_disease_cleveland_new.csv` or other binary/modified Cleveland
files in the research pipeline.

## Phase 3.9 local Cleveland archive audit

Existing downloaded archive:
`C:\Users\Shajal\Downloads\data minig reaserch\heart disease cleveland.zip`

- ZIP SHA-256:
  `6bac88c6e98ddab4b55ff453f9ad2a80e7f3d78842aa40adf6b3c51ae178b2`
- Entry: `Heart_disease_cleveland_new.csv`
- Entry SHA-256:
  `336e9962f76b6be8dc4517335b5bf2ffff4fa7eb88953d837d2f137a85f32252`
- Entry shape: 303 rows × 14 columns.
- Available target: binary 0/1 (164 and 139), not UCI Cleveland raw target
  values 0/1/2/3/4.
- Missing values: none reported in the downloaded entry.

This archive is therefore not accepted as the official UCI Cleveland source or
as a substitute for `processed.cleveland.data`. The original archive and entry
were preserved unchanged.

## Structurally verified Cleveland source

- Path:
  `data/raw/Heart_Disease/processed.cleveland.data`
- SHA-256:
  `a74b7efa387bc9d108d7d0115d831fe9b414b29ae7124f331b622b4efa0427c8`
- 303 records, 14 columns, raw target `num` values 0–4.
- Target counts: 164, 55, 36, 35, 13.
- Missing values: `ca=4`, `thal=2`, represented by `?`.
- The pipeline preserves raw `num` for source loading and applies only
  `num=0 -> 0`, `num=1,2,3,4 -> 1` when constructing the binary target.
- Independent official provenance verification remains unconfirmed.
