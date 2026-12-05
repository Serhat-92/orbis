from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from aracim.cli.render.console import console
from aracim.cli.state import STATE
from aracim.cli.terms import ensure_terms_accepted

app = typer.Typer(help="Workspace yönetimi.", no_args_is_help=True)


def init_command(
    name: str = typer.Argument(..., help="Workspace adı (a-z, 0-9, . _ -)"),
    advanced: bool = typer.Option(False, "--advanced", help="Advanced Mode ile başlat"),
    accept_terms: bool = typer.Option(
        False, "--accept-terms", help="Yetkili kullanım beyanını etkileşimsiz kabul et"
    ),
) -> None:
    """Yeni bir workspace oluştur ve aktif yap."""
    ensure_terms_accepted(accept_terms)
    layout = STATE.app.workspaces.init(name, mode="advanced" if advanced else "beginner")
    console.print(Text(f"✔ Workspace oluşturuldu: {name}", style="green"))
    console.print(Text(f"  Konum: {layout.root}", style="dim"))
    console.print(Text("  Sonraki adım: aracim scope add <hedef>", style="dim"))


@app.command("list")
def list_cmd() -> None:
    """Workspace'leri listele."""
    ws = STATE.app.workspaces
    try:
        active = ws.active().name
    except Exception:
        active = None
    names = ws.list()
    if not names:
        console.print("Henüz workspace yok. `aracim init <ad>` ile oluşturun.")
        return
    for n in names:
        console.print(
            Text(f"{'●' if n == active else ' '} {n}", style="bold" if n == active else "")
        )


@app.command("use")
def use_cmd(name: str) -> None:
    """Aktif workspace'i seç."""
    STATE.app.workspaces.use(name)
    console.print(Text(f"✔ Aktif workspace: {name}", style="green"))


@app.command("info")
def info_cmd() -> None:
    """Aktif workspace özeti."""
    a = STATE.app
    info = a.workspaces.info(a.layout)
    sf = a.scope.load()
    hosts = a.inventory.hosts()
    scans = a.inventory.history(limit=1000)
    t = Table.grid(padding=(0, 2))
    t.add_column(style="dim")
    t.add_column()
    t.add_row("Ad", Text(info.name))
    t.add_row("Konum", Text(str(info.root)))
    t.add_row("Mod", Text(info.mode))
    t.add_row("Oluşturulma", Text(str(info.created_at or "?")))
    t.add_row("Şema sürümü", Text(str(info.schema_version)))
    t.add_row("Kapsam kuralı", Text(str(len(sf.rules))))
    t.add_row("Tarama", Text(str(len(scans))))
    t.add_row("Host", Text(str(len(hosts))))
    t.add_row("Servis", Text(str(sum(len(h.services) for h in hosts))))
    console.print(t)
