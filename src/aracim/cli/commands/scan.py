from __future__ import annotations

import asyncio
import re
import shlex

import typer
from rich.text import Text

from aracim.adapters.base import ScanRequest
from aracim.cli.render.console import console
from aracim.cli.render.preview import render_preview
from aracim.cli.state import STATE
from aracim.core.events import SCAN_OUTPUT_LINE, Event
from aracim.core.exceptions import InputError
from aracim.core.models.enums import ParseStatus, ScanState
from aracim.core.services.scan import PreparedScan

app = typer.Typer(help="Tarama başlat (önizleme + kapsam + onay).", no_args_is_help=True)

_PROGRESS = re.compile(r"About ([0-9.]+)% done")
STRONG_CONFIRM = "evet, müdahaleci"


def _run_scan(
    tool: str,
    targets: list[str],
    profile: str,
    ports: str | None,
    raw_args: str | None,
    advanced: bool,
    dry_run: bool,
    yes: bool,
    explain: bool,
    timeout: int | None,
    sudo: bool = False,
) -> None:
    a = STATE.app
    raw: tuple[str, ...] = ()
    if raw_args:
        mode = a.workspaces.info(a.layout).mode
        if not (advanced or mode == "advanced"):
            raise InputError(
                "--raw-args yalnızca Advanced Mode'da kullanılabilir.",
                fix="--advanced bayrağını ekleyin veya workspace'i --advanced ile oluşturun.",
            )
        raw = tuple(shlex.split(raw_args))  # yalnızca belirteçlere ayırma; shell çalıştırılmaz
    options: dict[str, object] = {}
    if ports:
        options["ports"] = ports
    if timeout:
        options["timeout"] = timeout
    request = ScanRequest(targets=tuple(targets), profile=profile, options=options, raw_args=raw)

    prepared = asyncio.run(a.scans.prepare(tool, request, dry_run=dry_run, elevate=sudo))
    console.print(render_preview(prepared, explain=explain))

    if not prepared.allowed:
        raise typer.Exit(3)
    if dry_run:
        console.print(Text("Dry-run: hiçbir şey çalıştırılmadı.", style="dim"))
        return

    via = _approve(prepared, yes)
    if via is None:
        a.scans.decline(prepared)
        console.print(
            Text("✖ Reddedildi; çalıştırılmadı (denetim kaydına yazıldı).", style="yellow")
        )
        raise typer.Exit(1)

    _execute(prepared, via)


def _approve(prepared: PreparedScan, yes: bool) -> str | None:
    if prepared.needs_strong_confirmation:
        answer = typer.prompt(f"Onaylamak için '{STRONG_CONFIRM}' yazın", default="")
        return "interactive-strong" if answer.strip().lower() == STRONG_CONFIRM else None
    if prepared.elevated:
        # Ayrıcalık yükseltme her zaman açık onay ister (T11); --yes yok sayılır.
        ok = typer.confirm("Bu araç süreci sudo ile root olarak çalıştırılsın mı?", default=False)
        return "interactive" if ok else None
    if yes:
        return "--yes"
    return "interactive" if typer.confirm("Çalıştırılsın mı?", default=False) else None


def _execute(prepared: PreparedScan, via: str) -> None:
    a = STATE.app
    status = console.status(Text("Çalışıyor…"), spinner="dots")

    def on_line(ev: Event) -> None:
        line = str(ev.data.get("line", ""))
        m = _PROGRESS.search(line)
        if m:
            status.update(Text(f"Çalışıyor… %{m.group(1)}"))

    unsubscribe = a.bus.subscribe(SCAN_OUTPUT_LINE, on_line)
    try:
        with status:
            outcome = asyncio.run(a.scans.execute(prepared, approved_via=via))
    except KeyboardInterrupt:
        console.print(Text("✖ İptal edildi; araç ve alt süreçleri sonlandırıldı.", style="yellow"))
        raise typer.Exit(130) from None
    finally:
        unsubscribe()

    style = "green" if outcome.state is ScanState.COMPLETED else "red"
    console.print(Text(f"Tarama {outcome.short_id}: {outcome.state.value}", style=f"bold {style}"))
    if outcome.exec_result and outcome.exec_result.duration_s is not None:
        console.print(Text(f"  Süre: {outcome.exec_result.duration_s:.1f} sn", style="dim"))
    if outcome.exec_result and outcome.exec_result.exit_code not in (None, 0):
        console.print(Text(f"  Çıkış kodu: {outcome.exec_result.exit_code}", style="yellow"))
    console.print(Text(f"  Ayrıştırma: {outcome.parse_status.value}"))
    if outcome.parse_result:
        console.print(Text(f"  Gözlem: {len(outcome.parse_result.observations)}"))
        for w in outcome.parse_result.warnings[:10]:
            console.print(Text(f"  ⚠ {w}", style="yellow"))
    if outcome.inventory_stats:
        st = outcome.inventory_stats
        console.print(
            Text(
                f"  Envanter: +{st.get('hosts_created', 0)} host, "
                f"+{st.get('services_created', 0)} servis "
                f"({st.get('services_updated', 0)} güncellendi)"
            )
        )
    if outcome.parse_status is ParseStatus.FAILED:
        console.print(
            Text(
                f"  Araç çalıştı ama sonuç ayrıştırılamadı; ham çıktı: {outcome.workdir}",
                style="red",
            )
        )
    console.print(Text("  Sonraki adım: aracim assets list", style="dim"))
    if outcome.state is not ScanState.COMPLETED:
        raise typer.Exit(4)


@app.command("services")
def services_cmd(
    targets: list[str] = typer.Argument(..., help="IP, CIDR veya alan adı"),
    profile: str = typer.Option(
        "standard", "--profile", "-p", help="fast | standard | deep | custom"
    ),
    ports: str | None = typer.Option(
        None, "--ports", help="Açık port listesi, ör. 22,80,8000-8100"
    ),
    raw_args: str | None = typer.Option(
        None, "--raw-args", help="Advanced Mode: ek nmap argümanları"
    ),
    advanced: bool = typer.Option(False, "--advanced", help="Bu komut için Advanced Mode"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Yalnızca önizle, çalıştırma"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Onayı atla (MÜDAHALECİ hariç)"),
    explain: bool = typer.Option(True, "--explain/--no-explain", help="Parametre açıklamaları"),
    timeout: int | None = typer.Option(None, "--timeout", help="Saniye"),
    sudo: bool = typer.Option(
        False, "--sudo", help="Root gerektiren parametrelerde yalnızca aracı sudo ile çalıştır"
    ),
) -> None:
    """Port + servis keşfi (Nmap)."""
    _run_scan(
        "nmap", targets, profile, ports, raw_args, advanced, dry_run, yes, explain, timeout, sudo
    )
