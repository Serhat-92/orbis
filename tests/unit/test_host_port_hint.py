"""``IP:port`` girişi doğru komutu gösteren bir hatayla reddedilir (B-13)."""

from __future__ import annotations

import pytest

from orbis.core.application import Application
from orbis.core.exceptions import InvalidTargetError, ScopeRuleError
from orbis.core.models.enums import TestType
from orbis.execution.validation import validate_target
from orbis.normalize import classify_target, split_host_port
from orbis.scope.rules import RuleAction


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("192.0.2.10:18080", ("192.0.2.10", 18080)),
        ("Web.Example.com:443", ("web.example.com", 443)),
        ("[2001:DB8::1]:80", ("2001:db8::1", 80)),
        # Port değil ya da belirsiz: ipucu verilmez
        ("2001:db8::1:80", None),
        ("::1", None),
        ("192.0.2.10:0", None),
        ("192.0.2.10:65536", None),
        ("192.0.2.10:٨٠", None),
        ("192.0.2.10:", None),
        ("192.0.2.10:http", None),
        ("[192.0.2.10]:80", None),
        ("-oX:80", None),
        ("a;id:80", None),
        ("http://192.0.2.10:80", None),
    ],
)
def test_split_host_port(value: str, expected: tuple[str, int] | None) -> None:
    assert split_host_port(value) == expected


def test_ipv6_without_brackets_is_still_an_address() -> None:
    assert classify_target("2001:db8::1:80").value == "2001:db8::1:80"


@pytest.mark.parametrize(
    ("value", "services", "web"),
    [
        (
            "192.0.2.10:18080",
            "orbis scan services 192.0.2.10 --ports 18080",
            "orbis scan web http://192.0.2.10:18080/",
        ),
        (
            "web.example.com:443",
            "orbis scan services web.example.com --ports 443",
            "orbis scan web https://web.example.com:443/",
        ),
        (
            "[2001:db8::1]:80",
            "orbis scan services 2001:db8::1 --ports 80",
            "orbis scan web http://[2001:db8::1]:80/",
        ),
    ],
)
def test_target_error_shows_both_commands(value: str, services: str, web: str) -> None:
    with pytest.raises(InvalidTargetError) as e:
        validate_target(value)
    assert e.value.code == "E1001"
    assert "port ayrı verilir" in e.value.what
    assert e.value.fix and services in e.value.fix and web in e.value.fix


def test_scope_rule_error_and_check(app: Application) -> None:
    for action in RuleAction:
        with pytest.raises(ScopeRuleError) as e:
            app.scope.build_rule("192.0.2.10:18080", action)
        assert e.value.code == "E3003"
        assert e.value.fix and "http://192.0.2.10:18080/" in e.value.fix
    decision = app.scope.evaluator().evaluate("192.0.2.10:18080", TestType.ACTIVE_DISCOVERY)
    assert not decision.allowed
    assert decision.reason.startswith("invalid-target: ") and "port ayrı" in decision.reason
