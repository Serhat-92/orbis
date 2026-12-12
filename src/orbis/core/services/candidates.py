"""Aday akışı (spec 10.5): keşfedilen ama kapsam kararı bekleyen ad ve IP'ler.

    Keşif ──► scope_status = candidate ──► kullanıcı: kapsama ekle | hariç tut | sonra karar ver

Adaylar hiçbir öneri veya taramanın girdisi olamaz: kapsam değerlendirici onları zaten
reddeder (kural yok), öneri motoru da yalnızca ``in_scope`` varlıkları kullanır.
``accept``/``reject`` yalnızca listede gerçekten aday olan değerleri kabul eder; genel
kapsam genişletme ``orbis scope add`` ile yapılır.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from orbis.core.exceptions import InvalidTargetError, ScopeRuleError
from orbis.core.models.enums import TestType
from orbis.core.services.scope import ScopeService
from orbis.i18n import _
from orbis.normalize import TargetKind, classify_target
from orbis.scope.rules import RuleAction, RuleKind, ScopeRule
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.tables import Host, Hostname, HostnameResolution


@dataclass(frozen=True)
class Candidate:
    kind: str  # "host" | "hostname"
    value: str
    first_seen: datetime
    last_seen: datetime
    related: tuple[str, ...] = ()  # bağlı adlar / IP'ler (seviye 2 korelasyon)


@dataclass
class CandidateList:
    items: list[Candidate] = field(default_factory=list)
    wildcard_hidden: dict[str, int] = field(default_factory=dict)  # üst alan → gizlenen ad sayısı


class CandidateService:
    def __init__(
        self,
        db: Database,
        scope: ScopeService,
        audit: AuditLog,
        recompute: Callable[[], dict[str, int]],
    ) -> None:
        self.db = db
        self.scope = scope
        self.audit = audit
        self.recompute = recompute

    def list(self) -> CandidateList:
        out = CandidateList()
        with self.db.session() as s:
            hosts = s.scalars(
                select(Host)
                .options(selectinload(Host.resolutions).selectinload(HostnameResolution.hostname))
                .where(Host.scope_status == "candidate")
                .order_by(Host.ip)
            ).all()
            for h in hosts:
                names = tuple(sorted({r.hostname.name for r in h.resolutions}))
                out.items.append(Candidate("host", h.ip, h.first_seen, h.last_seen, names))
            names_q = s.scalars(
                select(Hostname)
                .options(selectinload(Hostname.resolutions).selectinload(HostnameResolution.host))
                .order_by(Hostname.name)
            ).all()
            hidden: dict[str, int] = defaultdict(int)
            for hn in names_q:
                if hn.wildcard and hn.scope_status == "out_of_scope":
                    hidden[hn.name.split(".", 1)[1] if "." in hn.name else hn.name] += 1
                elif hn.scope_status == "candidate":
                    ips = tuple(sorted({r.host.ip for r in hn.resolutions}))
                    out.items.append(
                        Candidate("hostname", hn.name, hn.first_seen, hn.last_seen, ips)
                    )
            out.wildcard_hidden = dict(hidden)
        return out

    def _require_candidate(self, value: str) -> tuple[RuleKind, str]:
        try:
            target = classify_target(value)
        except InvalidTargetError as exc:
            raise ScopeRuleError(
                _("Geçersiz aday: {value!r}").format(value=value), why=exc.what
            ) from exc
        if target.kind not in (TargetKind.IP, TargetKind.HOSTNAME):
            raise ScopeRuleError(
                _("Adaylar yalnızca tek bir IP veya ad olabilir."),
                fix=_("Aralık veya wildcard eklemek için: orbis scope add"),
            )
        current = {c.value for c in self.list().items}
        if target.value not in current:
            raise ScopeRuleError(
                _("{value} kapsam kararı bekleyen bir aday değil.").format(value=target.value),
                fix=_("Adaylar: orbis scope candidates  (kapsam eklemek için: orbis scope add)"),
            )
        kind = RuleKind.IP if target.kind is TargetKind.IP else RuleKind.DOMAIN
        return kind, target.value

    def accept(
        self, value: str, tests: tuple[TestType, ...] | None = None, note: str = ""
    ) -> ScopeRule:
        kind, canon = self._require_candidate(value)
        rule = self.scope.build_rule(
            canon, RuleAction.INCLUDE, tests, kind, note or "aday akışından kabul edildi"
        )
        self.scope.add_rule(rule)
        self.audit.write("candidate.accepted", value=canon, rule=rule.id)
        self.recompute()
        return rule

    def reject(self, value: str, note: str = "") -> ScopeRule:
        kind, canon = self._require_candidate(value)
        rule = self.scope.build_rule(
            canon, RuleAction.EXCLUDE, None, kind, note or "aday akışından hariç tutuldu"
        )
        self.scope.add_rule(rule)
        self.audit.write("candidate.rejected", value=canon, rule=rule.id)
        self.recompute()
        return rule
