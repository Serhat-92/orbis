"""Replay Mode (spec 5.9, Faz 7 dal 3): saklanan ham çıktıyı hedefe dokunmadan yeniden ayrıştır.

    orbis replay <tarama> [--parser nmap_xml@2]   # yeni gözlemler ayrı replay kimliğiyle saklanır
    orbis replay diff <tarama> [<replay>]         # eski ↔ yeni: eklenen, kaybolan, değişen
    orbis replay apply <tarama> <replay>          # onaylı: yeni gözlemler etkin olur

Garantiler (docs/plans/faz-7.md):

1. **Ham çıktı doğrulanır.** Birincil kanıtın SHA-256'sı kayıtla aynı değilse ya da dosya yoksa
   replay reddedilir (``E6003``); sessizce geçmez.
2. **Parser sürümleri birlikte yaşar.** Kayıt ``id@sürüm`` ile tutulur; eski sürüm kalır.
3. **``ParseContext`` taramanın kaydından yeniden kurulur:** kısa kimlik, araç sürümü, hedefler.
   IP sabitlemeli web taramalarında ``command.json``'daki ``url_pins`` da gerekir (yoksa uyarı).
4. **Gözlem karşılaştırması** ``(type, subject_key)`` anahtarıyla ve ``as_dict()`` biçimiyle.

Replay ağ kullanmaz, süreç başlatmaz; envanter ``apply`` olmadan değişmez. Parser çıktısı
güvenilmez veri olarak doğrulanır (ADR-013).
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from orbis.core.exceptions import EvidenceIntegrityError, InputError
from orbis.core.models.ids import utcnow
from orbis.core.models.observation import Observation
from orbis.core.services.scan import ScanService, _guarded
from orbis.i18n import _
from orbis.normalize.pinning import unpin_observation
from orbis.parsers.base import ParseContext, get_parser
from orbis.security.audit import AuditLog
from orbis.storage.database import Database
from orbis.storage.repositories.inventory import InventoryRepository
from orbis.storage.tables import EntityObservation, Evidence, ObservationRow, Replay, Scan
from orbis.workspace.layout import WorkspaceLayout

# Parser'ın değil platformun ürettiği gözlemler (IP sabitlemedeki çözücü yanıtı): replay bunları
# yeniden üretmez, karşılaştırmaya da katmaz.
PLATFORM_PARSERS = frozenset({"orbis-resolver@1"})


@dataclass(frozen=True)
class ReplayView:
    short_id: str
    scan: str
    parser_id: str
    previous_parser_id: str | None
    evidence_path: str
    parse_status: str
    observations: int
    warnings: list[str]
    state: str
    created_at: datetime
    applied_at: datetime | None


@dataclass(frozen=True)
class Change:
    type: str
    subject_key: str
    kind: str  # added | removed | changed
    attributes: list[str] = field(default_factory=list)  # değişen nitelik adları
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None


@dataclass(frozen=True)
class ReplayDiff:
    replay: ReplayView
    added: list[Change]
    removed: list[Change]
    changed: list[Change]
    unchanged: int


def _view(r: Replay, scan: Scan) -> ReplayView:
    return ReplayView(
        short_id=r.short_id,
        scan=scan.short_id,
        parser_id=r.parser_id,
        previous_parser_id=r.previous_parser_id,
        evidence_path=r.evidence_path,
        parse_status=r.parse_status,
        observations=r.observations,
        warnings=list(r.warnings or []),
        state=r.state,
        created_at=r.created_at,
        applied_at=r.applied_at,
    )


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class ReplayService:
    def __init__(
        self, layout: WorkspaceLayout, db: Database, audit: AuditLog, scans: ScanService
    ) -> None:
        self.layout = layout
        self.db = db
        self.audit = audit
        self.scans = scans

    # ------------------------------------------------------------------ yardımcılar
    @staticmethod
    def _scan(s: Session, short_id: str) -> Scan:
        scan = s.scalar(select(Scan).where((Scan.short_id == short_id) | (Scan.id == short_id)))
        if scan is None:
            raise InputError(
                _("Tarama bulunamadı: {sid}").format(sid=short_id), fix=_("orbis history")
            )
        return scan

    @staticmethod
    def _replay(s: Session, scan: Scan, short_id: str | None) -> Replay:
        q = select(Replay).where(Replay.scan_id == scan.id)
        if short_id is not None:
            q = q.where(Replay.short_id == short_id)
        found = s.scalars(q.order_by(Replay.created_at.desc(), Replay.short_id.desc())).first()
        if found is None:
            raise InputError(
                _("Replay bulunamadı: {sid}").format(sid=short_id or scan.short_id),
                fix=_("orbis replay {scan}").format(scan=scan.short_id),
            )
        return found

    @staticmethod
    def _active(s: Session, scan: Scan) -> list[ObservationRow]:
        return list(
            s.scalars(
                select(ObservationRow)
                .where(
                    ObservationRow.scan_id == scan.id,
                    ObservationRow.replay_id.is_(None),
                    ObservationRow.parser_id.not_in(PLATFORM_PARSERS),
                )
                .order_by(ObservationRow.created_at)
            )
        )

    def _evidence(self, s: Session, scan: Scan) -> tuple[Evidence, Path]:
        """Birincil kanıt ve diskteki dosyası; özet doğrulanır (garanti 1)."""
        rows = s.scalars(select(Evidence).where(Evidence.scan_id == scan.id)).all()
        ev = next((e for e in rows if e.role == "primary"), None)
        if ev is None:
            raise EvidenceIntegrityError(
                _("Taramanın birincil ham çıktısı kayıtlı değil: {scan}").format(
                    scan=scan.short_id
                ),
                why=_("Replay yalnızca saklanmış ve özeti kayıtlı ham çıktıyla çalışır."),
            )
        path = (self.layout.root / ev.path).resolve()
        root = self.layout.root.resolve()
        if root not in path.parents or not path.is_file():
            raise EvidenceIntegrityError(
                _("Ham çıktı bulunamadı: {path}").format(path=ev.path),
                why=_("Kanıt dosyası silinmiş ya da workspace dışına işaret ediyor."),
                fix=_(
                    "Workspace yedeğinden geri yükleyin; replay doğrulanamayan çıktıyla çalışmaz."
                ),
            )
        actual = _sha256(path)
        if not ev.sha256 or actual != ev.sha256:
            raise EvidenceIntegrityError(
                _("Ham çıktının özeti kayıtla uyuşmuyor: {path}").format(path=ev.path),
                why=_("Kayıt: {want}; dosya: {got}. Dosya taramadan sonra değişmiş.").format(
                    want=ev.sha256 or "—", got=actual
                ),
                fix=_(
                    "Workspace yedeğinden geri yükleyin; replay doğrulanamayan çıktıyla çalışmaz."
                ),
            )
        return ev, path

    def _pins(self, scan: Scan) -> tuple[tuple[tuple[str, str], ...], list[str]]:
        cmd = self.layout.scan_dir(scan.short_id) / "command.json"
        warnings: list[str] = []
        try:
            data = json.loads(cmd.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return (), warnings
        pins = tuple((str(a), str(b)) for a, b in data.get("url_pins", []) or [])
        argv = " ".join(str(a) for a in data.get("argv", []))
        if not pins and ("Host: " in argv or "Host:" in argv):
            warnings.append(
                _(
                    "Tarama IP sabitlemeli görünüyor ama command.json'da url_pins yok (eski "
                    "kayıt); URL'ler sabitlenmiş adresle kalabilir."
                )
            )
        return pins, warnings

    # ------------------------------------------------------------------ replay
    def run(self, scan_id: str, parser_ref: str | None = None) -> ReplayView:
        with self.db.session() as s:
            scan = self._scan(s, scan_id)
            ev, raw = self._evidence(s, scan)
            active = self._active(s, scan)
            used = Counter(r.parser_id for r in active)
            previous = used.most_common(1)[0][0] if used else None
            ref = parser_ref if parser_ref is not None else previous
            if ref is None:
                raise InputError(
                    _("Taramanın gözlemi yok; hangi parser'ın kullanılacağı bilinmiyor."),
                    fix=_("--parser <kimlik@sürüm> verin."),
                )
            parser = get_parser(ref)  # yoksa E5002
            ctx = ParseContext(scan.short_id, scan.tool_version, tuple(scan.targets or ()))
            evidence_path, evidence_sha = ev.path, ev.sha256
            scan_pk, scan_short = scan.id, scan.short_id
        pins, warnings = self._pins(scan)
        pr = _guarded(parser.parse(raw, ctx))
        observations = (
            [unpin_observation(o, pins) for o in pr.observations] if pins else list(pr.observations)
        )
        warnings = [*warnings, *pr.warnings]

        def store(s: Session) -> ReplayView:
            n = (s.scalar(select(func.count()).select_from(Replay)) or 0) + 1
            replay = Replay(
                short_id=f"P-{n:04d}",
                scan_id=scan_pk,
                parser_id=ref,
                previous_parser_id=previous,
                evidence_path=evidence_path,
                evidence_sha256=evidence_sha,
                parse_status=pr.status.value,
                observations=len(observations),
                warnings=warnings,
                state="ready",
            )
            s.add(replay)
            s.flush()
            for i, o in enumerate(observations):
                s.add(_row(o, scan_pk, replay.id, i))
            return _view(replay, s.get(Scan, scan_pk))  # type: ignore[arg-type]

        view = self.db.write(store)
        self.audit.write(
            "replay.created",
            scan=scan_short,
            replay=view.short_id,
            parser=ref,
            previous=previous,
            observations=view.observations,
        )
        return view

    def list(self, scan_id: str | None = None) -> list[ReplayView]:
        with self.db.session() as s:
            q = select(Replay, Scan).join(Scan, Scan.id == Replay.scan_id)
            if scan_id is not None:
                q = q.where(Replay.scan_id == self._scan(s, scan_id).id)
            rows = s.execute(q.order_by(Replay.created_at, Replay.short_id)).all()
            return [_view(r, sc) for r, sc in rows]

    # ------------------------------------------------------------------ diff
    def diff(self, scan_id: str, replay_id: str | None = None) -> ReplayDiff:
        with self.db.session() as s:
            scan = self._scan(s, scan_id)
            replay = self._replay(s, scan, replay_id)
            new_rows = list(
                s.scalars(
                    select(ObservationRow)
                    .where(ObservationRow.replay_id == replay.id)
                    .order_by(ObservationRow.created_at)
                )
            )
            if replay.state == "applied":
                # Uygulanmış replay'de etkin gözlemler yenileridir; replay kimliği eskileri tutar.
                old_rows, new_rows = new_rows, self._active(s, scan)
            else:
                old_rows = self._active(s, scan)
            view = _view(replay, scan)
        return compare(view, [_obs(r) for r in old_rows], [_obs(r) for r in new_rows])

    # ------------------------------------------------------------------ apply
    def apply(self, scan_id: str, replay_id: str) -> dict[str, int]:
        """Yeni gözlemleri etkin yapar, eskileri bu replay kimliğiyle saklar (silinmez) ve envanteri
        yeni gözlemlerden yeniden türetir. Yalnızca eski gözlemlerde olan varlıklar envanterden
        silinmez; kaynakları bu taramadan kalkar (docs/replay.md)."""

        def fn(s: Session) -> dict[str, int]:
            scan = self._scan(s, scan_id)
            replay = self._replay(s, scan, replay_id)
            if replay.state == "applied":
                raise InputError(
                    _("Replay zaten uygulandı: {sid}").format(sid=replay.short_id),
                    code="E1010",
                )
            old = self._active(s, scan)
            old_ids = [r.id for r in old]
            new = list(
                s.scalars(select(ObservationRow).where(ObservationRow.replay_id == replay.id))
            )
            if old_ids:
                s.execute(
                    delete(EntityObservation).where(EntityObservation.observation_id.in_(old_ids))
                )
                s.execute(
                    update(ObservationRow)
                    .where(ObservationRow.id.in_(old_ids))
                    .values(replay_id=replay.id)
                )
            for r in new:
                r.replay_id = None
            s.flush()
            stats = InventoryRepository(s).derive_from(new)
            replay.state = "applied"
            replay.applied_at = utcnow()
            return stats

        stats = self.db.write(fn)
        # Tarama sonrası ile aynı adımlar (ScanService._store): kapsam, korelasyon, bulgular
        self.scans.recompute_scope()
        self.scans.refresh_correlation()
        stats.update(self.scans.refresh_findings())
        self.audit.write("replay.applied", scan=scan_id, replay=replay_id, **stats)
        return stats


def _row(o: Observation, scan_pk: str, replay_pk: str, i: int) -> ObservationRow:
    return ObservationRow(
        scan_id=scan_pk,
        evidence_id=None,
        locator=o.locator or f"replay:{i}",
        parser_id=o.parser_id,
        type=o.type,
        subject_key=o.subject_key,
        attributes=o.attributes,
        observed_at=o.observed_at,
        replay_id=replay_pk,
    )


def _obs(r: ObservationRow) -> dict[str, Any]:
    return {"type": r.type, "subject_key": r.subject_key, "attributes": r.attributes or {}}


def compare(view: ReplayView, old: list[dict[str, Any]], new: list[dict[str, Any]]) -> ReplayDiff:
    """``(type, subject_key)`` anahtarıyla karşılaştırma; aynı anahtar birden çok kez geçerse
    nitelikleri birleştirilir (son yazan kazanır, ayrıştırma sırasıyla)."""

    def index(items: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
        out: dict[tuple[str, str], dict[str, Any]] = {}
        for it in items:
            out.setdefault((it["type"], it["subject_key"]), {}).update(it["attributes"])
        return out

    a, b = index(old), index(new)
    added = [
        Change(t, k, "added", sorted(b[(t, k)]), None, b[(t, k)])
        for t, k in sorted(b.keys() - a.keys())
    ]
    removed = [
        Change(t, k, "removed", sorted(a[(t, k)]), a[(t, k)], None)
        for t, k in sorted(a.keys() - b.keys())
    ]
    changed: list[Change] = []
    same = 0
    for key in sorted(a.keys() & b.keys()):
        before, after = a[key], b[key]
        diff = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        if diff:
            changed.append(Change(key[0], key[1], "changed", diff, before, after))
        else:
            same += 1
    return ReplayDiff(view, added, removed, changed, same)
