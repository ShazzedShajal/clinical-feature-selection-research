import hashlib
import importlib.util
import json
import queue
import time
from pathlib import Path


def load_runner():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "production_pilot_run_experiments",
        root / "experiments" / "run_experiments.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _file_snapshot(root: Path):
    paths = [
        root / "experiments" / "experiment_manifest.csv",
        root / "experiments" / "expected_unit_manifest.csv",
        root / "experiments" / "expected_unit_manifest.csv",
    ]
    snapshot = {}
    for path in paths:
        if path.exists():
            snapshot[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
        else:
            snapshot[path.relative_to(root).as_posix()] = None
    return snapshot


def _production_result_snapshot(root: Path):
    base = root / "experiments" / "results_raw"
    if not base.exists():
        return {}
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in base.rglob("*.json")
    }


def test_isolated_pilot_executes_exactly_one_unit(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    manifest_before = _file_snapshot(root)
    results_before = _production_result_snapshot(root)
    output = tmp_path / "isolated-pilot"

    monkeypatch.setattr(runner, "_rss_mb", lambda: 128.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 128.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [
            (0, 0, [0], [1]),
            (0, 1, [0], [1]),
        ],
    )

    calls = []

    def fake_protocol(ds, X, y, ft, repeat, fold, tr, te, cfg, log=None):
        calls.append((ds, repeat, fold, cfg["alpha_primary"]))
        log("[PILOT] test stage")
        return {
            "complete": True,
            "dataset": ds,
            "repeat": repeat,
            "fold": fold,
            "metrics": [],
        }

    monkeypatch.setattr(runner, "run_outer_fold_protocol", fake_protocol)
    def run_direct(ds, X, y, ft, repeat, fold, tr, te, cfg,
                   max_minutes, progress=None):
        result = fake_protocol(ds, X, y, ft, repeat, fold, tr, te, cfg,
                               log=progress)
        return result, 0.01

    monkeypatch.setattr(runner, "_run_protocol_with_timeout", run_direct)
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "alphas": [0.95],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }

    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output)

    assert result["status"] == "ok"
    assert calls == [("early_diabetes_uci_529", 0, 0, 0.95)]
    target = output / "results_raw" / "primary" / "early_diabetes_uci_529" / "r0_f0.json"
    assert target.exists()
    unit = json.loads(target.read_text())
    assert unit["complete"] is True

    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["status"] == "COMPLETE"
    assert report["complete"] is True
    assert report["runtime_s"] >= 0
    assert report["fold_runtime_s"] >= 0
    assert report["peak_rss_mb"] >= 128.0
    assert (output / "rss_samples.jsonl").exists()
    assert (output / "progress.jsonl").exists()
    assert (output / "pilot_config.json").exists()
    assert not (root / "experiments" / "experiment_manifest.csv").exists() or \
        _file_snapshot(root)["experiments/experiment_manifest.csv"] == \
        manifest_before["experiments/experiment_manifest.csv"]
    assert _file_snapshot(root)["experiments/expected_unit_manifest.csv"] == \
        manifest_before["experiments/expected_unit_manifest.csv"]
    assert _production_result_snapshot(root) == results_before


def test_failed_and_interrupted_pilots_cannot_be_complete(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }

    monkeypatch.setattr(runner, "_rss_mb", lambda: 96.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 96.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )

    def fail(*args, **kwargs):
        raise RuntimeError("mock failure")

    monkeypatch.setattr(runner, "run_outer_fold_protocol", fail)
    monkeypatch.setattr(
        runner,
        "_run_protocol_with_timeout",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("mock failure")),
    )
    failed_output = tmp_path / "failed"
    failed = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, failed_output)
    assert failed["status"] == "failed"
    failed_unit = json.loads(
        (failed_output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text())
    assert failed_unit["complete"] is False
    failed_report = json.loads(
        (failed_output / "PILOT_REPORT.json").read_text())
    assert failed_report["complete"] is False
    assert failed_report["status"] == "FAILED"

    interrupted_output = tmp_path / "interrupted"

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(runner, "run_outer_fold_protocol", interrupt)
    monkeypatch.setattr(
        runner,
        "_run_protocol_with_timeout",
        lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    interrupted = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, interrupted_output)
    assert interrupted["status"] == "interrupted"
    interrupted_unit = json.loads(
        (interrupted_output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text())
    assert interrupted_unit["complete"] is False
    interrupted_report = json.loads(
        (interrupted_output / "PILOT_REPORT.json").read_text())
    assert interrupted_report["complete"] is False
    assert interrupted_report["status"] == "INTERRUPTED"


def test_pilot_output_cannot_target_production_locations(tmp_path):
    runner = load_runner()
    forbidden = [
        runner.ROOT,
        runner.ROOT / "experiments" / "results_raw",
        runner.ROOT / "experiments" / "logs",
        runner.ROOT / "experiments" / "configs",
    ]
    for output in forbidden:
        try:
            runner.validate_pilot_output(output)
        except ValueError:
            continue
        raise AssertionError(f"Production location accepted: {output}")


def test_timeout_status_and_no_false_completion(monkeypatch, tmp_path):
    runner = load_runner()
    root = runner.ROOT
    P = runner.yaml.safe_load(
        open(root / "configs" / "protocol_config.yaml"))
    cfg = {
        "global_seed": P["global_seed"],
        "inner_splits": 3,
        "fitness_splits": 3,
        "fitness_n_estimators": 300,
        "inner_validation_rf_trees": 300,
        "final_rf_trees": 300,
        "optimizers": ["bpso", "bgwo", "bga"],
        "optimizer_runs": 3,
        "budget": 300,
        "alpha_primary": 0.95,
        "pop": 20,
    }
    manifest_before = _file_snapshot(root)
    results_before = _production_result_snapshot(root)

    monkeypatch.setattr(runner, "_rss_mb", lambda: 64.0)
    monkeypatch.setattr(runner, "_rss_tree_mb", lambda: 64.0)
    monkeypatch.setattr(
        runner, "load_dataset",
        lambda ds, synthetic: (object(), object(), {}),
    )
    class Feasible:
        feasible = True

    monkeypatch.setattr(
        runner, "diabetes_repeated_nested_preflight",
        lambda *args, **kwargs: Feasible(),
    )
    monkeypatch.setattr(
        runner, "diabetes_outer_splits",
        lambda X, y, splits, repeats, seed: [(0, 0, [0], [1])],
    )

    def timeout(*args, **kwargs):
        raise runner._PilotTimeout(0.125, 0.0020833333333333333)

    monkeypatch.setattr(runner, "_run_protocol_with_timeout", timeout)
    output = tmp_path / "timeout-pilot"
    result = runner.run_production_pilot(
        "early_diabetes_uci_529", 0, 0, 0.95, cfg, P, output,
        max_minutes=0.0020833333333333333)

    assert result["status"] == "timeout"
    unit = json.loads(
        (output / "results_raw" / "primary" /
         "early_diabetes_uci_529" / "r0_f0.json").read_text())
    assert unit["complete"] is False
    assert unit["status"] == "timeout"
    report = json.loads((output / "PILOT_REPORT.json").read_text())
    assert report["status"] == "TIMEOUT"
    assert report["complete"] is False
    assert report["elapsed_s"] >= 0
    assert report["runtime_s"] >= 0
    assert (output / "PILOT_REPORT.json").exists()
    assert (output / "pilot_config.json").exists()
    assert (output / "progress.jsonl").exists()
    assert (output / "rss_samples.jsonl").exists()
    assert _file_snapshot(root) == manifest_before
    assert _production_result_snapshot(root) == results_before


def test_invalid_pilot_timeout_values():
    runner = load_runner()
    for value in (0, -1, float("inf"), float("nan"), "invalid"):
        try:
            runner.validate_max_minutes(value)
        except ValueError:
            continue
        raise AssertionError(f"Invalid timeout accepted: {value}")
    assert runner.validate_max_minutes("1.5") == 1.5


def test_process_timeout_terminates_active_protocol(monkeypatch):
    runner = load_runner()

    class FakeQueue:
        def put(self, value):
            pass

        def get(self, timeout=None):
            raise queue.Empty

    class FakeProcess:
        pid = 43210
        exitcode = None

        def __init__(self, *args, **kwargs):
            self.alive = True

        def start(self):
            pass

        def is_alive(self):
            return self.alive

        def join(self, timeout=None):
            pass

        def kill(self):
            self.alive = False

    class FakeContext:
        Queue = staticmethod(FakeQueue)
        Process = staticmethod(FakeProcess)

    monkeypatch.setattr(
        runner.multiprocessing,
        "get_context",
        lambda method: FakeContext(),
    )
    terminated = []
    monkeypatch.setattr(
        runner,
        "_terminate_process_tree",
        lambda pid: terminated.append(pid),
    )

    try:
        runner._run_protocol_with_timeout(
            "early_diabetes_uci_529",
            object(),
            object(),
            {},
            0,
            0,
            [0],
            [1],
            {"global_seed": 2026},
            0.0001,
        )
    except runner._PilotTimeout as exc:
        assert exc.elapsed_s >= 0
    else:
        raise AssertionError("Expected pilot timeout")
    assert terminated == [43210]
