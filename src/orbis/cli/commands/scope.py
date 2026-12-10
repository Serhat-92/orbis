from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction, RuleKind

app = typer.Typer(help="Yetkili hedef kapsamı.", no_args_is_help=True)


def _parse_tests(value: str | None) -> tuple[TestType, ...] | None:
    if value is None:
        return None
    try:
        return tuple(TestType(v.strip()) for v in value.split(",") if v.strip())
    except ValueError:
        valid = ", ".join(t.value for t in TestType)
        raise typer.BadParameter(f"Geçerli test türleri: {valid}") from None


@app.command("add")
def add_cmd(
    target: str = typer.Argument(..., help="IP, CIDR, alan adı, *.wildcard, URL veya port listesi"),
    tests: str | None = typer.Option(None, "--tests", help="ör. active-discovery,active-web"),
    kind: RuleKind | None = typer.Option(None, "--kind", help="Kural türünü açıkça belirt"),
    note: str = typer.Option("", "--note"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Geniş CIDR onayını atla"),
) -> None:
    """Kapsama bir include kuralı ekle."""
    svc = STATE.app.scope
    rule = svc.build_rule(target, RuleAction.INCLUDE, _parse_tests(tests), kind, note)
    if svc.needs_confirmation(rule) and not yes:
        console.print(
            Text(
                f"⚠ {rule.value} çok geniş bir aralık. Yanlışlıkla eklenmediğinden emin olun.",
                style="yellow",
            )
        )
        if not typer.confirm("Yine de eklensin mi?", default=False):
            raise typer.Exit(ExitCode.CANCELLED)
    svc.add_rule(rule)
    console.print(
        Text(
            f"✔ {rule.id}: include {rule.kind.value} {rule.value}  [{', '.join(rule.tests)}]",
            style="green",
        )
    )


@app.command("exclude")
def exclude_cmd(
    target: str,
    kind: RuleKind | None = typer.Option(None, "--kind"),
    note: str = typer.Option("", "--note"),
) -> None:
    """Bir hedefi hariç tut (exclude her zaman kazanır)."""
    svc = STATE.app.scope
    rule = svc.build_rule(target, RuleAction.EXCLUDE, None, kind, note)
    svc.add_rule(rule)
    console.print(Text(f"✔ {rule.id}: exclude {rule.kind.value} {rule.value}", style="green"))


@app.command("remove")
def remove_cmd(rule_id: str) -> None:
    """Bir kuralı kaldır."""
    r = STATE.app.scope.remove_rule(rule_id)
    console.print(Text(f"✔ Kaldırıldı: {r.id} ({r.value})", style="green"))


@app.command("list")
def list_cmd() -> None:
    """Kapsam kurallarını listele."""
    sf = STATE.app.scope.load()
    if not sf.rules:
        console.print("Kapsam boş — varsayılan ret: hiçbir hedefe işlem yapılamaz.")
        console.print(Text("  orbis scope add <hedef>", style="dim"))
        return
    t = Table(header_style="bold")
    for col in ("ID", "Eylem", "Tür", "Değer", "Test türleri", "Not"):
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
    target: str,
    test: TestType = typer.Option(TestType.ACTIVE_DISCOVERY, "--test"),
    ports: str | None = typer.Option(None, "--ports"),
) -> None:
    """Bir hedefin kapsam kararını göster (hiçbir şey çalıştırmaz)."""
    d = STATE.app.scope.check(target, test, ports=ports)
    mark = (
        Text("✔ İZİN VERİLDİ", style="bold green")
        if d.allowed
        else Text("✖ REDDEDİLDİ", style="bold red")
    )
    console.print(mark)
    console.print(Text(f"  Hedef:     {d.target}"))
    console.print(Text(f"  Test türü: {d.test_type.value}"))
    console.print(Text(f"  Neden:     {d.reason}"))
    if d.resolved_addresses:
        console.print(Text(f"  Çözümlenen: {', '.join(d.resolved_addresses)}"))
    for w in d.warnings:
        console.print(Text(f"  ⚠ {w}", style="yellow"))
    if not d.allowed:
        raise typer.Exit(ExitCode.SCOPE_DENIED)


candidates_app = typer.Typer(
    help="Keşfedilen, kapsam kararı bekleyen ad ve IP'ler (aday akışı).",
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
        console.print("Kapsam kararı bekleyen aday yok.")
    else:
        t = Table(header_style="bold")
        for col in ("Tür", "Değer", "İlişkili", "İlk görülme"):
            t.add_column(col)
        for c in result.items:
            t.add_row(
                c.kind,
                safe(c.value),
                safe(", ".join(c.related)),
                Text(c.first_seen.strftime("%Y-%m-%d %H:%M")),
            )
        console.print(t)
        console.print(
            Text(
                "Karar: orbis scope candidates accept <değer>  |  reject <değer>  |  "
                "sonra karar vermek için hiçbir şey yapmayın.",
                style="dim",
            )
        )
    for parent, n in sorted(result.wildcard_hidden.items()):
        console.print(
            Text(f"⚠ Wildcard DNS: *.{parent} — {n} ad aday listesine alınmadı.", style="yellow")
        )


@candidates_app.command("accept")
def candidates_accept(
    value: str,
    tests: str | None = typer.Option(None, "--tests", help="ör. active-discovery,active-web"),
    note: str = typer.Option("", "--note"),
) -> None:
    """Adayı kapsama ekle (yeni include kuralı)."""
    rule = STATE.app.candidates.accept(value, _parse_tests(tests), note)
    console.print(Text(f"✔ {rule.id}: include {rule.kind.value} {rule.value}", style="green"))


@candidates_app.command("reject")
def candidates_reject(value: str, note: str = typer.Option("", "--note")) -> None:
    """Adayı hariç tut (yeni exclude kuralı)."""
    rule = STATE.app.candidates.reject(value, note)
    console.print(Text(f"✔ {rule.id}: exclude {rule.kind.value} {rule.value}", style="green"))
