"""Kapsam değerlendiricinin kenar durumları (kapsam eşiği için de)."""

from __future__ import annotations

import socket
from datetime import UTC, datetime, timedelta

import pytest

from orbis.core.models.enums import TestType
from orbis.scope.evaluator import ScopeEvaluator
from orbis.scope.resolver import system_resolver
from orbis.scope.rules import RuleAction, RuleKind, ScopeRule, ScopeSettings
from tests.conftest import static_resolver

AD, WEB = TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB


def rule(
    id_: str, kind: RuleKind, value: str, action: RuleAction = RuleAction.INCLUDE, **kw: object
) -> ScopeRule:
    return ScopeRule(id=id_, action=action, kind=kind, value=value, **kw)  # type: ignore[arg-type]


def test_system_resolver(monkeypatch: pytest.MonkeyPatch) -> None:
    infos = [
        (0, 0, 0, "", ("192.0.2.1", 0)),
        (0, 0, 0, "", ("192.0.2.1", 0)),
        (0, 0, 0, "", ("2001:db8::1", 0, 0, 0)),
    ]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: infos)
    assert system_resolver("x.example.com") == ("192.0.2.1", "2001:db8::1")

    def fail(*a: object, **k: object) -> object:
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert system_resolver("nx.example.com") == ()


def test_invalid_ports_denied() -> None:
    e = ScopeEvaluator([rule("r1", RuleKind.IP, "10.0.0.1")], resolver=None)
    assert e.evaluate("10.0.0.1", AD, ports="0-5").reason.startswith("invalid-ports")


def test_valid_from_in_future() -> None:
    now = datetime(2026, 12, 5, tzinfo=UTC)
    r = rule("r1", RuleKind.IP, "10.0.0.1", valid_from=now + timedelta(days=1))
    e = ScopeEvaluator([r], resolver=None, clock=lambda: now)
    assert e.evaluate("10.0.0.1", AD).reason == "outside-validity-window"
    naive = rule("r2", RuleKind.IP, "10.0.0.2", valid_until=datetime(2030, 1, 1))
    assert (
        ScopeEvaluator([naive], resolver=None, clock=lambda: now).evaluate("10.0.0.2", AD).allowed
    )


def test_url_target_matched_by_host_rules() -> None:
    e = ScopeEvaluator(
        [rule("r1", RuleKind.IP, "192.0.2.5"), rule("r2", RuleKind.WILDCARD, "*.example.com")],
        resolver=static_resolver({"a.example.com": ["192.0.2.5"]}),
    )
    assert e.evaluate("http://192.0.2.5:8080/x", WEB).allowed
    assert e.evaluate("https://a.example.com/", WEB).allowed
    assert not e.evaluate("https://example.com/", WEB).allowed


def test_exact_url_rule_without_trailing_slash() -> None:
    e = ScopeEvaluator(
        [rule("r1", RuleKind.URL, "https://example.com/api")],
        resolver=static_resolver({"example.com": ["192.0.2.1"]}),
    )
    assert e.evaluate("https://example.com/api", WEB).allowed
    assert e.evaluate("https://example.com/api/v1", WEB).allowed
    assert not e.evaluate("https://example.com/apiv1", WEB).allowed


def test_cidr_target_vs_ip_and_v6_rules() -> None:
    e = ScopeEvaluator(
        [rule("r1", RuleKind.IP, "10.0.0.1"), rule("r2", RuleKind.CIDR, "2001:db8::/32")],
        resolver=None,
    )
    assert e.evaluate("10.0.0.1/32", AD).allowed
    assert not e.evaluate("10.0.0.0/31", AD).allowed
    assert e.evaluate("2001:db8:1::/48", AD).allowed
    assert not e.evaluate("10.0.0.0/8", AD).allowed  # v4 hedef, v6 kuralı eşleşmez
    assert not e.evaluate("example.com", AD).allowed  # host adı CIDR'a eşleşmez


def test_cidr_exclude_overlap() -> None:
    e = ScopeEvaluator(
        [
            rule("r1", RuleKind.CIDR, "10.0.0.0/16"),
            rule("x", RuleKind.CIDR, "10.0.5.0/24", RuleAction.EXCLUDE),
        ],
        resolver=None,
    )
    assert not e.evaluate("10.0.0.0/20", AD).allowed
    assert e.evaluate("10.0.16.0/20", AD).allowed


def test_port_excludes() -> None:
    rules = [
        rule("r1", RuleKind.IP, "10.0.0.1"),
        rule("p", RuleKind.PORT, "22", RuleAction.EXCLUDE),
    ]
    e = ScopeEvaluator(rules, resolver=None)
    assert e.evaluate("10.0.0.1", AD, ports="20-25").reason == "exclude-port:p"
    assert e.evaluate("10.0.0.1", AD, ports="80").allowed
    assert e.evaluate("10.0.0.1", AD).reason == "port-exclusions-require-explicit-ports"


def test_resolution_unavailable() -> None:
    e = ScopeEvaluator([rule("r1", RuleKind.DOMAIN, "a.example.com")], resolver=None)
    assert e.evaluate("a.example.com", AD).reason == "resolution-unavailable"
    assert e.evaluate("a.example.com", WEB).allowed  # web: alan adı kapsamı yeterli


def test_unresolvable_web_warns() -> None:
    e = ScopeEvaluator([rule("r1", RuleKind.DOMAIN, "a.example.com")], resolver=static_resolver({}))
    d = e.evaluate("a.example.com", WEB)
    assert d.allowed and d.warnings


def test_strict_web_setting() -> None:
    s = ScopeSettings(require_resolved_ip_in_scope_for=(AD, WEB))
    e = ScopeEvaluator(
        [rule("r1", RuleKind.DOMAIN, "a.example.com")],
        s,
        resolver=static_resolver({"a.example.com": ["203.0.113.1"]}),
    )
    assert not e.evaluate("a.example.com", WEB).allowed


def test_ipv4_mapped_resolution_reduced() -> None:
    e = ScopeEvaluator(
        [rule("r1", RuleKind.DOMAIN, "a.example.com"), rule("r2", RuleKind.IP, "192.0.2.1")],
        resolver=static_resolver({"a.example.com": ["::ffff:192.0.2.1"]}),
    )
    assert e.evaluate("a.example.com", AD).allowed


def test_url_port_is_used_for_port_rules() -> None:
    """URL hedefinde port URL'nin kendisindedir; port kuralı açık liste olmadan uygulanır."""
    rules = [rule("r1", RuleKind.IP, "127.0.0.1"), rule("p", RuleKind.PORT, "18080")]
    e = ScopeEvaluator(rules, resolver=None)
    assert e.evaluate("http://127.0.0.1:18080/", WEB).allowed
    assert e.evaluate("http://127.0.0.1/", WEB).reason == "ports-out-of-scope"  # örtük 80
    assert e.evaluate("127.0.0.1", AD).reason == "port-restricted-scope-requires-explicit-ports"
