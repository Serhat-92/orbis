"""Küçük eylemler: kapsam kuralı, aday kararı, çelişki çözümü, bulgu durumu, rapor, workspace."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Checkbox, Input, Label, Select, Static

from orbis.core import terms
from orbis.core.models.enums import TestType
from orbis.i18n import _, translate
from orbis.intelligence.findings import STATUSES
from orbis.tui.actions.forms import FormScreen, box_css
from orbis.tui.text import plain


@dataclass(frozen=True)
class RuleForm:
    value: str
    action: str
    tests: str


class NewRuleScreen(FormScreen[RuleForm]):
    DEFAULT_CSS = box_css("NewRuleScreen")
    TITLE = _("Kapsama kural ekle")

    def fields(self) -> ComposeResult:
        yield Label(_("IP, CIDR, alan adı, *.wildcard, URL veya port listesi"), classes="label")
        yield Input(id="value", placeholder="192.0.2.0/24")
        yield Label(_("Eylem"), classes="label")
        yield Select(
            [(_("include (kapsama al)"), "include"), (_("exclude (hariç tut)"), "exclude")],
            value="include",
            allow_blank=False,
            id="action",
        )
        yield Label(
            _("Test türleri (virgülle; boş: hepsi) — {types}").format(
                types=", ".join(t.value for t in TestType)
            ),
            classes="label",
        )
        yield Input(id="tests")

    def action_submit(self) -> None:
        value = self.value("#value")
        if not value:
            self.notify(_("Boş hedef."), severity="error")
            return
        self.dismiss(RuleForm(value, self.value("#action"), self.value("#tests")))


class ConfirmScreen(ModalScreen[bool]):
    DEFAULT_CSS = box_css("ConfirmScreen")
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "answer(True)", _("Evet")),
        Binding("n,escape", "answer(False)", _("Hayır")),
    ]

    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(plain(self.message, "bold yellow"), classes="title")
            yield Static(Text(_("y evet · n/Esc hayır")), classes="hint")

    def action_answer(self, answer: bool) -> None:
        self.dismiss(answer)


class CandidateScreen(ModalScreen[str | None]):
    """Aday kararı: a kapsama al (include), x hariç tut (exclude), Esc sonra karar ver."""

    DEFAULT_CSS = box_css("CandidateScreen")
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("a", "choose('accept')", _("Kapsama al")),
        Binding("x", "choose('reject')", _("Hariç tut")),
        Binding("escape", "choose(None)", _("Sonra")),
    ]

    def __init__(self, value: str, related: str) -> None:
        super().__init__()
        self.value, self.related = value, related

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(
                plain(_("Kapsam adayı: {value}").format(value=self.value)), classes="title"
            )
            yield Static(plain(_("İlişkili: {v}").format(v=self.related or "—")))
            yield Static(
                Text(
                    _(
                        "Kapsama almak yeni bir include kuralı ekler; yalnızca yetkiniz varsa "
                        "kabul edin."
                    ),
                    style="yellow",
                )
            )
            yield Static(Text(_("a kapsama al · x hariç tut · Esc sonra")), classes="hint")

    def action_choose(self, choice: str | None) -> None:
        self.dismiss(choice)


@dataclass(frozen=True)
class ResolveForm:
    attribute: str
    value: str
    note: str


class ResolveScreen(FormScreen[ResolveForm]):
    DEFAULT_CSS = box_css("ResolveScreen")
    TITLE = _("Çelişkiyi çöz (gözlemler silinmez)")

    def __init__(self, service: str, observed: dict[str, list[str]]) -> None:
        super().__init__()
        self.service = service
        self.observed = {k: v for k, v in observed.items() if len(v) > 1} or observed

    def fields(self) -> ComposeResult:
        yield Static(plain(self.service, "bold"))
        options = [
            (f"{attr} = {value}", f"{attr}\x00{value}")
            for attr, values in self.observed.items()
            for value in values
        ]
        yield Label(_("Gözlenmiş değerlerden biri"), classes="label")
        yield Select(
            [(plain(label).plain, key) for label, key in options],
            value=options[0][1] if options else Select.BLANK,
            allow_blank=False,
            id="choice",
        )
        yield Label(_("Neden bu değer (denetim günlüğüne yazılır)"), classes="label")
        yield Input(id="note")

    def action_submit(self) -> None:
        choice = self.value("#choice")
        if "\x00" not in choice:
            return
        attribute, value = choice.split("\x00", 1)
        self.dismiss(ResolveForm(attribute, value, self.value("#note")))


@dataclass(frozen=True)
class StatusForm:
    status: str
    note: str


class FindingStatusScreen(FormScreen[StatusForm]):
    DEFAULT_CSS = box_css("FindingStatusScreen")
    TITLE = _("Bulgu durumunu değiştir (kayıt altına alınır ve denetlenir)")

    def __init__(self, finding_id: str, title: str, current: str) -> None:
        super().__init__()
        self.finding_id, self.finding_title, self.current = finding_id, title, current

    def fields(self) -> ComposeResult:
        yield Static(plain(f"{self.finding_id} · {self.finding_title} · {self.current}", "bold"))
        yield Label(_("Yeni durum"), classes="label")
        yield Select([(s, s) for s in STATUSES], value=self.current, allow_blank=False, id="status")
        yield Label(_("Gerekçe (false_positive/accepted_risk için zorunlu)"), classes="label")
        yield Input(id="note")

    def action_submit(self) -> None:
        self.dismiss(StatusForm(self.value("#status"), self.value("#note")))


class NewReportScreen(FormScreen[str]):
    DEFAULT_CSS = box_css("NewReportScreen")
    TITLE = _("Rapor üret (workspace/reports)")

    def fields(self) -> ComposeResult:
        yield Label(_("Biçim"), classes="label")
        yield Select(
            [("HTML", "html"), ("Markdown", "md"), ("JSON", "json")],
            value="html",
            allow_blank=False,
            id="format",
        )

    def action_submit(self) -> None:
        self.dismiss(self.value("#format"))


@dataclass(frozen=True)
class WorkspaceForm:
    name: str
    mode: str
    declared: bool


class NewWorkspaceScreen(FormScreen[WorkspaceForm]):
    """Yetkili kullanım beyanı (spec 13.4) her oluşturmada açıkça işaretlenir."""

    DEFAULT_CSS = box_css("NewWorkspaceScreen")
    TITLE = _("Yeni workspace")

    def fields(self) -> ComposeResult:
        yield Label(_("Workspace adı (a-z, 0-9, . _ -)"), classes="label")
        yield Input(id="name", placeholder="htb-lab-01")
        yield Label(_("Mod"), classes="label")
        yield Select(
            [("Beginner", "beginner"), ("Advanced", "advanced")],
            value="beginner",
            allow_blank=False,
            id="mode",
        )
        yield Static(plain(translate(terms.NOTICE), "yellow"), classes="label")
        yield Checkbox(translate(terms.DECLARATION), id="declared")

    def action_submit(self) -> None:
        name = self.value("#name")
        if not name:
            self.notify(_("Workspace adı gerekli."), severity="error")
            return
        declared = bool(self.query_one("#declared", Checkbox).value)
        if not declared:
            self.notify(
                _("Yetkili kullanım beyanı onaylanmadan workspace oluşturulamaz."),
                severity="error",
            )
            return
        self.dismiss(WorkspaceForm(name, self.value("#mode"), declared))
