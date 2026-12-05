"""Yalnızca eklemeli denetim kaydı (spec 10.7, T6 maskeleme ile)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from aracim.core.models.ids import utcnow
from aracim.security.redaction import redact_argv, redact_text


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, event: str, **fields: Any) -> dict[str, Any]:
        record: dict[str, Any] = {
            "ts": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event": event,
        }
        for key, value in fields.items():
            if key == "argv" and isinstance(value, (list, tuple)):
                record[key] = redact_argv([str(v) for v in value])
            elif isinstance(value, str):
                record[key] = redact_text(value)
            else:
                record[key] = value
        line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # O_APPEND: her yazma dosya sonuna gider; dosya hiçbir zaman kısaltılmaz.
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
        return record

    def read(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
