"""``orbis diff``: kapsam farkında tarama karşılaştırması (spec 9.6)."""

from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.exceptions import InputError
from orbis.i18n import _
from orbis.intelligence.diff import (
    SUMMARY_WORDS,
    DiffResult,
    DiffStatus,
    EntityKind,
    entity_label,
)

STATUS_STYLE = {
    DiffStatus.NEW: "bold green",
    DiffStatus.NEW_FIRST_COVERAGE: "green",
    DiffStatus.CHANGED: "yellow",
    DiffStatus.REMOVED: "bold red",
    DiffStatus.UNVERIFIED: "magenta",
    DiffStatus.UNCHANGED: "dim",
}


def _ids(value: str) -> list[str]:
    ids = [v.strip() for v in value.split(",") if v.strip()]
    if not ids:
        raise typer.BadParameter(_("Tarama kimliği boş olamaz."))
    return ids


def _json(result: DiffResult, entries: list[object]) -> dict[str, object]:
    return {
        "old": result.old_label,
        "new": result.new_label,
        "coverage": [{"check": c, "where": w} for c, w in result.coverage_summary],
        "summary": {s.value: n for s, n in result.counts().items()},
        "entries": entries,
    }


def diff_command(
    old: str | None = typer.Argument(None, help=_("Eski tarama(lar): 0001 veya 0001,0002")),
    new: str | None = typer.Argument(None, help=_("Yeni tarama(lar)")),
    last: int | None = typer.Option(
        None,
        "--last",
        help=_("Son iki çalışma: her araç+hedef için en son tarama ile bir öncekini"),
    ),
    tool: str | None = typer.Option(None, "--tool", help=_("--last ile: yalnızca bu araç")),
    kind: list[EntityKind] = typer.Option(
        [], "--type", help=_("Yalnızca bu varlık türleri (birden çok verilebilir)")
    ),
    changes_only: bool = typer.Option(
        False, "--changes-only", help=_("UNCHANGED satırlarını gizle")
    ),
) -> None:
    """İki çalışmayı kapsam farkında karşılaştır (Yeni / Değişti / Kaldırıldı / Doğrulanamadı)."""
    svc = STATE.app.diffs
    if last is not None:
        if old or new:
            raise InputError(_("--last ile tarama kimlikleri birlikte verilemez."))
        if last != 2:
            raise InputError(_("--last şimdilik yalnızca 2 olabilir (son iki çalışma)."))
        old_ids, new_ids = svc.last_runs(tool)
    elif old and new:
        old_ids, new_ids = _ids(old), _ids(new)
    else:
        raise InputError(
            _("Karşılaştırılacak taramaları verin."),
            fix=_("orbis diff 0001 0004  veya  orbis diff --last 2 --tool nmap"),
        )

    result = svc.compare(old_ids, new_ids)
    wanted = set(kind) if kind else set(EntityKind)
    entries = [
        e
        for e in result.entries
        if e.kind in wanted and not (changes_only and e.status is DiffStatus.UNCHANGED)
    ]

    if STATE.json:
        emit_json(
            _json(
                result,
                [
                    {
                        "status": e.status.value,
                        "kind": e.kind.value,
                        "key": e.key,
                        "detail": e.detail,
                        "old": e.old,
                        "new": e.new,
                    }
                    for e in entries
                ],
            )
        )
        return

    console.print(
        Text(
            _("Karşılaştırma: tarama {old_label} → {new_label}").format(
                old_label=result.old_label, new_label=result.new_label
            ),
            style="bold",
        )
    )
    if result.coverage_summary:
        cov = ", ".join(f"{c} ({w})" for c, w in result.coverage_summary)
        console.print(Text(_("Kapsanan kontroller: {cov}").format(cov=cov), style="dim"))
    else:
        console.print(
            Text(_("Kapsanan kontroller: yok — kaldırılma yargısı verilemez."), style="dim")
        )

    table = Table(header_style="bold", box=None, padding=(0, 2))
    table.add_column(_("STATÜ"))
    table.add_column("VARLIK")
    table.add_column("AYRINTI")
    for e in entries:
        table.add_row(
            Text(e.status.value, style=STATUS_STYLE[e.status]),
            safe(entity_label(e.kind, e.key)),
            safe(e.detail),
        )
    if entries:
        console.print(table)
    else:
        console.print(_("Gösterilecek fark yok."))

    counts = result.counts()
    parts = [f"{counts[s]} {SUMMARY_WORDS[s]}" for s in DiffStatus if counts[s]]
    console.print(Text(_("Özet: ") + (", ".join(parts) if parts else _("fark yok"))))
    if counts[DiffStatus.UNVERIFIED]:
        console.print(
            Text(
                _(
                    "Doğrulanamadı: yeni çalışma bu varlıkları tamamlanmış olarak kapsamadı "
                    "(dar port aralığı, farklı wordlist, zaman aşımı veya erişilemeyen host)."
                ),
                style="dim",
            )
        )
