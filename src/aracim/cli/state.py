from __future__ import annotations

from dataclasses import dataclass, field

from aracim.core.application import Application


@dataclass
class CliState:
    workspace: str | None = None
    _app: Application | None = field(default=None, repr=False)

    @property
    def app(self) -> Application:
        if self._app is None:
            self._app = Application(workspace=self.workspace)
        return self._app


STATE = CliState()
