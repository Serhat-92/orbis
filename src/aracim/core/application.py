"""Kompozisyon kökü: servislerin birbirine bağlandığı tek yer (spec 6.4)."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from aracim.adapters.base import Adapter
from aracim.adapters.nmap.adapter import NmapAdapter
from aracim.core.events import EventBus
from aracim.core.services.inventory import InventoryService
from aracim.core.services.scan import ScanService
from aracim.core.services.scope import ScopeService
from aracim.core.services.workspace import WorkspaceService
from aracim.execution.runner import ExecutionEngine
from aracim.knowledge.service import KnowledgeService
from aracim.scope.evaluator import Resolver, system_resolver
from aracim.security.audit import AuditLog
from aracim.storage.database import Database
from aracim.workspace.layout import WorkspaceLayout


class Application:
    def __init__(
        self,
        *,
        base: Path | None = None,
        config_dir: Path | None = None,
        workspace: str | None = None,
        resolver: Resolver | None = system_resolver,
        engine: ExecutionEngine | None = None,
    ) -> None:
        self.bus = EventBus()
        self.workspaces = WorkspaceService(base, config_dir)
        self.knowledge = KnowledgeService()
        self._workspace_override = workspace
        self._resolver = resolver
        self._engine = engine or ExecutionEngine()

    @cached_property
    def adapters(self) -> dict[str, Adapter]:
        return {"nmap": NmapAdapter(knowledge=self.knowledge)}

    @cached_property
    def layout(self) -> WorkspaceLayout:
        return self.workspaces.active(self._workspace_override)

    @cached_property
    def audit(self) -> AuditLog:
        return AuditLog(self.layout.audit_log)

    @cached_property
    def db(self) -> Database:
        db = Database(self.layout.database)
        db.initialize()
        return db

    @cached_property
    def scope(self) -> ScopeService:
        return ScopeService(self.layout, self.audit, self.bus, resolver=self._resolver)

    @cached_property
    def scans(self) -> ScanService:
        return ScanService(
            self.layout, self.db, self.scope, self.audit, self.adapters, self._engine, self.bus
        )

    @cached_property
    def inventory(self) -> InventoryService:
        return InventoryService(self.db)

    def close(self) -> None:
        if "db" in self.__dict__:
            self.db.dispose()
