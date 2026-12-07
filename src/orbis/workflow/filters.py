"""Bildirimsel seçim dili (ADR-006): ``eval`` yok, yalnızca sabit operatörler."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from orbis.core.exceptions import OrbisError


class FilterError(OrbisError):
    code = "E7003"


def _num(a: Any, b: Any, op: Callable[[Any, Any], bool]) -> bool:
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and op(a, b)


OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "in": lambda a, b: isinstance(b, list) and a in b,
    "not_in": lambda a, b: isinstance(b, list) and a not in b,
    "gt": lambda a, b: _num(a, b, lambda x, y: x > y),
    "gte": lambda a, b: _num(a, b, lambda x, y: x >= y),
    "lt": lambda a, b: _num(a, b, lambda x, y: x < y),
    "lte": lambda a, b: _num(a, b, lambda x, y: x <= y),
    "exists": lambda a, b: (a is not None) == bool(b),
    "contains": lambda a, b: isinstance(a, str) and isinstance(b, str) and b.lower() in a.lower(),
}


def validate_where(where: Mapping[str, Any], fields: frozenset[str]) -> None:
    for field, cond in where.items():
        if field not in fields:
            raise FilterError(f"Bilinmeyen alan: {field!r} (izinli: {', '.join(sorted(fields))})")
        if not isinstance(cond, Mapping) or not cond:
            raise FilterError(f"{field}: koşul bir operatör sözlüğü olmalı")
        for op in cond:
            if op == "regex":
                raise FilterError(
                    "regex operatörü desteklenmiyor",
                    why="Python 're' ReDoS'a açık; zaman sınırlı bir motor (google-re2) "
                    "Faz 4'te eklenmedi (karar: docs/plans/faz-4.md).",
                    fix="eq, in, contains veya not_in kullanın.",
                )
            if op not in OPERATORS:
                raise FilterError(f"Bilinmeyen operatör: {op!r}")


def matches(record: Mapping[str, Any], where: Mapping[str, Any]) -> bool:
    for field, cond in where.items():
        value = record.get(field)
        for op, expected in cond.items():
            if not OPERATORS[op](value, expected):
                return False
    return True
