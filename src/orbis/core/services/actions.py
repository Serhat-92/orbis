"""Arayüz eylemleri (Faz 5, TUI): düz argümanlarla mevcut servisleri çağıran ince bir katman.

Hiçbir karar burada verilmez: kapsam, onay türü (güçlü onay, sudo), audit ve durum makineleri
CLI'nın kullandığı servislerdedir (``ScanService``, ``WorkflowExecutor``, ``ScopeService`` …).
TUI yalnızca gösterir ve kullanıcının kararını buraya iletir (plan riski: onay akışlarının CLI
ile ayrışması). TUI'nin adaptör/depolama katmanına erişmemesi için istek nesneleri burada kurulur.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from orbis.adapters.base import ScanRequest
from orbis.core import terms
from orbis.core.exceptions import InputError
from orbis.core.models.enums import TestType
from orbis.core.services.scan import PreparedScan, ScanOutcome
from orbis.core.services.views import SuggestionRow
from orbis.core.services.workflow_executor import ExecutorUI
from orbis.core.services.workflow_runs import RunView, TaskView
from orbis.execution.signals import cancel_on_sigterm
from orbis.i18n import _
from orbis.scope.rules import RuleAction, ScopeRule
from orbis.workflow.loader import load_workflow
from orbis.workflow.templates import resolve_source

if TYPE_CHECKING:
    from orbis.core.application import Application

PROFILES = ("fast", "standard", "deep")


@dataclass(frozen=True)
class InputSpec:
    name: str
    required: bool
    default: str | None
    description: str


@dataclass(frozen=True)
class ToolChoice:
    id: str
    test_type: str
    requires_wordlist: bool
    contacts_target: bool


class ActionService:
    def __init__(self, app: Callable[[], Application]) -> None:
        self._app = app

    @property
    def app(self) -> Application:
        return self._app()

    # ------------------------------------------------------------------ tarama
    def tools(self) -> list[ToolChoice]:
        out = []
        for aid, adapter in sorted(self.app.adapters.items()):
            m = getattr(adapter, "manifest", None)
            if m is None:
                continue
            out.append(
                ToolChoice(aid, m.scope_test_type.value, m.requires_wordlist, m.contacts_target)
            )
        return out

    async def prepare_scan(
        self,
        tool: str,
        targets: list[str],
        profile: str = "standard",
        *,
        ports: str | None = None,
        wordlist: str | None = None,
    ) -> PreparedScan:
        """``orbis scan`` ile aynı önizleme. ``sudo`` TUI'den istenemez: ayrıcalık yükseltme
        açık terminal etkileşimi ister (T11); gerekirse önizleme reddedilir ve CLI önerilir."""
        targets = [t.strip() for t in targets if t.strip()]
        if not targets:
            raise InputError(_("En az bir hedef gerekli."), code="E1001")
        if profile not in PROFILES:
            raise InputError(_("Bilinmeyen profil: {profile!r}").format(profile=profile))
        options: dict[str, object] = {}
        if ports:
            options["ports"] = ports.strip()
        if wordlist:
            options["wordlist"] = wordlist.strip()
        request = ScanRequest(targets=tuple(targets), profile=profile, options=options)
        return await self.app.scans.prepare(tool, request, elevate=False)

    async def prepare_suggestion(self, s: SuggestionRow) -> PreparedScan:
        return await self.prepare_scan(s.adapter, [s.target], s.profile)

    async def execute_scan(self, prepared: PreparedScan, via: str) -> ScanOutcome:
        """``via``: ``interactive`` veya ``interactive-strong``. Toplu onay TUI'de yok."""
        if via not in ("interactive", "interactive-strong"):
            raise InputError(f"approval via {via!r}")
        with cancel_on_sigterm():
            return await self.app.scans.execute(prepared, approved_via=via)

    def decline_scan(self, prepared: PreparedScan) -> None:
        self.app.scans.decline(prepared)

    # ------------------------------------------------------------------ kapsam
    def build_rule(self, value: str, action: str, tests: str = "") -> ScopeRule:
        test_types = (
            tuple(TestType(t.strip()) for t in tests.split(",") if t.strip()) if tests else None
        )
        try:
            return self.app.scope.build_rule(value.strip(), RuleAction(action), test_types)
        except ValueError as exc:
            raise InputError(str(exc), code="E3003") from exc

    def needs_confirmation(self, rule: ScopeRule) -> bool:
        return self.app.scope.needs_confirmation(rule)

    def add_rule(self, rule: ScopeRule) -> ScopeRule:
        return self.app.scope.add_rule(rule)

    def accept_candidate(self, value: str, note: str = "") -> ScopeRule:
        return self.app.candidates.accept(value, note=note)

    def reject_candidate(self, value: str, note: str = "") -> ScopeRule:
        return self.app.candidates.reject(value, note=note)

    # ------------------------------------------------------------------ envanter / bulgu
    def observed_values(self, service: str) -> dict[str, list[str]]:
        return self.app.curation.observed_values(service)

    def resolve_conflict(self, service: str, attribute: str, value: str, note: str) -> str:
        r = self.app.curation.resolve(service, attribute, value, note=note)
        return r.value or ""

    def set_finding_status(self, finding_id: str, status: str, note: str = "") -> None:
        self.app.findings.set_status(finding_id, status, note=note)

    def generate_report(self, fmt: str) -> Path:
        return self.app.reports.generate(fmt).path

    # ------------------------------------------------------------------ workspace
    def create_workspace(self, name: str, mode: str, declared: bool) -> str:
        """Yetkili kullanım beyanı (spec 13.4) TUI'de her oluşturmada açıkça istenir."""
        if not declared:
            raise InputError(
                _("Yetkili kullanım beyanı onaylanmadan workspace oluşturulamaz."),
                code="E1000",
            )
        terms.record_acceptance("tui")
        layout = self.app.workspaces.init(name.strip(), mode=mode)
        return layout.name

    # ------------------------------------------------------------------ workflow
    def template_inputs(self, template: str) -> list[InputSpec]:
        wf = load_workflow(resolve_source(template))
        return [
            InputSpec(
                n,
                i.required,
                None if i.default is None else str(i.default),
                i.description,
            )
            for n, i in wf.inputs.items()
        ]

    async def start_workflow(
        self, template: str, inputs: Mapping[str, str], ui: ExecutorUI
    ) -> RunView:
        """``orbis workflow run`` ile aynı: girdi kapsam kontrolü, sonra yürütme (etkileşimli)."""
        source = resolve_source(template)
        report = await self.app.workflows.inspect(source, dict(inputs), check_tools=False)
        if not report.validation.ok:
            first = report.validation.errors[0]
            raise InputError(f"{first.code} {first.where}: {first.message}", code="E7010")
        denied = [c for c in report.inputs if not c.allowed]
        if denied:
            from orbis.core.exceptions import ScopeViolationError  # noqa: PLC0415

            c = denied[0]
            reasons = ", ".join(d.reason for d in c.decisions if not d.allowed)
            raise ScopeViolationError(
                _("✖ Kapsam: {name}={value} reddedildi ({reasons})").format(
                    name=c.name, value=c.value, reasons=reasons
                )
            )
        executor = self.app.workflow_executor(ui=ui)
        return await executor.start(report.workflow, source, dict(inputs))

    async def resume_workflow(self, run_id: str, ui: ExecutorUI) -> RunView:
        return await self.app.workflow_executor(ui=ui).execute(run_id)

    def waiting_tasks(self, run_id: str) -> list[TaskView]:
        return [
            t
            for t in self.app.workflow_runs.get(run_id).tasks
            if t.status.value in ("AWAITING_APPROVAL", "INTERRUPTED")
        ]

    def decline_task(self, run_id: str, label: str) -> None:
        self.app.workflow_executor().decline(run_id, label)

    def decline_waiting(self, run_id: str) -> int:
        """Onay bekleyen tüm görevleri reddeder (yarım kalanlar sürdürmede yeniden sorulur)."""
        n = 0
        for t in self.waiting_tasks(run_id):
            if t.status.value == "AWAITING_APPROVAL":
                self.decline_task(run_id, t.label)
                n += 1
        return n

    def cancel_workflow(self, run_id: str) -> str:
        """Bu süreçte yürümeyen bir çalışma için (yürüten süreç varsa ona SIGTERM)."""
        return self.app.workflow_executor().cancel(run_id)
