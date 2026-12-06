"""Kullanıcı düzeltmeleri: çelişki çözümü (8.4) ve birleştir/ayır (8.3)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.exceptions import InputError
from orbis.core.models.enums import TestType
from orbis.core.services.curation import _service_ref
from orbis.scope.rules import RuleAction
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import EntityAlias, Host, Hostname, ObservationRow, Scan, Service

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def seed(app: Application, *obs: dict[str, Any]) -> None:
    def fn(s: Session) -> None:
        for sid, tool in (("s1", "nmap"), ("s2", "whatweb")):
            if s.get(Scan, sid) is None:
                s.add(
                    Scan(
                        id=sid,
                        short_id=f"900{sid[1]}",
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
            row = ObservationRow(locator=f"l{i}", observed_at=T0 + timedelta(minutes=i), **o)
            s.add(row)
            rows.append(row)
        s.flush()
        InventoryRepository(s).derive_from(rows)

    app.db.write(fn)
    app.scans.recompute_scope()
    app.scans.refresh_correlation()


def nmap_host(ip: str) -> dict[str, Any]:
    return {
        "scan_id": "s1",
        "type": "host",
        "subject_key": ip,
        "parser_id": "nmap_xml@1",
        "attributes": {"ip": ip, "state": "up"},
    }


def conflict(app: Application) -> None:
    url = "http://192.0.2.10/"
    seed(
        app,
        {
            "scan_id": "s1",
            "type": "service",
            "subject_key": "192.0.2.10:tcp/80",
            "parser_id": "nmap_xml@1",
            "attributes": {
                "ip": "192.0.2.10",
                "transport": "tcp",
                "port": 80,
                "state": "open",
                "name": "http",
                "product": "Apache httpd",
                "version": "2.4.41",
            },
        },
        {
            "scan_id": "s2",
            "type": "endpoint",
            "subject_key": url,
            "parser_id": "whatweb_json@1",
            "attributes": {
                "url": url,
                "scheme": "http",
                "host": "192.0.2.10",
                "port": 80,
                "path": "/",
                "params": [],
                "status_code": 200,
                "ip": "192.0.2.10",
            },
        },
        {
            "scan_id": "s2",
            "type": "technology",
            "subject_key": f"{url}#nginx",
            "parser_id": "whatweb_json@1",
            "attributes": {"url": url, "name": "nginx", "raw_name": "nginx", "version": "1.18.0"},
        },
    )


def svc80(app: Application) -> Service:
    with app.db.session() as s:
        svc = s.scalar(select(Service).where(Service.port == 80))
        assert svc is not None
        return svc


# ------------------------------------------------------------------ servis başvurusu


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("192.0.2.10:tcp/80", ("192.0.2.10", "tcp", 80)),
        ("192.0.2.10:80", ("192.0.2.10", "tcp", 80)),
        ("192.0.2.10:udp/53", ("192.0.2.10", "udp", 53)),
        ("[2001:db8::1]:tcp/443", ("2001:db8::1", "tcp", 443)),
    ],
)
def test_service_ref(text: str, expected: tuple[str, str, int]) -> None:
    assert _service_ref(text) == expected


@pytest.mark.parametrize("text", ["192.0.2.10", "app.example.com:80", "192.0.2.10:99999", "x"])
def test_service_ref_invalid(text: str) -> None:
    with pytest.raises(InputError):
        _service_ref(text)


# ------------------------------------------------------------------ çözüm


def test_resolve_prefers_user_value_and_keeps_conflict(app: Application) -> None:
    conflict(app)
    assert svc80(app).product == "Apache httpd"
    out = app.curation.resolve("192.0.2.10:80", "product", "NGINX", note="ters vekil")
    assert out.value == "nginx"  # gözlenmiş gösterim değeri saklanır
    svc = svc80(app)
    assert svc.product == "nginx" and svc.conflicts == ["product"]
    # Yeni tarama sonrası yenileme çözümü korur
    app.scans.refresh_correlation()
    assert svc80(app).product == "nginx"
    events = [e for e in app.audit.read() if e["event"] == "conflict.resolved"]
    assert events and events[-1]["value"] == "nginx" and events[-1]["note"] == "ters vekil"

    app.curation.clear_resolution("192.0.2.10:tcp/80", "product")
    assert svc80(app).product == "Apache httpd"
    assert app.audit.read()[-1]["event"] == "conflict.resolution_cleared"
    with pytest.raises(InputError):
        app.curation.clear_resolution("192.0.2.10:tcp/80", "product")


def test_resolve_rejects_unobserved_value(app: Application) -> None:
    conflict(app)
    with pytest.raises(InputError) as e:
        app.curation.resolve("192.0.2.10:tcp/80", "product", "lighttpd")
    assert e.value.code == "E1013" and "Apache httpd" in (e.value.fix or "")
    with pytest.raises(InputError):
        app.curation.resolve("192.0.2.10:tcp/80", "name", "http")
    with pytest.raises(InputError):
        app.curation.resolve("192.0.2.10:tcp/81", "product", "nginx")


# ------------------------------------------------------------------ birleştir/ayır


def test_merge_is_reversible_and_never_widens_scope(app: Application) -> None:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.10", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    seed(app, nmap_host("192.0.2.10"), nmap_host("198.18.0.7"))

    def status() -> dict[str, str]:
        with app.db.session() as s:
            return {h.ip: h.scope_status for h in s.scalars(select(Host))}

    before = status()
    assert before == {"192.0.2.10": "in_scope", "198.18.0.7": "candidate"}
    out = app.curation.merge("192.0.2.10", "198.18.0.7", note="aynı makine, iki arayüz")
    assert (out.entity_type, out.canonical, out.alias) == ("host", "192.0.2.10", "198.18.0.7")
    app.scans.recompute_scope()
    assert status() == before  # birleştirme kapsam durumunu değiştirmez
    assert ("nmap", "198.18.0.7") not in {
        (s.adapter, s.target) for s in app.suggestions.compute({"nmap"})
    }

    with pytest.raises(InputError):
        app.curation.merge("192.0.2.10", "198.18.0.7")  # zaten birleşik
    with pytest.raises(InputError):
        app.curation.merge("198.18.0.7", "192.0.2.10")  # ters yön de reddedilir
    with pytest.raises(InputError):
        app.curation.merge("192.0.2.10", "192.0.2.10")
    with pytest.raises(InputError):
        app.curation.merge("192.0.2.10", "192.0.2.99")  # bilinmeyen kayıt

    app.curation.unmerge("198.18.0.7")
    with app.db.session() as s:
        assert s.scalars(select(EntityAlias)).all() == []
    events = [e["event"] for e in app.audit.read()]
    assert "asset.merged" in events and "asset.unmerged" in events
    with pytest.raises(InputError):
        app.curation.unmerge("198.18.0.7")


def test_merge_rejects_chains_and_type_mix(app: Application) -> None:
    seed(app, nmap_host("192.0.2.10"), nmap_host("192.0.2.11"), nmap_host("192.0.2.12"))
    app.curation.merge("192.0.2.10", "192.0.2.11")
    with pytest.raises(InputError, match="zincir"):
        app.curation.merge("192.0.2.11", "192.0.2.12")
    with pytest.raises(InputError, match="kanonik"):
        app.curation.merge("192.0.2.12", "192.0.2.10")
    with app.db.session() as s:
        s.add(Hostname(name="app.example.com", apex="example.com"))
        s.commit()
    with pytest.raises(InputError, match="aynı türden"):
        app.curation.merge("192.0.2.12", "app.example.com")


# ------------------------------------------------------------------ bitti tanımı (uçtan uca)


async def test_nmap_and_whatweb_same_service_one_record_two_sources(
    app: Application, fake_web_tools: Path
) -> None:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    for tool, target in (("nmap", "192.0.2.10"), ("whatweb", "http://192.0.2.10:18080/")):
        prep = await app.scans.prepare(tool, ScanRequest(targets=(target,)))
        assert prep.allowed, prep.rejection
        await app.scans.execute(prep, approved_via="--yes")
    view = app.inventory.show("192.0.2.10")
    http = [s for s in view.services if s.port == 18080]
    assert len(http) == 1
    assert {src.tool_id for src in view.service_sources[http[0].id]} == {"nmap", "whatweb"}
    assert http[0].product == "nginx" and http[0].conflicts == []


# ------------------------------------------------------------------ gösterim


def test_conflicts_and_merges_shown_in_views_and_report(app: Application) -> None:
    conflict(app)
    seed(app, nmap_host("192.0.2.11"))
    app.curation.merge("192.0.2.10", "192.0.2.11")

    view = app.inventory.show("192.0.2.10")
    svc = next(s for s in view.services if s.port == 80)
    [c] = view.conflicts[svc.id]
    assert c.short_name == "product" and c.alternatives[0].tool == "whatweb"
    assert view.aliases == ["192.0.2.11"] and view.merged_into is None
    assert app.inventory.show("192.0.2.11").merged_into == "192.0.2.10"

    text = app.reports.generate(name="r").path.read_text()
    assert (
        '⚠ çelişki (tcp/80): ürün: nmap "Apache httpd" (öncelikli · güvenilirlik tablosu)' in text
    )
    assert 'alternatif: whatweb "nginx" (\\#9002)' in text
    assert "Aynı varlık (birleştirilmiş): 192.0.2.11" in text
    assert "Birleştirildi → 192.0.2.10" in text

    app.curation.resolve("192.0.2.10:80", "product", "nginx")
    text = app.reports.generate(name="r2").path.read_text()
    assert 'ürün: whatweb "nginx" (öncelikli · kullanıcı çözümü)' in text


def test_assets_cli_resolve_merge_show(app: Application) -> None:
    from typer.testing import CliRunner

    from orbis.cli.main import app as cli
    from orbis.cli.state import STATE

    conflict(app)
    seed(app, nmap_host("192.0.2.11"))
    STATE._app, STATE.workspace = app, "lab"
    try:
        runner = CliRunner()

        def run(*args: str) -> str:
            r = runner.invoke(cli, list(args), catch_exceptions=False)
            assert r.exit_code == 0, r.output
            return r.output

        out = run("assets", "show", "192.0.2.10")
        assert "⚠ çelişki" in out and "nginx" in out
        assert "product" in run("assets", "list", "--type", "service")
        assert "kullanıcı çözümü" in run(
            "assets", "resolve", "192.0.2.10:tcp/80", "--attr", "product", "--value", "nginx"
        )
        assert "çözüm kaldırıldı" in run(
            "assets", "resolve", "192.0.2.10:tcp/80", "--attr", "product", "--clear"
        )
        assert "birleştirildi" in run("assets", "merge", "192.0.2.10", "192.0.2.11")
        hosts = {h["ip"]: h for h in json.loads(run("--json", "assets", "list"))}
        assert hosts["192.0.2.11"]["merged_into"] == "192.0.2.10"
        assert hosts["192.0.2.10"]["aliases"] == ["192.0.2.11"]
        assert "ayrıldı" in run("assets", "unmerge", "192.0.2.11")
        r = runner.invoke(cli, ["assets", "resolve", "192.0.2.10:80", "--attr", "product"])
        assert r.exit_code != 0
    finally:
        STATE._app = None
        STATE.workspace = None
