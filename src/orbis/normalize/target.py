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


def split_host_port(value: str) -> tuple[str, int] | None:
    """``192.0.2.10:80``, ``ad.example:80``, ``[2001:db8::1]:80`` → (kanonik host, port).

    Host ya da port geçerli değilse, ya da değer başka bir şeyse (köşeli ayraçsız IPv6, URL)
    ``None``: "port ayrı verilir" ipucu yalnızca kesin durumda gösterilir."""
    host, sep, port = value.rpartition(":")
    if not sep or not (port.isascii() and port.isdigit()) or not 1 <= int(port) <= 65535:
        return None
    bracketed = host.startswith("[") and host.endswith("]")
    if bracketed:
        host = host[1:-1]
    if (":" in host) != bracketed:
        return None
    try:
        return normalize_ip(host), int(port)
    except InvalidTargetError:
        pass
    try:
        return normalize_hostname(host), int(port)
    except InvalidTargetError:
        return None


def url_for(host: str, port: int) -> str:
    """İpuçlarında gösterilen örnek URL (443 dışında http varsayılır)."""
    scheme = "https" if port == 443 else "http"
    return f"{scheme}://[{host}]:{port}/" if ":" in host else f"{scheme}://{host}:{port}/"


def port_in_target_message(value: str) -> str:
    return _("Hedef port içeremez, port ayrı verilir: {value!r}").format(value=value)


def reject_port_in_target(value: str) -> None:
    """``host:port`` yazımını, doğru komutları gösteren bir iletiyle reddeder (B-13)."""
    found = split_host_port(value)
    if found is None:
        return
    host, port = found
    raise InvalidTargetError(
        port_in_target_message(value),
        fix=_(
            "Port taraması: orbis scan services {host} --ports {port}  ·  "
            "web taraması: orbis scan web {url}"
        ).format(host=host, port=port, url=url_for(host, port)),
    )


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
    reject_port_in_target(value)
    # Yalnızca rakam ve noktadan oluşan, IP olarak geçersiz değerler (ör. 010.0.0.1)
    if all(c.isdigit() or c == "." for c in value):
        raise InvalidTargetError(_("Geçersiz IP adresi: {value!r}").format(value=value))
    return Target(TargetKind.HOSTNAME, normalize_hostname(value))
