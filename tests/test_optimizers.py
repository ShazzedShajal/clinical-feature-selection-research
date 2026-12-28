import numpy as np, pytest
from src.data.synthetic import make_mixed
from src.preprocessing.fold_safe import fit_transform_fold
from src.feature_selection.fitness import (InnerCVEvaluator, FoldSpecificCVEvaluator,
                                           BudgetExhausted, safe_mcc)
from src.feature_selection.optimizers import OPTIMIZERS, repair, request_batches
from sklearn.model_selection import StratifiedKFold

@pytest.fixture(scope="module")
def folds():
    X, y, ft = make_mixed(n=180, n_num=8, n_cat=4, seed=3)
    out = []
    for a, b in StratifiedKFold(3, shuffle=True, random_state=0).split(X, y):
        out.append((fit_transform_fold(X.iloc[a].reset_index(drop=True), X.iloc[b].reset_index(drop=True), ft), y[a], y[b]))
    return out

def ev(folds, budget=30, alpha=0.95, cand=None):
    p = len(folds[0][0].groups)
    return InnerCVEvaluator(folds, None, np.arange(p) if cand is None else cand, alpha, budget, clf_seed=1, n_estimators=10)

def test_repair_nonempty():
    rng = np.random.default_rng(0)
    x = repair(np.zeros(7, bool), rng); assert x.sum() == 1
    y = np.array([1, 0, 1], bool); assert (repair(y, rng) == y).all()

def test_empty_subset_rejected(folds):
    with pytest.raises(ValueError):
        ev(folds)(np.zeros(12, bool))

def test_fitness_formula(folds):
    e = ev(folds, alpha=0.9)
    m = np.zeros(12, bool); m[[0, 3, 5]] = True
    f = e(m); mcc = e.mcc_of(m)
    assert f == pytest.approx(0.9 * (1 - mcc) + 0.1 * 3 / 12)

def test_cache_and_budget(folds):
    e = ev(folds, budget=2)
    m1 = np.zeros(12, bool); m1[0] = True
    m2 = np.zeros(12, bool); m2[1] = True
    e(m1); e(m1)
    with pytest.raises(BudgetExhausted):
        e(m2)
    assert e.n_requests == 2
    assert e.n_unique == 1 and e.n_cache_hits == 1
    assert e.n_classifier_fits == 3
    m3 = np.zeros(12, bool); m3[2] = True
    with pytest.raises(BudgetExhausted):
        e(m3)
    with pytest.raises(BudgetExhausted):
        e(m1)

@pytest.mark.parametrize("name", ["bpso", "bgwo", "bga"])
def test_equal_budget_and_determinism(folds, name):
    r1 = OPTIMIZERS[name](ev(folds, budget=25), seed=11, pop=6)
    r2 = OPTIMIZERS[name](ev(folds, budget=25), seed=11, pop=6)
    assert r1["n_requests"] <= 25
    assert r1["n_requests"] == r1["n_unique"] + r1["n_cache_hits"]
    if r1["stop_reason"] == "budget":
        assert r1["n_requests"] == 25
    assert r1["best_mask"].any()
    assert (r1["best_mask"] == r2["best_mask"]).all() and r1["best_fitness"] == r2["best_fitness"]
    assert r1["n_classifier_fits"] == 3 * r1["n_evals"]
    hist = r1["convergence"]; assert all(a >= b for a, b in zip(hist, hist[1:]))

def test_candidate_mapping(folds):
    cand = np.array([2, 5, 7])
    e = ev(folds, cand=cand)
    full = e.full_mask(np.array([1, 0, 1], bool))
    assert np.flatnonzero(full).tolist() == [2, 7]
    r = OPTIMIZERS["bga"](e, seed=1, pop=4)
    assert set(np.flatnonzero(e.full_mask(r["best_mask"]))) <= set(cand)

def test_safe_mcc_degenerate():
    assert safe_mcc([0, 1, 1], [1, 1, 1]) == (0.0, True)
    assert safe_mcc([0, 1], [0, 1]) == (1.0, False)


def test_request_budget_counter_invariant(folds):
    e = ev(folds, budget=300)
    m = np.zeros(12, bool); m[0:3] = True
    e(m)
    assert e.n_requests == e.n_unique + e.n_cache_hits
    e(m)
    assert e.n_requests == e.n_unique + e.n_cache_hits
    assert e.n_requests == 2 and e.n_cache_hits == 1


class CountingEvaluator:
    def __init__(self, m=8, budget=300):
        self.m = m
        self.budget = budget
        self.n_requests = 0
        self.n_unique = 0
        self.n_cache_hits = 0
        self.n_classifier_fits = 0
        self.n_degenerate = 0
        self.history = []
        self.cache = {}

    @property
    def n_evals(self):
        return self.n_unique

    def __call__(self, mask):
        if self.n_requests >= self.budget:
            raise BudgetExhausted
        key = np.packbits(np.asarray(mask, bool)).tobytes()
        self.n_requests += 1
        if key in self.cache:
            self.n_cache_hits += 1
            return self.cache[key][0]
        self.n_unique += 1
        f = float(np.asarray(mask).sum()) / self.m
        self.cache[key] = (f, 0.5)
        return f


@pytest.mark.parametrize("name", ["bpso", "bgwo", "bga"])
def test_exact_300_request_stop(name):
    evr = CountingEvaluator(budget=300)
    result = OPTIMIZERS[name](evr, seed=11, pop=20)
    assert evr.n_requests == 300
    assert evr.n_requests == evr.n_unique + evr.n_cache_hits
    assert result["stop_reason"] == "budget"


@pytest.mark.parametrize("name", ["bpso", "bgwo", "bga"])
def test_compact_100_request_budget_includes_initial_population(name):
    evr = CountingEvaluator(budget=100)
    result = OPTIMIZERS[name](evr, seed=11, pop=10)
    assert request_batches(evr, pop=10)[0] == 10
    assert evr.n_requests == 100
    assert result["n_requests"] == 100
    assert result["n_requests"] == result["n_unique"] + result["n_cache_hits"]
    assert result["stop_reason"] == "budget"


@pytest.mark.parametrize("name", ["bpso", "bgwo", "bga"])
def test_partial_final_batch_does_not_overshoot(name):
    evr = CountingEvaluator(budget=25)
    result = OPTIMIZERS[name](evr, seed=11, pop=20)
    assert evr.n_requests == 25
    assert evr.n_requests == evr.n_unique + evr.n_cache_hits
    assert result["stop_reason"] == "budget"


def test_request_batches_are_deterministic_and_partial():
    evr = CountingEvaluator(m=8, budget=25)
    assert request_batches(evr, pop=20) == [20, 5]
    assert request_batches(CountingEvaluator(m=8, budget=300), pop=20) == [20] + [20] * 14


@pytest.mark.parametrize("budget", [0, -1])
def test_invalid_request_budget(budget):
    evr = CountingEvaluator(m=8, budget=budget)
    with pytest.raises(ValueError, match="candidate budget"):
        request_batches(evr, pop=20)


def test_invalid_population():
    evr = CountingEvaluator(m=8, budget=300)
    with pytest.raises(ValueError, match="population"):
        request_batches(evr, pop=0)


def test_fold_specific_projection_and_repair(folds):
    masks = [np.arange(12) < 6 for _ in folds]
    ranks = [np.arange(12)[::-1] for _ in folds]
    e = FoldSpecificCVEvaluator(folds, masks, ranks, alpha=0.95, budget=30,
                                clf_seed=1, n_estimators=10,
                                partition_id="fold-specific-test")
    canonical = np.zeros(12, bool)
    canonical[10:] = True
    f = e(canonical)
    assert np.isfinite(f)
    assert e.n_requests == e.n_unique + e.n_cache_hits
    assert e.n_classifier_fits == 3
    effective = [e.repair_effective(canonical, i) for i in range(3)]
    assert all(x.any() for x in effective)


def test_instrumentation_fields_and_intervals(folds):
    e = ev(folds, budget=2)
    m = np.ones(12, bool)
    m[4:] = False
    f = e(m)
    assert np.isfinite(f)
    assert len(e.rf_fit_times_s) == e.n_classifier_fits
    assert len(e.candidate_eval_times_s) == e.n_unique
    assert len(e.rf_fit_intervals_ns) == e.n_classifier_fits
    assert len(e.candidate_eval_intervals_ns) == e.n_unique
    assert all(end >= start for start, end in e.rf_fit_intervals_ns)
    assert all(end >= start for start, end in e.candidate_eval_intervals_ns)
    assert sum(e.rf_fit_times_s) >= 0

    r = OPTIMIZERS["bga"](ev(folds, budget=25), seed=11, pop=6)
    assert r["n_requests"] == r["n_unique"] + r["n_cache_hits"]
    assert r["n_classifier_fits"] == 3 * r["n_evals"]
    assert r["total_rf_fit_time_s"] >= 0
    assert r["mean_rf_fit_time_s"] >= 0
    assert r["total_candidate_eval_time_s"] >= 0
    assert r["mean_candidate_eval_time_s"] >= 0
    assert r["total_cache_lookup_time_s"] >= 0
    assert r["total_fitness_aggregation_time_s"] >= 0


def test_fold_specific_cache_key_separates_model_partition_and_seed(folds):
    masks = [np.arange(12) < 6 for _ in folds]
    ranks = [np.arange(12)[::-1] for _ in folds]
    canonical = np.zeros(12, bool)
    canonical[0:4] = True

    base = FoldSpecificCVEvaluator(
        folds, masks, ranks, 0.95, 30, 1, 10,
        partition_id="partition-a")
    keys = {
        "base": base._key(canonical),
        "partition": FoldSpecificCVEvaluator(
            folds, masks, ranks, 0.95, 30, 1, 10,
            partition_id="partition-b")._key(canonical),
        "seed": FoldSpecificCVEvaluator(
            folds, masks, ranks, 0.95, 30, 2, 10,
            partition_id="partition-a")._key(canonical),
        "trees": FoldSpecificCVEvaluator(
            folds, masks, ranks, 0.95, 30, 1, 11,
            partition_id="partition-a")._key(canonical),
        "alpha": FoldSpecificCVEvaluator(
            folds, masks, ranks, 0.90, 30, 1, 10,
            partition_id="partition-a")._key(canonical),
        "eligibility": FoldSpecificCVEvaluator(
            folds, [np.arange(12) < 5 for _ in folds], ranks,
            0.95, 30, 1, 10, partition_id="partition-a")._key(canonical),
    }
    assert len(set(keys.values())) == len(keys)


def test_exact_fit_cache_reuses_and_matches_baseline_exactly(folds):
    masks = [np.arange(12) < 4 for _ in folds]
    ranks = [np.arange(12)[::-1] for _ in folds]
    baseline = FoldSpecificCVEvaluator(
        folds, masks, ranks, 0.95, 30, 1, 10,
        partition_id="exact-reuse-a", partition_fingerprint="partition-a",
        exact_fit_cache=False)
    optimized = FoldSpecificCVEvaluator(
        folds, masks, ranks, 0.95, 30, 1, 10,
        partition_id="exact-reuse-a", partition_fingerprint="partition-a",
        exact_fit_cache=True)

    m1 = np.zeros(12, bool); m1[0:3] = True
    m2 = np.zeros(12, bool); m2[0:3] = True; m2[10] = True

    baseline_f1 = baseline(m1)
    baseline_f2 = baseline(m2)
    optimized_f1 = optimized(m1)
    optimized_f2 = optimized(m2)

    assert optimized_f1 == pytest.approx(baseline_f1)
    assert optimized_f2 == pytest.approx(baseline_f2)
    assert optimized.n_fitted_model_reuses == 3
    assert optimized.n_classifier_fits == 3


def test_exact_fit_cache_separates_masks_seeds_partitions_and_config(folds):
    masks = [np.arange(12) < 10 for _ in folds]
    ranks = [np.arange(12)[::-1] for _ in folds]
    def evaluator(mask, seed, partition, trees, n_jobs=1):
        e = FoldSpecificCVEvaluator(
            folds, masks, ranks, 0.95, 30, seed, trees,
            partition_id=partition, partition_fingerprint=partition,
            exact_fit_cache=True, n_jobs=n_jobs)
        effective = e.repair_effective(mask, 0)
        return e._model_fit_key(folds[0][0], np.array([0, 1]), np.array([0, 1]),
                                effective, 0)

    base_mask = np.zeros(12, bool); base_mask[0:3] = True
    keys = {
        "base": evaluator(base_mask, 1, "partition-a", 10),
        "mask": evaluator(np.r_[np.array([1, 1, 1]), np.zeros(9, bool)], 1, "partition-a", 10),
        "seed": evaluator(base_mask, 2, "partition-a", 10),
        "partition": evaluator(base_mask, 1, "partition-b", 10),
        "trees": evaluator(base_mask, 1, "partition-a", 11),
        "n_jobs": evaluator(base_mask, 1, "partition-a", 10, n_jobs=2),
    }
    assert len(set(keys.values())) == len(keys)


def test_exact_fit_cache_disabled_by_default(folds):
    masks = [np.ones(12, bool) for _ in folds]
    ranks = [np.arange(12)[::-1] for _ in folds]
    e = FoldSpecificCVEvaluator(
        folds, masks, ranks, 0.95, 30, 1, 10,
        partition_id="default-option", partition_fingerprint="default-option")
    m = np.zeros(12, bool); m[0:3] = True
    e(m)
    assert not e.exact_fit_cache
    assert not e.fitted_model_cache
    assert e.n_classifier_fits == 3


def test_rf_roles():
    from pathlib import Path
    import yaml
    from src.feature_selection.fitness import make_fitness_classifier
    from src.models.factory import make_final
    assert make_fitness_classifier(1).n_estimators == 300
    assert make_final("random_forest", 1).n_estimators == 300
    root = Path(__file__).resolve().parents[1]
    protocol = yaml.safe_load((root / "configs" / "protocol_config.yaml").read_text())
    fitness = protocol["feature_selection"]["fitness_n_estimators"]
    assert protocol["models"]["fitness_rf_trees"] == fitness == 300
    assert protocol["models"]["inner_validation_rf_trees"] == 300
    assert protocol["models"]["final_rf_trees"] == 300
