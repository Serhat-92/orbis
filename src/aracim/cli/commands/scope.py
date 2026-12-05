from __future__ import annotations

import typer
from rich.table import Table
from rich.text import Text

from aracim.cli.render.console import console, safe
from aracim.cli.state import STATE
from aracim.core.models.enums import TestType
from aracim.scope.rules import RuleAction, RuleKind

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
            raise typer.Exit(1)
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
        console.print(Text("  aracim scope add <hedef>", style="dim"))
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
        raise typer.Exit(3)
