from __future__ import annotations

import re

from orbis.core.exceptions import InvalidTargetError

_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
MAX_HOSTNAME = 253


def normalize_hostname(value: str) -> str:
    """Küçük harf, sondaki nokta yok, IDN → punycode.

    ``WWW.Örnek.com.`` → ``www.xn--rnek-4qa.com``
    """
    v = value.strip()
    if not v or v != value:
        raise InvalidTargetError(f"Geçersiz alan adı: {value!r}")
    if v.endswith("."):
        v = v[:-1]
    if not v or ".." in v:
        raise InvalidTargetError(f"Geçersiz alan adı: {value!r}")

    labels: list[str] = []
    for raw in v.split("."):
        label = raw.lower()
        if not label.isascii():
            try:
                label = label.encode("idna").decode("ascii")
            except UnicodeError as exc:
                raise InvalidTargetError(f"Geçersiz uluslararası alan adı: {value!r}") from exc
            label = label.lower()
        if not _LABEL.match(label):
            raise InvalidTargetError(
                f"Geçersiz alan adı etiketi {raw!r}: {value!r}",
                why="Etiketler yalnızca a-z, 0-9 ve '-' içerebilir; '-' ile başlayamaz/bitemez.",
            )
        labels.append(label)

    if labels[-1].isdigit():
        raise InvalidTargetError(
            f"Geçersiz alan adı (sayısal TLD): {value!r}",
            why="Sayısal üst düzey etiket bir IP adresiyle karıştırılabilir.",
        )
    result = ".".join(labels)
    if len(result) > MAX_HOSTNAME:
        raise InvalidTargetError(f"Alan adı çok uzun: {value!r}")
    return result


def apex_of(name: str) -> str:
    """Kanonik adın üst alanı: son iki etiket (``a.b.lab.example`` → ``lab.example``).

    Public Suffix List kullanılmaz; ``example.co.uk`` gibi çok etiketli soneklerde sonuç
    ``co.uk`` olur. Apex yalnızca gruplama ve wildcard tespiti için kullanılır; kapsam
    kararlarında rol oynamaz.
    """
    canon = normalize_hostname(name)
    labels = canon.split(".")
    return ".".join(labels[-2:]) if len(labels) >= 2 else canon
