"""İlk çalıştırmada tek seferlik yetkili kullanım beyanı (spec 13.4)."""

from __future__ import annotations

import sys

import typer
from rich.panel import Panel

from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console
from orbis.core.models.ids import utcnow
from orbis.i18n import _
from orbis.workspace.layout import config_root

NOTICE = _(
    "orbis yalnızca [bold]yetkili[/bold] hedeflerde (kendi sistemleriniz, yazılı izinli "
    "testler, laboratuvar ve CTF ortamları) kullanılmalıdır.\n"
    "Kapsam yöneticisi bir korkuluktur; yasal izin belgesi değildir. Yetkisiz tarama "
    "birçok ülkede (Türkiye'de TCK md. 243-245) suçtur."
)


def ensure_terms_accepted(accept: bool = False) -> None:
    marker = config_root() / "terms_accepted"
    if marker.is_file():
        return
    console.print(Panel(NOTICE, title=_("Sorumlu kullanım"), border_style="yellow"))
    if not accept:
        if not sys.stdin.isatty():
            console.print(_("Etkileşimsiz ortam: --accept-terms ile kabul edin."))
            raise typer.Exit(ExitCode.USAGE)
        if not typer.confirm(
            _("Yalnızca yetkili hedeflerde kullanacağımı beyan ediyorum"), default=False
        ):
            raise typer.Exit(ExitCode.CANCELLED)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(utcnow().isoformat(), encoding="utf-8")
