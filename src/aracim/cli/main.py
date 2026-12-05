"""aracim CLI giriş noktası (Typer)."""

from __future__ import annotations

import sys

import typer

from aracim import __version__
from aracim.cli.commands import assets, extras, misc, scan, scope, suggest, workspace
from aracim.cli.render.console import err_console, print_error
from aracim.cli.state import STATE
from aracim.core.exceptions import AracimError
from aracim.execution.process import is_root

app = typer.Typer(
    name="aracim",
    help="Modüler siber güvenlik keşif ve orkestrasyon platformu — yalnızca yetkili hedefler için.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    rich_markup_mode=None,
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"aracim {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    workspace_: str | None = typer.Option(
        None, "--workspace", "-w", help="Bu komut için workspace"
    ),
    i_know: bool = typer.Option(
        False, "--i-know-what-i-am-doing", help="Root olarak çalışmaya izin ver (önerilmez)"
    ),
    version: bool = typer.Option(False, "--version", callback=_version, is_eager=True),
    json_out: bool = typer.Option(False, "--json", help="Makine tarafından okunur JSON çıktısı"),
) -> None:
    if is_root() and not i_know:
        err_console.print(
            "✖ E4003  aracim root olarak çalıştırılmamalı (T11). "
            "Yalnızca gereken araç süreci yükseltilmelidir.\n"
            "  Zorunluysa: --i-know-what-i-am-doing"
        )
        raise typer.Exit(2)
    STATE.workspace = workspace_
    STATE.json = json_out


app.command("init")(workspace.init_command)
app.command("history")(misc.history_command)
app.command("doctor")(misc.doctor_command)
app.add_typer(workspace.app, name="workspace")
app.add_typer(scope.app, name="scope")
app.add_typer(scan.app, name="scan")
app.add_typer(assets.app, name="assets")
app.add_typer(misc.kb_app, name="kb")
app.add_typer(suggest.app, name="suggest")
app.add_typer(extras.report_app, name="report")
app.add_typer(extras.import_app, name="import")
app.add_typer(extras.config_app, name="config")
app.add_typer(extras.plugin_app, name="plugin")


def run() -> None:
    try:
        app()
    except AracimError as exc:
        print_error(exc)
        sys.exit(1)
    finally:
        if STATE._app is not None:
            STATE._app.close()


if __name__ == "__main__":
    run()
