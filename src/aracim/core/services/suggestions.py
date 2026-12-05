from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select

from aracim.core.models.enums import TestType
from aracim.core.services.scope import ScopeService
from aracim.storage.database import Database
from aracim.storage.repositories.inventory import InventoryRepository
from aracim.storage.tables import Coverage
from aracim.workflow.suggestions import Rule, Suggestion, suggest


class SuggestionService:
    def __init__(self, db: Database, scope: ScopeService, rules: list[Rule] | None = None) -> None:
        self.db = db
        self.scope = scope
        self.rules = rules

    def compute(self, available: set[str]) -> list[Suggestion]:
        evaluator = self.scope.evaluator()
        evaluator.resolver = None  # öneri hedefleri IP tabanlı URL'lerdir

        def in_scope(target: str, test_type: TestType) -> bool:
            return evaluator.evaluate(target, test_type).allowed

        with self.db.session() as s:
            services = InventoryRepository(s).services()
            covered: dict[str, set[str]] = defaultdict(set)
            for target_key, check in s.execute(select(Coverage.target_key, Coverage.check)):
                covered[target_key].add(check)
            return suggest(
                services,
                available=available,
                in_scope=in_scope,
                covered=covered,
                rules=self.rules,
            )
