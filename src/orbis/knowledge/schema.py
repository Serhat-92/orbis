"""Bilgi tabanı dosya şeması (spec 5.7; Faz 7 dal 4).

Parametre (``tools/<araç>/params/*.yaml``) ve araç (``tools/<araç>/tool.yaml``) dosyaları.
Türkçe metin üst düzeydedir; İngilizcesi ``en:`` altında aynı adlı alanlardadır (hata kodları
``errors.yaml`` ile aynı düzen). İngilizce bir alan yoksa Türkçesi gösterilir.

Tüm alanlar ``token``/``summary`` dışında isteğe bağlıdır: eski ya da plugin KB dosyaları geçerli
kalır (yalnızca ekleme). Çalışma anında bilinmeyen anahtarlar yok sayılır; çekirdek KB'yi
``tests/unit/test_kb_lint.py`` sıkı (bilinmeyen anahtar yasak) denetler.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

RiskName = Literal["passive", "active-light", "active", "intrusive"]
TEXT_FIELDS = ("summary", "details", "when_to_use", "performance", "forbidden_reason")


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class LocalText(_Lenient):
    """Bir dildeki metin alanları (``en:`` altı)."""

    summary: str = ""
    details: str = ""
    when_to_use: str = ""
    performance: str = ""
    forbidden_reason: str = ""


class Verified(_Lenient):
    """Bilginin neye karşı doğrulandığı: aracın kendi yardımı, kılavuz sayfası ya da resmi
    belgesi ve aracın sürümü. Doğrulanamayan girdi ``verified: false`` taşır."""

    source: Literal["help", "man", "docs"]
    version: str
    note: str = ""


class ParamDoc(_Lenient):
    token: str
    summary: str
    details: str = ""
    takes_value: bool = False
    risk: RiskName | None = None
    requires_root: bool = False
    # spec 5.7
    when_to_use: str = ""
    performance: str = ""
    see_also: list[str] = []
    docs: str = ""
    # Faz 7 dal 4
    aliases: list[str] = []  # aynı bayrağın diğer yazımları (ör. httpx -sc / -status-code)
    forbidden_reason: str = ""  # ham argümanda neden yasak (yalnızca yasak bayraklarda)
    since: str | None = None  # bu sürümden itibaren (dahil)
    until: str | None = None  # bu sürümden önce (hariç)
    verified: Verified | Literal[False] | None = None  # None: henüz işaretlenmemiş (eski)
    en: LocalText | None = None

    @field_validator("docs")
    @classmethod
    def _https(cls, v: str) -> str:
        if v and not v.startswith("https://"):
            raise ValueError("docs yalnızca https:// bağlantısı olabilir")
        return v


class ToolDoc(_Lenient):
    name: str
    summary: str
    details: str = ""
    docs: str = ""
    en: LocalText | None = None


# Lint için sıkı sürümler (çekirdek KB; bilinmeyen anahtar hatadır)
_STRICT = ConfigDict(extra="forbid", frozen=True)


class StrictLocalText(LocalText):
    model_config = _STRICT


class StrictVerified(Verified):
    model_config = _STRICT


class StrictParamDoc(ParamDoc):
    model_config = _STRICT
    verified: StrictVerified | Literal[False] | None = None
    en: StrictLocalText | None = None


class StrictToolDoc(ToolDoc):
    model_config = _STRICT
    en: StrictLocalText | None = None
