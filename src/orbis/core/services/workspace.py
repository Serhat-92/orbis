from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

from orbis.core.exceptions import (
    NoActiveWorkspaceError,
    WorkspaceExistsError,
    WorkspaceNotFoundError,
)
from orbis.core.models.ids import utcnow
from orbis.i18n import _
from orbis.scope.rules import ScopeFile
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.tables import SCHEMA_VERSION
from orbis.workspace.layout import WorkspaceLayout, config_root, data_root, validate_workspace_name


@dataclass(frozen=True)
class WorkspaceInfo:
    name: str
    root: Path
    created_at: datetime | None
    schema_version: int
    mode: str


class WorkspaceService:
    def __init__(self, base: Path | None = None, config_dir: Path | None = None) -> None:
        self.base = base or data_root()
        self.config_dir = config_dir or config_root()

    @property
    def _active_file(self) -> Path:
        return self.config_dir / "active_workspace"

    def layout(self, name: str) -> WorkspaceLayout:
        return WorkspaceLayout.for_name(name, self.base)

    def init(self, name: str, mode: str = "beginner") -> WorkspaceLayout:
        validate_workspace_name(name)
        layout = self.layout(name)
        if layout.workspace_file.exists():
            raise WorkspaceExistsError(_("Workspace zaten var: {name}").format(name=name))
        layout.create()
        meta = {
            "name": name,
            "created_at": utcnow().isoformat(),
            "schema_version": SCHEMA_VERSION,
            "mode": mode,
        }
        layout.workspace_file.write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
        ScopeFile(workspace=name).dump(layout.scope_file)
        db = Database(layout.database)
        db.initialize()
        db.dispose()
        AuditLog(layout.audit_log).write("workspace.created", workspace=name)
        self.use(name)
        return layout

    def list(self) -> list[str]:
        root = self.base / "workspaces"
        if not root.is_dir():
            return []
        return sorted(p.name for p in root.iterdir() if (p / "workspace.yaml").is_file())

    def use(self, name: str) -> WorkspaceLayout:
        layout = self.layout(name)
        if not layout.workspace_file.is_file():
            raise WorkspaceNotFoundError(_("Workspace bulunamadı: {name}").format(name=name))
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self._active_file.write_text(name, encoding="utf-8")
        return layout

    def active(self, override: str | None = None) -> WorkspaceLayout:
        name = override
        if name is None and self._active_file.is_file():
            name = self._active_file.read_text(encoding="utf-8").strip() or None
        if not name:
            raise NoActiveWorkspaceError(
                _("Aktif workspace yok."), fix=_("orbis init <ad> veya orbis workspace use <ad>")
            )
        layout = self.layout(name)
        if not layout.workspace_file.is_file():
            raise WorkspaceNotFoundError(_("Workspace bulunamadı: {name}").format(name=name))
        return layout

    def info(self, layout: WorkspaceLayout) -> WorkspaceInfo:
        meta = yaml.safe_load(layout.workspace_file.read_text(encoding="utf-8")) or {}
        created = meta.get("created_at")
        return WorkspaceInfo(
            name=layout.name,
            root=layout.root,
            created_at=datetime.fromisoformat(created) if isinstance(created, str) else None,
            schema_version=int(meta.get("schema_version", 0)),
            mode=str(meta.get("mode", "beginner")),
        )
