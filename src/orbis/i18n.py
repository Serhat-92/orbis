"""Arayüz metinlerinin yerelleştirilmesi (spec 12.7): ``gettext``, Türkçe ve İngilizce.

Kaynak dil Türkçedir: ``_("…")`` içindeki Türkçe metin aynı zamanda gettext ``msgid``'idir;
İngilizce çeviriler ``orbis/locale/en/LC_MESSAGES/orbis.po`` dosyasındadır (derlenmiş
``orbis.mo`` paketle gelir; ``scripts/i18n.py`` çıkarır, derler ve denetler).

Kod, log, audit olay adları ve hata kodları çevrilmez; yalnızca kullanıcıya gösterilen
açıklamalar çevrilir.

Dil seçimi (ilk tanımlı olan kazanır):
    ``ORBIS_LANG`` > ``ui.language`` (config.toml veya ``ORBIS_UI_LANGUAGE``)
    > sistem dili (``LANGUAGE``, ``LC_ALL``, ``LC_MESSAGES``, ``LANG``) > ``tr``

Biçimlendirme: f-string çevrilemez (msgid çalışma anında değişir); değişkenli metinler
``_("{n} tarama").format(n=…)`` biçiminde yazılır. ``tests/unit/test_i18n.py`` bunu denetler.
"""

from __future__ import annotations

import gettext
import os
from importlib import resources
from pathlib import Path

DOMAIN = "orbis"
SUPPORTED = ("tr", "en")
SOURCE_LANGUAGE = "tr"
LOCALE_DIR = Path(str(resources.files("orbis") / "locale"))

_current: gettext.NullTranslations | None = None
_language: str | None = None


def normalize(value: str | None) -> str | None:
    """``en_US.UTF-8`` → ``en``; desteklenmeyen veya ``C``/``POSIX`` → None."""
    if not value:
        return None
    for part in value.split(":"):  # LANGUAGE birden çok dil içerebilir
        code = part.split(".")[0].split("@")[0].split("_")[0].split("-")[0].strip().lower()
        if code in SUPPORTED:
            return code
    return None


def resolve_language() -> str:
    explicit = os.environ.get("ORBIS_LANG")
    if explicit:
        lang = normalize(explicit)
        if lang:
            return lang
    try:
        from orbis.core.config import Config  # noqa: PLC0415 — config → exceptions; döngü yok

        configured = Config().get("ui.language")
    except Exception:  # bozuk config.toml dil seçimini engellememeli; hata asıl komutta görünür
        configured = None
    lang = normalize(configured)
    if lang:
        return lang
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        lang = normalize(os.environ.get(var))
        if lang:
            return lang
    return SOURCE_LANGUAGE


def set_language(lang: str | None = None) -> str:
    """Etkin dili belirler (None: yeniden çöz). TUI ve testler de bunu kullanır."""
    global _current, _language  # noqa: PLW0603 — süreç genelinde tek etkin katalog
    chosen = normalize(lang) if lang else resolve_language()
    chosen = chosen or SOURCE_LANGUAGE
    if chosen == SOURCE_LANGUAGE:
        _current = gettext.NullTranslations()
    else:
        _current = gettext.translation(DOMAIN, LOCALE_DIR, languages=[chosen])
    _language = chosen
    return chosen


def language() -> str:
    return _language if _language is not None else set_language()


def _translations() -> gettext.NullTranslations:
    if _current is None:
        set_language()
    return _current or gettext.NullTranslations()


def _(message: str) -> str:
    return _translations().gettext(message)


def translate(message: str) -> str:
    """Çalışma anında belirlenen metin için çeviri (ör. komut docstring'leri, kural dosyalarındaki
    öneri gerekçeleri ve bulgu başlıkları). Çıkarıcı bunu görmez: msgid kataloğa başka yoldan
    girmelidir (bkz. scripts/i18n.py). Katalogda olmayan metin (ör. bir aracın kendi bulgu
    başlığı) olduğu gibi döner."""
    return _translations().gettext(message)


def pgettext(context: str, message: str) -> str:
    """Aynı Türkçe metnin bağlama göre farklı çevirisi, ör. ``pgettext("sayı", "Tarama")``:
    tekil etiket "Scan", sayı satırı "Scans". Türkçede metnin kendisi döner."""
    return _translations().pgettext(context, message)


def ngettext(singular: str, plural: str, n: int) -> str:
    return _translations().ngettext(singular, plural, n)


def N_(message: str) -> str:
    """Yalnızca işaretler (çıkarıcı görür); çeviri kullanıldığı yerde ``_()`` ile yapılır."""
    return message
