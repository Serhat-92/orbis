"""R5: araç kısmen başarısız olup 0 ile çıkınca coverage ``complete`` sayılmaz (Faz 4 dal 0).

Gerçek FFUF çıktıları (lab): ``ratelimited.json`` (bir yol 429), ``errors.stderr.log``
(10 isteğin 10'u hata, çıkış 0, sonuç yok). Sonraki diff'te bulunamayanlar REMOVED değil
UNVERIFIED olmalı.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.models.enums import TestType
from orbis.intelligence.coverage import COMPLETE, FAILED, PARTIAL, worst
from orbis.intelligence.diff import DiffStatus
from orbis.scope.rules import RuleAction

WEB = "http://192.0.2.10:18080/"


@pytest.fixture
def lab(app: Application) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    return app


def use(bindir: Path, tool: str, fixture: str | None = None, stderr: str | None = None) -> None:
    for kind, value in (("fixture", fixture), ("stderr", stderr)):
        marker = bindir / f"{kind}-{tool}"
        if value is None:
            marker.unlink(missing_ok=True)
        else:
            marker.write_text(value)


async def run(app: Application, tool: str, target: str, **opts: object) -> str:
    p = await app.scans.prepare(tool, ScanRequest(targets=(target,), options=opts))
    assert p.allowed, p.rejection
    return (await app.scans.execute(p, approved_via="--yes")).short_id


def results(app: Application, sid: str) -> set[str]:
    return {c.result for c in app.diffs.snapshot([sid]).coverage}


def test_worst() -> None:
    assert worst(COMPLETE, None) == COMPLETE
    assert worst(COMPLETE, PARTIAL) == PARTIAL
    assert worst(PARTIAL, FAILED, COMPLETE) == FAILED
    assert worst() == COMPLETE


async def test_ffuf_request_errors_make_coverage_partial(
    lab: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    first = await run(lab, "ffuf", WEB, wordlist=str(wordlist))
    assert results(lab, first) == {COMPLETE}
    # Gerçek durum: FFUF 0 ile çıktı, sonuç yok, stderr "Errors: 10"
    use(fake_web_tools, "ffuf", "ffuf/2.1/empty.json", "ffuf/2.1/errors.stderr.log")
    second = await run(lab, "ffuf", WEB, wordlist=str(wordlist))
    assert results(lab, second) == {PARTIAL}
    statuses = {e.status for e in lab.diffs.compare([first], [second]).entries}
    assert DiffStatus.REMOVED not in statuses and DiffStatus.UNVERIFIED in statuses


async def test_ffuf_429_is_not_an_endpoint_and_partial(
    lab: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    first = await run(lab, "ffuf", WEB, wordlist=str(wordlist))
    use(fake_web_tools, "ffuf", "ffuf/2.1/ratelimited.json", "ffuf/2.1/ratelimited.stderr.log")
    second = await run(lab, "ffuf", WEB, wordlist=str(wordlist))
    assert results(lab, second) == {PARTIAL}
    entries = {e.key: e.status for e in lab.diffs.compare([first], [second]).entries}
    assert "http://192.0.2.10:18080/slow" not in entries  # 429 hiçbir zaman endpoint değil
    assert entries["http://192.0.2.10:18080/backup"] is DiffStatus.UNVERIFIED
    assert entries["http://192.0.2.10:18080/admin"] is DiffStatus.UNCHANGED
    assert DiffStatus.REMOVED not in entries.values()


async def test_ffuf_clean_run_stays_complete(
    lab: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    use(fake_web_tools, "ffuf", "ffuf/2.1/basic.json", "ffuf/2.1/ratelimited.stderr.log")
    sid = await run(lab, "ffuf", WEB, wordlist=str(wordlist))  # Errors: 0, 429 yok
    assert results(lab, sid) == {COMPLETE}


async def test_gobuster_error_lines_make_coverage_partial(
    lab: Application, fake_web_tools: Path, wordlist: Path
) -> None:
    use(fake_web_tools, "gobuster", stderr="synthetic/gobuster/errors.stderr.log")
    sid = await run(lab, "gobuster", WEB, wordlist=str(wordlist))
    assert results(lab, sid) == {PARTIAL}


@pytest.mark.parametrize("tool", ["whatweb", "httpx"])
async def test_unanswered_target_is_failed(
    lab: Application, fake_web_tools: Path, tool: str
) -> None:
    """Fixture yalnızca :18080 için yanıt içerir; :8080 hedefi yanıtsız kalmıştır."""
    answered = await run(lab, tool, WEB)
    assert results(lab, answered) == {COMPLETE}
    silent = await run(lab, tool, "http://192.0.2.10:8080/")
    assert results(lab, silent) == {FAILED}
