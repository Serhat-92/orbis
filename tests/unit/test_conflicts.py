"""Çelişen bilgiler ve kaynak güvenilirliği (spec 8.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from orbis.intelligence.correlation import (
    Claim,
    decide,
    latest_per_tool,
    load_reliability,
    value_key,
)
from orbis.storage.database import Database
from orbis.storage.repositories.correlation import CorrelationRepository
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import EntityObservation, ObservationRow, Scan, Service, Technology

T0 = datetime(2026, 12, 1, tzinfo=UTC)
RULES = load_reliability()


def claim(attr: str, value: str, tool: str, minutes: int = 0) -> Claim:
    return Claim(attr, value, tool, f"{tool}-{value}-{minutes}", T0 + timedelta(minutes=minutes))


# ------------------------------------------------------------------ saf mantık


def test_reliability_file_is_valid() -> None:
    assert RULES["service.product"][0] == "nmap"
    assert RULES["endpoint.status_code"] == "latest"


def test_aliases_are_not_conflicts() -> None:
    assert value_key("service.product", "Apache httpd") == value_key("service.product", "apache2")
    v = decide(
        "service.product",
        [
            claim("service.product", "Apache httpd", "nmap"),
            claim("service.product", "apache2", "whatweb"),
        ],
        RULES["service.product"],
    )
    assert not v.conflict and v.primary is not None and v.primary.tool == "nmap"


def test_conflict_priority_and_alternatives() -> None:
    v = decide(
        "service.product",
        [
            claim("service.product", "nginx", "whatweb", 5),
            claim("service.product", "Apache httpd", "nmap", 1),
        ],
        RULES["service.product"],
    )
    assert v.conflict
    assert (
        v.primary is not None and v.primary.value == "Apache httpd"
    )  # nmap öncelikli, daha eski olsa da
    assert [a.value for a in v.alternatives] == ["nginx"]


def test_user_resolution_wins_but_only_for_observed_values() -> None:
    claims = [
        claim("service.product", "nginx", "whatweb"),
        claim("service.product", "Apache httpd", "nmap"),
    ]
    v = decide("service.product", claims, RULES["service.product"], resolution="NGINX")
    assert v.resolved_by_user and v.primary is not None and v.primary.tool == "whatweb"
    assert v.conflict  # çelişki görünür kalır; yalnızca öncelik değişir
    unknown = decide("service.product", claims, RULES["service.product"], resolution="lighttpd")
    assert (
        not unknown.resolved_by_user
        and unknown.primary is not None
        and unknown.primary.tool == "nmap"
    )


def test_only_latest_claim_per_tool_counts() -> None:
    claims = [
        claim("service.state", "filtered", "nmap", 1),
        claim("service.state", "open", "nmap", 9),
    ]
    assert [c.value for c in latest_per_tool(claims)] == ["open"]
    assert not decide("service.state", claims, RULES["service.state"]).conflict


def test_latest_rule() -> None:
    v = decide(
        "endpoint.status_code",
        [
            claim("endpoint.status_code", "200", "ffuf", 1),
            claim("endpoint.status_code", "403", "httpx", 9),
        ],
        "latest",
    )
    assert v.primary is not None and v.primary.value == "403" and v.conflict


# ------------------------------------------------------------------ veritabanı


@pytest.fixture
def db(tmp_path: Path):  # type: ignore[no-untyped-def]
    d = Database(tmp_path / "project.db")
    d.initialize()

    def fn(s):  # type: ignore[no-untyped-def]
        for sid, tool in (("s1", "nmap"), ("s2", "whatweb"), ("s3", "httpx")):
            s.add(
                Scan(
                    id=sid,
                    short_id=f"000{sid[1]}",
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

    d.write(fn)
    yield d
    d.dispose()


def svc_obs(
    port: int,
    state: str = "open",
    product: str | None = "Apache httpd",
    version: str | None = "2.4.41",
) -> dict[str, Any]:
    return {
        "scan_id": "s1",
        "type": "service",
        "subject_key": f"192.0.2.10:tcp/{port}",
        "parser_id": "nmap_xml@1",
        "attributes": {
            "ip": "192.0.2.10",
            "transport": "tcp",
            "port": port,
            "state": state,
            "name": "http",
            "product": product,
            "version": version,
        },
    }


def web_obs(
    scan: str, parser: str, port: int, techs: list[tuple[str, str | None, str | None]]
) -> list[dict[str, Any]]:
    url = f"http://192.0.2.10:{port}/" if port != 80 else "http://192.0.2.10/"
    out = [
        {
            "scan_id": scan,
            "type": "endpoint",
            "subject_key": url,
            "parser_id": parser,
            "attributes": {
                "url": url,
                "scheme": "http",
                "host": "192.0.2.10",
                "port": port,
                "path": "/",
                "params": [],
                "status_code": 200,
                "ip": "192.0.2.10",
            },
        }
    ]
    for name, version, category in techs:
        out.append(
            {
                "scan_id": scan,
                "type": "technology",
                "subject_key": f"{url}#{name}",
                "parser_id": parser,
                "attributes": {
                    "url": url,
                    "name": name,
                    "raw_name": name,
                    "version": version,
                    "category": category,
                },
            }
        )
    return out


def run(db: Database, *obs: dict[str, Any]) -> None:
    def fn(s):  # type: ignore[no-untyped-def]
        rows = []
        for i, o in enumerate(obs):
            row = ObservationRow(locator=f"l{i}", observed_at=T0 + timedelta(minutes=i), **o)
            s.add(row)
            rows.append(row)
        s.flush()
        InventoryRepository(s).derive_from(rows)
        CorrelationRepository(s).refresh()

    db.write(fn)


def service(db: Database, port: int) -> tuple[Service, dict[str, Any]]:
    with db.session() as s:
        svc = s.scalar(select(Service).where(Service.port == port))
        assert svc is not None
        views = CorrelationRepository(s).service_views(svc)
        return svc, views


def test_product_conflict_flagged_nmap_preferred(db: Database) -> None:
    """Spec 8.4 örneği: Nmap 'Apache httpd 2.4.41', WhatWeb 'nginx' → çelişki, Nmap öncelikli."""
    run(db, svc_obs(80), *web_obs("s2", "whatweb_json@1", 80, [("nginx", "1.18.0", "web-server")]))
    svc, views = service(db, 80)
    assert svc.conflicts == ["product"]
    assert svc.product == "Apache httpd" and svc.version == "2.4.41"
    assert [a.value for a in views["service.product"].alternatives] == ["nginx"]
    assert not views["service.version"].conflict  # farklı ürünlerin sürümleri karşılaştırılmaz


def test_same_service_one_record_two_sources(db: Database) -> None:
    """Faz 3 bitti tanımı: iki araçtan gelen aynı servis tek kayıt, iki kaynak."""
    run(
        db,
        svc_obs(18080, product="nginx", version="1.27.5"),
        *web_obs("s2", "whatweb_json@1", 18080, [("nginx", "1.27.5", None)]),
    )
    with db.session() as s:
        services = s.scalars(select(Service)).all()
        assert len(services) == 1
        tools = {
            r.parser_id
            for r in s.scalars(
                select(ObservationRow)
                .join(EntityObservation, EntityObservation.observation_id == ObservationRow.id)
                .where(
                    EntityObservation.entity_type == "service",
                    EntityObservation.entity_id == services[0].id,
                )
            )
        }
    assert tools == {"nmap_xml@1", "whatweb_json@1"}
    assert services[0].conflicts == []  # aynı ürün ve sürüm: çelişki yok


def test_state_conflict_filtered_vs_http_response(db: Database) -> None:
    run(
        db,
        svc_obs(8080, state="filtered", product=None, version=None),
        *web_obs("s3", "httpx_jsonl@1", 8080, []),
    )
    svc, views = service(db, 8080)
    assert "state" in svc.conflicts
    assert svc.state == "filtered"  # doğrudan port sondası (nmap) öncelikli
    assert {a.tool for a in views["service.state"].alternatives} == {"httpx"}


def test_technology_version_priority(db: Database) -> None:
    run(
        db,
        *web_obs("s3", "httpx_jsonl@1", 80, [("nginx", "1.18.1", "web-server")]),
        *web_obs("s2", "whatweb_json@1", 80, [("nginx", "1.18.0", None)]),
    )
    with db.session() as s:
        tech = s.scalar(select(Technology).where(Technology.name == "nginx"))
        assert tech is not None and tech.version == "1.18.0"  # whatweb > httpx
