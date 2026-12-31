"""``orbis workflow``: workflow dosyası doğrulama ve özet (spec 11.3). Hiçbir şey çalıştırmaz."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable, Coroutine
from typing import Any

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.commands.scan import STRONG_CONFIRM
from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.exceptions import InputError
from orbis.core.services.workflow_executor import (
    ApprovalAnswer,
    ExecutorUI,
    FailureAnswer,
    SilentUI,
    TaskPreview,
)
from orbis.core.services.workflow_runs import RunView
from orbis.core.services.workflows import WorkflowReport
from orbis.core.signals import cancel_on_hangup
from orbis.i18n import _, language
from orbis.workflow.loader import Issue, WorkflowError
from orbis.workflow.state import RunState, TaskState
from orbis.workflow.templates import resolve_source, template_names, templates_dir

app = typer.Typer(help=_("Workflow tanımları (Faz 4: doğrulama ve özet)."), no_args_is_help=True)


def _parse_inputs(values: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in values:
        name, sep, value = item.partition("=")
        if not sep or not name:
            raise typer.BadParameter(
                _("--input ad=değer biçiminde olmalı: {item!r}").format(item=item)
            )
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


def _inspect(source: str, inputs: list[str], check_tools: bool) -> WorkflowReport | None:
    path = resolve_source(source)
    try:
        return asyncio.run(
            STATE.app.workflows.inspect(path, _parse_inputs(inputs), check_tools=check_tools)
        )
    except WorkflowError as exc:
        if STATE.json:
            emit_json({"ok": False, "errors": [_issue_json(i) for i in exc.issues], "warnings": []})
        else:
            _print_issues(_("✖ {name}: yüklenemedi").format(name=path.name), exc.issues, "red")
        raise typer.Exit(1) from exc


def _print_summary(report: WorkflowReport) -> None:
    """Ek D'deki çalıştırma öncesi özet (show ve run ortak)."""
    v = report.validation
    wf = report.workflow
    console.print(safe(f"Workflow: {wf.name} ({wf.id} v{wf.version})", "bold"))
    risk = v.max_risk.label if v.max_risk else "—"
    types = ", ".join(t.value for t in report.test_types) or "—"
    console.print(
        safe(
            _("Adımlar: {v0}   En yüksek risk: {risk}   Gerekli test türleri: {types}").format(
                v0=len(wf.steps), risk=risk, types=types
            )
        )
    )
    approvals = v.approval_steps
    if approvals:
        parts = [
            f"{s.id} ({s.approval}"
            + (_(", her {each} öğesi için").format(each=s.for_each) if s.for_each else "")
            + ")"
            for s in approvals
        ]
        console.print(safe(_("Onay gerektiren adımlar: ") + "; ".join(parts)))
    else:
        console.print(_("Onay gerektiren adım yok."))
    for c in report.inputs:
        for d in c.decisions:
            mark, style = ("✔", "green") if d.allowed else ("✖", "red")
            # İzin: eşleşen kural; ret: nedeni (ret eden kuralın kimliği yanıltıcı olurdu)
            rule = (", ".join(d.matched_rule_ids) or d.reason) if d.allowed else d.reason
            console.print(
                safe(
                    _("Kapsam kontrolü: {mark} {value} [{value2}] ({rule})").format(
                        mark=mark, value=c.value, value2=d.test_type.value, rule=rule
                    ),
                    style,
                )
            )

    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in ("ADIM", _("ARAÇ"), _("RİSK"), "ONAY", _("ÇOĞALTMA")):
        t.add_column(col)
    for s in v.steps:
        t.add_row(
            safe(s.id),
            safe(s.uses),
            safe(s.risk.label if s.risk else "—"),
            safe(s.approval),
            safe(_("her {for_each} öğesi").format(for_each=s.for_each) if s.for_each else "—"),
        )
    console.print(t)


@app.command("validate")
def validate_cmd(
    path: str = typer.Argument(
        ..., help=_("Workflow YAML dosyası veya şablon adı (workflow list)")
    ),
    inputs: list[str] = typer.Option(
        [], "--input", "-i", help=_("ad=değer (kapsam kontrolü için)")
    ),
    check_tools: bool = typer.Option(
        True, "--check-tools/--no-check-tools", help=_("araç sağlığı")
    ),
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
        _print_issues(_("Uyarılar"), v.warnings, "yellow")
        for c in blocked:
            reasons = ", ".join(d.reason for d in c.decisions if not d.allowed)
            console.print(
                safe(
                    _("✖ Kapsam: {name}={value} reddedildi ({reasons})").format(
                        name=c.name, value=c.value, reasons=reasons
                    ),
                    "red",
                )
            )
        if v.ok and not blocked:
            wf = report.workflow
            console.print(
                safe(
                    _("✔ {id} v{version}: {v2} adım, doğrulama geçti").format(
                        id=wf.id, version=wf.version, v2=len(wf.steps)
                    ),
                    "green",
                )
            )
    if not v.ok:
        raise typer.Exit(1)
    if blocked:
        raise typer.Exit(ExitCode.SCOPE_DENIED)


@app.command("show")
def show_cmd(
    path: str = typer.Argument(
        ..., help=_("Workflow YAML dosyası veya şablon adı (workflow list)")
    ),
    inputs: list[str] = typer.Option(
        [], "--input", "-i", help=_("ad=değer (kapsam kontrolü için)")
    ),
    check_tools: bool = typer.Option(
        True, "--check-tools/--no-check-tools", help=_("araç sağlığı")
    ),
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

    _print_summary(report)
    _print_issues("Hatalar", v.errors, "red")
    _print_issues(_("Uyarılar"), v.warnings, "yellow")
    if not v.ok:
        raise typer.Exit(1)


# ====================================================================== yürütme (Faz 4)

EXIT_BY_STATUS = {
    RunState.COMPLETED: 0,
    RunState.FAILED: 1,
    RunState.PAUSED: ExitCode.PENDING_APPROVAL,  # onay bekliyor (etkileşimsiz mod)
    RunState.CANCELLED: ExitCode.CANCELLED,
}
STATE_STYLE = {
    TaskState.COMPLETED: "green",
    TaskState.FAILED: "red",
    TaskState.TIMEOUT: "red",
    TaskState.REJECTED: "bold red",
    TaskState.BLOCKED: "red",
    TaskState.DECLINED: "yellow",
    TaskState.AWAITING_APPROVAL: "bold yellow",
    TaskState.INTERRUPTED: "magenta",
    TaskState.SKIPPED: "dim",
    TaskState.CANCELLED: "dim",
}


# Workflow onay tuşları arayüz diline bağlıdır (B-01): her tuş, istemde gösterilen sözcüğün baş
# harfi. Başka bir dilin tuşu geçersiz sayılır ve istem yeniden sorulur; Enter "hayır"dır.
APPROVAL_KEYS: dict[str, dict[str, ApprovalAnswer]] = {
    "tr": {"e": "yes", "t": "all", "h": "no", "s": "later"},
    "en": {"y": "yes", "a": "all", "n": "no", "l": "later"},
}


class ConsoleUI:
    """Etkileşimli onay: her görevin kendi önizlemesi ve kapsam kararı gösterilir (11.8)."""

    interactive = True

    def ask_approval(self, p: TaskPreview) -> ApprovalAnswer:
        console.print(safe(f"\n▶ {p.label} · {p.tool} · {p.risk.label}", "bold"))
        console.print(safe(_("  komut: {argv}").format(argv=" ".join(p.argv)), "cyan"))
        for target, allowed, reason in p.decisions:
            mark, style = ("✔", "green") if allowed else ("✖", "red")
            console.print(
                safe(
                    _("  kapsam: {mark} {target} ({reason})").format(
                        mark=mark, target=target, reason=reason
                    ),
                    style,
                )
            )
        if p.intrusive:
            console.print(
                safe(_("  MÜDAHALECİ: toplu onay yok; tek tek güçlü onay gerekir."), "red")
            )
            answer = typer.prompt(
                _("  Onaylamak için '{STRONG_CONFIRM}' yazın").format(
                    STRONG_CONFIRM=STRONG_CONFIRM
                ),
                default="",
            )
            return "strong" if answer.strip().lower() == STRONG_CONFIRM else "no"
        keys = APPROVAL_KEYS.get(language(), APPROVAL_KEYS["en"])
        words = {
            "yes": _("evet"),
            "all": _("bu adımın tümü"),
            "no": _("hayır"),
            "later": _("sonra"),
        }
        choices = ", ".join(f"{key}={words[value]}" for key, value in keys.items())
        default = next(key for key, value in keys.items() if value == "no")
        while True:
            answer = (
                typer.prompt(
                    _("  Çalıştırılsın mı? ({choices})").format(choices=choices), default=default
                )
                .strip()
                .lower()
            )
            if answer in keys:
                return keys[answer]
            console.print(
                safe(
                    _("  Geçersiz yanıt: {answer!r}. Şunlardan birini yazın: {keys}").format(
                        answer=answer, keys=", ".join(keys)
                    ),
                    "yellow",
                )
            )

    def ask_failure(self, label: str, status: str, reason: str) -> FailureAnswer:
        console.print(safe(f"\n✖ {label}: {status} — {reason}", "red"))
        answer = (
            typer.prompt(
                _("  y=yeniden dene, a=atla, d=workflow'u durdur, Enter=on_failure politikası"),
                default="",
                show_default=False,
            )
            .strip()
            .lower()
        )
        return {"y": "retry", "a": "skip", "d": "stop"}.get(answer, "policy")  # type: ignore[return-value]

    def notify(self, message: str) -> None:
        console.print(safe(f"  {message}", "dim"))


class QuietUI(SilentUI):
    def notify(self, message: str) -> None:
        if not STATE.json:
            console.print(safe(f"  {message}", "dim"))


def _ui(non_interactive: bool) -> ExecutorUI:
    if non_interactive or STATE.json or not sys.stdin.isatty():
        return QuietUI()
    return ConsoleUI()


def _print_run(run: RunView) -> None:
    if STATE.json:
        emit_json(
            {
                "run": run.short_id,
                "workflow": f"{run.workflow_id}@{run.workflow_version}",
                "status": run.status.value,
                "reason": run.reason or None,
                "tasks": [
                    {
                        "task": t.label,
                        "status": t.status.value,
                        "attempts": t.attempts,
                        "scan": t.scan_short_id,
                        "reason": t.reason or None,
                    }
                    for t in run.tasks
                ],
            }
        )
        return
    console.print(
        safe(
            _("Çalışma {short_id} ({workflow_id} v{workflow_version}): {status}").format(
                short_id=run.short_id,
                workflow_id=run.workflow_id,
                workflow_version=run.workflow_version,
                status=run.status,
            ),
            "bold",
        )
    )
    if run.reason:
        console.print(safe(f"  {run.reason}", "dim"))
    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in (_("GÖREV"), "DURUM", "DENEME", "TARAMA", "AYRINTI"):
        t.add_column(col)
    for task in run.tasks:
        t.add_row(
            safe(task.label),
            safe(task.status.value, STATE_STYLE.get(task.status)),
            Text(str(task.attempts)),
            safe(task.scan_short_id or "—"),
            safe(task.reason or ""),
        )
    console.print(t)
    if run.status is RunState.PAUSED:
        console.print(
            safe(
                _("Onay için: orbis workflow approve {short_id} <görev|adım> [--all]").format(
                    short_id=run.short_id
                ),
                "yellow",
            )
        )


def _finish(run: RunView) -> None:
    _print_run(run)
    raise typer.Exit(EXIT_BY_STATUS.get(run.status, 1))


def _drive(coro_factory: Callable[[], Coroutine[Any, Any, RunView]], run_id: str | None) -> None:
    async def drive() -> RunView:
        with cancel_on_hangup():  # SIGTERM'i yürütücü kendisi bağlar
            return await coro_factory()

    try:
        run = asyncio.run(drive())
    except (KeyboardInterrupt, asyncio.CancelledError):
        console.print(
            safe(_("İptal edildi: çalışan araçlar süreç gruplarıyla sonlandırıldı."), "yellow")
        )
        if run_id is None:
            runs = STATE.app.workflow_runs.list()
            run_id = runs[-1].short_id if runs else None
        if run_id:
            _print_run(STATE.app.workflow_runs.get(run_id))
        raise typer.Exit(ExitCode.CANCELLED) from None
    _finish(run)


@app.command("run")
def run_cmd(
    path: str = typer.Argument(
        ..., help=_("Workflow YAML dosyası veya şablon adı (workflow list)")
    ),
    inputs: list[str] = typer.Option([], "--input", "-i", help=_("ad=değer")),
    yes: bool = typer.Option(
        False, "--yes", "-y", help=_("Başlatma onayını atla (adım onayları ayrı)")
    ),
    non_interactive: bool = typer.Option(
        False, "--non-interactive", help=_("Onay gereken adımda dur (workflow approve ile sür)")
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help=_("Yalnızca önizle: çalışma oluşmaz, hiçbir süreç başlamaz")
    ),
) -> None:
    """Workflow'u çalıştır: önce risk özeti ve onay, sonra görevler (çıkış: 0 tamam, 1 hata,
    4 iptal, 6 onay bekliyor)."""
    report = _inspect(path, inputs, check_tools=True)
    assert report is not None  # noqa: S101
    v = report.validation
    blocked = [c for c in report.inputs if not c.allowed]
    if not STATE.json:
        _print_summary(report)
        _print_issues("Hatalar", v.errors, "red")
        _print_issues(_("Uyarılar"), v.warnings, "yellow")
    if not v.ok:
        raise typer.Exit(1)
    if dry_run:
        _print_dry_run(report, _parse_inputs(inputs))
        return
    if blocked:
        for c in blocked:
            reasons = ", ".join(d.reason for d in c.decisions if not d.allowed)
            console.print(
                safe(
                    _("✖ Kapsam: {name}={value} reddedildi ({reasons})").format(
                        name=c.name, value=c.value, reasons=reasons
                    ),
                    "red",
                )
            )
        raise typer.Exit(ExitCode.SCOPE_DENIED)
    if not yes:
        if STATE.json or non_interactive or not sys.stdin.isatty():
            raise InputError(
                _("Etkileşimsiz modda başlatma onayı alınamaz."), fix=_("--yes ile onaylayın.")
            )
        if not typer.confirm(_("Başlatılsın mı?"), default=False):
            raise typer.Exit(ExitCode.CANCELLED)
    given = _parse_inputs(inputs)
    executor = STATE.app.workflow_executor(_ui(non_interactive))
    _drive(lambda: executor.start(report.workflow, report.path, given), None)


@app.command("resume")
def resume_cmd(
    run_id: str = typer.Argument(..., help=_("Çalışma kimliği, ör. R-0001")),
    non_interactive: bool = typer.Option(
        False, "--non-interactive", help=_("Onay gereken adımda dur (workflow approve ile sür)")
    ),
) -> None:
    """Kaldığı yerden sürdür. Tamamlanan görevler tekrar çalışmaz; yarım kalanlar onay ister."""
    executor = STATE.app.workflow_executor(_ui(non_interactive))
    _drive(lambda: executor.execute(run_id), run_id)


@app.command("approve")
def approve_cmd(
    run_id: str = typer.Argument(..., help=_("Çalışma kimliği")),
    task: str = typer.Argument(..., help=_("Görev etiketi (adim[öğe]) veya adım kimliği")),
    all_items: bool = typer.Option(False, "--all", help=_("Adımın onay bekleyen tüm öğeleri")),
    no_continue: bool = typer.Option(False, "--no-continue", help=_("Yalnızca onayla, sürdürme")),
    non_interactive: bool = typer.Option(
        False, "--non-interactive", help=_("Onay gereken adımda dur (workflow approve ile sür)")
    ),
) -> None:
    """Onay bekleyen görevi onayla ve çalışmayı sürdür. MÜDAHALECİ görev güçlü onay ister."""
    executor = STATE.app.workflow_executor(_ui(non_interactive))
    view = STATE.app.workflow_runs.get(run_id)
    strong = False
    intrusive = [
        t
        for t in view.tasks
        if task in (t.label, t.step_id) and (t.preview or {}).get("risk") == "intrusive"
    ]
    if intrusive and not all_items:
        if STATE.json or non_interactive or not sys.stdin.isatty():
            raise InputError(_("MÜDAHALECİ görev yalnızca etkileşimli güçlü onayla çalışır."))
        answer = typer.prompt(
            _("Onaylamak için '{STRONG_CONFIRM}' yazın").format(STRONG_CONFIRM=STRONG_CONFIRM),
            default="",
        )
        strong = answer.strip().lower() == STRONG_CONFIRM
    done = executor.approve(run_id, task, all_items=all_items, strong=strong)
    if not STATE.json:
        console.print(safe(_("✔ Onaylandı: ") + ", ".join(t.label for t in done), "green"))
    if no_continue:
        _finish(STATE.app.workflow_runs.get(run_id))
    _drive(lambda: executor.execute(run_id), run_id)


@app.command("decline")
def decline_cmd(
    run_id: str = typer.Argument(..., help=_("Çalışma kimliği")),
    task: str = typer.Argument(..., help=_("Görev etiketi veya adım kimliği")),
    all_items: bool = typer.Option(False, "--all", help=_("Adımın onay bekleyen tüm öğeleri")),
    no_continue: bool = typer.Option(False, "--no-continue", help=_("Yalnızca reddet, sürdürme")),
) -> None:
    """Onay bekleyen görevi reddet (DECLINED; asla yeniden denenmez)."""
    executor = STATE.app.workflow_executor(_ui(True))
    executor.decline(run_id, task, all_items=all_items)
    if no_continue:
        _finish(STATE.app.workflow_runs.get(run_id))
    _drive(lambda: executor.execute(run_id), run_id)


@app.command("status")
def status_cmd(run_id: str | None = typer.Argument(None, help=_("Boşsa tüm çalışmalar"))) -> None:
    """Çalışma ve görev durumları."""
    store = STATE.app.workflow_runs
    if run_id:
        _print_run(store.get(run_id))
        return
    runs = store.list()
    if STATE.json:
        emit_json(
            [
                {
                    "run": r.short_id,
                    "workflow": f"{r.workflow_id}@{r.workflow_version}",
                    "status": r.status.value,
                }
                for r in runs
            ]
        )
        return
    if not runs:
        console.print(_("Henüz workflow çalışması yok."))
        return
    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in (_("ÇALIŞMA"), "WORKFLOW", "DURUM", _("GÖREV")):
        t.add_column(col)
    for r in runs:
        t.add_row(
            safe(r.short_id),
            safe(f"{r.workflow_id} v{r.workflow_version}"),
            safe(r.status.value),
            Text(str(len(r.tasks))),
        )
    console.print(t)


@app.command("cancel")
def cancel_cmd(run_id: str = typer.Argument(..., help=_("Çalışma kimliği"))) -> None:
    """Çalışmayı iptal et: yürüten süreç varsa SIGTERM alır (araçlar süreç gruplarıyla
    sonlandırılır), yoksa durum doğrudan CANCELLED olur."""
    result = STATE.app.workflow_executor().cancel(run_id)
    if not STATE.json:
        msg = _("iptal sinyali gönderildi") if result == "signalled" else _("iptal edildi")
        console.print(safe(f"{run_id}: {msg}", "yellow"))
    else:
        emit_json({"run": run_id, "result": result})


def _print_dry_run(report: WorkflowReport, given: dict[str, str]) -> None:
    steps = asyncio.run(STATE.app.workflow_executor().dry_run(report.workflow, given))
    rejected = [d for d in steps if d.preview is not None and d.note]
    if STATE.json:
        emit_json(
            [
                {
                    "step": d.step,
                    "uses": d.uses,
                    "argv": list(d.preview.argv) if d.preview else None,
                    "risk": d.preview.risk.value if d.preview else None,
                    "scope": [
                        {"target": t, "allowed": ok, "reason": r}
                        for t, ok, r in (d.preview.decisions if d.preview else ())
                    ],
                    "note": d.note,
                }
                for d in steps
            ]
        )
    else:
        console.print(
            safe(_("Kuru çalıştırma — çalışma oluşmadı, hiçbir süreç başlamadı:"), "bold")
        )
        for d in steps:
            if d.preview is None:
                console.print(safe(f"  {d.step} ({d.uses}): {d.note}", "dim"))
                continue
            style = "red" if d.note else "cyan"
            console.print(safe(f"  {d.step} · {d.preview.risk.label}", "bold"))
            console.print(safe("    " + " ".join(d.preview.argv), style))
            for target, ok, reason in d.preview.decisions:
                mark = "✔" if ok else "✖"
                console.print(
                    safe(
                        _("    kapsam: {mark} {target} ({reason})").format(
                            mark=mark, target=target, reason=reason
                        ),
                        style,
                    )
                )
            if d.note:
                console.print(safe(f"    {d.note}", "red"))
    if rejected:
        raise typer.Exit(ExitCode.SCOPE_DENIED)


@app.command("list")
def list_cmd() -> None:
    """orbis ile gelen workflow şablonları."""
    from orbis.workflow.loader import load_workflow  # noqa: PLC0415

    rows = []
    for name in template_names():
        wf = load_workflow(templates_dir() / f"{name}.yaml")
        required = [n for n, i in wf.inputs.items() if i.required]
        rows.append((name, wf, required))
    if STATE.json:
        emit_json(
            [
                {
                    "name": n,
                    "title": wf.name,
                    "version": wf.version,
                    "steps": len(wf.steps),
                    "required_inputs": req,
                    "description": wf.description.strip(),
                }
                for n, wf, req in rows
            ]
        )
        return
    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in (_("ŞABLON"), "AD", "ADIM", _("ZORUNLU GİRDİ"), _("AÇIKLAMA")):
        t.add_column(col)
    for n, wf, req in rows:
        t.add_row(
            safe(n),
            safe(wf.name),
            Text(str(len(wf.steps))),
            safe(", ".join(req) or "—"),
            safe(" ".join(wf.description.split())),
        )
    console.print(t)
    console.print(safe(_("Örnek: orbis workflow show web-recon-basic -i target=10.10.10.5"), "dim"))


@app.command("history")
def history_cmd(limit: int = typer.Option(20, "--limit", "-n")) -> None:
    """Workflow çalışma geçmişi (en yeni önce)."""
    runs = list(reversed(STATE.app.workflow_runs.list()))[:limit]

    def counts(run: RunView) -> dict[str, int]:
        out: dict[str, int] = {}
        for task in run.tasks:
            out[task.status.value] = out.get(task.status.value, 0) + 1
        return out

    if STATE.json:
        emit_json(
            [
                {
                    "run": r.short_id,
                    "workflow": f"{r.workflow_id}@{r.workflow_version}",
                    "status": r.status.value,
                    "created_at": r.created_at,
                    "finished_at": r.finished_at,
                    "tasks": counts(r),
                }
                for r in runs
            ]
        )
        return
    if not runs:
        console.print(_("Henüz workflow çalışması yok."))
        return
    t = Table(header_style="bold", box=None, padding=(0, 2))
    for col in (_("ÇALIŞMA"), "WORKFLOW", _("DURUM"), _("BAŞLANGIÇ"), _("SÜRE"), _("GÖREVLER")):
        t.add_column(col)
    for r in runs:
        duration = "—"
        if r.created_at and r.finished_at:
            duration = _("{n} sn").format(n=f"{(r.finished_at - r.created_at).total_seconds():.0f}")
        started = r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "—"
        summary = ", ".join(f"{n} {k.lower()}" for k, n in sorted(counts(r).items()))
        t.add_row(
            safe(r.short_id),
            safe(f"{r.workflow_id} v{r.workflow_version}"),
            safe(
                r.status.value,
                STATE_STYLE.get(TaskState.COMPLETED) if r.status is RunState.COMPLETED else None,
            ),
            safe(started),
            safe(duration),
            safe(summary),
        )
    console.print(t)
