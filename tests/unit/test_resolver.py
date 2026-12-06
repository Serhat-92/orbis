"""DNS farkında kapsam (spec 10.4): çözücüler ve CNAME zinciri uyarısı."""

from __future__ import annotations

import socket
from types import SimpleNamespace
from typing import Any

import dns.resolver
import pytest

from orbis.core.exceptions import InputError
from orbis.core.models.enums import TestType
from orbis.scope.evaluator import ScopeEvaluator
from orbis.scope.resolver import DnsResolver, Resolution, SystemResolver, make_resolver
from orbis.scope.rules import RuleAction, RuleKind, ScopeRule

AD, WEB = TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB


class FakeResolver:
    def __init__(self, table: dict[str, Resolution]) -> None:
        self.table = table

    def resolve(self, name: str) -> Resolution:
        return self.table.get(name, Resolution(name, (), (), "NXDOMAIN"))

    def __call__(self, name: str) -> tuple[str, ...]:
        return self.resolve(name).addresses


RULES = [
    ScopeRule(id="w", action=RuleAction.INCLUDE, kind=RuleKind.WILDCARD, value="*.lab.example"),
    ScopeRule(id="i", action=RuleAction.INCLUDE, kind=RuleKind.IP, value="192.0.2.10"),
]


def test_cname_chain_end_out_of_scope_warns() -> None:
    fake = FakeResolver(
        {
            "saas.lab.example": Resolution(
                "saas.lab.example", ("192.0.2.10",), ("svc.partner.example",)
            ),
            "alias.lab.example": Resolution(
                "alias.lab.example", ("192.0.2.10",), ("web.lab.example",)
            ),
        }
    )
    e = ScopeEvaluator(RULES, resolver=fake)
    saas = e.evaluate("saas.lab.example", AD)
    assert saas.allowed  # IP kapsamda: ret değil, uyarı
    assert any(
        "CNAME zincirinin sonu kapsam dışı" in w and "svc.partner.example" in w
        for w in saas.warnings
    )
    alias = e.evaluate("alias.lab.example", AD)
    assert alias.allowed and not any("CNAME" in w for w in alias.warnings)


def test_out_of_scope_resolution_denied_for_network_ops() -> None:
    fake = FakeResolver({"ext.lab.example": Resolution("ext.lab.example", ("198.51.100.7",))})
    e = ScopeEvaluator(RULES, resolver=fake)
    d = e.evaluate("ext.lab.example", AD)
    assert not d.allowed and "198.51.100.7" in d.reason
    assert d.resolved_addresses == ("198.51.100.7",)
    assert e.evaluate("ext.lab.example", WEB).allowed  # web: ad kapsamı yeterli, uyarı
    assert e.evaluate("missing.lab.example", AD).reason == "unresolvable"


def test_target_status_ignores_ports_and_dns() -> None:
    rules = [
        *RULES,
        ScopeRule(id="p", action=RuleAction.INCLUDE, kind=RuleKind.PORT, value="18080"),
        ScopeRule(id="x", action=RuleAction.EXCLUDE, kind=RuleKind.DOMAIN, value="vpn.lab.example"),
    ]
    e = ScopeEvaluator(rules, resolver=None)
    assert e.target_status("web.lab.example") == "in_scope"
    assert e.target_status("192.0.2.10") == "in_scope"
    assert e.target_status("vpn.lab.example") == "excluded"
    assert e.target_status("198.51.100.7") == "candidate"
    assert e.target_status("-iL") == "candidate"


def test_system_resolver_reports_canonical_name(monkeypatch: pytest.MonkeyPatch) -> None:
    infos = [(0, 0, 0, "web.lab.example", ("192.0.2.10", 0)), (0, 0, 0, "", ("192.0.2.10", 0))]
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: infos)
    r = SystemResolver().resolve("alias.lab.example")
    assert r.addresses == ("192.0.2.10",) and r.cname_chain == ("web.lab.example",)

    def fail(*a: object, **k: object) -> object:
        raise socket.gaierror

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert SystemResolver().resolve("nx.lab.example").rcode == "NXDOMAIN"


def _answer(addresses: list[str], cnames: list[tuple[str, str]]) -> Any:
    rrset = [SimpleNamespace(to_text=lambda a=a: a) for a in addresses]
    chain = [[SimpleNamespace(target=SimpleNamespace(to_text=lambda t=t: t))] for _, t in cnames]
    return SimpleNamespace(rrset=rrset or None, chaining_result=SimpleNamespace(cnames=chain))


def test_dns_resolver_uses_only_the_given_nameserver(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, list[str], int]] = []

    def fake_resolve(self, name, rtype, raise_on_no_answer=True, search=None):  # type: ignore[no-untyped-def]
        calls.append((name, rtype, list(self.nameservers), self.port))
        if name == "missing.lab.example":
            raise dns.resolver.NXDOMAIN
        if rtype == "A":
            return _answer(
                ["192.0.2.10", "not-an-ip"], [("saas.lab.example", "svc.partner.example.")]
            )
        return _answer([], [])

    monkeypatch.setattr(dns.resolver.Resolver, "resolve", fake_resolve)
    r = DnsResolver("127.0.0.1:15353")
    res = r.resolve("saas.lab.example")
    assert res.addresses == ("192.0.2.10",)  # geçersiz yanıt atlandı
    assert res.cname_chain == ("svc.partner.example",) and res.rcode == "NOERROR"
    assert {(c[2][0], c[3]) for c in calls} == {("127.0.0.1", 15353)}  # sistem çözücüsü değil
    assert r.resolve("missing.lab.example").rcode == "NXDOMAIN"
    assert r("saas.lab.example") == ("192.0.2.10",)


def test_dns_resolver_timeout_and_bad_config(monkeypatch: pytest.MonkeyPatch) -> None:
    import dns.exception

    def timeout(self, *a, **k):  # type: ignore[no-untyped-def]
        raise dns.exception.Timeout

    monkeypatch.setattr(dns.resolver.Resolver, "resolve", timeout)
    assert DnsResolver("127.0.0.1:15353").resolve("web.lab.example").rcode == "TIMEOUT"
    with pytest.raises(InputError):
        DnsResolver("ns.example.com")


def test_make_resolver() -> None:
    assert isinstance(make_resolver(None), SystemResolver)
    assert isinstance(make_resolver("127.0.0.1:15353"), DnsResolver)


def test_application_uses_configured_resolver(isolated_home: Any) -> None:
    from orbis.core.application import Application
    from orbis.core.config import Config

    cfg = Config()
    cfg.set("dns.resolver", "127.0.0.1:15353")
    app = Application(config=cfg)
    assert isinstance(app._resolver, DnsResolver) and app._resolver.nameserver == "127.0.0.1:15353"
