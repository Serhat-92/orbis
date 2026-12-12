"""Workflow değişken yerleştirme ve koşullar (spec 11.4; T7).

Workflow dosyaları güvenilmeyen girdidir. Bu modülde genel amaçlı bir ifade değerlendiricisi
**yoktur**: ``eval``/``exec`` yok, Jinja yok, aritmetik/indeks/çağrı/filtre yok.

Dilbilgisi (elle yazılmış, tek geçiş)::

    şablon   := ( metin | başvuru )*
    başvuru  := "${" yol "}"
    yol      := "inputs." ad | "item." ad | "steps." ad "." ad
    ad       := [a-z_][a-z0-9_]*   (en çok 64 karakter)

Reddedilenler: kapanmamış veya iç içe ``${``, boşluk dahil yol dışı her karakter, Jinja
sınırlayıcıları (``{{``, ``{%``, ``{#``), kabuk ikamesi (``$(``, ters tırnak).

Yerleştirme tek geçiştir: yerleştirilen değer ``${…}`` içerse bile **yeniden yorumlanmaz**.
Değer yalnızca metin veya tam sayı olabilir; ``None`` ya da yapı (liste, sözlük) hatadır,
sessizce boş metin olmaz. Yerleştirilen değer daha sonra adaptörün normal girdi doğrulamasından
ve kapsam kontrolünden geçer (``workflow/requests.py`` → ``ScanService.prepare``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from orbis.core.exceptions import OrbisError
from orbis.i18n import _
from orbis.workflow.schema import When

MAX_NAME = 64
MAX_TEMPLATE = 4096
_FORBIDDEN = (
    ("{{", "Jinja sınırlayıcısı"),
    ("{%", "Jinja sınırlayıcısı"),
    ("{#", "Jinja sınırlayıcısı"),
    ("$(", "kabuk ikamesi"),
    ("`", "kabuk ikamesi"),
)


class ExpressionError(OrbisError):
    """Geçersiz şablon (E7013) veya çözümlenemeyen değer (E7017)."""

    code = "E7013"


@dataclass(frozen=True)
class Ref:
    kind: Literal["inputs", "item", "steps"]
    name: str  # inputs.<name> | item.<name> | steps.<name>.<field>
    field: str | None = None

    def __str__(self) -> str:
        return f"{self.kind}.{self.name}" + (f".{self.field}" if self.field else "")


Part = str | Ref


def _is_name(s: str) -> bool:
    if not s or len(s) > MAX_NAME or not ("a" <= s[0] <= "z" or s[0] == "_"):
        return False
    return all("a" <= c <= "z" or "0" <= c <= "9" or c == "_" for c in s)


def parse_ref(path: str) -> Ref:
    parts = path.split(".")
    if len(parts) == 2 and parts[0] in ("inputs", "item") and _is_name(parts[1]):
        return Ref(parts[0], parts[1])  # type: ignore[arg-type]
    if len(parts) == 3 and parts[0] == "steps" and _is_name(parts[1]) and _is_name(parts[2]):
        return Ref("steps", parts[1], parts[2])
    raise ExpressionError(
        _("geçersiz başvuru ${{{path}}}").format(path=path),
        why=_(
            "Yalnızca inputs.x, item.x ve steps.id.x biçimindeki yollar desteklenir (spec 11.4)."
        ),
    )


def parse_template(text: str) -> list[Part]:
    """Metni düz metin ve başvuru parçalarına ayırır; geçersizse ExpressionError."""
    if len(text) > MAX_TEMPLATE:
        raise ExpressionError(
            _("değer {MAX_TEMPLATE} karakteri aşıyor").format(MAX_TEMPLATE=MAX_TEMPLATE)
        )
    for token, what in _FORBIDDEN:
        if token in text:
            raise ExpressionError(f"{what} desteklenmez: {token!r}")
    parts: list[Part] = []
    buf: list[str] = []
    i = 0
    while i < len(text):
        if text.startswith("${", i):
            end = text.find("}", i + 2)
            if end == -1:
                raise ExpressionError(_("kapanmamış ${"))
            inner = text[i + 2 : end]
            if "${" in inner or "{" in inner:
                raise ExpressionError(_("iç içe başvuru desteklenmez"))
            if buf:
                parts.append("".join(buf))
                buf = []
            parts.append(parse_ref(inner))
            i = end + 1
        else:
            buf.append(text[i])
            i += 1
    if buf:
        parts.append("".join(buf))
    return parts


def references(value: Any) -> list[Ref]:
    """Bir ``with`` değerindeki (metin, liste, sözlük) tüm başvurular."""
    if isinstance(value, str):
        return [p for p in parse_template(value) if isinstance(p, Ref)]
    if isinstance(value, list):
        return [r for v in value for r in references(v)]
    if isinstance(value, dict):
        return [r for v in value.values() for r in references(v)]
    return []


@dataclass(frozen=True)
class Context:
    """Bir görevin yerleştirme bağlamı."""

    inputs: Mapping[str, Any] = field(default_factory=dict)
    item: Mapping[str, Any] | None = None
    steps: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def _source(self, ref: Ref) -> Mapping[str, Any]:
        if ref.kind == "inputs":
            return self.inputs
        if ref.kind == "item":
            if self.item is None:
                raise ExpressionError(
                    _("${{{ref}}}: bu görevde öğe yok").format(ref=ref), code="E7017"
                )
            return self.item
        step = self.steps.get(ref.name)
        if step is None:
            raise ExpressionError(
                _("${{{ref}}}: {name} adımının sonucu yok").format(ref=ref, name=ref.name),
                code="E7017",
            )
        return step

    def lookup(self, ref: Ref) -> str:
        source = self._source(ref)
        key = ref.field if ref.kind == "steps" and ref.field else ref.name
        value = source.get(key)
        if value is None:
            raise ExpressionError(_("${{{ref}}}: değer yok").format(ref=ref), code="E7017")
        # bool, int'in alt sınıfıdır; "True" metni hedefe girmesin
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            raise ExpressionError(
                _("${{{ref}}}: {v1} yerleştirilemez (yalnızca metin veya sayı)").format(
                    ref=ref, v1=type(value).__name__
                ),
                code="E7017",
            )
        return str(value)


def render(text: str, ctx: Context) -> str:
    """Tek geçiş: yerleştirilen değer yeniden yorumlanmaz."""
    return "".join(p if isinstance(p, str) else ctx.lookup(p) for p in parse_template(text))


def render_value(value: Any, ctx: Context) -> Any:
    if isinstance(value, str):
        return render(value, ctx)
    if isinstance(value, list):
        return [render_value(v, ctx) for v in value]
    if isinstance(value, dict):
        return {k: render_value(v, ctx) for k, v in value.items()}
    return value


# ------------------------------------------------------------------ koşullar


@dataclass(frozen=True)
class StepOutcome:
    """``when`` için bir adımın görünen sonucu."""

    status: Literal["completed", "failed", "skipped"]
    results: int = 0  # select: seçilen öğe sayısı; adaptör: üretilen gözlem sayısı


def evaluate_when(when: When | None, outcomes: Mapping[str, StepOutcome]) -> bool:
    """Bildirimsel koşul: verilen her alan sağlanmalı (VE). Koşul yoksa True."""
    if when is None:
        return True
    outcome = outcomes.get(when.step)
    if outcome is None:
        raise ExpressionError(
            _("when.step {step}: sonuç yok (bağımlılık henüz çalışmadı)").format(step=when.step),
            code="E7017",
        )
    if when.status is not None and outcome.status != when.status:
        return False
    return when.has_results is None or (outcome.results > 0) == when.has_results
