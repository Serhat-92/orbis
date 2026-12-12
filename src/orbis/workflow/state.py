"""Workflow çalışma ve görev durum makineleri (spec 11.6, 11.7). Saftır.

Görev::

    PENDING ─► WAITING_DEPS ─► AWAITING_APPROVAL ─► RUNNING ─► COMPLETED
                   │   │               │             ├─► FAILED ──┬─► (retry) RUNNING
                   │   │               ▼             ├─► TIMEOUT ─┘   (atla)  SKIPPED
                   │   │            DECLINED         ├─► CANCELLED
                   │   ├─► SKIPPED  (when: false)    ├─► INTERRUPTED (çökme) ─► AWAITING_APPROVAL
                   │   ├─► BLOCKED  (bağımlılık başarısız, on_failure: stop)
                   │   └─► REJECTED (kapsam reddi; asla yeniden denenmez)
                   └─► RUNNING (onay gerekmiyorsa)

Spec diyagramına iki netleştirme eklendi:
- ``REJECTED`` ayrı bir son durumdur: kapsam reddi yeniden denenmez (11.6).
- ``INTERRUPTED`` doğrudan ``RUNNING``'e dönemez: yarım kalmış tarama yalnızca kullanıcı
  onayıyla yeniden çalışır (11.7), bu yüzden önce ``AWAITING_APPROVAL``.

Çalışma::

    PENDING ─► RUNNING ─► COMPLETED | FAILED | CANCELLED
                 │  ▲
                 ▼  │
               PAUSED (etkileşimsiz modda onay bekliyor)
    RUNNING/PAUSED ─► INTERRUPTED (süreç öldü) ─► RUNNING (resume)
"""

from __future__ import annotations

from enum import StrEnum

from orbis.core.exceptions import OrbisError
from orbis.i18n import _


class TaskState(StrEnum):
    PENDING = "PENDING"
    WAITING_DEPS = "WAITING_DEPS"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    DECLINED = "DECLINED"
    SKIPPED = "SKIPPED"
    BLOCKED = "BLOCKED"
    REJECTED = "REJECTED"
    INTERRUPTED = "INTERRUPTED"


class RunState(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    INTERRUPTED = "INTERRUPTED"


T = TaskState
TASK_TRANSITIONS: dict[TaskState, frozenset[TaskState]] = {
    T.PENDING: frozenset({T.WAITING_DEPS, T.CANCELLED}),
    T.WAITING_DEPS: frozenset(
        {T.AWAITING_APPROVAL, T.RUNNING, T.SKIPPED, T.BLOCKED, T.REJECTED, T.CANCELLED}
    ),
    T.AWAITING_APPROVAL: frozenset({T.RUNNING, T.DECLINED, T.REJECTED, T.CANCELLED}),
    T.RUNNING: frozenset(
        {T.COMPLETED, T.FAILED, T.TIMEOUT, T.CANCELLED, T.INTERRUPTED, T.REJECTED}
    ),
    # Başarısız/zaman aşımı: yeniden dene (RUNNING), atla (SKIPPED) veya durdur (CANCELLED)
    T.FAILED: frozenset({T.RUNNING, T.SKIPPED, T.CANCELLED}),
    T.TIMEOUT: frozenset({T.RUNNING, T.SKIPPED, T.CANCELLED}),
    T.INTERRUPTED: frozenset({T.AWAITING_APPROVAL, T.SKIPPED, T.CANCELLED}),
    T.COMPLETED: frozenset(),
    T.CANCELLED: frozenset(),
    T.DECLINED: frozenset(),
    T.SKIPPED: frozenset(),
    T.BLOCKED: frozenset(),
    T.REJECTED: frozenset(),
}
# Yeniden çalıştırma: deneme sayacı artar (FAILED/TIMEOUT → RUNNING)
RETRY_EDGES = frozenset({(T.FAILED, T.RUNNING), (T.TIMEOUT, T.RUNNING)})

R = RunState
RUN_TRANSITIONS: dict[RunState, frozenset[RunState]] = {
    R.PENDING: frozenset({R.RUNNING, R.CANCELLED}),
    R.RUNNING: frozenset({R.PAUSED, R.COMPLETED, R.FAILED, R.CANCELLED, R.INTERRUPTED}),
    R.PAUSED: frozenset({R.RUNNING, R.CANCELLED, R.INTERRUPTED}),
    R.INTERRUPTED: frozenset({R.RUNNING, R.CANCELLED}),
    R.COMPLETED: frozenset(),
    R.FAILED: frozenset(),
    R.CANCELLED: frozenset(),
}


class InvalidTransitionError(OrbisError):
    code = "E7018"


def is_terminal_task(state: TaskState) -> bool:
    return not TASK_TRANSITIONS[state]


def is_terminal_run(state: RunState) -> bool:
    return not RUN_TRANSITIONS[state]


def check_task(old: TaskState, new: TaskState) -> None:
    if new not in TASK_TRANSITIONS[old]:
        allowed = ", ".join(sorted(TASK_TRANSITIONS[old])) or "yok (son durum)"
        raise InvalidTransitionError(
            _("görev {old} → {new} geçişi yok (izinli: {allowed})").format(
                old=old, new=new, allowed=allowed
            )
        )


def check_run(old: RunState, new: RunState) -> None:
    if new not in RUN_TRANSITIONS[old]:
        allowed = ", ".join(sorted(RUN_TRANSITIONS[old])) or "yok (son durum)"
        raise InvalidTransitionError(
            _("çalışma {old} → {new} geçişi yok (izinli: {allowed})").format(
                old=old, new=new, allowed=allowed
            )
        )
