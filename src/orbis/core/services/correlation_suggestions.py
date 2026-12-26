"""Korelasyon Seviye 3 önerileri ve kullanıcı kararı (spec 8.2; Faz 7 dal 5).

    orbis assets suggestions                      # açık öneriler (gözlemlerden yeniden hesaplanır)
    orbis assets suggestions accept S-0001        # = assets merge, aynı işlemde karar kaydı
    orbis assets suggestions reject S-0001        # kalıcı: aynı çift bir daha önerilmez

İlkeler:
- **Hiçbir zaman kendiliğinden birleştirmez.** Kabul, ``CurationService.merge_in`` ile (``assets
  merge`` yolu) birleştirmeyi ve kararı aynı veritabanı işleminde yazar.
- **Ret kalıcıdır:** reddedilen çift, işaretleri değişse de bir daha önerilmez.
- **Öneri hiçbir taramanın girdisi değildir:** kapsam, tarama, workflow ve sonraki tarama
  önerileri bu tabloyu okumaz (testle doğrulanır). Birleştirme de kapsamı genişletmez.
- Hesap yalnızca saklanan gözlemlerden yapılır: ağa dokunmaz. Eski taramaların ham çıktısı
  Seviye 3 işaretlerini taşımaz; öneriler yeniden (``httpx_jsonl@2`` ile) taranmış kayıtlar içindir.
"""

from __future__ import annotations

import getpass
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from orbis.core.exceptions import InputError, InvalidTargetError
from orbis.core.models.ids import utcnow
from orbis.core.models.observation import OBS_ENDPOINT
from orbis.core.services.curation import CurationService
from orbis.i18n import _
from orbis.intelligence.similarity import Candidate, candidates, entity_signals
from orbis.normalize import TargetKind, classify_target
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.tables import CorrelationSuggestion, EntityAlias, Host, Hostname, ObservationRow

OPEN, ACCEPTED, REJECTED = "open", "accepted", "rejected"
# Güçlü işaretlerin gözlem nitelikleri (intelligence/similarity.py)
STRONG_ATTRIBUTES = ("tls_fingerprint_sha256", "body_sha256", "favicon_sha256")
STATES = (OPEN, ACCEPTED, REJECTED)


@dataclass(frozen=True)
class SuggestionView:
    short_id: str
    entity_type: str
    a: str
    b: str
    signals: list[dict[str, Any]]
    state: str
    canonical: str | None
    note: str
    actor: str | None
    decided_at: str | None

    @property
    def strong(self) -> int:
        return len({x["kind"] for x in self.signals if x.get("strength") == "strong"})

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.short_id,
            "type": self.entity_type,
            "a": self.a,
            "b": self.b,
            "state": self.state,
            "strong_signals": self.strong,
            "signals": self.signals,
            "canonical": self.canonical,
            "note": self.note,
            "actor": self.actor,
            "decided_at": self.decided_at,
        }


def _view(row: CorrelationSuggestion) -> SuggestionView:
    canonical = None
    if row.canonical_id is not None:
        canonical = row.a_value if row.canonical_id == row.a_id else row.b_value
    return SuggestionView(
        short_id=row.short_id,
        entity_type=row.entity_type,
        a=row.a_value,
        b=row.b_value,
        signals=list(row.signals or []),
        state=row.state,
        canonical=canonical,
        note=row.note or "",
        actor=row.actor,
        decided_at=row.decided_at.isoformat() if row.decided_at else None,
    )


def _order(row: CorrelationSuggestion) -> tuple[int, int, str]:
    strong = len({x["kind"] for x in row.signals or [] if x.get("strength") == "strong"})
    weak = sum(1 for x in row.signals or [] if x.get("strength") == "weak")
    return (-strong, -weak, row.short_id)


class CorrelationSuggestionService:
    def __init__(
        self,
        db: Database,
        audit: AuditLog,
        curation: CurationService,
    ) -> None:
        self.db = db
        self.audit = audit
        self.curation = curation

    # ------------------------------------------------------------ hesap
    @staticmethod
    def _latest_endpoints(s: Session) -> list[dict[str, Any]]:
        """Her uç noktanın en son etkin gözlemi (replay'in uygulanmamış gözlemleri hariç).

        Yalnızca bir güçlü işaret taşıyabilecek host'lar okunur (Faz 7 dal 6): güçlü işaret
        niteliği hiç görülmemiş bir host eşiği geçemez. Önce bu host'lar tek sorguda bulunur
        (üst küme), sonra yalnızca onların uç nokta gözlemleri; sonuç tümünü okumakla aynıdır."""
        attr = ObservationRow.attributes
        active = (ObservationRow.type == OBS_ENDPOINT, ObservationRow.replay_id.is_(None))
        host = func.json_extract(attr, "$.host")
        strong = or_(*(func.json_extract(attr, f"$.{k}").is_not(None) for k in STRONG_ATTRIBUTES))
        hosts = [h for h in s.scalars(select(host).where(*active, strong).distinct()) if h]
        if len(hosts) < 2:
            return []
        latest: dict[str, tuple[Any, dict[str, Any]]] = {}
        rows = (
            row
            for i in range(0, len(hosts), 500)
            for row in s.execute(
                select(
                    ObservationRow.subject_key,
                    ObservationRow.attributes,
                    ObservationRow.observed_at,
                    ObservationRow.created_at,
                ).where(*active, host.in_(hosts[i : i + 500]))
            )
        )
        for key, attrs, observed, created in rows:
            when = observed or created
            prev = latest.get(key)
            if prev is None or (when is not None and prev[0] is not None and when >= prev[0]):
                latest[key] = (when, attrs or {})
        return [attrs for _when, attrs in latest.values()]

    @staticmethod
    def _entities(s: Session, hosts: set[str]) -> dict[str, tuple[str, str]]:
        """Gösterim → (tür, kimlik); envanterde olmayan atlanır."""
        out: dict[str, tuple[str, str]] = {}
        for value in hosts:
            try:
                target = classify_target(value)
            except InvalidTargetError:
                continue  # geçersiz gösterim öneriye girmez
            if target.kind is TargetKind.IP:
                h = s.scalar(select(Host).where(Host.ip == target.value))
                if h is not None:
                    out[value] = ("host", h.id)
            elif target.kind is TargetKind.HOSTNAME:
                hn = s.scalar(select(Hostname).where(Hostname.name == target.value))
                if hn is not None:
                    out[value] = ("hostname", hn.id)
        return out

    def _compute(self, s: Session) -> list[tuple[Candidate, str, str]]:
        signals = entity_signals(self._latest_endpoints(s))
        ents = self._entities(s, set(signals))
        canon = {
            (a.entity_type, a.alias_id): a.canonical_id for a in s.scalars(select(EntityAlias))
        }
        out: list[tuple[Candidate, str, str]] = []
        for c in candidates(signals, {k: t for k, (t, _id) in ents.items()}):
            (_, aid), (_, bid) = ents[c.a], ents[c.b]
            ca = canon.get((c.entity_type, aid), aid)
            cb = canon.get((c.entity_type, bid), bid)
            if ca == cb:
                continue  # zaten aynı varlık (birleştirilmiş)
            out.append((c, aid, bid))
        return out

    @staticmethod
    def _next_short_id(s: Session) -> str:
        ids = s.scalars(select(CorrelationSuggestion.short_id)).all()
        n = max((int(x.split("-")[1]) for x in ids if x.startswith("S-")), default=0)
        return f"S-{n + 1:04d}"

    def refresh(self) -> list[SuggestionView]:
        """Gözlemlerden yeniden hesaplar; açık önerileri günceller. Kararlar değişmez.

        Artık eşiği geçmeyen açık öneriler kaldırılır (karar verilmemiş, kayıp yok); reddedilen
        ve kabul edilen çiftler hiçbir zaman yeniden açılmaz."""

        def fn(s: Session) -> list[SuggestionView]:
            existing = {
                (r.entity_type, *sorted((r.a_id, r.b_id))): r
                for r in s.scalars(select(CorrelationSuggestion))
            }
            seen: set[tuple[str, ...]] = set()
            now = utcnow()
            for c, aid, bid in self._compute(s):
                key = (c.entity_type, *sorted((aid, bid)))  # çift, sırasından bağımsız
                seen.add(key)
                signals = [x.as_dict() for x in c.signals]
                row = existing.get(key)
                if row is None:
                    row = CorrelationSuggestion(  # a/b gösterim sırasında (IP sayısal)
                        short_id=self._next_short_id(s),
                        entity_type=c.entity_type,
                        a_id=aid,
                        b_id=bid,
                        a_value=c.a,
                        b_value=c.b,
                        signals=signals,
                        state=OPEN,
                        note="",
                        created_at=now,
                        updated_at=now,
                    )
                    s.add(row)
                    s.flush()
                    existing[key] = row
                elif row.state == OPEN and row.signals != signals:
                    row.signals = signals
                    row.updated_at = now
            for key, row in existing.items():
                if row.state == OPEN and key not in seen:
                    s.delete(row)
            s.flush()
            rows = [r for k, r in existing.items() if r.state == OPEN and k in seen]
            return [_view(r) for r in sorted(rows, key=_order)]

        return self.db.write(fn)

    def list(self, state: str | None = OPEN, *, refresh: bool = True) -> list[SuggestionView]:
        """``state``: open | accepted | rejected | None (hepsi)."""
        if state is not None and state not in STATES:
            raise InputError(
                _("Bilinmeyen durum: {state}").format(state=state),
                fix=_("Geçerli durumlar: {states}").format(states=", ".join(STATES)),
            )
        if refresh:
            self.refresh()
        with self.db.session() as s:
            q = select(CorrelationSuggestion)
            if state is not None:
                q = q.where(CorrelationSuggestion.state == state)
            return [_view(r) for r in sorted(s.scalars(q), key=_order)]

    # ------------------------------------------------------------ karar
    @staticmethod
    def _open(s: Session, short_id: str) -> CorrelationSuggestion:
        row = s.scalar(
            select(CorrelationSuggestion).where(CorrelationSuggestion.short_id == short_id.upper())
        )
        if row is None:
            raise InputError(
                _("Öneri bulunamadı: {id}").format(id=short_id),
                fix=_("Açık öneriler: orbis assets suggestions"),
                code="E1010",
            )
        if row.state != OPEN:
            raise InputError(
                _("{id} için karar zaten verilmiş: {state}").format(
                    id=row.short_id, state=row.state
                ),
                code="E1014",
            )
        return row

    def accept(self, short_id: str, canonical: str | None = None, note: str = "") -> SuggestionView:
        """Kabul = ``assets merge``; birleştirme ve karar aynı işlemde yazılır."""
        actor = getpass.getuser()

        def fn(s: Session) -> SuggestionView:
            row = self._open(s, short_id)
            target = canonical if canonical is not None else row.a_value
            if target not in (row.a_value, row.b_value):
                raise InputError(
                    _("Kanonik kayıt önerideki iki kayıttan biri olmalı: {a}, {b}").format(
                        a=row.a_value, b=row.b_value
                    ),
                    code="E1014",
                )
            alias = row.b_value if target == row.a_value else row.a_value
            reason = note or _("korelasyon önerisi {id}").format(id=row.short_id)
            self.curation.merge_in(s, target, alias, reason)
            row.state = ACCEPTED
            row.canonical_id = row.a_id if target == row.a_value else row.b_id
            row.actor = actor
            row.note = note
            row.decided_at = row.updated_at = utcnow()
            return _view(row)

        out = self.db.write(fn)
        self.audit.write(
            "correlation.suggestion.accepted",
            id=out.short_id,
            type=out.entity_type,
            canonical=out.canonical,
            alias=out.b if out.canonical == out.a else out.a,
            note=note,
        )
        return out

    def reject(self, short_id: str, note: str = "") -> SuggestionView:
        """Kalıcı ret: aynı çift bir daha önerilmez."""
        actor = getpass.getuser()

        def fn(s: Session) -> SuggestionView:
            row = self._open(s, short_id)
            row.state = REJECTED
            row.actor = actor
            row.note = note
            row.decided_at = row.updated_at = utcnow()
            return _view(row)

        out = self.db.write(fn)
        self.audit.write(
            "correlation.suggestion.rejected", id=out.short_id, a=out.a, b=out.b, note=note
        )
        return out
