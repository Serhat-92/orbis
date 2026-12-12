"""Servis köprüsü: Application Core ve Event Bus ile Textual arasındaki tek bağlantı.

- Olaylar (``*``) Textual mesajına (``BusEvent``) çevrilir. Olay hangi iş parçacığından
  yayınlanırsa yayınlansın ``post_message`` iş parçacığı güvenlidir; dinleyici UI'ya hiç
  dokunmaz.
- Okuma çağrıları senkron servislerdir; uygulama bunları ``run_worker(thread=True)`` ile
  çağırır, olay döngüsü bloklanmaz.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from textual.message import Message
from textual.message_pump import MessagePump

from orbis.core.application import Application
from orbis.core.events import Event
from orbis.reporting.model import Summary


class BusEvent(Message):
    """Event Bus'tan gelen bir olay (değişmez Pydantic modeli)."""

    def __init__(self, event: Event) -> None:
        super().__init__()
        self.event = event


@dataclass(frozen=True)
class WorkspaceView:
    name: str
    mode: str


class ServiceBridge:
    def __init__(self, application: Application) -> None:
        self.application = application
        self._unsubscribe: Callable[[], None] | None = None

    # ------------------------------------------------------------------ olaylar
    def attach(self, target: MessagePump) -> None:
        self.detach()

        def forward(event: Event) -> None:
            target.post_message(BusEvent(event))

        self._unsubscribe = self.application.bus.subscribe("*", forward)

    def detach(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    # ------------------------------------------------------------------ okuma (iş parçacığı)
    def workspace(self) -> WorkspaceView:
        app = self.application
        info = app.workspaces.info(app.layout)
        return WorkspaceView(info.name, info.mode)

    def summary(self) -> Summary:
        """Özet sayılar ortak rapor modelinden (temizlenmiş, maskelenmiş)."""
        return self.application.reports.build_model().summary
