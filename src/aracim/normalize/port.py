from __future__ import annotations

import re

from aracim.core.exceptions import InvalidTargetError

TRANSPORTS = ("tcp", "udp", "sctp")
_PORT_RE = re.compile(r"^([0-9]{1,5})(?:/([A-Za-z]+))?$")


def _check(n: int, raw: str) -> int:
    if not 1 <= n <= 65535:
        raise InvalidTargetError(f"Port aralık dışı (1-65535): {raw!r}")
    return n


def normalize_port(value: str | int, default_transport: str = "tcp") -> tuple[str, int]:
    """``"80/TCP"`` → ``("tcp", 80)``."""
    if isinstance(value, int):
        return default_transport, _check(value, str(value))
    m = _PORT_RE.match(value.strip())
    if not m:
        raise InvalidTargetError(f"Geçersiz port: {value!r}")
    transport = (m.group(2) or default_transport).lower()
    if transport not in TRANSPORTS:
        raise InvalidTargetError(f"Bilinmeyen taşıma protokolü: {value!r}")
    return transport, _check(int(m.group(1)), value)


def parse_port_spec(spec: str) -> tuple[tuple[int, int], ...]:
    """``"80,443,8000-8999"`` → birleştirilmiş, sıralı aralıklar."""
    ranges: list[tuple[int, int]] = []
    for part in spec.split(","):
        p = part.strip()
        if not p:
            raise InvalidTargetError(f"Geçersiz port listesi: {spec!r}")
        if "-" in p:
            lo_s, _, hi_s = p.partition("-")
            if not (lo_s.isdigit() and hi_s.isdigit()):
                raise InvalidTargetError(f"Geçersiz port aralığı: {p!r}")
            lo, hi = _check(int(lo_s), p), _check(int(hi_s), p)
            if lo > hi:
                raise InvalidTargetError(f"Ters port aralığı: {p!r}")
        else:
            if not p.isdigit():
                raise InvalidTargetError(f"Geçersiz port: {p!r}")
            lo = hi = _check(int(p), p)
        ranges.append((lo, hi))
    ranges.sort()
    merged: list[tuple[int, int]] = []
    for lo, hi in ranges:
        if merged and lo <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return tuple(merged)


def format_port_ranges(ranges: tuple[tuple[int, int], ...]) -> str:
    return ",".join(str(lo) if lo == hi else f"{lo}-{hi}" for lo, hi in ranges)
