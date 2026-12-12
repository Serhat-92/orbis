"""report, import, config, plugin komutları."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.i18n import _

report_app = typer.Typer(help=_("Rapor üretimi."), no_args_is_help=True)
import_app = typer.Typer(help=_("Dış tarama içe aktarma."), no_args_is_help=True)
config_app = typer.Typer(help=_("Kullanıcı yapılandırması (config.toml)."), no_args_is_help=True)
plugin_app = typer.Typer(help=_("Plugin'ler."), no_args_is_help=True)


@report_app.command("generate")
def report_generate(
    fmt: str = typer.Option("md", "--format", "-f", help=_("md | html | json")),
    name: str | None = typer.Option(None, "--name", help=_("Dosya adı (reports/ altında)")),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help=_("Ek kopya yolu; var olan dosyanın üzerine yazılmaz (rapor yine reports/ altında)"),
    ),
    diff: tuple[str, str] | None = typer.Option(
        None,
        "--diff",
        metavar=_("ESKİ YENİ"),
        help=_(
            "Değişiklikler bölümünde bu taramaları karşılaştır (ör. --diff 0001 0004 veya "
            "0001,0002 0003); varsayılan son iki çalışma"
        ),
    ),
) -> None:
    """Kanıt bağlantılı rapor üret (Markdown, tek dosya HTML veya şemalı JSON)."""
    from orbis.cli.commands.diff import _ids  # noqa: PLC0415

    pair = (_ids(diff[0]), _ids(diff[1])) if diff else None
    r = STATE.app.reports.generate(fmt, name, output=output, diff=pair)
    if STATE.json:
        emit_json(
            {
                "path": str(r.path),
                "format": r.format,
                "sha256": r.sha256,
                "copy": str(r.copy) if r.copy else None,
            }
        )
        return
    console.print(Text(_("✔ Rapor: {path}").format(path=r.path), style="green"))
    if r.copy:
        console.print(Text(_("  Kopya: {path}").format(path=r.copy), style="green"))
    console.print(Text(f"  SHA-256: {r.sha256}", style="dim"))


@import_app.command("nmap")
def import_nmap(file: Path = typer.Argument(..., help=_("Nmap XML çıktısı (-oX)"))) -> None:
    """Platform dışında çalıştırılmış bir Nmap taramasını içe aktar."""
    from orbis.cli.commands.scan import outcome_json, print_outcome  # noqa: PLC0415

    outcome = STATE.app.scans.import_file("nmap", file)
    if STATE.json:
        emit_json(outcome_json(outcome))
        return
    console.print(Text(_("İçe aktarıldı (origin=import; komut satırı bilinmiyor)."), style="dim"))
    print_outcome(outcome)


@config_app.command("get")
def config_get(key: str) -> None:
    value = STATE.app.config.get(key)
    if STATE.json:
        emit_json({key: value})
        return
    console.print(safe(value if value is not None else _("(tanımlı değil)")))


@config_app.command("set")
def config_set(key: str, value: str) -> None:
    STATE.app.config.set(key, value)
    console.print(Text(f"✔ {key} = {value}", style="green"))


@config_app.command("list")
def config_list() -> None:
    items = STATE.app.config.items()
    if STATE.json:
        emit_json(items)
        return
    if not items:
        console.print(_("Yapılandırma boş ({path}).").format(path=STATE.app.config.path))
        return
    for k, v in items.items():
        console.print(Text(f"{k} = ").append_text(safe(v)))


@plugin_app.command("list")
def plugin_list() -> None:
    """Kayıtlı ve reddedilen plugin'ler."""
    reg = STATE.app.plugins
    rows = [*reg.plugins.values(), *reg.rejected]
    if STATE.json:
        emit_json(
            [
                {
                    "id": p.id,
                    "source": p.source,
                    "trust": p.trust.value,
                    "version": p.manifest.version if p.manifest else None,
                    "ok": p.ok,
                    "error": p.error,
                    "warnings": p.warnings,
                }
                for p in rows
            ]
        )
        return
    t = Table(header_style="bold")
    for c in ("ID", _("Sürüm"), _("Kaynak"), _("Güven"), _("Durum")):
        t.add_column(c)
    for p in rows:
        status = Text("✔", style="green") if p.ok else safe(f"✖ {p.error}", "red")
        t.add_row(p.id, p.manifest.version if p.manifest else "—", p.source, p.trust.value, status)
    console.print(t)
    for p in rows:
        for w in p.warnings:
            console.print(Text(f"⚠ {p.id}: {w}", style="yellow"))
