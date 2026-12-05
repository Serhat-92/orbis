from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from aracim.core.exceptions import InputError
from aracim.normalize import normalize_ip
from aracim.storage.database import Database
from aracim.storage.repositories.inventory import InventoryRepository
from aracim.storage.repositories.scans import ScanRepository
from aracim.storage.tables import Endpoint, Host, ObservationRow, Scan, Service, Technology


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


class InventoryService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def hosts(self) -> Sequence[Host]:
        with self.db.session() as s:
            return InventoryRepository(s).hosts()

    def services(self) -> Sequence[Service]:
        with self.db.session() as s:
            return InventoryRepository(s).services()

    def show(self, ip: str) -> HostView:
        key = normalize_ip(ip)
        with self.db.session() as s:
            repo = InventoryRepository(s)
            host = repo.host(key)
            if host is None:
                raise InputError(f"Varlık bulunamadı: {ip}", code="E1010")
            services = sorted(host.services, key=lambda x: (x.transport, x.port))
            return HostView(
                host=host,
                services=services,
                host_sources=self._refs(s, repo.sources("host", host.id)),
                service_sources={
                    svc.id: self._refs(s, repo.sources("service", svc.id)) for svc in services
                },
                endpoints={svc.id: repo.endpoints_for_service(svc.id) for svc in services},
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

    def endpoints(self) -> Sequence[Endpoint]:
        with self.db.session() as s:
            return InventoryRepository(s).endpoints()

    def technologies(self) -> Sequence[Technology]:
        with self.db.session() as s:
            return InventoryRepository(s).technologies()

    def history(self, limit: int = 50) -> Sequence[Scan]:
        with self.db.session() as s:
            return ScanRepository(s).list(limit)
