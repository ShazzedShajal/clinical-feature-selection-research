from __future__ import annotations

import json
import os
import errno
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


LIFECYCLE_STATES = {"PENDING", "RUNNING", "COMPLETED", "FAILED", "TIMEOUT", "INTERRUPTED"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def identity_tuple(experiment: str, dataset: str, repeat: int, fold: int, alpha: float) -> tuple:
    if (not isinstance(experiment, str)
            or not isinstance(dataset, str)
            or type(repeat) is not int
            or type(fold) is not int
            or type(alpha) not in (int, float)):
        raise ValueError("Malformed unit identity")
    if isinstance(alpha, float) and (alpha != alpha or alpha in (float("inf"), float("-inf"))):
        raise ValueError("Malformed unit identity alpha")
    return (experiment, dataset, repeat, fold, float(alpha))


def strict_identity_matches(recorded_identity, expected_identity) -> bool:
    if not isinstance(recorded_identity, (list, tuple)) or len(recorded_identity) != 5:
        return False
    if not isinstance(expected_identity, (list, tuple)) or len(expected_identity) != 5:
        return False
    experiment, dataset, repeat, fold, alpha = recorded_identity
    expected_experiment, expected_dataset, expected_repeat, expected_fold, expected_alpha = expected_identity
    if (not isinstance(experiment, str)
            or not isinstance(dataset, str)
            or type(repeat) is not int
            or type(fold) is not int
            or type(alpha) not in (int, float)
            or isinstance(alpha, bool)):
        return False
    if (not isinstance(expected_experiment, str)
            or not isinstance(expected_dataset, str)
            or type(expected_repeat) is not int
            or type(expected_fold) is not int
            or type(expected_alpha) not in (int, float)
            or isinstance(expected_alpha, bool)):
        return False
    return (
        experiment == expected_experiment
        and dataset == expected_dataset
        and repeat == expected_repeat
        and fold == expected_fold
        and abs(float(alpha) - float(expected_alpha)) < 1e-12
    )


def identity_slug(identity: tuple) -> str:
    experiment, dataset, repeat, fold, alpha = identity
    return f"{experiment}__{dataset}__r{int(repeat)}__f{int(fold)}__a{int(round(float(alpha) * 100)):03d}"


def lifecycle_path(lifecycle_root: Path, identity: tuple) -> Path:
    return Path(lifecycle_root) / f"{identity_slug(identity)}.json"


def lock_path(lock_root: Path, identity: tuple) -> Path:
    return Path(lock_root) / f"{identity_slug(identity)}.lock"


def fsync_directory(directory: Path) -> None:
    if os.name == "nt":
        return
    fd = os.open(str(directory), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_move_noreplace(source: Path, destination: Path) -> None:
    """Atomically move source to destination without replacing an existing file."""
    source = Path(source)
    destination = Path(destination)

    if os.name == "nt":
        import ctypes

        MOVEFILE_WRITE_THROUGH = 0x00000008
        moved = ctypes.windll.kernel32.MoveFileExW(
            str(source),
            str(destination),
            MOVEFILE_WRITE_THROUGH,
        )
        if not moved:
            error = ctypes.get_last_error()
            raise OSError(error, f"Atomic no-overwrite move failed: {destination}")
        return

    import ctypes
    import ctypes.util

    libc_name = ctypes.util.find_library("c")
    if not libc_name:
        raise OSError(errno.ENOTSUP, "No C library available for atomic no-overwrite commit")
    libc = ctypes.CDLL(libc_name, use_errno=True)

    if sys.platform.startswith("linux"):
        renameat2 = getattr(libc, "renameat2", None)
        if renameat2 is None:
            raise OSError(errno.ENOTSUP, "renameat2 unavailable; atomic no-overwrite commit refused")
        AT_FDCWD = -100
        RENAME_NOREPLACE = 1
        renameat2.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        renameat2.restype = ctypes.c_int
        result = renameat2(
            AT_FDCWD,
            os.fsencode(source),
            AT_FDCWD,
            os.fsencode(destination),
            RENAME_NOREPLACE,
        )
        if result == 0:
            return
        error = ctypes.get_errno()
        raise OSError(error, f"Atomic no-overwrite move failed: {destination}")

    if sys.platform == "darwin":
        renamex_np = getattr(libc, "renamex_np", None)
        if renamex_np is None:
            raise OSError(errno.ENOTSUP, "renamex_np unavailable; atomic no-overwrite commit refused")
        RENAME_EXCL = 4
        renamex_np.argtypes = [
            ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        renamex_np.restype = ctypes.c_int
        result = renamex_np(
            os.fsencode(source),
            os.fsencode(destination),
            RENAME_EXCL,
        )
        if result == 0:
            return
        error = ctypes.get_errno()
        raise OSError(error, f"Atomic no-overwrite move failed: {destination}")

    raise OSError(errno.ENOTSUP, "Atomic no-overwrite commit is unsupported on this platform")


def atomic_json(path: Path, value: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        fsync_directory(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_commit_result(destination: Path, payload: dict, default=None) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, allow_nan=False, default=default)
            stream.flush()
            os.fsync(stream.fileno())

        if destination.exists():
            # Compatibility callers may supply an existing valid result; never replace it.
            raise FileExistsError(f"Refusing to replace existing result: {destination}")
        atomic_move_noreplace(temporary, destination)
        fsync_directory(destination.parent)
        return destination
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_commit_or_preserve_valid(destination: Path, payload: dict, strict_validator) -> tuple[bool, str]:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        validation = strict_validator(destination)
        if getattr(validation, "valid", False):
            return False, "strictly_valid_result_preserved"

    temporary = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        atomic_move_noreplace(temporary, destination)
        fsync_directory(destination.parent)
        validation = strict_validator(destination)
        if getattr(validation, "valid", False):
            return True, "strict_validation_passed"
        return True, "result_committed_but_strict_validation_failed"
    finally:
        if temporary.exists():
            temporary.unlink()


def read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def process_alive(pid: int) -> tuple[str, bool]:
    if not isinstance(pid, int) or pid <= 0:
        return "invalid_pid", False
    try:
        import psutil
        if not psutil.pid_exists(pid):
            return "dead", False
        process = psutil.Process(pid)
        if process.status() == psutil.STATUS_ZOMBIE:
            return "dead", False
        return "alive", True
    except ImportError:
        # psutil is required for fail-safe ownership checks.
        return "ambiguous_no_psutil", False
    except Exception as exc:
        name = getattr(exc, "__class__", type(exc)).__name__
        return f"ambiguous_{name}", False


def capture_process_identity(pid: int) -> dict | None:
    """Capture the fields needed to distinguish a stopped owner from PID reuse."""
    if not isinstance(pid, int) or pid <= 0:
        return None
    try:
        import psutil
        process = psutil.Process(pid)
        return {
            "pid": int(pid),
            "create_time": float(process.create_time()),
            "executable": str(process.exe()),
        }
    except ImportError:
        return None
    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
        return None
    except Exception:
        return None


def process_identity_matches(record: dict | None, pid: int) -> bool:
    if not isinstance(record, dict):
        return False
    if record.get("pid") != pid:
        return False
    try:
        import psutil
        process = psutil.Process(pid)
        if process.status() == psutil.STATUS_ZOMBIE:
            return False
        if abs(float(process.create_time()) - float(record["create_time"])) > 1e-3:
            return False
        if record.get("executable") and str(record["executable"]) != str(process.exe()):
            return False
        return True
    except ImportError:
        return False
    except Exception:
        return False


def infer_staging_root(out_path: str | Path, repository_root: str | Path,
                       exp: str, ds: str, results_root: str | Path | None = None) -> Path | None:
    """Infer the worker staging root only from an explicit canonical layout."""
    out_path = Path(out_path).resolve()
    repository_root = Path(repository_root).resolve()

    if results_root is not None:
        return Path(results_root).resolve().parent

    local_results = repository_root / "experiments" / "results_raw"
    try:
        out_path.relative_to(local_results.resolve())
        return (repository_root / "experiments").resolve()
    except ValueError:
        pass

    matches = []
    for candidate in out_path.parents:
        if candidate.name != "results":
            continue
        try:
            relative = out_path.relative_to(candidate)
        except ValueError:
            continue
        parts = relative.parts
        if len(parts) == 3 and parts[0] == str(exp) and parts[1] == str(ds):
            matches.append(candidate.parent)
    if len(matches) == 1:
        return matches[0].resolve()
    return None


class UnitLock:
    def __init__(self, lock_root: Path, identity: tuple, attempt_identity: str | None = None):
        self.path = lock_path(Path(lock_root), identity)
        self.identity = identity
        self.attempt_identity = attempt_identity or uuid.uuid4().hex
        self.owner_pid = os.getpid()
        self._fd = None
        self._windows_handle = None
        self._owned = False
        self._acquired_record = None

    def _existing_identity_matches(self, recorded_identity) -> bool:
        return strict_identity_matches(recorded_identity, self.identity)

    def _valid_released_record(self, record: dict) -> bool:
        if not isinstance(record, dict):
            return False
        owner_pid = record.get("owner_pid")
        attempt_identity = record.get("attempt_identity")
        acquired_at = record.get("acquired_at")
        released_at = record.get("released_at")
        return (
            record.get("released") is True
            and isinstance(owner_pid, int)
            and not isinstance(owner_pid, bool)
            and owner_pid > 0
            and isinstance(attempt_identity, str)
            and bool(attempt_identity)
            and isinstance(acquired_at, str)
            and bool(acquired_at)
            and isinstance(released_at, str)
            and bool(released_at)
            and self._existing_identity_matches(record.get("unit_identity"))
        )

    def acquire(self) -> tuple[bool, str, dict | None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "owner_pid": self.owner_pid,
            "owner_process_identity": capture_process_identity(self.owner_pid),
            "attempt_identity": self.attempt_identity,
            "unit_identity": list(self.identity),
            "acquired_at": utc_now(),
        }
        if os.name == "nt":
            return self._acquire_windows(record)
        return self._acquire_posix(record)

    def _close_owned_handle(self) -> None:
        if self._fd is not None:
            try:
                if os.name != "nt":
                    import fcntl
                    fcntl.flock(self._fd, fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                os.close(self._fd)
            except Exception:
                pass
            self._fd = None
        if self._windows_handle is not None:
            import ctypes
            try:
                class OVERLAPPED(ctypes.Structure):
                    _fields_ = [
                        ("Internal", ctypes.c_void_p),
                        ("InternalHigh", ctypes.c_void_p),
                        ("Offset", ctypes.c_ulong),
                        ("OffsetHigh", ctypes.c_ulong),
                        ("hEvent", ctypes.c_void_p),
                    ]
                overlapped = OVERLAPPED()
                ctypes.windll.kernel32.UnlockFileEx(
                    self._windows_handle, 0, 1, 0, ctypes.byref(overlapped)
                )
            except Exception:
                pass
            ctypes.windll.kernel32.CloseHandle(self._windows_handle)
            self._windows_handle = None
        self._owned = False

    def _acquire_posix(self, record: dict) -> tuple[bool, str, dict | None]:
        try:
            import fcntl
        except ImportError:
            return False, "unsupported_platform_fcntl_unavailable", None
        try:
            self._fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._write_owned_record(record)
            self._owned = True
            self._acquired_record = dict(record)
            return True, "acquired", record
        except FileExistsError:
            try:
                self._fd = os.open(str(self.path), os.O_RDWR)
                fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self._close_owned_handle()
                return False, "live_owner_flock", None
            except PermissionError as exc:
                self._close_owned_handle()
                return False, f"manual_recovery_{type(exc).__name__}", None
            except Exception as exc:
                self._close_owned_handle()
                return False, f"lock_error_{type(exc).__name__}", None

            try:
                fd_stat = os.fstat(self._fd)
                path_stat = self.path.stat()
                if (fd_stat.st_dev, fd_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino):
                    self._close_owned_handle()
                    return False, "lock_changed_retry_acquisition", None
            except Exception as exc:
                self._close_owned_handle()
                return False, f"manual_recovery_{type(exc).__name__}", None

            existing = self._read_owned_record()
            if not isinstance(existing, dict):
                self._close_owned_handle()
                return False, "manual_recovery_ambiguous_lock", None
            if not self._existing_identity_matches(existing.get("unit_identity")):
                self._close_owned_handle()
                return False, "manual_recovery_identity_mismatch", existing
            if existing.get("released") is True:
                if not self._valid_released_record(existing):
                    self._close_owned_handle()
                    return False, "manual_recovery_malformed_released_record", existing
                try:
                    self._write_owned_record(record)
                    self._owned = True
                    self._acquired_record = dict(record)
                    return True, "released_lock_reacquired", record
                except Exception as exc:
                    self._close_owned_handle()
                    return False, f"lock_error_{type(exc).__name__}", None
            return self._handle_existing_record(existing, record)
        except BlockingIOError:
            self._close_owned_handle()
            return False, "live_owner_flock", None
        except Exception as exc:
            self._close_owned_handle()
            return False, f"lock_error_{type(exc).__name__}", None

    def _handle_existing_record(self, existing: dict, candidate: dict) -> tuple[bool, str, dict | None]:
        pid = existing.get("owner_pid")
        identity = existing.get("unit_identity")
        attempt = existing.get("attempt_identity")
        if not self._existing_identity_matches(identity) or not isinstance(attempt, str):
            self._close_owned_handle()
            return False, "manual_recovery_identity_mismatch", existing
        owner_identity = existing.get("owner_process_identity")
        if not isinstance(owner_identity, dict) or owner_identity.get("pid") != pid:
            self._close_owned_handle()
            return False, "manual_recovery_owner_process_identity_missing", existing
        status, alive = process_alive(pid)
        if alive:
            if not process_identity_matches(owner_identity, pid):
                self._close_owned_handle()
                return False, "manual_recovery_owner_process_identity_mismatch", existing
            self._close_owned_handle()
            return False, f"live_owner_{status}", existing
        if status != "dead":
            self._close_owned_handle()
            return False, f"manual_recovery_{status}", existing
        try:
            same = self._read_owned_record()
            if same != existing:
                self._close_owned_handle()
                return False, "lock_changed_retry_acquisition", None
            self._write_owned_record(candidate)
            self._owned = True
            self._acquired_record = dict(candidate)
            return True, "stale_lock_recovered", candidate
        except Exception as exc:
            self._close_owned_handle()
            return False, f"lock_error_{type(exc).__name__}", None

    def _read_owned_record(self):
        if self._fd is not None:
            if os.name == "nt":
                length = os.fstat(self._fd).st_size
                os.lseek(self._fd, 0, os.SEEK_SET)
                chunks = []
                remaining = length
                while remaining:
                    data = os.read(self._fd, remaining)
                    if not data:
                        break
                    chunks.append(data)
                    remaining -= len(data)
            else:
                length = os.fstat(self._fd).st_size
                chunks = []
                offset = 0
                while offset < length:
                    data = os.pread(self._fd, max(1, length - offset), offset)
                    if not data:
                        break
                    chunks.append(data)
                    offset += len(data)
            try:
                return json.loads(b"".join(chunks).decode("utf-8"))
            except Exception:
                return None
        if self._windows_handle is not None:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.GetFileSize.restype = ctypes.c_ulong
            kernel32.SetFilePointer.argtypes = [
                ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_ulong
            ]
            kernel32.ReadFile.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p
            ]
            size = kernel32.GetFileSize(self._windows_handle, None)
            if size == 0xFFFFFFFF:
                return None
            kernel32.SetFilePointer(self._windows_handle, 0, None, 0)
            buffer = ctypes.create_string_buffer(size)
            read = ctypes.c_ulong()
            if not kernel32.ReadFile(self._windows_handle, buffer, size, ctypes.byref(read), None):
                return None
            try:
                return json.loads(buffer.raw[:read.value].decode("utf-8"))
            except Exception:
                return None
        return None

    def _write_owned_record(self, record: dict) -> None:
        payload = json.dumps(record, sort_keys=True).encode("utf-8")
        if self._fd is not None:
            os.ftruncate(self._fd, 0)
            os.lseek(self._fd, 0, os.SEEK_SET)
            view = memoryview(payload)
            while view:
                written = os.write(self._fd, view)
                view = view[written:]
            os.fsync(self._fd)
            return
        if self._windows_handle is not None:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetFilePointer.argtypes = [
                ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_ulong
            ]
            kernel32.WriteFile.argtypes = [
                ctypes.c_void_p, ctypes.c_char_p, ctypes.c_ulong,
                ctypes.POINTER(ctypes.c_ulong), ctypes.c_void_p
            ]
            kernel32.WriteFile.restype = ctypes.c_int
            kernel32.SetFilePointer(self._windows_handle, 0, None, 0)
            written = ctypes.c_ulong()
            if not kernel32.WriteFile(self._windows_handle, payload, len(payload), ctypes.byref(written), None):
                raise ctypes.WinError(ctypes.get_last_error())
            kernel32.SetFilePointer(self._windows_handle, len(payload), None, 0)
            kernel32.SetEndOfFile(self._windows_handle)
            kernel32.FlushFileBuffers(self._windows_handle)
            return
        raise OSError("Lock has no open OS handle")

    def _acquire_windows(self, record: dict) -> tuple[bool, str, dict | None]:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateFileW.argtypes = [
            ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p
        ]
        kernel32.CreateFileW.restype = ctypes.c_void_p
        GENERIC_READ = 0x80000000
        GENERIC_WRITE = 0x40000000
        FILE_SHARE_READ = 0x00000001
        OPEN_EXISTING = 3
        CREATE_NEW = 1
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

        handle = kernel32.CreateFileW(
            str(self.path), GENERIC_READ | GENERIC_WRITE, 0,
            None, CREATE_NEW, 0x00000080, None
        )
        if handle and handle != INVALID_HANDLE_VALUE:
            self._windows_handle = handle
            try:
                self._write_owned_record(record)
                if not self._lock_windows_handle():
                    self._close_owned_handle()
                    return False, "lock_error_windows_lock_failed", None
                self._owned = True
                self._acquired_record = dict(record)
                return True, "acquired", record
            except Exception as exc:
                self._close_owned_handle()
                return False, f"lock_error_{type(exc).__name__}", None

        handle = kernel32.CreateFileW(
            str(self.path), GENERIC_READ | GENERIC_WRITE,
            0, None, OPEN_EXISTING, 0x00000080, None
        )
        if not handle or handle == INVALID_HANDLE_VALUE:
            error = ctypes.get_last_error()
            return False, f"manual_recovery_windows_access_denied_{error}", None
        self._windows_handle = handle
        if not self._lock_windows_handle():
            self._close_owned_handle()
            return False, "live_owner_windows_lock", None

        existing = self._read_owned_record()
        if not isinstance(existing, dict):
            self._close_owned_handle()
            return False, "manual_recovery_ambiguous_lock", None
        if not self._existing_identity_matches(existing.get("unit_identity")):
            self._close_owned_handle()
            return False, "manual_recovery_identity_mismatch", existing
        if existing.get("released") is True:
            if not self._valid_released_record(existing):
                self._close_owned_handle()
                return False, "manual_recovery_malformed_released_record", existing
            try:
                self._write_owned_record(record)
                self._owned = True
                self._acquired_record = dict(record)
                return True, "released_lock_reacquired", record
            except Exception as exc:
                self._close_owned_handle()
                return False, f"lock_error_{type(exc).__name__}", None
        return self._handle_existing_record(existing, record)

    def _lock_windows_handle(self) -> bool:
        import ctypes
        class OVERLAPPED(ctypes.Structure):
            _fields_ = [
                ("Internal", ctypes.c_void_p),
                ("InternalHigh", ctypes.c_void_p),
                ("Offset", ctypes.c_ulong),
                ("OffsetHigh", ctypes.c_ulong),
                ("hEvent", ctypes.c_void_p),
            ]
        overlapped = OVERLAPPED()
        kernel32 = ctypes.windll.kernel32
        kernel32.LockFileEx.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
            ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p
        ]
        kernel32.LockFileEx.restype = ctypes.c_int
        return bool(kernel32.LockFileEx(
            self._windows_handle, 0x00000002, 0, 1, 0, ctypes.byref(overlapped)
        ))

    def release(self) -> tuple[bool, str]:
        if not self._owned:
            existing = read_json(self.path)
            if (isinstance(existing, dict)
                    and existing.get("released") is True
                    and existing.get("owner_pid") == self.owner_pid
                    and existing.get("attempt_identity") == self.attempt_identity
                    and existing.get("unit_identity") == list(self.identity)):
                return True, "already_released"
            return False, "lock_owned_by_another_runner"
        existing = self._read_owned_record()
        if not isinstance(existing, dict):
            return False, "lock_missing_or_ambiguous"
        if self._acquired_record is not None and existing != self._acquired_record:
            return False, "lock_changed_before_release"
        if existing.get("owner_pid") != self.owner_pid:
            return False, "lock_owned_by_another_runner"
        if existing.get("attempt_identity") != self.attempt_identity:
            return False, "lock_attempt_mismatch"
        if existing.get("unit_identity") != list(self.identity):
            return False, "lock_identity_mismatch"

        if os.name == "nt":
            try:
                path_record = self._read_owned_record()
            except Exception:
                path_record = None
            if path_record != existing:
                return False, "lock_changed_before_release"
        else:
            path_record = read_json(self.path)
            if path_record != existing:
                return False, "lock_changed_before_release"
            try:
                fd_stat = os.fstat(self._fd)
                path_stat = self.path.stat()
                if (fd_stat.st_dev, fd_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino):
                    return False, "lock_changed_before_release"
            except FileNotFoundError:
                return False, "lock_changed_before_release"

        released = dict(existing)
        released["released"] = True
        released["released_at"] = utc_now()
        try:
            self._write_owned_record(released)
            self._close_owned_handle()
            return True, "released"
        except Exception:
            return False, "lock_release_error"


def update_lifecycle(lifecycle_root: Path, identity: tuple, state: str,
                     attempt: int, attempt_identity: str, process_id: int | None = None,
                     reason: str | None = None, start_timestamp: str | None = None,
                     heartbeat_timestamp: str | None = None,
                     result_path: str | None = None,
                     log_path: str | None = None,
                     staging_root: str | None = None) -> dict:
    if state not in LIFECYCLE_STATES:
        raise ValueError(f"Unknown lifecycle state: {state}")
    path = lifecycle_path(Path(lifecycle_root), identity)
    existing = read_json(path)
    previous = existing if isinstance(existing, dict) else {}
    record = dict(previous)
    record.update({
        "unit_identity": list(identity),
        "state": state,
        "attempt_number": int(attempt),
        "attempt_identity": attempt_identity,
        "process_id": process_id if process_id is not None else previous.get("process_id"),
        "heartbeat_timestamp": heartbeat_timestamp or utc_now(),
        "last_heartbeat_timestamp": heartbeat_timestamp or utc_now(),
    })
    record["start_timestamp"] = start_timestamp or previous.get("start_timestamp") or utc_now()
    if process_id is not None:
        process_identity = capture_process_identity(process_id)
        if process_identity is not None:
            record["process_identity"] = process_identity
    if result_path is not None:
        record["result_path"] = str(Path(result_path).resolve())
    if log_path is not None:
        record["log_path"] = str(Path(log_path).resolve())
    if staging_root is not None:
        record["staging_root"] = str(Path(staging_root).resolve())
    if state in {"COMPLETED", "FAILED", "TIMEOUT", "INTERRUPTED"}:
        record["end_timestamp"] = utc_now()
    if reason is not None:
        record["reason"] = str(reason)
    atomic_json(path, record)
    return record


def detect_abandoned_running(lifecycle_root: Path) -> list[dict]:
    root = Path(lifecycle_root)
    findings = []
    if not root.exists():
        return findings
    for path in sorted(root.glob("*.json")):
        record = read_json(path)
        if not isinstance(record, dict) or record.get("state") != "RUNNING":
            continue
        pid = record.get("process_id")
        status, alive = process_alive(pid)
        findings.append({
            "lifecycle_file": str(path),
            "unit_identity": record.get("unit_identity"),
            "process_id": pid,
            "owner_status": status,
            "recoverable": status == "dead",
            "classification": "abandoned_running" if status == "dead" else "manual_recovery_required",
        })
    return findings


def find_orphan_temporaries(results_root: Path) -> list[dict]:
    root = Path(results_root)
    findings = []
    if not root.exists():
        return findings
    for path in sorted(root.rglob("*")):
        if path.is_file() and (path.suffix == ".tmp" or ".tmp." in path.name or path.name.endswith(".tmp")):
            findings.append({
                "path": str(path),
                "classification": "orphan_temporary",
                "recoverable": False,
                "action": "preserve_for_manual_or_targeted_retry",
            })
    return findings
