from __future__ import annotations

from collections.abc import Callable

from orbis.core.events import SCOPE_DECISION, EventBus
from orbis.core.exceptions import ScopeRuleError
from orbis.core.models.enums import TestType
from orbis.i18n import _
from orbis.scope.evaluator import (
    ScopeDecision,
    ScopeEvaluator,
    wide_cidr_needs_confirmation,
)
from orbis.scope.resolver import Resolver, system_resolver
from orbis.scope.rules import ALL_TESTS, RuleAction, RuleKind, ScopeFile, ScopeRule
from orbis.security.audit import AuditLog
from orbis.workspace.layout import WorkspaceLayout


def infer_rule_kind(value: str) -> RuleKind:
    if value.startswith("*."):
        return RuleKind.WILDCARD
    if "://" in value:
        return RuleKind.URL
    if "/" in value:
        return RuleKind.CIDR
    if all(c.isdigit() or c in ",-" for c in value):
        return RuleKind.PORT
    import ipaddress  # noqa: PLC0415

    try:
        ipaddress.ip_address(value)
    except ValueError:
        return RuleKind.DOMAIN
    return RuleKind.IP


class ScopeService:
    def __init__(
        self,
        layout: WorkspaceLayout,
        audit: AuditLog,
        bus: EventBus | None = None,
        resolver: Resolver | None = system_resolver,
        on_change: Callable[[], object] | None = None,
    ) -> None:
        self.layout = layout
        self.audit = audit
        self.bus = bus or EventBus()
        self.resolver = resolver
        # Kurallar değişince envanterin kapsam durumları yeniden hesaplanır (spec 10.5).
        # Önceden yalnızca tarama sonrası hesaplanıyordu: scope add/remove'dan sonra
        # varlık listesi, rapor ve TUI eski "aday/kapsam içi" işaretini gösteriyordu.
        self.on_change = on_change

    def load(self) -> ScopeFile:
        if not self.layout.scope_file.exists():
            return ScopeFile(workspace=self.layout.name)
        return ScopeFile.load(self.layout.scope_file)

    def build_rule(
        self,
        value: str,
        action: RuleAction,
        tests: tuple[TestType, ...] | None = None,
        kind: RuleKind | None = None,
        note: str = "",
    ) -> ScopeRule:
        sf = self.load()
        return ScopeRule(
            id=sf.next_rule_id(),
            action=action,
            kind=kind or infer_rule_kind(value),
            value=value,
            tests=tests or ALL_TESTS,
            note=note,
        )

    def needs_confirmation(self, rule: ScopeRule) -> bool:
        return wide_cidr_needs_confirmation(rule, self.load().settings)

    def add_rule(self, rule: ScopeRule) -> ScopeRule:
        sf = self.load()
        for existing in sf.rules:
            if (existing.action, existing.kind, existing.value) == (
                rule.action,
                rule.kind,
                rule.value,
            ):
                raise ScopeRuleError(_("Aynı kural zaten var: {id}").format(id=existing.id))
        sf.rules.append(rule)
        sf.dump(self.layout.scope_file)
        self.audit.write(
            "scope.rule_added",
            rule=rule.id,
            action=rule.action.value,
            kind=rule.kind.value,
            value=rule.value,
            tests=[t.value for t in rule.tests],
        )
        self._changed()
        return rule

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def remove_rule(self, rule_id: str) -> ScopeRule:
        sf = self.load()
        for r in sf.rules:
            if r.id == rule_id:
                sf.rules.remove(r)
                sf.dump(self.layout.scope_file)
                self.audit.write("scope.rule_removed", rule=r.id, value=r.value)
                self._changed()
                return r
        raise ScopeRuleError(_("Kural bulunamadı: {rule_id}").format(rule_id=rule_id))

    def evaluator(self) -> ScopeEvaluator:
        sf = self.load()
        return ScopeEvaluator(sf.rules, sf.settings, resolver=self.resolver)

    def check(
        self,
        target: str,
        test_type: TestType,
        *,
        ports: str | None = None,
        scan: str | None = None,
        record: bool = True,
        contacts_target: bool = True,
    ) -> ScopeDecision:
        decision = self.evaluator().evaluate(
            target, test_type, ports=ports, contacts_target=contacts_target
        )
        if record:
            self.audit.write(
                "scope.decision",
                target=decision.target,
                test_type=decision.test_type.value,
                allowed=decision.allowed,
                rules=list(decision.matched_rule_ids),
                reason=decision.reason,
                resolved=list(decision.resolved_addresses),
                scan=scan,
            )
            self.bus.emit(
                SCOPE_DECISION,
                workspace=self.layout.name,
                correlation_id=scan,
                data={"target": decision.target, "allowed": decision.allowed},
            )
        return decision
