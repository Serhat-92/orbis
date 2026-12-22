from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.services.correlation_suggestions import SuggestionView
from orbis.i18n import _, translate
from orbis.intelligence.correlation import describe
from orbis.storage.tables import Finding

app = typer.Typer(help=_("Türetilmiş varlık envanteri."), no_args_is_help=True)


@app.command("list")
def list_cmd(
    type_: str = typer.Option("host", "--type", help=_("host | service | endpoint | technology")),
    limit: int | None = typer.Option(None, "--limit", min=1, help=_("En çok bu kadar kayıt")),
    offset: int = typer.Option(0, "--offset", min=0, help=_("Baştan atlanacak kayıt sayısı")),
) -> None:
    """Varlıkları listele (--limit/--offset ile sayfa sayfa; sıra değişmez)."""
    inv = STATE.app.inventory
    if type_ == "service":
        services = inv.services(limit, offset)
        if STATE.json:
            emit_json(
                [
                    {
                        "host": s.host.ip,
                        "transport": s.transport,
                        "port": s.port,
                        "state": s.state,
                        "name": s.name,
                        "product": s.product,
                        "version": s.version,
                        "tunnel": s.tunnel,
                        "conflicts": s.conflicts or [],
                        "last_seen": s.last_seen,
                    }
                    for s in services
                ]
            )
            return
        t = Table(header_style="bold")
        for c in (
            "Host",
            "Port",
            _("Durum"),
            _("Servis"),
            _("Ürün"),
            _("Sürüm"),
            _("Çelişki"),
            _("Son görülme"),
        ):
            t.add_column(c)
        for s in services:
            t.add_row(
                safe(s.host.ip),
                Text(f"{s.port}/{s.transport}"),
                safe(s.state),
                safe(s.name),
                safe(s.product),
                safe(s.version),
                safe(", ".join(s.conflicts or []) or None, "yellow"),
                Text(s.last_seen.strftime("%Y-%m-%d %H:%M")),
            )
        console.print(t)
        return
    if type_ == "endpoint":
        eps = inv.endpoint_rows(limit, offset)
        if STATE.json:
            emit_json(
                [
                    {
                        "url": e.url,
                        "status_code": e.status_code,
                        "content_length": e.content_length,
                        "title": e.title,
                        "redirect_to": e.redirect_to,
                        "technologies": e.technologies,
                    }
                    for e in eps
                ]
            )
            return
        t = Table(header_style="bold")
        for c in ("URL", _("Durum"), "Boyut", _("Başlık"), _("Yönlendirme")):
            t.add_column(c)
        for e in eps:
            t.add_row(
                safe(e.url),
                safe(e.status_code),
                safe(e.content_length),
                safe(e.title),
                safe(e.redirect_to),
            )
        console.print(t)
        return
    if type_ == "technology":
        techs = inv.technologies(limit, offset)
        if STATE.json:
            emit_json(
                [
                    {
                        "name": x.name,
                        "version": x.version,
                        "category": x.category,
                        "url": x.endpoint.url,
                    }
                    for x in techs
                ]
            )
            return
        t = Table(header_style="bold")
        for c in ("Teknoloji", _("Sürüm"), "Kategori", "URL"):
            t.add_column(c)
        for x in techs:
            t.add_row(safe(x.name), safe(x.version), safe(x.category), safe(x.endpoint.url))
        console.print(t)
        return
    if type_ != "host":
        raise typer.BadParameter(_("--type host, service, endpoint veya technology olmalı"))
    hosts = inv.hosts(limit, offset)
    merged_into, aliases = inv.host_aliases()
    if STATE.json:
        emit_json(
            [
                {
                    "ip": h.ip,
                    "hostnames": h.hostnames,
                    "scope_status": h.scope_status,
                    "merged_into": merged_into.get(h.ip),
                    "aliases": aliases.get(h.ip, []),
                    "services": len(h.services),
                    "first_seen": h.first_seen,
                    "last_seen": h.last_seen,
                }
                for h in hosts
            ]
        )
        return
    if not hosts:
        console.print(_("Envanter boş. `orbis scan services <hedef>` ile başlayın."))
        return
    t = Table(header_style="bold")
    for c in ("Host", _("Ad"), _("Kapsam"), _("Açık servis"), _("İlk görülme"), _("Son görülme")):
        t.add_column(c)
    for h in hosts:
        scope = (
            Text("✔", style="green")
            if h.scope_status == "in_scope"
            else Text(f"? {h.scope_status}", style="yellow")
        )
        ip = safe(h.ip)
        if h.ip in merged_into:
            ip.append_text(safe(f" → {merged_into[h.ip]}", "dim"))
        t.add_row(
            ip,
            safe(", ".join(h.hostnames or [])),
            scope,
            Text(str(len(h.services))),
            Text(h.first_seen.strftime("%Y-%m-%d %H:%M")),
            Text(h.last_seen.strftime("%Y-%m-%d %H:%M")),
        )
    console.print(t)


def _finding_label(f: Finding) -> Text:
    label = Text("◆ ", style="magenta")
    label.append(f"{f.short_id} ")
    label.append_text(safe(f.severity))
    label.append(" · ")
    label.append_text(safe(translate(f.title)))
    label.append_text(safe(f"  ({f.confidence}, {f.status})", "dim"))
    return label


@app.command("show")
def show_cmd(ip: str = typer.Argument(..., help=_("IP adresi"))) -> None:
    """Varlık ağacı ve kaynakları (kanıt zinciri)."""
    view = STATE.app.inventory.show(ip)
    h = view.host
    ep_findings = STATE.app.findings.for_endpoints(
        [ep.id for eps in view.endpoints.values() for ep in eps]
    )
    svc_findings = STATE.app.findings.for_services([s.id for s in view.services])
    root = Tree(Text(f"{h.ip}  {', '.join(h.hostnames or [])}", style="bold"))
    root.add(
        Text(
            _("İlk: {first_seen:%Y-%m-%d %H:%M}  Son: {last_seen:%Y-%m-%d %H:%M}").format(
                first_seen=h.first_seen, last_seen=h.last_seen
            ),
            style="dim",
        )
    )
    if view.merged_into:
        note = Text(_("birleştirildi → "), style="yellow")
        note.append_text(safe(view.merged_into, "bold"))
        note.append(_("  (ayırmak için: orbis assets unmerge {ip})").format(ip=h.ip), style="dim")
        root.add(note)
    if view.aliases:
        note = Text(_("aynı varlık: "), style="yellow")
        note.append_text(safe(", ".join(view.aliases)))
        note.append(_("  (kapsam durumları ayrı)"), style="dim")
        root.add(note)
    for s in view.services:
        label = Text(f"{s.port}/{s.transport} ")
        label.append_text(safe(s.name or "?", "cyan"))
        prod = " ".join(x for x in (s.product, s.version) if x)
        if prod:
            label.append("  ")
            label.append_text(safe(prod))
        node = root.add(label)
        for f in svc_findings.get(s.id, []):
            node.add(_finding_label(f))
        for conflict in view.conflicts.get(s.id, []):
            node.add(safe(_("⚠ çelişki · {v0}").format(v0=describe(conflict)), "yellow"))
        for ep in view.endpoints.get(s.id, []):
            ep_label = Text(f"{ep.status_code or '?'} ")
            ep_label.append_text(safe(ep.path))
            if ep.title:
                ep_label.append("  ")
                ep_label.append_text(safe(ep.title, "dim"))
            techs = ", ".join(
                f"{t.name} {t.version}" if t.version else t.name for t in ep.technologies
            )
            if techs:
                ep_label.append("  [")
                ep_label.append_text(safe(techs, "magenta"))
                ep_label.append("]")
            ep_node = node.add(ep_label)
            for f in ep_findings.get(ep.id, []):
                ep_node.add(_finding_label(f))
        grouped: dict[tuple[str, str, str, str], list[str]] = {}
        for src in view.service_sources.get(s.id, []):
            key = (src.scan_short_id, src.tool_id, src.parser_id, src.evidence_path or "?")
            grouped.setdefault(key, []).append(src.locator)
        for (scan_id, tool, parser, evidence), locators in grouped.items():
            where = locators[0] if len(locators) == 1 else _("{n} kayıt").format(n=len(locators))
            node.add(
                Text(
                    _("kaynak: tarama {scan_id} · {tool} · {parser} · {evidence} ({where})").format(
                        scan_id=scan_id, tool=tool, parser=parser, evidence=evidence, where=where
                    ),
                    style="dim",
                )
            )
    console.print(root)


@app.command("resolve")
def resolve_cmd(
    service: str = typer.Argument(..., help=_("Servis: 192.0.2.10:tcp/80 veya 192.0.2.10:80")),
    attr: str = typer.Option(..., "--attr", help=_("state | product | version")),
    value: str | None = typer.Option(None, "--value", help=_("Gözlenmiş değerlerden biri")),
    note: str = typer.Option("", "--note", help=_("Neden bu değer (denetim günlüğüne yazılır)")),
    clear: bool = typer.Option(
        False, "--clear", help=_("Çözümü kaldır; güvenilirlik tablosu geçerli")
    ),
) -> None:
    """Çelişkili bir niteliğin öncelikli değerini seç (gözlemler silinmez)."""
    cur = STATE.app.curation
    if clear == (value is not None):
        raise typer.BadParameter(
            _("--value veya --clear seçeneklerinden tam olarak biri verilmeli")
        )
    out = (
        cur.clear_resolution(service, attr)
        if clear
        else cur.resolve(service, attr, value or "", note)
    )
    if STATE.json:
        emit_json({"service": out.service, "attribute": out.attribute, "value": out.value})
        return
    if out.value is None:
        console.print(
            safe(
                _("{service} {attribute}: çözüm kaldırıldı, güvenilirlik tablosu geçerli.").format(
                    service=out.service, attribute=out.attribute
                )
            )
        )
    else:
        msg = safe(f"{out.service} {out.attribute} → ")
        msg.append_text(safe(out.value, "bold"))
        msg.append(_(" (kullanıcı çözümü; alternatifler korunur)"))
        console.print(msg)


@app.command("merge")
def merge_cmd(
    canonical: str = typer.Argument(..., help=_("Kanonik kayıt (IP veya ad)")),
    alias: str = typer.Argument(..., help=_("Kanonik kayda bağlanacak kayıt")),
    note: str = typer.Option("", "--note", help=_("Karara eklenecek not")),
) -> None:
    """İki kaydı aynı varlık olarak bağla. Geri alınabilir; kapsamı genişletmez."""
    out = STATE.app.curation.merge(canonical, alias, note)
    if STATE.json:
        emit_json({"type": out.entity_type, "canonical": out.canonical, "alias": out.alias})
        return
    msg = safe(out.alias)
    msg.append(" → ")
    msg.append_text(safe(out.canonical, "bold"))
    msg.append(_(" birleştirildi. Kapsam durumları ayrı kalır. Geri almak için: "))
    msg.append_text(safe(_("orbis assets unmerge {alias}").format(alias=out.alias)))
    console.print(msg)


@app.command("unmerge")
def unmerge_cmd(alias: str = typer.Argument(..., help=_("Ayrılacak takma ad kaydı"))) -> None:
    """Bir birleştirmeyi geri al."""
    out = STATE.app.curation.unmerge(alias)
    if STATE.json:
        emit_json({"type": out.entity_type, "canonical": out.canonical, "alias": out.alias})
        return
    msg = safe(out.alias)
    msg.append(" ")
    msg.append_text(safe(out.canonical))
    msg.append(_(" kaydından ayrıldı."))
    console.print(msg)


# ---------------------------------------------------------------- korelasyon Seviye 3 önerileri
suggestions_app = typer.Typer(
    help=_(
        "Korelasyon Seviye 3: 'bu iki kayıt aynı varlık olabilir' önerileri. Hiçbir zaman "
        "kendiliğinden birleştirmez; kabul = assets merge, ret kalıcıdır."
    ),
    invoke_without_command=True,
)
app.add_typer(suggestions_app, name="suggestions")


def _suggestion_table(rows: list[SuggestionView]) -> Table:
    t = Table(header_style="bold")
    for c in ("ID", "A", "B", _("Güçlü işaretler"), _("Zayıf işaretler"), _("Durum")):
        t.add_column(c)
    for v in rows:
        strong = sorted({x["kind"] for x in v.signals if x.get("strength") == "strong"})
        weak = sorted({x["kind"] for x in v.signals if x.get("strength") == "weak"})
        state = Text(v.state)
        if v.canonical:
            state.append(" → ")
            state.append_text(safe(v.canonical))
        t.add_row(
            safe(v.short_id),
            safe(v.a),
            safe(v.b),
            safe(", ".join(strong)),
            safe(", ".join(weak) or "—"),
            state,
        )
    return t


@suggestions_app.callback()
def suggestions_cmd(
    ctx: typer.Context,
    state: str = typer.Option(
        "open", "--state", help=_("open | accepted | rejected | all (varsayılan: open)")
    ),
) -> None:
    """Önerileri listele (saklanan gözlemlerden yeniden hesaplanır; ağa dokunmaz)."""
    if ctx.invoked_subcommand is not None:
        return
    if state not in ("open", "accepted", "rejected", "all"):
        raise typer.BadParameter(_("--state open, accepted, rejected ya da all olmalı"))
    rows = STATE.app.correlation_suggestions.list(None if state == "all" else state)
    if STATE.json:
        emit_json([v.as_dict() for v in rows])
        return
    if not rows:
        console.print(
            _(
                "Öneri yok. Öneriler yalnızca Seviye 3 işaretleri olan (httpx_jsonl@2 ile yeniden "
                "taranmış) kayıtlar için ve en az iki bağımsız güçlü işaret eşleşince çıkar."
            )
        )
        return
    console.print(_suggestion_table(rows))
    if any(v.state == "open" for v in rows):
        console.print(
            _(
                "Kendiliğinden birleştirme yapılmaz. Karar: orbis assets suggestions accept <ID> "
                "[--canonical <kayıt>] | reject <ID>"
            )
        )


@suggestions_app.command("accept")
def suggestion_accept_cmd(
    short_id: str = typer.Argument(..., help=_("Öneri kimliği (S-0001)")),
    canonical: str | None = typer.Option(
        None, "--canonical", help=_("Kanonik kayıt (varsayılan: öneride A)")
    ),
    note: str = typer.Option("", "--note", help=_("Karara eklenecek not")),
) -> None:
    """Öneriyi kabul et: iki kaydı birleştirir (assets merge); geri almak: assets unmerge."""
    v = STATE.app.correlation_suggestions.accept(short_id, canonical, note)
    if STATE.json:
        emit_json(v.as_dict())
        return
    alias = v.b if v.canonical == v.a else v.a
    msg = safe(v.short_id, "bold")
    msg.append(_(" kabul edildi: "))
    msg.append_text(safe(alias))
    msg.append(" → ")
    msg.append_text(safe(v.canonical or "", "bold"))
    msg.append(_(" birleştirildi. Kapsam durumları ayrı kalır. Geri almak için: "))
    msg.append_text(safe(_("orbis assets unmerge {alias}").format(alias=alias)))
    console.print(msg)


@suggestions_app.command("reject")
def suggestion_reject_cmd(
    short_id: str = typer.Argument(..., help=_("Öneri kimliği (S-0001)")),
    note: str = typer.Option("", "--note", help=_("Karara eklenecek not")),
) -> None:
    """Öneriyi reddet: karar kaydedilir, aynı çift bir daha önerilmez."""
    v = STATE.app.correlation_suggestions.reject(short_id, note)
    if STATE.json:
        emit_json(v.as_dict())
        return
    msg = safe(v.short_id, "bold")
    msg.append(_(" reddedildi; bu çift bir daha önerilmez."))
    console.print(msg)
