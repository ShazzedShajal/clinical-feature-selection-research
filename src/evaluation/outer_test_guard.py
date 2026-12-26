from __future__ import annotations


class OuterTestAccessError(PermissionError):
    pass


class OuterTestVault:
    """Architecture-level vault for one outer test partition.

    Access is denied until training-side finalization is explicitly authorized.
    Materialization is permitted exactly once.
    """

    def __init__(self, X_full, y_full, test_indices):
        self._X_full = X_full
        self._y_full = y_full
        self._test_indices = tuple(map(int, test_indices))
        self._authorized = False
        self._materialized = False

    def authorize(self) -> None:
        if self._materialized:
            raise OuterTestAccessError("outer test has already been materialized")
        if self._authorized:
            raise OuterTestAccessError("outer test has already been authorized")
        self._authorized = True

    def materialize_once(self):
        if not self._authorized:
            raise OuterTestAccessError("outer test access is not authorized")
        if self._materialized:
            raise OuterTestAccessError("outer test may be materialized exactly once")
        self._materialized = True
        Xte = self._X_full.iloc[list(self._test_indices)].reset_index(drop=True)
        yte = self._y_full[list(self._test_indices)]
        return Xte, yte

    @property
    def authorized(self) -> bool:
        return self._authorized

    @property
    def materialized(self) -> bool:
        return self._materialized
