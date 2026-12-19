"""orbis CLI giriş noktası (Typer)."""

from __future__ import annotations

import inspect
import os
import sys

import typer

from orbis import __version__
from orbis.cli.commands import (
    assets,
    diff,
    extras,
    findings,
    misc,
    plugin,
    replay,
    scan,
    scope,
    suggest,
    tui,
    workflow,
    workspace,
)
from orbis.cli.exit_codes import ExitCode, for_error
from orbis.cli.render.console import err_console, print_error, set_color, set_quiet
from orbis.cli.state import STATE
from orbis.core.exceptions import OrbisError
from orbis.execution.process import is_root
from orbis.i18n import _, translate

app = typer.Typer(
    name="orbis",
    help=_(
        "Modüler siber güvenlik keşif ve orkestrasyon platformu — yalnızca yetkili hedefler için."
    ),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    rich_markup_mode=None,
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"orbis {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    workspace_: str | None = typer.Option(
        None, "--workspace", "-w", help=_("Bu komut için workspace")
    ),
    i_know: bool = typer.Option(
        False, "--i-know-what-i-am-doing", help=_("Root olarak çalışmaya izin ver (önerilmez)")
    ),
    version: bool = typer.Option(
        False, "--version", callback=_version, is_eager=True, help=_("Sürümü yaz ve çık")
    ),
    json_out: bool = typer.Option(False, "--json", help=_("Makine tarafından okunur JSON çıktısı")),
    quiet: bool = typer.Option(
        False, "--quiet", "-q", help=_("Yalnızca hata ve sonuç (çıkış kodu, --json çıktısı)")
    ),
    no_color: bool = typer.Option(False, "--no-color", help=_("Renksiz çıktı (NO_COLOR ile aynı)")),
) -> None:
    # Her çağrıda yeniden ayarlanır (aynı süreçte birden çok komut: testler, ileride TUI).
    set_color(not no_color and not os.environ.get("NO_COLOR"))
    set_quiet(quiet)
    if is_root() and not i_know:
        err_console.print(
            _(
                "✖ E4003  orbis root olarak çalıştırılmamalı (T11). "
                "Yalnızca gereken araç süreci yükseltilmelidir.\n"
                "  Zorunluysa: --i-know-what-i-am-doing"
            )
        )
        raise typer.Exit(ExitCode.USAGE)
    STATE.workspace = workspace_
    STATE.json = json_out


app.command("init")(workspace.init_command)
app.command("history")(misc.history_command)
app.command("doctor")(misc.doctor_command)
app.command("diff")(diff.diff_command)
app.command("tui")(tui.tui_command)
app.add_typer(workspace.app, name="workspace")
app.add_typer(scope.app, name="scope")
app.add_typer(scan.app, name="scan")
app.add_typer(assets.app, name="assets")
app.add_typer(findings.app, name="findings")
app.add_typer(workflow.app, name="workflow")
app.add_typer(misc.kb_app, name="kb")
app.add_typer(suggest.app, name="suggest")
app.add_typer(extras.report_app, name="report")
app.add_typer(extras.import_app, name="import")
app.add_typer(extras.config_app, name="config")
app.add_typer(plugin.app, name="plugin")
app.add_typer(replay.app, name="replay")


def _localize_help(t: typer.Typer) -> None:
    """Komut yardımı docstring'den gelir; gettext için kayıt sırasında çevrilir.
    (scripts/i18n.py bu docstring'leri ``inspect.cleandoc`` ile kataloğa çıkarır.)"""
    for info in t.registered_commands:
        doc = info.callback.__doc__ if info.callback else None
        if info.help is None and doc:
            info.help = translate(inspect.cleandoc(doc))
    for group in t.registered_groups:
        if group.typer_instance is not None:
            _localize_help(group.typer_instance)


_localize_help(app)


def _exit_code(value: object) -> int:
    # Typer, Ctrl+C'yi 130'a çevirir; spec 6.3'te kullanıcı iptali 4'tür.
    if isinstance(value, bool) or not isinstance(value, int):
        return ExitCode.OK
    return ExitCode.CANCELLED if value == 130 else value


def run() -> None:
    """Çıkış kodları spec 6.3'e göre (bkz. ``orbis.cli.exit_codes``)."""
    code: int = ExitCode.OK
    try:
        code = _exit_code(app(standalone_mode=False))
    except OrbisError as exc:
        print_error(exc)
        code = for_error(exc)
    except typer.Exit as exc:
        code = _exit_code(exc.exit_code)
    except (typer.Abort, KeyboardInterrupt):
        err_console.print(_("✖ İptal edildi."))
        code = ExitCode.CANCELLED
    except typer.TyperException as exc:  # kullanım hataları (bilinmeyen seçenek …): 2
        show = getattr(exc, "show", None)
        if callable(show):
            show()
        else:
            err_console.print(exc.format_message())
        code = exc.exit_code
    finally:
        if STATE._app is not None:
            STATE._app.close()
    sys.exit(code)


if __name__ == "__main__":
    run()
