"""``orbis diff``: kapsam farkında tarama karşılaştırması (spec 9.6)."""

from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.exceptions import InputError
from orbis.intelligence.diff import DiffResult, DiffStatus, EntityKind

STATUS_STYLE = {
    DiffStatus.NEW: "bold green",
    DiffStatus.NEW_FIRST_COVERAGE: "green",
    DiffStatus.CHANGED: "yellow",
    DiffStatus.REMOVED: "bold red",
    DiffStatus.UNVERIFIED: "magenta",
    DiffStatus.UNCHANGED: "dim",
}
SUMMARY_WORDS = {
    DiffStatus.NEW: "yeni",
    DiffStatus.NEW_FIRST_COVERAGE: "ilk kez kapsanan",
    DiffStatus.CHANGED: "değişen",
    DiffStatus.REMOVED: "kaldırılan",
    DiffStatus.UNVERIFIED: "doğrulanamayan",
    DiffStatus.UNCHANGED: "değişmeyen",
}


def _ids(value: str) -> list[str]:
    ids = [v.strip() for v in value.split(",") if v.strip()]
    if not ids:
        raise typer.BadParameter("Tarama kimliği boş olamaz.")
    return ids


def _entity_label(kind: EntityKind, key: str) -> str:
    if kind is EntityKind.SERVICE:
        host, _, rest = key.rpartition(":")
        return f"{host}  {rest}"
    if kind is EntityKind.TECHNOLOGY:
        url, _, name = key.rpartition("#")
        return f"{url}  [{name}]"
    return key


def _json(result: DiffResult, entries: list[object]) -> dict[str, object]:
    return {
        "old": result.old_label,
        "new": result.new_label,
        "coverage": [{"check": c, "where": w} for c, w in result.coverage_summary],
        "summary": {s.value: n for s, n in result.counts().items()},
        "entries": entries,
    }


def diff_command(
    old: str | None = typer.Argument(None, help="Eski tarama(lar): 0001 veya 0001,0002"),
    new: str | None = typer.Argument(None, help="Yeni tarama(lar)"),
    last: int | None = typer.Option(None, "--last", help="Son N tamamlanmış taramayı karşılaştır"),
    tool: str | None = typer.Option(None, "--tool", help="--last ile: yalnızca bu araç"),
    kind: list[EntityKind] = typer.Option(
        [], "--type", help="Yalnızca bu varlık türleri (birden çok verilebilir)"
    ),
    changes_only: bool = typer.Option(False, "--changes-only", help="UNCHANGED satırlarını gizle"),
) -> None:
    """İki çalışmayı kapsam farkında karşılaştır (Yeni / Değişti / Kaldırıldı / Doğrulanamadı)."""
    svc = STATE.app.diffs
    if last is not None:
        if old or new:
            raise InputError("--last ile tarama kimlikleri birlikte verilemez.")
        if last != 2:
            raise InputError("--last şimdilik yalnızca 2 olabilir (son iki tarama).")
        pair = svc.last_scans(2, tool)
        old_ids, new_ids = [pair[0]], [pair[1]]
    elif old and new:
        old_ids, new_ids = _ids(old), _ids(new)
    else:
        raise InputError(
            "Karşılaştırılacak taramaları verin.",
            fix="orbis diff 0001 0004  veya  orbis diff --last 2 --tool nmap",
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
        Text(f"Karşılaştırma: tarama {result.old_label} → {result.new_label}", style="bold")
    )
    if result.coverage_summary:
        cov = ", ".join(f"{c} ({w})" for c, w in result.coverage_summary)
        console.print(Text(f"Kapsanan kontroller: {cov}", style="dim"))
    else:
        console.print(Text("Kapsanan kontroller: yok — kaldırılma yargısı verilemez.", style="dim"))

    table = Table(header_style="bold", box=None, padding=(0, 2))
    table.add_column("STATÜ")
    table.add_column("VARLIK")
    table.add_column("AYRINTI")
    for e in entries:
        table.add_row(
            Text(e.status.value, style=STATUS_STYLE[e.status]),
            safe(_entity_label(e.kind, e.key)),
            safe(e.detail),
        )
    if entries:
        console.print(table)
    else:
        console.print("Gösterilecek fark yok.")

    counts = result.counts()
    parts = [f"{counts[s]} {SUMMARY_WORDS[s]}" for s in DiffStatus if counts[s]]
    console.print(Text("Özet: " + (", ".join(parts) if parts else "fark yok")))
    if counts[DiffStatus.UNVERIFIED]:
        console.print(
            Text(
                "Doğrulanamadı: yeni çalışma bu varlıkları tamamlanmış olarak kapsamadı "
                "(dar port aralığı, farklı wordlist, zaman aşımı veya erişilemeyen host).",
                style="dim",
            )
        )
