"""Workflow: şablon + girdilerle başlatma, görev onayı (tek / tümü / güçlü), başarısızlık
sorusu, devam ettirme ve iptal. Onay mantığı ``WorkflowExecutor``'dadır; ``TuiExecutorUI``
yalnızca soruyu ekranda gösterir ve cevabı yürütücüye döndürür."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Label, RichLog, Select, Static

from orbis.core.events import WORKFLOW_RUN_STATE_CHANGED, WORKFLOW_TASK_STATE_CHANGED, Event
from orbis.core.exceptions import OrbisError
from orbis.core.services.actions import InputSpec
from orbis.core.services.views import TemplateRow
from orbis.core.services.workflow_executor import ApprovalAnswer, FailureAnswer, TaskPreview
from orbis.core.services.workflow_runs import RunView, TaskView
from orbis.i18n import _
from orbis.reporting.markdown import shorten_command
from orbis.security.redaction import redact_argv
from orbis.tui.actions.forms import FormScreen, box_css
from orbis.tui.actions.scan import STRONG_CONFIRM
from orbis.tui.text import plain

if TYPE_CHECKING:
    from orbis.core.services.workflow_executor import ExecutorUI


@dataclass(frozen=True)
class StartForm:
    template: str
    inputs: dict[str, str]


class StartWorkflowScreen(FormScreen[StartForm]):
    """Şablon seçimi ve girdiler. Girdiler, şablon değiştikçe yeniden çizilir."""

    DEFAULT_CSS = box_css("StartWorkflowScreen")
    TITLE = _("Workflow başlat (önce risk özeti ve kapsam kontrolü)")

    def __init__(
        self, templates: list[TemplateRow], inputs_of: Callable[[str], list[InputSpec]]
    ) -> None:
        super().__init__()
        self.templates = templates
        self.inputs_of = inputs_of
        self.specs: list[InputSpec] = []

    def fields(self) -> ComposeResult:
        yield Label(_("Şablon"), classes="label")
        yield Select(
            [(f"{t.name} · {t.title}", t.name) for t in self.templates],
            value=self.templates[0].name if self.templates else Select.BLANK,
            allow_blank=False,
            id="template",
        )
        yield Vertical(id="inputs")

    shown: str | None = None

    async def on_mount(self) -> None:
        await self._render_inputs()

    async def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "template":
            await self._render_inputs()

    async def _render_inputs(self) -> None:
        name = self.value("#template")
        if name == self.shown:
            return  # ilk Select.Changed ile on_mount aynı şablonu iki kez çizmesin
        self.shown = name
        box = self.query_one("#inputs", Vertical)
        await box.remove_children()
        self.specs = self.inputs_of(name) if name else []
        widgets: list[Label | Input] = []
        for spec in self.specs:
            mark = " *" if spec.required else ""
            widgets.append(Label(plain(f"{spec.name}{mark}  {spec.description}"), classes="label"))
            widgets.append(Input(value=spec.default or "", id=f"in-{spec.name}"))
        await box.mount_all(widgets)

    def action_submit(self) -> None:
        inputs: dict[str, str] = {}
        for spec in self.specs:
            value = self.value(f"#in-{spec.name}")
            if spec.required and not value:
                self.notify(
                    _("zorunlu girdi verilmedi: {v0}").format(v0=spec.name), severity="error"
                )
                return
            if value:
                inputs[spec.name] = value
        self.dismiss(StartForm(self.value("#template"), inputs))


class ApprovalScreen(ModalScreen[ApprovalAnswer]):
    """Görev onayı: y evet, t bu adımın tümü, n hayır, s sonra. MÜDAHALECİ: yazılı güçlü onay;
    "tümü" yok (spec 11.8)."""

    DEFAULT_CSS = box_css("ApprovalScreen")
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "answer('yes')", _("Evet")),
        Binding("t", "answer('all')", _("Bu adımın tümü")),
        Binding("n", "answer('no')", _("Hayır (reddet)")),
        Binding("s,escape", "answer('later')", _("Sonra (çalışma duraklar)")),
    ]

    def __init__(self, preview: TaskPreview, workspace_root: str | None = None) -> None:
        super().__init__()
        self.preview = preview
        self.workspace_root = workspace_root

    def compose(self) -> ComposeResult:
        p = self.preview
        with Vertical():
            yield Static(
                plain(
                    _("Onay: {label} · {tool} · {risk}").format(
                        label=p.label, tool=p.tool, risk=p.risk.label
                    )
                ),
                classes="title",
            )
            body = Text()
            body.append(_("Komut önizlemesi") + "\n", style="bold")
            body.append_text(
                plain("  " + shorten_command(redact_argv(list(p.argv)), self.workspace_root))
            )
            body.append("\n" + _("Kapsam") + "\n", style="bold")
            for target, allowed, reason in p.decisions:
                body.append("  ✔ " if allowed else "  ✖ ", style="green" if allowed else "red")
                body.append_text(plain(f"{target} — {reason}"))
                body.append("\n")
            for w in p.warnings:
                body.append("⚠ ", style="yellow")
                body.append_text(plain(w))
                body.append("\n")
            with VerticalScroll():
                yield Static(body)
            if p.intrusive:
                yield Input(id="strong", placeholder=STRONG_CONFIRM)
                hint = _("MÜDAHALECİ: '{STRONG_CONFIRM}' yazıp Enter · n reddet · s sonra")
                yield Static(Text(hint.format(STRONG_CONFIRM=STRONG_CONFIRM)), classes="hint")
            else:
                yield Static(
                    Text(_("y evet · t bu adımın tümü · n hayır · s/Esc sonra")), classes="hint"
                )

    def action_answer(self, answer: str) -> None:
        if self.preview.intrusive and answer in ("yes", "all"):
            return  # yalnızca yazılı güçlü onay
        self.dismiss(answer)  # type: ignore[arg-type]

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if event.value.strip().lower() == STRONG_CONFIRM:
            self.dismiss("strong")
        else:
            self.notify(_("Onay metni eşleşmedi."), severity="warning")


class FailureScreen(ModalScreen[FailureAnswer]):
    DEFAULT_CSS = box_css("FailureScreen")
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "answer('retry')", _("Yeniden dene")),
        Binding("a", "answer('skip')", _("Atla")),
        Binding("d", "answer('stop')", _("Workflow'u durdur")),
        Binding("enter,escape", "answer('policy')", _("on_failure politikası")),
    ]

    def __init__(self, label: str, state: str, reason: str) -> None:
        super().__init__()
        self.label, self.state, self.reason = label, state, reason

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(plain(f"✖ {self.label}: {self.state}", "bold red"), classes="title")
            yield Static(plain(self.reason))
            yield Static(
                Text(
                    _("  y=yeniden dene, a=atla, d=workflow'u durdur, Enter=on_failure politikası")
                ),
                classes="hint",
            )

    def action_answer(self, answer: str) -> None:
        self.dismiss(answer)  # type: ignore[arg-type]


class TuiExecutorUI:
    """``ExecutorUI``: yürütücü onay sorusunu ``asyncio.to_thread`` ile sorar; soru TUI
    döngüsünde bir ekran olarak gösterilir, cevap gelene kadar o iş parçacığı bekler."""

    interactive = True

    def __init__(self, app: App[Any], log: Callable[[Text], None], root: str | None) -> None:
        self.app = app
        self.log = log
        self.root = root

    def _on_app_thread(self) -> bool:
        return threading.get_ident() == getattr(self.app, "_thread_id", None)

    async def _ask(self, screen: ModalScreen[Any], default: Any) -> Any:
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Any] = loop.create_future()

        def done(result: Any) -> None:
            if not fut.done():
                fut.set_result(default if result is None else result)

        self.app.push_screen(screen, callback=done)
        return await fut

    def ask_approval(self, preview: TaskPreview) -> ApprovalAnswer:
        result: ApprovalAnswer = self.app.call_from_thread(
            self._ask, ApprovalScreen(preview, self.root), "later"
        )
        return result

    def ask_failure(self, label: str, state: str, reason: str) -> FailureAnswer:
        result: FailureAnswer = self.app.call_from_thread(
            self._ask, FailureScreen(label, state, reason), "policy"
        )
        return result

    def notify(self, message: str) -> None:
        line = plain(message)
        if self._on_app_thread():
            self.log(line)
        else:
            self.app.call_from_thread(self.log, line)


class WorkflowRunScreen(ModalScreen[RunView | None]):
    """Çalışan workflow: görev durumları canlı; onay soruları bu ekranın üstünde açılır.
    ``c``: iptal (görev iptal edilir, araçlar süreç gruplarıyla sonlandırılır)."""

    DEFAULT_CSS = (
        box_css("WorkflowRunScreen")
        + "WorkflowRunScreen RichLog { height: 20; border: round $panel; }"
        + "WorkflowRunScreen > Vertical { width: 110; }"
    )
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("c", "cancel_run", _("İptal")),
        Binding("escape,enter", "close", _("Kapat (bittiğinde)")),
    ]

    def __init__(
        self, title: str, run: Callable[[ExecutorUI], Awaitable[RunView]], root: str | None
    ) -> None:
        super().__init__()
        self.title_text = title
        self._run = run
        self.root = root
        self.view: RunView | None = None
        self.finished = False

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(plain(self.title_text), classes="title")
            yield RichLog(id="log", markup=False, wrap=True, max_lines=2000)
            yield Static(Text(_("Çalışıyor… c: iptal")), id="state")

    def write(self, line: Text) -> None:
        self.query_one("#log", RichLog).write(line)

    def on_mount(self) -> None:
        ui = TuiExecutorUI(self.app, self.write, self.root)
        self.run_worker(self._execute(ui), exclusive=True, group="workflow")

    async def _execute(self, ui: ExecutorUI) -> None:
        state = self.query_one("#state", Static)
        try:
            self.view = await self._run(ui)
        except asyncio.CancelledError:
            self.finished = True
            state.update(
                Text(_("İptal edildi: çalışan araçlar süreç gruplarıyla sonlandırıldı."), "yellow")
            )
            raise
        except OrbisError as exc:
            self.finished = True
            state.update(plain(f"✖ {exc.code} {exc.what}", "red"))
            return
        self.finished = True
        v = self.view
        text = plain(
            _("Çalışma {short_id} ({workflow_id} v{workflow_version}): {status}").format(
                short_id=v.short_id,
                workflow_id=v.workflow_id,
                workflow_version=v.workflow_version,
                status=v.status.value,
            ),
            "bold",
        )
        if v.status.value == "PAUSED":
            text.append(
                "\n" + _("Onay bekleyen görevler var: Workflows ekranında Enter."), "yellow"
            )
        text.append("\n" + _("Enter veya Esc: kapat"), style="dim")
        state.update(text)

    def orbis_event(self, event: Event) -> None:
        d = event.data
        if event.type == WORKFLOW_TASK_STATE_CHANGED:
            label = d.get("step", "") + (f"[{d['item']}]" if d.get("item") else "")
            line = plain(f"{d.get('run')} · {label}: {d.get('old')} → {d.get('new')}")
            if d.get("reason"):
                line.append_text(plain(f"  ({d['reason']})", "dim"))
            self.write(line)
        elif event.type == WORKFLOW_RUN_STATE_CHANGED:
            self.write(plain(f"{d.get('run')}: {d.get('old')} → {d.get('new')}", "bold"))

    def action_cancel_run(self) -> None:
        if not self.finished:
            self.workers.cancel_group(self, "workflow")

    def action_close(self) -> None:
        if not self.finished:
            self.notify(_("Workflow sürüyor; önce iptal edin (c)."), severity="warning")
            return
        self.dismiss(self.view)


class RunActionsScreen(ModalScreen[str | None]):
    """Duraklamış/yarım kalmış bir çalışma: r sürdür (bekleyen her görev için onay sorulur),
    d bekleyenlerin hepsini reddet, x iptal, Esc kapat."""

    DEFAULT_CSS = box_css("RunActionsScreen")
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("r", "choose('resume')", _("Sürdür")),
        Binding("d", "choose('decline')", _("Bekleyenleri reddet")),
        Binding("x", "choose('cancel')", _("Çalışmayı iptal et")),
        Binding("escape", "choose(None)", _("Kapat")),
    ]

    def __init__(self, run: RunView, waiting: list[TaskView]) -> None:
        super().__init__()
        self.run = run
        self.waiting = waiting

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(
                plain(f"{self.run.short_id} · {self.run.workflow_id} · {self.run.status.value}"),
                classes="title",
            )
            body = Text(_("Onay bekleyen görevler") + "\n", style="bold")
            for t in self.waiting:
                body.append_text(plain(f"  {t.label}  {t.status.value}  {t.reason}"))
                body.append("\n")
            if not self.waiting:
                body.append("  —\n", style="dim")
            yield Static(body)
            yield Static(
                Text(
                    _(
                        "r sürdür (her görev için onay sorulur) · d bekleyenleri reddet · "
                        "x iptal · Esc"
                    )
                ),
                classes="hint",
            )

    def action_choose(self, choice: str | None) -> None:
        if choice == "decline" and not self.waiting:
            return
        self.dismiss(choice)
