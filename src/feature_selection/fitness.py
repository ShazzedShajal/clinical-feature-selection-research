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
import time
import hashlib
import sklearn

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


def make_fitness_classifier(seed: int, n_estimators: int = 300, n_jobs: int = 1):
    return RandomForestClassifier(n_estimators=n_estimators, random_state=seed, n_jobs=n_jobs)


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
        self.candidate_eval_times_s = []
        self.rf_fit_times_s = []
        self.candidate_eval_intervals_ns = []
        self.rf_fit_intervals_ns = []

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
            rf_t0 = time.perf_counter()
            rf_start_ns = time.time_ns()
            clf.fit(Xtr, y_tr)
            rf_elapsed = time.perf_counter() - rf_t0
            rf_end_ns = time.time_ns()
            self.rf_fit_times_s.append(rf_elapsed)
            self.rf_fit_intervals_ns.append((rf_start_ns, rf_end_ns))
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
        candidate_t0 = time.perf_counter()
        candidate_start_ns = time.time_ns()
        mcc = self.mcc_of(cand_mask)
        candidate_end_ns = time.time_ns()
        self.candidate_eval_times_s.append(time.perf_counter() - candidate_t0)
        self.candidate_eval_intervals_ns.append((candidate_start_ns, candidate_end_ns))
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
                 partition_id: str = "default", log=None, diagnostics=None,
                 exact_fit_cache: bool = False, n_jobs: int = 1,
                 partition_fingerprint: str | None = None):
        self.inner_folds = inner_folds
        self.eligibility_masks = [np.asarray(x, dtype=bool) for x in eligibility_masks]
        self.repair_ranks = [np.asarray(x, dtype=int) for x in repair_ranks]
        self.alpha = alpha
        self.budget = budget
        self.clf_seed = clf_seed
        self.n_estimators = n_estimators
        self.n_jobs = n_jobs
        self.exact_fit_cache = bool(exact_fit_cache)
        self.partition_fingerprint = (
            str(partition_fingerprint) if partition_fingerprint is not None
            else str(partition_id)
        )
        self.partition_id = str(partition_id)
        self.log = log
        self.diagnostics = diagnostics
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
        self.n_fitted_model_reuses = 0
        self.n_degenerate = 0
        self.history = []
        self.candidate_eval_times_s = []
        self.rf_fit_times_s = []
        self.candidate_eval_intervals_ns = []
        self.rf_fit_intervals_ns = []
        self.cache_lookup_times_s = []
        self.fitness_aggregation_times_s = []
        self.fitted_model_cache: dict[tuple, RandomForestClassifier] = {}

    @property
    def n_evals(self):
        return self.n_unique

    def _key(self, canonical: np.ndarray) -> bytes:
        canonical_bytes = np.packbits(canonical).tobytes()
        eligibility_bytes = b"".join(np.packbits(x).tobytes()
                                     for x in self.eligibility_masks)
        repair_bytes = b"".join(np.asarray(x, dtype="<i4").tobytes()
                                for x in self.repair_ranks)
        return b"|".join((self.partition_fingerprint.encode(), self.partition_id.encode(), canonical_bytes,
                          eligibility_bytes, repair_bytes,
                          str(self.alpha).encode(),
                          str(self.clf_seed).encode(),
                          str(self.n_estimators).encode(),
                          str(self.n_jobs).encode(),
                          f"RandomForestClassifier:{sklearn.__version__}".encode()))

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

    def _array_fingerprint(self, array: np.ndarray) -> str:
        arr = np.ascontiguousarray(array)
        return hashlib.sha256(
            arr.dtype.str.encode("ascii") + b"\0" + arr.shape.__repr__().encode("ascii")
            + b"\0" + arr.tobytes()
        ).hexdigest()

    def _model_fit_key(self, fm, y_tr, y_va, effective: np.ndarray,
                       fold: int) -> tuple:
        clf = make_fitness_classifier(self.clf_seed, self.n_estimators, self.n_jobs)
        params = tuple(sorted(
            (str(k), repr(v)) for k, v in clf.get_params(deep=True).items()
        ))
        return (
            "RandomForestClassifier",
            str(sklearn.__version__),
            self.partition_fingerprint,
            str(self.partition_id),
            int(fold),
            self._array_fingerprint(fm.X_train),
            self._array_fingerprint(fm.X_test),
            self._array_fingerprint(np.asarray(y_tr)),
            self._array_fingerprint(np.asarray(y_va)),
            self._array_fingerprint(effective),
            int(self.clf_seed),
            int(self.n_estimators),
            int(self.n_jobs),
            params,
        )

    def mcc_of(self, canonical: np.ndarray) -> tuple[float, list[np.ndarray]]:
        canonical = np.asarray(canonical, dtype=bool)
        scores = []
        effective_masks = []
        for fold, (fm, y_tr, y_va) in enumerate(self.inner_folds):
            effective = self.repair_effective(canonical, fold)
            effective_masks.append(effective)
            Xtr, Xva = fm.subset(effective)
            model_key = None
            clf = None
            rf_elapsed = None
            if self.exact_fit_cache:
                model_key = self._model_fit_key(fm, y_tr, y_va, effective, fold)
                clf = self.fitted_model_cache.get(model_key)
            if clf is None:
                clf = make_fitness_classifier(
                    self.clf_seed, self.n_estimators, self.n_jobs)
                rf_t0 = time.perf_counter()
                rf_start_ns = time.time_ns()
                clf.fit(Xtr, y_tr)
                rf_elapsed = time.perf_counter() - rf_t0
                rf_end_ns = time.time_ns()
                self.rf_fit_times_s.append(rf_elapsed)
                self.rf_fit_intervals_ns.append((rf_start_ns, rf_end_ns))
                self.n_classifier_fits += 1
                if model_key is not None:
                    self.fitted_model_cache[model_key] = clf
            else:
                self.n_fitted_model_reuses += 1
                if self.diagnostics is not None:
                    self.diagnostics({"fitted_model_reuses_delta": 1})
            if rf_elapsed is not None and self.diagnostics is not None:
                self.diagnostics({
                    "actual_rf_fits_delta": 1,
                    "cumulative_rf_fit_time_delta_s": rf_elapsed,
                })
            s, deg = safe_mcc(y_va, clf.predict(Xva))
            self.n_degenerate += int(deg)
            scores.append(s)
        return float(np.mean(scores)), effective_masks

    def __call__(self, canonical: np.ndarray) -> float:
        canonical = np.asarray(canonical, dtype=bool)
        if len(canonical) != self.p_total:
            raise ValueError("Canonical chromosome dimension must equal p.")
        if self.n_requests >= self.budget:
            raise BudgetExhausted

        cache_lookup_t0 = time.perf_counter()
        key = self._key(canonical)
        self.n_requests += 1
        cache_lookup_elapsed = time.perf_counter() - cache_lookup_t0
        self.cache_lookup_times_s.append(cache_lookup_elapsed)
        if key in self.cache:
            self.n_cache_hits += 1
            if self.diagnostics is not None:
                self.diagnostics({
                    "candidate_requests_delta": 1,
                    "cache_hits_delta": 1,
                    "cache_lookup_delta_s": cache_lookup_elapsed,
                })
            return self.cache[key][0]
        if self.diagnostics is not None:
            self.diagnostics({
                "candidate_requests_delta": 1,
                "cache_lookup_delta_s": cache_lookup_elapsed,
            })

        candidate_t0 = time.perf_counter()
        candidate_start_ns = time.time_ns()
        mcc, effective_masks = self.mcc_of(canonical)
        candidate_end_ns = time.time_ns()
        self.candidate_eval_times_s.append(time.perf_counter() - candidate_t0)
        self.candidate_eval_intervals_ns.append((candidate_start_ns, candidate_end_ns))
        aggregation_t0 = time.perf_counter()
        mean_size = float(np.mean([mask.sum() for mask in effective_masks]))
        fit = self.alpha * (1.0 - mcc) + (1.0 - self.alpha) * mean_size / self.m
        aggregation_elapsed = time.perf_counter() - aggregation_t0
        self.fitness_aggregation_times_s.append(aggregation_elapsed)
        self.n_unique += 1
        self.cache[key] = (fit, mcc)
        best = min(fit, self.history[-1]) if self.history else fit
        self.history.append(best)
        if self.diagnostics is not None:
            self.diagnostics({
                "unique_evaluations_delta": 1,
                "fitness_aggregation_delta_s": aggregation_elapsed,
            })
        return fit
