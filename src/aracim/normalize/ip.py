from __future__ import annotations

import ipaddress

from aracim.core.exceptions import InvalidTargetError

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def _reduce(addr: IPAddress) -> IPAddress:
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped
    return addr


def parse_ip(value: str) -> IPAddress:
    """Katı IP ayrıştırma.

    - IPv4'te baştaki sıfırlar reddedilir (``010.1.1.1`` sekizlik mi ondalık mı?).
    - IPv6 bölge kimliği (``%eth0``) reddedilir.
    - IPv4-mapped IPv6 adresleri IPv4'e indirgenir.
    """
    v = value.strip()
    if not v or "%" in v or v != value:
        raise InvalidTargetError(f"Geçersiz IP adresi: {value!r}")
    try:
        addr = ipaddress.ip_address(v)
    except ValueError as exc:
        raise InvalidTargetError(
            f"Geçersiz IP adresi: {value!r}",
            why="IPv4 için baştaki sıfırlar belirsiz olduğundan kabul edilmez.",
        ) from exc
    return _reduce(addr)


def normalize_ip(value: str) -> str:
    return str(parse_ip(value))


def parse_cidr(value: str) -> IPNetwork:
    v = value.strip()
    if v != value or "/" not in v or "%" in v:
        raise InvalidTargetError(f"Geçersiz CIDR: {value!r}")
    addr_part, _, prefix = v.partition("/")
    if not prefix.isdigit() or (len(prefix) > 1 and prefix.startswith("0")):
        raise InvalidTargetError(f"Geçersiz CIDR önek uzunluğu: {value!r}")
    addr = parse_ip(addr_part)
    try:
        net = ipaddress.ip_network(f"{addr}/{prefix}", strict=False)
    except ValueError as exc:
        raise InvalidTargetError(f"Geçersiz CIDR: {value!r}") from exc
    return net


def normalize_cidr(value: str) -> str:
    """Ağ adresine indirger: ``10.0.0.5/24`` → ``10.0.0.0/24``."""
    return str(parse_cidr(value))
