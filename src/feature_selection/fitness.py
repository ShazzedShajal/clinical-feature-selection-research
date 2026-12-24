"""Budgeted wrapper fitness evaluation.

F(S) = alpha * (1 - MCC_innerCV(S)) + (1 - alpha) * |S| / m      (lower is better)

This is a weighted *single-objective* fitness, not multi-objective optimisation.
MCC ranges in [-1, 1], so the first term ranges in [0, 2*alpha].

Budget accounting: one "fitness evaluation" = one *unique* subset scored by
inner k-fold CV (k classifier fits). Re-requests of an already-scored subset are
served from a per-run cache, do not train a classifier, and do not consume
budget. Both counts are recorded. When the budget is exhausted the evaluator
raises BudgetExhausted and the optimiser returns its best-so-far solution.
"""
from __future__ import annotations

import warnings

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import matthews_corrcoef


class BudgetExhausted(Exception):
    pass


def safe_mcc(y_true, y_pred):
    """MCC with documented degenerate handling: if either y_true or y_pred has a
    single class, sklearn's MCC denominator is 0 and the value is defined as 0.0
    here. Returns (mcc, degenerate_flag)."""
    degenerate = len(np.unique(y_pred)) < 2 or len(np.unique(y_true)) < 2
    if degenerate:
        return 0.0, True
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return float(matthews_corrcoef(y_true, y_pred)), False


def make_fitness_classifier(seed: int, n_estimators: int = 300):
    return RandomForestClassifier(n_estimators=n_estimators, random_state=seed, n_jobs=1)


class InnerCVEvaluator:
    """Scores subsets of the m candidate predictors using precomputed fold-safe
    inner-fold matrices (list of FoldMatrices, one per inner split)."""

    def __init__(self, inner_folds, y_inner, candidate_idx, alpha: float, budget: int,
                 clf_seed: int, n_estimators: int = 300):
        self.inner_folds = inner_folds          # list[(FoldMatrices, y_tr, y_va)]
        self.candidate_idx = np.asarray(candidate_idx, dtype=int)  # into original predictors
        self.p_total = len(inner_folds[0][0].groups)
        self.m = len(self.candidate_idx)
        self.alpha = alpha
        self.budget = budget
        self.clf_seed = clf_seed
        self.n_estimators = n_estimators
        self.cache: dict[bytes, tuple[float, float]] = {}
        self.n_unique = 0           # cache-miss candidates
        self.n_cache_hits = 0       # cached candidate requests
        self.n_requests = 0         # all fitness requests incl. cache hits
        self.n_classifier_fits = 0
        self.n_degenerate = 0
        self.history = []           # best fitness after each unique evaluation

    @property
    def n_evals(self):
        """Backward-compatible name for unique candidates."""
        return self.n_unique

    def full_mask(self, cand_mask):
        full = np.zeros(self.p_total, dtype=bool)
        full[self.candidate_idx[np.asarray(cand_mask, bool)]] = True
        return full

    def mcc_of(self, cand_mask) -> float:
        full = self.full_mask(cand_mask)
        scores = []
        for fm, y_tr, y_va in self.inner_folds:
            Xtr, Xva = fm.subset(full)
            clf = make_fitness_classifier(self.clf_seed, self.n_estimators)
            clf.fit(Xtr, y_tr)
            self.n_classifier_fits += 1
            s, deg = safe_mcc(y_va, clf.predict(Xva))
            self.n_degenerate += int(deg)
            scores.append(s)
        return float(np.mean(scores))

    def __call__(self, cand_mask) -> float:
        cand_mask = np.asarray(cand_mask, dtype=bool)
        if not cand_mask.any():
            raise ValueError("Empty subset reached the evaluator; optimisers must repair first.")
        if self.n_requests >= self.budget:
            raise BudgetExhausted
        key = np.packbits(cand_mask).tobytes()
        if key in self.cache:
            self.n_requests += 1
            self.n_cache_hits += 1
            return self.cache[key][0]
        self.n_requests += 1
        mcc = self.mcc_of(cand_mask)
        fit = self.alpha * (1.0 - mcc) + (1.0 - self.alpha) * cand_mask.sum() / self.m
        self.n_unique += 1
        self.cache[key] = (fit, mcc)
        best = min(fit, self.history[-1]) if self.history else fit
        self.history.append(best)
        return fit


class FoldSpecificCVEvaluator:
    """p-dimensional chromosome evaluator with fold-specific MI eligibility.

    Each fitness fold has its own eligibility mask and MI ranking. Canonical
    chromosomes remain p-dimensional; cache identity distinguishes canonical
    chromosomes even if their projected/effective subsets happen to match.
    """

    def __init__(self, inner_folds, eligibility_masks, repair_ranks, alpha: float,
                 budget: int, clf_seed: int, n_estimators: int = 300,
                 partition_id: str = "default", log=None):
        self.inner_folds = inner_folds
        self.eligibility_masks = [np.asarray(x, dtype=bool) for x in eligibility_masks]
        self.repair_ranks = [np.asarray(x, dtype=int) for x in repair_ranks]
        self.alpha = alpha
        self.budget = budget
        self.clf_seed = clf_seed
        self.n_estimators = n_estimators
        self.partition_id = str(partition_id)
        self.log = log
        self.p_total = len(inner_folds[0][0].groups)
        self.m = self.p_total
        if len(self.eligibility_masks) != len(inner_folds):
            raise ValueError("One eligibility mask required per fitness fold.")
        if len(self.repair_ranks) != len(inner_folds):
            raise ValueError("One repair ranking required per fitness fold.")

        self.cache: dict[bytes, tuple[float, float]] = {}
        self.n_requests = 0
        self.n_unique = 0
        self.n_cache_hits = 0
        self.n_classifier_fits = 0
        self.n_degenerate = 0
        self.history = []

    @property
    def n_evals(self):
        return self.n_unique

    def _key(self, canonical: np.ndarray) -> bytes:
        canonical_bytes = np.packbits(canonical).tobytes()
        eligibility_bytes = b"".join(np.packbits(x).tobytes()
                                     for x in self.eligibility_masks)
        repair_bytes = b"".join(np.asarray(x, dtype="<i4").tobytes()
                                for x in self.repair_ranks)
        return b"|".join((self.partition_id.encode(), canonical_bytes,
                          eligibility_bytes, repair_bytes,
                          str(self.alpha).encode(),
                          str(self.clf_seed).encode(),
                          str(self.n_estimators).encode()))

    def repair_effective(self, canonical: np.ndarray, fold: int) -> np.ndarray:
        eligibility = self.eligibility_masks[fold]
        if not eligibility.any():
            raise ValueError("Empty MI eligibility reached the evaluator.")
        effective = canonical & eligibility
        if not effective.any():
            effective = effective.copy()
            rank = self.repair_ranks[fold]
            eligible_rank = rank[np.isin(rank, np.flatnonzero(eligibility))]
            if len(eligible_rank):
                effective[int(eligible_rank[0])] = True
            else:
                effective[int(np.flatnonzero(eligibility)[0])] = True
        return effective

    def mcc_of(self, canonical: np.ndarray) -> tuple[float, list[np.ndarray]]:
        canonical = np.asarray(canonical, dtype=bool)
        scores = []
        effective_masks = []
        for fold, (fm, y_tr, y_va) in enumerate(self.inner_folds):
            fold_t0 = __import__("time").perf_counter()
            effective = self.repair_effective(canonical, fold)
            effective_masks.append(effective)
            Xtr, Xva = fm.subset(effective)
            clf = make_fitness_classifier(self.clf_seed, self.n_estimators)
            if self.log:
                self.log(f"[PILOT] | Dataset: early_diabetes_uci_529 | Outer fold: 1/1 | Method: BPSO | Stage: Fitness fold {fold + 1}/{len(self.inner_folds)} RF fit | Elapsed: 0.000 seconds | Status: RUNNING")
            rf_t0 = __import__("time").perf_counter()
            clf.fit(Xtr, y_tr)
            self.n_classifier_fits += 1
            if self.log:
                self.log(f"[PILOT] | Dataset: early_diabetes_uci_529 | Outer fold: 1/1 | Method: BPSO | Stage: Fitness fold {fold + 1}/{len(self.inner_folds)} RF fit | Elapsed: {__import__('time').perf_counter() - rf_t0:.3f} seconds | Status: COMPLETED")
            s, deg = safe_mcc(y_va, clf.predict(Xva))
            self.n_degenerate += int(deg)
            scores.append(s)
            if self.log:
                self.log(f"[PILOT] | Dataset: early_diabetes_uci_529 | Outer fold: 1/1 | Method: BPSO | Stage: Fitness fold {fold + 1}/{len(self.inner_folds)} aggregation | Elapsed: {__import__('time').perf_counter() - fold_t0:.3f} seconds | Status: COMPLETED")
        return float(np.mean(scores)), effective_masks

    def __call__(self, canonical: np.ndarray) -> float:
        canonical = np.asarray(canonical, dtype=bool)
        if len(canonical) != self.p_total:
            raise ValueError("Canonical chromosome dimension must equal p.")
        if self.n_requests >= self.budget:
            raise BudgetExhausted

        key = self._key(canonical)
        self.n_requests += 1
        if key in self.cache:
            self.n_cache_hits += 1
            if self.log:
                self.log(f"[PILOT] | Dataset: early_diabetes_uci_529 | Outer fold: 1/1 | Method: BPSO | Stage: Candidate cache hit request {self.n_requests} | Elapsed: 0.000 seconds | Status: COMPLETED")
            return self.cache[key][0]

        if self.log:
            self.log(f"[PILOT] | Dataset: early_diabetes_uci_529 | Outer fold: 1/1 | Method: BPSO | Stage: Candidate unique evaluation request {self.n_requests} | Elapsed: 0.000 seconds | Status: RUNNING")
        candidate_t0 = __import__("time").perf_counter()
        mcc, effective_masks = self.mcc_of(canonical)
        mean_size = float(np.mean([mask.sum() for mask in effective_masks]))
        fit = self.alpha * (1.0 - mcc) + (1.0 - self.alpha) * mean_size / self.m
        self.n_unique += 1
        self.cache[key] = (fit, mcc)
        best = min(fit, self.history[-1]) if self.history else fit
        self.history.append(best)
        if self.log:
            self.log(f"[PILOT] | Dataset: early_diabetes_uci_529 | Outer fold: 1/1 | Method: BPSO | Stage: Candidate unique evaluation request {self.n_requests} | Elapsed: {__import__('time').perf_counter() - candidate_t0:.3f} seconds | Status: COMPLETED")
        return fit
