"""Nuclei adaptörü (yalnızca ``orbis.sdk``).

Risk şablon etiketlerinden hesaplanır: müdahaleci etiketler (``intrusive``, ``dos``, ``fuzz``,
``bruteforce`` …) dışlanmadıkça ya da açıkça seçildiğinde tarama **MÜDAHALECİ** olur; bu
durumda test türü de ``intrusive`` olur (kapsamda ayrıca izin gerekir) ve platform güçlü
onay ister. Nuclei'nin dış servislere çıkan özellikleri kapatılır: güncelleme denetimi
(``-duc``), interactsh/OAST (``-ni``).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

from orbis.sdk import BaseAdapter, CommandSpec, InputError, Risk, ScanRequest, Target, TestType

from .parser import NucleiJsonlParser

# Bu etiketlerden biri çalışabiliyorsa tarama müdahalecidir.
INTRUSIVE_TAGS = frozenset({"intrusive", "dos", "fuzz", "fuzzing", "bruteforce", "brute-force"})
# Çalışabilmeleri için hepsinin dışlanması gerekir (nuclei'nin varsayılan yok sayma listesine
# güvenilmez: kullanıcı yapılandırması onu değiştirebilir).
MUST_EXCLUDE = frozenset({"intrusive", "dos", "fuzz", "bruteforce", "brute-force"})
INCLUDE_FLAGS = ("-tags", "-itags", "-include-tags")
EXCLUDE_FLAGS = ("-etags", "-exclude-tags")


def _values(args: list[str], flags: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for i, tok in enumerate(args):
        flag, sep, inline = tok.partition("=")
        if flag not in flags:
            continue
        value = inline if sep else (args[i + 1] if i + 1 < len(args) else "")
        out.extend(v.strip().lower() for v in value.split(",") if v.strip())
    return out


def tag_risk(args: list[str]) -> Risk | None:
    """Etiket seçiminden gelen risk: ``INTRUSIVE`` ya da ``None`` (etkisiz).

    Dosyadan okunan etiket listesi (değerde ``/``) bilinemez; temkinli olarak müdahaleci sayılır.
    """
    included = _values(args, INCLUDE_FLAGS)
    excluded = set(_values(args, EXCLUDE_FLAGS))
    if any("/" in v for v in [*included, *excluded]):
        return Risk.INTRUSIVE
    if INTRUSIVE_TAGS.intersection(included) or not excluded.issuperset(MUST_EXCLUDE):
        return Risk.INTRUSIVE
    return None


class NucleiAdapter(BaseAdapter):
    id = "nuclei"
    parsers = (NucleiJsonlParser(),)
    target_flag = "-u"  # nuclei "--" ayracını desteklemez; her hedef -u ile

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        # -duc: güncelleme denetimi yok; -ni: interactsh (dış OAST sunucusu) yok;
        # -or/-ot: ham istek/yanıt ve şablon gövdesi çıktıya yazılmaz.
        return ["-duc", "-ni", "-nc", "-silent", "-or", "-ot"]

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        spec = super().build(request, workdir)
        if any(t.startswith("-") for t in _values(list(spec.argv), ("-t", "-templates"))):
            raise InputError("şablon yolu '-' ile başlayamaz")
        args = list(spec.argv[1:])
        risk = Risk.max(spec.risk, tag_risk(args) or spec.risk)
        if risk is Risk.INTRUSIVE:
            return dataclasses.replace(spec, risk=risk, test_type=TestType.INTRUSIVE)
        return spec

    def coverage_domain(self, spec: CommandSpec) -> str:
        args = list(spec.argv[1:])
        severity = ",".join(_values(args, ("-s", "-severity"))) or "all"
        excluded = ",".join(sorted(set(_values(args, EXCLUDE_FLAGS)))) or "-"
        tags = ",".join(_values(args, INCLUDE_FLAGS)) or "all"
        return f"severity:{severity};tags:{tags};exclude:{excluded}"
