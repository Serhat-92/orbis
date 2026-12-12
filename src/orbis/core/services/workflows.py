"""Workflow yükleme, statik doğrulama ve özet (spec 11.3). Hiçbir şey çalıştırmaz.

Faz 4'ün ilk dilimi: yalnızca ``validate`` ve ``show``. Yürütme ayrı dallarda gelir ve her
görevi ``ScanService`` üzerinden çalıştıracaktır (doğrudan CLI'daki doğrulamalar atlanmaz).
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from orbis import __version__
from orbis.adapters.base import Adapter
from orbis.core.models.enums import TestType
from orbis.i18n import _
from orbis.plugins.health import HealthReport
from orbis.scope.evaluator import ScopeDecision
from orbis.workflow.expressions import Context, ExpressionError, render
from orbis.workflow.loader import Issue, load_workflow
from orbis.workflow.schema import Workflow
from orbis.workflow.types import TARGET_FIELDS
from orbis.workflow.validation import (
    AdapterInfo,
    Validation,
    _refs_of,
    validate,
)


@dataclass
class InputCheck:
    name: str
    value: str
    decisions: list[ScopeDecision] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return all(d.allowed for d in self.decisions)


@dataclass
class WorkflowReport:
    path: Path
    validation: Validation
    test_types: list[TestType] = field(default_factory=list)  # kapsamın izin vermesi gerekenler
    inputs: list[InputCheck] = field(default_factory=list)

    @property
    def workflow(self) -> Workflow:
        return self.validation.workflow


def _ports(with_: Mapping[str, Any], inputs: Mapping[str, Any]) -> str | None:
    raw = with_.get("ports")
    if raw is None:
        return None
    try:
        return render(str(raw), Context(inputs=inputs))
    except ExpressionError:
        return None  # çalışma anında belli olur (ör. ${steps.…}); gerçek önizleme kontrol eder


def adapter_infos(adapters: Mapping[str, Adapter]) -> dict[str, AdapterInfo]:
    out: dict[str, AdapterInfo] = {}
    for aid, adapter in adapters.items():
        m = getattr(adapter, "manifest", None)
        if m is None:
            continue
        out[aid] = AdapterInfo(
            id=aid,
            consumes=tuple(m.consumes),
            produces=tuple(m.produces),
            test_type=m.scope_test_type,
            profiles={name: p.risk for name, p in m.profiles.items()},
            max_timeout=m.execution.max_timeout,
            transient_exit_codes=tuple(m.execution.transient_exit_codes),
            contacts_target=m.contacts_target,
        )
    return out


class WorkflowService:
    def __init__(
        self,
        adapters: Callable[[], Mapping[str, Adapter]],
        health: Callable[[], Coroutine[Any, Any, dict[str, HealthReport]]] | None = None,
        scope_check: Callable[[str, TestType, bool, str | None], ScopeDecision] | None = None,
        platform_version: str = __version__,
    ) -> None:
        self._adapters = adapters
        self._health = health
        self._scope_check = scope_check
        self.platform_version = platform_version

    async def inspect(
        self,
        path: Path,
        inputs: Mapping[str, str] | None = None,
        check_tools: bool = True,
    ) -> WorkflowReport:
        wf = load_workflow(path)  # şema hataları WorkflowError olarak yükselir
        infos = adapter_infos(self._adapters())
        result = validate(wf, infos, self.platform_version)
        order = list(TestType)
        report = WorkflowReport(
            path,
            result,
            test_types=sorted(
                {infos[s.uses].test_type for s in wf.steps if s.uses in infos}, key=order.index
            ),
        )
        if check_tools and self._health is not None and result.ok:
            health = await self._health()
            for s in wf.steps:
                h = health.get(s.uses)
                if h is not None and not h.usable:
                    result.warnings.append(
                        Issue(
                            "E2001",
                            f"steps.{s.id}.uses",
                            _("{uses} kullanılamıyor: {message}").format(
                                uses=s.uses, message=h.message
                            ),
                        )
                    )
        if inputs:
            report.inputs = self._check_inputs(wf, infos, inputs, result)
        return report

    def _check_inputs(
        self,
        wf: Workflow,
        infos: Mapping[str, AdapterInfo],
        given: Mapping[str, str],
        result: Validation,
    ) -> list[InputCheck]:
        out: list[InputCheck] = []
        for name, value in given.items():
            if name not in wf.inputs:
                result.errors.append(
                    Issue("E7013", f"--input {name}", _("workflow'da böyle bir girdi yok"))
                )
                continue
            check = InputCheck(name, value)
            out.append(check)
            if self._scope_check is None:
                continue
            # Girdiyi hedef olarak kullanan adımların test türleri, araçların hedefe dokunup
            # dokunmadığı (spec 10.4) ve adımın port listesiyle: doğrudan CLI'daki kontrolün aynısı.
            # Port listesi girdilerden geliyorsa yerleştirilir; port kurallı kapsamlarda portsuz
            # kontrol, gerçek önizleme izin verse bile yanlışlıkla ret üretirdi.
            values = {n: i.default for n, i in wf.inputs.items() if i.default is not None}
            values.update(given)
            seen: set[tuple[TestType, bool, str | None]] = set()
            for s in wf.steps:
                info = infos.get(s.uses)
                if info is None:
                    continue
                for key in TARGET_FIELDS & set(s.with_):
                    refs = _refs_of(s.with_[key])
                    if any(r.kind == "inputs" and r.name == name for r in refs):
                        seen.add((info.test_type, info.contacts_target, _ports(s.with_, values)))
            for test_type, contacts, ports in sorted(seen, key=lambda x: (x[0].value, x[2] or "")):
                check.decisions.append(self._scope_check(value, test_type, contacts, ports))
        for name, inp in wf.inputs.items():
            if inp.required and name not in given:
                result.warnings.append(
                    Issue("E7013", f"inputs.{name}", "zorunlu girdi verilmedi (--input)")
                )
        return out
