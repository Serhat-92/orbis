"""Hedef sınıflandırma ve katı gramer (T1 savunmasının temeli)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from orbis.core.exceptions import InvalidTargetError
from orbis.i18n import _
from orbis.normalize.hostname import normalize_hostname
from orbis.normalize.ip import normalize_cidr, normalize_ip
from orbis.normalize.url import normalize_url


class TargetKind(StrEnum):
    IP = "ip"
    CIDR = "cidr"
    HOSTNAME = "hostname"
    URL = "url"


@dataclass(frozen=True)
class Target:
    kind: TargetKind
    value: str  # kanonik biçim

    @property
    def host(self) -> str | None:
        """IP/hostname/URL için ağ düzeyindeki host; CIDR için None."""
        if self.kind in (TargetKind.IP, TargetKind.HOSTNAME):
            return self.value
        if self.kind is TargetKind.URL:
            return normalize_url(self.value).host
        return None


def classify_target(value: str) -> Target:
    """Bir kullanıcı girdisini IP, CIDR, hostname veya URL olarak sınıflandırır.

    ``-`` ile başlayan hiçbir değer hedef değildir (T1: argüman enjeksiyonu).
    """
    if not isinstance(value, str) or not value:
        raise InvalidTargetError(_("Boş hedef."))
    if value.startswith("-"):
        raise InvalidTargetError(
            _("Hedef '-' ile başlayamaz: {value!r}").format(value=value),
            why=_("Araç bu değeri bir seçenek olarak yorumlayabilir (argüman enjeksiyonu, T1)."),
            fix=_("Ek parametreler için --raw-args (Advanced Mode) kullanın."),
        )
    if "://" in value:
        return Target(TargetKind.URL, normalize_url(value).key)
    if "/" in value:
        return Target(TargetKind.CIDR, normalize_cidr(value))
    try:
        return Target(TargetKind.IP, normalize_ip(value))
    except InvalidTargetError:
        pass
    # Yalnızca rakam ve noktadan oluşan, IP olarak geçersiz değerler (ör. 010.0.0.1)
    if all(c.isdigit() or c == "." for c in value):
        raise InvalidTargetError(_("Geçersiz IP adresi: {value!r}").format(value=value))
    return Target(TargetKind.HOSTNAME, normalize_hostname(value))
