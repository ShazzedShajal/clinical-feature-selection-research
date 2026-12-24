# Gap synthesis (Phase 2)

**Scope of evidence:** 37 verified records (31 included, 6 background/preprint or provenance), 4 read at full-text level (automated extraction), from 28 web-search queries. Database-level searches were not possible (see `search_log.md`). Every gap below is therefore *"not observed in the inspected sample"*, **not** *"absent from the literature"*. No "first" claim is made or supported.

## Candidate gap (as proposed for the thesis)

> Applied studies of binary metaheuristic feature selection on small clinical tabular benchmarks (UCI CKD, Cleveland, early-stage diabetes) rarely combine, in one design:
> (a) leakage-resistant nested validation with all learned preprocessing and selection inside training folds;
> (b) budget-matched comparison of hybrid MI+wrapper against wrapper-only, MI-only and all-feature baselines;
> (c) explicit stability analysis across folds and optimizer seeds;
> (d) dependence-aware statistical comparison with effect sizes; and
> (e) cross-fold variation of SHAP importance.

Evidence for the gap:
- (a) none of the 4 full-text applied studies reported nested validation [P21, P23, P24, P25], while methodology papers establish its necessity [P01–P04];
- (b) no budget-matched wrapper-only arm was observed [P25 compares against all-features only];
- (c) only frequency-thresholding seen [P24];
- (d) tests absent or unclear [P21, P23, P24, P25];
- (e) not observed.

## How strong is this gap?
- **Moderate as a contribution, weak as a novelty claim.** The contribution is a *careful comparative evaluation*, not a new algorithm. This matches the spec's intent (no novelty claims).
- **Threat:** the sample is small (4 full texts) and not systematic. Studies that already do (a)–(e) may exist in Scopus or IEEE that were not retrieved. **A supervisor-directed database search is required before the gap goes into the thesis.**
- **Expected-result caveat:** on these datasets, all-feature tree ensembles may already be near ceiling (e.g. CKD is reported as nearly separable in several papers). A null or negative result for the hybrid is plausible and would still be informative.

## Implications for the protocol (carried into Phase 3)
1. Nested CV with all preprocessing, MI ranking and the wrapper inside outer-training data (spec 6.1). Already implemented and tested (`tests/test_no_leakage.py`).
2. Budget accounting in actual unique classifier evaluations, identical for BPSO, BGWO and BGA.
3. Jaccard and per-feature frequency (spec), plus the Nogueira estimator [P08] as a secondary index.
4. Corrected resampled t-test [P09, P10] with Holm correction and effect sizes.
5. TRIPOD+AI [P05] used as the reporting checklist (adapted: no clinical deployment claim).
