from __future__ import annotations

import asyncio

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.i18n import _
from orbis.localtime import when
from orbis.plugins.health import Health

kb_app = typer.Typer(help=_("Yerleşik bilgi sistemi."), no_args_is_help=True)


def history_command(
    limit: int = typer.Option(30, "--limit", min=1),
    offset: int = typer.Option(0, "--offset", min=0, help=_("Baştan atlanacak kayıt sayısı")),
) -> None:
    """Tarama geçmişi."""
    scans = STATE.app.inventory.history(limit, offset)
    if STATE.json:
        emit_json(
            [
                {
                    "id": s.short_id,
                    "tool": s.tool_id,
                    "tool_version": s.tool_version,
                    "profile": s.profile,
                    "targets": s.targets,
                    "state": s.state,
                    "parse_status": s.parse_status,
                    "risk": STATE.app.scans.recorded_risk(s),
                    "origin": s.origin,
                    "created_at": s.created_at,
                }
                for s in scans
            ]
        )
        return
    if not scans:
        console.print(_("Henüz tarama yok."))
        return
    t = Table(header_style="bold")
    for c in (
        "ID",
        _("Araç"),
        _("Profil"),
        "Hedefler",
        _("Durum"),
        _("Ayrıştırma"),
        _("Risk"),
        _("Zaman"),
    ):
        t.add_column(c)
    for s in scans:
        t.add_row(
            s.short_id,
            s.tool_id + (_(" (içe aktarım)") if s.origin == "import" else ""),
            s.profile,
            safe(", ".join(s.targets)),
            s.state,
            s.parse_status,
            s.risk or "—",
            when(s.created_at),
        )
    console.print(t)


_STATUS_STYLE = {
    Health.OK: ("✔ OK", "green"),
    Health.WARN: ("⚠ WARN", "yellow"),
    Health.MISS: ("✖ MISS", "red"),
    Health.FAIL: ("✖ FAIL", "red"),
}


def doctor_command() -> None:
    """Araç ve adaptör sağlık kontrolü."""
    a = STATE.app
    reports = asyncio.run(a.health())
    rejected = a.plugins.rejected
    pending = a.plugins.pending
    if STATE.json:
        emit_json(
            {
                "tools": [
                    {
                        "id": r.tool_id,
                        "executable": r.executable,
                        "version": r.version,
                        "status": r.status.value,
                        "message": r.message,
                        "notes": list(r.notes),
                    }
                    for r in reports.values()
                ],
                "rejected_plugins": [
                    {"id": p.id, "code": p.error_code, "error": p.error, "fix": p.fix}
                    for p in rejected
                ],
                "pending_plugins": [{"id": p.id, "dist": p.dist, "fix": p.fix} for p in pending],
            }
        )
    else:
        t = Table(header_style="bold")
        for c in (_("Araç"), _("Sürüm"), _("Durum"), "Notlar"):
            t.add_column(c)
        for r in reports.values():
            label, style = _STATUS_STYLE[r.status]
            notes = [r.message, *r.notes] if r.status is not Health.OK else list(r.notes)
            if r.status is Health.MISS and r.install_hints:
                notes.append("; ".join(f"{k}: {v}" for k, v in r.install_hints.items()))
            t.add_row(
                Text(r.tool_id),
                Text(r.version or "—"),
                Text(label, style=style),
                Text("\n".join(notes)),
            )
        console.print(t)
        for p in rejected:
            console.print(
                safe(
                    _("✖ Plugin reddedildi: {id} — {error}").format(
                        id=p.id, error=f"{p.error_code} {p.error}"
                    ),
                    "red",
                )
            )
            if p.fix:
                console.print(safe(f"  → {p.fix}", "dim"))
        for p in pending:
            console.print(
                safe(_("⏸ Plugin onay bekliyor: {id} → {fix}").format(id=p.id, fix=p.fix), "yellow")
            )
    if any(r.status in (Health.MISS, Health.FAIL) for r in reports.values()) or rejected:
        raise typer.Exit(1)


@kb_app.command("tool")
def kb_tool(tool: str = typer.Argument(..., help=_("Araç, ör. nmap"))) -> None:
    """Araç açıklaması."""
    e = STATE.app.knowledge.tool(tool)
    if e is None:
        console.print(_("Bilgi yok: {tool}").format(tool=tool))
        raise typer.Exit(1)
    console.print(Text(e.name, style="bold"))
    console.print(Text(e.summary))
    if e.details:
        console.print(Text(e.details, style="dim"))
    if e.docs:
        console.print(Text(_("Belge: {url}").format(url=e.docs), style="dim"))


@kb_app.command("param")
def kb_param(
    tool: str = typer.Argument(..., help=_("Araç, ör. nmap")),
    param: str = typer.Argument(..., help=_("Parametre, ör. -sV (tireyle başlıyorsa önce --)")),
) -> None:
    """Parametre açıklaması (ör. orbis kb param nmap -- -sV)."""
    kb = STATE.app.knowledge
    e = kb.param(tool, param) or kb.param(
        tool, ("-" if len(param) <= 3 else "--") + param.lstrip("-")
    )
    if e is None:
        console.print(
            Text(_("açıklama yok: {tool} {param}").format(tool=tool, param=param), style="yellow")
        )
        raise typer.Exit(1)
    head = Text(f"{e.tool} {e.token}", style="bold cyan")
    if e.aliases:
        head.append(f"  ({', '.join(e.aliases)})", style="cyan")
    console.print(head)
    console.print(Text(e.summary))
    if e.details:
        console.print(Text(e.details, style="dim"))
    for label, value in (
        (_("Ne zaman"), e.when_to_use),
        (_("Performans"), e.performance),
    ):
        if value:
            line = Text(f"{label}: ", style="bold")
            line.append(value)
            console.print(line)
    if e.forbidden_reason:
        console.print(
            Text(_("Ham argüman olarak yasak: {why}").format(why=e.forbidden_reason), style="red")
        )
    if e.risk:
        console.print(Text(_("Risk: {risk}").format(risk=e.risk), style="yellow"))
    if e.requires_root:
        console.print(Text(_("Root (ham soket) gerektirir."), style="yellow"))
    if e.since or e.until:
        rng = " ".join(
            x
            for x in (
                _("{v} ve sonrası").format(v=e.since) if e.since else "",
                _("{v} öncesi").format(v=e.until) if e.until else "",
            )
            if x
        )
        console.print(Text(_("Sürüm: {range}").format(range=rng), style="dim"))
    if e.see_also:
        console.print(Text(_("Ayrıca bakın: {items}").format(items=", ".join(e.see_also))))
    if e.docs:
        console.print(Text(_("Belge: {url}").format(url=e.docs), style="dim"))
    if e.verified:
        console.print(Text(_("Doğrulama: {how}").format(how=e.verified), style="dim"))


@kb_app.command("error")
def kb_error(code: str = typer.Argument(..., help=_("Hata kodu, ör. E1001"))) -> None:
    """Hata kodu açıklaması."""
    e = STATE.app.knowledge.error(code)
    if e is None:
        console.print(_("Bilinmeyen hata kodu: {code}").format(code=code))
        raise typer.Exit(1)
    console.print(Text(f"{e.code}  {e.title}", style="bold"))
    if e.details:
        console.print(Text(e.details))
    if e.fix:
        console.print(Text(_("Çözüm: {fix}").format(fix=e.fix), style="green"))
