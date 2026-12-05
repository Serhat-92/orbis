"""Command Preview & Explain paneli (spec 5.1)."""

from __future__ import annotations

import shlex

from rich.console import Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from aracim.core.models.enums import Risk
from aracim.core.services.scan import PreparedScan
from aracim.security.redaction import redact_argv
from aracim.security.sanitize import sanitize_text

RISK_STYLE = {
    Risk.PASSIVE: "green",
    Risk.ACTIVE_LIGHT: "yellow",
    Risk.ACTIVE: "dark_orange",
    Risk.INTRUSIVE: "bold red",
}


def render_preview(p: PreparedScan, *, explain: bool = True) -> Panel:
    spec = p.spec
    cmd = Text(shlex.join(redact_argv(spec.argv)), style="bold cyan")

    meta = Table.grid(padding=(0, 2))
    meta.add_column(style="dim")
    meta.add_column()
    meta.add_row("Araç", Text(f"{p.tool_id} {p.tool_version or '(sürüm bilinmiyor)'}"))
    meta.add_row("Profil", Text(p.profile))
    meta.add_row(
        "Risk", Text(f"{spec.risk.label_tr} ({spec.risk.value})", style=RISK_STYLE[spec.risk])
    )
    meta.add_row("Test türü", Text(spec.test_type.value))
    meta.add_row("Zaman aşımı", Text(f"{spec.timeout_s} sn"))
    if p.elevated:
        root_text = Text("sudo ile — yalnızca bu araç süreci ⚠", style="bold yellow")
    elif spec.requires_root:
        root_text = Text("gerekli ⚠", style="yellow")
    else:
        root_text = Text("gerekmez ✔")
    meta.add_row("Root", root_text)
    if p.short_id:
        meta.add_row("Tarama", Text(p.short_id))

    scope = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
    scope.add_column("Hedef")
    scope.add_column("Kapsam")
    scope.add_column("Kural / neden")
    for d in p.decisions:
        mark = Text("✔ izinli", style="green") if d.allowed else Text("✖ reddedildi", style="red")
        detail = d.reason
        if d.resolved_addresses:
            detail += f"  → {', '.join(d.resolved_addresses)}"
        scope.add_row(Text(d.target), mark, Text(sanitize_text(detail)))

    parts: list[object] = [cmd, Text(""), meta, Text(""), scope]

    if explain and p.explanations:
        ex = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
        ex.add_column("Parametre", style="cyan", no_wrap=True, max_width=28, overflow="ellipsis")
        ex.add_column("Açıklama", ratio=1)
        for e in p.explanations:
            style = "dim italic" if e.summary == "açıklama yok" else ""
            ex.add_row(Text(e.token), Text(e.summary, style=style))
        parts += [Text(""), ex]

    if p.coverage:
        cov = ", ".join(sorted({f"{c.check}={c.domain}" for c in p.coverage}))
        parts += [Text(""), Text(f"Kapsama (coverage): {cov}", style="dim")]

    for w in p.warnings:
        parts.append(Text(f"⚠ {sanitize_text(w)}", style="yellow"))
    if spec.risk is Risk.INTRUSIVE:
        parts.append(
            Text(
                "⚠ MÜDAHALECİ: hedefin durumu değişebilir veya hizmet etkilenebilir. "
                "Toplu onay (--yes) kullanılamaz.",
                style="bold red",
            )
        )
    if p.rejection:
        parts.append(Text(f"✖ Reddedildi: {sanitize_text(p.rejection)}", style="bold red"))

    title = "Komut önizlemesi" + (" (dry-run)" if p.short_id is None else "")
    return Panel(Group(*parts), title=title, border_style="red" if p.rejection else "cyan")  # type: ignore[arg-type]
