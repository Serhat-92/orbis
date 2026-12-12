"""Tarama durum makinesi (spec 6.7)."""

from __future__ import annotations

from collections.abc import Callable

from orbis.core.exceptions import IllegalStateTransitionError
from orbis.core.models.enums import ScanState as S
from orbis.i18n import _

TRANSITIONS: dict[S, frozenset[S]] = {
    S.PENDING: frozenset({S.VALIDATING}),
    S.VALIDATING: frozenset({S.AWAITING_APPROVAL, S.READY, S.REJECTED}),
    # REJECTED: onaydan sonra, süreç başlamadan önceki kapsam yeniden kontrolü (R13)
    S.AWAITING_APPROVAL: frozenset({S.READY, S.DECLINED, S.REJECTED}),
    S.READY: frozenset({S.RUNNING, S.CANCELLED}),
    S.RUNNING: frozenset({S.COMPLETED, S.FAILED, S.TIMEOUT, S.CANCELLED}),
}


class Lifecycle:
    def __init__(
        self,
        state: S = S.PENDING,
        on_change: Callable[[S, S], None] | None = None,
    ) -> None:
        self.state = state
        self.history: list[S] = [state]
        self._on_change = on_change

    def can(self, new: S) -> bool:
        return new in TRANSITIONS.get(self.state, frozenset())

    def to(self, new: S) -> None:
        if not self.can(new):
            raise IllegalStateTransitionError(
                _("Geçersiz durum geçişi: {state} → {new}").format(state=self.state, new=new),
            )
        old, self.state = self.state, new
        self.history.append(new)
        if self._on_change:
            self._on_change(old, new)
