from __future__ import annotations

import asyncio
import shlex
from collections.abc import Mapping
from pathlib import Path

import typer
from rich.text import Text

from orbis.adapters.base import ScanRequest
from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console, err_console
from orbis.cli.render.preview import render_preview
from orbis.cli.state import STATE, emit_json
from orbis.core.events import SCAN_PROGRESS, Event
from orbis.core.exceptions import InputError, InvalidTargetError
from orbis.core.models.enums import ParseStatus, ScanState
from orbis.core.services.scan import PreparedScan, ScanOutcome
from orbis.core.signals import cancel_on_hangup, cancel_on_sigterm
from orbis.i18n import _, ngettext

app = typer.Typer(help=_("Tarama başlat (önizleme + kapsam + onay)."), no_args_is_help=True)

STRONG_CONFIRM = _("evet, müdahaleci")


def inventory_parts(st: Mapping[str, int]) -> list[str]:
    """Envanter özeti parçaları (tekil/çoğul): ``+1 host``, ``+2 services`` …"""
    hosts, services = st.get("hosts_created", 0), st.get("services_created", 0)
    parts = [
        ngettext("+{n} host", "+{n} host", hosts).format(n=hosts),
        ngettext("+{n} servis", "+{n} servis", services).format(n=services),
    ]
    if st.get("endpoints_created") or st.get("endpoints_updated"):
        n = st.get("endpoints_created", 0)
        parts.append(ngettext("+{n} endpoint", "+{n} endpoint", n).format(n=n))
    if st.get("technologies_created") or st.get("technologies_updated"):
        n = st.get("technologies_created", 0)
        parts.append(ngettext("+{n} teknoloji", "+{n} teknoloji", n).format(n=n))
    return parts


def run_scan(
    tool: str,
    targets: list[str],
    *,
    profile: str = "standard",
    ports: str | None = None,
    raw_args: str | None = None,
    advanced: bool = False,
    dry_run: bool = False,
    yes: bool = False,
    explain: bool | None = None,
    timeout: int | None = None,
    sudo: bool = False,
    wordlist: Path | None = None,
    favicon: bool = False,
) -> ScanOutcome | None:
    a = STATE.app
    mode = STATE.mode()
    raw: tuple[str, ...] = ()
    # Boş değer "verilmemiş" sayılmaz (B-05): seçenek verildiyse değeri de olmalı.
    if ports is not None and not ports.strip():
        raise InvalidTargetError(
            _("--ports boş olamaz."),
            fix=_("Port listesi verin (ör. 22,80,8000-8100) ya da seçeneği kaldırın."),
        )
    if raw_args is not None and not shlex.split(raw_args):
        raise InputError(
            _("--raw-args boş olamaz."),
            fix=_("Ek argümanları verin ya da seçeneği kaldırın."),
        )
    if timeout is not None and timeout <= 0:
        raise InputError(_("timeout pozitif bir tam sayı olmalı."))
    if raw_args is not None:
        if not (advanced or mode == "advanced"):
            raise InputError(
                _("--raw-args yalnızca Advanced Mode'da kullanılabilir."),
                fix=_("--advanced bayrağını ekleyin veya workspace'i --advanced ile oluşturun."),
            )
        raw = tuple(shlex.split(raw_args))  # yalnızca belirteçlere ayırma; shell çalıştırılmaz
    if STATE.json and not (dry_run or yes):
        raise InputError(
            _("--json ile etkileşimli onay alınamaz."), fix=_("--dry-run veya --yes ekleyin.")
        )
    options: dict[str, object] = {}
    if ports is not None:
        options["ports"] = ports
    if timeout is not None:
        options["timeout"] = timeout
    if wordlist is not None:
        options["wordlist"] = str(wordlist)
    if favicon:
        options["favicon"] = True
    request = ScanRequest(targets=tuple(targets), profile=profile, options=options, raw_args=raw)

    prepared = asyncio.run(a.scans.prepare(tool, request, dry_run=dry_run, elevate=sudo))
    show_explain = explain if explain is not None else mode != "advanced"
    if STATE.json:
        if dry_run or not prepared.allowed:
            emit_json(_prepared_json(prepared))
    else:
        console.print(render_preview(prepared, explain=show_explain))

    if not prepared.allowed:
        raise typer.Exit(ExitCode.SCOPE_DENIED)
    if dry_run:
        if not STATE.json:
            console.print(Text(_("Dry-run: hiçbir şey çalıştırılmadı."), style="dim"))
        return None

    via = _approve(prepared, yes)
    if via is None:
        a.scans.decline(prepared)
        err_console.print(
            Text(_("✖ Reddedildi; çalıştırılmadı (denetim kaydına yazıldı)."), style="yellow")
        )
        raise typer.Exit(ExitCode.CANCELLED)
    return _execute(prepared, via)


def _prepared_json(p: PreparedScan) -> dict[str, object]:
    return {
        "scan": p.short_id,
        "tool": p.tool_id,
        "tool_version": p.tool_version,
        "profile": p.profile,
        "argv": list(p.spec.argv),
        "risk": p.spec.risk.value,
        "test_type": p.spec.test_type.value,
        "allowed": p.allowed,
        "rejection": p.rejection,
        "elevated": p.elevated,
        "scope": [
            {"target": d.target, "allowed": d.allowed, "reason": d.reason} for d in p.decisions
        ],
        "warnings": p.warnings,
        "explanations": [{"token": e.token, "summary": e.summary} for e in p.explanations],
    }


def _approve(prepared: PreparedScan, yes: bool) -> str | None:
    if prepared.needs_strong_confirmation:
        answer = typer.prompt(
            _("Onaylamak için '{STRONG_CONFIRM}' yazın").format(STRONG_CONFIRM=STRONG_CONFIRM),
            default="",
        )
        return "interactive-strong" if answer.strip().lower() == STRONG_CONFIRM else None
    if prepared.elevated:
        # Ayrıcalık yükseltme her zaman açık onay ister (T11); --yes yok sayılır.
        ok = typer.confirm(
            _("Bu araç süreci sudo ile root olarak çalıştırılsın mı?"), default=False
        )
        return "interactive" if ok else None
    if yes:
        return "--yes"
    return "interactive" if typer.confirm(_("Çalıştırılsın mı?"), default=False) else None


def _execute(prepared: PreparedScan, via: str) -> ScanOutcome:
    a = STATE.app
    status = console.status(Text(_("Çalışıyor…")), spinner="dots")

    def on_progress(ev: Event) -> None:
        d = ev.data
        if "percent" in d:
            status.update(Text(_("Çalışıyor… %{v0}").format(v0=f"{d['percent']:g}")))
        elif "done" in d:
            status.update(Text(_("Çalışıyor… {v0}/{v1}").format(v0=d["done"], v1=d["total"])))

    async def run() -> ScanOutcome:
        with cancel_on_sigterm(), cancel_on_hangup():
            return await a.scans.execute(prepared, approved_via=via)

    unsubscribe = a.bus.subscribe(SCAN_PROGRESS, on_progress)
    try:
        if STATE.json:
            outcome = asyncio.run(run())
        else:
            with status:
                outcome = asyncio.run(run())
    except (KeyboardInterrupt, asyncio.CancelledError):
        err_console.print(
            Text(_("✖ İptal edildi; araç ve alt süreçleri sonlandırıldı."), style="yellow")
        )
        raise typer.Exit(ExitCode.CANCELLED) from None
    finally:
        unsubscribe()

    if STATE.json:
        emit_json(outcome_json(outcome))
    else:
        print_outcome(outcome)
    if outcome.state is ScanState.CANCELLED:
        raise typer.Exit(ExitCode.CANCELLED)
    if outcome.state is not ScanState.COMPLETED:
        raise typer.Exit(ExitCode.ERROR)
    return outcome


def outcome_json(o: ScanOutcome) -> dict[str, object]:
    return {
        "scan": o.short_id,
        "state": o.state.value,
        "parse_status": o.parse_status.value,
        "exit_code": o.exec_result.exit_code if o.exec_result else None,
        "observations": len(o.parse_result.observations) if o.parse_result else 0,
        "warnings": o.parse_result.warnings if o.parse_result else [],
        "inventory": o.inventory_stats,
    }


def print_outcome(outcome: ScanOutcome) -> None:
    style = "green" if outcome.state is ScanState.COMPLETED else "red"
    console.print(
        Text(
            _("Tarama {id}: {state}").format(id=outcome.short_id, state=outcome.state.value),
            style=f"bold {style}",
        )
    )
    er = outcome.exec_result
    if er and er.duration_s is not None:
        console.print(
            Text(_("  Süre: {duration_s:.1f} sn").format(duration_s=er.duration_s), style="dim")
        )
    if er and er.exit_code not in (None, 0):
        console.print(
            Text(_("  Çıkış kodu: {exit_code}").format(exit_code=er.exit_code), style="yellow")
        )
    console.print(Text(_("  Ayrıştırma: {value}").format(value=outcome.parse_status.value)))
    if outcome.parse_result:
        console.print(Text(_("  Gözlem: {v0}").format(v0=len(outcome.parse_result.observations))))
        for w in outcome.parse_result.warnings[:10]:
            console.print(Text(f"  ⚠ {w}", style="yellow"))
    st = outcome.inventory_stats
    if st:
        parts = inventory_parts(st)
        console.print(Text(_("  Envanter: {parts}").format(parts=", ".join(parts))))
    if outcome.parse_status is ParseStatus.FAILED:
        console.print(
            Text(
                _("  Araç çalıştı ama sonuç ayrıştırılamadı; ham çıktı: {workdir}").format(
                    workdir=outcome.workdir
                ),
                style="red",
            )
        )
    from orbis.cli.commands.suggest import print_suggestions  # noqa: PLC0415

    print_suggestions(limit=5, header=_("Önerilen sonraki adımlar"))


# ------------------------------------------------------------------ komutlar
@app.command("services")
def services_cmd(
    targets: list[str] = typer.Argument(..., help=_("IP, CIDR veya alan adı")),
    profile: str = typer.Option(
        "standard", "--profile", "-p", help=_("fast | standard | deep | custom")
    ),
    ports: str | None = typer.Option(
        None, "--ports", help=_("Açık port listesi, ör. 22,80,8000-8100")
    ),
    raw_args: str | None = typer.Option(
        None, "--raw-args", help=_("Advanced Mode: ek nmap argümanları")
    ),
    advanced: bool = typer.Option(False, "--advanced", help=_("Bu komut için Advanced Mode")),
    dry_run: bool = typer.Option(False, "--dry-run", help=_("Yalnızca önizle, çalıştırma")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Onayı atla (MÜDAHALECİ ve sudo hariç)")),
    explain: bool | None = typer.Option(
        None,
        "--explain/--no-explain",
        help=_("Parametre açıklamalarını göster (varsayılan: Advanced Mode dışında açık)"),
    ),
    timeout: int | None = typer.Option(
        None, "--timeout", help=_("Zaman aşımı, saniye (verilmezse profilin değeri)")
    ),
    sudo: bool = typer.Option(
        False, "--sudo", help=_("Root gerektiren parametrelerde yalnızca aracı sudo ile çalıştır")
    ),
) -> None:
    """Port + servis keşfi (Nmap)."""
    run_scan(
        "nmap",
        targets,
        profile=profile,
        ports=ports,
        raw_args=raw_args,
        advanced=advanced,
        dry_run=dry_run,
        yes=yes,
        explain=explain,
        timeout=timeout,
        sudo=sudo,
    )


@app.command("web")
def web_cmd(
    urls: list[str] = typer.Argument(..., help=_("http(s) URL'leri")),
    tool: str = typer.Option("whatweb", "--tool", "-t", help=_("whatweb | httpx")),
    profile: str = typer.Option("standard", "--profile", "-p"),
    raw_args: str | None = typer.Option(
        None,
        "--raw-args",
        help=_("Advanced Mode: araca ek ham argümanlar; yasak bayraklar reddedilir"),
    ),
    advanced: bool = typer.Option(False, "--advanced", help=_("Bu komut için Advanced Mode")),
    dry_run: bool = typer.Option(False, "--dry-run", help=_("Yalnızca önizle, çalıştırma")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Onayı atla (MÜDAHALECİ ve sudo hariç)")),
    explain: bool | None = typer.Option(
        None,
        "--explain/--no-explain",
        help=_("Parametre açıklamalarını göster (varsayılan: Advanced Mode dışında açık)"),
    ),
    timeout: int | None = typer.Option(
        None, "--timeout", help=_("Zaman aşımı, saniye (verilmezse profilin değeri)")
    ),
    favicon: bool = typer.Option(
        False,
        "--favicon",
        help=_(
            "httpx: her URL'nin aynı kökenindeki /favicon.ico'yu ayrı bir hedef olarak da yokla "
            "(korelasyon Seviye 3; kendi kapsam kararıyla)"
        ),
    ),
) -> None:
    """Web teknolojisi tespiti (WhatWeb veya httpx)."""
    if tool not in ("whatweb", "httpx"):
        raise typer.BadParameter(_("--tool whatweb veya httpx olmalı"))
    if favicon and tool != "httpx":
        raise typer.BadParameter(_("--favicon yalnızca --tool httpx ile kullanılabilir"))
    run_scan(
        tool,
        urls,
        profile=profile,
        raw_args=raw_args,
        advanced=advanced,
        dry_run=dry_run,
        yes=yes,
        explain=explain,
        timeout=timeout,
        favicon=favicon,
    )


@app.command("run")
def run_cmd(
    adapter: str = typer.Argument(..., help=_("Adaptör: nmap, ffuf, gobuster, whatweb, httpx …")),
    targets: list[str] = typer.Argument(..., help=_("Hedef(ler)")),
    profile: str = typer.Option("standard", "--profile", "-p"),
    wordlist: Path | None = typer.Option(
        None, "--wordlist", "-w", help=_("Wordlist (ffuf, gobuster)")
    ),
    ports: str | None = typer.Option(
        None, "--ports", help=_("Port listesi, ör. 22,80,8000-8100 (yalnızca nmap)")
    ),
    raw_args: str | None = typer.Option(
        None,
        "--raw-args",
        help=_("Advanced Mode: araca ek ham argümanlar; yasak bayraklar reddedilir"),
    ),
    advanced: bool = typer.Option(False, "--advanced", help=_("Bu komut için Advanced Mode")),
    dry_run: bool = typer.Option(False, "--dry-run", help=_("Yalnızca önizle, çalıştırma")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Onayı atla (MÜDAHALECİ ve sudo hariç)")),
    explain: bool | None = typer.Option(
        None,
        "--explain/--no-explain",
        help=_("Parametre açıklamalarını göster (varsayılan: Advanced Mode dışında açık)"),
    ),
    timeout: int | None = typer.Option(
        None, "--timeout", help=_("Zaman aşımı, saniye (verilmezse profilin değeri)")
    ),
    sudo: bool = typer.Option(
        False, "--sudo", help=_("Root gerektiren parametrelerde yalnızca aracı sudo ile çalıştır")
    ),
) -> None:
    """Belirli bir adaptörü doğrudan çalıştır."""
    run_scan(
        adapter,
        targets,
        profile=profile,
        ports=ports,
        raw_args=raw_args,
        advanced=advanced,
        dry_run=dry_run,
        yes=yes,
        explain=explain,
        timeout=timeout,
        sudo=sudo,
        wordlist=wordlist,
    )
