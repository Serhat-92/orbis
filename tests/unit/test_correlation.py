"""Seviye 2 korelasyon (spec 8.2) ve kapsam durumu (spec 10.5): Hostname ↔ Host bağlantıları."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from orbis.core.models.enums import TestType
from orbis.scope.evaluator import ScopeEvaluator
from orbis.scope.rules import RuleAction, RuleKind, ScopeRule
from orbis.storage.database import Database
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import (
    EntityObservation,
    Host,
    Hostname,
    HostnameResolution,
    ObservationRow,
    Scan,
)


@pytest.fixture
def db(tmp_path: Path):  # type: ignore[no-untyped-def]
    d = Database(tmp_path / "project.db")
    d.initialize()
    d.write(
        lambda s: s.add(
            Scan(
                id="s1",
                short_id="0001",
                tool_id="dnsx",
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
    )
    yield d
    d.dispose()


def dns(
    name: str,
    *,
    a: list[str] = (),
    aaaa: list[str] = (),
    cname: list[str] = (),  # type: ignore[assignment]
    rcode: str = "NOERROR",
    wildcard: bool = False,
    probe: bool = False,
) -> dict[str, Any]:
    return {
        "type": "dns_resolution",
        "subject_key": name,
        "attributes": {
            "name": name,
            "rcode": rcode,
            "a": list(a),
            "aaaa": list(aaaa),
            "cname": list(cname),
            "wildcard": wildcard,
            "probe": probe,
        },
        "parser_id": "dnsx_jsonl@1",
    }


def derive(db: Database, *obs: dict[str, Any]) -> dict[str, int]:
    def fn(s):  # type: ignore[no-untyped-def]
        rows = []
        for i, o in enumerate(obs):
            row = ObservationRow(scan_id="s1", locator=f"line:{i}", **o)
            s.add(row)
            rows.append(row)
        s.flush()
        return InventoryRepository(s).derive_from(rows)

    return db.write(fn)


def test_dns_answer_links_hostname_to_host(db: Database) -> None:
    stats = derive(db, dns("web.lab.example", a=["192.0.2.10"]))
    assert stats["hostnames_created"] == 1 and stats["resolutions_created"] == 1
    with db.session() as s:
        hn = s.scalar(select(Hostname))
        assert hn is not None and hn.name == "web.lab.example" and hn.apex == "lab.example"
        link = s.scalar(select(HostnameResolution))
        assert link is not None and link.record_type == "A"
        host = s.get(Host, link.host_id)
        assert host is not None and host.ip == "192.0.2.10" and "web.lab.example" in host.hostnames
        roles = {(e.entity_type, e.role) for e in s.scalars(select(EntityObservation))}
        assert roles == {
            ("hostname", "creates"),
            ("host", "supports"),
        }  # bağlama, birleştirme değil


def test_cname_chain_aaaa_and_repeat_observation(db: Database) -> None:
    derive(
        db,
        dns("alias.lab.example", a=["192.0.2.10"], cname=["web.lab.example"]),
        dns("v6.lab.example", aaaa=["2001:db8::10"]),
    )
    stats = derive(db, dns("alias.lab.example", a=["192.0.2.10"], cname=["web.lab.example"]))
    assert stats["hostnames_created"] == 0 and stats["resolutions_created"] == 0
    with db.session() as s:
        alias = s.scalar(select(Hostname).where(Hostname.name == "alias.lab.example"))
        assert alias is not None and alias.cname_chain == ["web.lab.example"]
        types = {r.record_type for r in s.scalars(select(HostnameResolution))}
        assert types == {"A", "AAAA"}
        assert s.scalars(
            select(EntityObservation).where(EntityObservation.entity_id == alias.id)
        ).all()


def test_wildcard_and_probe_records_create_no_hosts(db: Database) -> None:
    derive(
        db,
        dns("orbis-wildcard-probe-q7x2.wild.lab.example", a=["192.0.2.10"], probe=True),
        dns("a.wild.lab.example", a=["192.0.2.10"], wildcard=True),
        dns("missing.lab.example", rcode="NXDOMAIN"),
    )
    with db.session() as s:
        names = {h.name: h for h in s.scalars(select(Hostname))}
        assert set(names) == {"a.wild.lab.example", "missing.lab.example"}  # sonda varlık değil
        assert names["a.wild.lab.example"].wildcard is True
        assert names["missing.lab.example"].last_rcode == "NXDOMAIN"
        assert s.scalars(select(Host)).all() == []  # wildcard yanıtı host kanıtı değil


def test_nmap_ptr_and_httpx_answers_also_link(db: Database) -> None:
    ptr = {
        "type": "hostname",
        "subject_key": "web.lab.example",
        "attributes": {"ip": "192.0.2.10", "record_type": "PTR"},
        "parser_id": "nmap_xml@1",
    }
    ep = {
        "type": "endpoint",
        "subject_key": "http://app.lab.example:18080/",
        "attributes": {
            "url": "http://app.lab.example:18080/",
            "scheme": "http",
            "host": "app.lab.example",
            "port": 18080,
            "path": "/",
            "params": [],
            "ip": "192.0.2.10",
        },
        "parser_id": "httpx_jsonl@1",
    }
    derive(db, ptr, ep)
    with db.session() as s:
        links = {
            (s.get(Hostname, r.hostname_id).name, r.record_type)  # type: ignore[union-attr]
            for r in s.scalars(select(HostnameResolution))
        }
    assert links == {("web.lab.example", "PTR"), ("app.lab.example", "HTTP")}


def rules() -> list[ScopeRule]:
    return [
        ScopeRule(
            id="w",
            action=RuleAction.INCLUDE,
            kind=RuleKind.WILDCARD,
            value="*.lab.example",
            tests=(TestType.ACTIVE_DISCOVERY,),
        ),
        ScopeRule(id="i", action=RuleAction.INCLUDE, kind=RuleKind.IP, value="192.0.2.10"),
        ScopeRule(id="p", action=RuleAction.INCLUDE, kind=RuleKind.PORT, value="18080"),
        ScopeRule(id="x", action=RuleAction.EXCLUDE, kind=RuleKind.DOMAIN, value="vpn.lab.example"),
    ]


def test_recompute_scope_statuses(db: Database) -> None:
    derive(
        db,
        dns("web.lab.example", a=["192.0.2.10"]),
        dns("ext.lab.example", a=["198.51.100.7"]),
        dns("vpn.lab.example", a=["192.0.2.10"]),
        dns("svc.partner.example", a=["192.0.2.10"]),
        dns("x.wild.partner.example", a=["198.51.100.9"], wildcard=True),
    )
    ev = ScopeEvaluator(rules(), resolver=None)
    counts = db.write(lambda s: InventoryRepository(s).recompute_scope(ev.target_status))
    with db.session() as s:
        host = {h.ip: h.scope_status for h in s.scalars(select(Host))}
        name = {h.name: h.scope_status for h in s.scalars(select(Hostname))}
    # Port kuralı varlık durumunu etkilemez (işlem kararı değil)
    assert host == {"192.0.2.10": "in_scope", "198.51.100.7": "candidate"}
    assert name["web.lab.example"] == "in_scope"
    assert name["ext.lab.example"] == "in_scope"  # ad kapsamda; IP'si aday
    assert name["vpn.lab.example"] == "excluded"
    # Spec 8.3: kapsam içi host'a çözümlenmek adı kapsama almaz
    assert name["svc.partner.example"] == "candidate"
    # Wildcard altındaki kapsam dışı ad aday listesine toplu düşmez
    assert name["x.wild.partner.example"] == "out_of_scope"
    assert counts["candidate"] == 2
