"""Yerleşik bilgi sistemi: parametre ve hata açıklamaları (spec 5.7)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib import resources
from pathlib import Path

import yaml

DATA_DIR = Path(str(resources.files("aracim.knowledge") / "data"))


@dataclass(frozen=True)
class ParamEntry:
    tool: str
    token: str
    summary: str
    details: str = ""
    takes_value: bool = False
    risk: str | None = None
    requires_root: bool = False


@dataclass(frozen=True)
class ErrorEntry:
    code: str
    title: str
    details: str = ""
    fix: str = ""


@dataclass(frozen=True)
class ToolEntry:
    id: str
    name: str
    summary: str
    details: str = ""


class KnowledgeService:
    def __init__(self, data_dir: Path = DATA_DIR) -> None:
        self.data_dir = data_dir

    def param(self, tool: str, token: str) -> ParamEntry | None:
        return _load_params(self.data_dir, tool).get(token)

    def params(self, tool: str) -> dict[str, ParamEntry]:
        return dict(_load_params(self.data_dir, tool))

    def tool(self, tool: str) -> ToolEntry | None:
        path = self.data_dir / "tools" / tool / "tool.yaml"
        if not path.is_file():
            return None
        d = yaml.safe_load(path.read_text(encoding="utf-8"))
        return ToolEntry(
            id=tool, name=d["name"], summary=d["summary"], details=d.get("details", "")
        )

    def error(self, code: str) -> ErrorEntry | None:
        return _load_errors(self.data_dir).get(code.upper())


@cache
def _load_params(data_dir: Path, tool: str) -> dict[str, ParamEntry]:
    out: dict[str, ParamEntry] = {}
    pdir = data_dir / "tools" / tool / "params"
    if not pdir.is_dir():
        return out
    for f in sorted(pdir.glob("*.yaml")):
        d = yaml.safe_load(f.read_text(encoding="utf-8"))
        entry = ParamEntry(
            tool=tool,
            token=d["token"],
            summary=d["summary"],
            details=d.get("details", ""),
            takes_value=bool(d.get("takes_value", False)),
            risk=d.get("risk"),
            requires_root=bool(d.get("requires_root", False)),
        )
        out[entry.token] = entry
    return out


@cache
def _load_errors(data_dir: Path) -> dict[str, ErrorEntry]:
    path = data_dir / "errors.yaml"
    if not path.is_file():
        return {}
    d = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {
        code: ErrorEntry(
            code=code, title=v["title"], details=v.get("details", ""), fix=v.get("fix", "")
        )
        for code, v in d.items()
    }
