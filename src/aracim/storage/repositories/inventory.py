"""Türetilmiş envanter: gözlemlerden Host ve Service üretimi (Faz 1, deterministik).

Faz 1 kuralı: aynı IP = aynı Host; aynı (host, transport, port) = aynı Service.
Ürün/sürüm alanları en son gözlemle güncellenir; çelişki yönetimi Faz 3'tedir.
Türetilmiş tablolar önbellek gibidir; gözlemlerden yeniden oluşturulabilir.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from aracim.core.models.ids import utcnow
from aracim.core.models.observation import OBS_ENDPOINT, OBS_HOST, OBS_SERVICE, OBS_TECHNOLOGY
from aracim.storage.tables import (
    Endpoint,
    EntityObservation,
    Host,
    ObservationRow,
    Service,
    Technology,
)

OPEN_STATES = frozenset({"open", "open|filtered"})


class InventoryRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    # ------------------------------------------------------------- türetme
    def derive_from(self, rows: Sequence[ObservationRow]) -> dict[str, int]:
        stats = dict.fromkeys(
            (
                "hosts_created",
                "hosts_updated",
                "services_created",
                "services_updated",
                "endpoints_created",
                "endpoints_updated",
                "technologies_created",
                "technologies_updated",
            ),
            0,
        )
        for row in rows:
            if row.type == OBS_HOST:
                self._host_from(row, stats)
        for row in rows:
            if row.type == OBS_SERVICE and row.attributes.get("state") in OPEN_STATES:
                self._service_from(row, stats)
        for row in rows:
            if row.type == OBS_ENDPOINT:
                self._endpoint_from(row, stats)
        for row in rows:
            if row.type == OBS_TECHNOLOGY:
                self._technology_from(row, stats)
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
        if a.get("tunnel"):
            svc.tunnel = a["tunnel"]
        self._link("service", svc.id, row.id)

    def _web_service(
        self,
        host_value: str,
        ip: str | None,
        port: int,
        scheme: str,
        row: ObservationRow,
        stats: dict[str, int],
    ) -> Service | None:
        """Bir HTTP yanıtı, o host:port üzerinde açık bir TCP servisi olduğunu kanıtlar."""
        addr = ip if ip else (host_value if _is_ip(host_value) else None)
        host: Host | None
        if addr is not None:
            host = self._host(addr, 6 if ":" in addr else 4, self._seen(row), stats)
            if not _is_ip(host_value):
                host.hostnames = list(dict.fromkeys([*(host.hostnames or []), host_value]))
        else:
            host = next(
                (h for h in self.s.scalars(select(Host)) if host_value in (h.hostnames or [])),
                None,
            )
        if host is None:
            return None
        svc = self.s.scalar(
            select(Service).where(
                Service.host_id == host.id, Service.transport == "tcp", Service.port == port
            )
        )
        seen = self._seen(row)
        if svc is None:
            svc = Service(
                host_id=host.id,
                transport="tcp",
                port=port,
                state="open",
                name="https" if scheme == "https" else "http",
                tunnel="ssl" if scheme == "https" else None,
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(svc)
            self.s.flush()
            stats["services_created"] += 1
        else:
            svc.last_seen = max(_aware(svc.last_seen), seen)
        self._link("service", svc.id, row.id, role="supports")
        return svc

    def _endpoint_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        seen = self._seen(row)
        svc = self._web_service(a["host"], a.get("ip"), int(a["port"]), a["scheme"], row, stats)
        ep = self.s.scalar(select(Endpoint).where(Endpoint.url == a["url"]))
        if ep is None:
            ep = Endpoint(
                url=a["url"],
                vhost=a["host"],
                scheme=a["scheme"],
                port=int(a["port"]),
                path=a["path"],
                params=[],
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(ep)
            self.s.flush()
            stats["endpoints_created"] += 1
        else:
            ep.first_seen = min(_aware(ep.first_seen), seen)
            ep.last_seen = max(_aware(ep.last_seen), seen)
            stats["endpoints_updated"] += 1
        if svc is not None:
            ep.service_id = svc.id
        for field in ("status_code", "content_length", "title", "redirect_to"):
            if a.get(field) is not None:
                setattr(ep, field, a[field])
        if a.get("params"):
            ep.params = sorted(set(ep.params or []) | set(a["params"]))
        self._link("endpoint", ep.id, row.id)

    def _technology_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        ep = self.s.scalar(select(Endpoint).where(Endpoint.url == a["url"]))
        if ep is None:
            return
        seen = self._seen(row)
        tech = self.s.scalar(
            select(Technology).where(Technology.endpoint_id == ep.id, Technology.name == a["name"])
        )
        if tech is None:
            tech = Technology(endpoint_id=ep.id, name=a["name"], first_seen=seen, last_seen=seen)
            self.s.add(tech)
            self.s.flush()
            stats["technologies_created"] += 1
        else:
            tech.last_seen = max(_aware(tech.last_seen), seen)
            stats["technologies_updated"] += 1
        if a.get("version"):
            tech.version = a["version"]
        if a.get("category"):
            tech.category = a["category"]
        self._link("technology", tech.id, row.id)

    def _link(self, entity_type: str, entity_id: str, obs_id: str, role: str = "creates") -> None:
        exists = self.s.get(EntityObservation, (entity_type, entity_id, obs_id))
        if exists is None:
            self.s.add(
                EntityObservation(
                    entity_type=entity_type, entity_id=entity_id, observation_id=obs_id, role=role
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

    def endpoints(self) -> Sequence[Endpoint]:
        return self.s.scalars(
            select(Endpoint)
            .options(selectinload(Endpoint.technologies), selectinload(Endpoint.service))
            .order_by(Endpoint.url)
        ).all()

    def technologies(self) -> Sequence[Technology]:
        return self.s.scalars(
            select(Technology).options(selectinload(Technology.endpoint)).order_by(Technology.name)
        ).all()

    def endpoints_for_service(self, service_id: str) -> Sequence[Endpoint]:
        return self.s.scalars(
            select(Endpoint)
            .options(selectinload(Endpoint.technologies))
            .where(Endpoint.service_id == service_id)
            .order_by(Endpoint.path)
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


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True
