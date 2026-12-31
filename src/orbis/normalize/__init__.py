"""Normalizasyon: her değer için tek kanonik biçim (spec 7.5).

Tüm fonksiyonlar saftır ve idempotenttir: ``f(f(x)) == f(x)``.
Geçersiz girdi ``InvalidTargetError`` fırlatır; hiçbir zaman "tahmin" yapılmaz.
"""

from orbis.normalize.hostname import normalize_hostname
from orbis.normalize.ip import normalize_cidr, normalize_ip
from orbis.normalize.port import normalize_port, parse_port_spec
from orbis.normalize.target import (
    Target,
    TargetKind,
    classify_target,
    port_in_target_message,
    reject_port_in_target,
    split_host_port,
    url_for,
)
from orbis.normalize.url import NormalizedUrl, normalize_url

__all__ = [
    "NormalizedUrl",
    "Target",
    "TargetKind",
    "classify_target",
    "normalize_cidr",
    "normalize_hostname",
    "normalize_ip",
    "normalize_port",
    "normalize_url",
    "parse_port_spec",
    "port_in_target_message",
    "reject_port_in_target",
    "split_host_port",
    "url_for",
]
