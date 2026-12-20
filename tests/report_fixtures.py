"""Rapor testleri için zengin, deterministik workspace (sahte araçlar; 192.0.2.0/24).

İçerik: nmap (lab), whatweb, httpx (başlıkta <script> — kötü niyetli hedef, T8), ffuf
(Authorization/Cookie başlıklarıyla — T6), dar ikinci nmap (Değişiklikler bölümü), bulgu durum
notu ve bir workflow özeti.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction

WORKFLOW_SUMMARY: dict[str, Any] = {
    "run": "R-0001",
    "workflow": "web-recon-basic v1",
    "tasks": [
        {"task": "services", "status": "COMPLETED", "attempts": 1, "scan": "0001", "reason": ""},
        {
            "task": "dirs[192.0.2.10:tcp/18080]",
            "status": "DECLINED",
            "attempts": 0,
            "scan": None,
            "reason": "<b>kullanıcı</b> reddetti",
        },
    ],
}


async def build(app: Application, bindir: Path, wordlist: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    steps: list[tuple[str, ScanRequest]] = [
        ("nmap", ScanRequest(targets=("192.0.2.10",))),
        ("whatweb", ScanRequest(targets=("http://192.0.2.10:18080/",))),
        ("httpx", ScanRequest(targets=("http://192.0.2.10:18080/",))),
        (
            "ffuf",
            ScanRequest(
                targets=("http://192.0.2.10:18080/",),
                options={"wordlist": str(wordlist)},
                raw_args=("-H", "Authorization: Bearer s3cr3t-token", "-H", "Cookie: sid=abc123"),
            ),
        ),
    ]
    for tool, req in steps:
        p = await app.scans.prepare(tool, req)
        await app.scans.execute(p, approved_via="--yes")
    (bindir / "nmap-fixture").write_text("synthetic/nmap/7.993/lab_narrow_18080.xml")
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    await app.scans.execute(p, approved_via="--yes")
    app.findings.set_status("F-0002", "false_positive", note="özel 404 <i>sayfası</i>")
    return app


_TS = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?( UTC|\+00:00|Z)?")
_SHA = re.compile(r"\b[0-9a-f]{64}\b")


def normalize(text: str, tmp: Path) -> str:
    """Zaman damgaları, geçici dizin, sürüm ve SHA-256 değerleri golden karşılaştırması için
    sabitlenir; geri kalan her karakter karşılaştırılır."""
    out = text.replace(str(tmp.resolve()), "<tmp>").replace(str(tmp), "<tmp>")
    out = _TS.sub("<ts>", out)
    out = _SHA.sub("<sha256>", out)
    out = re.sub(r'"platform_version": "[^"]+"', '"platform_version": "<version>"', out)
    # Ön sürüm eki de (1.0.0rc1, 1.0.0b2): golden sürümden bağımsız kalır.
    return re.sub(r"orbis \d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?", "orbis <version>", out)
