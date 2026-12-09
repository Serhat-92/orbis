"""``builtin/select``: yalnızca bu çalışmanın taramalarından, yalnızca kapsam içi varlıklar."""

from __future__ import annotations

from pathlib import Path

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction, RuleKind
from orbis.storage.repositories.workflow_select import select_items


@pytest.fixture
def scanned(
    app: Application, fake_web_tools: Path, wordlist: Path
) -> tuple[Application, dict[str, str]]:
    tests = (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
    app.scope.add_rule(app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, tests))
    app.scope.add_rule(
        app.scope.build_rule("app.example.com", RuleAction.INCLUDE, tests, kind=RuleKind.DOMAIN)
    )
    ids: dict[str, str] = {}

    async def run(tool: str, target: str, **opts: object) -> str:
        p = await app.scans.prepare(tool, ScanRequest(targets=(target,), options=opts))
        assert p.allowed, p.rejection
        return (await app.scans.execute(p, approved_via="--yes")).short_id

    import asyncio

    ids["nmap"] = asyncio.run(run("nmap", "192.0.2.10"))
    ids["ffuf"] = asyncio.run(run("ffuf", "http://192.0.2.10:18080/", wordlist=str(wordlist)))
    ids["whatweb"] = asyncio.run(run("whatweb", "http://192.0.2.10:18080/"))
    ids["pinned"] = asyncio.run(run("whatweb", "http://app.example.com:18080/"))
    return app, ids


def test_select_each_entity(scanned: tuple[Application, dict[str, str]]) -> None:
    app, ids = scanned
    with app.db.session() as s:
        hosts = select_items(s, "host", [ids["nmap"]])
        assert [h.key for h in hosts] == ["192.0.2.10"]
        eps = select_items(s, "endpoint", [ids["ffuf"]], {"status_code": {"eq": 301}})
        assert {e.key for e in eps} >= {"http://192.0.2.10:18080/admin"}
        assert all(e.fields["status_code"] == 301 for e in eps)
        techs = select_items(s, "technology", [ids["whatweb"]], {"name": "nginx"})
        assert [t.fields["name"] for t in techs] == ["nginx"]
        names = select_items(s, "hostname", [ids["pinned"]])
        assert [n.key for n in names] == ["app.example.com"]
        # Başka bir taramanın varlıkları seçilmez (eski veri girmez)
        assert select_items(s, "endpoint", [ids["nmap"]]) == []
        assert select_items(s, "service", ["9999"]) == []
        with pytest.raises(ValueError):
            select_items(s, "finding", [ids["nmap"]])


def test_out_of_scope_entities_are_never_selected(
    scanned: tuple[Application, dict[str, str]],
) -> None:
    app, ids = scanned
    app.scope.add_rule(app.scope.build_rule("192.0.2.10", RuleAction.EXCLUDE))
    app.scope.add_rule(app.scope.build_rule("app.example.com", RuleAction.EXCLUDE))
    app.scans.recompute_scope()
    with app.db.session() as s:
        for entity, scan in (
            ("host", "nmap"),
            ("service", "nmap"),
            ("endpoint", "ffuf"),
            ("technology", "whatweb"),
            ("hostname", "pinned"),
        ):
            assert select_items(s, entity, [ids[scan]]) == [], entity
