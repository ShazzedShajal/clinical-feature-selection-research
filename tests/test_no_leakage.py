"""Integration test: corrupting outer-test predictors and labels must not change
any selection decision (MI k, prefilter, wrapper subsets) of that outer fold."""
import numpy as np
import json
from src.data.synthetic import make_mixed
from src.evaluation.nested_cv import run_outer_fold, run_outer_fold_protocol
from src.reporting.analyze import load_units, main as run_analysis
import tempfile
from pathlib import Path

CFG = dict(global_seed=7, inner_splits=3, fitness_n_estimators=10, mi_k_fractions=(0.25, 0.5, 0.75),
           prefilter_fraction=0.5, prefilter_min=3, optimizers=["bpso", "bgwo", "bga"], alphas=[0.95],
           optimizer_runs=2, budget=12, pop=4, final_models=["random_forest"],
           per_run_eval_model="random_forest", shap_models=["random_forest"])

def test_outer_test_corruption_does_not_change_selection():
    X, y, ft = make_mixed(n=150, n_num=6, n_cat=4, seed=5)
    idx = np.arange(150); te = idx[::5]; tr = np.setdiff1d(idx, te)
    r1 = run_outer_fold("syn", X, y, ft, 0, 0, tr, te, CFG, log=lambda *a: None)
    X2, y2 = X.copy(), y.copy()
    for c in X2.columns:
        X2.loc[te, c] = 999.0 if ft[c] == "numeric" else "GARBAGE"
    y2[te] = 1 - y2[te]
    r2 = run_outer_fold("syn", X2, y2, ft, 0, 0, tr, te, CFG, log=lambda *a: None)
    s1 = [(s["method"], s["run"], s["selected"]) for s in r1["selections"]]
    s2 = [(s["method"], s["run"], s["selected"]) for s in r2["selections"]]
    assert s1 == s2
    assert r1["prefilter"] == r2["prefilter"]
    assert {s["method"] for s in r1["selections"]} == {"ALL","MI","BPSO","BGWO","BGA","MI+BPSO","MI+BGWO","MI+BGA"}
    assert len(r1["shap"]) == 8


def test_protocol_nested_workflow_smoke(monkeypatch):
    import src.evaluation.nested_cv as nested_cv
    import src.feature_selection.fitness as fitness_module

    X, y, ft = make_mixed(n=120, n_num=6, n_cat=4, n_informative=6, seed=8)
    idx = np.arange(120); te = idx[::5]; tr = np.setdiff1d(idx, te)
    cfg = dict(global_seed=7, inner_splits=3, fitness_splits=3,
               fitness_n_estimators=50, optimizers=["bpso", "bgwo", "bga"],
               alpha_primary=0.95, optimizer_runs=1, budget=12, pop=4,
               inner_validation_rf_trees=50, final_rf_trees=50)
    observed_trees = {"fitness": [], "validation_and_final": []}
    original_fitness_factory = nested_cv.make_fitness_classifier
    original_evaluator_fitness_factory = fitness_module.make_fitness_classifier
    original_final_factory = nested_cv.make_final

    def recording_fitness_factory(seed, n_estimators=300, n_jobs=1):
        observed_trees["fitness"].append(n_estimators)
        return original_fitness_factory(seed, n_estimators, n_jobs)

    def recording_evaluator_fitness_factory(seed, n_estimators=300, n_jobs=1):
        observed_trees["fitness"].append(n_estimators)
        return original_evaluator_fitness_factory(seed, n_estimators, n_jobs)

    def recording_final_factory(name, seed, n_estimators=None):
        model = original_final_factory(name, seed, n_estimators)
        if name == "random_forest":
            observed_trees["validation_and_final"].append(
                model.get_params()["n_estimators"]
            )
        return model

    monkeypatch.setattr(nested_cv, "make_fitness_classifier", recording_fitness_factory)
    monkeypatch.setattr(
        fitness_module,
        "make_fitness_classifier",
        recording_evaluator_fitness_factory,
    )
    monkeypatch.setattr(nested_cv, "make_final", recording_final_factory)
    r = run_outer_fold_protocol("syn", X, y, ft, 0, 0, tr, te, cfg,
                                log=lambda *a: None)
    assert set(observed_trees["fitness"]) == {50}
    assert set(observed_trees["validation_and_final"]) == {50}
    assert {row["n_estimators"] for row in r["optimizer_runs"]} == {50}
    assert {row["n_estimators"] for row in r["inner_validation"]} == {50}
    assert r["selected_optimizer"] in cfg["optimizers"]
    assert r["selected_mask"]
    assert r["outer_run_requests"]
    assert "canonical_selected_chromosome" in r
    assert "effective_selected_mask" in r
    assert r["pipeline"] == "protocol"
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "r0_f0.json").write_text(json.dumps(r))
        units = load_units(d)
        assert len(units) == 1
        unit = units[0]
        assert unit["canonical_selected_chromosome"]
        assert unit["effective_selected_mask"]
        assert len(unit["metrics"]) == 8
        assert all("n_selected" in m for m in unit["metrics"])


def test_protocol_eight_method_dispatch_smoke():
    X, y, ft = make_mixed(n=120, n_num=6, n_cat=4, n_informative=6, seed=8)
    idx = np.arange(120); te = idx[::5]; tr = np.setdiff1d(idx, te)
    cfg = dict(global_seed=7, inner_splits=3, fitness_splits=3,
               fitness_n_estimators=50, optimizers=["bpso", "bgwo", "bga"],
               alpha_primary=0.95, optimizer_runs=1, budget=12, pop=4,
               inner_validation_rf_trees=50, final_rf_trees=50)
    r = run_outer_fold_protocol("synthetic", X, y, ft, 0, 0, tr, te, cfg,
                                log=lambda *a: None)
    methods = {m["method"] for m in r["metrics"]}
    assert {"ALL", "MI", "BPSO", "BGWO", "BGA",
            "MI+BPSO", "MI+BGWO", "MI+BGA"} <= methods


def test_protocol_split_manifests_cover_outer_inner_fitness():
    X, y, ft = make_mixed(n=120, n_num=6, n_cat=4, n_informative=6, seed=8)
    idx = np.arange(120); te = idx[::5]; tr = np.setdiff1d(idx, te)
    cfg = dict(global_seed=7, inner_splits=3, fitness_splits=3,
               fitness_n_estimators=50, optimizers=["bpso", "bgwo", "bga"],
               alpha_primary=0.95, optimizer_runs=1, budget=12, pop=4,
               inner_validation_rf_trees=50, final_rf_trees=50)
    r = run_outer_fold_protocol("synthetic", X, y, ft, 0, 0, tr, te, cfg,
                                log=lambda *a: None)
    manifests = r["split_manifests"]
    roles = {m["partition_role"] for m in manifests}
    assert roles == {"outer_test", "inner", "fitness", "outer_fitness"}
    assert any(m["partition_role"] == "outer_test" and m["validation_row_identifiers"] == te.tolist()
               for m in manifests)
    fitness = [m for m in manifests if m["partition_role"] == "fitness"]
    assert len(fitness) == cfg["inner_splits"] * cfg["fitness_splits"]
    assert all(m["train_partition_hash"] for m in fitness)
    assert all(m["validation_partition_hash"] for m in fitness)


def test_outer_test_vault_rejects_prematerialization_and_second_access():
    import pandas as pd
    from src.evaluation.outer_test_guard import OuterTestVault, OuterTestAccessError
    X = pd.DataFrame({"x": range(6)})
    y = np.arange(6)
    vault = OuterTestVault(X, y, [4, 5])
    try:
        vault.materialize_once()
        assert False, "unauthorized outer-test access should fail"
    except OuterTestAccessError:
        pass
    vault.authorize()
    vault.materialize_once()
    try:
        vault.materialize_once()
        assert False, "second outer-test materialization should fail"
    except OuterTestAccessError:
        pass
    try:
        vault.authorize()
        assert False, "authorization after materialization should fail"
    except OuterTestAccessError:
        pass

    fresh = OuterTestVault(X, y, [4, 5])
    fresh.authorize()
    try:
        fresh.authorize()
        assert False, "authorization should be granted exactly once"
    except OuterTestAccessError:
        pass


def test_phase313_real_data_smoke_evidence():
    import json
    from pathlib import Path
    evidence_path = (Path(__file__).resolve().parents[1] /
                     "experiments" / "phase313_smoke_evidence.json")
    if not evidence_path.exists():
        raise AssertionError("Phase 3.13 smoke evidence file is missing")
    evidence = json.loads(evidence_path.read_text())
    assert evidence["category"] == "minimal_real_data_smoke"
    assert evidence["rf_config"] == {"fitness": 300, "inner_validation": 300, "final": 300}
    expected = {"ALL", "MI", "BPSO", "BGWO", "BGA",
                "MI+BPSO", "MI+BGWO", "MI+BGA"}
    units = {u["dataset"]: u for u in evidence["units"]}
    assert set(units) == {"early_diabetes_uci_529", "cleveland_uci_45"}
    for unit in units.values():
        assert unit["status"] == "complete"
        assert set(unit["methods"]) == expected
        assert unit["finalization_status"] == "complete"
        assert unit["outer_test_access"]["materialized"]
        assert unit["outer_test_access"]["materialization_count"] == 1


def test_binary_metrics_edge_and_invalid_inputs():
    from src.evaluation.metrics import binary_metrics
    single = binary_metrics([0, 0, 0], [0, 0, 0], [0.1, 0.2, 0.3])
    assert single["roc_auc"] is None
    assert single["average_precision"] is None
    for args in (([], [], []),
                 ([0, 1], [0], [0.1, 0.9]),
                 ([0, 2], [0, 1], [0.1, 0.9])):
        try:
            binary_metrics(*args)
            assert False, "invalid metric inputs should fail"
        except ValueError:
            pass


def test_protocol_serialization_to_analysis():
    X, y, ft = make_mixed(n=120, n_num=6, n_cat=4, n_informative=6, seed=8)
    idx = np.arange(120); te = idx[::5]; tr = np.setdiff1d(idx, te)
    cfg = dict(global_seed=7, inner_splits=3, fitness_splits=3,
               fitness_n_estimators=50, optimizers=["bpso", "bgwo", "bga"],
               alpha_primary=0.95, optimizer_runs=1, budget=12, pop=4,
               inner_validation_rf_trees=50, final_rf_trees=50)
    r = run_outer_fold_protocol("synthetic", X, y, ft, 0, 0, tr, te, cfg,
                                log=lambda *a: None)
    r.update(experiment="primary", complete=True, config=cfg)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "primary").mkdir()
        (root / "primary" / "r0_f0.json").write_text(json.dumps(r))
        run_analysis(root, root / "out", alpha_primary=0.95)
        assert (root / "out" / "statistical_analysis.md").exists()
