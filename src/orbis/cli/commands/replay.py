"""``orbis replay``: saklanan ham çıktıyı hedefe dokunmadan yeniden ayrıştır (spec 5.9, Faz 7).

orbis replay <tarama> [--parser nmap_xml@2]   # = orbis replay run …
orbis replay diff <tarama> [<replay>]
orbis replay apply <tarama> <replay> [--yes]
orbis replay list [<tarama>]
"""

from __future__ import annotations

from typing import Any

import typer
from rich.table import Table
from rich.text import Text
from typer.core import TyperGroup

from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.exceptions import InputError
from orbis.core.services.replay import Change, ReplayDiff, ReplayView
from orbis.i18n import _


class _DefaultRun(TyperGroup):
    """``orbis replay 0001`` → ``orbis replay run 0001`` (alt komut adı değilse)."""

    def resolve_command(self, ctx: Any, args: list[str]) -> Any:
        if args and args[0] not in self.commands and not args[0].startswith("-"):
            args = ["run", *args]
        return super().resolve_command(ctx, args)


app = typer.Typer(
    cls=_DefaultRun,
    help=_("Ham çıktıyı hedefe dokunmadan yeniden ayrıştır (replay)."),
    no_args_is_help=True,
)


def _view_json(v: ReplayView) -> dict[str, Any]:
    return {
        "replay": v.short_id,
        "scan": v.scan,
        "parser": v.parser_id,
        "previous_parser": v.previous_parser_id,
        "evidence": v.evidence_path,
        "parse_status": v.parse_status,
        "observations": v.observations,
        "warnings": v.warnings,
        "state": v.state,
        "created_at": v.created_at,
        "applied_at": v.applied_at,
    }


@app.command("run")
def run_cmd(
    scan: str = typer.Argument(..., help=_("Tarama kimliği, ör. 0001")),
    parser: str | None = typer.Option(
        None, "--parser", help=_("Parser kimliği@sürüm (varsayılan: taramanınki)")
    ),
) -> None:
    """Ham çıktıyı yeniden ayrıştır; yeni gözlemler ayrı saklanır, envanter değişmez."""
    v = STATE.app.replays.run(scan, parser)
    if STATE.json:
        emit_json(_view_json(v))
        return
    console.print(
        safe(
            _("Replay {replay}: tarama {scan}, {old} → {new}, {n} gözlem ({status})").format(
                replay=v.short_id,
                scan=v.scan,
                old=v.previous_parser_id or "—",
                new=v.parser_id,
                n=v.observations,
                status=v.parse_status,
            ),
            "bold",
        )
    )
    for w in v.warnings:
        console.print(safe(f"⚠ {w}", "yellow"))
    console.print(
        Text(
            _("Envanter değişmedi. Karşılaştırma: orbis replay diff {scan} {replay}").format(
                scan=v.scan, replay=v.short_id
            ),
            style="dim",
        )
    )


def _change_json(c: Change) -> dict[str, Any]:
    return {
        "type": c.type,
        "subject_key": c.subject_key,
        "attributes": c.attributes,
        "before": c.before,
        "after": c.after,
    }


def diff_json(d: ReplayDiff) -> dict[str, Any]:
    return {
        "replay": _view_json(d.replay),
        "added": [_change_json(c) for c in d.added],
        "removed": [_change_json(c) for c in d.removed],
        "changed": [_change_json(c) for c in d.changed],
        "unchanged": d.unchanged,
    }


@app.command("diff")
def diff_cmd(
    scan: str = typer.Argument(..., help=_("Tarama kimliği")),
    replay: str | None = typer.Argument(None, help=_("Replay kimliği (varsayılan: en son)")),
) -> None:
    """Etkin gözlemler ile replay gözlemleri: eklenen, kaybolan, değişen (tür + konu anahtarı)."""
    d = STATE.app.replays.diff(scan, replay)
    if STATE.json:
        emit_json(diff_json(d))
        return
    v = d.replay
    console.print(
        safe(
            _("Replay {replay} ({old} → {new}): +{a} −{r} ~{c} ={u}").format(
                replay=v.short_id,
                old=v.previous_parser_id or "—",
                new=v.parser_id,
                a=len(d.added),
                r=len(d.removed),
                c=len(d.changed),
                u=d.unchanged,
            ),
            "bold",
        )
    )
    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in (_("FARK"), _("TÜR"), _("KONU"), _("NİTELİKLER")):
        t.add_column(col)
    marks = {"added": ("+", "green"), "removed": ("−", "red"), "changed": ("~", "yellow")}
    for c in [*d.added, *d.removed, *d.changed]:
        mark, style = marks[c.kind]
        t.add_row(
            Text(mark, style=style),
            safe(c.type),
            safe(c.subject_key),
            safe(", ".join(c.attributes)),
        )
    console.print(t)


@app.command("apply")
def apply_cmd(
    scan: str = typer.Argument(..., help=_("Tarama kimliği")),
    replay: str = typer.Argument(..., help=_("Replay kimliği, ör. P-0001")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Onay sorma")),
) -> None:
    """Replay gözlemlerini etkin yap; envanter yeniden türetilir. Eski gözlemler silinmez."""
    if not yes:
        if STATE.json:
            raise InputError(_("--json ile etkileşimli onay alınamaz."), fix=_("--yes ekleyin."))
        d = STATE.app.replays.diff(scan, replay)
        console.print(
            _(
                "Tarama {scan} gözlemleri replay {replay} ile değiştirilecek: +{a} −{r} ~{c}. "
                "Eski gözlemler silinmez; yalnızca eski gözlemlerde olan varlıklar envanterde "
                "kalır."
            ).format(scan=scan, replay=replay, a=len(d.added), r=len(d.removed), c=len(d.changed))
        )
        if not typer.confirm(_("Uygulansın mı?"), default=False):
            raise typer.Exit(ExitCode.CANCELLED)
    stats = STATE.app.replays.apply(scan, replay)
    if STATE.json:
        emit_json({"scan": scan, "replay": replay, "inventory": stats})
        return
    console.print(safe(_("Replay {replay} uygulandı.").format(replay=replay), "green"))


@app.command("list")
def list_cmd(
    scan: str | None = typer.Argument(None, help=_("Tarama kimliği (boşsa tümü)")),
) -> None:
    """Replay kayıtları."""
    items = STATE.app.replays.list(scan)
    if STATE.json:
        emit_json([_view_json(v) for v in items])
        return
    if not items:
        console.print(_("Henüz replay yok."))
        return
    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in ("REPLAY", _("TARAMA"), "PARSER", _("GÖZLEM"), _("DURUM")):
        t.add_column(col)
    for v in items:
        t.add_row(
            safe(v.short_id),
            safe(v.scan),
            safe(v.parser_id),
            Text(str(v.observations)),
            safe(v.state),
        )
    console.print(t)
