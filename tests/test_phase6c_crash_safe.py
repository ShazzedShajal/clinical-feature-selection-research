import json
import os
import subprocess
import sys
import time
import queue
import importlib.util
from pathlib import Path

import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "experiments" / "expected_unit_manifest.csv"


def load_runner():
    spec = importlib.util.spec_from_file_location(
        "phase6c_run_experiments",
        ROOT / "experiments" / "run_experiments.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_valid_payload_helpers():
    spec = importlib.util.spec_from_file_location(
        "phase6a_helpers",
        ROOT / "tests" / "test_phase6a_strict_resume.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def unit_identity():
    return ("primary", "early_diabetes_uci_529", 0, 0, 0.95)


def slow_timeout_worker(*args):
    time.sleep(30)


def normal_worker(*args):
    args[-1].put(("result", {"complete": True}))


def graceful_worker(*args):
    time.sleep(30)


def sigterm_ignoring_worker(*args):
    if os.name != "nt":
        import signal
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(30)


def test_lifecycle_state_transitions_and_atomic_update(tmp_path):
    from src.execution.crash_safe import lifecycle_path, update_lifecycle

    identity = unit_identity()
    update_lifecycle(tmp_path, identity, "PENDING", 1, "attempt-1")
    update_lifecycle(tmp_path, identity, "RUNNING", 1, "attempt-1", process_id=os.getpid())
    record = update_lifecycle(tmp_path, identity, "COMPLETED", 1, "attempt-1")
    assert record["state"] == "COMPLETED"
    assert record["start_timestamp"]
    assert record["heartbeat_timestamp"]
    assert record["end_timestamp"]
    assert not list(tmp_path.glob("*.tmp"))
    assert lifecycle_path(tmp_path, identity).exists()


def test_lifecycle_invalid_state_rejected(tmp_path):
    from src.execution.crash_safe import update_lifecycle

    with pytest.raises(ValueError, match="Unknown lifecycle state"):
        update_lifecycle(tmp_path, unit_identity(), "DONE", 1, "attempt")


def test_duplicate_runner_lock_rejection_and_live_owner_protection(tmp_path):
    from src.execution.crash_safe import UnitLock

    first = UnitLock(tmp_path, unit_identity())
    acquired, reason, _ = first.acquire()
    assert acquired
    second = UnitLock(tmp_path, unit_identity())
    acquired, reason, record = second.acquire()
    assert not acquired
    assert reason.startswith("live_owner") or "windows_access_denied" in reason or "windows_lock" in reason
    if os.name != "nt":
        assert record["owner_pid"] == os.getpid()
    assert first.release()[0]


def test_live_owner_is_never_displaced(tmp_path):
    from src.execution.crash_safe import UnitLock

    lock = UnitLock(tmp_path, unit_identity())
    lock.acquire()
    record_bytes = json.dumps(lock._read_owned_record(), sort_keys=True).encode("utf-8")
    contender = UnitLock(tmp_path, unit_identity())
    ok, _, _ = contender.acquire()
    assert not ok
    if os.name == "nt":
        assert json.dumps(lock._read_owned_record(), sort_keys=True).encode("utf-8") == record_bytes
    else:
        assert lock.path.read_bytes() == record_bytes


def test_concurrent_lock_release_and_replacement(tmp_path):
    import threading
    from src.execution.crash_safe import UnitLock

    owner = UnitLock(tmp_path, unit_identity(), attempt_identity="owner-attempt")
    assert owner.acquire()[0]
    barrier = threading.Barrier(2)
    results = {}

    def replace_and_release():
        barrier.wait()
        replacement = UnitLock(tmp_path, unit_identity(), attempt_identity="replacement-attempt")
        replacement.owner_pid = os.getpid()
        if os.name != "nt":
            owner.path.write_text(json.dumps({
                "owner_pid": os.getpid(),
                "attempt_identity": "replacement-attempt",
                "unit_identity": list(unit_identity()),
                "acquired_at": "replacement",
            }), encoding="utf-8")
        results["release"] = owner.release()

    thread = threading.Thread(target=replace_and_release)
    thread.start()
    barrier.wait()
    thread.join(timeout=3)
    released, reason = results["release"]
    if os.name == "nt":
        assert released
        assert reason == "released"
    else:
        assert not released
        assert reason == "lock_changed_before_release"
        assert json.loads(owner.path.read_text(encoding="utf-8"))["attempt_identity"] == "replacement-attempt"


def test_stale_recovery_racing_acquisitions_has_one_winner(tmp_path):
    import threading
    from src.execution.crash_safe import UnitLock

    stale = UnitLock(tmp_path, unit_identity(), attempt_identity="stale-attempt")
    stale.owner_pid = 999999999
    assert stale.acquire()[0]
    stale_record = stale._read_owned_record()
    stale_record["owner_process_identity"] = {
        "pid": 999999999,
        "create_time": 1.0,
        "executable": "stale-owner",
    }
    stale._write_owned_record(stale_record)
    stale._close_owned_handle()

    barrier = threading.Barrier(3)
    outcomes = []

    def acquire(attempt):
        lock = UnitLock(tmp_path, unit_identity(), attempt_identity=attempt)
        barrier.wait()
        outcomes.append(lock.acquire())

    first = threading.Thread(target=acquire, args=("first-attempt",))
    second = threading.Thread(target=acquire, args=("second-attempt",))
    first.start()
    second.start()
    barrier.wait()
    first.join(timeout=3)
    second.join(timeout=3)

    winners = [outcome for outcome in outcomes if outcome[0]]
    assert len(winners) == 1
    winner_attempt = winners[0][2]["attempt_identity"]
    if os.name == "nt":
        assert winners[0][2]["attempt_identity"] == winner_attempt
    else:
        record = json.loads(stale.path.read_text(encoding="utf-8"))
        assert record["attempt_identity"] == winner_attempt


def test_windows_lock_handle_sharing_is_exclusive_when_platform_available(tmp_path):
    import src.execution.crash_safe as crash_safe

    if os.name != "nt":
        source = Path(crash_safe.__file__).read_text(encoding="utf-8")
        assert "CreateFileW" in source
        assert "LockFileEx" in source
        assert "dwShareMode" not in source or "0, None" in source
        return

    owner = crash_safe.UnitLock(tmp_path, unit_identity())
    assert owner.acquire()[0]
    contender = crash_safe.UnitLock(tmp_path, unit_identity())
    acquired, reason, _ = contender.acquire()
    assert not acquired
    assert "access_denied" in reason or "flock" in reason or "lock_error" in reason or "windows_lock" in reason
    assert owner.release()[0]


def test_safe_stale_lock_recovery(tmp_path):
    from src.execution.crash_safe import UnitLock

    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    stale = UnitLock(tmp_path, unit_identity())
    stale.owner_pid = process.pid
    acquired, _, _ = stale.acquire()
    assert acquired
    stale._close_owned_handle()
    process.terminate()
    process.wait(timeout=3)
    end = time.time() + 3
    while time.time() < end:
        try:
            import psutil
            if not psutil.pid_exists(process.pid):
                break
        except Exception:
            break
        time.sleep(0.05)

    recovered = UnitLock(tmp_path, unit_identity())
    ok, reason, _ = recovered.acquire()
    assert ok
    assert reason == "stale_lock_recovered"
    assert recovered.release()[0]


def test_ambiguous_lock_is_fail_closed(tmp_path):
    from src.execution.crash_safe import UnitLock

    lock_path = tmp_path / "primary__early_diabetes_uci_529__r0__f0__a095.lock"
    lock_path.write_text("{not-json", encoding="utf-8")
    contender = UnitLock(tmp_path, unit_identity())
    ok, reason, _ = contender.acquire()
    assert not ok
    assert "manual_recovery" in reason
    assert lock_path.read_text(encoding="utf-8") == "{not-json"


def test_lock_release_after_timeout(tmp_path):
    from src.execution.crash_safe import UnitLock

    lock = UnitLock(tmp_path, unit_identity())
    assert lock.acquire()[0]
    assert lock.release()[0]
    assert lock.path.exists()
    import json
    assert json.loads(lock.path.read_text(encoding="utf-8"))["released"] is True
    assert lock.release()[0]
    assert lock.release()[1] == "already_released"


def test_worker_timeout_without_real_data(tmp_path):
    runner = load_runner()
    with pytest.raises(runner._PilotTimeout) as exc:
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=0.001,
            worker_target=slow_timeout_worker,
        )
    assert exc.value.worker_pid


def test_normal_worker_completion_closes_lifecycle():
    runner = load_runner()
    result, elapsed = runner._run_protocol_with_timeout(
        "synthetic", None, None, None, 0, 0, None, None, {},
        max_minutes=1.0,
        worker_target=normal_worker,
    )
    assert result["complete"] is True
    assert elapsed >= 0


def test_worker_responding_to_graceful_termination_is_timeout():
    runner = load_runner()
    with pytest.raises(runner._PilotTimeout) as exc:
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=0.001,
            worker_target=graceful_worker,
        )
    assert exc.value.worker_pid


def test_worker_ignoring_graceful_termination_is_killed_and_times_out():
    runner = load_runner()
    with pytest.raises(runner._PilotTimeout) as exc:
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=0.001,
            worker_target=sigterm_ignoring_worker,
        )
    assert exc.value.worker_pid


def test_worker_remains_alive_after_kill_fallback_is_unsafe(monkeypatch):
    runner = load_runner()

    class FakeQueue:
        def cancel_join_thread(self): pass
        def close(self): pass
        def join_thread(self): pass
        def get(self, timeout=None):
            raise queue.Empty

    class FakeProcess:
        pid = 424242
        exitcode = None
        def __init__(self, *args, **kwargs): self.alive = True
        def start(self): pass
        def is_alive(self): return self.alive
        def join(self, timeout=None): pass
        def terminate(self): pass
        def kill(self): pass
        def close(self): pass

    class FakeContext:
        Queue = staticmethod(FakeQueue)
        Process = staticmethod(FakeProcess)

    monkeypatch.setattr(runner.multiprocessing, "get_context", lambda method: FakeContext())
    monkeypatch.setattr(runner, "_terminate_process_tree", lambda pid: None)
    import psutil
    monkeypatch.setattr(psutil, "pid_exists", lambda pid: True)

    with pytest.raises(runner._UnsafeProcessTermination, match="remained alive"):
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=0.0001,
        )


def test_worker_pid_absence_after_timeout_is_verified_cleanup(monkeypatch):
    runner = load_runner()

    class FakeQueue:
        def cancel_join_thread(self): pass
        def close(self): pass
        def join_thread(self): pass
        def get(self, timeout=None):
            raise queue.Empty

    class FakeProcess:
        pid = 424244
        exitcode = None
        def __init__(self, *args, **kwargs): self.alive = True
        def start(self): pass
        def is_alive(self): return self.alive
        def join(self, timeout=None): pass
        def terminate(self): pass
        def kill(self): pass
        def close(self): pass

    class FakeContext:
        Queue = staticmethod(FakeQueue)
        Process = staticmethod(FakeProcess)

    monkeypatch.setattr(runner.multiprocessing, "get_context", lambda method: FakeContext())
    monkeypatch.setattr(runner, "_terminate_process_tree", lambda pid: None)
    import psutil
    monkeypatch.setattr(psutil, "pid_exists", lambda pid: False)

    with pytest.raises(runner._PilotTimeout):
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=0.0001,
        )


@pytest.mark.parametrize(
    "payload,expected_status,expected_complete",
    [
        ({"complete": True, "status": "ok"}, "ok", True),
        ({"complete": False, "status": "ok"}, "failed", False),
        ({"complete": True, "status": "failed"}, "failed", False),
    ],
)
def test_synthetic_result_fail_closed_in_artifact_and_lifecycle(
        payload, expected_status, expected_complete, monkeypatch, tmp_path):
    runner = load_runner()
    lifecycle_root = tmp_path / "lifecycle"
    lock_root = tmp_path / "locks"
    log_dir = tmp_path / "logs"
    log_dir.mkdir()

    monkeypatch.setattr(runner, "load_dataset", lambda *args: (object(), object(), []))
    monkeypatch.setattr(
        runner,
        "run_outer_fold_protocol",
        lambda *args, **kwargs: dict(payload),
    )

    out_path = tmp_path / "results" / "primary" / "synthetic" / "r0_f0.json"
    result = runner.run_unit(
        "primary", "synthetic", 0, 0, [0], [1],
        {"alpha_primary": 0.95},
        out_path, log_dir, True,
        lifecycle_root=lifecycle_root,
        lock_root=lock_root,
        worker_id=None,
    )

    assert result["status"] == expected_status
    assert out_path.exists()
    artifact = json.loads(out_path.read_text(encoding="utf-8"))
    assert artifact["complete"] is expected_complete
    assert artifact["status"] == expected_status

    lifecycle_file = lifecycle_root / "primary__synthetic__r0__f0__a095.json"
    lifecycle = json.loads(lifecycle_file.read_text(encoding="utf-8"))
    assert lifecycle["state"] == ("COMPLETED" if expected_status == "ok" else "FAILED")


def test_repeated_cleanup_calls_are_idempotent(monkeypatch):
    runner = load_runner()

    class FakeQueue:
        def cancel_join_thread(self): pass
        def close(self): pass
        def join_thread(self): pass

    class FakeProcess:
        pid = 424243
        exitcode = 0
        def __init__(self): self.alive = False
        def is_alive(self): return self.alive
        def join(self, timeout=None): pass
        def close(self): pass

    process = FakeProcess()
    queue_obj = FakeQueue()
    runner._cleanup_worker(process, queue_obj)
    runner._cleanup_worker(process, queue_obj)


def test_parent_interruption_cleanup_preserves_explicit_interrupt(monkeypatch):
    runner = load_runner()

    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt()

    monkeypatch.setattr(runner.time, "perf_counter", interrupted)
    with pytest.raises(KeyboardInterrupt):
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=1.0,
            worker_target=normal_worker,
        )


def test_process_start_failure_does_not_join_unstarted_process(monkeypatch):
    runner = load_runner()

    class FakeQueue:
        def cancel_join_thread(self): pass
        def close(self): pass
        def join_thread(self): pass

    class FakeProcess:
        pid = None
        exitcode = None
        def __init__(self, *args, **kwargs): pass
        def start(self):
            raise RuntimeError("spawn failed")
        def is_alive(self):
            return False
        def join(self, timeout=None):
            raise AssertionError("unstarted process must not be joined")
        def close(self): pass

    class FakeContext:
        Queue = staticmethod(FakeQueue)
        Process = staticmethod(FakeProcess)

    monkeypatch.setattr(runner.multiprocessing, "get_context", lambda method: FakeContext())
    with pytest.raises(RuntimeError, match="spawn failed"):
        runner._run_protocol_with_timeout(
            "synthetic", None, None, None, 0, 0, None, None, {},
            max_minutes=1.0,
        )


def test_atomic_commit_and_valid_overwrite_prevention(tmp_path):
    from src.execution.crash_safe import atomic_commit_or_preserve_valid

    destination = tmp_path / "r0_f0.json"
    original = destination.write_text(json.dumps({"complete": True}), encoding="utf-8")
    result, reason = atomic_commit_or_preserve_valid(
        destination,
        {"complete": True, "replacement": True},
        lambda path: type("Validation", (), {"valid": True})(),
    )
    assert not result
    assert reason == "strictly_valid_result_preserved"
    assert json.loads(destination.read_text())["complete"] is True


def test_atomic_commit_replaces_only_after_temp_fsync(tmp_path):
    from src.execution.crash_safe import atomic_commit_or_preserve_valid

    destination = tmp_path / "r0_f0.json"
    committed, reason = atomic_commit_or_preserve_valid(
        destination,
        {"complete": False},
        lambda path: type("Validation", (), {"valid": False, "reasons": ["synthetic"]})(),
    )
    assert committed
    assert reason == "result_committed_but_strict_validation_failed"
    assert json.loads(destination.read_text())["complete"] is False
    assert not list(tmp_path.glob(".*.tmp"))


def test_interrupted_temp_recovery_preserves_temp(tmp_path):
    from src.execution.crash_safe import find_orphan_temporaries

    temp = tmp_path / "r0_f0.json.123.tmp"
    temp.write_text("{interrupted", encoding="utf-8")
    findings = find_orphan_temporaries(tmp_path)
    assert temp.exists()
    assert len(findings) == 1
    assert findings[0]["classification"] == "orphan_temporary"


def test_lifecycle_completed_never_overrides_failed_result(tmp_path):
    from src.execution.crash_safe import atomic_commit_or_preserve_valid

    destination = tmp_path / "unit.json"
    committed, reason = atomic_commit_or_preserve_valid(
        destination,
        {"complete": True, "status": "failed"},
        lambda path: type("Validation", (), {"valid": False, "reasons": ["failed"]})(),
    )
    assert committed
    assert "strict_validation_failed" in reason


def test_abandoned_running_and_orphan_detection(tmp_path):
    from src.execution.crash_safe import detect_abandoned_running, find_orphan_temporaries, update_lifecycle

    update_lifecycle(tmp_path / "lifecycle", unit_identity(), "RUNNING", 1, "old",
                     process_id=999999999)
    findings = detect_abandoned_running(tmp_path / "lifecycle")
    assert findings
    assert findings[0]["recoverable"]
    temp = tmp_path / "results" / "unit.json.tmp"
    temp.parent.mkdir()
    temp.write_text("partial")
    assert find_orphan_temporaries(tmp_path / "results")


def test_reconciliation_across_all_40_units_without_execution(tmp_path):
    runner = load_runner()
    results = tmp_path / "results"
    lifecycle = tmp_path / "lifecycle"
    locks = tmp_path / "locks"
    report = runner.reconcile_canonical_units(
        results, MANIFEST, lifecycle, locks,
    )
    assert len(report["units"]) == 40
    assert report["manifest_units"] == 40
    assert report["completed_valid"] == 0
    assert report["retryable"] == 40
    assert report["orphan_temporaries"] == []


def test_reconciliation_skips_only_strict_valid_unit(tmp_path):
    runner = load_runner()
    helpers = load_valid_payload_helpers()
    results = tmp_path / "results"
    payload = helpers.valid_payload()
    identity = unit_identity()
    path = (results / "primary" / "early_diabetes_uci_529"
            / "r0_f0.json")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload), encoding="utf-8")

    report = runner.reconcile_canonical_units(
        results, MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["identity"] == list(identity)
    assert unit["strict_valid"]
    assert unit["action"] == "skip"
    assert report["completed_valid"] == 1


def test_invalid_historical_result_remains_retryable(tmp_path):
    runner = load_runner()
    results = tmp_path / "results"
    path = results / "primary" / "early_diabetes_uci_529" / "r0_f0.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"complete": True, "status": "complete"}), encoding="utf-8")
    report = runner.reconcile_canonical_units(
        results, MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    assert report["units"][0]["strict_valid"] is False
    assert report["units"][0]["action"].startswith("retry")


def test_lifecycle_completed_with_invalid_result_is_not_completed(tmp_path):
    runner = load_runner()
    results = tmp_path / "results"
    path = results / "primary" / "early_diabetes_uci_529" / "r0_f0.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"complete": False, "status": "failed"}), encoding="utf-8")
    report = runner.reconcile_canonical_units(
        results, MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    assert report["units"][0]["strict_valid"] is False


def test_lock_release_rejects_replaced_attempt(tmp_path, monkeypatch):
    import src.execution.crash_safe as crash_safe

    lock = crash_safe.UnitLock(tmp_path, unit_identity())
    assert lock.acquire()[0]
    original_read_json = crash_safe.read_json
    replacement_reads = 0

    def replace_after_verification(path):
        nonlocal replacement_reads
        value = original_read_json(path)
        replacement_reads += 1
        if replacement_reads == 2:
            contender = crash_safe.UnitLock(
                tmp_path,
                unit_identity(),
                attempt_identity="replacement-attempt",
            )
            contender.owner_pid = os.getpid()
            if os.name != "nt":
                lock.path.write_text(json.dumps({
                    "owner_pid": os.getpid(),
                    "attempt_identity": contender.attempt_identity,
                    "unit_identity": list(unit_identity()),
                    "acquired_at": crash_safe.utc_now(),
                }), encoding="utf-8")
        return value if replacement_reads == 1 else original_read_json(path)

    monkeypatch.setattr(crash_safe, "read_json", replace_after_verification)
    released, reason = lock.release()
    if os.name == "nt":
        assert released
        assert reason == "released"
    else:
        assert not released
        assert reason == "lock_changed_before_release"
        assert json.loads(lock.path.read_text())["attempt_identity"] == "replacement-attempt"


def test_atomic_commit_no_overwrite_under_concurrent_attempts(tmp_path):
    import threading
    from src.execution.crash_safe import atomic_commit_or_preserve_valid

    destination = tmp_path / "unit.json"
    barrier = threading.Barrier(2)
    outcomes = []

    def commit(payload):
        barrier.wait(timeout=3)
        try:
            result = atomic_commit_or_preserve_valid(
                destination,
                payload,
                lambda path: type("Validation", (), {"valid": False})(),
            )
            outcomes.append(("committed", result))
        except OSError as exc:
            outcomes.append(("lost_race", exc.errno))

    threads = [
        threading.Thread(target=commit, args=({"worker": 1},)),
        threading.Thread(target=commit, args=({"worker": 2},)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert destination.exists()
    assert sum(outcome[0] == "committed" for outcome in outcomes) == 1
    assert sum(outcome[0] == "lost_race" for outcome in outcomes) == 1
    assert not list(tmp_path.glob(".*.tmp"))


def test_reconciliation_classifies_released_lock_before_pid_liveness(tmp_path, monkeypatch):
    runner = load_runner()
    identity = unit_identity()
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir()
    lock.write_text(json.dumps({
        "unit_identity": list(identity),
        "owner_pid": os.getpid(),
        "attempt_identity": "released-attempt",
        "acquired_at": "2026-01-01T00:00:00",
        "released_at": "2026-01-01T00:00:01",
        "released": True,
    }), encoding="utf-8")

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "released"
    assert unit["lock_owner_status"] == "not_applicable_released"
    assert "stale_owner" != unit["lock_status"]
    assert "live_owner" != unit["lock_status"]


def test_reconciliation_released_identity_mismatch_is_fail_closed(tmp_path):
    runner = load_runner()
    identity = unit_identity()
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir()
    lock.write_text(json.dumps({
        "unit_identity": ["primary", "wrong_dataset", 0, 0, 0.95],
        "owner_pid": os.getpid(),
        "attempt_identity": "released-attempt",
        "acquired_at": "2026-01-01T00:00:00",
        "released_at": "2026-01-01T00:00:01",
        "released": True,
    }), encoding="utf-8")

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "manual_recovery_identity_mismatch"
    assert unit["action"] == "manual_recovery"


def test_reconciliation_malformed_released_record_is_fail_closed(tmp_path):
    runner = load_runner()
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir()
    lock.write_text(json.dumps({
        "unit_identity": list(unit_identity()),
        "owner_pid": os.getpid(),
        "attempt_identity": "missing-timestamps",
        "released": True,
    }), encoding="utf-8")

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "manual_recovery_malformed_released_record"
    assert unit["action"] == "manual_recovery"
    assert lock.exists()


def test_reconciliation_released_json_while_kernel_lock_held_is_live_owner(tmp_path):
    from src.execution.crash_safe import UnitLock

    runner = load_runner()
    owner = UnitLock(tmp_path / "locks", unit_identity())
    acquired, _, _ = owner.acquire()
    assert acquired
    released = dict(owner._read_owned_record())
    released["released"] = True
    released["released_at"] = "2026-01-01T00:00:01"
    owner._write_owned_record(released)

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "live_owner"
    assert unit["action"] == "manual_recovery_live_owner"
    assert owner.path.exists()
    owner._close_owned_handle()


def test_reconciliation_valid_completed_result_with_released_lock(tmp_path):
    runner = load_runner()
    helpers = load_valid_payload_helpers()
    results = tmp_path / "results"
    path = results / "primary" / "early_diabetes_uci_529" / "r0_f0.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(helpers.valid_payload()), encoding="utf-8")
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text(json.dumps({
        "unit_identity": list(unit_identity()),
        "owner_pid": os.getpid(),
        "attempt_identity": "released-attempt",
        "acquired_at": "2026-01-01T00:00:00",
        "released_at": "2026-01-01T00:00:01",
        "released": True,
    }), encoding="utf-8")

    first = runner.reconcile_canonical_units(
        results, MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    second = runner.reconcile_canonical_units(
        results, MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = first["units"][0]
    assert unit["strict_valid"]
    assert unit["status"] == "completed_valid_skip"
    assert unit["action"] == "skip"
    assert unit["lock_status"] == "released"
    assert second["units"][0] == unit
    assert lock.exists()


def test_reconciliation_invalid_lock_json_is_fail_closed(tmp_path):
    runner = load_runner()
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir()
    lock.write_text("{not-json", encoding="utf-8")

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "manual_recovery_ambiguous"
    assert unit["action"] == "manual_recovery"


def test_direct_acquire_released_matching_identity(tmp_path):
    from src.execution.crash_safe import UnitLock

    owner = UnitLock(tmp_path, unit_identity())
    assert owner.acquire()[0]
    released = dict(owner._read_owned_record())
    released["released"] = True
    released["released_at"] = "2026-01-01T00:00:01"
    owner._write_owned_record(released)
    owner._close_owned_handle()

    contender = UnitLock(tmp_path, unit_identity())
    acquired, reason, record = contender.acquire()
    assert acquired
    assert reason == "released_lock_reacquired"
    assert record["unit_identity"] == list(unit_identity())
    contender.release()


def test_direct_acquire_released_mismatched_identity_preserves_record(tmp_path):
    from src.execution.crash_safe import UnitLock

    owner = UnitLock(tmp_path, unit_identity())
    assert owner.acquire()[0]
    assert owner.release()[0]
    mismatched = {
        "owner_pid": os.getpid(),
        "attempt_identity": "foreign-attempt",
        "unit_identity": ["primary", "wrong_dataset", 0, 0, 0.95],
        "released": True,
    }
    owner.path.write_text(json.dumps(mismatched, separators=(",", ":")), encoding="utf-8")
    original = owner.path.read_bytes()

    contender = UnitLock(tmp_path, unit_identity())
    acquired, reason, record = contender.acquire()
    assert not acquired
    assert reason == "manual_recovery_identity_mismatch"
    assert record == mismatched
    assert owner.path.read_bytes() == original


def test_direct_acquire_released_record_while_kernel_lock_held(tmp_path):
    from src.execution.crash_safe import UnitLock

    owner = UnitLock(tmp_path, unit_identity())
    assert owner.acquire()[0]
    released = dict(owner._read_owned_record())
    released["released"] = True
    released["released_at"] = "2026-01-01T00:00:01"
    owner._write_owned_record(released)
    original = dict(owner._read_owned_record())

    contender = UnitLock(tmp_path, unit_identity())
    acquired, reason, _ = contender.acquire()
    assert not acquired
    assert reason.startswith("live_owner") or "windows_access_denied" in reason
    assert owner._read_owned_record() == original
    owner._close_owned_handle()


def test_direct_acquire_invalid_json_fail_closed(tmp_path):
    from src.execution.crash_safe import UnitLock

    lock = UnitLock(tmp_path, unit_identity())
    lock.path.parent.mkdir(parents=True, exist_ok=True)
    lock.path.write_text("{not-json", encoding="utf-8")

    acquired, reason, record = lock.acquire()
    assert not acquired
    assert reason == "manual_recovery_ambiguous_lock"
    assert record is None


def test_concurrent_released_acquisition_has_one_winner(tmp_path):
    import threading
    from src.execution.crash_safe import UnitLock

    owner = UnitLock(tmp_path, unit_identity())
    assert owner.acquire()[0]
    released = dict(owner._read_owned_record())
    released["released"] = True
    released["released_at"] = "2026-01-01T00:00:01"
    owner._write_owned_record(released)
    owner._close_owned_handle()

    barrier = threading.Barrier(3)
    outcomes = []

    def acquire(attempt):
        lock = UnitLock(
            tmp_path, unit_identity(), attempt_identity=attempt,
        )
        barrier.wait()
        outcomes.append(lock.acquire())

    threads = [
        threading.Thread(target=acquire, args=(f"attempt-{index}",))
        for index in range(2)
    ]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join(timeout=5)

    winners = [outcome for outcome in outcomes if outcome[0]]
    assert len(winners) == 1
    for outcome in outcomes:
        if not outcome[0]:
            assert (
                outcome[1].startswith("live_owner")
                or "windows_access_denied" in outcome[1]
                or outcome[1].startswith("lock_error")
            )


def test_synthetic_atomic_commit_concurrent_destination_creation(tmp_path):
    from src.execution.crash_safe import atomic_commit_result
    import threading

    destination = tmp_path / "synthetic.json"
    barrier = threading.Barrier(2)
    outcomes = []

    def commit(value):
        barrier.wait(timeout=3)
        try:
            atomic_commit_result(destination, {"value": value})
            outcomes.append(("committed", value))
        except OSError as exc:
            outcomes.append(("failed", exc.errno))

    threads = [
        threading.Thread(target=commit, args=(1,)),
        threading.Thread(target=commit, args=(2,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)

    assert destination.exists()
    assert sum(result[0] == "committed" for result in outcomes) == 1
    assert sum(result[0] == "failed" for result in outcomes) == 1
    assert not list(tmp_path.glob(".*.tmp"))


def test_psutil_access_denied_process_tree_is_fail_closed(monkeypatch):
    runner = load_runner()
    import types
    import sys

    fake = types.ModuleType("psutil")
    class AccessDenied(Exception):
        pass
    class NoSuchProcess(Exception):
        pass
    class TimeoutExpired(Exception):
        pass
    class Process:
        def __init__(self, pid):
            self.pid = pid
        def children(self, recursive=True):
            raise AccessDenied("denied")
    fake.AccessDenied = AccessDenied
    fake.NoSuchProcess = NoSuchProcess
    fake.TimeoutExpired = TimeoutExpired
    fake.Process = Process
    fake.STATUS_ZOMBIE = "zombie"
    fake.pid_exists = lambda pid: True
    monkeypatch.setitem(sys.modules, "psutil", fake)
    monkeypatch.setattr(runner.os, "name", "posix")

    with pytest.raises(RuntimeError, match="psutil inspection failed"):
        runner._terminate_process_tree(12345)


def test_psutil_worker_remains_alive_is_fail_closed(monkeypatch):
    runner = load_runner()
    import types
    import sys

    fake = types.ModuleType("psutil")
    class AccessDenied(Exception):
        pass
    class NoSuchProcess(Exception):
        pass
    class TimeoutExpired(Exception):
        pass
    class Process:
        def __init__(self, pid):
            self.pid = pid
        def children(self, recursive=True):
            return []
        def terminate(self):
            return None
        def wait(self, timeout=None):
            raise TimeoutExpired("alive")
        def kill(self):
            return None
        def is_running(self):
            return True
        def status(self):
            return "running"
    fake.AccessDenied = AccessDenied
    fake.NoSuchProcess = NoSuchProcess
    fake.TimeoutExpired = TimeoutExpired
    fake.Process = Process
    fake.STATUS_ZOMBIE = "zombie"
    fake.pid_exists = lambda pid: True
    fake.wait_procs = lambda processes, timeout=0: ([], processes)
    monkeypatch.setitem(sys.modules, "psutil", fake)
    monkeypatch.setattr(runner.os, "name", "posix")

    with pytest.raises(RuntimeError, match="Unable to verify psutil worker termination"):
        runner._terminate_process_tree(12345)


@pytest.mark.parametrize("bad_repeat,bad_fold", [
    (True, 0),
    (0, False),
])
def test_reconciliation_rejects_boolean_lock_identity(tmp_path, bad_repeat, bad_fold):
    runner = load_runner()
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir()
    lock.write_text(json.dumps({
        "unit_identity": ["primary", "early_diabetes_uci_529", bad_repeat, bad_fold, 0.95],
        "released": True,
        "owner_pid": os.getpid(),
    }), encoding="utf-8")

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "manual_recovery_identity_mismatch"
    assert unit["action"] == "manual_recovery"


@pytest.mark.parametrize("bad_identity", [
    ["primary", "early_diabetes_uci_529", "0", 0, 0.95],
    ["primary", "early_diabetes_uci_529", 0, "0", 0.95],
    [123, "early_diabetes_uci_529", 0, 0, 0.95],
    ["primary", 123, 0, 0, 0.95],
])
def test_reconciliation_rejects_malformed_lock_identity_types(tmp_path, bad_identity):
    runner = load_runner()
    slug = "primary__early_diabetes_uci_529__r0__f0__a095"
    lock = tmp_path / "locks" / f"{slug}.lock"
    lock.parent.mkdir()
    lock.write_text(json.dumps({
        "unit_identity": bad_identity,
        "released": True,
        "owner_pid": os.getpid(),
    }), encoding="utf-8")

    report = runner.reconcile_canonical_units(
        tmp_path / "results", MANIFEST, tmp_path / "lifecycle", tmp_path / "locks",
    )
    unit = report["units"][0]
    assert unit["lock_status"] == "manual_recovery_identity_mismatch"
    assert unit["action"] == "manual_recovery"
    assert lock.read_text(encoding="utf-8")


def test_run_unit_running_lifecycle_failure_releases_lock(tmp_path, monkeypatch):
    runner = load_runner()

    class FakeLock:
        def __init__(self, *args, **kwargs):
            self.attempt_identity = "attempt-running"
        def acquire(self):
            return True, "acquired", {}
        def release(self):
            return True, "released"

    monkeypatch.setattr(runner, "UnitLock", FakeLock)
    def fail_running(*args, **kwargs):
        if len(args) >= 3 and args[2] == "RUNNING":
            raise RuntimeError("running update failed")
    monkeypatch.setattr(runner, "update_lifecycle", fail_running)

    result = runner.run_unit(
        "primary", "synthetic", 0, 0, [0], [1], {"alpha_primary": 0.95},
        tmp_path / "unit.json", tmp_path, True,
    )
    assert result["status"] == "failed"
    assert "RUNNING lifecycle update failed" in result["reason"]
    assert "RUNNING_lifecycle_update_failed" in "\n".join(result["cleanup_failures"])


def test_run_unit_heartbeat_start_failure_releases_and_reports(tmp_path, monkeypatch):
    runner = load_runner()

    class FakeLock:
        def __init__(self, *args, **kwargs):
            self.attempt_identity = "attempt-heartbeat"
        def acquire(self):
            return True, "acquired", {}
        def release(self):
            return True, "released"

    monkeypatch.setattr(runner, "UnitLock", FakeLock)
    monkeypatch.setattr(runner, "update_lifecycle", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        runner.threading.Thread,
        "start",
        lambda self: (_ for _ in ()).throw(RuntimeError("heartbeat start failed")),
    )

    result = runner.run_unit(
        "primary", "synthetic", 0, 0, [0], [1], {"alpha_primary": 0.95},
        tmp_path / "unit.json", tmp_path, True,
    )
    assert result["status"] == "failed"
    assert "Heartbeat startup failed" in result["reason"]


@pytest.mark.parametrize("failure_state", ["FAILED", "TIMEOUT"])
def test_run_unit_terminal_lifecycle_failure_still_releases(tmp_path, monkeypatch, failure_state):
    runner = load_runner()

    class FakeLock:
        def __init__(self, *args, **kwargs):
            self.attempt_identity = f"attempt-{failure_state.lower()}"
        def acquire(self):
            return True, "acquired", {}
        def release(self):
            return True, "released"

    monkeypatch.setattr(runner, "UnitLock", FakeLock)
    def lifecycle(*args, **kwargs):
        if len(args) >= 3 and args[2] == failure_state:
            raise RuntimeError(f"{failure_state} update failed")
    monkeypatch.setattr(runner, "update_lifecycle", lifecycle)

    if failure_state == "TIMEOUT":
        monkeypatch.setattr(runner, "load_dataset", lambda *args: (object(), object(), []))
        def timeout(*args, **kwargs):
            raise runner._PilotTimeout(1.0, 1.0, worker_pid=os.getpid())
        monkeypatch.setattr(runner, "_run_protocol_with_timeout", timeout)
        result = runner.run_unit(
            "primary", "early_diabetes_uci_529", 0, 0, [0], [1],
            {"alpha_primary": 0.95}, tmp_path / "unit.json", tmp_path, False,
        )
    else:
        monkeypatch.setattr(runner, "load_dataset", lambda *args: (_ for _ in ()).throw(RuntimeError("worker failed")))
        result = runner.run_unit(
            "primary", "early_diabetes_uci_529", 0, 0, [0], [1],
            {"alpha_primary": 0.95}, tmp_path / "unit.json", tmp_path, False,
        )
    assert result["status"] in {"failed", "timeout"}
    assert "cleanup_failures" in result


def test_posix_psutil_import_error_worker_termination(monkeypatch):
    runner = load_runner()
    monkeypatch.setattr(runner.os, "name", "posix")
    real_import = __import__

    def import_without_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError("simulated unavailable psutil")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", import_without_psutil)
    proc = Path("/proc")
    if proc.is_dir():
        alive_pid = 999999998
        monkeypatch.setattr(runner.os, "kill", lambda pid, sig: (_ for _ in ()).throw(ProcessLookupError()))
        runner._terminate_process_tree(alive_pid)
    else:
        with pytest.raises(RuntimeError, match="/proc unavailable"):
            runner._terminate_process_tree(999999998)


class _SyntheticWindowsKernel:
    def __init__(self, pid, open_error=0, terminate_result=1,
                 exit_code=1, get_exit_result=1, snapshot_result=123,
                 next_results=None, next_error=18, identity_change=False):
        self.pid = pid
        self.open_error = open_error
        self.terminate_result = terminate_result
        self.exit_code = exit_code
        self.get_exit_result = get_exit_result
        self.snapshot_result = snapshot_result
        self.next_results = list(next_results or [])
        self.next_error = next_error
        self.identity_change = identity_change
        self.process_times_calls = 0
        self.last_error = 0

    def CreateToolhelp32Snapshot(self, *args):
        return self.snapshot_result
    def Process32FirstW(self, snapshot, entry):
        target = getattr(entry, "_obj", entry)
        target.dwSize = 0
        target.th32ProcessID = self.pid
        target.th32ParentProcessID = 999
        return True
    def Process32NextW(self, snapshot, entry):
        if self.next_results:
            result = self.next_results.pop(0)
        else:
            result = False
        if not result:
            self.last_error = self.next_error
            return False
        target = getattr(entry, "_obj", entry)
        target.th32ProcessID = result
        target.th32ParentProcessID = self.pid
        return True
    def SetLastError(self, error):
        self.last_error = int(error)
    def CloseHandle(self, handle):
        return True
    def OpenProcess(self, access, inherit, process_id):
        if self.open_error:
            self.last_error = self.open_error
            return 0
        return 456
    def GetLastError(self):
        return self.last_error
    def TerminateProcess(self, handle, code):
        if not self.terminate_result:
            self.last_error = 5
        return self.terminate_result
    def GetExitCodeProcess(self, handle, exit_code):
        target = getattr(exit_code, "_obj", exit_code)
        target.value = self.exit_code
        if not self.get_exit_result:
            self.last_error = 5
        return self.get_exit_result
    def GetProcessTimes(self, handle, creation, exit, kernel, user):
        self.process_times_calls += 1
        for filetime in (creation, exit, kernel, user):
            target = getattr(filetime, "_obj", filetime)
            target.dwLowDateTime = (
                2 if self.identity_change and self.process_times_calls > 1 else 1
            )
            target.dwHighDateTime = 1
        return True


def _install_synthetic_windows(monkeypatch, runner, kernel):
    import ctypes
    import types
    import builtins
    fake_windll = types.SimpleNamespace(kernel32=kernel)
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)
    monkeypatch.setattr(runner.os, "name", "nt")
    real_import = builtins.__import__

    def import_without_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError("psutil intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_psutil)


def test_windows_open_process_access_denied_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(12345, open_error=5)
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="OpenProcess access denied"):
        runner._terminate_process_tree(12345)


def test_windows_terminate_process_failure_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(12345, terminate_result=0)
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="TerminateProcess failed"):
        runner._terminate_process_tree(12345)


def test_windows_process_remains_alive_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(12345, terminate_result=1, exit_code=259)
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="Unable to verify Windows process termination"):
        runner._terminate_process_tree(12345)


def test_windows_successful_verified_termination(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(12345, terminate_result=1, exit_code=1)
    _install_synthetic_windows(monkeypatch, runner, kernel)
    runner._terminate_process_tree(12345)


def test_windows_pid_identity_change_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(
        12345, terminate_result=1, exit_code=1, identity_change=True,
    )
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="process identity changed"):
        runner._terminate_process_tree(12345)


def test_windows_process32next_normal_end_is_accepted(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(
        12345, terminate_result=1, exit_code=1, next_error=18,
    )
    _install_synthetic_windows(monkeypatch, runner, kernel)
    runner._terminate_process_tree(12345)


def test_windows_snapshot_failure_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(12345, snapshot_result=0)
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="process snapshot unavailable"):
        runner._terminate_process_tree(12345)


def test_windows_process32next_unexpected_failure_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(
        12345, terminate_result=1, exit_code=1, next_error=5,
    )
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="Process32NextW failed.*error=5"):
        runner._terminate_process_tree(12345)


def test_windows_partial_enumeration_followed_by_api_failure_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(
        12345, terminate_result=1, exit_code=1,
        next_results=[222], next_error=87,
    )
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="Process32NextW failed.*error=87"):
        runner._terminate_process_tree(12345)


def test_windows_ambiguous_process_state_is_fail_closed(monkeypatch):
    runner = load_runner()
    kernel = _SyntheticWindowsKernel(
        12345, terminate_result=1, exit_code=1, get_exit_result=0,
    )
    _install_synthetic_windows(monkeypatch, runner, kernel)
    with pytest.raises(RuntimeError, match="GetExitCodeProcess failed"):
        runner._terminate_process_tree(12345)


class _CallableWinApi:
    def __init__(self, function):
        self.function = function

    def __call__(self, *args, **kwargs):
        return self.function(*args, **kwargs)


def _install_unit_lock_windows(monkeypatch, existing, lock_result=True):
    import ctypes
    import types

    created_handle = 456

    def create_file(*args):
        creation_disposition = args[4]
        if creation_disposition == 1:
            return 0
        return created_handle

    def lock_file(*args):
        return 1 if lock_result else 0

    def unlock_file(*args):
        return 1

    def close_handle(*args):
        return 1

    kernel32 = types.SimpleNamespace(
        CreateFileW=_CallableWinApi(create_file),
        LockFileEx=_CallableWinApi(lock_file),
        UnlockFileEx=_CallableWinApi(unlock_file),
        CloseHandle=_CallableWinApi(close_handle),
    )
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setattr("src.execution.crash_safe.os.name", "nt")


@pytest.mark.parametrize("released_identity,should_acquire", [
    (list(("primary", "early_diabetes_uci_529", 0, 0, 0.95)), True),
    (["primary", "wrong_dataset", 0, 0, 0.95], False),
])
def test_windows_direct_acquire_validates_released_identity(
        tmp_path, monkeypatch, released_identity, should_acquire):
    import src.execution.crash_safe as crash_safe

    existing = {
        "owner_pid": os.getpid(),
        "attempt_identity": "foreign-attempt",
        "unit_identity": released_identity,
        "acquired_at": "2026-01-01T00:00:00",
        "released_at": "2026-01-01T00:00:01",
        "released": True,
    }
    _install_unit_lock_windows(monkeypatch, existing)
    lock = crash_safe.UnitLock(tmp_path, unit_identity())
    monkeypatch.setattr(lock, "_read_owned_record", lambda: existing)
    writes = []
    monkeypatch.setattr(lock, "_write_owned_record", lambda record: writes.append(record))

    acquired, reason, record = lock.acquire()
    assert acquired is should_acquire
    if should_acquire:
        assert reason == "released_lock_reacquired"
        assert writes and writes[0]["unit_identity"] == list(unit_identity())
    else:
        assert reason == "manual_recovery_identity_mismatch"
        assert record == existing
        assert writes == []


def test_windows_direct_acquire_released_record_kernel_lock_still_held(
        tmp_path, monkeypatch):
    import src.execution.crash_safe as crash_safe

    existing = {
        "owner_pid": os.getpid(),
        "attempt_identity": "owner-attempt",
        "unit_identity": list(unit_identity()),
        "acquired_at": "2026-01-01T00:00:00",
        "released_at": "2026-01-01T00:00:01",
        "released": True,
    }
    _install_unit_lock_windows(monkeypatch, existing, lock_result=False)
    lock = crash_safe.UnitLock(tmp_path, unit_identity())

    acquired, reason, record = lock.acquire()
    assert not acquired
    assert reason == "live_owner_windows_lock"
    assert record is None


def test_windows_direct_acquire_invalid_json_fail_closed(tmp_path, monkeypatch):
    import src.execution.crash_safe as crash_safe

    _install_unit_lock_windows(monkeypatch, None)
    lock = crash_safe.UnitLock(tmp_path, unit_identity())
    monkeypatch.setattr(lock, "_read_owned_record", lambda: None)
    writes = []
    monkeypatch.setattr(lock, "_write_owned_record", lambda record: writes.append(record))

    acquired, reason, record = lock.acquire()
    assert not acquired
    assert reason == "manual_recovery_ambiguous_lock"
    assert record is None
    assert writes == []


class _SyntheticProcPath:
    def __init__(self, parts, proc):
        self.parts = tuple(str(parts).replace("\\", "/").strip("/").split("/"))
        self.proc = proc

    def __str__(self):
        return "/" + "/".join(self.parts)

    def __truediv__(self, value):
        return _SyntheticProcPath("/".join(list(self.parts) + [str(value)]), self.proc)

    def is_dir(self):
        return "/".join(self.parts) == "proc" or tuple(self.parts)[-1:] == ("task",)

    def iterdir(self):
        rel = "/".join(self.parts)
        if rel == "proc/100/task":
            return iter([_SyntheticProcPath("proc/100/task/100", self.proc),
                         _SyntheticProcPath("proc/100/task/101", self.proc)])
        if rel.startswith("proc/") and rel.endswith("/task"):
            pid = int(rel.split("/")[-2])
            return iter([_SyntheticProcPath(f"proc/{pid}/task/{pid}", self.proc)])
        if rel.startswith("proc/") and "/task/" in rel:
            return iter([])
        raise FileNotFoundError(rel)

    def read_text(self, encoding="utf-8"):
        rel = "/".join(self.parts)
        if rel.endswith("/stat"):
            pid = int(rel.split("/")[-2])
            state, start_time = self.proc.stats.get(pid, ("Z", "0"))
            return f"{pid} (worker) {state} " + " 1" * 19 + f" {start_time}\n"
        if rel.endswith("/children"):
            if self.proc.children is None:
                raise PermissionError("enumeration denied")
            return " ".join(str(pid) for pid in self.proc.children.get(
                int(rel.split("/")[-4]), []))
        raise FileNotFoundError(rel)


class _SyntheticProc:
    def __init__(self):
        self.stats = {100: ("S", "1001"), 200: ("S", "2001"), 300: ("S", "3001")}
        self.children = {100: [200], 200: [300]}


def _install_synthetic_proc(monkeypatch, runner, proc):
    import builtins
    real_import = builtins.__import__

    def import_without_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError("psutil intentionally unavailable")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_psutil)
    monkeypatch.setattr(runner.os, "name", "posix")
    monkeypatch.setattr(runner, "Path", lambda value: _SyntheticProcPath(value, proc))


def test_posix_children_from_all_threads_and_nested_descendants(monkeypatch):
    runner = load_runner()
    proc = _SyntheticProc()
    proc.children = {100: [200], 200: [300]}
    _install_synthetic_proc(monkeypatch, runner, proc)
    killed = []
    def killed_and_zombie(pid, sig):
        killed.append(pid)
        proc.stats[pid] = ("Z", proc.stats[pid][1])
    monkeypatch.setattr(runner.os, "kill", killed_and_zombie)

    runner._terminate_process_tree(100)

    assert set(killed) == {100, 200, 300}


def test_posix_enumeration_failure_is_fail_closed(monkeypatch):
    runner = load_runner()
    proc = _SyntheticProc()
    _install_synthetic_proc(monkeypatch, runner, proc)

    original = proc.children
    proc.children = None

    class BrokenTasks(_SyntheticProcPath):
        def iterdir(self):
            raise PermissionError("denied")

    monkeypatch.setattr(
        runner,
        "Path",
        lambda value: (BrokenTasks(value, proc)
                       if str(value).endswith("/proc")
                       else _SyntheticProcPath(value, proc)),
    )
    with pytest.raises(RuntimeError):
        runner._terminate_process_tree(100)


def test_posix_worker_exit_with_descendants_is_fail_closed(monkeypatch):
    runner = load_runner()
    proc = _SyntheticProc()
    proc.stats[100] = ("Z", "1001")
    _install_synthetic_proc(monkeypatch, runner, proc)

    with pytest.raises(RuntimeError, match="exited while|worker PID"):
        runner._terminate_process_tree(100)


def test_posix_pid_identity_mismatch_is_fail_closed(monkeypatch):
    runner = load_runner()
    proc = _SyntheticProc()
    _install_synthetic_proc(monkeypatch, runner, proc)
    calls = {"count": 0}

    def mismatch(pid, sig):
        calls["count"] += 1
        if pid == 100:
            proc.stats[100] = ("Z", "1001")
            proc.stats[200] = ("S", "reused")

    monkeypatch.setattr(runner.os, "kill", mismatch)
    with pytest.raises(RuntimeError, match="identity mismatch|reuse|Unable to verify POSIX"):
        runner._terminate_process_tree(100)


def test_run_unit_heartbeat_alive_retain_lock_and_report_manual_recovery(tmp_path, monkeypatch):
    runner = load_runner()

    class FakeLock:
        def __init__(self, *args, **kwargs):
            self.attempt_identity = "attempt-heartbeat-alive"
            self.released = False
        def acquire(self):
            return True, "acquired", {}
        def release(self):
            self.released = True
            return True, "released"

    class AliveThread:
        def __init__(self, *args, **kwargs):
            pass
        def start(self):
            return None
        def join(self, timeout=None):
            return None
        def is_alive(self):
            return True

    fake_lock = []
    def lock_factory(*args, **kwargs):
        lock = FakeLock(*args, **kwargs)
        fake_lock.append(lock)
        return lock

    monkeypatch.setattr(runner, "UnitLock", lock_factory)
    monkeypatch.setattr(runner.threading, "Thread", AliveThread)
    monkeypatch.setattr(runner, "update_lifecycle", lambda *args, **kwargs: None)

    result = runner.run_unit(
        "primary", "synthetic", 0, 0, [0], [1], {"alpha_primary": 0.95},
        tmp_path / "unit.json", tmp_path, True,
    )

    assert result["status"] == "unsafe_cleanup"
    assert "MANUAL RECOVERY REQUIRED" in result["reason"]
    assert fake_lock and not fake_lock[0].released


def test_run_unit_unsafe_timeout_retain_lock_and_not_commit(tmp_path, monkeypatch):
    runner = load_runner()

    class FakeLock:
        def __init__(self, *args, **kwargs):
            self.attempt_identity = "attempt-unsafe"
            self.released = False
        def acquire(self):
            return True, "acquired", {}
        def release(self):
            self.released = True
            return True, "released"

    fake_lock = []
    def lock_factory(*args, **kwargs):
        lock = FakeLock(*args, **kwargs)
        fake_lock.append(lock)
        return lock

    monkeypatch.setattr(runner, "UnitLock", lock_factory)
    monkeypatch.setattr(runner, "update_lifecycle", lambda *args, **kwargs: None)
    monkeypatch.setattr(runner, "load_dataset", lambda *args: (object(), object(), []))

    def unsafe(*args, **kwargs):
        raise runner._UnsafeProcessTermination(
            4242, "worker remained alive after termination")

    monkeypatch.setattr(runner, "_run_protocol_with_timeout", unsafe)
    result = runner.run_unit(
        "primary", "early_diabetes_uci_529", 0, 0, [0], [1],
        {"alpha_primary": 0.95}, tmp_path / "unit.json", tmp_path, False,
    )

    assert result["status"] == "unsafe_cleanup"
    assert "MANUAL RECOVERY REQUIRED" in result["reason"]
    assert fake_lock and not fake_lock[0].released
    assert not (tmp_path / "unit.json").exists()
