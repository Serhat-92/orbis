"""Spec 17.3 kapsam değişmezleri."""

from __future__ import annotations

import ipaddress

from hypothesis import given
from hypothesis import strategies as st

from aracim.core.models.enums import TestType
from aracim.scope.evaluator import ScopeEvaluator
from aracim.scope.rules import RuleAction, RuleKind, ScopeRule

tests = st.sampled_from(list(TestType))


@given(st.ip_addresses(v=4), st.ip_addresses(v=4), st.integers(0, 32), tests)
def test_cidr_match_equals_ipaddress(
    target: ipaddress.IPv4Address, base: ipaddress.IPv4Address, prefix: int, tt: TestType
) -> None:
    net = ipaddress.ip_network(f"{base}/{prefix}", strict=False)
    rule = ScopeRule(id="r1", action=RuleAction.INCLUDE, kind=RuleKind.CIDR, value=str(net))
    d = ScopeEvaluator([rule], resolver=None).evaluate(str(target), tt)
    assert d.allowed == (target in net)


@given(st.ip_addresses(), tests)
def test_no_rules_always_deny(
    target: ipaddress.IPv4Address | ipaddress.IPv6Address, tt: TestType
) -> None:
    d = ScopeEvaluator([], resolver=None).evaluate(str(target), tt)
    assert not d.allowed
    assert d.reason == "default-deny"


@given(st.ip_addresses(v=4), st.integers(8, 32), tests)
def test_include_and_exclude_is_deny(
    target: ipaddress.IPv4Address, prefix: int, tt: TestType
) -> None:
    net = ipaddress.ip_network(f"{target}/{prefix}", strict=False)
    rules = [
        ScopeRule(id="i", action=RuleAction.INCLUDE, kind=RuleKind.CIDR, value=str(net)),
        ScopeRule(id="e", action=RuleAction.EXCLUDE, kind=RuleKind.IP, value=str(target)),
    ]
    d = ScopeEvaluator(rules, resolver=None).evaluate(str(target), tt)
    assert not d.allowed
    assert d.reason.startswith("exclude")
