from __future__ import annotations

import asyncio

import typer
from rich.table import Table
from rich.text import Text

from aracim.cli.render.console import console, safe
from aracim.cli.state import STATE, emit_json
from aracim.workflow.suggestions import Suggestion

app = typer.Typer(help="Sonraki adım önerileri (workflow v1).", invoke_without_command=True)


def compute() -> list[Suggestion]:
    a = STATE.app
    health = asyncio.run(a.health())
    available = {pid for pid, h in health.items() if h.usable}
    return a.suggestions.compute(available)


def print_suggestions(limit: int | None = None, header: str = "Öneriler") -> None:
    if STATE.json:
        return
    try:
        items = compute()
    except Exception:  # öneriler yardımcıdır; tarama çıktısını bozmamalı
        return
    if not items:
        return
    beginner = STATE.mode() != "advanced"
    console.print(Text(f"\n{header}:", style="bold"))
    for s in items[: limit or len(items)]:
        line = Text(f"  [{s.number}] {s.adapter} ({s.profile}) → ")
        line.append_text(safe(s.target, "cyan"))
        console.print(line)
        if beginner:
            console.print(Text(f"      {s.reason}", style="dim"))
    console.print(Text("  Önizlemek için: aracim suggest run <numara>", style="dim"))


@app.callback()
def list_cmd(ctx: typer.Context) -> None:
    """Önerileri listele."""
    if ctx.invoked_subcommand is not None:
        return
    items = compute()
    if STATE.json:
        emit_json([s.__dict__ for s in items])
        return
    if not items:
        console.print(
            "Şu an öneri yok (kapsam içi, kapsanmamış ve araç kurulu bir adım bulunamadı)."
        )
        return
    t = Table(header_style="bold")
    for c in ("#", "Adaptör", "Profil", "Hedef", "Servis", "Gerekçe"):
        t.add_column(c)
    for s in items:
        t.add_row(
            str(s.number), s.adapter, s.profile, safe(s.target), safe(s.service), Text(s.reason)
        )
    console.print(t)


@app.command("run")
def run_cmd(
    number: int = typer.Argument(..., help="Öneri numarası"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    yes: bool = typer.Option(False, "--yes", "-y"),
) -> None:
    """Bir öneriyi önizle; onay verilirse çalıştır."""
    from aracim.cli.commands.scan import run_scan  # noqa: PLC0415

    items = compute()
    match = next((s for s in items if s.number == number), None)
    if match is None:
        console.print(Text(f"Öneri bulunamadı: {number}", style="red"))
        raise typer.Exit(1)
    run_scan(match.adapter, [match.target], profile=match.profile, dry_run=dry_run, yes=yes)
