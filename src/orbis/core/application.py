"""Kompozisyon kökü: servislerin birbirine bağlandığı tek yer (spec 6.4)."""

from __future__ import annotations

from functools import cached_property
from pathlib import Path

from orbis.adapters.base import Adapter
from orbis.core.config import Config
from orbis.core.events import EventBus
from orbis.core.services.actions import ActionService
from orbis.core.services.candidates import CandidateService
from orbis.core.services.correlation_suggestions import CorrelationSuggestionService
from orbis.core.services.curation import CurationService
from orbis.core.services.diff import DiffService
from orbis.core.services.findings import FindingService
from orbis.core.services.inventory import InventoryService
from orbis.core.services.replay import ReplayService
from orbis.core.services.report import ReportService
from orbis.core.services.scan import ScanService
from orbis.core.services.scope import ScopeService
from orbis.core.services.suggestions import SuggestionService
from orbis.core.services.views import ViewService
from orbis.core.services.workflow_executor import (
    DEFAULT_MAX_PARALLEL,
    ExecutorUI,
    WorkflowExecutor,
)
from orbis.core.services.workflow_runs import WorkflowRunStore
from orbis.core.services.workflows import WorkflowService
from orbis.core.services.workspace import WorkspaceService
from orbis.execution.runner import ExecutionEngine
from orbis.knowledge.service import KnowledgeService
from orbis.plugins.health import HealthReport, check_tool
from orbis.plugins.manager import PluginRegistry
from orbis.scope.resolver import Resolver, make_resolver
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.workspace.layout import WorkspaceLayout


class Application:
    def __init__(
        self,
        *,
        base: Path | None = None,
        config_dir: Path | None = None,
        workspace: str | None = None,
        resolver: Resolver | str | None = "config",
        engine: ExecutionEngine | None = None,
        config: Config | None = None,
    ) -> None:
        self.bus = EventBus()
        self.config = config or Config()
        self.workspaces = WorkspaceService(base, config_dir)
        self.knowledge = KnowledgeService()
        self._workspace_override = workspace
        # "config": dns.resolver yapılandırması varsa o sunucuya sor, yoksa sistem çözücüsü
        self._resolver: Resolver | None = (
            make_resolver(self.config.get("dns.resolver")) if resolver == "config" else resolver  # type: ignore[assignment]
        )
        self._engine = engine or ExecutionEngine()

    @cached_property
    def plugins(self) -> PluginRegistry:
        return PluginRegistry(self.knowledge, self.config)

    @cached_property
    def adapters(self) -> dict[str, Adapter]:
        return self.plugins.adapters

    async def health(self) -> dict[str, HealthReport]:
        out: dict[str, HealthReport] = {}
        for pid, adapter in self.adapters.items():
            manifest = getattr(adapter, "manifest", None)
            if manifest is None:
                continue
            out[pid] = await check_tool(
                manifest,
                self._engine,
                executable=getattr(adapter, "executable", None),
                config=self.config,
            )
        return out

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
        return ScopeService(
            self.layout,
            self.audit,
            self.bus,
            resolver=self._resolver,
            on_change=lambda: self.scans.recompute_scope(),  # noqa: PLW0108 — tembel: scans, scope ister
        )

    @cached_property
    def scans(self) -> ScanService:
        return ScanService(
            self.layout,
            self.db,
            self.scope,
            self.audit,
            self.adapters,
            self._engine,
            self.bus,
            config=self.config,
        )

    @cached_property
    def replays(self) -> ReplayService:
        return ReplayService(self.layout, self.db, self.audit, self.scans)

    @cached_property
    def inventory(self) -> InventoryService:
        return InventoryService(self.db)

    @cached_property
    def suggestions(self) -> SuggestionService:
        return SuggestionService(self.db, self.scope)

    @cached_property
    def candidates(self) -> CandidateService:
        return CandidateService(self.db, self.scope, self.audit, self.scans.recompute_scope)

    @cached_property
    def curation(self) -> CurationService:
        return CurationService(self.db, self.audit, self.scans.refresh_correlation)

    @cached_property
    def correlation_suggestions(self) -> CorrelationSuggestionService:
        """Korelasyon Seviye 3 önerileri (yalnızca öneri; kabul = assets merge)."""
        return CorrelationSuggestionService(self.db, self.audit, self.curation)

    @cached_property
    def findings(self) -> FindingService:
        return FindingService(self.db, self.audit)

    @cached_property
    def workflows(self) -> WorkflowService:
        # Kapsam yalnızca --input verildiğinde (aktif workspace gerektirir) ve kayıt düşmeden
        # sorgulanır: show/validate hiçbir şey çalıştırmaz.
        return WorkflowService(
            adapters=lambda: self.adapters,
            health=self.health,
            scope_check=lambda value, test_type, contacts, ports: self.scope.check(
                value, test_type, ports=ports, record=False, contacts_target=contacts
            ),
        )

    @cached_property
    def workflow_runs(self) -> WorkflowRunStore:
        return WorkflowRunStore(self.db, self.layout, self.audit, self.bus)

    def workflow_executor(self, ui: ExecutorUI | None = None) -> WorkflowExecutor:
        """Global eşzamanlı süreç sınırı: ``workflow.max_parallel`` (varsayılan 3, spec 11.5);
        workflow'un ``settings.max_parallel`` değeri yalnızca daraltabilir."""
        raw = self.config.get("workflow.max_parallel")
        limit = int(raw) if raw and raw.isdigit() and int(raw) > 0 else DEFAULT_MAX_PARALLEL
        return WorkflowExecutor(
            db=self.db,
            scans=self.scans,
            store=self.workflow_runs,
            scope=self.scope,
            reports=self.reports,
            audit=self.audit,
            max_parallel=limit,
            ui=ui,
        )

    @cached_property
    def diffs(self) -> DiffService:
        return DiffService(self.db)

    @cached_property
    def reports(self) -> ReportService:
        return ReportService(self.layout, self.db, self.scope, self.audit)

    @cached_property
    def actions(self) -> ActionService:
        """Arayüz eylemleri (TUI): mevcut servislerin ince bir yüzü; karar mantığı serviste."""
        return ActionService(lambda: self)

    @cached_property
    def views(self) -> ViewService:
        """Arayüz okuma modelleri (TUI). Servislere tembel erişir: workspace değişmeden önce
        hiçbir şey açılmaz."""
        return ViewService(
            layout=lambda: self.layout,
            db=lambda: self.db,
            workspaces=self.workspaces,
            reports=lambda: self.reports,
            inventory=lambda: self.inventory,
            diffs=lambda: self.diffs,
            findings=lambda: self.findings,
            runs=lambda: self.workflow_runs,
            scope=lambda: self.scope,
            candidates=lambda: self.candidates,
            suggestions=lambda: self.suggestions,
            health=self.health,
            config_items=self.config.items,
        )

    def close(self) -> None:
        if "db" in self.__dict__:
            self.db.dispose()
