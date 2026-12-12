"""``builtin/select``: bir adımın bu çalışmadaki taramalarından türetilen varlıkları seçer.

Güvenlik kuralı (spec 10.5, 11.2): **yalnızca ``in_scope`` varlıklar** döner. Adaylar
(``candidate``), hariç tutulanlar ve kapsam dışı varlıklar hiçbir koşulda bir görevin girdisi
olamaz. Seçim, kaynak adımın **bu çalışmadaki** taramalarının gözlemleriyle sınırlıdır; önceki
taramalardan kalan eski veri girmez.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from orbis.i18n import _
from orbis.storage.tables import (
    Endpoint,
    EntityObservation,
    Host,
    Hostname,
    ObservationRow,
    Scan,
    Service,
    Technology,
)
from orbis.workflow.filters import matches
from orbis.workflow.suggestions import service_url
from orbis.workflow.types import SELECTABLE_FIELDS
from orbis.workflow.validation import normalize_where

IN_SCOPE = "in_scope"


@dataclass(frozen=True)
class SelectedItem:
    key: str  # kararlı öğe anahtarı: servis "ip:tcp/80", endpoint URL …
    fields: dict[str, Any]


def _entity_ids(s: Session, entity: str, scan_short_ids: Sequence[str]) -> set[str]:
    scan_ids = s.scalars(select(Scan.id).where(Scan.short_id.in_(scan_short_ids))).all()
    if not scan_ids:
        return set()
    rows = s.scalars(
        select(EntityObservation.entity_id)
        .join(ObservationRow, ObservationRow.id == EntityObservation.observation_id)
        .where(EntityObservation.entity_type == entity, ObservationRow.scan_id.in_(scan_ids))
    )
    return set(rows)


def select_items(
    s: Session,
    entity: str,
    scan_short_ids: Sequence[str],
    where: dict[str, Any] | None = None,
    name_status: Callable[[str], str] | None = None,
) -> list[SelectedItem]:
    """``name_status``: hostname/URL'si ad olan endpoint'ler için kapsam durumu (sunucu
    kaydı olmayan endpoint'ler). Verilmezse bu tür endpoint'ler seçilmez (güvenli taraf)."""
    if entity not in SELECTABLE_FIELDS:
        raise ValueError(_("seçilemez varlık: {entity}").format(entity=entity))
    cond = normalize_where(where or {})
    ids = _entity_ids(s, entity, scan_short_ids)
    out: list[SelectedItem] = []
    if not ids:
        return out

    if entity == "service":
        for svc in s.scalars(select(Service).where(Service.id.in_(ids))):
            if svc.host.scope_status != IN_SCOPE:
                continue
            record = {
                "ip": svc.host.ip,
                "transport": svc.transport,
                "port": svc.port,
                "state": svc.state,
                "name": svc.name,
                "product": svc.product,
                "version": svc.version,
                "url": service_url(svc, svc.host.ip),
            }
            if matches(record, cond):
                out.append(SelectedItem(f"{svc.host.ip}:{svc.transport}/{svc.port}", record))
    elif entity == "endpoint":
        for ep in s.scalars(select(Endpoint).where(Endpoint.id.in_(ids))):
            if not _endpoint_in_scope(ep, name_status):
                continue
            record = {
                "url": ep.url,
                "path": ep.path,
                "status_code": ep.status_code,
                "content_length": ep.content_length,
                "title": ep.title,
                "scheme": ep.scheme,
            }
            if matches(record, cond):
                out.append(SelectedItem(ep.url, record))
    elif entity == "technology":
        for tech in s.scalars(select(Technology).where(Technology.id.in_(ids))):
            if not _endpoint_in_scope(tech.endpoint, name_status):
                continue
            record = {
                "url": tech.endpoint.url,
                "name": tech.name,
                "version": tech.version,
                "category": tech.category,
            }
            if matches(record, cond):
                out.append(SelectedItem(f"{tech.endpoint.url}#{tech.name}", record))
    elif entity == "host":
        for host in s.scalars(select(Host).where(Host.id.in_(ids))):
            record = {"ip": host.ip, "state": host.state}
            if host.scope_status == IN_SCOPE and matches(record, cond):
                out.append(SelectedItem(host.ip, record))
    else:  # hostname
        for hn in s.scalars(select(Hostname).where(Hostname.id.in_(ids))):
            record = {"name": hn.name, "apex": hn.apex, "wildcard": hn.wildcard}
            if hn.scope_status == IN_SCOPE and matches(record, cond):
                out.append(SelectedItem(hn.name, record))
    return sorted(out, key=lambda i: i.key)


def _endpoint_in_scope(ep: Endpoint, name_status: Callable[[str], str] | None) -> bool:
    if ep.service is not None:
        return ep.service.host.scope_status == IN_SCOPE
    if name_status is None:
        return False
    return name_status(ep.url) == IN_SCOPE
