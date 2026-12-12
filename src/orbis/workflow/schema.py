"""Workflow tanım şeması (spec 11.3, Ek D).

Bütün modeller ``extra="forbid"``: yazım hatalı bir alan (ör. ``aprovall``) sessizce yok
sayılmaz, yükleme hatası üretir. Bu modül yalnızca *biçimi* doğrular; adımlar arası
ilişkiler (bağımlılık, döngü, tip, adaptör) ``workflow/validation.py`` içindedir.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from orbis.i18n import _
from orbis.workflow.types import INPUT_TYPES

STEP_ID = r"^[a-z][a-z0-9_]{0,63}$"
WORKFLOW_ID = r"^[a-z0-9][a-z0-9-]{0,63}$"
BUILTINS = ("builtin/select", "builtin/report")
# Yeniden denenebilir nedenler (spec 11.6). Kapsam reddi, kullanıcı reddi ve doğrulama
# hataları ASLA yeniden denenmez; bunlar burada bilinçli olarak yoktur.
RETRYABLE = ("TIMEOUT", "TRANSIENT_EXIT", "NETWORK")
NEVER_RETRY = ("REJECTED", "DECLINED", "VALIDATION")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Input(_Strict):
    type: str
    required: bool = False
    default: str | None = None
    description: str = ""

    @field_validator("type")
    @classmethod
    def _known_type(cls, v: str) -> str:
        if v not in INPUT_TYPES:
            raise ValueError(
                _("bilinmeyen girdi tipi {v!r} (izinli: {v1})").format(
                    v=v, v1=", ".join(sorted(INPUT_TYPES))
                )
            )
        return v

    @model_validator(mode="after")
    def _required_has_no_default(self) -> Input:
        if self.required and self.default is not None:
            raise ValueError(_("zorunlu girdinin varsayılan değeri olamaz"))
        return self


class Retry(_Strict):
    max_attempts: int = Field(default=1, ge=1, le=5)
    on: tuple[str, ...] = ("TIMEOUT",)
    backoff_seconds: int = Field(default=30, ge=0, le=3600)

    @field_validator("on")
    @classmethod
    def _only_transient(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        for reason in v:
            if reason in NEVER_RETRY:
                raise ValueError(
                    _(
                        "{reason} asla yeniden denenmez "
                        "(kapsam/kullanıcı reddi ve doğrulama hataları)"
                    ).format(reason=reason)
                )
            if reason not in RETRYABLE:
                raise ValueError(
                    _("bilinmeyen neden {reason!r} (izinli: {v1})").format(
                        reason=reason, v1=", ".join(RETRYABLE)
                    )
                )
        return v


class When(_Strict):
    """Bildirimsel koşul (spec 11.4). Genel ifade yok."""

    step: str = Field(pattern=STEP_ID)
    status: Literal["completed", "failed", "skipped"] | None = None
    has_results: bool | None = None


class Step(_Strict):
    id: str = Field(pattern=STEP_ID)
    uses: str = Field(min_length=1, max_length=64)
    needs: tuple[str, ...] = ()
    for_each: str | None = Field(default=None, pattern=STEP_ID)
    when: When | None = None
    approval: Literal["auto", "required", "by_risk"] = "by_risk"
    with_: dict[str, Any] = Field(default_factory=dict, alias="with")
    timeout: int | None = Field(default=None, gt=0)
    retry: Retry | None = None
    on_failure: Literal["stop", "continue"] | None = None

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    @field_validator("needs")
    @classmethod
    def _unique_needs(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        if len(set(v)) != len(v):
            raise ValueError(_("needs içinde tekrar eden adım var"))
        return v

    @property
    def is_builtin(self) -> bool:
        return self.uses.startswith("builtin/")


class Settings(_Strict):
    # Bu workflow için global eşzamanlılık sınırını daraltır (genişletemez; spec 11.5)
    max_parallel: int = Field(default=3, ge=1, le=16)
    on_failure: Literal["stop", "continue"] = "continue"


class Workflow(_Strict):
    id: str = Field(pattern=WORKFLOW_ID)
    name: str = Field(min_length=1, max_length=200)
    version: int = Field(ge=1)
    description: str = ""
    min_platform: str | None = Field(default=None, pattern=r"^\d+\.\d+(\.\d+)?$")
    inputs: dict[str, Input] = Field(default_factory=dict)
    settings: Settings = Field(default_factory=Settings)
    steps: tuple[Step, ...] = Field(min_length=1, max_length=100)

    @field_validator("inputs")
    @classmethod
    def _input_names(cls, v: dict[str, Input]) -> dict[str, Input]:
        import re  # noqa: PLC0415

        for name in v:
            if not re.match(STEP_ID, name):
                raise ValueError(
                    _("geçersiz girdi adı {name!r} (küçük harf, rakam, '_')").format(name=name)
                )
        return v

    @field_validator("steps")
    @classmethod
    def _unique_step_ids(cls, v: tuple[Step, ...]) -> tuple[Step, ...]:
        seen: set[str] = set()
        for s in v:
            if s.id in seen:
                raise ValueError(_("adım kimliği tekrar ediyor: {id}").format(id=s.id))
            seen.add(s.id)
        return v

    def step(self, step_id: str) -> Step:
        return next(s for s in self.steps if s.id == step_id)

    def on_failure(self, step: Step) -> str:
        return step.on_failure or self.settings.on_failure
