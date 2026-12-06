"""DNS çözümleme farkında kapsam kontrolü için çözücüler (spec 10.4).

- ``SystemResolver``: işletim sisteminin çözücüsü (``getaddrinfo``); kanonik adı da verir.
- ``DnsResolver``: açıkça verilen bir DNS sunucusuna sorar (``dns.resolver`` yapılandırması,
  ör. lab CoreDNS ``127.0.0.1:15353``). Sistem çözücüsüne dokunmaz; CNAME zincirini
  adım adım çıkarır.

İki çözücü de ``name -> adresler`` çağrılabilir arayüzünü korur (``ScopeEvaluator`` ile
uyum); ayrıntı gerektiğinde ``resolve(name) -> Resolution`` kullanılır. DNS yanıtları
güvenilmeyen veridir: zincir ve adres sayısı sınırlandırılır, adresler normalize edilir.
"""

from __future__ import annotations

import socket
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import dns.exception
import dns.resolver

from orbis.core.exceptions import InvalidTargetError
from orbis.normalize import normalize_hostname, normalize_ip

MAX_CHAIN = 16
MAX_ADDRESSES = 64

Resolver = Callable[[str], Sequence[str]]


@dataclass(frozen=True)
class Resolution:
    name: str
    addresses: tuple[str, ...]
    cname_chain: tuple[str, ...] = ()  # sorgulanan addan sonraki adlar, sırayla
    rcode: str = "NOERROR"  # NOERROR | NXDOMAIN | NOANSWER | TIMEOUT | ERROR

    @property
    def chain_end(self) -> str | None:
        return self.cname_chain[-1] if self.cname_chain else None


def _clean_addresses(values: Sequence[str]) -> tuple[str, ...]:
    out: list[str] = []
    for v in values:
        try:
            ip = normalize_ip(str(v).split("%", 1)[0])
        except InvalidTargetError:
            continue
        if ip not in out:
            out.append(ip)
        if len(out) >= MAX_ADDRESSES:
            break
    return tuple(out)


def _clean_name(value: str) -> str | None:
    try:
        return normalize_hostname(str(value))
    except InvalidTargetError:
        return None


class SystemResolver:
    """İşletim sistemi çözücüsü. CNAME zincirinin yalnızca sonunu (kanonik ad) bilir."""

    def resolve(self, name: str) -> Resolution:
        try:
            infos = socket.getaddrinfo(
                name, None, proto=socket.IPPROTO_TCP, flags=socket.AI_CANONNAME
            )
        except socket.gaierror:
            return Resolution(name, (), (), "NXDOMAIN")
        canon = next((_clean_name(i[3]) for i in infos if i[3]), None)
        chain = (canon,) if canon and canon != name else ()
        return Resolution(name, _clean_addresses([str(i[4][0]) for i in infos]), chain)

    def __call__(self, name: str) -> Sequence[str]:
        return self.resolve(name).addresses


def system_resolver(name: str) -> Sequence[str]:
    """Geriye dönük uyumlu işlev biçimi (yalnızca adresler)."""
    return SystemResolver()(name)


class DnsResolver:
    """Belirli bir DNS sunucusuna (``ip:port``) sorar; özyineleme o sunucuya bırakılır."""

    def __init__(self, nameserver: str, timeout: float = 3.0) -> None:
        from orbis.execution.validation import validate_resolver  # noqa: PLC0415

        canon = validate_resolver(nameserver)
        host, _, port = canon.rpartition(":")
        self.nameserver = canon
        self._r = dns.resolver.Resolver(configure=False)  # /etc/resolv.conf okunmaz
        self._r.nameservers = [host.strip("[]")]
        self._r.port = int(port)
        self._r.lifetime = timeout
        self._r.timeout = timeout

    def _query(self, name: str, rtype: str) -> tuple[list[str], list[str], str]:
        try:
            answer = self._r.resolve(name, rtype, raise_on_no_answer=False, search=False)
        except dns.resolver.NXDOMAIN:
            return [], [], "NXDOMAIN"
        except (dns.resolver.NoNameservers, dns.exception.Timeout):
            return [], [], "TIMEOUT"
        except dns.exception.DNSException:
            return [], [], "ERROR"
        chain: list[str] = []
        for rrset in answer.chaining_result.cnames[:MAX_CHAIN]:
            for rdata in rrset:
                target = _clean_name(rdata.target.to_text())
                if target and target not in chain:
                    chain.append(target)
        addresses = [r.to_text() for r in (answer.rrset or [])]
        return addresses, chain, "NOERROR" if addresses or chain else "NOANSWER"

    def resolve(self, name: str) -> Resolution:
        a, chain_a, rc_a = self._query(name, "A")
        aaaa, chain_6, rc_6 = self._query(name, "AAAA")
        chain = chain_a or chain_6
        if rc_a == "NXDOMAIN" or rc_6 == "NXDOMAIN":
            rcode = "NXDOMAIN"
        elif "NOERROR" in (rc_a, rc_6):
            rcode = "NOERROR"
        else:
            rcode = rc_a
        return Resolution(name, _clean_addresses([*a, *aaaa]), tuple(chain), rcode)

    def __call__(self, name: str) -> Sequence[str]:
        return self.resolve(name).addresses


def make_resolver(nameserver: str | None) -> Resolver:
    """``dns.resolver`` yapılandırması varsa ona sorar, yoksa sistem çözücüsünü kullanır."""
    return DnsResolver(nameserver) if nameserver else SystemResolver()


__all__ = [
    "DnsResolver",
    "Resolution",
    "Resolver",
    "SystemResolver",
    "make_resolver",
    "system_resolver",
]
