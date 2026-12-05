"""Hedef ve argüman doğrulama (T1, T2)."""

from __future__ import annotations

import re
from collections.abc import Iterable

from aracim.core.exceptions import InputError, InvalidTargetError
from aracim.normalize import Target, classify_target

# Shell meta karakterleri: shell kullanılmasa bile hedeflerde anlamsızdır ve
# bir enjeksiyon girişimine işaret eder.
_SHELL_META = re.compile(r"[;&|`$<>(){}\[\]\\'\"\s*?!#~^]")


def validate_target(value: str) -> Target:
    if not isinstance(value, str) or not value:
        raise InvalidTargetError("Boş hedef.")
    # URL'lerde [ ] (IPv6) ve ? # olabilir; normalize_url bunları ayrıştırır.
    probe = value if "://" not in value else value.split("://", 1)[1].split("/", 1)[0]
    if "://" not in value and _SHELL_META.search(probe):
        raise InvalidTargetError(
            f"Hedef izin verilmeyen karakter içeriyor: {value!r}",
            why="Shell meta karakterleri bir hedefte geçerli değildir (T2).",
        )
    if "://" in value and re.search(r"[;&|`$<>\s'\"\\]", value):
        raise InvalidTargetError(f"URL izin verilmeyen karakter içeriyor: {value!r}")
    return classify_target(value)


def validate_targets(values: Iterable[str]) -> tuple[Target, ...]:
    targets = tuple(validate_target(v) for v in values)
    if not targets:
        raise InvalidTargetError("En az bir hedef gerekli.")
    seen: set[str] = set()
    out: list[Target] = []
    for t in targets:
        if t.value not in seen:
            seen.add(t.value)
            out.append(t)
    return tuple(out)


def validate_raw_args(raw: Iterable[str], forbidden: Iterable[str]) -> tuple[str, ...]:
    """Advanced Mode ham argümanları: girdi/çıktı dosyası bayrakları yasak."""
    forbidden_set = set(forbidden)
    out: list[str] = []
    for token in raw:
        if "\x00" in token:
            raise InputError("Ham argümanda NUL baytı.")
        if any(_matches_flag(token, f) for f in forbidden_set):
            raise InputError(
                f"Bu bayrak ham argüman olarak kullanılamaz: {token!r}",
                why="Girdi/çıktı dosyası bayrakları platform tarafından yönetilir (T1, T4).",
            )
        out.append(token)
    return tuple(out)


def _matches_flag(token: str, flag: str) -> bool:
    if token == flag or token.startswith(flag + "="):
        return True
    # Kısa bayraklar değeri bitişik alabilir: -oX/tmp/x, -iLhosts.txt
    return not flag.startswith("--") and token.startswith(flag) and not token.startswith("--")
