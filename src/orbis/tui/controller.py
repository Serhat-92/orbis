"""Eylem akışları (Faz 5, faz-5/tui-actions): form → servis → geri bildirim.

Karar mantığı yoktur: her çağrı ``app.actions`` (Application Core) üzerinden, CLI ile aynı
servislere gider. Hatalar (kapsam reddi, geçersiz girdi …) bildirim olarak gösterilir.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from orbis.core.exceptions import OrbisError
from orbis.core.services.actions import ActionService
from orbis.core.services.scan import PreparedScan
from orbis.core.services.views import SuggestionRow
from orbis.core.services.workflow_runs import RunView
from orbis.i18n import _
from orbis.reporting.model import Finding
from orbis.tui.actions.misc import (
    CandidateScreen,
    ConfirmScreen,
    FindingStatusScreen,
    NewReportScreen,
    NewRuleScreen,
    NewWorkspaceScreen,
    ResolveForm,
    ResolveScreen,
    RuleForm,
    StatusForm,
    WorkspaceForm,
)
from orbis.tui.actions.scan import NewScanScreen, PreviewScreen, ScanForm, ScanRunScreen
from orbis.tui.actions.workflow import (
    RunActionsScreen,
    StartForm,
    StartWorkflowScreen,
    WorkflowRunScreen,
)
from orbis.tui.text import plain

if TYPE_CHECKING:
    from textual.app import App

    from orbis.tui.bridge import ServiceBridge

    _Base = App[None]
else:
    _Base = object


class Controller(_Base):
    bridge: ServiceBridge

    # ------------------------------------------------------------------ ortak
    @property
    def actions(self) -> ActionService:
        return self.bridge.application.actions

    @property
    def workspace_root(self) -> str:
        return str(self.bridge.application.layout.root.resolve())

    def refresh_screens(self) -> None:
        refresh = getattr(self, "action_refresh", None)
        if callable(refresh):
            refresh()

    def do(self, fn: Callable[[], Any], ok: Callable[[Any], str]) -> bool:
        """Senkron bir eylem: başarıda bildirim ve ekran yenileme; hata bildirim olur."""
        try:
            result = fn()
        except OrbisError as exc:
            self.notify(plain(f"✖ {exc.code} {exc.what}").plain, severity="error", timeout=8)
            return False
        except ValueError as exc:  # Pydantic doğrulaması (ör. geçersiz kural değeri)
            self.notify(plain(f"✖ {exc}").plain, severity="error", timeout=8)
            return False
        self.notify(plain(ok(result)).plain)
        self.refresh_screens()
        return True

    # ------------------------------------------------------------------ tarama
    def new_scan(self) -> None:
        self.push_screen(NewScanScreen(self.actions.tools()), callback=self._scan_form)

    def _scan_form(self, form: ScanForm | None) -> None:
        if form is None:
            return
        self.launch_scan(
            lambda: self.actions.prepare_scan(
                form.tool, form.targets, form.profile, ports=form.ports, wordlist=form.wordlist
            )
        )

    def launch_suggestion(self, row: SuggestionRow) -> None:
        self.launch_scan(lambda: self.actions.prepare_suggestion(row))

    def launch_scan(self, prepare: Callable[[], Awaitable[PreparedScan]]) -> None:
        self.run_worker(self._prepare(prepare), group="prepare", exclusive=True)

    async def _prepare(self, prepare: Callable[[], Awaitable[PreparedScan]]) -> None:
        try:
            prepared = await prepare()
        except OrbisError as exc:
            self.notify(plain(f"✖ {exc.code} {exc.what}").plain, severity="error", timeout=8)
            return
        self.push_screen(
            PreviewScreen(prepared, self.workspace_root),
            callback=lambda via: self._approved(prepared, via),
        )

    def _approved(self, prepared: PreparedScan, via: str | None) -> None:
        if via is None:
            if prepared.allowed and prepared.short_id:
                self.actions.decline_scan(prepared)
                self.notify(_("✖ Reddedildi; çalıştırılmadı (denetim kaydına yazıldı)."))
            self.refresh_screens()
            return
        self.push_screen(
            ScanRunScreen(prepared, lambda: self.actions.execute_scan(prepared, via)),
            callback=lambda _outcome: self.refresh_screens(),
        )

    # ------------------------------------------------------------------ workflow
    def new_workflow(self) -> None:
        templates = self.bridge.application.views.templates()
        self.push_screen(
            StartWorkflowScreen(templates, self.actions.template_inputs),
            callback=self._workflow_form,
        )

    def _workflow_form(self, form: StartForm | None) -> None:
        if form is None:
            return
        title = _("Workflow: {name}").format(name=form.template)
        self.push_screen(
            WorkflowRunScreen(
                title,
                lambda ui: self.actions.start_workflow(form.template, form.inputs, ui),
                self.workspace_root,
            ),
            callback=lambda _view: self.refresh_screens(),
        )

    def run_actions(self, run: RunView) -> None:
        waiting = self.actions.waiting_tasks(run.short_id)
        self.push_screen(
            RunActionsScreen(run, waiting),
            callback=lambda choice: self._run_choice(run, choice),
        )

    def _run_choice(self, run: RunView, choice: str | None) -> None:
        rid = run.short_id
        if choice == "resume":
            self.push_screen(
                WorkflowRunScreen(
                    _("Workflow: {name}").format(name=f"{rid} ({run.workflow_id})"),
                    lambda ui: self.actions.resume_workflow(rid, ui),
                    self.workspace_root,
                ),
                callback=lambda _view: self.refresh_screens(),
            )
        elif choice == "decline":

            def decline() -> int:
                tasks = self.actions.waiting_tasks(rid)
                for t in tasks:
                    if t.status.value == "AWAITING_APPROVAL":
                        self.actions.decline_task(rid, t.label)
                return len(tasks)

            self.do(decline, lambda n: _("{n} görev reddedildi.").format(n=n))
        elif choice == "cancel":
            self.do(lambda: self.actions.cancel_workflow(rid), lambda r: f"{rid}: {r}")

    # ------------------------------------------------------------------ kapsam
    def new_rule(self) -> None:
        self.push_screen(NewRuleScreen(), callback=self._rule_form)

    def _rule_form(self, form: RuleForm | None) -> None:
        if form is None:
            return
        try:
            rule = self.actions.build_rule(form.value, form.action, form.tests)
        except (OrbisError, ValueError) as exc:
            self.notify(plain(f"✖ {exc}").plain, severity="error", timeout=8)
            return

        def add() -> None:
            self.do(
                lambda: self.actions.add_rule(rule),
                lambda r: f"✔ {r.id}: {r.action.value} {r.kind.value} {r.value}",
            )

        if self.actions.needs_confirmation(rule):
            message = _(
                "⚠ {value} çok geniş bir aralık. Yanlışlıkla eklenmediğinden emin olun."
            ).format(value=rule.value)
            self.push_screen(ConfirmScreen(message), callback=lambda ok: add() if ok else None)
        else:
            add()

    def candidate(self, value: str, related: str) -> None:
        def choose(choice: str | None) -> None:
            if choice == "accept":
                self.do(
                    lambda: self.actions.accept_candidate(value),
                    lambda r: f"✔ {r.id}: include {r.value}",
                )
            elif choice == "reject":
                self.do(
                    lambda: self.actions.reject_candidate(value),
                    lambda r: f"✔ {r.id}: exclude {r.value}",
                )

        self.push_screen(CandidateScreen(value, related), callback=choose)

    # ------------------------------------------------------------------ envanter / bulgu / rapor
    def resolve_conflict(self, service: str) -> None:
        try:
            observed = self.actions.observed_values(service)
        except OrbisError as exc:
            self.notify(plain(f"✖ {exc.code} {exc.what}").plain, severity="error")
            return

        def done(form: ResolveForm | None) -> None:
            if form is None:
                return
            self.do(
                lambda: self.actions.resolve_conflict(
                    service, form.attribute, form.value, form.note
                ),
                lambda v: f"✔ {service} {form.attribute} = {v}",
            )

        self.push_screen(ResolveScreen(service, observed), callback=done)

    def finding_status(self, finding: Finding) -> None:
        def done(form: StatusForm | None) -> None:
            if form is None or form.status == finding.status:
                return
            self.do(
                lambda: self.actions.set_finding_status(finding.id, form.status, form.note),
                lambda _r: f"✔ {finding.id}: {finding.status} → {form.status}",
            )

        self.push_screen(
            FindingStatusScreen(finding.id, finding.title, finding.status), callback=done
        )

    def new_report(self) -> None:
        def done(fmt: str | None) -> None:
            if fmt is None:
                return
            root = self.bridge.application.layout.root
            self.do(
                lambda: self.actions.generate_report(fmt),
                lambda path: _("✔ Rapor: {path}").format(path=path.relative_to(root)),
            )

        self.push_screen(NewReportScreen(), callback=done)

    # ------------------------------------------------------------------ workspace
    def new_workspace(self) -> None:
        def done(form: WorkspaceForm | None) -> None:
            if form is None:
                return
            ok = self.do(
                lambda: self.actions.create_workspace(form.name, form.mode, form.declared),
                lambda name: _("✔ Workspace oluşturuldu: {name}").format(name=name),
            )
            if ok:
                opener = getattr(self, "open_workspace", None)
                if callable(opener):
                    opener(form.name)

        self.push_screen(NewWorkspaceScreen(), callback=done)
