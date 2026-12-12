"""Tarama: form → önizleme ve onay → canlı log, ilerleme, iptal."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import ClassVar

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Label, ProgressBar, RichLog, Select, Static

from orbis.core.events import (
    ASSET_CREATED,
    PARSE_COMPLETED,
    PARSE_FAILED,
    SCAN_OUTPUT_LINE,
    SCAN_PROGRESS,
    Event,
)
from orbis.core.exceptions import OrbisError
from orbis.core.services.actions import PROFILES, ToolChoice
from orbis.core.services.scan import PreparedScan, ScanOutcome
from orbis.i18n import _
from orbis.reporting.markdown import shorten_command, shorten_paths
from orbis.security.redaction import redact_argv
from orbis.tui.actions.forms import FormScreen, box_css
from orbis.tui.text import plain

STRONG_CONFIRM = _("evet, müdahaleci")


@dataclass(frozen=True)
class ScanForm:
    tool: str
    targets: list[str]
    profile: str
    ports: str | None
    wordlist: str | None


class NewScanScreen(FormScreen[ScanForm]):
    DEFAULT_CSS = box_css("NewScanScreen")
    TITLE = _("Yeni tarama (önce önizleme gösterilir)")

    def __init__(self, tools: list[ToolChoice]) -> None:
        super().__init__()
        self.tools = tools

    def fields(self) -> ComposeResult:
        ids = [t.id for t in self.tools]
        yield Label(_("Hedef (IP, CIDR, alan adı veya URL; virgülle birden çok)"), classes="label")
        yield Input(id="targets", placeholder="192.0.2.10")
        yield Label(_("Araç"), classes="label")
        yield Select(
            [(f"{t.id} · {t.test_type}", t.id) for t in self.tools],
            value="nmap" if "nmap" in ids else (ids[0] if ids else Select.BLANK),
            allow_blank=False,
            id="tool",
        )
        yield Label(_("Profil"), classes="label")
        yield Select([(p, p) for p in PROFILES], value="standard", allow_blank=False, id="profile")
        yield Label(_("Portlar (isteğe bağlı, ör. 22,80,8000-8100)"), classes="label")
        yield Input(id="ports")
        yield Label(_("Wordlist (ffuf, gobuster; isteğe bağlı)"), classes="label")
        yield Input(id="wordlist")

    def action_submit(self) -> None:
        targets = [t for t in self.value("#targets").split(",") if t.strip()]
        if not targets:
            self.notify(_("En az bir hedef gerekli."), severity="error")
            self.query_one("#targets", Input).focus()
            return
        self.dismiss(
            ScanForm(
                tool=self.value("#tool"),
                targets=targets,
                profile=self.value("#profile"),
                ports=self.value("#ports") or None,
                wordlist=self.value("#wordlist") or None,
            )
        )


def preview_text(p: PreparedScan, workspace_root: str | None = None) -> Text:
    """``orbis scan`` önizlemesiyle aynı bilgiler; dış veri düz metin (T9), komut maskeli (T6)."""
    t = Text()

    def kv(key: str, value: object, style: str = "") -> None:
        t.append(f"{key}: ", style="bold")
        t.append_text(plain(value, style))
        t.append("\n")

    kv(_("Araç"), f"{p.tool_id} {p.tool_version or _('(sürüm bilinmiyor)')}")
    kv(_("Profil"), p.profile)
    kv(
        _("Risk"),
        f"{p.spec.risk.label} ({p.spec.risk.value})",
        "bold" if p.needs_strong_confirmation else "",
    )
    kv(_("Test türü"), p.spec.test_type.value)
    t.append(_("Kapsam") + "\n", style="bold")
    for d in p.decisions:
        t.append("  ✔ " if d.allowed else "  ✖ ", style="green" if d.allowed else "red")
        t.append_text(plain(f"{d.target} — {d.reason}"))
        t.append("\n")
    t.append(_("Komut önizlemesi") + "\n", style="bold")
    t.append_text(plain("  " + shorten_command(redact_argv(list(p.spec.argv)), workspace_root)))
    t.append("\n")
    if p.explanations:
        t.append(_("Parametre açıklamaları") + "\n", style="bold")
        for e in p.explanations:
            # Belirteçler de kısaltılır: workspace yolu kullanıcı adını ve dizin yapısını taşır
            token = shorten_paths([e.token], workspace_root)[0]
            t.append_text(plain(f"  {token:<18} {e.summary}"))
            t.append("\n")
    for w in p.warnings:
        t.append("⚠ ", style="yellow")
        t.append_text(plain(w))
        t.append("\n")
    if p.needs_strong_confirmation:
        t.append(
            _(
                "⚠ MÜDAHALECİ: hedefin durumu değişebilir veya hizmet etkilenebilir. "
                "Toplu onay (--yes) kullanılamaz."
            )
            + "\n",
            style="bold red",
        )
    if p.rejection:
        t.append("✖ ", style="bold red")
        t.append_text(plain(p.rejection, "red"))
        t.append("\n")
        if p.spec.requires_root:
            t.append_text(
                plain(
                    _(
                        "Ayrıcalık yükseltme (sudo) TUI'den yapılmaz; açık terminal onayı ister: "
                        "orbis scan … --sudo"
                    ),
                    "yellow",
                )
            )
            t.append("\n")
    return t


class PreviewScreen(ModalScreen[str | None]):
    """Onay: ``y`` çalıştır, ``n``/Esc reddet. MÜDAHALECİ: onay metni yazılır (güçlü onay).
    Reddedilen (kapsam/ayrıcalık) önizleme yalnızca kapatılır. Sonuç: ``approved_via``."""

    DEFAULT_CSS = (
        box_css("PreviewScreen") + "PreviewScreen VerticalScroll { height: auto; max-height: 30; }"
    )
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "approve", _("Çalıştır")),
        Binding("n,escape", "decline", _("Reddet / kapat")),
    ]

    def __init__(self, prepared: PreparedScan, workspace_root: str | None = None) -> None:
        super().__init__()
        self.prepared = prepared
        self.workspace_root = workspace_root

    def compose(self) -> ComposeResult:
        p = self.prepared
        with Vertical():
            yield Static(
                Text(_("Tarama önizlemesi · {id}").format(id=p.short_id or "—")), classes="title"
            )
            with VerticalScroll():
                yield Static(preview_text(p, self.workspace_root), id="preview")
            if p.rejection:
                hint = _("Bu tarama çalıştırılamaz. Esc ile kapatın.")
            elif p.needs_strong_confirmation:
                hint = _("Onaylamak için '{STRONG_CONFIRM}' yazıp Enter'a basın; Esc reddeder.")
                hint = hint.format(STRONG_CONFIRM=STRONG_CONFIRM)
                yield Input(id="strong", placeholder=STRONG_CONFIRM)
            else:
                hint = _("y: çalıştır · n veya Esc: reddet")
            yield Static(Text(hint), classes="hint")

    def on_mount(self) -> None:
        # Güçlü onayda odak metin alanında: yazılan harfler (ör. "n") kısayol olarak işlenmez
        for box in self.query("#strong"):
            box.focus()

    def action_approve(self) -> None:
        if self.prepared.rejection or self.prepared.needs_strong_confirmation:
            return  # güçlü onay yalnızca yazılı metinle
        self.dismiss("interactive")

    def action_decline(self) -> None:
        self.dismiss(None)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if event.value.strip().lower() == STRONG_CONFIRM:
            self.dismiss("interactive-strong")
        else:
            self.notify(_("Onay metni eşleşmedi."), severity="warning")


class ScanRunScreen(ModalScreen[ScanOutcome | None]):
    """Canlı çıktı (``scan.output_line``), ilerleme (``scan.progress``), ``c`` ile iptal: görev
    iptal edilir, araç süreç grubuyla sonlandırılır (CLI'daki Ctrl+C ile aynı yol)."""

    DEFAULT_CSS = (
        box_css("ScanRunScreen")
        + "ScanRunScreen RichLog { height: 18; border: round $panel; }"
        + "ScanRunScreen > Vertical { width: 110; }"
    )
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("c", "cancel_scan", _("İptal (süreç grubu sonlandırılır)")),
        Binding("escape,enter", "close", _("Kapat (bittiğinde)")),
    ]

    def __init__(self, prepared: PreparedScan, run: Callable[[], Awaitable[ScanOutcome]]) -> None:
        super().__init__()
        self.prepared = prepared
        self._run = run
        self.outcome: ScanOutcome | None = None
        self.finished = False
        self.cancelled = False

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(
                plain(
                    _("Tarama {id}: {tool} {targets}").format(
                        id=self.prepared.short_id,
                        tool=self.prepared.tool_id,
                        targets=" ".join(self.prepared.spec.targets),
                    )
                ),
                classes="title",
            )
            yield ProgressBar(total=None, show_eta=False, id="progress")
            yield RichLog(id="log", markup=False, wrap=True, max_lines=2000)
            yield Static(Text(_("Çalışıyor… c: iptal")), id="state")

    def on_mount(self) -> None:
        self.run_worker(self._execute(), exclusive=True, group="scan")

    async def _execute(self) -> None:
        state = self.query_one("#state", Static)
        try:
            self.outcome = await self._run()
        except asyncio.CancelledError:
            self.cancelled = True
            self.finished = True
            state.update(
                Text(_("✖ İptal edildi; araç ve alt süreçleri sonlandırıldı."), style="yellow")
            )
            raise
        except OrbisError as exc:
            self.finished = True
            state.update(plain(f"✖ {exc.code} {exc.what}", "red"))
            return
        self.finished = True
        o = self.outcome
        text = Text(
            _("Tarama {id}: {state}").format(id=o.short_id, state=o.state.value),
            style="bold green" if o.state.value == "COMPLETED" else "bold red",
        )
        text.append_text(
            plain("  · " + _("Ayrıştırma: {value}").format(value=o.parse_status.value))
        )
        if o.inventory_stats:
            created = {k: v for k, v in o.inventory_stats.items() if k.endswith("_created") and v}
            if created:
                text.append_text(
                    plain("  · " + ", ".join(f"+{v} {k[:-8]}" for k, v in created.items()))
                )
        text.append("\n" + _("Enter veya Esc: kapat"), style="dim")
        state.update(text)
        self.query_one("#progress", ProgressBar).update(total=100, progress=100)

    def orbis_event(self, event: Event) -> None:
        if event.correlation_id != self.prepared.short_id:
            return
        if event.type == SCAN_OUTPUT_LINE:
            self.query_one("#log", RichLog).write(plain(event.data.get("line", "")))
        elif event.type == SCAN_PROGRESS:
            bar = self.query_one("#progress", ProgressBar)
            if "percent" in event.data:
                bar.update(total=100, progress=float(event.data["percent"]))
            elif event.data.get("total"):
                bar.update(total=float(event.data["total"]), progress=float(event.data["done"]))
        elif event.type in (PARSE_COMPLETED, PARSE_FAILED, ASSET_CREATED):
            self.query_one("#log", RichLog).write(Text(f"· {event.type}", style="dim"))

    def action_cancel_scan(self) -> None:
        if not self.finished:
            self.workers.cancel_group(self, "scan")

    def action_close(self) -> None:
        if not self.finished:
            self.notify(_("Tarama sürüyor; önce iptal edin (c)."), severity="warning")
            return
        self.dismiss(self.outcome)
