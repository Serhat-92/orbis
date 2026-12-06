"""IP sabitleme (spec 10.4): ağ aracına ad değil, kapsam kontrolünde doğrulanan IP verilir."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction, RuleKind
from orbis.storage.tables import Hostname, HostnameResolution, ObservationRow


def scoped(app: Application) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "app.example.com", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,), RuleKind.DOMAIN
        )
    )
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    return app


async def test_hostname_target_is_pinned_to_checked_ip(
    app: Application, fake_nmap_path: Path
) -> None:
    scoped(app)
    p = await app.scans.prepare("nmap", ScanRequest(targets=("app.example.com",)))
    assert p.allowed, p.rejection
    assert p.pins == {"app.example.com": ("192.0.2.10",)}
    assert p.spec.targets == ("192.0.2.10",)
    assert p.spec.argv[-2:] == ("--", "192.0.2.10") and "app.example.com" not in p.spec.argv
    assert any("IP sabitleme" in w for w in p.warnings)

    out = await app.scans.execute(p, approved_via="--yes")
    executed = (out.workdir / "raw.xml.argv").read_text().split("\x00")
    assert executed[-1] == "192.0.2.10"  # araç adı kendi çözücüsüyle çözmez (TOCTOU yok)

    with app.db.session() as s:
        hn = s.scalar(select(Hostname).where(Hostname.name == "app.example.com"))
        assert hn is not None
        links = {
            (r.record_type, r.host.ip)
            for r in s.scalars(
                select(HostnameResolution).where(HostnameResolution.hostname_id == hn.id)
            )
        }
        assert ("A", "192.0.2.10") in links
        src = s.scalars(
            select(ObservationRow).where(ObservationRow.parser_id == "orbis-resolver@1")
        ).all()
        assert [r.subject_key for r in src] == ["app.example.com"]
        assert src[0].attributes["source"] == "scope-check"


async def test_dns_tool_is_not_pinned(app: Application, fake_web_tools: Path) -> None:
    scoped(app)
    from orbis.adapters.dnsx.adapter import DnsxAdapter

    assert DnsxAdapter().manifest.pin_resolved_ips is False
    p = await app.scans.prepare(
        "dnsx", ScanRequest(targets=("app.example.com",), options={"resolver": "127.0.0.1:15353"})
    )
    assert p.allowed and p.pins == {} and p.spec.targets == ("app.example.com",)


async def test_ip_targets_unchanged(app: Application, fake_nmap_path: Path) -> None:
    scoped(app)
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    assert p.pins == {} and p.spec.targets == ("192.0.2.10",)
