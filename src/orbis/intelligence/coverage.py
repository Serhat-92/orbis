"""Coverage (kapsama) kayıtları: bir taramanın neyi kontrol ettiği (spec 9.2).

Diff motoru (``intelligence/diff.py``) bir varlığın "kaldırıldı" sayılabilmesi için yeni
çalışmanın o varlığı ``complete`` olarak kapsamasını şart koşar. Bu yüzden kayıtlar
olabildiğince kesin olmalıdır: Nmap için taranan port listesi adaptörün tahmininden değil,
XML'deki ``scaninfo`` öğesinden alınır.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from orbis.adapters.base import CoverageClaim
from orbis.core.exceptions import InvalidTargetError
from orbis.core.models.enums import ParseStatus, ScanState
from orbis.core.models.observation import OBS_DNS, OBS_HOST, OBS_SCANINFO, Observation
from orbis.normalize import TargetKind, classify_target

COMPLETE = "complete"
PARTIAL = "partial"
FAILED = "failed"

_SEVERITY = {COMPLETE: 0, PARTIAL: 1, FAILED: 2}


def worst(*results: str | None) -> str:
    """Birden çok kaynağın coverage sonucundan en kötüsü (``None`` yok sayılır)."""
    present = [r for r in results if r is not None]
    return max(present, key=lambda r: _SEVERITY[r]) if present else COMPLETE


# Bu check'lerde coverage alanı bir port listesidir: "ports:22,80,8000-8100".
PORT_CHECKS = frozenset({"tcp_ports", "udp_ports", "sctp_ports", "service_version"})
# Bu check'lerde iki çalışma ancak alan (domain) birebir aynıysa karşılaştırılabilir.
DOMAIN_EXACT_CHECKS = frozenset({"web_paths"})


def coverage_result(state: ScanState, parse: ParseStatus) -> str:
    """Taramanın yürütme ve ayrıştırma durumundan coverage sonucu.

    Yalnızca tamamlanmış ve eksiksiz ayrıştırılmış bir tarama ``complete`` sayılır;
    zaman aşımı, iptal veya kısmi ayrıştırma ``partial``'dır ve diff'te yargı üretmez.
    """
    if state is ScanState.COMPLETED and parse is ParseStatus.OK:
        return COMPLETE
    if state in (ScanState.COMPLETED, ScanState.TIMEOUT, ScanState.CANCELLED) and parse in (
        ParseStatus.OK,
        ParseStatus.PARTIAL,
    ):
        return PARTIAL
    return FAILED


def nmap_claims(
    targets: Sequence[str],
    argv: Sequence[str],
    observations: Iterable[Observation],
) -> list[CoverageClaim]:
    """Nmap coverage'ı: taranan portlar ``scaninfo``'dan, host bazında.

    - Yanıt veren her host için ``<protokol>_ports`` (ve ``-sV`` varsa ``service_version``).
    - Hedef olarak verilmiş ama yanıt vermeyen IP'ler için aynı kayıtlar ``failed``:
      host erişilemiyorsa altındaki hiçbir servis hakkında yargı verilemez.
    - Her hedef için ``host_discovery`` (``-Pn`` ile keşif yapılmadığı belirtilir).
    """
    obs = list(observations)
    scaninfo: dict[str, str] = {}
    for o in obs:
        if o.type == OBS_SCANINFO and o.attributes.get("services"):
            proto = str(o.attributes.get("protocol") or "tcp")
            scaninfo[proto] = str(o.attributes["services"])
    up_hosts = [
        o.subject_key
        for o in obs
        if o.type == OBS_HOST and o.attributes.get("state") in (None, "up")
    ]
    version = "-sV" in argv or "-A" in argv

    claims: list[CoverageClaim] = []
    for proto, services in sorted(scaninfo.items()):
        domain = f"ports:{services}"
        for ip in up_hosts:
            claims.append(CoverageClaim(ip, f"{proto}_ports", domain))
            if version and proto == "tcp":
                claims.append(CoverageClaim(ip, "service_version", domain))

    for target in targets:
        claims.append(
            CoverageClaim(target, "host_discovery", "skipped:-Pn" if "-Pn" in argv else "default")
        )
        try:
            kind: TargetKind | None = classify_target(target).kind
        except InvalidTargetError:  # hedefler zaten doğrulanmıştır; savunma amaçlı
            kind = None
        if kind is TargetKind.IP and target not in up_hosts:
            for proto, services in sorted(scaninfo.items()):
                claims.append(
                    CoverageClaim(target, f"{proto}_ports", f"ports:{services}", result=FAILED)
                )
    return claims


def dns_claims(
    claims: Sequence[CoverageClaim], observations: Iterable[Observation]
) -> list[CoverageClaim]:
    """``dns_resolve``: çözücüden yanıt alınan (NOERROR veya NXDOMAIN) ad kapsanmıştır;
    hiç yanıt alınamayan ad için kayıt ``failed`` olur (zaman aşımı, SERVFAIL, REFUSED)."""
    answered = {
        o.subject_key
        for o in observations
        if o.type == OBS_DNS and o.attributes.get("rcode") in ("NOERROR", "NXDOMAIN")
    }
    return [
        c if c.target in answered else CoverageClaim(c.target, c.check, c.domain, result=FAILED)
        for c in claims
    ]
