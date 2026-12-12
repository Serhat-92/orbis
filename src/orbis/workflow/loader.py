"""Workflow dosyasını güvenli yükleme (spec 11.3, 13.2 T7).

Workflow dosyaları paylaşılır ve indirilir: güvenilmeyen girdidir. Pydantic'ten önce, YAML
olay akışı üzerinde şunlar reddedilir:

- takma adlar (``*ref``) — "billion laughs" türü genişleme bombaları,
- açık etiketler (``!!python/object``, ``!custom`` …) — ``safe_load`` zaten çözmez; burada
  net bir hata mesajıyla daha erken durdurulur,
- aşırı iç içe yapı ve büyük dosya.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from orbis.core.exceptions import OrbisError
from orbis.i18n import _
from orbis.workflow.schema import Workflow

MAX_BYTES = 256 * 1024


class _Loader(yaml.SafeLoader):
    """YAML 1.1'in ``on/off/yes/no`` → bool dönüşümü olmadan SafeLoader.

    Spec'in kendi örneğindeki ``retry: {on: [TIMEOUT]}`` aksi hâlde ``{True: [...]}`` olur.
    Yalnızca ``true``/``false`` bool sayılır (YAML 1.2 davranışı).
    """


_Loader.yaml_implicit_resolvers = {
    key: [(tag, regex) for tag, regex in resolvers if tag != "tag:yaml.org,2002:bool"]
    for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
for _first in "tTfF":
    _Loader.add_implicit_resolver(
        "tag:yaml.org,2002:bool",
        re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
        [_first],
    )
MAX_DEPTH = 16


@dataclass(frozen=True)
class Issue:
    code: str
    where: str  # "steps.dirs.for_each", "dosya" …
    message: str

    def __str__(self) -> str:
        return f"{self.code} {self.where}: {self.message}"


class WorkflowError(OrbisError):
    """Bir veya daha fazla doğrulama sorunu. Tümü birlikte raporlanır."""

    code = "E7010"

    def __init__(self, issues: list[Issue], source: str = "workflow") -> None:
        first = issues[0]
        super().__init__(
            _("{source}: {v1} doğrulama sorunu").format(source=source, v1=len(issues))
            if len(issues) > 1
            else f"{source}: {first}",
            fix=_("orbis workflow validate <dosya> ile tüm sorunları görün."),
            code=first.code,
        )
        self.issues = issues


def _check_events(text: str) -> None:
    depth = 0
    try:
        for ev in yaml.parse(text, Loader=_Loader):
            if isinstance(ev, yaml.AliasEvent):
                raise WorkflowError(
                    [Issue("E7010", "dosya", _("YAML takma adları (*ref) desteklenmez"))]
                )
            # PyYAML olaylarında ``tag`` yalnızca dosyada açıkça yazıldığında doludur
            tag = getattr(ev, "tag", None)
            if tag is not None:
                raise WorkflowError([Issue("E7010", "dosya", f"YAML etiketi desteklenmez: {tag}")])
            if isinstance(ev, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
                if depth > MAX_DEPTH:
                    raise WorkflowError(
                        [
                            Issue(
                                "E7010",
                                "dosya",
                                _("iç içe yapı {MAX_DEPTH} düzeyi aşıyor").format(
                                    MAX_DEPTH=MAX_DEPTH
                                ),
                            )
                        ]
                    )
            elif isinstance(ev, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
    except yaml.YAMLError as exc:
        raise WorkflowError(
            [Issue("E7010", "dosya", _("YAML ayrıştırılamadı: {exc}").format(exc=exc))]
        ) from exc


def _issues_from(exc: ValidationError, data: dict[str, Any]) -> list[Issue]:
    raw = data.get("steps")
    steps: list[Any] = raw if isinstance(raw, list) else []
    out = []
    for err in exc.errors():
        loc = list(err["loc"])
        # steps.3.retry → steps.dirs.retry (adım kimliği okunurluk için)
        if len(loc) > 1 and loc[0] == "steps" and isinstance(loc[1], int) and loc[1] < len(steps):
            sid = steps[loc[1]].get("id") if isinstance(steps[loc[1]], dict) else None
            if isinstance(sid, str):
                loc[1] = sid
        where = ".".join(str(p) for p in loc) or "workflow"
        msg = err["msg"].removeprefix("Value error, ")
        if err["type"] == "extra_forbidden":
            msg = _("bilinmeyen alan (yazım hatası olabilir)")
        out.append(Issue("E7010", where, msg))
    return out


def parse_workflow(text: str, source: str = "workflow") -> Workflow:
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise WorkflowError(
            [
                Issue(
                    "E7010",
                    "dosya",
                    _("dosya {v0} KiB sınırını aşıyor").format(v0=MAX_BYTES // 1024),
                )
            ],
            source,
        )
    _check_events(text)
    # yaml.load yasak (banned-api); SafeLoader alt sınıfı doğrudan kullanılır
    loader = _Loader(text)
    try:
        data: Any = loader.get_single_data()
    finally:
        loader.dispose()
    if not isinstance(data, dict):
        raise WorkflowError(
            [Issue("E7010", "dosya", _("kökte bir eşleme (mapping) bekleniyordu"))], source
        )
    try:
        return Workflow.model_validate(data)
    except ValidationError as exc:
        raise WorkflowError(_issues_from(exc, data), source) from exc


def load_workflow(path: Path) -> Workflow:
    if not path.is_file():
        raise WorkflowError(
            [Issue("E7010", "dosya", _("bulunamadı: {path}").format(path=path))], path.name
        )
    if path.stat().st_size > MAX_BYTES:
        raise WorkflowError(
            [
                Issue(
                    "E7010",
                    "dosya",
                    _("dosya {v0} KiB sınırını aşıyor").format(v0=MAX_BYTES // 1024),
                )
            ],
            path.name,
        )
    return parse_workflow(path.read_text(encoding="utf-8"), path.name)
