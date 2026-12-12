"""Araç çıktısından ilerleme bilgisi (spec 6.4 ``scan.progress``).

Nmap ``--stats-every`` satırları (``About 42.10% done``) ve FFUF ilerleme satırları
(``:: Progress: [120/4614]``). Tanınmayan satır ilerleme üretmez.
"""

from __future__ import annotations

import re

_PROGRESS = re.compile(r"About ([0-9.]+)% done|::\s*Progress:\s*\[(\d+)/(\d+)\]")


def parse_progress(line: str) -> dict[str, float | int] | None:
    m = _PROGRESS.search(line)
    if m is None:
        return None
    if m.group(1):
        return {"percent": float(m.group(1))}
    return {"done": int(m.group(2)), "total": int(m.group(3))}
