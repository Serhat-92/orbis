"""report, import, config komutları."""

from __future__ import annotations

import shutil
from pathlib import Path

import typer
from rich.text import Text

from orbis.cli.render.console import console, err_console, safe
from orbis.cli.state import STATE, emit_json
from orbis.execution.process import minimal_env
from orbis.i18n import _

report_app = typer.Typer(help=_("Rapor üretimi."), no_args_is_help=True)
import_app = typer.Typer(help=_("Dış tarama içe aktarma."), no_args_is_help=True)
config_app = typer.Typer(help=_("Kullanıcı yapılandırması (config.toml)."), no_args_is_help=True)


@report_app.command("generate")
def report_generate(
    fmt: str = typer.Option("md", "--format", "-f", help=_("md | html | json")),
    name: str | None = typer.Option(
        None, "--name", help=_("Dosya adı (reports/ altında; verilmezse report-<UTC zaman>)")
    ),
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
def config_get(key: str = typer.Argument(..., help=_("Anahtar, ör. ui.language"))) -> None:
    """Bir ayarın değerini göster."""
    value = STATE.app.config.get(key)
    if STATE.json:
        emit_json({key: value})
        return
    console.print(safe(value if value is not None else _("(tanımlı değil)")))


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help=_("Anahtar, ör. ui.language")),
    value: str = typer.Argument(..., help=_("Değer")),
) -> None:
    """Bir ayarı config.toml'a yaz."""
    STATE.app.config.set(key, value)
    console.print(Text(f"✔ {key} = {value}", style="green"))
    if (warning := _tool_warning(key, value)) is not None:
        err_console.print(safe(f"⚠ {warning}", "yellow"))


def _tool_warning(key: str, value: str) -> str | None:
    """``tools.<araç>.…`` değeri işe yaramayacaksa nedeni; ayar yine de yazılır (araç sonradan
    kurulabilir). Araç çalıştırılmaz, yalnızca taramadaki gibi aranır."""
    if not key.startswith("tools."):
        return None
    tool, _sep, setting = key.removeprefix("tools.").rpartition(".")
    plugins = STATE.app.plugins
    known = {*STATE.app.adapters, *(p.id for p in (*plugins.pending, *plugins.rejected))}
    if not tool:  # yalnızca ``tools.nmap``
        tool, setting = setting, ""
    if tool not in known:
        return _("Bilinmeyen araç: {tool}. Bilinenler: {known}").format(
            tool=tool, known=", ".join(sorted(STATE.app.adapters))
        )
    if setting != "executable":
        return _("Bu ayar kullanılmıyor: {key}. Araç yolu için: tools.{tool}.executable").format(
            key=key, tool=tool
        )
    if "/" in value and not Path(value).is_absolute():
        return _(
            "Göreli yol taramada bulunamaz (araç, taramanın klasöründe başlatılır); "
            "tam yolu verin: {value}"
        ).format(value=value)
    if shutil.which(value, path=minimal_env()["PATH"]) is None:
        return _(
            "Çalıştırılabilir dosya bulunamadı: {value}. Ayar yazıldı, ama {tool} bu haliyle "
            "çalışmaz. Denetlemek için: orbis doctor"
        ).format(value=value, tool=tool)
    return None


@config_app.command("list")
def config_list() -> None:
    """Tüm ayarları listele."""
    items = STATE.app.config.items()
    if STATE.json:
        emit_json(items)
        return
    if not items:
        console.print(_("Yapılandırma boş ({path}).").format(path=STATE.app.config.path))
        return
    for k, v in items.items():
        console.print(Text(f"{k} = ").append_text(safe(v)))
