"""Kullanıcı düzeltmeleri: çelişki çözümü (spec 8.4) ve birleştir/ayır (spec 8.3).

İkisi de geri alınabilir ve gözlemlere dokunmaz:

- **Çözüm** yalnızca gösterimde hangi *gözlenmiş* değerin öncelikli olduğunu kaydeder;
  çelişki işareti görünür kalır. Gözlenmemiş bir değer yazılamaz.
- **Birleştirme** bir takma ad satırıdır. Kayıtlar ve kapsam durumları ayrı kalır: kapsam
  dışı/aday bir kayıt, kapsamdaki bir kayda birleştirilerek kapsama **girmez**; öneri
  motoru ve taramalar her kaydın kendi ``scope_status`` değerine bakar.

Her işlem denetim günlüğüne yazılır.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from orbis.core.exceptions import InputError
from orbis.intelligence.correlation import value_key
from orbis.normalize import TargetKind, classify_target
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.repositories.correlation import CorrelationRepository
from orbis.storage.tables import AttributeResolution, EntityAlias, Host, Hostname, Service

RESOLVABLE = ("state", "product", "version")
_SERVICE_RE = re.compile(
    r"^(?:\[(?P<v6>[^\]]+)\]|(?P<host>[^\[\]/\s]+?)):(?:(?P<transport>tcp|udp)/)?(?P<port>\d{1,5})$"
)


@dataclass(frozen=True)
class Resolution:
    service: str
    attribute: str
    value: str | None  # None: çözüm kaldırıldı


@dataclass(frozen=True)
class Merge:
    entity_type: str
    canonical: str
    alias: str


def _service_ref(text: str) -> tuple[str, str, int]:
    """``192.0.2.10:tcp/80``, ``192.0.2.10:80`` veya ``[2001:db8::1]:tcp/443``."""
    m = _SERVICE_RE.match(text.strip())
    if m is None:
        raise InputError(
            f"Servis biçimi tanınmadı: {text}",
            fix="Örnek: 192.0.2.10:tcp/80 veya 192.0.2.10:80",
            code="E1012",
        )
    host = m.group("v6") or m.group("host")
    target = classify_target(host)
    if target.kind is not TargetKind.IP:
        raise InputError(f"Servis bir IP adresiyle belirtilmeli: {text}", code="E1012")
    port = int(m.group("port"))
    if not 0 < port < 65536:
        raise InputError(f"Geçersiz port: {port}", code="E1012")
    return target.value, m.group("transport") or "tcp", port


class CurationService:
    def __init__(
        self,
        db: Database,
        audit: AuditLog,
        refresh: Callable[[], dict[str, int]],
    ) -> None:
        self.db = db
        self.audit = audit
        self.refresh = refresh

    # ------------------------------------------------------------------ çözüm
    def _service(self, s: Session, ref: str) -> Service:
        ip, transport, port = _service_ref(ref)
        svc = s.scalar(
            select(Service)
            .join(Host, Host.id == Service.host_id)
            .where(Host.ip == ip, Service.transport == transport, Service.port == port)
        )
        if svc is None:
            raise InputError(f"Servis bulunamadı: {ip}:{transport}/{port}", code="E1010")
        return svc

    def resolve(self, service: str, attribute: str, value: str, note: str = "") -> Resolution:
        if attribute not in RESOLVABLE:
            raise InputError(f"Çözülebilir nitelikler: {', '.join(RESOLVABLE)}", code="E1012")
        attr = f"service.{attribute}"

        def fn(s: Session) -> Resolution:
            svc = self._service(s, service)
            claims, _ = CorrelationRepository(s).service_claims(svc)
            wanted = value_key(attr, value)
            match = next((c for c in claims.get(attr, []) if c.key == wanted), None)
            if match is None:
                seen = sorted({c.value for c in claims.get(attr, [])})
                raise InputError(
                    f"'{value}' bu servis için gözlenmiş bir {attribute} değeri değil.",
                    why="Çözüm yalnızca kaynakların raporladığı değerler arasından seçilir.",
                    fix=f"Gözlenen değerler: {', '.join(seen) or '(yok)'}",
                    code="E1013",
                )
            row = s.scalar(
                select(AttributeResolution).where(
                    AttributeResolution.entity_type == "service",
                    AttributeResolution.entity_id == svc.id,
                    AttributeResolution.attribute == attr,
                )
            )
            if row is None:
                row = AttributeResolution(entity_type="service", entity_id=svc.id, attribute=attr)
                s.add(row)
            row.value = match.value
            row.note = note
            return Resolution(f"{svc.host.ip}:{svc.transport}/{svc.port}", attribute, match.value)

        out = self.db.write(fn)
        self.audit.write(
            "conflict.resolved",
            service=out.service,
            attribute=attribute,
            value=out.value,
            note=note,
        )
        self.refresh()
        return out

    def clear_resolution(self, service: str, attribute: str) -> Resolution:
        attr = f"service.{attribute}"

        def fn(s: Session) -> Resolution:
            svc = self._service(s, service)
            result = s.execute(
                delete(AttributeResolution).where(
                    AttributeResolution.entity_type == "service",
                    AttributeResolution.entity_id == svc.id,
                    AttributeResolution.attribute == attr,
                )
            )
            if not getattr(result, "rowcount", 0):
                raise InputError(f"Bu servis için {attribute} çözümü yok.", code="E1010")
            return Resolution(f"{svc.host.ip}:{svc.transport}/{svc.port}", attribute, None)

        out = self.db.write(fn)
        self.audit.write("conflict.resolution_cleared", service=out.service, attribute=attribute)
        self.refresh()
        return out

    # ------------------------------------------------------------------ birleştir/ayır
    def _entity(self, s: Session, value: str) -> tuple[str, str, str]:
        """(tür, kimlik, kanonik gösterim)"""
        target = classify_target(value)
        if target.kind is TargetKind.IP:
            host = s.scalar(select(Host).where(Host.ip == target.value))
            if host is not None:
                return "host", host.id, host.ip
        elif target.kind is TargetKind.HOSTNAME:
            hn = s.scalar(select(Hostname).where(Hostname.name == target.value))
            if hn is not None:
                return "hostname", hn.id, hn.name
        raise InputError(f"Varlık bulunamadı: {value}", code="E1010")

    def merge(self, canonical: str, alias: str, note: str = "") -> Merge:
        def fn(s: Session) -> Merge:
            ctype, cid, cname = self._entity(s, canonical)
            atype, aid, aname = self._entity(s, alias)
            if ctype != atype:
                raise InputError(
                    "Yalnızca aynı türden kayıtlar birleştirilebilir (IP↔IP, ad↔ad).",
                    code="E1014",
                )
            if cid == aid:
                raise InputError("Bir kayıt kendisiyle birleştirilemez.", code="E1014")
            aliases = s.scalars(select(EntityAlias).where(EntityAlias.entity_type == ctype)).all()
            if any(a.alias_id == aid for a in aliases):
                raise InputError(
                    f"{aname} zaten bir kayda birleştirilmiş.",
                    fix=f"Önce ayırın: orbis assets unmerge {aname}",
                    code="E1014",
                )
            if any(a.alias_id == cid for a in aliases):
                raise InputError(
                    f"{cname} bir takma ad; zincir kurulamaz.",
                    fix="Kanonik kaydı hedef olarak verin.",
                    code="E1014",
                )
            if any(a.canonical_id == aid for a in aliases):
                raise InputError(
                    f"{aname} başka kayıtların kanonik kaydı; önce onları ayırın.", code="E1014"
                )
            s.add(EntityAlias(entity_type=ctype, alias_id=aid, canonical_id=cid, note=note))
            return Merge(ctype, cname, aname)

        out = self.db.write(fn)
        self.audit.write(
            "asset.merged",
            type=out.entity_type,
            canonical=out.canonical,
            alias=out.alias,
            note=note,
        )
        return out

    def unmerge(self, alias: str) -> Merge:
        def fn(s: Session) -> Merge:
            etype, aid, aname = self._entity(s, alias)
            row = s.scalar(
                select(EntityAlias).where(
                    EntityAlias.entity_type == etype, EntityAlias.alias_id == aid
                )
            )
            if row is None:
                raise InputError(f"{aname} birleştirilmiş bir kayıt değil.", code="E1010")
            if etype == "host":
                host = s.get(Host, row.canonical_id)
                cname = host.ip if host else "?"
            else:
                hn = s.get(Hostname, row.canonical_id)
                cname = hn.name if hn else "?"
            s.delete(row)
            return Merge(etype, cname, aname)

        out = self.db.write(fn)
        self.audit.write(
            "asset.unmerged", type=out.entity_type, canonical=out.canonical, alias=out.alias
        )
        return out
