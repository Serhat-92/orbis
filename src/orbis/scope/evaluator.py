"""Kapsam değerlendirme algoritması (spec 10.3).

1. Hedefi normalize et.
2. Hedef geçersizse                         → RET (E3001)
3. Herhangi bir exclude eşleşiyorsa          → RET (exclude her zaman kazanır)
4. Eşleşen include yoksa                     → RET (varsayılan ret)
5. Eşleşen include'lar test türüne izin vermiyorsa → RET
6. Geçerlilik zamanı dışındaysa              → RET
7. Alan adı + ağ düzeyi işlem: çözümlenen adresler için 1–6 → gerekirse RET
8.                                             İZİN VER

``ScopeDecision`` yalnızca bu modülde üretilir; Execution Engine bir karar
nesnesi olmadan süreç başlatmaz.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from orbis.core.exceptions import InvalidTargetError
from orbis.core.models.enums import TestType
from orbis.core.models.ids import utcnow
from orbis.i18n import _
from orbis.normalize import Target, TargetKind, classify_target, normalize_url
from orbis.normalize.port import parse_port_spec
from orbis.scope.resolver import Resolution, Resolver, system_resolver
from orbis.scope.rules import RuleAction, RuleKind, ScopeRule, ScopeSettings

# Karar üretimini bu modülle sınırlamak için özel bir anahtar.
_DECISION_TOKEN = object()


@dataclass(frozen=True)
class ScopeDecision:
    target: str
    test_type: TestType
    allowed: bool
    matched_rule_ids: tuple[str, ...]
    reason: str  # "include:r3", "exclude:r7", "default-deny", ...
    resolved_addresses: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    decided_at: datetime = field(default_factory=utcnow)
    _token: object = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._token is not _DECISION_TOKEN:
            raise TypeError(_("ScopeDecision yalnızca ScopeEvaluator tarafından üretilebilir."))

    @property
    def is_authentic(self) -> bool:
        return self._token is _DECISION_TOKEN


def _host_matches(rule: ScopeRule, host: str, kind: TargetKind) -> bool:
    match rule.kind:
        case RuleKind.DOMAIN:
            return kind is TargetKind.HOSTNAME and host == rule.value
        case RuleKind.WILDCARD:
            return kind is TargetKind.HOSTNAME and host.endswith(rule.value[1:])
        case RuleKind.IP:
            return kind is TargetKind.IP and host == rule.value
        case RuleKind.CIDR:
            if kind is not TargetKind.IP:
                return False
            addr = ipaddress.ip_address(host)
            net = ipaddress.ip_network(rule.value)
            return addr.version == net.version and addr in net
    return False


def _network_matches(rule: ScopeRule, net_value: str) -> bool:
    """Bir CIDR hedefinin TAMAMI kural içinde mi?"""
    net = ipaddress.ip_network(net_value)
    match rule.kind:
        case RuleKind.CIDR:
            r = ipaddress.ip_network(rule.value)
            return net.version == r.version and net.subnet_of(r)  # type: ignore[arg-type]
        case RuleKind.IP:
            return net.num_addresses == 1 and str(net.network_address) == rule.value
    return False


def _network_overlaps(rule: ScopeRule, net_value: str) -> bool:
    """Exclude için: hedef ağın HERHANGİ bir parçası kuralla çakışıyor mu?"""
    net = ipaddress.ip_network(net_value)
    match rule.kind:
        case RuleKind.CIDR:
            r = ipaddress.ip_network(rule.value)
            return net.version == r.version and net.overlaps(r)
        case RuleKind.IP:
            a = ipaddress.ip_address(rule.value)
            return a.version == net.version and a in net
    return False


def _url_matches(rule: ScopeRule, url_key: str) -> bool:
    prefix = rule.value
    if url_key == prefix:
        return True
    if not prefix.endswith("/"):
        prefix += "/"
    return url_key.startswith(prefix)


def _ports_allowed(rules: Iterable[ScopeRule], ports: tuple[tuple[int, int], ...]) -> bool:
    allowed = [rng for r in rules for rng in parse_port_spec(r.value)]
    return all(any(alo <= lo and hi <= ahi for alo, ahi in allowed) for lo, hi in ports)


def _ports_overlap(rules: Iterable[ScopeRule], ports: tuple[tuple[int, int], ...]) -> bool:
    excluded = [rng for r in rules for rng in parse_port_spec(r.value)]
    return any(lo <= ehi and elo <= hi for lo, hi in ports for elo, ehi in excluded)


class ScopeEvaluator:
    def __init__(
        self,
        rules: Sequence[ScopeRule],
        settings: ScopeSettings | None = None,
        resolver: Resolver | None = system_resolver,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.rules = tuple(rules)
        self.settings = settings or ScopeSettings()
        self.resolver = resolver
        self.clock = clock

    # ------------------------------------------------------------------ API
    def evaluate(
        self,
        target: str,
        test_type: TestType,
        *,
        ports: str | None = None,
        contacts_target: bool = True,
    ) -> ScopeDecision:
        """``contacts_target=False``: araç hedefin kendisine paket göndermez (ör. DNSx yalnızca
        çözücüye sorar). Bu durumda port kuralları ve çözümlenen IP kontrolü uygulanmaz; hedef
        adın kapsam kuralları, hariç tutmalar, test türü ve zaman penceresi aynen uygulanır."""
        try:
            t = classify_target(target)
        except InvalidTargetError as exc:
            return self._deny(target, test_type, (), f"invalid-target: {exc.what}")

        port_ranges: tuple[tuple[int, int], ...] | None = None
        if ports is not None:
            try:
                port_ranges = parse_port_spec(ports)
            except InvalidTargetError as exc:
                return self._deny(t.value, test_type, (), f"invalid-ports: {exc.what}")

        if port_ranges is None and t.kind is TargetKind.URL:
            # URL hedefinin portu URL'nin kendisindedir (örtük 80/443 dahil).
            url_port = normalize_url(t.value).port
            port_ranges = ((url_port, url_port),)

        decision = self._evaluate_one(t, test_type, port_ranges, check_ports=contacts_target)
        if not decision.allowed or not contacts_target:
            return decision

        # Adım 7: alan adı + ağ düzeyi işlem → çözümlenen adresler de kapsamda olmalı
        host = t.host
        is_name = t.kind is TargetKind.HOSTNAME or (
            t.kind is TargetKind.URL and host is not None and not _is_ip(host)
        )
        if is_name and host is not None:
            return self._check_resolution(t, host, test_type, port_ranges, decision)
        return decision

    def target_status(self, value: str) -> str:
        """Envanterdeki bir varlığın kapsam durumu (spec 7.3, 10.5): ``in_scope``,
        ``excluded`` veya ``candidate``.

        Bir işlem kararı değildir: port kuralları ve test türleri dikkate alınmaz, DNS
        çözümlemesi yapılmaz. Yalnızca "bu ad/IP kapsam kurallarınca tanımlı mı?" sorusunu
        yanıtlar; tanımlı değilse varlık kullanıcı kararı bekleyen bir adaydır.
        """
        try:
            t = classify_target(value)
        except InvalidTargetError:
            return "candidate"
        now = self.clock()
        if self._matching(t, RuleAction.EXCLUDE):
            return "excluded"
        if any(self._active(r, now) for r in self._matching(t, RuleAction.INCLUDE)):
            return "in_scope"
        return "candidate"

    # ------------------------------------------------------------- iç mantık
    def _active(self, rule: ScopeRule, now: datetime) -> bool:
        if rule.valid_from and now < _aware(rule.valid_from):
            return False
        return not (rule.valid_until and now > _aware(rule.valid_until))

    def _matching(self, t: Target, action: RuleAction) -> list[ScopeRule]:
        out: list[ScopeRule] = []
        for rule in self.rules:
            if rule.action is not action or rule.kind is RuleKind.PORT:
                continue
            if t.kind is TargetKind.CIDR:
                hit = (
                    _network_overlaps(rule, t.value)
                    if action is RuleAction.EXCLUDE
                    else _network_matches(rule, t.value)
                )
            elif t.kind is TargetKind.URL:
                if rule.kind is RuleKind.URL:
                    hit = _url_matches(rule, t.value)
                else:
                    host = normalize_url(t.value).host
                    hk = TargetKind.IP if _is_ip(host) else TargetKind.HOSTNAME
                    hit = _host_matches(rule, host, hk)
            else:
                hit = rule.kind is not RuleKind.URL and _host_matches(rule, t.value, t.kind)
            if hit:
                out.append(rule)
        return out

    def _evaluate_one(
        self,
        t: Target,
        test_type: TestType,
        port_ranges: tuple[tuple[int, int], ...] | None,
        *,
        check_ports: bool = True,
    ) -> ScopeDecision:
        now = self.clock()

        # 3. exclude her zaman kazanır (zaman penceresi exclude'u zayıflatmaz)
        excludes = self._matching(t, RuleAction.EXCLUDE)
        if excludes:
            ids = tuple(r.id for r in excludes)
            return self._deny(t.value, test_type, ids, f"exclude:{','.join(ids)}")

        port_excludes = [
            r for r in self.rules if r.kind is RuleKind.PORT and r.action is RuleAction.EXCLUDE
        ]
        if not check_ports:
            port_excludes = []
        if port_excludes and port_ranges is not None and _ports_overlap(port_excludes, port_ranges):
            ids = tuple(r.id for r in port_excludes)
            return self._deny(t.value, test_type, ids, f"exclude-port:{','.join(ids)}")
        if port_excludes and port_ranges is None:
            return self._deny(
                t.value,
                test_type,
                tuple(r.id for r in port_excludes),
                "port-exclusions-require-explicit-ports",
            )

        # 4. varsayılan ret
        includes = self._matching(t, RuleAction.INCLUDE)
        if not includes:
            return self._deny(t.value, test_type, (), "default-deny")

        # 5. test türü
        typed = [r for r in includes if test_type in r.tests]
        if not typed:
            ids = tuple(r.id for r in includes)
            return self._deny(t.value, test_type, ids, f"test-type-not-allowed:{test_type}")

        # 6. zaman penceresi
        active = [r for r in typed if self._active(r, now)]
        if not active:
            ids = tuple(r.id for r in typed)
            return self._deny(t.value, test_type, ids, "outside-validity-window")

        # Port kısıtları: include port kuralı varsa istenen portlar onların içinde olmalı
        port_includes = [
            r
            for r in self.rules
            if r.kind is RuleKind.PORT
            and r.action is RuleAction.INCLUDE
            and test_type in r.tests
            and self._active(r, now)
        ]
        if port_includes and check_ports:
            if port_ranges is None:
                return self._deny(
                    t.value,
                    test_type,
                    tuple(r.id for r in port_includes),
                    "port-restricted-scope-requires-explicit-ports",
                )
            if not _ports_allowed(port_includes, port_ranges):
                return self._deny(
                    t.value, test_type, tuple(r.id for r in port_includes), "ports-out-of-scope"
                )

        ids = tuple(r.id for r in active)
        return ScopeDecision(
            target=t.value,
            test_type=test_type,
            allowed=True,
            matched_rule_ids=ids,
            reason=f"include:{','.join(ids)}",
            _token=_DECISION_TOKEN,
        )

    def _check_resolution(
        self,
        t: Target,
        host: str,
        test_type: TestType,
        port_ranges: tuple[tuple[int, int], ...] | None,
        decision: ScopeDecision,
    ) -> ScopeDecision:
        strict = test_type in self.settings.require_resolved_ip_in_scope_for
        if self.resolver is None:
            if strict:
                return self._deny(
                    t.value, test_type, decision.matched_rule_ids, "resolution-unavailable"
                )
            return decision
        detail: Resolution | None = None
        resolve = getattr(self.resolver, "resolve", None)
        if callable(resolve):
            detail = resolve(host)
            addresses = detail.addresses
        else:
            addresses = tuple(self.resolver(host))
        cname_warnings = self._cname_warnings(detail)
        if not addresses:
            if strict:
                return self._deny(
                    t.value, test_type, decision.matched_rule_ids, "unresolvable", addresses
                )
            return _with(decision, warnings=("Alan adı çözümlenemedi.",))

        out_of_scope: list[str] = []
        excluded: list[str] = []
        for addr in addresses:
            sub = self._evaluate_one(Target(TargetKind.IP, _reduce(addr)), test_type, port_ranges)
            if not sub.allowed:
                out_of_scope.append(f"{addr} ({sub.reason})")
                if sub.reason.startswith(("exclude:", "exclude-port:")):
                    excluded.append(f"{addr} ({sub.reason})")
        # exclude her zaman kazanır: açıkça dışlanmış bir adrese çözülen ad her test türünde
        # reddedilir. Yalnızca "kapsamda değil" olan adres, sıkı olmayan test türlerinde uyarıdır.
        if excluded:
            return self._deny(
                t.value,
                test_type,
                decision.matched_rule_ids,
                "resolved-address-excluded: " + "; ".join(excluded),
                addresses,
            )
        if out_of_scope and strict:
            return self._deny(
                t.value,
                test_type,
                decision.matched_rule_ids,
                "resolved-address-out-of-scope: " + "; ".join(out_of_scope),
                addresses,
            )
        warnings = (
            ("Çözümlenen adreslerden bazıları kapsam dışı: " + "; ".join(out_of_scope),)
            if out_of_scope
            else ()
        )
        return _with(decision, resolved_addresses=addresses, warnings=(*cname_warnings, *warnings))

    def _cname_warnings(self, detail: Resolution | None) -> tuple[str, ...]:
        """CNAME zincirinin sonu kapsam dışı bir addaysa uyarı (spec 10.4): hedef aslında
        üçüncü taraf bir hizmet olabilir. Ret değildir; çözümlenen IP kontrolü ayrıca yapılır."""
        end = detail.chain_end if detail else None
        if end is None or self.target_status(end) == "in_scope":
            return ()
        chain = " → ".join((detail.name, *detail.cname_chain)) if detail else end
        return (f"CNAME zincirinin sonu kapsam dışı: {chain}",)

    def _deny(
        self,
        target: str,
        test_type: TestType,
        rule_ids: tuple[str, ...],
        reason: str,
        resolved: tuple[str, ...] = (),
    ) -> ScopeDecision:
        return ScopeDecision(
            target=target,
            test_type=test_type,
            allowed=False,
            matched_rule_ids=rule_ids,
            reason=reason,
            resolved_addresses=resolved,
            _token=_DECISION_TOKEN,
        )


def _with(d: ScopeDecision, **changes: object) -> ScopeDecision:
    fields = {
        "target": d.target,
        "test_type": d.test_type,
        "allowed": d.allowed,
        "matched_rule_ids": d.matched_rule_ids,
        "reason": d.reason,
        "resolved_addresses": d.resolved_addresses,
        "warnings": d.warnings,
        "decided_at": d.decided_at,
    }
    fields.update(changes)
    return ScopeDecision(**fields, _token=_DECISION_TOKEN)  # type: ignore[arg-type]


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _reduce(addr: str) -> str:
    a = ipaddress.ip_address(addr.split("%", 1)[0])
    if isinstance(a, ipaddress.IPv6Address) and a.ipv4_mapped is not None:
        return str(a.ipv4_mapped)
    return str(a)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def wide_cidr_needs_confirmation(rule: ScopeRule, settings: ScopeSettings) -> bool:
    """/16'dan geniş IPv4, /48'den geniş IPv6 aralıkları ek onay ister (spec 10.4)."""
    if rule.kind is not RuleKind.CIDR or rule.action is not RuleAction.INCLUDE:
        return False
    net = ipaddress.ip_network(rule.value)
    limit = (
        settings.max_cidr_v4_without_confirmation
        if net.version == 4
        else settings.max_cidr_v6_without_confirmation
    )
    return net.prefixlen < limit
