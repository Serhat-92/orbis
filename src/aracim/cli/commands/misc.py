from __future__ import annotations

import asyncio

import typer
from rich.table import Table
from rich.text import Text

from aracim.cli.render.console import console, safe
from aracim.cli.state import STATE
from aracim.plugins.health import check_tool

kb_app = typer.Typer(help="Yerleşik bilgi sistemi.", no_args_is_help=True)


def history_command(limit: int = typer.Option(30, "--limit")) -> None:
    """Tarama geçmişi."""
    scans = STATE.app.inventory.history(limit)
    if not scans:
        console.print("Henüz tarama yok.")
        return
    t = Table(header_style="bold")
    for c in ("ID", "Araç", "Profil", "Hedefler", "Durum", "Ayrıştırma", "Risk", "Zaman"):
        t.add_column(c)
    for s in scans:
        t.add_row(
            s.short_id,
            s.tool_id,
            s.profile,
            safe(", ".join(s.targets)),
            s.state,
            s.parse_status,
            s.risk or "—",
            s.created_at.strftime("%Y-%m-%d %H:%M"),
        )
    console.print(t)


def doctor_command() -> None:
    """Araç ve adaptör sağlık kontrolü."""
    t = Table(header_style="bold")
    for c in ("Adaptör", "Araç", "Sürüm", "Durum"):
        t.add_column(c)
    problems = 0
    for adapter in STATE.app.adapters.values():
        manifest = getattr(adapter, "manifest", None)
        if manifest is None:
            continue
        r = asyncio.run(check_tool(manifest))
        ok = r.found and r.supported
        problems += 0 if ok else 1
        t.add_row(
            r.tool_id,
            r.executable,
            r.version or "—",
            Text(("✔ " if ok else "✖ ") + r.message, style="green" if ok else "red"),
        )
        if not r.found and r.install_hints:
            hints = "; ".join(f"{k}: {v}" for k, v in r.install_hints.items())
            t.add_row("", "", "", Text(f"Kurulum: {hints}", style="dim"))
    console.print(t)
    if problems:
        raise typer.Exit(1)


@kb_app.command("tool")
def kb_tool(tool: str) -> None:
    """Araç açıklaması."""
    e = STATE.app.knowledge.tool(tool)
    if e is None:
        console.print(f"Bilgi yok: {tool}")
        raise typer.Exit(1)
    console.print(Text(e.name, style="bold"))
    console.print(Text(e.summary))
    if e.details:
        console.print(Text(e.details, style="dim"))


@kb_app.command("param")
def kb_param(tool: str, param: str) -> None:
    """Parametre açıklaması (ör. aracim kb param nmap -- -sV)."""
    kb = STATE.app.knowledge
    e = kb.param(tool, param) or kb.param(
        tool, ("-" if len(param) <= 3 else "--") + param.lstrip("-")
    )
    if e is None:
        console.print(Text(f"açıklama yok: {tool} {param}", style="yellow"))
        raise typer.Exit(1)
    console.print(Text(f"{e.tool} {e.token}", style="bold cyan"))
    console.print(Text(e.summary))
    if e.details:
        console.print(Text(e.details, style="dim"))
    if e.risk:
        console.print(Text(f"Risk: {e.risk}", style="yellow"))
    if e.requires_root:
        console.print(Text("Root (ham soket) gerektirir.", style="yellow"))


@kb_app.command("error")
def kb_error(code: str) -> None:
    """Hata kodu açıklaması."""
    e = STATE.app.knowledge.error(code)
    if e is None:
        console.print(f"Bilinmeyen hata kodu: {code}")
        raise typer.Exit(1)
    console.print(Text(f"{e.code}  {e.title}", style="bold"))
    if e.details:
        console.print(Text(e.details))
    if e.fix:
        console.print(Text(f"Çözüm: {e.fix}", style="green"))
