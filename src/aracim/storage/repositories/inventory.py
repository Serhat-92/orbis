"""Türetilmiş envanter: gözlemlerden Host ve Service üretimi (Faz 1, deterministik).

Faz 1 kuralı: aynı IP = aynı Host; aynı (host, transport, port) = aynı Service.
Ürün/sürüm alanları en son gözlemle güncellenir; çelişki yönetimi Faz 3'tedir.
Türetilmiş tablolar önbellek gibidir; gözlemlerden yeniden oluşturulabilir.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from aracim.core.models.ids import utcnow
from aracim.core.models.observation import OBS_HOST, OBS_SERVICE
from aracim.storage.tables import EntityObservation, Host, ObservationRow, Service

OPEN_STATES = frozenset({"open", "open|filtered"})


class InventoryRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    # ------------------------------------------------------------- türetme
    def derive_from(self, rows: Sequence[ObservationRow]) -> dict[str, int]:
        stats = {
            "hosts_created": 0,
            "hosts_updated": 0,
            "services_created": 0,
            "services_updated": 0,
        }
        for row in rows:
            if row.type == OBS_HOST:
                self._host_from(row, stats)
        for row in rows:
            if row.type == OBS_SERVICE and row.attributes.get("state") in OPEN_STATES:
                self._service_from(row, stats)
        return stats

    def _seen(self, row: ObservationRow) -> datetime:
        return row.observed_at or utcnow()

    def _host(self, ip: str, version: int, seen: datetime, stats: dict[str, int]) -> Host:
        host = self.s.scalar(select(Host).where(Host.ip == ip))
        if host is None:
            host = Host(ip=ip, ip_version=version, first_seen=seen, last_seen=seen, hostnames=[])
            self.s.add(host)
            self.s.flush()
            stats["hosts_created"] += 1
        else:
            host.first_seen = min(_aware(host.first_seen), seen)
            host.last_seen = max(_aware(host.last_seen), seen)
            stats["hosts_updated"] += 1
        return host

    def _host_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        if a.get("state") not in (None, "up"):
            return
        host = self._host(a["ip"], int(a.get("ip_version", 4)), self._seen(row), stats)
        host.state = a.get("state")
        names = list(dict.fromkeys([*(host.hostnames or []), *a.get("hostnames", [])]))
        host.hostnames = names
        self._link("host", host.id, row.id)

    def _service_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        seen = self._seen(row)
        host = self._host(a["ip"], 6 if ":" in a["ip"] else 4, seen, stats)
        svc = self.s.scalar(
            select(Service).where(
                Service.host_id == host.id,
                Service.transport == a["transport"],
                Service.port == a["port"],
            )
        )
        if svc is None:
            svc = Service(
                host_id=host.id,
                transport=a["transport"],
                port=a["port"],
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(svc)
            self.s.flush()
            stats["services_created"] += 1
        else:
            svc.first_seen = min(_aware(svc.first_seen), seen)
            svc.last_seen = max(_aware(svc.last_seen), seen)
            stats["services_updated"] += 1
        svc.state = a.get("state")
        for field in ("name", "product", "version"):
            if a.get(field):
                setattr(svc, field, a[field])
        if a.get("extrainfo"):
            svc.extra = a["extrainfo"]
        self._link("service", svc.id, row.id)

    def _link(self, entity_type: str, entity_id: str, obs_id: str) -> None:
        exists = self.s.get(EntityObservation, (entity_type, entity_id, obs_id))
        if exists is None:
            self.s.add(
                EntityObservation(
                    entity_type=entity_type,
                    entity_id=entity_id,
                    observation_id=obs_id,
                    role="creates",
                )
            )

    # ------------------------------------------------------------- sorgular
    def hosts(self) -> Sequence[Host]:
        return self.s.scalars(
            select(Host).options(selectinload(Host.services)).order_by(Host.ip)
        ).all()

    def host(self, ip: str) -> Host | None:
        return self.s.scalar(select(Host).options(selectinload(Host.services)).where(Host.ip == ip))

    def services(self) -> Sequence[Service]:
        return self.s.scalars(
            select(Service).options(selectinload(Service.host)).order_by(Service.port)
        ).all()

    def sources(self, entity_type: str, entity_id: str) -> Sequence[ObservationRow]:
        return self.s.scalars(
            select(ObservationRow)
            .join(EntityObservation, EntityObservation.observation_id == ObservationRow.id)
            .where(
                EntityObservation.entity_type == entity_type,
                EntityObservation.entity_id == entity_id,
            )
            .order_by(ObservationRow.created_at)
        ).all()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
