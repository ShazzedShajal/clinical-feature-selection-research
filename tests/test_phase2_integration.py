import importlib.util
from pathlib import Path
import numpy as np

from src.preprocessing.fold_safe import fit_transform_fold


def load_runner():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "phase2_run_experiments",
        root / "experiments" / "run_experiments.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_runner_dispatches_protocol(monkeypatch, tmp_path):
    runner = load_runner()
    called = {}

    monkeypatch.setattr(runner, "load_dataset",
                        lambda ds, synthetic: (object(), object(), {}))

    def fake_protocol(*args, **kwargs):
        called["protocol"] = True
        return {"selected_mask": ["a"], "complete": True, "status": "ok"}

    monkeypatch.setattr(runner, "run_outer_fold_protocol", fake_protocol)
    out = tmp_path / "unit.json"
    result = runner.run_unit(
        "primary", "synthetic", 0, 0, [0], [1],
        {}, out, tmp_path, False, "protocol")
    assert result["status"] == "ok"
    assert called["protocol"]
    assert out.exists()


def test_cleveland_official_load_and_fold_safe_preprocessing():
    runner = load_runner()
    X, y, ft = runner.load_dataset("cleveland_uci_45", synthetic=False)
    assert len(X) == 303
    assert set(np.unique(y)) == {0, 1}
    assert ft["ca"] == "categorical"
    assert ft["thal"] == "categorical"
    tr = X.iloc[:240].reset_index(drop=True)
    va = X.iloc[240:].reset_index(drop=True)
    fm = fit_transform_fold(tr, va, ft)
    assert fm.X_train.shape[0] == 240
    assert fm.X_test.shape[0] == 63


def test_runner_outer_splits_match_shared_helpers():
    runner = load_runner()
    P = runner.yaml.safe_load(open(runner.ROOT / "configs" / "protocol_config.yaml"))
    X, y, _ = runner.load_dataset("early_diabetes_uci_529", False)
    from src.splits import diabetes_outer_splits
    actual = diabetes_outer_splits(X, y,
                                   P["validation"]["outer_splits"],
                                   P["validation"]["outer_repeats"],
                                   P["validation"]["outer_seed"])
    for repeat, fold, tr, va in actual:
        assert len(set(tr) & set(va)) == 0
        assert set(y[tr]) == {0, 1}
        assert set(y[va]) == {0, 1}


def test_protocol_completion_report(tmp_path):
    from src.reporting.analyze import protocol_completion_report
    (tmp_path / "primary").mkdir()
    (tmp_path / "primary" / "r0_f0.json").write_text(
        '{"complete": false, "dataset": "diabetes"}')
    report = protocol_completion_report(tmp_path)
    assert len(report) == 1
    assert report.iloc[0].status == "incomplete"


def test_failed_unit_not_complete(tmp_path):
    from src.reporting.analyze import protocol_completion_report
    (tmp_path / "primary").mkdir()
    (tmp_path / "primary" / "r0_f0.json").write_text(
        '{"complete": false, "status": "failed", "error": "boom"}')
    report = protocol_completion_report(tmp_path)
    assert report.iloc[0].status == "failed"


def test_partition_fingerprint_stable():
    from src.splits import partition_fingerprint
    assert partition_fingerprint([3, 1, 2]) == partition_fingerprint([1, 2, 3])
    assert partition_fingerprint([1, 2]) != partition_fingerprint([1, 3])


def test_protocol_unit_status_enumerates_missing_failed_incomplete_and_metrics(tmp_path):
    from src.reporting.analyze import protocol_unit_status
    ds = ["dataset_a"]
    (tmp_path / "primary" / ds[0]).mkdir(parents=True)
    (tmp_path / "primary" / ds[0] / "r0_f0.json").write_text(
        '{"complete": false, "status": "failed", "error": "boom"}')
    (tmp_path / "primary" / ds[0] / "r0_f1.json").write_text(
        '{"complete": false, "status": "incomplete"}')
    (tmp_path / "primary" / ds[0] / "r0_f2.json").write_text(
        '{"complete": true, "metrics": [{"mcc": 1.0}]}')
    report = protocol_unit_status(tmp_path, datasets=ds, repeats=(0,), folds=range(5),
                                 sensitivity_alphas=(0.90, 0.98))
    primary = report[report.experiment == "primary"]
    statuses = set(primary.status)
    assert {"failed", "incomplete", "missing_metrics", "missing"} <= statuses
