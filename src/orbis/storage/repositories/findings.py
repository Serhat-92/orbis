"""Gözlemlerden bulgu türetme ve tekrar birleştirme (spec 8.5).

Aynı parmak izi tek kayıttır: ilk gözlem ``creates``, sonrakiler ``supports`` rolüyle
bağlanır ve ``last_seen`` ilerler. Durum hiçbir zaman burada değişmez (kullanıcı eylemi):
``false_positive`` bir bulguyu yeniden üreten tarama yalnızca ``last_seen`` günceller.
İşlem idempotenttir; tüm gözlemler üzerinden yeniden çalıştırılabilir (kural dosyası
değiştiğinde veya eski bir workspace yükseltildiğinde).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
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
    def refresh(self, batch: int = 20_000) -> dict[str, int]:
        """Tüm etkin gözlemler üzerinden (tam yeniden değerlendirme; idempotent). Gözlemler
        parça parça okunur; bellek gözlem sayısıyla büyümez."""
        ids = self.s.scalars(
            select(ObservationRow.id)
            .where(
                ObservationRow.type.in_((OBS_ENDPOINT, OBS_TECHNOLOGY, OBS_FINDING)),
                ObservationRow.replay_id.is_(None),
            )
            .order_by(ObservationRow.observed_at, ObservationRow.created_at)
        ).all()
        stats = {"findings_created": 0, "findings_updated": 0}
        for rows in batches(self.s, ids, batch):
            for k, v in self.derive_from(rows).items():
                stats[k] += v
        return stats

    def derive_from(self, rows: Sequence[ObservationRow], *, fresh: bool = False) -> dict[str, int]:
        """Verilen gözlemlerden bulgular. ``fresh``: satırlar yeni eklendi (bağlantıları yok);
        bir taramadan sonra yalnızca o taramanın gözlemleri verilir (artımlı)."""
        self._fresh = fresh
        stats = {"findings_created": 0, "findings_updated": 0}
        touched: set[str] = set()
        if not fresh:  # yeniden değerlendirme: var olan bağlantılar ve oluşturucular tek sorguda
            ids = [r.id for r in rows]
            for i in range(0, len(ids), 500):
                for fid, oid in self.s.execute(
                    select(EntityObservation.entity_id, EntityObservation.observation_id).where(
                        EntityObservation.entity_type == "finding",
                        EntityObservation.observation_id.in_(ids[i : i + 500]),
                    )
                ):
                    self._linked.add(("finding", fid, oid))
                    self._has_creator[fid] = True
        with self.s.no_autoflush:
            for row in rows:
                if row.type not in (OBS_ENDPOINT, OBS_TECHNOLOGY, OBS_FINDING):
                    continue
                for m in evaluate(row.type, row.attributes, self.rules):
                    finding, created = self._upsert(m, row)
                    stats["findings_created" if created else "findings_updated"] += 1
                    touched.add(finding.id)
        self.s.flush()
        inputs = self._confidence_inputs(sorted(touched))
        for fid in touched:
            f = self.s.get(Finding, fid)
            if f is not None:
                tools, direct = inputs.get(fid, (set(), False))
                self._set_confidence(f, tools, direct)
        return stats

    def _confidence_inputs(self, ids: Sequence[str]) -> dict[str, tuple[set[str], bool]]:
        """Bulgu başına kaynak araçlar ve doğrudan sinyal var mı (tek sorgu, parça parça)."""
        out: dict[str, tuple[set[str], bool]] = {}
        signal = func.json_extract(ObservationRow.attributes, "$.signal")
        for i in range(0, len(ids), 500):
            q = (
                select(
                    EntityObservation.entity_id,
                    ObservationRow.parser_id,
                    ObservationRow.type,
                    signal,
                )
                .join(ObservationRow, ObservationRow.id == EntityObservation.observation_id)
                .where(
                    EntityObservation.entity_type == "finding",
                    EntityObservation.entity_id.in_(ids[i : i + 500]),
                )
            )
            for fid, parser_id, typ, sig in self.s.execute(q):
                tools, direct = out.get(fid, (set(), False))
                tools.add(tool_of(parser_id))
                out[fid] = (tools, direct or (typ == OBS_FINDING and sig == "direct"))
        return out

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
        tools, direct = self._confidence_inputs([f.id]).get(f.id, (set(), False))
        self._set_confidence(f, tools, direct)

    def _set_confidence(self, f: Finding, tools: set[str], direct: bool) -> None:
        rule = self._rules_by_id.get(f.source_id)
        # Kuralsız bulgu aracın doğrudan raporudur: sinyal gözlemin kendisinde
        fallback = "direct" if direct else "indirect"
        signal = rule.signal if rule is not None else fallback
        f.confidence = confidence(signal, tools, f.status)

    def recompute_confidence(self, f: Finding) -> None:
        self._recompute_confidence(f)


def batches(s: Session, ids: Sequence[str], size: int) -> Iterator[list[ObservationRow]]:
    """Sıralı gözlem kimliklerini parça parça satıra çevirir (sıra korunur); işlenen satırlar
    oturumdan çıkarılır."""
    for i in range(0, len(ids), size):
        chunk = list(ids[i : i + size])
        rows: dict[str, ObservationRow] = {}
        for j in range(0, len(chunk), 500):
            for r in s.scalars(
                select(ObservationRow).where(ObservationRow.id.in_(chunk[j : j + 500]))
            ):
                rows[r.id] = r
        ordered = [rows[x] for x in chunk if x in rows]
        yield ordered
        s.flush()
        for r in ordered:
            s.expunge(r)
