"""Fail-closed authorization for the compact production experiment."""
from __future__ import annotations

from threading import Lock
from time import time


FULL_EXPERIMENT_CONFIRMATION_PHRASE = (
    "AUTHORIZE FULL FIVE-FOLD COMPACT EXPERIMENT"
)

_AUTHORIZATION_SEAL = object()
AUTHORIZATION_MAX_AGE_SECONDS = 24 * 60 * 60


class ProductionAuthorizationError(PermissionError):
    """Raised when production execution lacks explicit authorization."""


class ProductionAuthorization:
    """A one-use capability created only by an explicit confirmation."""

    __slots__ = ("_seal", "_source", "_used", "_lock", "_expires_at")

    def __init__(self, seal: object, source: str):
        if seal is not _AUTHORIZATION_SEAL:
            raise TypeError(
                "ProductionAuthorization cannot be constructed directly; "
                "use issue_production_authorization with an explicit phrase."
            )
        self._seal = seal
        self._source = source
        self._used = False
        self._lock = Lock()
        self._expires_at = time() + AUTHORIZATION_MAX_AGE_SECONDS

    @property
    def source(self) -> str:
        return self._source

    def _consume(self) -> None:
        if self._seal is not _AUTHORIZATION_SEAL:
            raise ProductionAuthorizationError(
                "Production authorization capability is invalid."
            )
        with self._lock:
            if time() >= self._expires_at:
                raise ProductionAuthorizationError(
                    "Production authorization capability has expired; "
                    "a new explicit confirmation is required."
                )
            if self._used:
                raise ProductionAuthorizationError(
                    "Production authorization capability was already used; "
                    "a new explicit confirmation is required for every run or restart."
                )
            self._used = True


class ProductionExecutionPermit:
    """Run-scoped permission for the compact runner's five sequential folds."""

    __slots__ = ("_seal", "_next_fold", "_lock", "_expires_at")

    def __init__(self, seal: object):
        if seal is not _AUTHORIZATION_SEAL:
            raise TypeError("ProductionExecutionPermit cannot be constructed directly.")
        self._seal = seal
        self._next_fold = 0
        self._lock = Lock()
        self._expires_at = time() + AUTHORIZATION_MAX_AGE_SECONDS

    def _claim_fold(self, repeat: int, fold: int) -> None:
        if self._seal is not _AUTHORIZATION_SEAL:
            raise ProductionAuthorizationError(
                "Production execution permit is invalid."
            )
        with self._lock:
            if time() >= self._expires_at:
                raise ProductionAuthorizationError(
                    "Production execution permit has expired; "
                    "a new authorization is required."
                )
            if repeat != 0 or fold != self._next_fold or fold >= 5:
                raise ProductionAuthorizationError(
                    "Compact production folds must use one fresh authorization "
                    "in repeat 0 and execute exactly once in order from fold 0 to 4."
                )
            self._next_fold += 1


def issue_production_authorization(
    confirmation_phrase: str,
    *,
    source: str,
) -> ProductionAuthorization:
    if confirmation_phrase != FULL_EXPERIMENT_CONFIRMATION_PHRASE:
        raise ProductionAuthorizationError(
            "Production authorization requires the exact explicit confirmation phrase."
        )
    if source not in {"cli", "python_api"}:
        raise ProductionAuthorizationError(
            "Production authorization source must be 'cli' or 'python_api'."
        )
    return ProductionAuthorization(_AUTHORIZATION_SEAL, source)


def authorize_compact_execution(
    mode: str,
    config: dict,
    authorization: ProductionAuthorization | None = None,
) -> ProductionExecutionPermit | None:
    if mode == "diagnostic":
        if authorization is not None:
            raise ProductionAuthorizationError(
                "Diagnostic mode does not accept a production authorization capability."
            )
        return None
    if mode != "production":
        raise ValueError(f"Unsupported compact run mode: {mode}")

    execution = config.get("execution")
    if not isinstance(execution, dict) or type(
        execution.get("full_main_experiment_authorized")
    ) is not bool:
        raise ProductionAuthorizationError(
            "Production execution requires execution.full_main_experiment_authorized "
            "to be an explicit YAML boolean."
        )
    if execution["full_main_experiment_authorized"] is not True:
        raise ProductionAuthorizationError(
            "Production execution is disabled: execution.full_main_experiment_authorized "
            "is false. Enable it only after explicit approval."
        )
    if type(authorization) is not ProductionAuthorization:
        raise ProductionAuthorizationError(
            "Production execution requires a one-use ProductionAuthorization "
            "capability; a configuration value or boolean alone is insufficient."
        )
    authorization._consume()
    return ProductionExecutionPermit(_AUTHORIZATION_SEAL)


def authorize_compact_outer_fold(
    protocol_id: str | None,
    mode: str | None,
    repeat: int,
    fold: int,
    execution_permit: ProductionExecutionPermit | None,
    *,
    dataset_id: str | None = None,
    runtime_config: dict | None = None,
) -> None:
    runtime_config = runtime_config if isinstance(runtime_config, dict) else {}
    runtime_context = runtime_config.get("runtime_context")
    runtime_context = runtime_context if isinstance(runtime_context, dict) else {}

    compact_methods = [
        "ALL", "MI", "BPSO", "BGWO", "BGA",
        "MI+BPSO", "MI+BGWO", "MI+BGA",
    ]
    compact_context = (
        runtime_context.get("compact_protocol_id") == "diabetes_compact_v1"
        or runtime_context.get("protocol_id") == "diabetes_compact_v1"
    )
    strong_compact_settings = (
        dataset_id == "early_diabetes_uci_529"
        and runtime_config.get("global_seed") == 2026
        and runtime_config.get("inner_splits") == 3
        and runtime_config.get("fitness_splits") == 2
        and runtime_config.get("alpha_primary") == 0.95
        and runtime_config.get("optimizer_runs") == 2
        and runtime_config.get("pop") == 10
        and runtime_config.get("budget") == 100
        and runtime_config.get("methods") == compact_methods
    )
    compact_execution = (
        protocol_id == "diabetes_compact_v1"
        or compact_context
        or strong_compact_settings
    )
    if not compact_execution:
        if execution_permit is not None:
            raise ProductionAuthorizationError(
                "A compact production permit cannot be used in legacy protocol execution."
            )
        return
    if protocol_id is None:
        raise ProductionAuthorizationError(
            "Compact protocol identity marker is missing; direct fold execution "
            "cannot establish compact authorization."
        )
    if protocol_id != "diabetes_compact_v1":
        raise ProductionAuthorizationError(
            f"Unsupported compact protocol execution marker: {protocol_id}"
        )
    if mode == "diagnostic":
        if execution_permit is not None:
            raise ProductionAuthorizationError(
                "Diagnostic fold execution cannot use a production permit."
            )
        return
    if mode != "production" or type(execution_permit) is not ProductionExecutionPermit:
        raise ProductionAuthorizationError(
            "Compact production fold execution requires a run-scoped permit "
            "issued by the production authorization gate."
        )
    execution_permit._claim_fold(repeat, fold)
