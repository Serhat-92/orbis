"""Servis nitelikleri için kaynak iddialarını toplar ve çelişkileri işler (spec 8.4)."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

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

    # ------------------------------------------------------------------ yardımcılar
    def _rows(self, entity_type: str, entity_id: str) -> list[ObservationRow]:
        return list(
            self.s.scalars(
                select(ObservationRow)
                .join(EntityObservation, EntityObservation.observation_id == ObservationRow.id)
                .where(
                    EntityObservation.entity_type == entity_type,
                    EntityObservation.entity_id == entity_id,
                )
            )
        )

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
        endpoints = self.s.scalars(select(Endpoint).where(Endpoint.service_id == svc.id)).all()
        for ep in endpoints:
            for tech in self.s.scalars(select(Technology).where(Technology.endpoint_id == ep.id)):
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
    def refresh(self) -> dict[str, int]:
        """Tüm servisler: çelişki işaretleri ve gösterilen değerler (güvenilirlik tablosu)."""
        stats = {"services_with_conflicts": 0, "technologies_reprioritized": 0}
        for svc in self.s.scalars(select(Service)):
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
        for tech in self.s.scalars(select(Technology)):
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
