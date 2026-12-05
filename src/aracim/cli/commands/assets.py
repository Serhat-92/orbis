from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from aracim.cli.render.console import console, safe
from aracim.cli.state import STATE

app = typer.Typer(help="Türetilmiş varlık envanteri.", no_args_is_help=True)


@app.command("list")
def list_cmd(
    type_: str = typer.Option("host", "--type", help="host | service"),
) -> None:
    """Varlıkları listele."""
    inv = STATE.app.inventory
    if type_ == "service":
        t = Table(header_style="bold")
        for c in ("Host", "Port", "Durum", "Servis", "Ürün", "Sürüm", "Son görülme"):
            t.add_column(c)
        for s in inv.services():
            t.add_row(
                safe(s.host.ip),
                Text(f"{s.port}/{s.transport}"),
                safe(s.state),
                safe(s.name),
                safe(s.product),
                safe(s.version),
                Text(s.last_seen.strftime("%Y-%m-%d %H:%M")),
            )
        console.print(t)
        return
    if type_ != "host":
        raise typer.BadParameter("--type host veya service olmalı")
    hosts = inv.hosts()
    if not hosts:
        console.print("Envanter boş. `aracim scan services <hedef>` ile başlayın.")
        return
    t = Table(header_style="bold")
    for c in ("Host", "Ad", "Açık servis", "İlk görülme", "Son görülme"):
        t.add_column(c)
    for h in hosts:
        t.add_row(
            safe(h.ip),
            safe(", ".join(h.hostnames or [])),
            Text(str(len(h.services))),
            Text(h.first_seen.strftime("%Y-%m-%d %H:%M")),
            Text(h.last_seen.strftime("%Y-%m-%d %H:%M")),
        )
    console.print(t)


@app.command("show")
def show_cmd(ip: str) -> None:
    """Varlık ağacı ve kaynakları (kanıt zinciri)."""
    view = STATE.app.inventory.show(ip)
    h = view.host
    root = Tree(Text(f"{h.ip}  {', '.join(h.hostnames or [])}", style="bold"))
    root.add(
        Text(f"İlk: {h.first_seen:%Y-%m-%d %H:%M}  Son: {h.last_seen:%Y-%m-%d %H:%M}", style="dim")
    )
    for s in view.services:
        label = Text(f"{s.port}/{s.transport} ")
        label.append_text(safe(s.name or "?", "cyan"))
        prod = " ".join(x for x in (s.product, s.version) if x)
        if prod:
            label.append("  ")
            label.append_text(safe(prod))
        node = root.add(label)
        for src in view.service_sources.get(s.id, []):
            node.add(
                Text(
                    f"kaynak: tarama {src.scan_short_id} · {src.tool_id} · {src.parser_id} · "
                    f"{src.evidence_path or '?'} {src.locator}",
                    style="dim",
                )
            )
    console.print(root)
