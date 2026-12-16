from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import Enum
from typing import Any

from orbis.core.application import Application


@dataclass
class CliState:
    workspace: str | None = None
    json: bool = False
    _app: Application | None = field(default=None, repr=False)

    @property
    def app(self) -> Application:
        if self._app is None:
            self._app = Application(workspace=self.workspace)
        return self._app

    def mode(self) -> str:
        try:
            return self.app.workspaces.info(self.app.layout).mode
        except Exception:
            return "beginner"


STATE = CliState()


def json_value(value: object) -> object:
    """JSON'a doğrudan gitmeyen değerler. Zaman damgaları ISO 8601, açık UTC (``…Z``): SQLite
    saat dilimini saklamaz, okunan değerler UTC'dir ama saat dilimsiz gelir."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return str(value)


def emit_json(data: Any) -> None:
    """--json çıktısı: makine tarafından okunur, stdout'a tek belge."""
    print(json.dumps(data, ensure_ascii=False, indent=2, default=json_value))
