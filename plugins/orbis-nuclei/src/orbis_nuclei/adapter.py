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

# Her zaman eklenen, kaldırılamayan bayraklar (ağ dışına çıkışı kapatır):
# -duc: nuclei motoru ve nuclei-templates güncelleme denetimi (3.x'te ikisini birden kapatır)
# -ni: interactsh/OAST dış sunucusu
# -ept dns,whois: dış çözücülere (varsayılan 1.1.1.1, 8.8.8.8) ve whois sunucularına sorgu
#   gönderen şablon türleri
ENFORCED_ARGS = ("-duc", "-ni", "-ept", "dns,whois")
# Bu bayraklar profilde veya ham argümanda görünemez ("-duc=false" gibi geri alma dahil).
PROTECTED_FLAGS = frozenset({"-duc", "-disable-update-check", "-ni", "-no-interactsh"})
EXTERNAL_TYPES = frozenset({"dns", "whois"})
TYPE_FLAGS = ("-pt", "-type")
# Şablon indirme kaynaklarını ortam değişkeniyle de kapatır (nuclei 3.x; -duc'a ek savunma).
ENFORCED_ENV = {
    "DISABLE_NUCLEI_TEMPLATES_PUBLIC_DOWNLOAD": "true",
    "DISABLE_NUCLEI_TEMPLATES_GITHUB_DOWNLOAD": "true",
    "DISABLE_NUCLEI_TEMPLATES_GITLAB_DOWNLOAD": "true",
    "DISABLE_NUCLEI_TEMPLATES_AWS_DOWNLOAD": "true",
    "DISABLE_NUCLEI_TEMPLATES_AZURE_DOWNLOAD": "true",
}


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
    # IP sabitleme (manifest pin_resolved_ips): ad içeren URL kapsamda doğrulanan IP'ye
    # çevrilir; nuclei hedef için DNS sorgusu yapmaz (varsayılan çözücüleri dış sunuculardır).
    host_header_flag = "-H"
    host_header_template = "Host: {}"
    sni_flag = "-sni"

    def tool_args(self, request: ScanRequest, targets: tuple[Target, ...]) -> list[str]:
        # Zorunlu ağ kapatma bayrakları + -or/-ot: ham istek/yanıt ve şablon gövdesi yazılmaz.
        return [*ENFORCED_ARGS, "-nc", "-silent", "-or", "-ot"]

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        profile = self.manifest.profiles.get(request.profile)
        user_args = [*(profile.args if profile else ()), *request.raw_args]
        for tok in user_args:
            if tok.split("=", 1)[0] in PROTECTED_FLAGS:
                raise InputError(
                    f"{tok}: bu bayrak platform tarafından zorunlu eklenir, değiştirilemez"
                )
        if EXTERNAL_TYPES.intersection(_values(user_args, TYPE_FLAGS)):
            raise InputError("dns/whois şablon türleri dış sunuculara sorgu gönderir; kapalı")
        spec = super().build(request, workdir)
        missing = [a for a in ENFORCED_ARGS if a not in spec.argv]
        if missing:  # pragma: no cover - tool_args değiştirilirse savunma
            raise InputError(f"zorunlu bayraklar eksik: {' '.join(missing)}")
        spec = dataclasses.replace(spec, env_overrides={**spec.env_overrides, **ENFORCED_ENV})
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
