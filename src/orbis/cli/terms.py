"""İlk çalıştırmada tek seferlik yetkili kullanım beyanı (spec 13.4); işaret core'da."""

from __future__ import annotations

import sys

import typer
from rich.panel import Panel
from rich.text import Text

from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console
from orbis.core import terms
from orbis.i18n import _, translate


def ensure_terms_accepted(accept: bool = False) -> None:
    if terms.accepted():
        return
    notice = Text(translate(terms.NOTICE))
    notice.highlight_words([_("yetkili")], style="bold")
    console.print(Panel(notice, title=_("Sorumlu kullanım"), border_style="yellow"))
    if not accept:
        if not sys.stdin.isatty():
            console.print(_("Etkileşimsiz ortam: --accept-terms ile kabul edin."))
            raise typer.Exit(ExitCode.USAGE)
        if not typer.confirm(translate(terms.DECLARATION), default=False):
            raise typer.Exit(ExitCode.CANCELLED)
    terms.record_acceptance("cli" if not accept else "cli --accept-terms")
