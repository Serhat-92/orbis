from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console
from orbis.cli.state import STATE, emit_json
from orbis.cli.terms import ensure_terms_accepted
from orbis.i18n import _, pgettext
from orbis.localtime import when

app = typer.Typer(help=_("Workspace yönetimi."), no_args_is_help=True)


def init_command(
    name: str = typer.Argument(..., help=_("Workspace adı (a-z, 0-9, . _ -)")),
    advanced: bool = typer.Option(False, "--advanced", help=_("Advanced Mode ile başlat")),
    accept_terms: bool = typer.Option(
        False, "--accept-terms", help=_("Yetkili kullanım beyanını etkileşimsiz kabul et")
    ),
) -> None:
    """Yeni bir workspace oluştur ve aktif yap."""
    ensure_terms_accepted(accept_terms)
    layout = STATE.app.workspaces.init(name, mode="advanced" if advanced else "beginner")
    console.print(Text(_("✔ Workspace oluşturuldu: {name}").format(name=name), style="green"))
    console.print(Text(_("  Konum: {path}").format(path=layout.root), style="dim"))
    console.print(Text(_("  Sonraki adım: orbis scope add <hedef>"), style="dim"))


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
        console.print(_("Henüz workspace yok. `orbis init <ad>` ile oluşturun."))
        return
    for n in names:
        console.print(
            Text(f"{'●' if n == active else ' '} {n}", style="bold" if n == active else "")
        )


@app.command("use")
def use_cmd(name: str = typer.Argument(..., help=_("Workspace adı"))) -> None:
    """Aktif workspace'i seç."""
    STATE.app.workspaces.use(name)
    console.print(Text(_("✔ Aktif workspace: {name}").format(name=name), style="green"))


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
    t.add_row(_("Ad"), Text(info.name))
    t.add_row(_("Konum"), Text(str(info.root)))
    t.add_row(_("Mod"), Text(info.mode))
    t.add_row(_("Oluşturulma"), Text(when(info.created_at)))
    t.add_row(_("Şema sürümü"), Text(str(info.schema_version)))
    t.add_row(_("Kapsam kuralı"), Text(str(len(sf.rules))))
    t.add_row(pgettext("sayı", "Tarama"), Text(str(len(scans))))
    t.add_row(_("Host"), Text(str(len(hosts))))
    t.add_row(_("Servis"), Text(str(sum(len(h.services) for h in hosts))))
    console.print(t)


@app.command("rebuild")
def rebuild_cmd() -> None:
    """Türetilmiş her şeyi tüm gözlemlerden yeniden hesapla (envanter, kapsam, çelişki, bulgu).

    Taramalardan sonra türetme artımlıdır; bu komut tam yeniden değerlendirmedir. Kararlar
    (bulgu durumları, birleştirmeler, çözümler, öneri kararları) korunur. Ağ kullanmaz.
    """
    stats = STATE.app.scans.rebuild()
    if STATE.json:
        emit_json(stats)
        return
    console.print(
        Text(
            _(
                "Yeniden hesaplandı: {hosts} host, {services} servis, {findings} bulgu güncellendi."
            ).format(
                hosts=stats.get("hosts_updated", 0) + stats.get("hosts_created", 0),
                services=stats.get("services_updated", 0) + stats.get("services_created", 0),
                findings=stats.get("findings_updated", 0) + stats.get("findings_created", 0),
            )
        )
    )
