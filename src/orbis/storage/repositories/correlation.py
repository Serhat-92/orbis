"""Servis nitelikleri için kaynak iddialarını toplar ve çelişkileri işler (spec 8.4)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from datetime import UTC, datetime
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.core.models.observation import OBS_ENDPOINT, OBS_SERVICE, OBS_TECHNOLOGY
from orbis.intelligence.correlation import (
    WEB_SERVER_TECHNOLOGIES,
    AttributeView,
    Claim,
    decide,
    load_reliability,
    tool_of,
    value_key,
)
from orbis.storage.tables import (
    AttributeResolution,
    Endpoint,
    EntityObservation,
    ObservationRow,
    Scan,
    Service,
    Technology,
)

_T = TypeVar("_T", Service, Technology)
SERVICE_ATTRIBUTES = ("service.state", "service.product", "service.version")


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


class CorrelationRepository:
    def __init__(self, session: Session, reliability: dict[str, list[str] | str] | None = None):
        self.s = session
        self.rules = reliability if reliability is not None else load_reliability()
        self._scans: dict[str, str] = {}
        # Toplu ön yükleme (Faz 7 dal 6): yenilemede servis/teknoloji başına sorgu yerine
        # parça başına birkaç sorgu. Yüklenmemiş kayıt için tek tek sorguya düşülür.
        self._row_cache: dict[tuple[str, str], list[ObservationRow]] = {}
        self._eps: dict[str, list[Endpoint]] = {}
        self._techs: dict[str, list[Technology]] = {}
        self._res: dict[tuple[str, str], dict[str, str]] = {}

    # ------------------------------------------------------------------ yardımcılar
    def _rows(self, entity_type: str, entity_id: str) -> list[ObservationRow]:
        cached = self._row_cache.get((entity_type, entity_id))
        if cached is not None:
            return cached
        return _ordered(
            self.s.scalars(
                select(ObservationRow)
                .join(EntityObservation, EntityObservation.observation_id == ObservationRow.id)
                .where(
                    EntityObservation.entity_type == entity_type,
                    EntityObservation.entity_id == entity_id,
                )
            )
        )

    def _prefetch_rows(self, entity_type: str, ids: Sequence[str]) -> None:
        found: dict[str, list[ObservationRow]] = {i: [] for i in ids}
        for eid, row in self.s.execute(
            select(EntityObservation.entity_id, ObservationRow)
            .join(ObservationRow, ObservationRow.id == EntityObservation.observation_id)
            .where(
                EntityObservation.entity_type == entity_type,
                EntityObservation.entity_id.in_(list(ids)),
            )
        ):
            found[eid].append(row)
        for eid, rows in found.items():
            self._row_cache[(entity_type, eid)] = _ordered(rows)

    def _prefetch_services(self, services: Sequence[Service]) -> None:
        """Bir parça servisin gözlemleri, uç noktaları, teknolojileri ve çözümleri."""
        sids = [s.id for s in services]
        self._prefetch_rows("service", sids)
        eps: dict[str, list[Endpoint]] = {i: [] for i in sids}
        for ep in self.s.scalars(select(Endpoint).where(Endpoint.service_id.in_(sids))):
            eps[ep.service_id or ""].append(ep)
        self._eps.update(eps)
        ep_ids = [e.id for group in eps.values() for e in group]
        techs: dict[str, list[Technology]] = {i: [] for i in ep_ids}
        for j in range(0, len(ep_ids), 500):
            for t in self.s.scalars(
                select(Technology).where(Technology.endpoint_id.in_(ep_ids[j : j + 500]))
            ):
                techs[t.endpoint_id].append(t)
        self._techs.update(techs)
        tech_ids = [t.id for group in techs.values() for t in group]
        for j in range(0, len(tech_ids), 500):
            self._prefetch_rows("technology", tech_ids[j : j + 500])
        res: dict[tuple[str, str], dict[str, str]] = {("service", i): {} for i in sids}
        for r in self.s.scalars(
            select(AttributeResolution).where(
                AttributeResolution.entity_type == "service",
                AttributeResolution.entity_id.in_(sids),
            )
        ):
            res[("service", r.entity_id)][r.attribute] = r.value
        self._res.update(res)

    def _scan(self, scan_id: str) -> str | None:
        if scan_id not in self._scans:
            scan = self.s.get(Scan, scan_id)
            self._scans[scan_id] = scan.short_id if scan else "?"
        return self._scans[scan_id]

    def _claim(self, attribute: str, value: object, row: ObservationRow) -> Claim:
        return Claim(
            attribute=attribute,
            value=str(value),
            tool=tool_of(row.parser_id),
            observation_id=row.id,
            observed_at=_aware(row.observed_at) or _aware(row.created_at),
            scan=self._scan(row.scan_id),
            locator=row.locator,
        )

    def resolution(self, entity_type: str, entity_id: str, attribute: str) -> str | None:
        cached = self._res.get((entity_type, entity_id))
        if cached is not None:
            return cached.get(attribute)
        r = self.s.scalar(
            select(AttributeResolution).where(
                AttributeResolution.entity_type == entity_type,
                AttributeResolution.entity_id == entity_id,
                AttributeResolution.attribute == attribute,
            )
        )
        return r.value if r else None

    # ------------------------------------------------------------------ servis
    def service_claims(self, svc: Service) -> tuple[dict[str, list[Claim]], dict[str, str]]:
        """(nitelik → iddialar, sürüm iddiası gözlem kimliği → aynı kaynağın ürün anahtarı)"""
        claims: dict[str, list[Claim]] = defaultdict(list)
        version_product: dict[str, str] = {}
        for row in self._rows("service", svc.id):
            a = row.attributes
            if row.type == OBS_SERVICE:
                if a.get("state"):
                    claims["service.state"].append(self._claim("service.state", a["state"], row))
                if a.get("product"):
                    claims["service.product"].append(
                        self._claim("service.product", a["product"], row)
                    )
                    if a.get("version"):
                        c = self._claim("service.version", a["version"], row)
                        claims["service.version"].append(c)
                        version_product[c.observation_id] = value_key(
                            "service.product", a["product"]
                        )
            elif row.type == OBS_ENDPOINT:
                # Bir HTTP yanıtı portun açık olduğunun doğrudan kanıtıdır
                claims["service.state"].append(self._claim("service.state", "open", row))
        endpoints = self._eps.get(svc.id)
        if endpoints is None:
            endpoints = list(self.s.scalars(select(Endpoint).where(Endpoint.service_id == svc.id)))
        for ep in endpoints:
            techs = self._techs.get(ep.id)
            if techs is None:
                techs = list(
                    self.s.scalars(select(Technology).where(Technology.endpoint_id == ep.id))
                )
            for tech in techs:
                if tech.name not in WEB_SERVER_TECHNOLOGIES and tech.category != "web-server":
                    continue
                for row in self._rows("technology", tech.id):
                    if row.type != OBS_TECHNOLOGY:
                        continue
                    a = row.attributes
                    shown = a.get("raw_name") or a.get("name") or tech.name
                    claims["service.product"].append(self._claim("service.product", shown, row))
                    if a.get("version"):
                        c = self._claim("service.version", a["version"], row)
                        claims["service.version"].append(c)
                        version_product[c.observation_id] = tech.name
        return claims, version_product

    def service_views(self, svc: Service) -> dict[str, AttributeView]:
        claims, version_product = self.service_claims(svc)
        views: dict[str, AttributeView] = {}
        for attr in ("service.state", "service.product"):
            views[attr] = decide(
                attr,
                claims.get(attr, []),
                self.rules.get(attr),
                self.resolution("service", svc.id, attr),
            )
        product = views["service.product"].primary
        # Sürümler yalnızca öncelikli ürünü raporlayan kaynaklar arasında karşılaştırılır
        versions = [
            c
            for c in claims.get("service.version", [])
            if product is None or version_product.get(c.observation_id) == product.key
        ]
        views["service.version"] = decide(
            "service.version",
            versions,
            self.rules.get("service.version"),
            self.resolution("service", svc.id, "service.version"),
        )
        return views

    # ------------------------------------------------------------------ yenileme
    def _each(
        self,
        model: type[_T],
        ids: Collection[str] | None,
        prefetch: Callable[[list[_T]], None],
    ) -> Iterator[_T]:
        """Kayıtlar 500'lük parçalar hâlinde; her parça için ilgili veriler önceden yüklenir,
        parça bitince önbellek boşaltılır (bellek kayıt sayısıyla büyümez)."""
        items = list(self.s.scalars(select(model.id))) if ids is None else sorted(ids)
        for i in range(0, len(items), 500):  # SQLite değişken sınırı
            chunk = list(self.s.scalars(select(model).where(model.id.in_(items[i : i + 500]))))
            prefetch(chunk)
            yield from chunk
            self._row_cache.clear()
            self._eps.clear()
            self._techs.clear()
            self._res.clear()

    def refresh(
        self,
        services: Collection[str] | None = None,
        technologies: Collection[str] | None = None,
    ) -> dict[str, int]:
        """Çelişki işaretleri ve gösterilen değerler (güvenilirlik tablosu).

        ``services``/``technologies`` verilmezse hepsi (tam yeniden değerlendirme); verilirse
        yalnızca o kayıtlar (artımlı: bir taramanın gözlemlerinin dokunduğu kayıtlar). Bir
        kaydın sonucu yalnızca kendi gözlemlerine ve çözümlerine bağlıdır."""
        stats = {"services_with_conflicts": 0, "technologies_reprioritized": 0}
        for svc in self._each(Service, services, self._prefetch_services):
            views = self.service_views(svc)
            svc.conflicts = sorted(v.short_name for v in views.values() if v.conflict)
            if svc.conflicts:
                stats["services_with_conflicts"] += 1
            for attr, column in (
                ("service.state", "state"),
                ("service.product", "product"),
                ("service.version", "version"),
            ):
                primary = views[attr].primary
                if primary is not None:
                    setattr(svc, column, primary.value)
        rule = self.rules.get("technology.version")
        for tech in self._each(
            Technology,
            technologies,
            lambda chunk: self._prefetch_rows("technology", [t.id for t in chunk]),
        ):
            claims = [
                self._claim("technology.version", row.attributes["version"], row)
                for row in self._rows("technology", tech.id)
                if row.type == OBS_TECHNOLOGY and row.attributes.get("version")
            ]
            view = decide("technology.version", claims, rule)
            if view.primary is not None and tech.version != view.primary.value:
                tech.version = view.primary.value
                stats["technologies_reprioritized"] += 1
        return stats


def _ordered(rows: Iterable[ObservationRow]) -> list[ObservationRow]:
    """İddia sırası belirlenimci: gözlem zamanı, kayıt zamanı, kimlik (eşitlikte ilk/son seçimi
    sorgu planına bağlı kalmasın; artımlı ve tam yenileme aynı sırayı görür)."""
    return sorted(
        rows,
        key=lambda r: (_aware(r.observed_at) or _EPOCH, _aware(r.created_at) or _EPOCH, r.id),
    )


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
