from __future__ import annotations

from types import SimpleNamespace

import pytest

from aracim.core.models.enums import TestType
from aracim.workflow.filters import FilterError, matches, validate_where
from aracim.workflow.suggestions import Rule, load_rules, service_url, suggest

ALL = {"whatweb", "httpx", "ffuf", "gobuster"}


def svc(
    port: int,
    name: str | None = "http",
    *,
    ip: str = "192.0.2.10",
    scope: str = "in_scope",
    tunnel: str | None = None,
    state: str = "open",
):  # type: ignore[no-untyped-def]
    host = SimpleNamespace(ip=ip, scope_status=scope)
    return SimpleNamespace(
        host=host,
        port=port,
        name=name,
        state=state,
        transport="tcp",
        tunnel=tunnel,
        product=None,
        version=None,
    )


def run(services, available=ALL, covered=None, in_scope=lambda t, tt: True):  # type: ignore[no-untyped-def]
    return suggest(services, available=available, in_scope=in_scope, covered=covered or {})


def test_rules_file_valid() -> None:
    rules = load_rules()
    assert {r.id for r in rules} >= {"web-tech", "tls-web-port"}


def test_filter_operators() -> None:
    rec = {"name": "http", "port": 8080, "product": "Apache httpd", "tunnel": None}
    assert matches(rec, {"name": {"in": ["http"]}, "port": {"gte": 8000, "lt": 9000}})
    assert matches(rec, {"product": {"contains": "apache"}, "tunnel": {"exists": False}})
    assert not matches(rec, {"port": {"gt": "8000"}})  # tip uyuşmazlığı → eşleşmez
    with pytest.raises(FilterError):
        validate_where({"name": {"__import__": "os"}}, frozenset({"name"}))
    with pytest.raises(FilterError):
        validate_where({"password": {"eq": 1}}, frozenset({"name"}))


def test_rule_rejects_code_like_input() -> None:
    with pytest.raises(ValueError):
        Rule.model_validate(
            {
                "id": "x",
                "when": {"asset": "service", "where": {"name": {"eval": "1"}}},
                "suggest": [],
            }
        )


def test_http_service_suggests_whatweb_and_ffuf() -> None:
    out = run([svc(80)])
    assert [(s.adapter, s.target) for s in out] == [
        ("whatweb", "http://192.0.2.10/"),
        ("ffuf", "http://192.0.2.10/"),
    ]
    assert [s.number for s in out] == [1, 2]


def test_alternatives_when_primary_missing() -> None:
    out = run([svc(80)], available={"httpx", "gobuster"})
    assert [s.adapter for s in out] == ["httpx", "gobuster"]


def test_covered_checks_skipped() -> None:
    out = run([svc(80)], covered={"http://192.0.2.10/": {"technology", "web_paths"}})
    assert out == []


def test_candidates_and_out_of_scope_never_suggested() -> None:
    assert run([svc(80, scope="candidate")]) == []
    assert run([svc(80)], in_scope=lambda t, tt: tt is not TestType.ACTIVE_WEB) == []


def test_https_and_tls_port() -> None:
    assert service_url(svc(8443, "https"), "192.0.2.10") == "https://192.0.2.10:8443/"
    assert service_url(svc(443, "http", tunnel="ssl"), "192.0.2.10") == "https://192.0.2.10/"
    out = run([svc(443, "unknown")])
    assert [(s.adapter, s.rule_id) for s in out] == [("httpx", "tls-web-port")]
    assert run([svc(22, "ssh")]) == []
    assert run([svc(80, state="filtered")]) == []
