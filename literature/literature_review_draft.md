# Literature review: draft (Phase 2)

*Status: working draft for supervisor review. Citations are paper IDs from `papers.csv`. Evidence level matters: **FT-auto** = full text read through automated extraction (check the numbers before citing); **AB** = abstract or landing page only. This is not a PRISMA systematic review (see `search_log.md` for access limits).*

## 1. Filter methods and mutual information
Mutual information (MI) is a model-free relevance score. The scikit-learn estimator used in this project is k-nearest-neighbour based: Kraskov et al. for continuous–continuous pairs [P19] and Ross for discrete–continuous pairs [P18]. Filters are cheap but score each feature on its own, so they ignore redundancy and interactions. Hybrid designs use them to shrink the space before a wrapper search [P16, P25]. In the hybrid framework we inspected, MI was one of four rankers, and the rankers were applied to the **whole dataset** before cross-validation [P25].

## 2. Binary PSO, binary GWO and binary GA formulations
Binary PSO goes back to Kennedy and Eberhart, where velocity sets the probability of a bit being 1 [P13]. Mirjalili and Lewis showed that the transfer function (S-shaped vs V-shaped) materially changes BPSO behaviour on benchmark functions [P14]. Binary GWO for feature selection was formalised by Emary et al. (bGWO1/bGWO2) [P15]. Later work proposes hybrids and variants [P20, P32]. Many new binary metaheuristics are proposed each year [P17, P29, P30]. The 2024 systematic review of 161 articles (2019–2023) classifies their objective functions, metrics and classifiers [P17]. Binary GA is the classical evolutionary baseline [P16]. We did not retrieve a recent GA-specific clinical study at full-text level.

## 3. Hybrid vs wrapper-only designs
Hybrid filter–wrapper pipelines are motivated by cost: the filter prunes, then the wrapper searches a smaller space [P16, P25]. In the evidence inspected, hybrids were usually compared with all-feature baselines, and wrapper-only baselines under an **equal evaluation budget** were rarely included. P25 reports roughly a 5–14× runtime increase (238–782 s vs 43–56 s) over all-features models but no budget-matched wrapper-only arm.

## 4. Fitness functions and classifier dependence
The dominant formulation is a weighted sum of classification error and subset-size ratio [P17, P21, P24, P25]. The weight is often not reported (P21, P25). This is a single-objective scalarisation. Genuine multi-objective BPSO with non-dominated sorting exists [P31] but is a different problem formulation. Fitness classifiers vary (KNN [P21, P25], L1 logistic regression [P24]), and final classifiers often differ from the fitness classifier. This raises the transferability question in spec 6.6.

## 5. Validation and leakage
Methodological evidence is consistent and strong. Selecting features or tuning outside the resampling loop biases error estimates optimistically, and nested CV gives an almost unbiased estimate [P01, P02]. Leakage is widespread in ML-based science [P03]. An empirical study measured inflation of up to 0.15 AUC when feature selection preceded CV [P04]. TRIPOD+AI sets current reporting expectations for clinical prediction models [P05].

In contrast, the applied studies we read in full:
- used a single train/test split with preprocessing described before the split [P21],
- appear to select features before 10-fold CV [P23],
- do not report the final split protocol [P24], or
- apply filters to the whole dataset [P25].

None of the four reports a nested design. This is the clearest **inconsistency between methodological guidance and applied practice** in our sample.

## 6. Stability and statistical testing
Nogueira et al. provide a stability estimator with desirable properties and confidence intervals [P08]. Among the applied studies, P24 used run-frequency aggregation (features kept if selected in ≥8 of 10 runs). The others report no stability analysis. For comparing CV results, the corrected resampled t-test accounts for training-set overlap [P09, P10]. The applied studies either report no tests [P21, P23, P24] or a one-sample t-test whose samples are unclear [P25].

## 7. Runtime and computational budgets
Runtime is reported inconsistently: as a figure only [P21], as model-build time [P23], or as optimizer wall time growing from seconds to about 1.8 h as population and iterations increase [P24]. Equal fitness-evaluation budgets across optimizers were not observed in the inspected studies.

## 8. SHAP and explainability
SHAP defines additive Shapley-value attributions [P11]. TreeExplainer computes them exactly for tree ensembles [P12]. Several recent clinical metaheuristic-FS papers report SHAP (screening records S055, S060), but none was inspected at full-text level. Cross-fold variation of SHAP importance was not observed in the evidence read.

## 9. Dataset-specific prior work
- **UCI CKD** [P33]: BGWO + ELM [P21] and density-based FS + ACO [P22].
- **Cleveland** [P35]: 16-method FS comparison [P23] and WOA across five heart datasets [P24].
- **Early-stage diabetes** [P34, P28]: RF-importance + XGBoost [P26] and FS + classifiers [P27].

Reported accuracies on these datasets are very high (often >95%). Combined with the validation issues above, this suggests **literature saturation with optimistic estimates**. That claim rests on the four studies read in full and should be confirmed on a larger sample.

## Established findings, inconsistent evidence, gaps
- **Established:** selection outside CV inflates estimates [P01–P04]. MCC is preferable to accuracy and F1 as a single binary summary [P06, P07].
- **Inconsistent:** whether metaheuristic FS gives meaningful gains on small clinical tabular data. P23 found only +2.3 accuracy points on Cleveland; other papers report near-perfect accuracy under weaker validation.
- **Gaps** (in the inspected sample): see `gap_synthesis.md`.
