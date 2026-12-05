"""SQLAlchemy tabloları (spec 7.3). Faz 1: Scan, Evidence, Observation, Coverage,
Host, Service, EntityObservation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from aracim.core.models.ids import new_id, utcnow

SCHEMA_VERSION = 1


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

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scan_id: Mapped[str] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"))
    target_key: Mapped[str] = mapped_column(String(255))
    check: Mapped[str] = mapped_column(String(64))
    domain: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(String(16))  # complete | partial | failed


class ObservationRow(Base):
    __tablename__ = "observations"
    __table_args__ = (Index("ix_obs_subject", "type", "subject_key"),)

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
    first_seen: Mapped[datetime] = _dt()
    last_seen: Mapped[datetime] = _dt()

    host: Mapped[Host] = relationship(back_populates="services")


class EntityObservation(Base):
    __tablename__ = "entity_observations"
    __table_args__ = (Index("ix_eo_entity", "entity_type", "entity_id"),)

    entity_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    observation_id: Mapped[str] = mapped_column(
        ForeignKey("observations.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16))  # creates | supports | contradicts
