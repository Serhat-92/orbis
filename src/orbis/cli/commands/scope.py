from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.models.enums import TestType
from orbis.i18n import _
from orbis.localtime import when
from orbis.scope.rules import RuleAction, RuleKind

app = typer.Typer(help=_("Yetkili hedef kapsamı."), no_args_is_help=True)


def _parse_tests(value: str | None) -> tuple[TestType, ...] | None:
    if value is None:
        return None
    valid = ", ".join(t.value for t in TestType)
    try:
        tests = tuple(TestType(v.strip()) for v in value.split(",") if v.strip())
    except ValueError:
        raise typer.BadParameter(_("Geçerli test türleri: {valid}").format(valid=valid)) from None
    if not tests:
        # Boş liste "verilmemiş" (= tüm test türleri, müdahaleci dahil) sayılmaz (B-05).
        raise typer.BadParameter(
            _("--tests boş olamaz. Geçerli test türleri: {valid}").format(valid=valid)
        )
    return tests


@app.command("add")
def add_cmd(
    target: str = typer.Argument(
        ..., help=_("IP, CIDR, alan adı, *.wildcard, URL veya port listesi")
    ),
    tests: str | None = typer.Option(None, "--tests", help=_("ör. active-discovery,active-web")),
    kind: RuleKind | None = typer.Option(None, "--kind", help=_("Kural türünü açıkça belirt")),
    note: str = typer.Option("", "--note", help=_("Kurala eklenecek not")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Geniş CIDR onayını atla")),
) -> None:
    """Kapsama bir include kuralı ekle."""
    svc = STATE.app.scope
    rule = svc.build_rule(target, RuleAction.INCLUDE, _parse_tests(tests), kind, note)
    if svc.needs_confirmation(rule) and not yes:
        console.print(
            Text(
                _("⚠ {value} çok geniş bir aralık. Yanlışlıkla eklenmediğinden emin olun.").format(
                    value=rule.value
                ),
                style="yellow",
            )
        )
        if not typer.confirm(_("Yine de eklensin mi?"), default=False):
            raise typer.Exit(ExitCode.CANCELLED)
    svc.add_rule(rule)
    console.print(
        Text(
            _("✔ {id}: include {value} {value2}  [{v3}]").format(
                id=rule.id, value=rule.kind.value, value2=rule.value, v3=", ".join(rule.tests)
            ),
            style="green",
        )
    )


@app.command("exclude")
def exclude_cmd(
    target: str = typer.Argument(
        ..., help=_("IP, CIDR, alan adı, *.wildcard, URL veya port listesi")
    ),
    kind: RuleKind | None = typer.Option(None, "--kind"),
    note: str = typer.Option("", "--note", help=_("Kurala eklenecek not")),
) -> None:
    """Bir hedefi hariç tut (exclude her zaman kazanır)."""
    svc = STATE.app.scope
    rule = svc.build_rule(target, RuleAction.EXCLUDE, None, kind, note)
    svc.add_rule(rule)
    console.print(
        Text(
            _("✔ {id}: exclude {value} {value2}").format(
                id=rule.id, value=rule.kind.value, value2=rule.value
            ),
            style="green",
        )
    )


@app.command("remove")
def remove_cmd(
    rule_id: str = typer.Argument(..., help=_("Kural kimliği, ör. r1 (scope list)")),
) -> None:
    """Bir kuralı kaldır."""
    r = STATE.app.scope.remove_rule(rule_id)
    console.print(
        Text(_("✔ Kaldırıldı: {id} ({value})").format(id=r.id, value=r.value), style="green")
    )


@app.command("list")
def list_cmd() -> None:
    """Kapsam kurallarını listele."""
    sf = STATE.app.scope.load()
    if not sf.rules:
        console.print(_("Kapsam boş — varsayılan ret: hiçbir hedefe işlem yapılamaz."))
        console.print(Text(_("  orbis scope add <hedef>"), style="dim"))
        return
    t = Table(header_style="bold")
    for col in ("ID", _("Eylem"), _("Tür"), _("Değer"), _("Test türleri"), _("Not")):
        t.add_column(col)
    for r in sf.rules:
        t.add_row(
            r.id,
            Text(r.action.value, style="green" if r.action is RuleAction.INCLUDE else "red"),
            r.kind.value,
            safe(r.value),
            ", ".join(r.tests) if r.action is RuleAction.INCLUDE else "—",
            safe(r.note),
        )
    console.print(t)


@app.command("check")
def check_cmd(
    target: str = typer.Argument(..., help=_("Hedef: IP, alan adı veya URL")),
    test: TestType = typer.Option(TestType.ACTIVE_DISCOVERY, "--test", help=_("Test türü")),
    ports: str | None = typer.Option(
        None, "--ports", help=_("Port listesi, ör. 22,80 (port kurallarıyla da denetlenir)")
    ),
) -> None:
    """Bir hedefin kapsam kararını göster (hiçbir şey çalıştırmaz)."""
    d = STATE.app.scope.check(target, test, ports=ports)
    if STATE.json:
        emit_json(
            {
                "target": d.target,
                "test_type": d.test_type.value,
                "allowed": d.allowed,
                "reason": d.reason,
                "matched_rules": list(d.matched_rule_ids),
                "resolved_addresses": list(d.resolved_addresses),
                "warnings": list(d.warnings),
            }
        )
        if not d.allowed:
            raise typer.Exit(ExitCode.SCOPE_DENIED)
        return
    mark = (
        Text(_("✔ İZİN VERİLDİ"), style="bold green")
        if d.allowed
        else Text(_("✖ REDDEDİLDİ"), style="bold red")
    )
    console.print(mark)
    console.print(Text(_("  Hedef:     {target}").format(target=d.target)))
    console.print(Text(_("  Test türü: {value}").format(value=d.test_type.value)))
    console.print(Text(_("  Neden:     {reason}").format(reason=d.reason)))
    if d.resolved_addresses:
        console.print(Text(_("  Çözümlenen: {v0}").format(v0=", ".join(d.resolved_addresses))))
    for w in d.warnings:
        console.print(Text(f"  ⚠ {w}", style="yellow"))
    if not d.allowed:
        raise typer.Exit(ExitCode.SCOPE_DENIED)


candidates_app = typer.Typer(
    help=_("Keşfedilen, kapsam kararı bekleyen ad ve IP'ler (aday akışı)."),
    invoke_without_command=True,
)
app.add_typer(candidates_app, name="candidates")


@candidates_app.callback()
def candidates_list(ctx: typer.Context) -> None:
    """Adayları listele."""
    if ctx.invoked_subcommand is not None:
        return
    result = STATE.app.candidates.list()
    if STATE.json:
        emit_json(
            {
                "candidates": [
                    {
                        "kind": c.kind,
                        "value": c.value,
                        "related": list(c.related),
                        "first_seen": c.first_seen,
                        "last_seen": c.last_seen,
                    }
                    for c in result.items
                ],
                "wildcard_hidden": result.wildcard_hidden,
            }
        )
        return
    if not result.items:
        console.print(_("Kapsam kararı bekleyen aday yok."))
    else:
        t = Table(header_style="bold")
        for col in (_("Tür"), _("Değer"), _("İlişkili"), _("İlk görülme")):
            t.add_column(col)
        for c in result.items:
            t.add_row(
                c.kind,
                safe(c.value),
                safe(", ".join(c.related)),
                Text(when(c.first_seen)),
            )
        console.print(t)
        console.print(
            Text(
                _(
                    "Karar: orbis scope candidates accept <değer>  |  reject <değer>  |  "
                    "sonra karar vermek için hiçbir şey yapmayın."
                ),
                style="dim",
            )
        )
    for parent, n in sorted(result.wildcard_hidden.items()):
        console.print(
            Text(
                _("⚠ Wildcard DNS: *.{parent} — {n} ad aday listesine alınmadı.").format(
                    parent=parent, n=n
                ),
                style="yellow",
            )
        )


@candidates_app.command("accept")
def candidates_accept(
    value: str = typer.Argument(..., help=_("Aday ad ya da IP (scope candidates listesinden)")),
    tests: str | None = typer.Option(None, "--tests", help=_("ör. active-discovery,active-web")),
    note: str = typer.Option("", "--note", help=_("Kurala eklenecek not")),
) -> None:
    """Adayı kapsama ekle (yeni include kuralı)."""
    rule = STATE.app.candidates.accept(value, _parse_tests(tests), note)
    console.print(
        Text(
            _("✔ {id}: include {value} {value2}").format(
                id=rule.id, value=rule.kind.value, value2=rule.value
            ),
            style="green",
        )
    )


@candidates_app.command("reject")
def candidates_reject(
    value: str = typer.Argument(..., help=_("Aday ad ya da IP (scope candidates listesinden)")),
    note: str = typer.Option("", "--note", help=_("Kurala eklenecek not")),
) -> None:
    """Adayı hariç tut (yeni exclude kuralı)."""
    rule = STATE.app.candidates.reject(value, note)
    console.print(
        Text(
            _("✔ {id}: exclude {value} {value2}").format(
                id=rule.id, value=rule.kind.value, value2=rule.value
            ),
            style="green",
        )
    )
