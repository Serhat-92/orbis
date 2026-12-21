from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from orbis.core.exceptions import ScopeRuleError
from orbis.core.models.enums import TestType
from orbis.scope.evaluator import ScopeDecision, ScopeEvaluator, wide_cidr_needs_confirmation
from orbis.scope.rules import RuleAction, RuleKind, ScopeFile, ScopeRule, ScopeSettings
from tests.conftest import static_resolver

AD = TestType.ACTIVE_DISCOVERY
WEB = TestType.ACTIVE_WEB


def inc(
    id_: str, kind: RuleKind, value: str, tests: tuple[TestType, ...] = (AD, WEB), **kw: object
) -> ScopeRule:
    return ScopeRule(id=id_, action=RuleAction.INCLUDE, kind=kind, value=value, tests=tests, **kw)  # type: ignore[arg-type]


def exc(id_: str, kind: RuleKind, value: str) -> ScopeRule:
    return ScopeRule(id=id_, action=RuleAction.EXCLUDE, kind=kind, value=value)


def ev(
    *rules: ScopeRule, resolver: dict[str, list[str]] | None = None, **kw: object
) -> ScopeEvaluator:
    return ScopeEvaluator(rules, resolver=static_resolver(resolver or {}), **kw)  # type: ignore[arg-type]


def test_default_deny() -> None:
    d = ev().evaluate("10.0.0.1", AD)
    assert not d.allowed and d.reason == "default-deny"


def test_ip_and_cidr() -> None:
    e = ev(inc("r1", RuleKind.CIDR, "10.10.10.0/24"))
    assert e.evaluate("10.10.10.5", AD).allowed
    assert not e.evaluate("10.10.11.5", AD).allowed
    assert e.evaluate("10.10.10.0/25", AD).allowed  # alt ağ tamamen içinde
    assert not e.evaluate("10.10.0.0/16", AD).allowed  # kuraldan geniş


def test_exclude_wins_and_overlap_for_cidr_targets() -> None:
    e = ev(inc("r1", RuleKind.CIDR, "10.10.10.0/24"), exc("r2", RuleKind.IP, "10.10.10.1"))
    d = e.evaluate("10.10.10.1", AD)
    assert not d.allowed and d.reason == "exclude:r2"
    # Hedef CIDR, hariç tutulan IP'yi içeriyorsa tamamı reddedilir
    assert not e.evaluate("10.10.10.0/24", AD).allowed


def test_wildcard_does_not_cover_apex() -> None:
    e = ev(inc("r1", RuleKind.WILDCARD, "*.lab.local", tests=(WEB,)))
    assert e.evaluate("a.lab.local", WEB).allowed
    assert e.evaluate("a.b.lab.local", WEB).allowed
    assert not e.evaluate("lab.local", WEB).allowed
    assert not e.evaluate("evil-lab.local", WEB).allowed


def test_test_type_enforced() -> None:
    e = ev(inc("r1", RuleKind.IP, "10.0.0.1", tests=(TestType.PASSIVE,)))
    d = e.evaluate("10.0.0.1", AD)
    assert not d.allowed and d.reason.startswith("test-type-not-allowed")


def test_validity_window() -> None:
    now = datetime(2026, 12, 5, tzinfo=UTC)
    r = inc("r1", RuleKind.IP, "10.0.0.1", valid_until=now - timedelta(days=1))
    d = ev(r, clock=lambda: now).evaluate("10.0.0.1", AD)
    assert not d.allowed and d.reason == "outside-validity-window"


def test_domain_resolving_out_of_scope_is_denied_for_network_ops() -> None:
    e = ev(
        inc("r1", RuleKind.DOMAIN, "app.example.com"),
        resolver={"app.example.com": ["203.0.113.7"]},
    )
    d = e.evaluate("app.example.com", AD)
    assert not d.allowed and d.reason.startswith("resolved-address-out-of-scope")
    # Web düzeyinde alan adı kapsamı yeterli; uyarı verilir
    w = e.evaluate("app.example.com", WEB)
    assert w.allowed and w.warnings


def test_domain_resolving_in_scope_allowed() -> None:
    e = ev(
        inc("r1", RuleKind.DOMAIN, "app.example.com"),
        inc("r2", RuleKind.IP, "192.0.2.10"),
        resolver={"app.example.com": ["192.0.2.10"]},
    )
    d = e.evaluate("app.example.com", AD)
    assert d.allowed and d.resolved_addresses == ("192.0.2.10",)


def test_ipv6_needs_its_own_rule() -> None:
    e = ev(
        inc("r1", RuleKind.DOMAIN, "app.example.com"),
        inc("r2", RuleKind.IP, "192.0.2.10"),
        resolver={"app.example.com": ["192.0.2.10", "2001:db8::10"]},
    )
    assert not e.evaluate("app.example.com", AD).allowed


def test_unresolvable_denied_for_network_ops() -> None:
    e = ev(inc("r1", RuleKind.DOMAIN, "nx.example.com"))
    assert e.evaluate("nx.example.com", AD).reason == "unresolvable"


def test_url_rules() -> None:
    e = ev(
        inc("r1", RuleKind.URL, "https://app.example.com/api/", tests=(WEB,)),
        resolver={"app.example.com": ["192.0.2.1"]},
    )
    assert e.evaluate("https://app.example.com/api/users", WEB).allowed
    assert not e.evaluate("https://app.example.com/admin", WEB).allowed
    assert not e.evaluate("https://app.example.com/apix", WEB).allowed


def test_port_rules() -> None:
    e = ev(inc("r1", RuleKind.IP, "10.0.0.1"), inc("p", RuleKind.PORT, "80,443,8000-8999"))
    assert e.evaluate("10.0.0.1", AD, ports="80,8080").allowed
    assert e.evaluate("10.0.0.1", AD, ports="22").reason == "ports-out-of-scope"
    assert not e.evaluate("10.0.0.1", AD).allowed  # açık port listesi gerekli


def test_invalid_target_denied_not_raised() -> None:
    d = ev(inc("r1", RuleKind.IP, "10.0.0.1")).evaluate("-iL", AD)
    assert not d.allowed and d.reason.startswith("invalid-target")


def test_decision_cannot_be_forged() -> None:
    with pytest.raises(TypeError):
        ScopeDecision(target="x", test_type=AD, allowed=True, matched_rule_ids=(), reason="forged")


def test_rule_canonicalization_and_validation() -> None:
    r = inc("r1", RuleKind.DOMAIN, "App.Example.COM.")
    assert r.value == "app.example.com"
    with pytest.raises(ScopeRuleError):
        inc("r2", RuleKind.WILDCARD, "example.com")
    with pytest.raises(ValueError):
        ScopeRule(id="../x", action=RuleAction.INCLUDE, kind=RuleKind.IP, value="1.1.1.1")


def test_wide_cidr_confirmation() -> None:
    s = ScopeSettings()
    assert wide_cidr_needs_confirmation(inc("r", RuleKind.CIDR, "10.0.0.0/8"), s)
    assert not wide_cidr_needs_confirmation(inc("r", RuleKind.CIDR, "10.0.0.0/16"), s)
    assert wide_cidr_needs_confirmation(inc("r", RuleKind.CIDR, "2001:db8::/32"), s)


def test_scope_file_roundtrip(tmp_path: Path) -> None:
    sf = ScopeFile(
        workspace="lab",
        rules=[inc("r1", RuleKind.IP, "10.0.0.1"), exc("r2", RuleKind.DOMAIN, "vpn.lab.local")],
    )
    p = tmp_path / "scope.yaml"
    sf.dump(p)
    loaded = ScopeFile.load(p)
    assert loaded.rules == sf.rules
    assert loaded.next_rule_id() == "r3"


def test_scope_file_rejects_unknown_fields(tmp_path: Path) -> None:
    p = tmp_path / "scope.yaml"
    p.write_text(
        "version: 1\nworkspace: lab\nrules:\n  - {id: r1, action: include, kind: ip, value: 1.1.1.1, tset: []}\n"
    )
    with pytest.raises(ScopeRuleError):
        ScopeFile.load(p)


# ------------------------------------------------------------------ çözümlenen adres DIŞLANMIŞSA
@pytest.mark.parametrize("tt", [TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB, TestType.INTRUSIVE])
@pytest.mark.parametrize(
    "target", ["app.lab.example", "http://app.lab.example/", "https://app.lab.example:8443/x"]
)
def test_name_resolving_to_an_excluded_ip_is_denied_for_every_test_type(
    tt: TestType, target: str
) -> None:
    """exclude her zaman kazanır: ad, açıkça dışlanmış bir IP'ye çözülüyorsa her test türünde ret
    (önceden active-web ve intrusive'de yalnızca uyarıydı; çekirdek araçlar IP sabitlemeyle
    zaten reddediyordu, `scope check` ise "izin verildi" diyordu)."""
    e = ev(
        inc(
            "r1",
            RuleKind.WILDCARD,
            "*.lab.example",
            (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB, TestType.INTRUSIVE),
        ),
        exc("x1", RuleKind.IP, "192.0.2.99"),
        resolver={"app.lab.example": ["192.0.2.99"]},
    )
    d = e.evaluate(target, tt)
    assert not d.allowed
    assert "exclude:x1" in d.reason


def test_name_resolving_outside_scope_stays_a_warning_for_web() -> None:
    """Dışlanmamış ama kapsamda olmayan çözümlenen adres: active-web'de uyarı kalır (değişmedi);
    çekirdek web araçları IP sabitleme ile sabitlenen adresi ayrıca değerlendirir."""
    e = ev(
        inc("r1", RuleKind.WILDCARD, "*.lab.example", (TestType.ACTIVE_WEB,)),
        resolver={"app.lab.example": ["198.51.100.7"]},
    )
    d = e.evaluate("http://app.lab.example/", TestType.ACTIVE_WEB)
    assert d.allowed and d.warnings
