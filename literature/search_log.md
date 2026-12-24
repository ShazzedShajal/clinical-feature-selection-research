# Literature search log (Phase 2)

Date of all searches: **2026-12-21** (Asia/Dhaka). Searcher: autonomous agent (Claude), on behalf of Shikder Al Islam.

## Access constraints (honest disclosure)

| Planned source (spec 5.1) | Status in this run |
|---|---|
| Google Scholar, IEEE Xplore, ACM DL, ScienceDirect, SpringerLink, Wiley | **Not queried directly.** No authenticated or API access from this workspace. Content from these publishers was reached only when it surfaced in the general web search below. |
| Crossref REST API | Shell access refused by proxy (HTTP 403). Fetch-tool attempts were rate-limited or refused (URL length). Crossref records seen only as indexed search results. |
| Semantic Scholar API | Fetch failed (client error). |
| Europe PMC REST API | Fetch rate-limited (fetch-service cap, not a site refusal). Not retried, to stay within the tool's rules. |
| PubMed Central / publisher pages | Reached via web search results and page fetches (PMC, nature.com, mdpi.com, jmlr.org, papers.nips.cc). |

**Consequence:** the search engine was a general web search tool returning the **top 10 results per query**. Database-level hit counts (as spec 5.1 requests) **could not be obtained**, so none are reported. This makes the search *non-exhaustive*; it is not a systematic review in the PRISMA sense. Recommended human follow-up: rerun the queries below in Scopus/Web of Science/IEEE Xplore through MIST library access, and record hit counts.

## Queries executed (WebSearch, standard mode, top-10 results each)

| # | Query (exact) | Spec concept | Results returned | New candidate records kept |
|---|---|---|---|---|
| Q01 | binary particle swarm optimization feature selection medical disease dataset | 5.1 BPSO medical | 10 | P29, P30, P31, P37 |
| Q02 | binary grey wolf optimization feature selection Emary Neurocomputing | 5.1 BGWO | 10 | P15, P20, P32 |
| Q03 | hybrid filter wrapper feature selection mutual information metaheuristic medical data | 5.1 MI + wrapper; hybrid | 10 | P25 |
| Q04 | chronic kidney disease UCI feature selection metaheuristic classification | dataset-specific (CKD) | 10 | P21, P22 |
| Q05 | genetic algorithm wrapper feature selection heart disease Cleveland dataset | 5.1 BGA medical; Cleveland | 10 | P23, P24 |
| Q06 | early stage diabetes risk prediction dataset Sylhet feature selection machine learning | dataset-specific (diabetes) | 10 | P26, P27, P34 |
| Q07 | feature selection stability measure Nogueira Sechidis Brown JMLR | 5.1 stability | 10 | P08 |
| Q08 | data leakage feature selection before cross-validation optimistic bias machine learning reproducibility | 5.1 nested CV/leakage | 10 | P04, P36 |
| Q09 | SHAP explainability metaheuristic feature selection clinical prediction model | 5.1 SHAP + metaheuristic | 10 | none met inclusion (see screening log) |
| Q10 | Barrera-García Feature Selection Problem and Metaheuristics systematic literature review ... | Appendix C verification | 10 | P17 |
| Q11 | TRIPOD+AI statement Collins 2024 BMJ doi ... | Appendix C verification | 10 | P05 |
| Q12 | Chicco Jurman 2020 advantages Matthews correlation coefficient ... | Appendix C verification | 10 | P06, P07 |
| Q13 | Varma Simon 2006 bias in error estimation ... | Appendix C verification | 10 | P01 |
| Q14 | Mirjalili Lewis S-shaped versus V-shaped transfer functions ... | Appendix C verification | 10 | P14 |
| Q15 | Nadeau Bengio 2003 inference for the generalization error ... | statistics | 10 | (P09, verified in Q22) |
| Q16 | Xue Zhang Browne Yao 2016 survey evolutionary computation ... | survey | 10 | P16 |
| Q17 | Lundberg Lee 2017 "A Unified Approach to Interpreting Model Predictions" ... | Appendix C verification | 10 | P11 |
| Q18 | Lundberg 2020 "From local explanations to global understanding ..." | SHAP for trees | 10 | P12 |
| Q19 | Kapoor Narayanan 2023 "Leakage and the reproducibility crisis ..." | leakage | 10 | P03 |
| Q20 | Ambroise McLachlan 2002 selection bias gene extraction microarray PNAS doi | leakage | 10 | P02 |
| Q21 | Kennedy Eberhart 1997 "A discrete binary version of the particle swarm algorithm" ... | BPSO foundation | 10 | P13 |
| Q22 | Nadeau Bengio "Inference for the Generalization Error" Machine Learning 52 239–281 doi 10.1023 | statistics | 10 | P09 |
| Q23 | Kraskov ... 2004 estimating mutual information ...; Ross 2014 ... | MI estimators | 10 | P18, P19 |
| Q24 | UCI chronic kidney disease dataset 336 DOI 10.24432 ...; heart disease dataset 45 DOI 10.24432 | dataset provenance | 10 | P33, P35 |
| Q25 | "Intelligent Diagnostic prediction and Classification System for Chronic Kidney Disease" ... | metadata check (P22) | 10 | — |
| Q26 | "Empirical exploration of whale optimisation algorithm for heart disease prediction" ... | metadata check (P24) | 10 | — |
| Q27 | Islam Ferdousi Rahman Bushra "Likelihood prediction of diabetes at early stage ..." | dataset intro paper | 10 | P28 |
| Q28 | Bouckaert Frank 2004 "Evaluating the replicability of significance tests ..." | statistics | 10 | P10 |

Total: 28 queries, 280 result slots (with heavy overlap). Distinct records screened: see `screening_log.csv`.

## Full-text inspection

The page-fetch tool returned automated extractions of four full texts: P21, P23, P24, P25. These are marked `FT-auto`. A fifth attempt (P22, nature.com) failed at the site. The extractions summarise the article page. **Specific numbers drawn from them should be checked against the PDF by a human before they are cited in the thesis.**

Spec 5.1 concepts not covered by a dedicated query, because the session's tool budget went to verification and to dataset-specific work: "binary genetic algorithm medical" as a standalone query (partly covered by Q05), and "computational cost metaheuristic feature selection". Runtime evidence was instead extracted from P23, P24 and P25.
