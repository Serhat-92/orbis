from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbis.storage.tables import Coverage, Evidence, ObservationRow, Scan


class ScanRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    def next_short_id(self) -> str:
        n = self.s.scalar(select(func.count()).select_from(Scan)) or 0
        while True:
            n += 1
            sid = f"{n:04d}"
            if self.s.scalar(select(Scan.id).where(Scan.short_id == sid)) is None:
                return sid

    def add(self, scan: Scan) -> Scan:
        self.s.add(scan)
        return scan

    def get(self, short_or_id: str) -> Scan | None:
        return self.s.scalar(
            select(Scan).where((Scan.short_id == short_or_id) | (Scan.id == short_or_id))
        )

    def list(self, limit: int = 50, offset: int = 0) -> Sequence[Scan]:
        return self.s.scalars(
            select(Scan)
            .order_by(Scan.created_at.desc(), Scan.short_id.desc())
            .limit(limit)
            .offset(offset)
        ).all()

    def evidence(self, scan_id: str) -> Sequence[Evidence]:
        return self.s.scalars(select(Evidence).where(Evidence.scan_id == scan_id)).all()

    def coverage(self, scan_id: str) -> Sequence[Coverage]:
        return self.s.scalars(select(Coverage).where(Coverage.scan_id == scan_id)).all()

    def observations(self, scan_id: str) -> Sequence[ObservationRow]:
        """Taramanın **etkin** gözlemleri (replay gözlemleri hariç)."""
        return self.s.scalars(
            select(ObservationRow).where(
                ObservationRow.scan_id == scan_id, ObservationRow.replay_id.is_(None)
            )
        ).all()
