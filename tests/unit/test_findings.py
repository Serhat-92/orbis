"""Bulgu kuralları, parmak izi, tekrar birleştirme ve güven düzeyi (spec 7.6, 8.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.intelligence.findings import (
    FindingRuleError,
    can_transition,
    confidence,
    endpoint_record,
    evaluate,
    fingerprint,
    load_rules,
)
from orbis.scope.rules import RuleAction
from orbis.storage.repositories.findings import FindingRepository
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import EntityObservation, Finding, ObservationRow, Scan
from orbis.workflow.filters import FilterError

T0 = datetime(2026, 12, 1, tzinfo=UTC)
RULES = load_rules()


# ------------------------------------------------------------------ saf mantık


def test_endpoint_record_fields() -> None:
    r = endpoint_record({"url": "http://h/Admin/login", "path": "/Admin/login", "status_code": 200})
    assert r["segment"] == "admin" and r["basename"] == "login"
    assert endpoint_record({"url": "http://h/", "path": "/"})["segment"] == ""


def test_rules_match_and_locations() -> None:
    ep = {"url": "http://192.0.2.10/admin/", "path": "/admin/", "status_code": 403}
    [m] = evaluate("endpoint", ep, RULES)
    assert m.rule.id == "admin-interface" and m.location == "http://192.0.2.10/admin/"
    assert evaluate("endpoint", {**ep, "status_code": 404}, RULES) == []
    assert evaluate("endpoint", {**ep, "path": "/administration"}, RULES) == []

    tech = {
        "url": "http://192.0.2.10/x",
        "name": "nginx",
        "version": "1.27.5",
        "category": "web-server",
    }
    [t] = evaluate("technology", tech, RULES)
    assert t.rule.id == "server-version-disclosure"
    assert t.location == "http://192.0.2.10/#nginx"  # kaynak (origin) düzeyinde
    assert evaluate("technology", {**tech, "version": None}, RULES) == []
    assert evaluate("service", {"url": "x"}, RULES) == []


def test_fingerprint_is_stable_and_distinct() -> None:
    a = fingerprint("exposed-admin-interface", "http://h/admin/", "admin-interface")
    assert a == fingerprint("exposed-admin-interface", "http://h/admin/", "admin-interface")
    assert a != fingerprint("exposed-admin-interface", "http://h/admin", "admin-interface")
    assert len(a) == 64


def test_confidence_levels() -> None:
    assert confidence("indirect", {"ffuf"}, "open") == "tentative"
    assert confidence("indirect", {"ffuf", "httpx"}, "open") == "firm"
    assert confidence("direct", {"whatweb"}, "open") == "firm"
    assert confidence("indirect", {"ffuf"}, "confirmed") == "confirmed"
    assert confidence("indirect", {"ffuf"}, "false_positive") == "tentative"


def test_transitions() -> None:
    assert can_transition("open", "confirmed") and can_transition("confirmed", "resolved")
    assert can_transition("open", "false_positive") and can_transition("false_positive", "open")
    assert not can_transition("open", "resolved")
    assert not can_transition("resolved", "confirmed")


@pytest.mark.parametrize(
    "body",
    [
        "a: 1",
        "- {id: a, type: t, title: x, when: {observation: dns}}",
        "- {id: a, type: t, title: x, severity: urgent, when: {observation: endpoint}}",
        "- {id: a, type: t, title: x, when: {observation: endpoint, where: {host: {eq: x}}}}",
        "- {id: a, type: t, title: x, when: {observation: endpoint, where: {path: {re: x}}}}",
        "- {id: a, title: x, when: {observation: endpoint}}",
        "- {id: a, type: t, title: x, signal: maybe, when: {observation: endpoint}}",
        "- {id: a, type: t, title: x, when: {observation: endpoint}}\n"
        "- {id: a, type: t, title: x, when: {observation: endpoint}}",
    ],
)
def test_invalid_rule_files(tmp_path: Path, body: str) -> None:
    p = tmp_path / "f.yaml"
    p.write_text(body)
    with pytest.raises((FindingRuleError, FilterError)):
        load_rules(p)


# ------------------------------------------------------------------ veritabanı


def seed(app: Application, *obs: dict[str, Any], start: int = 0) -> None:
    def fn(s: Session) -> None:
        for sid, tool in (("s1", "ffuf"), ("s2", "httpx"), ("s3", "whatweb")):
            if s.get(Scan, sid) is None:
                s.add(
                    Scan(
                        id=sid,
                        short_id=f"800{sid[1]}",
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
                locator=f"l{start + i}", observed_at=T0 + timedelta(hours=start + i), **o
            )
            s.add(row)
            rows.append(row)
        s.flush()
        InventoryRepository(s).derive_from(rows)

    app.db.write(fn)
    app.scans.refresh_findings()


def ep(scan: str, parser: str, path: str, status: int) -> dict[str, Any]:
    url = f"http://192.0.2.10{path}"
    return {
        "scan_id": scan,
        "type": "endpoint",
        "subject_key": url,
        "parser_id": parser,
        "attributes": {
            "url": url,
            "scheme": "http",
            "host": "192.0.2.10",
            "port": 80,
            "path": path,
            "params": [],
            "status_code": status,
            "ip": "192.0.2.10",
        },
    }


def findings(app: Application) -> list[Finding]:
    with app.db.session() as s:
        return list(s.scalars(select(Finding).order_by(Finding.short_id)))


def test_same_fingerprint_is_one_record_with_supports(app: Application) -> None:
    seed(app, ep("s1", "ffuf_json@1", "/admin", 403))
    [f] = findings(app)
    assert (f.short_id, f.confidence, f.status, f.severity) == (
        "F-0001",
        "tentative",
        "open",
        "info",
    )
    assert f.endpoint_id is not None and f.service_id is not None and f.host_id is not None
    first = f.last_seen

    seed(app, ep("s2", "httpx_jsonl@1", "/admin", 403), start=5)
    [f] = findings(app)
    assert f.confidence == "firm"  # iki bağımsız araç, dolaylı işaret
    assert f.last_seen > first
    with app.db.session() as s:
        roles = sorted(
            r.role
            for r in s.scalars(
                select(EntityObservation).where(
                    EntityObservation.entity_type == "finding", EntityObservation.entity_id == f.id
                )
            )
        )
    assert roles == ["creates", "supports"]

    # Yeniden çalıştırma idempotenttir
    app.scans.refresh_findings()
    assert len(findings(app)) == 1


def test_distinct_locations_are_distinct_findings(app: Application) -> None:
    seed(
        app,
        ep("s1", "ffuf_json@1", "/admin", 301),
        ep("s1", "ffuf_json@1", "/admin/", 200),
        ep("s1", "ffuf_json@1", "/backup", 200),
        ep("s1", "ffuf_json@1", "/index.php", 200),
    )
    got = {(f.short_id, f.source_id, f.location) for f in findings(app)}
    assert got == {
        ("F-0001", "admin-interface", "http://192.0.2.10/admin"),
        ("F-0002", "admin-interface", "http://192.0.2.10/admin/"),
        ("F-0003", "backup-location", "http://192.0.2.10/backup"),
    }


async def test_every_finding_traces_to_evidence_chain(
    app: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    """Veri bütünlüğü (spec 16): her Finding → Observation → Evidence → komut."""
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    web = "http://192.0.2.10:18080/"
    for tool, opts in (("ffuf", {"wordlist": str(wordlist)}), ("whatweb", {})):
        prep = await app.scans.prepare(tool, ScanRequest(targets=(web,), options=opts))
        assert prep.allowed, prep.rejection
        await app.scans.execute(prep, approved_via="--yes")
    got = findings(app)
    assert {f.source_id for f in got} >= {
        "admin-interface",
        "backup-location",
        "server-version-disclosure",
    }
    with app.db.session() as s:
        repo = FindingRepository(s)
        for f in got:
            rows = repo.sources(f.id)
            assert rows, f.short_id
            for r in rows:
                assert r.evidence_id is not None
                scan = s.get(Scan, r.scan_id)
                assert scan is not None and scan.argv
