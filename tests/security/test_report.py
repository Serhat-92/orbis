"""Rapor güvenliği: T8 (XSS/Markdown enjeksiyonu), T6 (maskeleme), T4 (yol)."""

from __future__ import annotations

from pathlib import Path

import pytest

from aracim.adapters.base import ScanRequest
from aracim.core.application import Application
from aracim.core.exceptions import InputError
from aracim.core.models.enums import TestType
from aracim.reporting.markdown import Code, md_escape
from aracim.scope.rules import RuleAction


@pytest.fixture
async def populated(app: Application, fake_web_tools: Path, wordlist: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    for tool, req in [
        ("nmap", ScanRequest(targets=("192.0.2.10",))),
        ("whatweb", ScanRequest(targets=("http://192.0.2.10:18080/",))),
        # Gerçek httpx lab çıktısı: başlık <script> içerir (kötü niyetli hedef, T8)
        ("httpx", ScanRequest(targets=("http://192.0.2.10:18080/",))),
        (
            "ffuf",
            ScanRequest(
                targets=("http://192.0.2.10:18080/",),
                options={"wordlist": str(wordlist)},
                raw_args=("-H", "Authorization: Bearer s3cr3t-token", "-H", "Cookie: sid=abc123"),
            ),
        ),
    ]:
        p = await app.scans.prepare(tool, req)
        await app.scans.execute(p, approved_via="--yes")
    return app


def test_md_escape() -> None:
    assert md_escape("<script>alert(1)</script>") == "&lt;script&gt;alert(1)&lt;/script&gt;"
    assert md_escape("a | b") == "a \\| b"
    assert md_escape("[x](javascript:alert(1))") == "\\[x\\](javascript:alert(1))"
    assert md_escape("\x1b]0;pwned\x07ok\nnew") == "ok new"
    assert md_escape(None) == "—"
    assert md_escape(Code("echo `id`")) == "`` echo `id` ``"


async def test_report_content(populated: Application) -> None:
    r = populated.reports.generate("md", "test")
    text = r.path.read_text()
    assert r.path.parent == populated.layout.reports_dir
    # T8: hedef kaynaklı başlık kaçışlanır
    assert "<script>" not in text and "&lt;script&gt;" in text
    # T6: hassas başlıklar maskelenir
    assert "s3cr3t-token" not in text and "abc123" not in text and "REDACTED" in text
    # Her keşif kanıt dosyasına ve komuta referans verir
    blocks = text.split("### D-")[1:]
    assert blocks
    for b in blocks:
        assert "**Kanıt:** `scans/" in b and "**Komut:** `" in b
    assert "<workspace>" in text and str(populated.layout.root) not in text
    assert "nginx 1.27.5" in text
    with populated.db.session() as s:
        from sqlalchemy import select

        from aracim.storage.tables import Report

        assert s.scalars(select(Report)).one().sha256 == r.sha256


@pytest.mark.parametrize("bad", ["../x", "/etc/passwd", "a/b", ".hidden", "x" * 80])
def test_report_name_traversal(app: Application, bad: str) -> None:
    with pytest.raises(InputError):
        app.reports.generate("md", bad)


def test_report_format_and_empty(app: Application) -> None:
    with pytest.raises(InputError):
        app.reports.generate("html")
    text = app.reports.generate("md").path.read_text()
    assert "Envanter boş" in text and "tanımlı değil" in text
