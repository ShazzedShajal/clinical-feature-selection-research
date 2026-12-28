"""Binary metaheuristic wrappers: BPSO, BGWO, BGA.

Shared conventions
- A solution is a boolean vector over the m candidate predictors (position j ->
  candidate predictor j; mapping to original predictors via the evaluator).
- Initialisation: each bit ~ Bernoulli(0.5).
- Non-empty repair: an all-zero vector gets one uniformly random bit set to 1
  (applied before every evaluation, identical for all algorithms).
- Budget: run until the evaluator raises BudgetExhausted (B unique classifier
  evaluations) or a hard cap of max_iter iterations (safety stop for fully
  converged populations; the actual evaluation count is always reported).
- Schedules that need a horizon (PSO inertia, GWO 'a') use T = ceil(B / pop).
- Randomness comes only from numpy Generator(seed) -> deterministic given seed.
"""
from __future__ import annotations

import math

import numpy as np

from .fitness import BudgetExhausted


def request_batches(evaluator, pop: int):
    """Return deterministic candidate-request batch sizes for one optimizer run.

    The initial population is always requested as one batch. Subsequent batches
    use the same population size, except for the final partial batch.
    """
    pop = int(pop)
    budget = int(evaluator.budget)
    if pop <= 0:
        raise ValueError("Optimizer population must be positive.")
    if budget <= 0:
        raise ValueError("Optimizer candidate budget must be positive.")
    initial = min(pop, budget)
    remaining = budget - initial
    batches = [initial]
    while remaining:
        batch = min(pop, remaining)
        batches.append(batch)
        remaining -= batch
    return batches


def repair(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    if not x.any():
        x = x.copy()
        x[rng.integers(len(x))] = True
    return x


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


class _Tracker:
    def __init__(self):
        self.best_x, self.best_f, self.iterations = None, np.inf, 0

    def update(self, x, f):
        if f < self.best_f:
            self.best_f, self.best_x = f, x.copy()


def _result(tr, ev, name, params, stop_reason):
    if tr.best_x is None:
        raise RuntimeError("Optimizer exhausted before finding any candidate.")
    if hasattr(ev, "_key"):
        cache_key = ev._key(tr.best_x)
    else:
        cache_key = np.packbits(tr.best_x).tobytes()
    if hasattr(ev, "repair_effective"):
        effective_feature_counts = [
            int(ev.repair_effective(tr.best_x, fold).sum())
            for fold in range(len(ev.inner_folds))
        ]
    elif hasattr(ev, "full_mask"):
        effective_feature_counts = [int(ev.full_mask(tr.best_x).sum())]
    else:
        effective_feature_counts = [int(np.asarray(tr.best_x, dtype=bool).sum())]
    rf_times = getattr(ev, "rf_fit_times_s", [])
    candidate_times = getattr(ev, "candidate_eval_times_s", [])
    cache_lookup_times = getattr(ev, "cache_lookup_times_s", [])
    aggregation_times = getattr(ev, "fitness_aggregation_times_s", [])
    rf_intervals = getattr(ev, "rf_fit_intervals_ns", [])
    candidate_intervals = getattr(ev, "candidate_eval_intervals_ns", [])
    total_rf = float(sum(rf_times))
    total_candidate = float(sum(candidate_times))
    total_cache_lookup = float(sum(cache_lookup_times))
    total_aggregation = float(sum(aggregation_times))
    return {"optimizer": name, "best_mask": tr.best_x, "best_fitness": float(tr.best_f),
            "best_inner_mcc": float(ev.cache[cache_key][1]),
            "best_effective_features_mean": float(np.mean(effective_feature_counts)),
            "p_total": int(getattr(ev, "p_total", getattr(ev, "m", len(tr.best_x)))),
            "n_evals": ev.n_evals, "n_requests": ev.n_requests,
            "n_unique": ev.n_unique, "n_cache_hits": ev.n_cache_hits,
            "n_classifier_fits": ev.n_classifier_fits, "n_degenerate_mcc": ev.n_degenerate,
            "n_fitted_model_reuses": getattr(ev, "n_fitted_model_reuses", 0),
            "total_rf_fit_time_s": total_rf,
            "mean_rf_fit_time_s": (total_rf / len(rf_times)) if rf_times else 0.0,
            "total_candidate_eval_time_s": total_candidate,
            "mean_candidate_eval_time_s": (
                total_candidate / len(candidate_times)) if candidate_times else 0.0,
            "total_cache_lookup_time_s": total_cache_lookup,
            "mean_cache_lookup_time_s": (
                total_cache_lookup / len(cache_lookup_times)) if cache_lookup_times else 0.0,
            "total_fitness_aggregation_time_s": total_aggregation,
            "mean_fitness_aggregation_time_s": (
                total_aggregation / len(aggregation_times)) if aggregation_times else 0.0,
            "candidate_fitness_intervals_ns": [
                {"start_ns": start, "end_ns": end}
                for start, end in candidate_intervals
            ],
            "rf_fit_intervals_ns": [
                {"start_ns": start, "end_ns": end}
                for start, end in rf_intervals
            ],
            "iterations": tr.iterations, "stop_reason": stop_reason,
            "convergence": list(ev.history), "params": params}


BPSO_DEFAULTS = dict(pop=20, w_max=0.9, w_min=0.4, c1=2.0, c2=2.0, v_max=6.0)


def bpso(ev, seed: int, pop=20, w_max=0.9, w_min=0.4, c1=2.0, c2=2.0, v_max=6.0, max_iter_factor=5):
    """Binary PSO (Kennedy & Eberhart 1997 style) with S-shaped sigmoid transfer.
    v <- w v + c1 r1 (pbest - x) + c2 r2 (gbest - x); v clipped to [-v_max, v_max];
    x_j <- 1 if U(0,1) < sigmoid(v_j) else 0. Inertia w decreases linearly
    w_max -> w_min over T iterations. Velocities initialised U(-1, 1)."""
    rng = np.random.default_rng(seed)
    m = ev.m
    batches = request_batches(ev, pop)
    initial_batch = batches[0]
    T = math.ceil(ev.budget / pop)
    params = dict(pop=pop, w_max=w_max, w_min=w_min, c1=c1, c2=c2, v_max=v_max,
                  transfer="S-shaped sigmoid", T_schedule=T, init="Bernoulli(0.5)")
    tr = _Tracker()
    X = np.array([repair(rng.random(m) < 0.5, rng) for _ in range(pop)])
    V = rng.uniform(-1, 1, (pop, m))
    pbest, pbest_f = X.copy(), np.full(pop, np.inf)
    stop = "max_iter"
    try:
        for i in range(initial_batch):
            if ev.n_requests >= ev.budget:
                break
            f = ev(X[i]); pbest_f[i] = f; tr.update(X[i], f)
        for t, batch in zip(range(T * max_iter_factor), batches[1:]):
            if ev.n_requests >= ev.budget:
                stop = "budget"
                break
            tr.iterations = t + 1
            w = w_max - (w_max - w_min) * min(t, T - 1) / max(T - 1, 1)
            g = tr.best_x.astype(float)
            r1, r2 = rng.random((pop, m)), rng.random((pop, m))
            Xf = X.astype(float)
            V = w * V + c1 * r1 * (pbest.astype(float) - Xf) + c2 * r2 * (g - Xf)
            V = np.clip(V, -v_max, v_max)
            X = rng.random((pop, m)) < _sigmoid(V)
            for i in range(min(batch, pop)):
                if ev.n_requests >= ev.budget:
                    break
                X[i] = repair(X[i], rng)
                f = ev(X[i]); tr.update(X[i], f)
                if f < pbest_f[i]:
                    pbest_f[i], pbest[i] = f, X[i].copy()
            if ev.n_requests >= ev.budget:
                stop = "budget"
    except BudgetExhausted:
        stop = "budget"
    return _result(tr, ev, "bpso", params, stop)


def bgwo(ev, seed: int, pop=20, max_iter_factor=5):
    """Binary GWO, approach 2 of Emary, Zawbaa & Hassanien (2016): continuous GWO
    update X = (X1 + X2 + X3)/3 using alpha/beta/delta leaders, with
    X_k = X_leader - A_k * |C_k * X_leader - X|, A = 2a r1 - a, C = 2 r2, and a
    decreasing linearly 2 -> 0 over T; then binarised by
    x_j = 1 if U(0,1) < sigmoid(10 (X_j - 0.5)) else 0."""
    rng = np.random.default_rng(seed)
    m = ev.m
    batches = request_batches(ev, pop)
    initial_batch = batches[0]
    T = math.ceil(ev.budget / pop)
    params = dict(pop=pop, a_schedule="linear 2->0", T_schedule=T,
                  transfer="sigmoid(10*(x-0.5))", variant="Emary2016 bGWO2", init="Bernoulli(0.5)")
    tr = _Tracker()
    X = np.array([repair(rng.random(m) < 0.5, rng) for _ in range(pop)])
    F = np.full(pop, np.inf)
    stop = "max_iter"
    try:
        for i in range(initial_batch):
            if ev.n_requests >= ev.budget:
                break
            F[i] = ev(X[i]); tr.update(X[i], F[i])
        for t, batch in zip(range(T * max_iter_factor), batches[1:]):
            if ev.n_requests >= ev.budget:
                stop = "budget"
                break
            tr.iterations = t + 1
            a = 2.0 - 2.0 * min(t, T) / T
            order = np.argsort(F, kind="stable")
            leaders = [X[order[k]].astype(float) for k in range(3)]
            Xf = X.astype(float)
            parts = []
            for L in leaders:
                A = 2 * a * rng.random((pop, m)) - a
                C = 2 * rng.random((pop, m))
                parts.append(L - A * np.abs(C * L - Xf))
            Xc = sum(parts) / 3.0
            X = rng.random((pop, m)) < _sigmoid(10 * (Xc - 0.5))
            for i in range(min(batch, pop)):
                if ev.n_requests >= ev.budget:
                    break
                X[i] = repair(X[i], rng)
                F[i] = ev(X[i]); tr.update(X[i], F[i])
            if ev.n_requests >= ev.budget:
                stop = "budget"
    except BudgetExhausted:
        stop = "budget"
    return _result(tr, ev, "bgwo", params, stop)


def bga(ev, seed: int, pop=20, tournament=3, p_cx=0.9, p_mut=None, elite=2, max_iter_factor=5):
    """Generational binary GA: tournament selection (size 3), uniform crossover
    (rate 0.9), independent bit-flip mutation (rate 1/m), elitism (2 best copied
    unchanged), full generational replacement of the rest."""
    rng = np.random.default_rng(seed)
    m = ev.m
    p_mut = (1.0 / m) if p_mut is None else p_mut
    batches = request_batches(ev, pop)
    initial_batch = batches[0]
    T = math.ceil(ev.budget / pop)
    params = dict(pop=pop, selection=f"tournament k={tournament}", crossover="uniform",
                  p_cx=p_cx, mutation="bit-flip", p_mut=p_mut, elite=elite,
                  replacement="generational + elitism", init="Bernoulli(0.5)")
    tr = _Tracker()
    X = np.array([repair(rng.random(m) < 0.5, rng) for _ in range(pop)])
    F = np.full(pop, np.inf)
    stop = "max_iter"

    def pick():
        c = rng.integers(pop, size=tournament)
        return X[c[np.argmin(F[c])]]
    try:
        for i in range(initial_batch):
            if ev.n_requests >= ev.budget:
                break
            F[i] = ev(X[i]); tr.update(X[i], F[i])
        for t, batch in zip(range(T * max_iter_factor), batches[1:]):
            if ev.n_requests >= ev.budget:
                stop = "budget"
                break
            tr.iterations = t + 1
            order = np.argsort(F, kind="stable")
            newX = [X[order[k]].copy() for k in range(elite)]
            newF = [F[order[k]] for k in range(elite)]
            while len(newX) < pop:
                a, b = pick(), pick()
                if rng.random() < p_cx:
                    u = rng.random(m) < 0.5
                    c1, c2 = np.where(u, a, b), np.where(u, b, a)
                else:
                    c1, c2 = a.copy(), b.copy()
                for c in (c1, c2):
                    if len(newX) >= pop:
                        break
                    c = c ^ (rng.random(m) < p_mut)
                    newX.append(repair(c, rng)); newF.append(np.inf)
            X = np.array(newX); F = np.array(newF)
            # Elites are carried forward; request them from the evaluator so
            # each scheduled batch is fully accounted for (normally cache hits).
            for i in range(min(elite, batch)):
                if ev.n_requests >= ev.budget:
                    break
                F[i] = ev(X[i])
                tr.update(X[i], F[i])
            for i in range(elite, pop):
                if ev.n_requests >= ev.budget or i >= batch:
                    break
                F[i] = ev(X[i]); tr.update(X[i], F[i])
            if ev.n_requests >= ev.budget:
                stop = "budget"
    except BudgetExhausted:
        stop = "budget"
    return _result(tr, ev, "bga", params, stop)


OPTIMIZERS = {"bpso": bpso, "bgwo": bgwo, "bga": bga}
