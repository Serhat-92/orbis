"""Gözlemlerden bulgu türetme ve tekrar birleştirme (spec 8.5).

Aynı parmak izi tek kayıttır: ilk gözlem ``creates``, sonrakiler ``supports`` rolüyle
bağlanır ve ``last_seen`` ilerler. Durum hiçbir zaman burada değişmez (kullanıcı eylemi):
``false_positive`` bir bulguyu yeniden üreten tarama yalnızca ``last_seen`` günceller.
İşlem idempotenttir; tüm gözlemler üzerinden yeniden çalıştırılabilir (kural dosyası
değiştiğinde veya eski bir workspace yükseltildiğinde).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orbis.core.models.ids import new_id
from orbis.core.models.observation import OBS_ENDPOINT, OBS_FINDING, OBS_TECHNOLOGY
from orbis.intelligence.correlation import tool_of
from orbis.intelligence.findings import FindingRule, Match, confidence, evaluate, load_rules
from orbis.storage.tables import (
    Endpoint,
    EntityObservation,
    Finding,
    ObservationRow,
    Service,
)


def _aware(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(UTC)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class FindingRepository:
    def __init__(self, session: Session, rules: Sequence[FindingRule] | None = None) -> None:
        self.s = session
        self.rules = list(rules) if rules is not None else load_rules()
        self._rules_by_id = {r.id: r for r in self.rules}
        # Tek geçişin önbellekleri (Faz 7 dal 6); yeni bulgular açık kimlikle oluşturulur.
        self._by_fingerprint: dict[str, Finding] = {}
        self._has_creator: dict[str, bool] = {}
        self._linked: set[tuple[str, str, str]] = set()
        self._endpoints: dict[str, Endpoint | None] = {}
        self._count: int | None = None
        self._fresh = False

    # ------------------------------------------------------------------ türetme
    def refresh(self) -> dict[str, int]:
        """Tüm etkin gözlemler üzerinden (tam yeniden değerlendirme; idempotent)."""
        rows = self.s.scalars(
            select(ObservationRow)
            .where(
                ObservationRow.type.in_((OBS_ENDPOINT, OBS_TECHNOLOGY, OBS_FINDING)),
                ObservationRow.replay_id.is_(None),
            )
            .order_by(ObservationRow.observed_at, ObservationRow.created_at)
        ).all()
        return self.derive_from(rows)

    def derive_from(self, rows: Sequence[ObservationRow], *, fresh: bool = False) -> dict[str, int]:
        """Verilen gözlemlerden bulgular. ``fresh``: satırlar yeni eklendi (bağlantıları yok);
        bir taramadan sonra yalnızca o taramanın gözlemleri verilir (artımlı)."""
        self._fresh = fresh
        stats = {"findings_created": 0, "findings_updated": 0}
        touched: set[str] = set()
        with self.s.no_autoflush:
            for row in rows:
                if row.type not in (OBS_ENDPOINT, OBS_TECHNOLOGY, OBS_FINDING):
                    continue
                for m in evaluate(row.type, row.attributes, self.rules):
                    finding, created = self._upsert(m, row)
                    stats["findings_created" if created else "findings_updated"] += 1
                    touched.add(finding.id)
        self.s.flush()
        for fid in touched:
            f = self.s.get(Finding, fid)
            if f is not None:
                self._recompute_confidence(f)
        return stats

    def _upsert(self, m: Match, row: ObservationRow) -> tuple[Finding, bool]:
        seen = _aware(row.observed_at or row.created_at)
        f = self._by_fingerprint.get(m.fingerprint)
        if f is None:
            f = self.s.scalar(select(Finding).where(Finding.fingerprint == m.fingerprint))
        created = f is None
        if f is None:
            host_id, service_id, endpoint_id = self._links(row)
            f = Finding(
                id=new_id(),
                short_id=self._next_short_id(),
                fingerprint=m.fingerprint,
                type=m.rule.type,
                source_id=m.rule.id,
                title=m.rule.title,
                severity=m.rule.severity,
                confidence="tentative",
                status="open",
                location=m.location,
                host_id=host_id,
                service_id=service_id,
                endpoint_id=endpoint_id,
                description=m.rule.description,
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(f)
            self._has_creator[f.id] = False
        else:
            f.first_seen = min(_aware(f.first_seen), seen)
            f.last_seen = max(_aware(f.last_seen), seen)
        self._by_fingerprint[m.fingerprint] = f
        key = ("finding", f.id, row.id)
        if key in self._linked:
            return f, created
        self._linked.add(key)
        exists = None if self._fresh else self.s.get(EntityObservation, key)
        if exists is None:
            has_creator = self._has_creator.get(f.id)
            if has_creator is None:
                has_creator = bool(
                    self.s.scalar(
                        select(func.count())
                        .select_from(EntityObservation)
                        .where(
                            EntityObservation.entity_type == "finding",
                            EntityObservation.entity_id == f.id,
                        )
                    )
                )
            self._has_creator[f.id] = True
            self.s.add(
                EntityObservation(
                    entity_type="finding",
                    entity_id=f.id,
                    observation_id=row.id,
                    role="supports" if has_creator else "creates",
                )
            )
        return f, created

    def _links(self, row: ObservationRow) -> tuple[str | None, str | None, str | None]:
        url = row.attributes.get("url")
        ep = None
        if isinstance(url, str):
            if url not in self._endpoints:
                self._endpoints[url] = self.s.scalar(select(Endpoint).where(Endpoint.url == url))
            ep = self._endpoints[url]
        if ep is None:
            return None, None, None
        svc = self.s.get(Service, ep.service_id) if ep.service_id else None
        # Teknoloji bulguları servis düzeyindedir; endpoint'e bağlanmaz
        endpoint_id = ep.id if row.type in (OBS_ENDPOINT, OBS_FINDING) else None
        return (svc.host_id if svc else None), (svc.id if svc else None), endpoint_id

    def _next_short_id(self) -> str:
        # Bulgular silinmez; sayım sıralı ve çakışmasızdır (F-9999 sonrası da doğru)
        if self._count is None:
            self._count = self.s.scalar(select(func.count()).select_from(Finding)) or 0
        self._count += 1
        return f"F-{self._count:04d}"

    def tools(self, finding_id: str) -> set[str]:
        return {tool_of(r.parser_id) for r in self.sources(finding_id)}

    def sources(self, finding_id: str) -> list[ObservationRow]:
        return list(
            self.s.scalars(
                select(ObservationRow)
                .join(EntityObservation, EntityObservation.observation_id == ObservationRow.id)
                .where(
                    EntityObservation.entity_type == "finding",
                    EntityObservation.entity_id == finding_id,
                )
                .order_by(ObservationRow.observed_at, ObservationRow.created_at)
            )
        )

    def _recompute_confidence(self, f: Finding) -> None:
        rule = self._rules_by_id.get(f.source_id)
        if rule is not None:
            signal = rule.signal
        else:  # aracın doğrudan raporladığı bulgu: sinyal gözlemin kendisinde
            direct = any(
                r.type == OBS_FINDING and r.attributes.get("signal") == "direct"
                for r in self.sources(f.id)
            )
            signal = "direct" if direct else "indirect"
        f.confidence = confidence(signal, self.tools(f.id), f.status)

    def recompute_confidence(self, f: Finding) -> None:
        self._recompute_confidence(f)
