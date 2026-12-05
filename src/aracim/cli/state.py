from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from aracim.core.application import Application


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


def emit_json(data: Any) -> None:
    """--json çıktısı: makine tarafından okunur, stdout'a tek belge."""
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
