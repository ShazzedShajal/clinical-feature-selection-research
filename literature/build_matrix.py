"""Extraction matrix. Fields per spec 5.3. 'NI' = not inspected (evidence level below
full text); 'NR' = not reported in the inspected full text. FT-auto entries come from
automated full-text extraction and should be human-checked."""
import csv
F = ["paper_id","paper_type","dataset","sample_size","predictor_count","target","missing_handling","preprocessing",
     "filter_method","wrapper_optimizer","binary_encoding_transfer","population","iterations_budget","fitness",
     "classifier","tuning","validation_design","leakage_safeguards","repetitions_seeds","metrics","statistical_tests",
     "stability","runtime_hardware","explainability","main_results","limitations","relevance","evidence_location","evidence_level"]
NI="NI"
rows = [
 dict(paper_id="P21",paper_type="empirical",dataset="UCI CKD (336)",sample_size="400 (250 CKD/150 not)",predictor_count="24",target="ckd vs notckd",
  missing_handling="MICE predictive mean matching (R); fit scope not stated",preprocessing="label encoding; min-max; described before split",
  filter_method="none",wrapper_optimizer="BGWO (Emary PUA1/PUA2)",binary_encoding_transfer="sigmoid(10(x-0.5))",population="15",iterations_budget="100 iterations",
  fitness="alpha*error + beta*|S|/|T| (alpha not stated)",classifier="ELM (hidden 50-250); KNN in fitness",tuning="hidden nodes chosen on test results (as extracted)",
  validation_design="single stratified 80/20 split",leakage_safeguards="NR / preprocessing before split",repetitions_seeds="NR",metrics="accuracy, recall, specificity, kappa, F, ROC AUC",
  statistical_tests="NR",stability="NR",runtime_hardware="figure only; i7 2.6GHz 8GB MATLAB",explainability="NR",
  main_results="reported accuracies inconsistent across tables (~97-99%)",limitations="no limitations section",relevance="closest CKD+BGWO precedent; illustrates single-split, no-repeat evaluation",
  evidence_location="sections Dataset, Experimental setup, Tables 3-6, Eq.11, Eq.21",evidence_level="FT-auto"),
 dict(paper_id="P23",paper_type="empirical",dataset="UCI Cleveland",sample_size="297 after complete-case deletion",predictor_count="13",target="presence vs absence (recoding not described)",
  missing_handling="complete-case deletion (6 rows)",preprocessing=NI,filter_method="CFS, IG, gain ratio, Relief, SU",wrapper_optimizer="8 wrappers incl. FS/BS; evolutionary ABC, GA, PSO",
  binary_encoding_transfer="NR",population="NR",iterations_budget="NR",fitness="'precision + SVM' (as extracted)",classifier="BayesNet, NB, linear model, SVM, LogitBoost, J48, RF",
  tuning="NR",validation_design="10-fold CV",leakage_safeguards="FS appears to precede CV (not stated)",repetitions_seeds="NR",metrics="accuracy, sens, spec, precision, F, ROC AUC, PRC",
  statistical_tests="NR",stability="NR (top 3 filters chose same 10 features)",runtime_hardware="model build times; Core i3 4GB",explainability="NR",
  main_results="SVM with CFS/IG/SU accuracy 85.5% (+2.3 vs all features)",limitations="single dataset, small sample",relevance="Cleveland filter vs wrapper vs evolutionary comparison; small gains from FS",
  evidence_location="Dataset, Methods, Results sections",evidence_level="FT-auto"),
 dict(paper_id="P24",paper_type="empirical",dataset="5 heart datasets incl. Cleveland",sample_size="303-4133",predictor_count="9-54",target="heart disease 0/1",
  missing_handling="not described",preprocessing="StandardScaler; numeric encoding",filter_method="none",wrapper_optimizer="WOA",binary_encoding_transfer="sigmoid, threshold 0.5",
  population="10-100 (paired with iterations)",iterations_budget="10-100",fitness="L1-LR 5-fold CV + size penalty",classifier="10 classifiers incl. XGB, RF, KNN, LSTM",
  tuning="hyperparameters listed",validation_design="final split protocol NR",leakage_safeguards="WOA on 'scaled training data'; scaler scope NR",repetitions_seeds="10 WOA runs; features kept if selected >=8/10",
  metrics="accuracy, precision, recall, F1, AUC",statistical_tests="NR",stability="selection frequency threshold (8/10 runs)",runtime_hardware="7.56 s to 6656.57 s; i5-1245U 16GB",
  explainability="NR",main_results="Cleveland XGB 96.97% accuracy",limitations="page truncated",relevance="uses run-frequency aggregation and reports runtime vs budget",
  evidence_location="Tables 1-3, 7-9; WOA section",evidence_level="FT-auto"),
 dict(paper_id="P25",paper_type="empirical",dataset="Arrhythmia, Leukemia, DLBCL, Prostate",sample_size="72-452",predictor_count="279-12532",target="binary",
  missing_handling="class-mean imputation (arrhythmia)",preprocessing="standardise + normalise; scope NR",filter_method="union of MI, ReliefF, Chi2, Xvariance top-m; then correlation pruning",
  wrapper_optimizer="WOA",binary_encoding_transfer="NR",population="50-70",iterations_budget="100 iterations; 20 runs",fitness="accuracy + subset size (weights NR)",classifier="KNN (fitness); XGBoost",
  tuning="k and j cut-offs via 10-fold CV",validation_design="10-fold CV for baselines; filters/wrapper on whole dataset",leakage_safeguards="none described (rankers applied on whole dataset)",
  repetitions_seeds="20 WOA runs averaged; seeds NR",metrics="accuracy, precision, recall, F1",statistical_tests="one-sample t-test at 0.10",stability="NR",
  runtime_hardware="238-782 s vs 43-56 s all-features; hardware NR",explainability="NR",main_results="94.5-100% accuracy with 3-4 features",limitations="small samples, imbalance, cost",
  relevance="hybrid MI-filter + wrapper precedent; illustrates whole-data filtering risk",evidence_location="Sec 3.1-3.4, 4.1, Tables 2,4,10",evidence_level="FT-auto"),
]
# Abstract/metadata-level records: only what was inspected
ab = {
 "P22":("UCI CKD (inferred from context; verify)","density-based FS","ACO","NI"),
 "P26":("Sylhet early-stage diabetes","RF-based (MLR-RF) importance","none","AUC 99.3% (abstract)"),
 "P27":("520-subject early-stage diabetes","FS (method NI)","NI","NI"),
 "P29":("5 UCI medical datasets","none","binary SCA (S- and V-shaped)","accuracy improvements (abstract)"),
 "P30":("high-dimensional biomedical","NI","binary SCSO variant","NI"),
 "P31":("cancer microarray","none","multi-objective BPSO","NI"),
 "P32":("benchmark","none","explorative BGWO","NI"),
 "P20":("benchmark UCI","none","BGWOPSO","NI"),
 "P15":("benchmark UCI","none","bGWO1/bGWO2","NI"),
 "P14":("CEC benchmark functions","none","BPSO with S/V transfer","V-shaped better (abstract)"),
}
for pid,(ds,flt,wr,res) in ab.items():
    r={k:NI for k in F}; r.update(paper_id=pid,paper_type="empirical/method",dataset=ds,filter_method=flt,wrapper_optimizer=wr,main_results=res,
      evidence_location="abstract/landing page",evidence_level="AB",relevance="see papers.csv")
    rows.append(r)
with open("extraction_matrix.csv","w",newline="",encoding="utf-8") as f:
    w=csv.DictWriter(f,fieldnames=F); w.writeheader(); w.writerows(rows)
print(len(rows))
