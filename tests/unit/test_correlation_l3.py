"""Korelasyon Seviye 3 (spec 8.2; Faz 7 dal 5): eşik, kullanıcı kararı, sızmazlık.

Gerçek lab çıktısı ``tests/fixtures/httpx/1.13/l3.jsonl`` (sahte httpx üzerinden): 192.0.2.10 ve
192.0.2.11 aynı uygulamayı (A) aynı sertifika, gövde ve favicon ile sunar; 192.0.2.11 ayrıca
farklı bir uygulama (B) sunar.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select

from orbis.core.application import Application
from orbis.core.exceptions import InputError
from orbis.core.models.enums import TestType
from orbis.intelligence.similarity import MIN_BODY_BYTES, candidates, entity_signals
from orbis.scope.rules import RuleAction
from orbis.storage.tables import CorrelationSuggestion, EntityAlias
from tests.conftest import FIXTURES

L3 = FIXTURES / "httpx/1.13/l3.jsonl"
SRC = Path(__file__).parents[2] / "src" / "orbis"
TLS, BODY, FAV = "1" * 64, "2" * 64, "3" * 64


def ep(host: str, port: int = 443, path: str = "/", **attrs: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "host": host,
        "port": port,
        "path": path,
        "status_code": 200,
        "content_length": 1000,
    }
    base.update(attrs)
    return base


def pairs(endpoints: list[dict[str, Any]], kinds: dict[str, str] | None = None) -> list[Any]:
    signals = entity_signals(endpoints)
    types = kinds or {h: "host" for h in signals}
    return [(c.a, c.b, c.strong) for c in candidates(signals, types)]


# ------------------------------------------------------------------ eşik (saf hesap)
def test_two_independent_strong_signals_suggest() -> None:
    eps = [
        ep("192.0.2.10", tls_fingerprint_sha256=TLS, body_sha256=BODY),
        ep("192.0.2.11", tls_fingerprint_sha256=TLS, body_sha256=BODY),
    ]
    assert pairs(eps) == [("192.0.2.10", "192.0.2.11", 2)]


def test_one_strong_signal_plus_all_weak_signals_is_never_enough() -> None:
    weak = {"title": "Login", "webserver": "nginx/1.27.5"}
    eps = [
        ep("192.0.2.10", body_sha256=BODY, **weak),
        ep("192.0.2.11", body_sha256=BODY, **weak),
    ]
    assert pairs(eps) == []


def test_body_hash_alone_or_short_body_does_not_count() -> None:
    short = MIN_BODY_BYTES - 1
    eps = [
        ep("192.0.2.10", tls_fingerprint_sha256=TLS, body_sha256=BODY, content_length=short),
        ep("192.0.2.11", tls_fingerprint_sha256=TLS, body_sha256=BODY, content_length=short),
    ]
    assert pairs(eps) == []  # kısa gövde güçlü sayılmaz → tek güçlü işaret


@pytest.mark.parametrize("over", [{"status_code": 404}, {"status_code": 302}, {"path": "/x"}])
def test_body_only_counts_for_root_200(over: dict[str, Any]) -> None:
    eps = [
        ep("192.0.2.10", tls_fingerprint_sha256=TLS, body_sha256=BODY, **over),
        ep("192.0.2.11", tls_fingerprint_sha256=TLS, body_sha256=BODY, **over),
    ]
    assert pairs(eps) == []


def test_identical_404_favicon_pages_do_not_add_a_signal() -> None:
    """Aynı sertifika + aynı (varsayılan) 404 favicon sayfası: 404 favicon sinyali değildir."""
    from orbis.parsers.httpx_jsonl_v2 import l3_attributes

    not_found = {
        "status_code": 404,
        "content_type": "text/html",
        "content_length": 153,
        "hash": {"body_sha256": FAV},
    }
    eps = []
    for host in ("192.0.2.10", "192.0.2.11"):
        rec = {"url": f"https://{host}/favicon.ico", **not_found}
        eps.append(ep(host, path="/favicon.ico", **not_found, **l3_attributes(rec)))
        eps.append(ep(host, tls_fingerprint_sha256=TLS))
    assert all("favicon_sha256" not in e for e in eps)
    assert pairs(eps) == []


def test_common_values_degrade_to_weak() -> None:
    """Üçten fazla kayıtta görülen değer (joker sertifika, varsayılan sayfa) zayıfa düşer."""
    eps = [ep(f"192.0.2.{i}", tls_fingerprint_sha256=TLS, body_sha256=BODY) for i in (1, 2, 3)]
    assert pairs(eps) == []
    eps.append(ep("192.0.2.1", favicon_sha256=FAV, path="/favicon.ico"))
    eps.append(ep("192.0.2.2", favicon_sha256=FAV, path="/favicon.ico"))
    assert pairs(eps) == []  # favicon güçlü ama tls/body yaygın: yine tek güçlü işaret


def test_types_must_match() -> None:
    eps = [
        ep("192.0.2.10", tls_fingerprint_sha256=TLS, body_sha256=BODY),
        ep("app.example.com", tls_fingerprint_sha256=TLS, body_sha256=BODY),
    ]
    assert pairs(eps, {"192.0.2.10": "host", "app.example.com": "hostname"}) == []


# ------------------------------------------------------------------ servis ve karar
@pytest.fixture
def scanned(app: Application) -> Application:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    app.scans.import_file("httpx", L3)
    return app


def _aliases(app: Application) -> list[tuple[str, str]]:
    with app.db.session() as s:
        return [(a.alias_id, a.canonical_id) for a in s.scalars(select(EntityAlias))]


def test_lab_output_suggests_the_same_app_only(scanned: Application) -> None:
    (sug,) = scanned.correlation_suggestions.list()
    assert (sug.short_id, sug.a, sug.b, sug.state) == ("S-0001", "192.0.2.10", "192.0.2.11", "open")
    assert {s["kind"] for s in sug.signals if s["strength"] == "strong"} == {
        "tls",
        "body",
        "favicon",
    }
    # yeniden hesap aynı öneriyi verir (kimlik sabit), birleştirme yapılmaz
    assert [v.short_id for v in scanned.correlation_suggestions.list()] == ["S-0001"]
    assert _aliases(scanned) == []


def test_accept_merges_in_the_same_transaction(scanned: Application) -> None:
    scanned.correlation_suggestions.list()
    out = scanned.correlation_suggestions.accept("S-0001", canonical="192.0.2.11", note="lab")
    assert out.state == "accepted" and out.canonical == "192.0.2.11" and out.actor
    assert len(_aliases(scanned)) == 1
    assert scanned.correlation_suggestions.list() == []
    (acc,) = scanned.correlation_suggestions.list("accepted")
    assert acc.short_id == "S-0001"
    with pytest.raises(InputError):
        scanned.correlation_suggestions.accept("S-0001")  # karar zaten verildi
    # ayrılsa bile kabul edilmiş çift yeniden önerilmez (kullanıcı kararı)
    scanned.curation.unmerge("192.0.2.10")
    assert scanned.correlation_suggestions.list() == []
    log = scanned.layout.audit_log.read_text(encoding="utf-8")
    assert "correlation.suggestion.accepted" in log


def test_accept_rolls_back_when_the_decision_cannot_be_written(
    scanned: Application, monkeypatch: pytest.MonkeyPatch
) -> None:
    scanned.correlation_suggestions.list()
    import orbis.core.services.correlation_suggestions as mod

    def boom() -> object:
        raise RuntimeError("yazılamadı")

    monkeypatch.setattr(mod, "utcnow", boom)  # birleştirme yazıldıktan SONRA hata
    with pytest.raises(RuntimeError):
        scanned.correlation_suggestions.accept("S-0001")
    assert _aliases(scanned) == []  # aynı işlem: birleştirme de geri alındı
    monkeypatch.undo()
    assert [v.state for v in scanned.correlation_suggestions.list()] == ["open"]


def test_accept_refuses_a_canonical_outside_the_pair(scanned: Application) -> None:
    scanned.correlation_suggestions.list()
    with pytest.raises(InputError):
        scanned.correlation_suggestions.accept("S-0001", canonical="192.0.2.99")
    assert _aliases(scanned) == []


def test_reject_is_permanent(scanned: Application) -> None:
    scanned.correlation_suggestions.list()
    out = scanned.correlation_suggestions.reject("S-0001", note="farklı müşteri")
    assert out.state == "rejected" and out.note == "farklı müşteri"
    scanned.scans.import_file("httpx", L3)  # aynı işaretler yeniden gözlenir
    assert scanned.correlation_suggestions.list() == []
    assert [v.short_id for v in scanned.correlation_suggestions.list("rejected")] == ["S-0001"]
    assert _aliases(scanned) == []
    with scanned.db.session() as s:
        assert s.scalar(select(func.count()).select_from(CorrelationSuggestion)) == 1


def test_already_merged_pairs_are_not_suggested(scanned: Application) -> None:
    scanned.curation.merge("192.0.2.10", "192.0.2.11")
    assert scanned.correlation_suggestions.list() == []


def test_unknown_suggestion_and_state(scanned: Application) -> None:
    with pytest.raises(InputError):
        scanned.correlation_suggestions.reject("S-9999")
    with pytest.raises(InputError):
        scanned.correlation_suggestions.list("maybe")


# ------------------------------------------------------------------ öneri hiçbir taramanın girdisi değil
ALLOWED = {
    "core/services/correlation_suggestions.py",
    "intelligence/similarity.py",  # saf hesap; veritabanına erişmez (yalnızca belge metni)
    "core/application.py",
    "storage/tables.py",
    "cli/commands/assets.py",
    "tui/panes/assets.py",
}


def test_suggestions_are_read_only_by_their_own_service_cli_and_tui() -> None:
    """Kapsam, tarama, workflow, sonraki tarama önerileri ve raporlar öneri tablosunu okumaz."""
    pattern = re.compile(r"CorrelationSuggestion|correlation_suggestions")
    users = {
        str(p.relative_to(SRC))
        for p in SRC.rglob("*.py")
        if "migrations" not in p.parts and pattern.search(p.read_text(encoding="utf-8"))
    }
    assert users <= ALLOWED, users - ALLOWED


async def test_open_or_accepted_suggestion_does_not_widen_scope_or_scans(app: Application) -> None:
    """Kapsam dışı kayıt öneride yer alsa da, kabul edilse de taranamaz; önerilen taramalar aynı."""
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.10", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    app.scans.import_file("httpx", L3)  # 192.0.2.11 gözlendi ama kapsam dışı

    def state() -> tuple[Any, ...]:
        decision = app.scope.check("https://192.0.2.11:18443/", TestType.ACTIVE_WEB)
        nxt = sorted(repr(x) for x in app.suggestions.compute({"httpx", "nmap", "ffuf"}))
        return decision.allowed, nxt

    before = state()
    assert before[0] is False
    (sug,) = app.correlation_suggestions.list()
    assert state() == before  # açık öneri hiçbir şeyi değiştirmez
    app.correlation_suggestions.accept(sug.short_id, canonical="192.0.2.10")
    assert state()[0] is False  # birleştirme kapsamı genişletmez
    from orbis.adapters.base import ScanRequest

    p = await app.scans.prepare("httpx", ScanRequest(("https://192.0.2.11:18443/",)), dry_run=True)
    assert not p.allowed


def test_pair_order_is_by_address_not_by_record_id() -> None:
    """a/b gösterim sırasında: IP'ler sayısal (192.0.2.9 < 192.0.2.10), kimlikten bağımsız."""
    eps = [
        ep("192.0.2.10", tls_fingerprint_sha256=TLS, body_sha256=BODY),
        ep("192.0.2.9", tls_fingerprint_sha256=TLS, body_sha256=BODY),
    ]
    assert pairs(eps) == [("192.0.2.9", "192.0.2.10", 2)]
