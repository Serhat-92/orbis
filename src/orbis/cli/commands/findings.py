from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.services.findings import normalize_finding_id
from orbis.i18n import _, translate
from orbis.intelligence.findings import STATUSES
from orbis.reporting.markdown import shorten_command
from orbis.security.redaction import redact_argv
from orbis.storage.tables import Finding

app = typer.Typer(help=_("Bulgular ve durum yaşam döngüsü."), no_args_is_help=True)

SEVERITY_STYLE = {
    "critical": "bold red",
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "info": "dim",
}


def _as_dict(f: Finding) -> dict[str, object]:
    return {
        "id": f.short_id,
        "type": f.type,
        "rule": f.source_id,
        "title": f.title,
        "severity": f.severity,
        "confidence": f.confidence,
        "status": f.status,
        "location": f.location,
        "fingerprint": f.fingerprint,
        "first_seen": f.first_seen,
        "last_seen": f.last_seen,
    }


@app.command("list")
def list_cmd(
    status: str | None = typer.Option(None, "--status", help=" | ".join(STATUSES)),
    severity: str | None = typer.Option(None, "--severity", help=_("info | low | … | critical")),
    limit: int | None = typer.Option(None, "--limit", min=1, help=_("En çok bu kadar kayıt")),
    offset: int = typer.Option(0, "--offset", min=0, help=_("Baştan atlanacak kayıt sayısı")),
) -> None:
    """Bulguları listele (--limit/--offset ile sayfa sayfa; sıra değişmez)."""
    items = STATE.app.findings.query(status, severity, limit, offset)
    if STATE.json:
        emit_json([_as_dict(f) for f in items])
        return
    if not items:
        console.print(_("Bulgu yok."))
        return
    t = Table(header_style="bold")
    for c in ("#", _("Önem"), _("Başlık"), _("Konum"), _("Güven"), _("Durum"), _("Son görülme")):
        t.add_column(c)
    for f in items:
        t.add_row(
            Text(f.short_id),
            safe(f.severity, SEVERITY_STYLE.get(f.severity)),
            safe(translate(f.title)),
            safe(f.location),
            safe(f.confidence),
            safe(f.status),
            Text(f.last_seen.strftime("%Y-%m-%d %H:%M")),
        )
    console.print(t)


@app.command("show")
def show_cmd(finding_id: str = typer.Argument(..., help=_("Örnek: F-0001"))) -> None:
    """Bulgu ayrıntısı, kanıt zinciri ve durum geçmişi."""
    view = STATE.app.findings.show(finding_id)
    f = view.finding
    root_dir = str(STATE.app.layout.root.resolve())
    if STATE.json:
        data = _as_dict(f)
        data["description"] = f.description
        data["sources"] = [
            {
                "tool": s.tool,
                "scan": s.scan_short_id,
                "parser": s.parser_id,
                "evidence": s.evidence_path,
                "locator": s.locator,
            }
            for s in view.sources
        ]
        data["changes"] = [
            {
                "from": c.old_status,
                "to": c.new_status,
                "actor": c.actor,
                "note": c.note,
                "at": c.created_at,
            }
            for c in view.changes
        ]
        emit_json(data)
        return
    title = Text(f"{f.short_id} · ")
    title.append_text(safe(f.severity, SEVERITY_STYLE.get(f.severity)))
    title.append(" · ")
    title.append_text(safe(translate(f.title), "bold"))
    root = Tree(title)
    root.add(safe(_("Konum: {location}").format(location=f.location)))
    root.add(
        safe(
            _("Güven: {confidence} ({v1})   Durum: {status}").format(
                confidence=f.confidence, v1=", ".join(view.tools), status=f.status
            )
        )
    )
    root.add(
        Text(
            _("İlk: {first_seen:%Y-%m-%d %H:%M}  Son: {last_seen:%Y-%m-%d %H:%M}").format(
                first_seen=f.first_seen, last_seen=f.last_seen
            ),
            "dim",
        )
    )
    if view.seen_after_resolution:
        root.add(Text(_("⚠ resolved işaretlendikten sonra yeniden görüldü"), style="yellow"))
    if f.description:
        root.add(safe(translate(f.description.strip()), "dim"))
    src = root.add(Text(_("Kanıt")))
    for s in view.sources:
        node = src.add(
            safe(
                _("tarama {scan_short_id} · {tool} · {v2} ({locator})").format(
                    scan_short_id=s.scan_short_id,
                    tool=s.tool,
                    v2=s.evidence_path or "?",
                    locator=s.locator,
                )
            )
        )
        if s.argv:
            cmd = shorten_command(redact_argv(s.argv), root_dir)
            node.add(safe(cmd, "dim"))
    if view.changes:
        hist = root.add(Text(_("Durum geçmişi")))
        for c in view.changes:
            line = f"{c.created_at:%Y-%m-%d %H:%M} {c.old_status} → {c.new_status} · {c.actor}"
            if c.note:
                line += f" · {c.note}"
            hist.add(safe(line))
    console.print(root)


@app.command("status")
def status_cmd(
    finding_id: str = typer.Argument(..., help=_("Örnek: F-0001")),
    new: str = typer.Argument(..., help=" | ".join(STATUSES)),
    note: str = typer.Option(
        "", "--note", help=_("Gerekçe (false_positive/accepted_risk için zorunlu)")
    ),
) -> None:
    """Bulgunun durumunu değiştir (kayıt altına alınır ve denetlenir)."""
    change = STATE.app.findings.set_status(finding_id, new, note)
    if STATE.json:
        emit_json({"from": change.old_status, "to": change.new_status, "actor": change.actor})
        return
    sid = normalize_finding_id(finding_id)
    console.print(safe(f"{sid}: {change.old_status} → {change.new_status} ({change.actor})"))
