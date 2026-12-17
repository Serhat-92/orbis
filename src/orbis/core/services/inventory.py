from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

from sqlalchemy import select

from orbis.core.exceptions import InputError
from orbis.i18n import _
from orbis.intelligence.correlation import AttributeView
from orbis.normalize import normalize_ip
from orbis.storage.database import Database
from orbis.storage.repositories.correlation import CorrelationRepository
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.repositories.scans import ScanRepository
from orbis.storage.tables import Endpoint, Host, ObservationRow, Scan, Service, Technology


@dataclass(frozen=True)
class SourceRef:
    """Bir türetilmiş kaydın kanıt zinciri: gözlem → ham dosya → komut."""

    scan_short_id: str
    tool_id: str
    parser_id: str
    locator: str
    evidence_path: str | None


@dataclass(frozen=True)
class HostView:
    host: Host
    services: Sequence[Service]
    host_sources: Sequence[SourceRef]
    service_sources: dict[str, Sequence[SourceRef]]
    endpoints: dict[str, Sequence[Endpoint]]
    conflicts: dict[str, list[AttributeView]] = field(default_factory=dict)
    merged_into: str | None = None  # bu kayıt bir takma ad ise kanonik IP
    aliases: Sequence[str] = ()  # bu kayda birleştirilmiş IP'ler


class EndpointRow(NamedTuple):
    url: str
    status_code: int | None
    content_length: int | None
    title: str | None
    redirect_to: str | None
    technologies: list[str]


class InventoryService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def hosts(self, limit: int | None = None, offset: int = 0) -> Sequence[Host]:
        with self.db.session() as s:
            return InventoryRepository(s).hosts(limit, offset)

    def services(self, limit: int | None = None, offset: int = 0) -> Sequence[Service]:
        with self.db.session() as s:
            return InventoryRepository(s).services(limit, offset)

    def host_aliases(self) -> tuple[dict[str, str], dict[str, list[str]]]:
        with self.db.session() as s:
            return InventoryRepository(s).host_aliases()

    def show(self, ip: str) -> HostView:
        key = normalize_ip(ip)
        with self.db.session() as s:
            repo = InventoryRepository(s)
            host = repo.host(key)
            if host is None:
                raise InputError(_("Varlık bulunamadı: {ip}").format(ip=ip), code="E1010")
            services = sorted(host.services, key=lambda x: (x.transport, x.port))
            corr = CorrelationRepository(s)
            merged_into, aliases = repo.host_aliases()
            return HostView(
                host=host,
                services=services,
                host_sources=self._refs(s, repo.sources("host", host.id)),
                service_sources={
                    svc.id: self._refs(s, repo.sources("service", svc.id)) for svc in services
                },
                endpoints={svc.id: repo.endpoints_for_service(svc.id) for svc in services},
                conflicts={
                    svc.id: [v for v in corr.service_views(svc).values() if v.conflict]
                    for svc in services
                    if svc.conflicts
                },
                merged_into=merged_into.get(host.ip),
                aliases=aliases.get(host.ip, []),
            )

    def _refs(self, s: object, rows: Sequence[ObservationRow]) -> list[SourceRef]:
        from sqlalchemy.orm import Session  # noqa: PLC0415

        assert isinstance(s, Session)  # noqa: S101
        out: list[SourceRef] = []
        for r in rows:
            scan = s.get(Scan, r.scan_id)
            ev = None
            if scan is not None and r.evidence_id:
                ev = next(
                    (e.path for e in ScanRepository(s).evidence(scan.id) if e.id == r.evidence_id),
                    None,
                )
            out.append(
                SourceRef(
                    scan_short_id=scan.short_id if scan else "?",
                    tool_id=scan.tool_id if scan else "?",
                    parser_id=r.parser_id,
                    locator=r.locator,
                    evidence_path=ev,
                )
            )
        return out

    def endpoints(self, limit: int | None = None, offset: int = 0) -> Sequence[Endpoint]:
        with self.db.session() as s:
            return InventoryRepository(s).endpoints(limit, offset)

    def endpoint_rows(self, limit: int | None = None, offset: int = 0) -> list[EndpointRow]:
        """``endpoints`` ile aynı sıra ve alanlar, hafif demetler (ORM nesnesi kurulmaz;
        büyük workspace'te ``assets list --type endpoint``). Teknolojiler uç nokta içinde ada
        göre (ilişkinin okunduğu dizin sırası)."""
        with self.db.session() as s:
            rows = s.execute(
                select(
                    Endpoint.id,
                    Endpoint.url,
                    Endpoint.status_code,
                    Endpoint.content_length,
                    Endpoint.title,
                    Endpoint.redirect_to,
                )
                .order_by(Endpoint.url)
                .limit(limit)
                .offset(offset)
            ).all()
            ids = [r[0] for r in rows]
            techs: dict[str, list[str]] = {}
            for i in range(0, len(ids), 500):
                for eid, name in s.execute(
                    select(Technology.endpoint_id, Technology.name)
                    .where(Technology.endpoint_id.in_(ids[i : i + 500]))
                    .order_by(Technology.endpoint_id, Technology.name)
                ):
                    techs.setdefault(eid, []).append(name)
        return [EndpointRow(*r[1:], technologies=techs.get(r[0], [])) for r in rows]

    def technologies(self, limit: int | None = None, offset: int = 0) -> Sequence[Technology]:
        with self.db.session() as s:
            return InventoryRepository(s).technologies(limit, offset)

    def history(self, limit: int = 50, offset: int = 0) -> Sequence[Scan]:
        with self.db.session() as s:
            return ScanRepository(s).list(limit, offset)
