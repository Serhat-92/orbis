"""Kapsam kural modeli ve ``scope.yaml`` şeması (spec 10.2, 10.6)."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from orbis.core.exceptions import InvalidTargetError, ScopeRuleError
from orbis.core.models.enums import TestType
from orbis.i18n import _
from orbis.normalize import (
    normalize_cidr,
    normalize_hostname,
    normalize_ip,
    normalize_url,
    port_in_target_message,
    split_host_port,
    url_for,
)
from orbis.normalize.port import format_port_ranges, parse_port_spec

SCOPE_FILE_VERSION = 1


class RuleKind(StrEnum):
    DOMAIN = "domain"
    WILDCARD = "wildcard"
    IP = "ip"
    CIDR = "cidr"
    URL = "url"
    PORT = "port"


class RuleAction(StrEnum):
    INCLUDE = "include"
    EXCLUDE = "exclude"


ALL_TESTS: tuple[TestType, ...] = tuple(TestType)


def canonical_rule_value(kind: RuleKind, value: str) -> str:
    if kind in (RuleKind.DOMAIN, RuleKind.IP) and (found := split_host_port(value)):
        host, port = found
        raise ScopeRuleError(
            port_in_target_message(value),
            fix=_(
                "Host ({host}) ve port ({port}) için ayrı kural ekleyin; "
                "tek bir web adresi için URL verin: {url}"
            ).format(host=host, port=port, url=url_for(host, port)),
        )
    try:
        match kind:
            case RuleKind.DOMAIN:
                return normalize_hostname(value)
            case RuleKind.WILDCARD:
                if not value.startswith("*.") or "*" in value[2:]:
                    raise ScopeRuleError(
                        _("Wildcard kuralı '*.alan.adi' biçiminde olmalı: {value!r}").format(
                            value=value
                        )
                    )
                return "*." + normalize_hostname(value[2:])
            case RuleKind.IP:
                return normalize_ip(value)
            case RuleKind.CIDR:
                return normalize_cidr(value)
            case RuleKind.URL:
                return normalize_url(value).key
            case RuleKind.PORT:
                return format_port_ranges(parse_port_spec(value))
    except InvalidTargetError as exc:
        raise ScopeRuleError(exc.what, why=exc.why, fix=exc.fix) from exc
    raise ScopeRuleError(_("Bilinmeyen kural türü: {kind}").format(kind=kind))  # pragma: no cover


class ScopeRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    action: RuleAction
    kind: RuleKind
    value: str
    # Exclude kurallarında test türü anlamsızdır: exclude her test türü için geçerlidir.
    tests: tuple[TestType, ...] = ALL_TESTS
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    note: str = ""

    @model_validator(mode="after")
    def _canonicalize(self) -> ScopeRule:
        canon = canonical_rule_value(self.kind, self.value)
        if canon != self.value:
            object.__setattr__(self, "value", canon)
        if self.valid_from and self.valid_until and self.valid_from > self.valid_until:
            raise ValueError(_("valid_from, valid_until'den sonra olamaz"))
        return self

    @field_validator("tests")
    @classmethod
    def _non_empty(cls, v: tuple[TestType, ...]) -> tuple[TestType, ...]:
        if not v:
            raise ValueError(_("En az bir test türü gerekli"))
        return tuple(dict.fromkeys(v))


class Authorization(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = ""
    reference: str = ""
    valid_until: date | None = None


class ScopeSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    require_resolved_ip_in_scope_for: tuple[TestType, ...] = (TestType.ACTIVE_DISCOVERY,)
    follow_redirects_out_of_scope: bool = False
    max_cidr_v4_without_confirmation: int = Field(default=16, ge=0, le=32)
    max_cidr_v6_without_confirmation: int = Field(default=48, ge=0, le=128)


class ScopeFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = SCOPE_FILE_VERSION
    workspace: str
    authorization: Authorization = Field(default_factory=Authorization)
    rules: list[ScopeRule] = Field(default_factory=list)
    settings: ScopeSettings = Field(default_factory=ScopeSettings)

    @model_validator(mode="after")
    def _unique_ids(self) -> ScopeFile:
        ids = [r.id for r in self.rules]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(_("Yinelenen kural kimlikleri: {v0}").format(v0=sorted(dupes)))
        if self.version != SCOPE_FILE_VERSION:
            raise ValueError(
                _("Desteklenmeyen scope.yaml sürümü: {version}").format(version=self.version)
            )
        return self

    def next_rule_id(self) -> str:
        n = 1
        existing = {r.id for r in self.rules}
        while f"r{n}" in existing:
            n += 1
        return f"r{n}"

    # ------------------------------------------------------------- dosya G/Ç
    @classmethod
    def load(cls, path: Path) -> ScopeFile:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ScopeRuleError(_("scope.yaml okunamadı: {exc}").format(exc=exc)) from exc
        try:
            return cls.model_validate(data)
        except ValueError as exc:
            raise ScopeRuleError(
                _("scope.yaml şema doğrulamasından geçmedi."),
                why=str(exc),
                fix=_("Dosyayı düzeltin veya `orbis scope list` ile mevcut kuralları inceleyin."),
            ) from exc

    def dump(self, path: Path) -> None:
        data = self.model_dump(mode="json", exclude_defaults=False)
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
        tmp.replace(path)
