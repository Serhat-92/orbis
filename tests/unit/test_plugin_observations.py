"""Faz 6 / faz-6/sdk-observations: topluluk adaptörlerinin ihtiyaç duyduğu çekirdek ekler.

- Pasif kaynaklardan gelen adlar (IP'siz ``hostname`` gözlemi, ör. Subfinder) envanterde ad
  olur ve kapsam kurallarınca tanımlı değilse **aday** kalır (spec 10.5).
- Aracın doğrudan raporladığı bulgular (``finding`` gözlemi, ör. Nuclei) bulgu kaydı olur;
  tür, başlık ve önem derecesi araçtan gelir, parmak izi tekrarları birleştirir.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.core.application import Application
from orbis.core.exceptions import InvalidTargetError
from orbis.core.models.enums import TestType
from orbis.intelligence.findings import direct_match, evaluate, fingerprint, load_rules
from orbis.scope.rules import RuleAction
from orbis.sdk import OBS_FINDING, OBS_HOSTNAME, finding_observation, hostname_observation
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import Finding, Host, Hostname, ObservationRow, Scan

T0 = datetime(2026, 12, 1, tzinfo=UTC)


# ------------------------------------------------------------------ SDK kurucuları
def test_hostname_observation() -> None:
    o = hostname_observation("WWW.Example.COM.", "subfinder_jsonl@1", "line:1", source="crtsh")
    assert (o.type, o.subject_key, o.attributes) == (
        OBS_HOSTNAME,
        "www.example.com",
        {"source": "crtsh"},
    )
    with_ip = hostname_observation("a.example.com", "p@1", "l", ip="192.0.2.10")
    assert with_ip.attributes == {"ip": "192.0.2.10", "record_type": "USER"}
    for bad in ("-oX", "a b.example.com", ""):
        with pytest.raises(InvalidTargetError):
            hostname_observation(bad, "p@1", "l")


def test_finding_observation_validates() -> None:
    o = finding_observation(
        "nuclei:tech-detect",
        "nginx detected",
        "http://192.0.2.10/",
        "nuclei_jsonl@1",
        "line:1",
        severity="info",
        signal="direct",
        source_id="tech-detect:nginx",
        url="http://192.0.2.10/",
        tags=["tech"],
    )
    assert o.type == OBS_FINDING and o.subject_key == "http://192.0.2.10/"
    assert o.attributes["source_id"] == "tech-detect:nginx" and o.attributes["tags"] == ["tech"]
    assert direct_match(o.attributes) is not None
    for kwargs in ({"severity": "urgent"}, {"signal": "maybe"}):
        with pytest.raises(ValueError):
            finding_observation("t", "x", "http://192.0.2.10/", "p@1", "l", **kwargs)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        finding_observation("", "x", "http://192.0.2.10/", "p@1", "l")


def test_direct_match_is_strict_and_rules_cannot_shadow_it() -> None:
    attrs = {"type": "t", "title": "x", "location": "http://192.0.2.10/", "source_id": "s"}
    m = direct_match(attrs)
    assert m is not None and m.fingerprint == fingerprint("t", "http://192.0.2.10/", "s")
    assert m.rule.severity == "info" and m.rule.signal == "indirect"
    assert direct_match({**attrs, "severity": "urgent"}) is None
    assert direct_match({**attrs, "title": ""}) is None
    assert evaluate(OBS_FINDING, attrs, load_rules()) == [m]
    assert evaluate(OBS_HOSTNAME, {"source": "x"}, load_rules()) == []


# ------------------------------------------------------------------ veritabanı
def seed(app: Application, *obs: dict[str, Any], start: int = 0, tool: str = "plugin") -> None:
    def fn(s: Session) -> None:
        if s.get(Scan, "p1") is None:
            s.add(
                Scan(
                    id="p1",
                    short_id="9001",
                    tool_id=tool,
                    adapter_version="1",
                    tool_version=None,
                    profile="standard",
                    argv=[],
                    targets=[],
                    test_type="",
                    risk="",
                    state="COMPLETED",
                )
            )
            s.flush()
        rows = []
        for i, o in enumerate(obs):
            row = ObservationRow(
                scan_id="p1",
                locator=f"line:{start + i}",
                observed_at=T0 + timedelta(hours=start + i),
                type=o.type,
                subject_key=o.subject_key,
                attributes=o.attributes,
                parser_id=o.parser_id,
            )
            s.add(row)
            rows.append(row)
        s.flush()
        InventoryRepository(s).derive_from(rows)

    app.db.write(fn)
    app.scans.refresh_findings()
    app.scans.recompute_scope()


def names(app: Application) -> dict[str, str]:
    with app.db.session() as s:
        return {h.name: h.scope_status for h in s.scalars(select(Hostname))}


def test_passive_names_become_candidates_not_hosts(app: Application) -> None:
    seed(
        app,
        hostname_observation("dev.example.com", "subfinder_jsonl@1", "l", source="crtsh"),
        hostname_observation("www.example.com", "subfinder_jsonl@1", "l", source="dnsdumpster"),
    )
    assert names(app) == {"dev.example.com": "candidate", "www.example.com": "candidate"}
    with app.db.session() as s:
        assert s.scalars(select(Host)).all() == []  # IP'siz ad: host kanıtı değildir

    # Kullanıcı kapsamı genişletince adlar kapsama girer; öncesinde hiçbir taramanın girdisi değil
    app.scope.add_rule(
        app.scope.build_rule("*.example.com", RuleAction.INCLUDE, (TestType.PASSIVE,))
    )
    app.scans.recompute_scope()
    assert set(names(app).values()) == {"in_scope"}


def test_named_hostname_with_ip_still_links_host(app: Application) -> None:
    seed(app, hostname_observation("app.example.com", "nmap_xml@1", "l", ip="192.0.2.10"))
    with app.db.session() as s:
        host = s.scalar(select(Host).where(Host.ip == "192.0.2.10"))
        assert host is not None and host.hostnames == ["app.example.com"]


def _finding(signal: str = "direct", **kw: Any) -> Any:
    return finding_observation(
        "nuclei:exposed-panel",
        "Admin panel",
        "http://192.0.2.10/admin",
        "nuclei_jsonl@1",
        "line:1",
        severity=kw.pop("severity", "medium"),
        signal=signal,
        source_id="exposed-panel",
        url="http://192.0.2.10/admin",
        **kw,
    )


def findings(app: Application) -> list[Finding]:
    with app.db.session() as s:
        return list(s.scalars(select(Finding).order_by(Finding.short_id)))


def test_direct_finding_becomes_a_finding(app: Application) -> None:
    seed(app, _finding(description="Yönetim paneli erişilebilir."))
    [f] = findings(app)
    assert (f.type, f.title, f.severity, f.source_id, f.location) == (
        "nuclei:exposed-panel",
        "Admin panel",
        "medium",
        "exposed-panel",
        "http://192.0.2.10/admin",
    )
    assert f.confidence == "firm"  # araç koşulu doğrudan doğruladı
    assert f.description == "Yönetim paneli erişilebilir."

    seed(app, _finding(), start=3)  # aynı eşleşme tekrar: yeni kayıt yok
    assert len(findings(app)) == 1


def test_indirect_finding_is_tentative(app: Application) -> None:
    seed(app, _finding(signal="indirect", severity="low"))
    [f] = findings(app)
    assert (f.confidence, f.severity) == ("tentative", "low")


def test_invalid_raw_finding_row_creates_no_finding(app: Application) -> None:
    bad = _finding()
    attrs = {**bad.attributes, "severity": "catastrophic"}
    seed(app, type(bad)(bad.type, bad.subject_key, attrs, bad.locator, bad.parser_id))
    assert findings(app) == []


def test_finding_links_to_known_endpoint(app: Application) -> None:
    from orbis.sdk import endpoint_observation

    seed(app, endpoint_observation("http://192.0.2.10/admin", "nuclei_jsonl@1", "l", status=200))
    seed(app, _finding(), start=2)
    # /admin uç noktası çekirdek kural bulgusunu da üretir; burada plugin bulgusu sınanır
    [f] = [x for x in findings(app) if x.type == "nuclei:exposed-panel"]
    assert f.endpoint_id is not None and f.service_id is not None and f.host_id is not None
