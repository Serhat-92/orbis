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

# ``${…}`` başvurusu: yalnızca nokta yolu. Aritmetik, indeks, çağrı yok (ADR-006, T7).
REF = re.compile(r"\$\{([^{}]*)\}")
_IDENT = r"[a-z_][a-z0-9_]*"
REF_PATH = re.compile(
    rf"^(?:inputs\.(?P<input>{_IDENT})|item\.(?P<item>{_IDENT})"
    rf"|steps\.(?P<step>{_IDENT})\.(?P<field>{_IDENT}))$"
)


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


def _refs(value: Any) -> list[str]:
    if isinstance(value, str):
        return REF.findall(value)
    if isinstance(value, list):
        return [r for v in value for r in _refs(v)]
    if isinstance(value, dict):
        return [r for v in value.values() for r in _refs(v)]
    return []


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
                f"bu workflow orbis ≥ {self.wf.min_platform} ister; kurulu sürüm {self.platform}",
            )

    def _needs_and_cycles(self) -> list[str]:
        """Bağımlılık sırasını döndürür (döngü varsa dosyadaki sıra)."""
        for s in self.wf.steps:
            for n in s.needs:
                if n == s.id:
                    self.err("E7011", f"steps.{s.id}.needs", "adım kendisine bağımlı olamaz")
                elif n not in self.ids:
                    self.err("E7013", f"steps.{s.id}.needs", f"bilinmeyen adım: {n}")
        graph = {s.id: [n for n in s.needs if n in self.ids and n != s.id] for s in self.wf.steps}
        cycle = _find_cycle(graph)
        if cycle:
            self.err("E7011", "steps", "döngü: " + " → ".join(cycle))
            return [st.id for st in self.wf.steps]
        order = _topo(graph)
        for sid in order:
            acc: set[str] = set()
            for n in graph[sid]:
                acc |= {n} | self.ancestors.get(n, set())
            self.ancestors[sid] = acc
        return order

    def _unused_inputs(self) -> None:
        used = {
            m.group("input")
            for s in self.wf.steps
            for r in _refs(s.with_)
            if (m := REF_PATH.match(r.strip())) and m.group("input")
        }
        for name in self.wf.inputs:
            if name not in used:
                self.warn("E7013", f"inputs.{name}", "hiçbir adımda kullanılmıyor")

    # ------------------------------------------------------------------ adım
    def _step(self, s: Step) -> None:
        where = f"steps.{s.id}"
        anc = self.ancestors.get(s.id, set())
        if s.when is not None and s.when.step not in anc:
            self.err(
                "E7013", f"{where}.when.step", f"{s.when.step} bu adımın bağımlılıklarında değil"
            )
        if s.for_each is not None and s.for_each not in s.needs:
            self.err("E7013", f"{where}.for_each", f"{s.for_each} needs içinde olmalı")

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
            self.v.steps.append(StepSummary(s.id, s.uses, None, "onaysız", s.for_each))
            return

        info = self.adapters.get(s.uses)
        if info is None:
            known = ", ".join(sorted(self.adapters)) or "(yok)"
            self.err("E7014", f"{where}.uses", f"bilinmeyen adaptör: {s.uses} (kurulu: {known})")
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
            self.err("E7010", f"{where}.with.from", "zorunlu (kaynak adım kimliği)")
            return
        if source not in s.needs:
            self.err("E7013", f"{where}.with.from", f"{source} needs içinde olmalı")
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
                    "E7012", f"{where}.with.from", f"{source} seçilebilir bir varlık üretmiyor"
                )
                return
        elif entity not in SELECTABLE_FIELDS:
            self.err(
                "E7010", f"{where}.with.entity", f"seçilebilir: {', '.join(SELECTABLE_FIELDS)}"
            )
            return
        elif entity not in produced:
            self.err(
                "E7012",
                f"{where}.with.entity",
                f"{source} '{entity}' üretmiyor ({', '.join(sorted(produced)) or '—'})",
            )
        self.item_entity[s.id] = str(entity)
        where_clause = w.get("where", {})
        if not isinstance(where_clause, dict):
            self.err("E7010", f"{where}.with.where", "bir eşleme olmalı")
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
            self.err("E7010", f"{where}.with", "hedef alanı yok (targets, target veya url)")
        if len(targets) > 1:
            self.err(
                "E7010", f"{where}.with", f"tek hedef alanı verin: {', '.join(sorted(targets))}"
            )

        # for_each tip kontrolü: kaynak adımın ürettiği öğeler bu adaptörü besleyebilir mi?
        if s.for_each and s.for_each in self.ids and s.for_each not in self.broken:
            produced = self._produces(s.for_each)
            if not any(any_accepts(info.consumes, p) for p in produced):
                self.err(
                    "E7012",
                    f"{where}.for_each",
                    f"{s.for_each} öğeleri ({', '.join(sorted(produced)) or '—'}) "
                    f"{s.uses} girdisine ({', '.join(info.consumes)}) uymuyor",
                )

        for key, value in w.items():
            for raw in _refs(value):
                self._ref(
                    s,
                    f"{where}.with.{key}",
                    raw.strip(),
                    anc,
                    info if key in TARGET_FIELDS else None,
                )

        prof = w.get("profile")
        if isinstance(prof, str) and not REF.search(prof) and prof not in info.profiles:
            self.err(
                "E7016", f"{where}.with.profile", f"{s.uses} profilleri: {', '.join(info.profiles)}"
            )

    def _ref(
        self, s: Step, where: str, ref: str, anc: set[str], target_of: AdapterInfo | None
    ) -> None:
        m = REF_PATH.match(ref)
        if m is None:
            self.err(
                "E7013",
                where,
                f"geçersiz başvuru ${{{ref}}} (yalnızca inputs.x, item.x, steps.id.x)",
            )
            return
        if m.group("input"):
            name = m.group("input")
            inp = self.wf.inputs.get(name)
            if inp is None:
                self.err("E7013", where, f"bilinmeyen girdi: {name}")
            elif target_of is not None and not (
                INPUT_FEEDS.get(inp.type, frozenset()) & set(target_of.consumes)
            ):
                self.err(
                    "E7012",
                    where,
                    f"{name} ({inp.type}) {s.uses} girdisine "
                    f"({', '.join(target_of.consumes)}) uymuyor",
                )
            elif target_of is None and where.endswith(".profile") and inp.type != "profile":
                self.err("E7012", where, f"{name} ({inp.type}) bir profil değil")
        elif m.group("item"):
            if s.for_each is None:
                self.err("E7013", where, "${item.…} yalnızca for_each adımlarında kullanılabilir")
                return
            ent = self.item_entity.get(s.for_each)
            if ent and m.group("item") not in SELECTABLE_FIELDS.get(ent, frozenset()):
                self.err("E7013", where, f"{ent} öğesinde '{m.group('item')}' alanı yok")
        elif m.group("step") not in anc:
            self.err("E7013", where, f"{m.group('step')} bu adımın bağımlılıklarında değil")

    def _risk(self, s: Step, info: AdapterInfo) -> Risk:
        """Adımın risk düzeyi: profilin riski. Profil bir girdiden geliyorsa girdinin
        varsayılanı kullanılır (uyarıyla); bilinemiyorsa adaptörün en yüksek profil riski."""
        prof = s.with_.get("profile", "standard")
        if not isinstance(prof, str):
            return Risk.max(*info.profiles.values())
        ref = REF.fullmatch(prof.strip())
        if ref is None:
            # Bilinmeyen profil zaten E7016; onay kontrolü için standart profilin riski
            return info.profiles.get(prof) or info.profiles["standard"]
        m = REF_PATH.match(ref.group(1).strip())
        inp = self.wf.inputs.get(m.group("input")) if m and m.group("input") else None
        if inp is not None and inp.default in info.profiles:
            self.warn(
                "E7016",
                f"steps.{s.id}.with.profile",
                f"risk varsayılan profil '{inp.default}' ile hesaplandı; "
                "başka profil verilirse değişebilir",
            )
            return info.profiles[str(inp.default)]
        return Risk.max(*info.profiles.values())

    def _approval(self, s: Step, where: str, risk: Risk) -> None:
        if risk is Risk.INTRUSIVE:
            label = "her zaman (MÜDAHALECİ)"
        elif s.approval == "required" or (
            s.approval == "by_risk" and risk.rank >= Risk.ACTIVE.rank
        ):
            label = "her çalıştırmada"
        else:
            label = "onaysız"
        if s.approval == "auto" and risk.rank >= Risk.ACTIVE.rank:
            self.err(
                "E7016",
                f"{where}.approval",
                f"auto yalnızca PASİF ve AKTİF-HAFİF adımlarda geçerli; bu adım {risk.label_tr}",
            )
        self.v.steps.append(StepSummary(s.id, s.uses, risk, label, s.for_each))

    def _timeout_retry(self, s: Step, where: str, info: AdapterInfo) -> None:
        if s.timeout and info.max_timeout and s.timeout > info.max_timeout:
            self.err("E7016", f"{where}.timeout", f"{s.uses} için üst sınır {info.max_timeout} sn")
        if s.retry and "TRANSIENT_EXIT" in s.retry.on and not info.transient_exit_codes:
            self.warn(
                "E7016",
                f"{where}.retry.on",
                f"{s.uses} geçici çıkış kodu tanımlamıyor; TRANSIENT_EXIT hiç tetiklenmez",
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
