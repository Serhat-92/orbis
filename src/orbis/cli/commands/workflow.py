"""``orbis workflow``: workflow dosyası doğrulama ve özet (spec 11.3). Hiçbir şey çalıştırmaz."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.services.workflows import WorkflowReport
from orbis.workflow.loader import Issue, WorkflowError

app = typer.Typer(help="Workflow tanımları (Faz 4: doğrulama ve özet).", no_args_is_help=True)


def _parse_inputs(values: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in values:
        name, sep, value = item.partition("=")
        if not sep or not name:
            raise typer.BadParameter(f"--input ad=değer biçiminde olmalı: {item!r}")
        out[name.strip()] = value.strip()
    return out


def _issue_json(i: Issue) -> dict[str, str]:
    return {"code": i.code, "where": i.where, "message": i.message}


def _print_issues(title: str, issues: list[Issue], style: str) -> None:
    if not issues:
        return
    console.print(Text(title, style=f"bold {style}"))
    for i in issues:
        line = Text(f"  {i.code} ", style=style)
        line.append_text(safe(i.where, "bold"))
        line.append(": ")
        line.append_text(safe(i.message))
        console.print(line)


def _inspect(path: Path, inputs: list[str], check_tools: bool) -> WorkflowReport | None:
    try:
        return asyncio.run(
            STATE.app.workflows.inspect(path, _parse_inputs(inputs), check_tools=check_tools)
        )
    except WorkflowError as exc:
        if STATE.json:
            emit_json({"ok": False, "errors": [_issue_json(i) for i in exc.issues], "warnings": []})
        else:
            _print_issues(f"✖ {path.name}: yüklenemedi", exc.issues, "red")
        raise typer.Exit(1) from exc


@app.command("validate")
def validate_cmd(
    path: Path = typer.Argument(..., help="Workflow YAML dosyası"),
    inputs: list[str] = typer.Option([], "--input", "-i", help="ad=değer (kapsam kontrolü için)"),
    check_tools: bool = typer.Option(True, "--check-tools/--no-check-tools", help="araç sağlığı"),
) -> None:
    """Şema, bağımlılık, döngü, tip ve adaptör kontrolü."""
    report = _inspect(path, inputs, check_tools)
    assert report is not None  # noqa: S101
    v = report.validation
    blocked = [c for c in report.inputs if not c.allowed]
    if STATE.json:
        emit_json(
            {
                "ok": v.ok and not blocked,
                "errors": [_issue_json(i) for i in v.errors],
                "warnings": [_issue_json(i) for i in v.warnings],
                "inputs": [
                    {"name": c.name, "value": c.value, "allowed": c.allowed} for c in report.inputs
                ],
            }
        )
    else:
        _print_issues("Hatalar", v.errors, "red")
        _print_issues("Uyarılar", v.warnings, "yellow")
        for c in blocked:
            reasons = ", ".join(d.reason for d in c.decisions if not d.allowed)
            console.print(safe(f"✖ Kapsam: {c.name}={c.value} reddedildi ({reasons})", "red"))
        if v.ok and not blocked:
            wf = report.workflow
            console.print(
                safe(f"✔ {wf.id} v{wf.version}: {len(wf.steps)} adım, doğrulama geçti", "green")
            )
    if not v.ok:
        raise typer.Exit(1)
    if blocked:
        raise typer.Exit(3)


@app.command("show")
def show_cmd(
    path: Path = typer.Argument(..., help="Workflow YAML dosyası"),
    inputs: list[str] = typer.Option([], "--input", "-i", help="ad=değer (kapsam kontrolü için)"),
    check_tools: bool = typer.Option(True, "--check-tools/--no-check-tools", help="araç sağlığı"),
) -> None:
    """Çalıştırmadan önce gösterilecek özet: adımlar, risk, test türleri, onaylar, kapsam."""
    report = _inspect(path, inputs, check_tools)
    assert report is not None  # noqa: S101
    v = report.validation
    wf = report.workflow
    if STATE.json:
        emit_json(
            {
                "id": wf.id,
                "name": wf.name,
                "version": wf.version,
                "ok": v.ok,
                "max_risk": v.max_risk.value if v.max_risk else None,
                "test_types": [t.value for t in report.test_types],
                "steps": [
                    {
                        "id": s.id,
                        "uses": s.uses,
                        "risk": s.risk.value if s.risk else None,
                        "approval": s.approval,
                        "for_each": s.for_each,
                    }
                    for s in v.steps
                ],
                "inputs": [
                    {
                        "name": c.name,
                        "value": c.value,
                        "allowed": c.allowed,
                        "decisions": [
                            {
                                "test_type": d.test_type.value,
                                "allowed": d.allowed,
                                "reason": d.reason,
                            }
                            for d in c.decisions
                        ],
                    }
                    for c in report.inputs
                ],
                "errors": [_issue_json(i) for i in v.errors],
                "warnings": [_issue_json(i) for i in v.warnings],
            }
        )
        if not v.ok:
            raise typer.Exit(1)
        return

    console.print(safe(f"Workflow: {wf.name} ({wf.id} v{wf.version})", "bold"))
    risk = v.max_risk.label_tr if v.max_risk else "—"
    types = ", ".join(t.value for t in report.test_types) or "—"
    console.print(
        safe(f"Adımlar: {len(wf.steps)}   En yüksek risk: {risk}   Gerekli test türleri: {types}")
    )
    approvals = v.approval_steps
    if approvals:
        parts = [
            f"{s.id} ({s.approval}{', her ' + s.for_each + ' öğesi için' if s.for_each else ''})"
            for s in approvals
        ]
        console.print(safe("Onay gerektiren adımlar: " + "; ".join(parts)))
    else:
        console.print("Onay gerektiren adım yok.")
    for c in report.inputs:
        for d in c.decisions:
            mark, style = ("✔", "green") if d.allowed else ("✖", "red")
            rule = ", ".join(d.matched_rule_ids) or d.reason
            console.print(
                safe(f"Kapsam kontrolü: {mark} {c.value} [{d.test_type.value}] ({rule})", style)
            )

    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in ("ADIM", "ARAÇ", "RİSK", "ONAY", "ÇOĞALTMA"):
        t.add_column(col)
    for s in v.steps:
        t.add_row(
            safe(s.id),
            safe(s.uses),
            safe(s.risk.label_tr if s.risk else "—"),
            safe(s.approval),
            safe(f"her {s.for_each} öğesi" if s.for_each else "—"),
        )
    console.print(t)
    _print_issues("Hatalar", v.errors, "red")
    _print_issues("Uyarılar", v.warnings, "yellow")
    if not v.ok:
        raise typer.Exit(1)
