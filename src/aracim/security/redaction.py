"""Log ve rapor maskeleme (T6).

Ham çıktılar maskelenmez (kanıt bütünlüğü); maskeleme yalnızca kullanıcıya
gösterilen ve dışa aktarılan metinlere (audit, log, rapor) uygulanır.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

MASK = "***REDACTED***"

_SENSITIVE_HEADERS = ("authorization", "proxy-authorization", "cookie", "x-api-key", "x-auth-token")
_HEADER_RE = re.compile(
    r"(?i)\b(" + "|".join(re.escape(h) for h in _SENSITIVE_HEADERS) + r")\s*:\s*([^\r\n]+)"
)
_KV_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|api[_-]?key|secret|access[_-]?key)=([^&\s]+)"
)
_SENSITIVE_FLAGS = frozenset({"--password", "--token", "--api-key", "--cookie"})


def redact_text(value: str) -> str:
    out = _HEADER_RE.sub(lambda m: f"{m.group(1)}: {MASK}", value)
    return _KV_RE.sub(lambda m: f"{m.group(1)}={MASK}", out)


def redact_argv(argv: Sequence[str]) -> list[str]:
    out: list[str] = []
    mask_next = False
    for token in argv:
        if mask_next:
            out.append(MASK)
            mask_next = False
            continue
        if token in _SENSITIVE_FLAGS:
            out.append(token)
            mask_next = True
            continue
        out.append(redact_text(token))
    return out
