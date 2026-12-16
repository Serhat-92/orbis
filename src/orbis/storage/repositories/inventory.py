"""Türetilmiş envanter: gözlemlerden Host ve Service üretimi (Faz 1, deterministik).

Faz 1 kuralı: aynı IP = aynı Host; aynı (host, transport, port) = aynı Service.
Ürün/sürüm alanları en son gözlemle güncellenir; çelişki yönetimi Faz 3'tedir.
Türetilmiş tablolar önbellek gibidir; gözlemlerden yeniden oluşturulabilir.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from orbis.core.models.ids import utcnow
from orbis.core.models.observation import (
    OBS_DNS,
    OBS_ENDPOINT,
    OBS_HOST,
    OBS_HOSTNAME,
    OBS_SERVICE,
    OBS_TECHNOLOGY,
)
from orbis.normalize.hostname import apex_of
from orbis.storage.tables import (
    Endpoint,
    EntityAlias,
    EntityObservation,
    Host,
    Hostname,
    HostnameResolution,
    ObservationRow,
    Service,
    Technology,
)

OPEN_STATES = frozenset({"open", "open|filtered"})


class InventoryRepository:
    def __init__(self, session: Session) -> None:
        self.s = session

    # ------------------------------------------------------------- türetme
    def derive_from(self, rows: Sequence[ObservationRow]) -> dict[str, int]:
        stats = dict.fromkeys(
            (
                "hosts_created",
                "hosts_updated",
                "services_created",
                "services_updated",
                "endpoints_created",
                "endpoints_updated",
                "technologies_created",
                "technologies_updated",
                "hostnames_created",
                "hostnames_updated",
                "resolutions_created",
            ),
            0,
        )
        for row in rows:
            if row.type == OBS_HOST:
                self._host_from(row, stats)
        for row in rows:
            if row.type == OBS_SERVICE and row.attributes.get("state") in OPEN_STATES:
                self._service_from(row, stats)
        for row in rows:
            if row.type == OBS_ENDPOINT:
                self._endpoint_from(row, stats)
        for row in rows:
            if row.type == OBS_SERVICE and row.attributes.get("state") not in OPEN_STATES:
                self._closed_service_evidence(row)
        for row in rows:
            if row.type == OBS_TECHNOLOGY:
                self._technology_from(row, stats)
        for row in rows:
            if row.type == OBS_DNS and not row.attributes.get("probe"):
                self._dns_from(row, stats)
            elif row.type == OBS_HOSTNAME:
                self._hostname_from(row, stats)
        return stats

    # ------------------------------------------------- seviye 2 korelasyon (spec 8.2)
    def _hostname(self, name: str, seen: datetime, stats: dict[str, int]) -> Hostname:
        hn = self.s.scalar(select(Hostname).where(Hostname.name == name))
        if hn is None:
            hn = Hostname(
                name=name,
                apex=apex_of(name),
                first_seen=seen,
                last_seen=seen,
                cname_chain=[],
                wildcard=False,
            )
            self.s.add(hn)
            self.s.flush()
            stats["hostnames_created"] += 1
        else:
            hn.first_seen = min(_aware(hn.first_seen), seen)
            hn.last_seen = max(_aware(hn.last_seen), seen)
            stats["hostnames_updated"] += 1
        return hn

    def resolve_link(
        self,
        hostname: Hostname,
        ip: str,
        record_type: str,
        row: ObservationRow,
        stats: dict[str, int],
    ) -> Host:
        """Hostname → Host bağlantısı. Birleştirme değildir; iki kayıt ayrı kalır."""
        seen = self._seen(row)
        host = self._host(ip, 6 if ":" in ip else 4, seen, stats)
        link = self.s.scalar(
            select(HostnameResolution).where(
                HostnameResolution.hostname_id == hostname.id,
                HostnameResolution.host_id == host.id,
                HostnameResolution.record_type == record_type,
            )
        )
        if link is None:
            self.s.add(
                HostnameResolution(
                    hostname_id=hostname.id,
                    host_id=host.id,
                    record_type=record_type,
                    first_seen=seen,
                    last_seen=seen,
                )
            )
            stats["resolutions_created"] += 1
        else:
            link.last_seen = max(_aware(link.last_seen), seen)
        if hostname.name not in (host.hostnames or []):
            host.hostnames = [*(host.hostnames or []), hostname.name]
        self._link("host", host.id, row.id, role="supports")
        return host

    def _dns_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        hn = self._hostname(a["name"], self._seen(row), stats)
        hn.last_rcode = a.get("rcode")
        hn.cname_chain = list(a.get("cname") or [])
        hn.wildcard = bool(a.get("wildcard"))
        self._link("hostname", hn.id, row.id)
        if hn.wildcard:
            return  # wildcard yanıtı gerçek bir host kanıtı değildir: Host oluşturulmaz
        for ip in a.get("a") or []:
            self.resolve_link(hn, ip, "A", row, stats)
        for ip in a.get("aaaa") or []:
            self.resolve_link(hn, ip, "AAAA", row, stats)

    def _hostname_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        """Ad gözlemi. IP'li (Nmap PTR/kullanıcı adı) → Hostname + çözümleme bağlantısı;
        IP'siz (pasif kaynaklar, ör. Subfinder) → yalnızca Hostname. Kapsam durumu
        ``recompute_scope``'ta belirlenir: kurallarca tanımlı değilse ad bir **aday**dır ve
        öneri motorunun ya da taramaların girdisi olamaz (spec 10.5)."""
        a = row.attributes
        ip = a.get("ip")
        hn = self._hostname(row.subject_key, self._seen(row), stats)
        self._link("hostname", hn.id, row.id)
        if not ip:
            return
        record = "PTR" if a.get("record_type") == "PTR" else "USER"
        self.resolve_link(hn, ip, record, row, stats)

    def _seen(self, row: ObservationRow) -> datetime:
        # Veritabanından okunan satırda saat dilimi yoktur (SQLite); replay apply böyle satırları
        # türetir. Karşılaştırmalar açık UTC ile yapılır.
        return _aware(row.observed_at) if row.observed_at else utcnow()

    def _host(self, ip: str, version: int, seen: datetime, stats: dict[str, int]) -> Host:
        host = self.s.scalar(select(Host).where(Host.ip == ip))
        if host is None:
            host = Host(ip=ip, ip_version=version, first_seen=seen, last_seen=seen, hostnames=[])
            self.s.add(host)
            self.s.flush()
            stats["hosts_created"] += 1
        else:
            host.first_seen = min(_aware(host.first_seen), seen)
            host.last_seen = max(_aware(host.last_seen), seen)
            stats["hosts_updated"] += 1
        return host

    def _host_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        if a.get("state") not in (None, "up"):
            return
        host = self._host(a["ip"], int(a.get("ip_version", 4)), self._seen(row), stats)
        host.state = a.get("state")
        names = list(dict.fromkeys([*(host.hostnames or []), *a.get("hostnames", [])]))
        host.hostnames = names
        self._link("host", host.id, row.id)

    def _service_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        seen = self._seen(row)
        host = self._host(a["ip"], 6 if ":" in a["ip"] else 4, seen, stats)
        svc = self.s.scalar(
            select(Service).where(
                Service.host_id == host.id,
                Service.transport == a["transport"],
                Service.port == a["port"],
            )
        )
        if svc is None:
            svc = Service(
                host_id=host.id,
                transport=a["transport"],
                port=a["port"],
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(svc)
            self.s.flush()
            stats["services_created"] += 1
        else:
            svc.first_seen = min(_aware(svc.first_seen), seen)
            svc.last_seen = max(_aware(svc.last_seen), seen)
            stats["services_updated"] += 1
        svc.state = a.get("state")
        for field in ("name", "product", "version"):
            if a.get(field):
                setattr(svc, field, a[field])
        if a.get("extrainfo"):
            svc.extra = a["extrainfo"]
        if a.get("tunnel"):
            svc.tunnel = a["tunnel"]
        self._link("service", svc.id, row.id)

    def _closed_service_evidence(self, row: ObservationRow) -> None:
        """Kapalı/filtreli gözlem servis yaratmaz; var olan servise kanıt olarak bağlanır."""
        a = row.attributes
        host = self.s.scalar(select(Host).where(Host.ip == a.get("ip")))
        if host is None:
            return
        svc = self.s.scalar(
            select(Service).where(
                Service.host_id == host.id,
                Service.transport == a.get("transport"),
                Service.port == a.get("port"),
            )
        )
        if svc is not None:
            self._link("service", svc.id, row.id, role="supports")

    def _web_service(
        self,
        host_value: str,
        ip: str | None,
        port: int,
        scheme: str,
        row: ObservationRow,
        stats: dict[str, int],
    ) -> Service | None:
        """Bir HTTP yanıtı, o host:port üzerinde açık bir TCP servisi olduğunu kanıtlar."""
        addr = ip if ip else (host_value if _is_ip(host_value) else None)
        host: Host | None
        if addr is not None:
            host = self._host(addr, 6 if ":" in addr else 4, self._seen(row), stats)
            if not _is_ip(host_value):
                # HTTP yanıtı ad → IP ilişkisini gösterir (httpx "a" kaydı): seviye 2 bağlantı
                hn = self._hostname(host_value, self._seen(row), stats)
                self._link("hostname", hn.id, row.id, role="supports")
                self.resolve_link(hn, addr, "HTTP", row, stats)
        else:
            host = next(
                (h for h in self.s.scalars(select(Host)) if host_value in (h.hostnames or [])),
                None,
            )
        if host is None:
            return None
        svc = self.s.scalar(
            select(Service).where(
                Service.host_id == host.id, Service.transport == "tcp", Service.port == port
            )
        )
        seen = self._seen(row)
        if svc is None:
            svc = Service(
                host_id=host.id,
                transport="tcp",
                port=port,
                state="open",
                name="https" if scheme == "https" else "http",
                tunnel="ssl" if scheme == "https" else None,
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(svc)
            self.s.flush()
            stats["services_created"] += 1
        else:
            svc.last_seen = max(_aware(svc.last_seen), seen)
        self._link("service", svc.id, row.id, role="supports")
        return svc

    def _endpoint_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        seen = self._seen(row)
        svc = self._web_service(a["host"], a.get("ip"), int(a["port"]), a["scheme"], row, stats)
        ep = self.s.scalar(select(Endpoint).where(Endpoint.url == a["url"]))
        if ep is None:
            ep = Endpoint(
                url=a["url"],
                vhost=a["host"],
                scheme=a["scheme"],
                port=int(a["port"]),
                path=a["path"],
                params=[],
                first_seen=seen,
                last_seen=seen,
            )
            self.s.add(ep)
            self.s.flush()
            stats["endpoints_created"] += 1
        else:
            ep.first_seen = min(_aware(ep.first_seen), seen)
            ep.last_seen = max(_aware(ep.last_seen), seen)
            stats["endpoints_updated"] += 1
        if svc is not None:
            ep.service_id = svc.id
        for field in ("status_code", "content_length", "title", "redirect_to"):
            if a.get(field) is not None:
                setattr(ep, field, a[field])
        if a.get("params"):
            ep.params = sorted(set(ep.params or []) | set(a["params"]))
        self._link("endpoint", ep.id, row.id)

    def _technology_from(self, row: ObservationRow, stats: dict[str, int]) -> None:
        a = row.attributes
        ep = self.s.scalar(select(Endpoint).where(Endpoint.url == a["url"]))
        if ep is None:
            return
        seen = self._seen(row)
        tech = self.s.scalar(
            select(Technology).where(Technology.endpoint_id == ep.id, Technology.name == a["name"])
        )
        if tech is None:
            tech = Technology(endpoint_id=ep.id, name=a["name"], first_seen=seen, last_seen=seen)
            self.s.add(tech)
            self.s.flush()
            stats["technologies_created"] += 1
        else:
            tech.last_seen = max(_aware(tech.last_seen), seen)
            stats["technologies_updated"] += 1
        if a.get("version"):
            tech.version = a["version"]
        if a.get("category"):
            tech.category = a["category"]
        self._link("technology", tech.id, row.id)

    def _link(self, entity_type: str, entity_id: str, obs_id: str, role: str = "creates") -> None:
        exists = self.s.get(EntityObservation, (entity_type, entity_id, obs_id))
        if exists is None:
            self.s.add(
                EntityObservation(
                    entity_type=entity_type, entity_id=entity_id, observation_id=obs_id, role=role
                )
            )

    # ------------------------------------------------------------- sorgular
    def hosts(self) -> Sequence[Host]:
        return self.s.scalars(
            select(Host).options(selectinload(Host.services)).order_by(Host.ip)
        ).all()

    def host_aliases(self) -> tuple[dict[str, str], dict[str, list[str]]]:
        """Birleştirmeler (spec 8.3): (takma ad IP → kanonik IP, kanonik IP → takma ad IP'leri)."""
        ips: dict[str, str] = {hid: ip for hid, ip in self.s.execute(select(Host.id, Host.ip))}
        merged_into: dict[str, str] = {}
        aliases: dict[str, list[str]] = {}
        for row in self.s.scalars(select(EntityAlias).where(EntityAlias.entity_type == "host")):
            alias, canon = ips.get(row.alias_id), ips.get(row.canonical_id)
            if alias and canon:
                merged_into[alias] = canon
                aliases.setdefault(canon, []).append(alias)
        return merged_into, {k: sorted(v) for k, v in aliases.items()}

    def host(self, ip: str) -> Host | None:
        return self.s.scalar(select(Host).options(selectinload(Host.services)).where(Host.ip == ip))

    def services(self) -> Sequence[Service]:
        return self.s.scalars(
            select(Service)
            .join(Service.host)
            .options(selectinload(Service.host))
            # aynı porttaki servisler (farklı host) için belirlenimci sıra
            .order_by(Service.port, Service.transport, Host.ip)
        ).all()

    def hostnames(self) -> Sequence[Hostname]:
        return self.s.scalars(
            select(Hostname)
            .options(selectinload(Hostname.resolutions).selectinload(HostnameResolution.host))
            .order_by(Hostname.name)
        ).all()

    def recompute_scope(
        self,
        status_of: Callable[[str], str],
        new_candidates: list[tuple[str, str]] | None = None,
    ) -> dict[str, int]:
        """Host ve Hostname kapsam durumlarını kurallardan yeniden hesaplar (spec 10.5).

        Wildcard altında kalan ve kapsamda olmayan adlar aday listesine toplu düşmez:
        ``out_of_scope`` olarak işaretlenir. ``new_candidates`` verilirse yeni aday olan kayıtlar
        ``(host|hostname, değer)`` olarak eklenir (``scope.candidate_found`` olayı için).
        """
        counts = {"in_scope": 0, "candidate": 0, "excluded": 0, "out_of_scope": 0}
        for host in self.s.scalars(select(Host)):
            old = host.scope_status
            host.scope_status = status_of(host.ip)
            counts[host.scope_status] += 1
            if new_candidates is not None and host.scope_status == "candidate" != old:
                new_candidates.append(("host", host.ip))
        for hn in self.s.scalars(select(Hostname)):
            status = status_of(hn.name)
            if hn.wildcard and status == "candidate":
                status = "out_of_scope"
            if new_candidates is not None and status == "candidate" != hn.scope_status:
                new_candidates.append(("hostname", hn.name))
            hn.scope_status = status
            counts[status] += 1
        return counts

    def endpoints(self) -> Sequence[Endpoint]:
        return self.s.scalars(
            select(Endpoint)
            .options(selectinload(Endpoint.technologies), selectinload(Endpoint.service))
            .order_by(Endpoint.url)
        ).all()

    def technologies(self) -> Sequence[Technology]:
        return self.s.scalars(
            select(Technology)
            .join(Technology.endpoint)
            .options(selectinload(Technology.endpoint))
            # aynı teknoloji birden çok uç noktada: belirlenimci sıra
            .order_by(Technology.name, Endpoint.url, Technology.version)
        ).all()

    def endpoints_for_service(self, service_id: str) -> Sequence[Endpoint]:
        return self.s.scalars(
            select(Endpoint)
            .options(selectinload(Endpoint.technologies))
            .where(Endpoint.service_id == service_id)
            .order_by(Endpoint.path)
        ).all()

    def sources(self, entity_type: str, entity_id: str) -> Sequence[ObservationRow]:
        return self.s.scalars(
            select(ObservationRow)
            .join(EntityObservation, EntityObservation.observation_id == ObservationRow.id)
            .where(
                EntityObservation.entity_type == entity_type,
                EntityObservation.entity_id == entity_id,
            )
            .order_by(ObservationRow.created_at)
        ).all()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True
