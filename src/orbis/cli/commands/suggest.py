from __future__ import annotations

import asyncio

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.i18n import _, translate
from orbis.workflow.suggestions import Suggestion

app = typer.Typer(help=_("Sonraki adım önerileri (workflow v1)."), invoke_without_command=True)


def compute() -> list[Suggestion]:
    a = STATE.app
    health = asyncio.run(a.health())
    available = {pid for pid, h in health.items() if h.usable}
    return a.suggestions.compute(available)


def print_suggestions(limit: int | None = None, header: str = _("Öneriler")) -> None:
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
            console.print(Text(f"      {translate(s.reason)}", style="dim"))
    console.print(Text(_("  Önizlemek için: orbis suggest run <numara>"), style="dim"))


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
            _("Şu an öneri yok (kapsam içi, kapsanmamış ve araç kurulu bir adım bulunamadı).")
        )
        return
    t = Table(header_style="bold")
    for c in ("#", _("Adaptör"), _("Profil"), _("Hedef"), _("Servis"), _("Gerekçe")):
        t.add_column(c)
    for s in items:
        t.add_row(
            str(s.number),
            s.adapter,
            s.profile,
            safe(s.target),
            safe(s.service),
            Text(translate(s.reason)),
        )
    console.print(t)


@app.command("run")
def run_cmd(
    number: int = typer.Argument(..., help=_("Öneri numarası")),
    dry_run: bool = typer.Option(False, "--dry-run", help=_("Yalnızca önizle, çalıştırma")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Onayı atla (MÜDAHALECİ ve sudo hariç)")),
) -> None:
    """Bir öneriyi önizle; onay verilirse çalıştır."""
    from orbis.cli.commands.scan import run_scan  # noqa: PLC0415

    items = compute()
    match = next((s for s in items if s.number == number), None)
    if match is None:
        console.print(Text(_("Öneri bulunamadı: {number}").format(number=number), style="red"))
        raise typer.Exit(1)
    run_scan(match.adapter, [match.target], profile=match.profile, dry_run=dry_run, yes=yes)
