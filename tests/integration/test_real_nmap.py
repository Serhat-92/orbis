"""Gerçek Nmap ile localhost taraması (yalnızca 127.0.0.1, kendi makineniz)."""

from __future__ import annotations

import shutil

import pytest

from aracim.adapters.base import ScanRequest
from aracim.core.application import Application
from aracim.core.models.enums import ParseStatus, ScanState, TestType
from aracim.scope.rules import RuleAction

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("nmap") is None, reason="nmap kurulu değil"),
]


async def test_localhost_fast_scan(app: Application) -> None:
    app.scope.add_rule(
        app.scope.build_rule("127.0.0.1", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    req = ScanRequest(targets=("127.0.0.1",), options={"ports": "1-1024"})
    prepared = await app.scans.prepare("nmap", req)
    assert prepared.allowed, prepared.rejection
    outcome = await app.scans.execute(prepared, approved_via="--yes")
    assert outcome.state is ScanState.COMPLETED
    assert outcome.parse_status is ParseStatus.OK
    assert [h.ip for h in app.inventory.hosts()] == ["127.0.0.1"]
