"""Süreç içi olay sistemi (spec 6.4).

Olaylar değişmez Pydantic modelleridir. İlk sürümde abonelere eşzamanlı
(senkron) dağıtım yapılır; bu, hem asyncio döngüsü içinden hem dışından
güvenle çağrılabilir. Bir dinleyicinin hatası diğerlerini etkilemez.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from aracim.core.models.ids import new_id, utcnow

log = logging.getLogger(__name__)


class Event(BaseModel):
    model_config = ConfigDict(frozen=True)

    type: str
    id: str = Field(default_factory=new_id)
    ts: datetime = Field(default_factory=utcnow)
    workspace: str | None = None
    correlation_id: str | None = None  # tarama / workflow kimliği
    data: dict[str, Any] = Field(default_factory=dict)


Handler = Callable[[Event], None]

# Bilinen olay tipleri
SCAN_STATE_CHANGED = "scan.state_changed"
SCAN_PROGRESS = "scan.progress"
SCAN_OUTPUT_LINE = "scan.output_line"
PARSE_COMPLETED = "parse.completed"
PARSE_FAILED = "parse.failed"
OBSERVATION_CREATED = "observation.created"
ASSET_CREATED = "asset.created"
ASSET_UPDATED = "asset.updated"
SCOPE_DECISION = "scope.decision"
APPROVAL_REQUESTED = "approval.requested"


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> Callable[[], None]:
        """``"*"`` tüm olaylara abone olur. Aboneliği iptal eden fonksiyon döner."""
        self._handlers[event_type].append(handler)

        def unsubscribe() -> None:
            if handler in self._handlers[event_type]:
                self._handlers[event_type].remove(handler)

        return unsubscribe

    def publish(self, event: Event) -> None:
        for handler in [*self._handlers.get(event.type, ()), *self._handlers.get("*", ())]:
            try:
                handler(event)
            except Exception:
                log.exception("event handler failed for %s", event.type)

    def emit(self, event_type: str, **kwargs: Any) -> Event:
        data = kwargs.pop("data", {})
        event = Event(type=event_type, data=data, **kwargs)
        self.publish(event)
        return event
