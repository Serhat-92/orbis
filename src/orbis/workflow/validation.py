"""Workflow statik doğrulaması ve risk özeti (spec 11.3 "Yükleme sırasında doğrulama").

Saftır: adaptörleri değil, manifestlerinden çıkarılmış ``AdapterInfo`` kayıtlarını alır.
Tüm sorunlar toplanır ve birlikte raporlanır; ilk hatada durulmaz.

Kodlar:
    E7010 şema / bilinmeyen alan        E7013 başvuru (needs, from, ${…}, when)
    E7011 döngü                         E7014 bilinmeyen adaptör / builtin
    E7012 tip uyumsuzluğu               E7015 platform sürümü
    E7016 adaptör kısıtı (profil, timeout, onay)
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from orbis.core.models.enums import Risk, TestType
from orbis.i18n import _
from orbis.workflow.expressions import ExpressionError, Ref, parse_template, references
from orbis.workflow.filters import FilterError, validate_where
from orbis.workflow.loader import Issue
from orbis.workflow.schema import BUILTINS, Step, Workflow
from orbis.workflow.types import (
    INPUT_FEEDS,
    SELECT_DEFAULT_ORDER,
    SELECTABLE_FIELDS,
    TARGET_FIELDS,
    any_accepts,
)

ADAPTER_WITH_KEYS = frozenset({"targets", "target", "url", "profile", "ports", "wordlist"})
SELECT_WITH_KEYS = frozenset({"from", "entity", "where"})
REPORT_WITH_KEYS = frozenset({"format", "include"})
REPORT_FORMATS = frozenset({"md", "markdown"})
REPORT_INCLUDES = frozenset({"assets", "findings", "diff_with_previous"})


@dataclass(frozen=True)
class AdapterInfo:
    """Doğrulamanın bir adaptör hakkında bilmesi gerekenler (manifestten)."""

    id: str
    consumes: tuple[str, ...]
    produces: tuple[str, ...]
    test_type: TestType
    profiles: Mapping[str, Risk]
    max_timeout: int | None = None
    transient_exit_codes: tuple[int, ...] = ()
    contacts_target: bool = True


@dataclass(frozen=True)
class StepSummary:
    id: str
    uses: str
    risk: Risk | None  # builtin → None
    approval: str  # "onaysız" | "her çalıştırmada" | "her zaman (MÜDAHALECİ)"
    for_each: str | None


@dataclass
class Validation:
    workflow: Workflow
    errors: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    steps: list[StepSummary] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def max_risk(self) -> Risk | None:
        risks = [s.risk for s in self.steps if s.risk is not None]
        return Risk.max(*risks) if risks else None

    @property
    def approval_steps(self) -> list[StepSummary]:
        return [s for s in self.steps if s.approval != "onaysız"]


def _version(text: str) -> tuple[int, ...]:
    m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", text)
    if not m:
        return (0,)
    return tuple(int(x or 0) for x in m.groups())


def _refs_of(value: Any) -> list[Ref]:
    """Geçersiz şablonları yok sayar (hatası adım doğrulamasında ayrıca raporlanır)."""
    try:
        return references(value)
    except ExpressionError:
        return []


def _single_ref(value: Any) -> Ref | None:
    """Değer tam olarak tek bir başvuruysa onu döndürür (``"${inputs.p}"``)."""
    if not isinstance(value, str):
        return None
    try:
        parts = parse_template(value.strip())
    except ExpressionError:
        return None
    return parts[0] if len(parts) == 1 and isinstance(parts[0], Ref) else None


class _Validator:
    def __init__(
        self, wf: Workflow, adapters: Mapping[str, AdapterInfo], platform_version: str
    ) -> None:
        self.wf = wf
        self.adapters = adapters
        self.platform = platform_version
        self.v = Validation(wf)
        self.ids = {s.id for s in wf.steps}
        self.ancestors: dict[str, set[str]] = {}
        self.item_entity: dict[str, str | None] = {}  # select / adaptör adımı → öğe varlığı
        # Zaten hata vermiş adımlar: bunlara bağlı tip kontrolleri ikinci hata üretmez
        self.broken: set[str] = set()

    def err(self, code: str, where: str, msg: str) -> None:
        self.v.errors.append(Issue(code, where, msg))

    def warn(self, code: str, where: str, msg: str) -> None:
        self.v.warnings.append(Issue(code, where, msg))

    # ------------------------------------------------------------------ çalıştır
    def run(self) -> Validation:
        self._platform()
        order = self._needs_and_cycles()
        for sid in order:
            self._step(self.wf.step(sid))
        self._unused_inputs()
        return self.v

    def _platform(self) -> None:
        if self.wf.min_platform and _version(self.platform) < _version(self.wf.min_platform):
            self.err(
                "E7015",
                "min_platform",
                _("bu workflow orbis ≥ {min_platform} ister; kurulu sürüm {platform}").format(
                    min_platform=self.wf.min_platform, platform=self.platform
                ),
            )

    def _needs_and_cycles(self) -> list[str]:
        """Bağımlılık sırasını döndürür (döngü varsa dosyadaki sıra)."""
        for s in self.wf.steps:
            for n in s.needs:
                if n == s.id:
                    self.err("E7011", f"steps.{s.id}.needs", _("adım kendisine bağımlı olamaz"))
                elif n not in self.ids:
                    self.err("E7013", f"steps.{s.id}.needs", _("bilinmeyen adım: {n}").format(n=n))
        graph = {s.id: [n for n in s.needs if n in self.ids and n != s.id] for s in self.wf.steps}
        cycle = _find_cycle(graph)
        if cycle:
            self.err("E7011", "steps", _("döngü: ") + " → ".join(cycle))
            return [st.id for st in self.wf.steps]
        order = _topo(graph)
        for sid in order:
            acc: set[str] = set()
            for n in graph[sid]:
                acc |= {n} | self.ancestors.get(n, set())
            self.ancestors[sid] = acc
        return order

    def _unused_inputs(self) -> None:
        used = {r.name for s in self.wf.steps for r in _refs_of(s.with_) if r.kind == "inputs"}
        for name in self.wf.inputs:
            if name not in used:
                self.warn("E7013", f"inputs.{name}", _("hiçbir adımda kullanılmıyor"))

    # ------------------------------------------------------------------ adım
    def _templates(self, s: Step, where: str) -> None:
        """Her ``with`` değeri dilbilgisine uymalı (builtin'ler dahil; T7)."""

        def walk(value: Any, path: str) -> None:
            if isinstance(value, str):
                try:
                    parse_template(value)
                except ExpressionError as exc:
                    self.err("E7013", path, exc.what)
            elif isinstance(value, list):
                for i, v in enumerate(value):
                    walk(v, f"{path}.{i}")
            elif isinstance(value, dict):
                for k, v in value.items():
                    walk(v, f"{path}.{k}")

        walk(s.with_, f"{where}.with")

    def _step(self, s: Step) -> None:
        where = f"steps.{s.id}"
        self._templates(s, where)
        anc = self.ancestors.get(s.id, set())
        if s.when is not None and s.when.step not in anc:
            self.err(
                "E7013",
                f"{where}.when.step",
                _("{step} bu adımın bağımlılıklarında değil").format(step=s.when.step),
            )
        if s.for_each is not None and s.for_each not in s.needs:
            self.err(
                "E7013",
                f"{where}.for_each",
                _("{for_each} needs içinde olmalı").format(for_each=s.for_each),
            )

        if s.is_builtin:
            if s.uses not in BUILTINS:
                self.err(
                    "E7014",
                    f"{where}.uses",
                    f"bilinmeyen builtin: {s.uses} ({', '.join(BUILTINS)})",
                )
                return
            if s.uses == "builtin/select":
                self._select(s, where, anc)
            else:
                self._report(s, where)
            self.v.steps.append(StepSummary(s.id, s.uses, None, _("onaysız"), s.for_each))
            return

        info = self.adapters.get(s.uses)
        if info is None:
            known = ", ".join(sorted(self.adapters)) or "(yok)"
            self.err(
                "E7014",
                f"{where}.uses",
                _("bilinmeyen adaptör: {uses} (kurulu: {known})").format(uses=s.uses, known=known),
            )
            self.broken.add(s.id)
            return
        self.item_entity[s.id] = next((e for e in SELECT_DEFAULT_ORDER if e in info.produces), None)
        self._adapter_with(s, where, info, anc)
        risk = self._risk(s, info)
        self._approval(s, where, risk)
        self._timeout_retry(s, where, info)

    # ------------------------------------------------------------------ builtin
    def _select(self, s: Step, where: str, anc: set[str]) -> None:
        w = s.with_
        for key in w:
            if key not in SELECT_WITH_KEYS:
                self.err("E7010", f"{where}.with.{key}", "bilinmeyen alan")
        source = w.get("from")
        if not isinstance(source, str) or not source:
            self.err("E7010", f"{where}.with.from", _("zorunlu (kaynak adım kimliği)"))
            return
        if source not in s.needs:
            self.err(
                "E7013",
                f"{where}.with.from",
                _("{source} needs içinde olmalı").format(source=source),
            )
            self.broken.add(s.id)
            return
        if source in self.broken:
            self.broken.add(s.id)
            return
        produced = self._produces(source)
        entity = w.get("entity")
        if entity is None:
            entity = next((e for e in SELECT_DEFAULT_ORDER if e in produced), None)
            if entity is None:
                self.err(
                    "E7012",
                    f"{where}.with.from",
                    _("{source} seçilebilir bir varlık üretmiyor").format(source=source),
                )
                return
        elif entity not in SELECTABLE_FIELDS:
            self.err(
                "E7010",
                f"{where}.with.entity",
                _("seçilebilir: {v0}").format(v0=", ".join(SELECTABLE_FIELDS)),
            )
            return
        elif entity not in produced:
            self.err(
                "E7012",
                f"{where}.with.entity",
                _("{source} '{entity}' üretmiyor ({v2})").format(
                    source=source, entity=entity, v2=", ".join(sorted(produced)) or "—"
                ),
            )
        self.item_entity[s.id] = str(entity)
        where_clause = w.get("where", {})
        if not isinstance(where_clause, dict):
            self.err("E7010", f"{where}.with.where", _("bir eşleme olmalı"))
            return
        try:
            validate_where(normalize_where(where_clause), SELECTABLE_FIELDS[str(entity)])
        except FilterError as exc:
            self.err("E7010", f"{where}.with.where", exc.what)

    def _report(self, s: Step, where: str) -> None:
        w = s.with_
        for key in w:
            if key not in REPORT_WITH_KEYS:
                self.err("E7010", f"{where}.with.{key}", "bilinmeyen alan")
        fmt = w.get("format", "md")
        if fmt not in REPORT_FORMATS:
            self.err(
                "E7010", f"{where}.with.format", f"desteklenen: {', '.join(sorted(REPORT_FORMATS))}"
            )
        include = w.get("include", [])
        if not isinstance(include, list) or any(i not in REPORT_INCLUDES for i in include):
            self.err(
                "E7010", f"{where}.with.include", f"izinli: {', '.join(sorted(REPORT_INCLUDES))}"
            )

    def _produces(self, step_id: str) -> set[str]:
        st = self.wf.step(step_id)
        if st.uses == "builtin/select":
            ent = self.item_entity.get(step_id)
            return {ent} if ent else set()
        info = self.adapters.get(st.uses)
        return set(info.produces) if info else set()

    # ------------------------------------------------------------------ adaptör
    def _adapter_with(self, s: Step, where: str, info: AdapterInfo, anc: set[str]) -> None:
        w = s.with_
        for key in w:
            if key not in ADAPTER_WITH_KEYS:
                self.err("E7010", f"{where}.with.{key}", "bilinmeyen alan")
        targets = [k for k in TARGET_FIELDS if k in w]
        if not targets:
            self.err("E7010", f"{where}.with", _("hedef alanı yok (targets, target veya url)"))
        if len(targets) > 1:
            self.err(
                "E7010",
                f"{where}.with",
                _("tek hedef alanı verin: {v0}").format(v0=", ".join(sorted(targets))),
            )

        # for_each tip kontrolü: kaynak adımın ürettiği öğeler bu adaptörü besleyebilir mi?
        if s.for_each and s.for_each in self.ids and s.for_each not in self.broken:
            produced = self._produces(s.for_each)
            if not any(any_accepts(info.consumes, p) for p in produced):
                self.err(
                    "E7012",
                    f"{where}.for_each",
                    _("{for_each} öğeleri ({v1}) {uses} girdisine ({v3}) uymuyor").format(
                        for_each=s.for_each,
                        v1=", ".join(sorted(produced)) or "—",
                        uses=s.uses,
                        v3=", ".join(info.consumes),
                    ),
                )

        for key, value in w.items():
            for ref in _refs_of(value):
                self._ref(
                    s, f"{where}.with.{key}", ref, anc, info if key in TARGET_FIELDS else None
                )

        prof = w.get("profile")
        if isinstance(prof, str) and not _refs_of(prof) and prof not in info.profiles:
            self.err(
                "E7016", f"{where}.with.profile", f"{s.uses} profilleri: {', '.join(info.profiles)}"
            )

    def _ref(
        self, s: Step, where: str, ref: Ref, anc: set[str], target_of: AdapterInfo | None
    ) -> None:
        if ref.kind == "inputs":
            inp = self.wf.inputs.get(ref.name)
            if inp is None:
                self.err("E7013", where, f"bilinmeyen girdi: {ref.name}")
            elif target_of is not None and not (
                INPUT_FEEDS.get(inp.type, frozenset()) & set(target_of.consumes)
            ):
                self.err(
                    "E7012",
                    where,
                    f"{ref.name} ({inp.type}) {s.uses} girdisine "
                    f"({', '.join(target_of.consumes)}) uymuyor",
                )
            elif target_of is None and where.endswith(".profile") and inp.type != "profile":
                self.err(
                    "E7012",
                    where,
                    _("{name} ({type}) bir profil değil").format(name=ref.name, type=inp.type),
                )
        elif ref.kind == "item":
            if s.for_each is None:
                self.err(
                    "E7013", where, _("${item.…} yalnızca for_each adımlarında kullanılabilir")
                )
                return
            ent = self.item_entity.get(s.for_each)
            if ent and ref.name not in SELECTABLE_FIELDS.get(ent, frozenset()):
                self.err(
                    "E7013",
                    where,
                    _("{ent} öğesinde '{name}' alanı yok").format(ent=ent, name=ref.name),
                )
        elif ref.name not in anc:
            self.err(
                "E7013", where, _("{name} bu adımın bağımlılıklarında değil").format(name=ref.name)
            )

    def _risk(self, s: Step, info: AdapterInfo) -> Risk:
        """Adımın risk düzeyi: profilin riski. Profil bir girdiden geliyorsa girdinin
        varsayılanı kullanılır (uyarıyla); bilinemiyorsa adaptörün en yüksek profil riski."""
        prof = s.with_.get("profile", "standard")
        if not isinstance(prof, str):
            return Risk.max(*info.profiles.values())
        ref = _single_ref(prof)
        if ref is None and not _refs_of(prof):
            # Bilinmeyen profil zaten E7016; onay kontrolü için standart profilin riski
            return info.profiles.get(prof) or info.profiles["standard"]
        inp = self.wf.inputs.get(ref.name) if ref is not None and ref.kind == "inputs" else None
        if inp is not None and inp.default in info.profiles:
            self.warn(
                "E7016",
                f"steps.{s.id}.with.profile",
                _(
                    "risk varsayılan profil '{default}' ile hesaplandı; başka profil verilirse "
                    "değişebilir"
                ).format(default=inp.default),
            )
            return info.profiles[str(inp.default)]
        return Risk.max(*info.profiles.values())

    def _approval(self, s: Step, where: str, risk: Risk) -> None:
        if risk is Risk.INTRUSIVE:
            label = _("her zaman (MÜDAHALECİ)")
        elif s.approval == "required" or (
            s.approval == "by_risk" and risk.rank >= Risk.ACTIVE.rank
        ):
            label = _("her çalıştırmada")
        else:
            label = _("onaysız")
        if s.approval == "auto" and risk.rank >= Risk.ACTIVE.rank:
            self.err(
                "E7016",
                f"{where}.approval",
                _(
                    "auto yalnızca PASİF ve AKTİF-HAFİF adımlarda geçerli; bu adım {label_tr}"
                ).format(label_tr=risk.label_tr),
            )
        self.v.steps.append(StepSummary(s.id, s.uses, risk, label, s.for_each))

    def _timeout_retry(self, s: Step, where: str, info: AdapterInfo) -> None:
        if s.timeout and info.max_timeout and s.timeout > info.max_timeout:
            self.err(
                "E7016",
                f"{where}.timeout",
                _("{uses} için üst sınır {max_timeout} sn").format(
                    uses=s.uses, max_timeout=info.max_timeout
                ),
            )
        if s.retry and "TRANSIENT_EXIT" in s.retry.on and not info.transient_exit_codes:
            self.warn(
                "E7016",
                f"{where}.retry.on",
                _("{uses} geçici çıkış kodu tanımlamıyor; TRANSIENT_EXIT hiç tetiklenmez").format(
                    uses=s.uses
                ),
            )


def normalize_where(where: Mapping[str, Any]) -> dict[str, Any]:
    """``state: open`` kısaltması → ``state: {eq: open}`` (spec 11.3 örneği)."""
    return {k: (v if isinstance(v, dict) else {"eq": v}) for k, v in where.items()}


def _find_cycle(graph: Mapping[str, list[str]]) -> list[str] | None:
    """Bir döngü varsa adımlarını sırayla döndürür (ilk adım sonda tekrar eder)."""
    color: dict[str, int] = dict.fromkeys(graph, 0)  # 0 beyaz, 1 gri, 2 siyah
    stack: list[str] = []

    def visit(node: str) -> list[str] | None:
        color[node] = 1
        stack.append(node)
        for nxt in graph[node]:
            if color[nxt] == 1:
                return [*stack[stack.index(nxt) :], nxt]
            if color[nxt] == 0:
                found = visit(nxt)
                if found:
                    return found
        stack.pop()
        color[node] = 2
        return None

    for n in graph:
        if color[n] == 0:
            found = visit(n)
            if found:
                # needs ters yönlüdür (a needs b → b önce çalışır); okunur sıra için çevir
                return list(reversed(found))
    return None


def _topo(graph: Mapping[str, list[str]]) -> list[str]:
    """Bağımlılıklar önce (graph[x] = x'in needs listesi). Döngüsüz olduğu varsayılır."""
    out: list[str] = []
    done: set[str] = set()

    def visit(n: str) -> None:
        if n in done:
            return
        for d in graph[n]:
            visit(d)
        done.add(n)
        out.append(n)

    for n in graph:
        visit(n)
    return out


def validate(
    wf: Workflow, adapters: Mapping[str, AdapterInfo], platform_version: str
) -> Validation:
    return _Validator(wf, adapters, platform_version).run()
