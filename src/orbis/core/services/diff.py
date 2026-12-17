"""DiffService: taramalardan anlık görüntü kurar ve kapsam farkında karşılaştırır."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select

from orbis.core.exceptions import InputError
from orbis.i18n import _
from orbis.intelligence.diff import (
    CoverageRecord,
    DiffResult,
    ObservationRecord,
    Snapshot,
    diff,
)
from orbis.storage.database import Database
from orbis.storage.tables import Coverage, ObservationRow, Replay, Scan


class DiffService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def snapshot(self, scan_ids: Sequence[str], label: str | None = None) -> Snapshot:
        """Bir veya daha fazla taramanın birleşik görünümü (zaman sırasıyla)."""
        if not scan_ids:
            raise InputError(_("En az bir tarama kimliği gerekli."))
        with self.db.session() as s:
            scans: list[Scan] = []
            for sid in scan_ids:
                scan = s.scalar(select(Scan).where((Scan.short_id == sid) | (Scan.id == sid)))
                if scan is None:
                    raise InputError(
                        _("Tarama bulunamadı: {sid}").format(sid=sid), fix=_("orbis history")
                    )
                scans.append(scan)
            scans.sort(key=lambda x: x.created_at)
            ids = [x.id for x in scans]
            order = {x.id: i for i, x in enumerate(scans)}
            # Yalnızca gereken sütunlar (ORM nesnesi kurulmaz; büyük taramada bellek zirvesi)
            rows = list(
                s.execute(
                    select(
                        ObservationRow.scan_id,
                        ObservationRow.created_at,
                        ObservationRow.type,
                        ObservationRow.subject_key,
                        ObservationRow.attributes,
                        ObservationRow.parser_id,
                    ).where(ObservationRow.scan_id.in_(ids), ObservationRow.replay_id.is_(None))
                ).all()
            )
            rows.sort(key=lambda r: (order[r[0]], r[1]))
            records = [ObservationRecord(r[2], r[3], dict(r[4]), r[5]) for r in rows]
            del rows
            cov = s.scalars(select(Coverage).where(Coverage.scan_id.in_(ids))).all()
            short = tuple(x.short_id for x in scans)
            return Snapshot(
                label=label or "+".join(short),
                observations=records,
                coverage=[CoverageRecord(c.target_key, c.check, c.domain, c.result) for c in cov],
                scan_ids=short,
            )

    def last_scans(self, n: int, tool: str | None = None) -> list[str]:
        """En son ``n`` tamamlanmış taramanın kısa kimlikleri (eskiden yeniye)."""
        with self.db.session() as s:
            q = select(Scan).where(Scan.state == "COMPLETED")
            if tool:
                q = q.where(Scan.tool_id == tool)
            scans = s.scalars(q.order_by(Scan.created_at.desc()).limit(n)).all()
        if len(scans) < n:
            raise InputError(
                _("Karşılaştırma için {n} tamamlanmış tarama gerekli, {v1} bulundu.").format(
                    n=n, v1=len(scans)
                ),
                fix=_("orbis history"),
            )
        return [x.short_id for x in reversed(scans)]

    def last_runs(self, tool: str | None = None) -> tuple[list[str], list[str]]:
        """Son iki çalışma: aynı araç ve aynı hedef kümesiyle yapılmış her tamamlanmış tarama
        çiftinden en sonuncusu (yeni) ve bir öncekisi (eski).

        Profil farklı olabilir (dar ikinci tarama tam da bu yüzden UNVERIFIED üretir); farklı
        hedeflere yapılan taramalar birbirinin "öncekisi" sayılmaz.
        """
        with self.db.session() as s:
            q = select(Scan).where(Scan.state == "COMPLETED")
            if tool:
                q = q.where(Scan.tool_id == tool)
            scans = s.scalars(q.order_by(Scan.created_at)).all()
        groups: dict[tuple[str, tuple[str, ...]], list[str]] = {}
        for sc in scans:
            key = (sc.tool_id, tuple(sorted(str(t) for t in sc.targets or [])))
            groups.setdefault(key, []).append(sc.short_id)
        old, new = [], []
        for ids in groups.values():
            if len(ids) >= 2:
                old.append(ids[-2])
                new.append(ids[-1])
        if not new:
            raise InputError(
                _("Karşılaştırma için aynı araç ve hedefle en az iki tamamlanmış tarama gerekli."),
                fix=_("orbis history  ·  orbis diff 0001 0004"),
            )
        return sorted(old), sorted(new)

    def compare(self, old_ids: Sequence[str], new_ids: Sequence[str]) -> DiffResult:
        """İki tarama kümesinin farkı. Süreç içinde önbelleklenir (Faz 7 dal 6): TUI panosu,
        varlık ağacı ve rapor son iki çalışmanın farkını ayrı ayrı ister. Tamamlanmış bir
        taramanın etkin gözlemleri yalnızca ``replay apply`` ile değişir; anahtar bu yüzden
        taramalar ve uygulanmış replay sayısıdır."""
        if set(old_ids) & set(new_ids):
            raise InputError(_("Eski ve yeni taramalar kesişmemeli."))
        with self.db.session() as s:
            applied = s.scalar(
                select(func.count()).select_from(Replay).where(Replay.state == "applied")
            )
        key = (str(self.db.path), tuple(old_ids), tuple(new_ids), int(applied or 0))
        hit = _CACHE.get(key)
        if hit is None:
            hit = diff(self.snapshot(old_ids), self.snapshot(new_ids))
            if len(_CACHE) >= 8:
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[key] = hit
        return hit


_CACHE: dict[tuple[str, tuple[str, ...], tuple[str, ...], int], DiffResult] = {}
