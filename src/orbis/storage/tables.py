"""SQLAlchemy tabloları (spec 7.3).

Faz 1: Scan, Evidence, Observation, Coverage, Host, Service, EntityObservation.
Faz 2: Endpoint, Technology, Report; Service.tunnel.
Faz 3: Hostname, HostnameResolution; Service.conflicts, AttributeResolution, EntityAlias;
       Finding, FindingStatusChange.
Faz 4: WorkflowRun, WorkflowTask.
Faz 7: Replay; CorrelationSuggestion (yalnızca yeni tablo, göç 0009); büyük workspace
       dizinleri (yalnızca yeni dizinler, göç 0010).
Şema değişiklikleri yalnızca Alembic göçleriyle yapılır (storage/migrations).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from orbis.core.models.ids import new_id, utcnow

SCHEMA_VERSION = 10


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSON, list[Any]: JSON}


def _dt() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow)


class Meta(Base):
    __tablename__ = "meta"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    short_id: Mapped[str] = mapped_column(String(16), unique=True)
    tool_id: Mapped[str] = mapped_column(String(64))
    adapter_version: Mapped[str] = mapped_column(String(32))
    tool_version: Mapped[str | None] = mapped_column(String(64))
    profile: Mapped[str] = mapped_column(String(32))
    argv: Mapped[list[Any]] = mapped_column(JSON)
    targets: Mapped[list[Any]] = mapped_column(JSON)
    test_type: Mapped[str] = mapped_column(String(32))
    risk: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(32))
    parse_status: Mapped[str] = mapped_column(String(16), default="NOT_STARTED")
    exit_code: Mapped[int | None] = mapped_column(Integer)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(16), default="platform")
    created_at: Mapped[datetime] = _dt()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    evidence: Mapped[list[Evidence]] = relationship(back_populates="scan")


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (Index("ix_evidence_scan", "scan_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scan_id: Mapped[str] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(Text)  # workspace köküne göreli
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    media_type: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(32))

    scan: Mapped[Scan] = relationship(back_populates="evidence")


class Coverage(Base):
    __tablename__ = "coverage"
    __table_args__ = (Index("ix_coverage_scan", "scan_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scan_id: Mapped[str] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    target_key: Mapped[str] = mapped_column(String(255))
    check: Mapped[str] = mapped_column(String(64))
    domain: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(String(16))  # complete | partial | failed


class ObservationRow(Base):
    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_obs_subject", "type", "subject_key"),
        Index("ix_obs_replay", "replay_id"),
        Index("ix_obs_scan", "scan_id", "replay_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scan_id: Mapped[str] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    evidence_id: Mapped[str | None] = mapped_column(ForeignKey("evidence.id"))
    locator: Mapped[str] = mapped_column(Text)
    parser_id: Mapped[str] = mapped_column(String(64))
    type: Mapped[str] = mapped_column(String(32))
    subject_key: Mapped[str] = mapped_column(String(512))
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _dt()
    # Replay (Faz 7): None → taramanın etkin gözlemi; dolu → bir replay'in ürettiği, envantere
    # girmeyen gözlem (orbis replay apply ile etkinleşir). Etkin gözlem sorguları bunu süzer.
    replay_id: Mapped[str | None] = mapped_column(String(36))


class Replay(Base):
    """Bir taramanın saklanan ham çıktısının yeniden ayrıştırılması (hedefe dokunmadan)."""

    __tablename__ = "replays"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    short_id: Mapped[str] = mapped_column(String(16), unique=True)
    scan_id: Mapped[str] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    parser_id: Mapped[str] = mapped_column(String(64))
    previous_parser_id: Mapped[str | None] = mapped_column(String(64))
    evidence_path: Mapped[str] = mapped_column(Text)
    evidence_sha256: Mapped[str] = mapped_column(String(64))
    parse_status: Mapped[str] = mapped_column(String(16))
    observations: Mapped[int] = mapped_column(Integer)
    warnings: Mapped[list[Any]] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(16), default="ready")  # ready | applied
    created_at: Mapped[datetime] = _dt()
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Host(Base):
    __tablename__ = "hosts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ip: Mapped[str] = mapped_column(String(64), unique=True)
    ip_version: Mapped[int] = mapped_column(Integer)
    state: Mapped[str | None] = mapped_column(String(16))
    hostnames: Mapped[list[Any]] = mapped_column(JSON, default=list)
    scope_status: Mapped[str] = mapped_column(String(16), default="in_scope")
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()
    labels: Mapped[list[Any]] = mapped_column(JSON, default=list)

    services: Mapped[list[Service]] = relationship(back_populates="host")
    resolutions: Mapped[list[HostnameResolution]] = relationship(back_populates="host")


class Hostname(Base):
    """Doğal anahtar: kanonik ad (küçük harf, sondaki nokta yok, IDN → punycode; spec 7.5)."""

    __tablename__ = "hostnames"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(255), unique=True)
    apex: Mapped[str] = mapped_column(String(255), index=True)
    scope_status: Mapped[str] = mapped_column(String(16), default="candidate")
    # Wildcard DNS altında, wildcard IP kümesine çözümlenen ad (aday listesine toplu düşmez)
    wildcard: Mapped[bool] = mapped_column(Boolean, default=False)
    cname_chain: Mapped[list[Any]] = mapped_column(JSON, default=list)
    last_rcode: Mapped[str | None] = mapped_column(String(16))
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    resolutions: Mapped[list[HostnameResolution]] = relationship(back_populates="hostname")


class HostnameResolution(Base):
    """Seviye 2 korelasyon (spec 8.2): bir DNS gözlemi Hostname ile Host'u bağlar.
    Birleştirme değil bağlamadır; kaynaklar EntityObservation ile korunur."""

    __tablename__ = "hostname_resolutions"
    __table_args__ = (UniqueConstraint("hostname_id", "host_id", "record_type"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    hostname_id: Mapped[str] = mapped_column(ForeignKey("hostnames.id", ondelete="CASCADE"))
    host_id: Mapped[str] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"))
    record_type: Mapped[str] = mapped_column(String(8))  # A | AAAA | PTR | HTTP
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    hostname: Mapped[Hostname] = relationship(back_populates="resolutions")
    host: Mapped[Host] = relationship(back_populates="resolutions")


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (UniqueConstraint("host_id", "transport", "port"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    host_id: Mapped[str] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"))
    transport: Mapped[str] = mapped_column(String(8))
    port: Mapped[int] = mapped_column(Integer)
    state: Mapped[str | None] = mapped_column(String(16))
    name: Mapped[str | None] = mapped_column(String(64))
    product: Mapped[str | None] = mapped_column(String(255))
    version: Mapped[str | None] = mapped_column(String(255))
    extra: Mapped[str | None] = mapped_column(Text)
    tunnel: Mapped[str | None] = mapped_column(String(16))
    # Çelişkili nitelik adları (spec 8.4), ör. ["product"]; ayrıntı gözlemlerden hesaplanır
    conflicts: Mapped[list[Any]] = mapped_column(JSON, default=list)
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    host: Mapped[Host] = relationship(back_populates="services")
    endpoints: Mapped[list[Endpoint]] = relationship(back_populates="service")


class Endpoint(Base):
    """Doğal anahtar: normalize edilmiş URL (şema, host, port, yol; sorgu dizesi hariç)."""

    __tablename__ = "endpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    url: Mapped[str] = mapped_column(String(2048), unique=True)
    service_id: Mapped[str | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), index=True
    )
    vhost: Mapped[str] = mapped_column(String(255))
    scheme: Mapped[str] = mapped_column(String(8))
    port: Mapped[int] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int | None] = mapped_column(Integer)
    content_length: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(Text)
    redirect_to: Mapped[str | None] = mapped_column(Text)
    params: Mapped[list[Any]] = mapped_column(JSON, default=list)
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    service: Mapped[Service | None] = relationship(back_populates="endpoints")
    technologies: Mapped[list[Technology]] = relationship(back_populates="endpoint")


class Technology(Base):
    __tablename__ = "technologies"
    __table_args__ = (UniqueConstraint("endpoint_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    endpoint_id: Mapped[str] = mapped_column(ForeignKey("endpoints.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(128))
    version: Mapped[str | None] = mapped_column(String(64))
    category: Mapped[str | None] = mapped_column(String(64))
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    endpoint: Mapped[Endpoint] = relationship(back_populates="technologies")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    format: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(Text)  # workspace köküne göreli
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = _dt()
    filters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class EntityObservation(Base):
    __tablename__ = "entity_observations"
    __table_args__ = (
        Index("ix_eo_entity", "entity_type", "entity_id"),
        Index("ix_eo_observation", "observation_id"),
    )

    entity_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("observations.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16))  # creates | supports | contradicts


class AttributeResolution(Base):
    """Kullanıcının bir nitelik çelişkisini çözümü (spec 8.4). Gözlemler silinmez; yalnızca
    gösterimde hangi değerin öncelikli olduğu kaydedilir."""

    __tablename__ = "attribute_resolutions"
    __table_args__ = (UniqueConstraint("entity_type", "entity_id", "attribute"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str] = mapped_column(String(36))
    attribute: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _dt()


class EntityAlias(Base):
    """Birleştirme bağlamadır (spec 8.3): takma ad kaydı kanonik kayda yönlendirir; iki kayıt ve
    tüm gözlem bağlantıları korunur. Ayırma bu satırın silinmesidir."""

    __tablename__ = "entity_aliases"
    __table_args__ = (UniqueConstraint("entity_type", "alias_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    entity_type: Mapped[str] = mapped_column(String(32))  # host | hostname
    alias_id: Mapped[str] = mapped_column(String(36))
    canonical_id: Mapped[str] = mapped_column(String(36), index=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _dt()


class CorrelationSuggestion(Base):
    """Korelasyon Seviye 3 önerisi ve kullanıcı kararı (spec 8.2; Faz 7 dal 5).

    "Bu iki kayıt aynı varlık olabilir": hiçbir zaman kendiliğinden birleştirmez. Kabul, aynı
    işlemde ``entity_aliases`` satırını yazar (``assets merge`` yolu); ret kalıcıdır ve aynı çift
    bir daha önerilmez. Öneriler hiçbir taramanın, workflow'un ya da kapsam kararının girdisi
    değildir. Çift bir kez saklanır (sırasından bağımsız); a/b gösterim sırasındadır.
    """

    __tablename__ = "correlation_suggestions"
    __table_args__ = (UniqueConstraint("entity_type", "a_id", "b_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    short_id: Mapped[str] = mapped_column(String(16), unique=True)  # S-0001
    entity_type: Mapped[str] = mapped_column(String(32))  # host | hostname
    a_id: Mapped[str] = mapped_column(String(36))
    b_id: Mapped[str] = mapped_column(String(36))
    a_value: Mapped[str] = mapped_column(String(512))  # IP ya da ad (öneri anındaki gösterim)
    b_value: Mapped[str] = mapped_column(String(512))
    signals: Mapped[list[Any]] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(16), default="open")  # open | accepted | rejected
    canonical_id: Mapped[str | None] = mapped_column(String(36))  # kabulde kanonik kayıt
    actor: Mapped[str | None] = mapped_column(String(128))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _dt()
    updated_at: Mapped[datetime] = _dt()
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Finding(Base):
    """Bulgu (spec 7.3, 7.6). Doğal anahtar: parmak izi (spec 8.5).

    Kaynak gözlemler ``EntityObservation`` ile bağlanır (ilk gözlem ``creates``, sonrakiler
    ``supports``). Önem derecesi ve başlık kural dosyasından veya araçtan gelir; platform
    kendi önem derecesini uydurmaz.
    """

    __tablename__ = "findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    short_id: Mapped[str] = mapped_column(String(16), unique=True)  # F-0001
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    type: Mapped[str] = mapped_column(String(64))
    source_id: Mapped[str] = mapped_column(String(128))  # kural kimliği / şablon kimliği
    title: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="open")
    location: Mapped[str] = mapped_column(String(2048))  # kanonik konum anahtarı
    host_id: Mapped[str | None] = mapped_column(
        ForeignKey("hosts.id", ondelete="SET NULL"), index=True
    )
    service_id: Mapped[str | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), index=True
    )
    endpoint_id: Mapped[str | None] = mapped_column(
        ForeignKey("endpoints.id", ondelete="SET NULL"), index=True
    )
    description: Mapped[str] = mapped_column(Text, default="")
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    changes: Mapped[list[FindingStatusChange]] = relationship(
        back_populates="finding", order_by="FindingStatusChange.created_at"
    )


class FindingStatusChange(Base):
    """Durum değişiklikleri kullanıcı eylemidir: kim, ne zaman, hangi notla (spec 7.6)."""

    __tablename__ = "finding_status_changes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    finding_id: Mapped[str] = mapped_column(
        ForeignKey("findings.id", ondelete="CASCADE"), index=True
    )
    old_status: Mapped[str] = mapped_column(String(16))
    new_status: Mapped[str] = mapped_column(String(16))
    actor: Mapped[str] = mapped_column(String(128))
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _dt()

    finding: Mapped[Finding] = relationship(back_populates="changes")


class WorkflowRun(Base):
    """Bir workflow çalıştırması (spec 11.7). Durumun tek doğru kaynağı; run dizinindeki
    ``state.json`` yalnızca insan/kurtarma için aynadır."""

    __tablename__ = "workflow_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    short_id: Mapped[str] = mapped_column(String(16), unique=True)  # R-0001
    workflow_id: Mapped[str] = mapped_column(String(64))
    workflow_version: Mapped[int] = mapped_column(Integer)
    workflow_sha256: Mapped[str] = mapped_column(String(64))  # çalışma anındaki kopyanın özeti
    source_path: Mapped[str] = mapped_column(Text)  # kullanıcının verdiği dosya (bilgi amaçlı)
    inputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = _dt()
    updated_at: Mapped[datetime] = _dt()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    tasks: Mapped[list[WorkflowTask]] = relationship(
        back_populates="run", order_by="WorkflowTask.created_at", cascade="all, delete-orphan"
    )


class WorkflowTask(Base):
    """Bir adımın bir öğe için görevi. ``for_each`` yoksa ``item_key`` boştur."""

    __tablename__ = "workflow_tasks"
    __table_args__ = (UniqueConstraint("run_id", "step_id", "item_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True
    )
    step_id: Mapped[str] = mapped_column(String(64))
    item_key: Mapped[str] = mapped_column(String(2048), default="")
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    scan_short_id: Mapped[str | None] = mapped_column(String(16))  # son denemenin taraması
    reason: Mapped[str] = mapped_column(Text, default="")
    # Faz 4 yürütücü (göç 0007)
    item: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # for_each öğesi
    output: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # adım çıktısı
    preview: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # onaylanan önizleme
    approved_via: Mapped[str | None] = mapped_column(String(32))
    pgid: Mapped[int | None] = mapped_column(Integer)  # çalışan aracın süreç grubu
    created_at: Mapped[datetime] = _dt()
    updated_at: Mapped[datetime] = _dt()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    run: Mapped[WorkflowRun] = relationship(back_populates="tasks")
