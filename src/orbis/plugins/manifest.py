"""Plugin manifest şeması (spec 6.5, Ek C)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from orbis import PLUGIN_API
from orbis.core.exceptions import ManifestError
from orbis.core.models.enums import Risk, TestType, Trust
from orbis.i18n import _

TargetKindName = Literal["ip", "cidr", "hostname", "url"]
ALL_TARGET_KINDS: tuple[TargetKindName, ...] = ("ip", "cidr", "hostname", "url")
FORBIDDEN_PROFILE_FLAGS = frozenset({"-oN", "-oX", "-oG", "-oA", "-oS", "-iL", "-iR", "-o"})


class ToolSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executable: str = Field(pattern=r"^[A-Za-z0-9._-]+$")  # yol değil, yalnızca ad
    version_command: list[str]
    version_regex: str
    supported_versions: str
    install_hints: dict[str, str] = Field(default_factory=dict)

    @field_validator("version_regex")
    @classmethod
    def _compiles(cls, v: str) -> str:
        try:
            pat = re.compile(v)
        except re.error as exc:
            raise ValueError(_("Geçersiz version_regex: {exc}").format(exc=exc)) from exc
        if pat.groups < 1:
            raise ValueError(_("version_regex bir yakalama grubu içermeli"))
        return v


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    args: list[str]
    risk: Risk
    description: str = ""

    @field_validator("args")
    @classmethod
    def no_output_or_input_flags(cls, v: list[str]) -> list[str]:
        # Çıktı ve girdi dosyası bayrakları profilde değil, adaptör tarafından eklenir.
        bad = FORBIDDEN_PROFILE_FLAGS.intersection(v)
        if bad:
            raise ValueError(_("Profilde izin verilmeyen bayrak: {v0}").format(v0=sorted(bad)))
        return v


class OutputSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: str | None = None
    argv_template: list[str]
    parser: str = Field(pattern=r"^[a-z0-9_]+(@[0-9]+)?$")


class CoverageRule(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    check: str
    source: str | None = Field(default=None, alias="from")
    when_arg: str | None = None


class ExecutionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_timeout: int = Field(gt=0)
    max_timeout: int | None = Field(default=None, gt=0)
    transient_exit_codes: list[int] = Field(default_factory=list)


class KnowledgeRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_doc: str
    params_dir: str


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str
    version: str
    plugin_api: str
    description: str = ""
    homepage: str | None = None
    license_note: str = ""
    tool: ToolSpec
    consumes: list[str]
    produces: list[str]
    capabilities: list[str]
    scope_test_type: TestType
    risk: Risk
    profiles: dict[str, Profile]
    param_risk_overrides: dict[str, Risk] = Field(default_factory=dict)
    requires_root_for: list[str] = Field(default_factory=list)
    output: dict[str, OutputSpec]
    coverage: list[CoverageRule] = Field(default_factory=list)
    execution: ExecutionSpec
    knowledge: KnowledgeRef | None = None
    trust: Trust = Trust.COMMUNITY
    # Faz 2 eklemeleri
    target_kinds: list[TargetKindName] = Field(default_factory=lambda: list(ALL_TARGET_KINDS))
    max_targets: int | None = Field(default=None, gt=0)
    requires_wordlist: bool = False
    forbidden_raw_flags: list[str] = Field(default_factory=list)
    structured_output: bool = True  # False → metin parser (text-fallback), doctor uyarır
    # getopt: kısa bayrak değeri bitişik olabilir (-oX/x); exact: yalnızca tam/"=" eşleşme
    raw_flag_style: Literal["getopt", "exact"] = "getopt"
    # False: araç hedefin kendisine paket göndermez (ör. DNSx yalnızca çözücüye sorar);
    # kapsamda port kuralları ve çözümlenen IP kontrolü uygulanmaz (spec 10.4).
    contacts_target: bool = True
    # True: hostname hedefleri kapsam kontrolünde doğrulanan IP'lerle değiştirilir (IP sabitleme,
    # spec 10.4): kontrol edilen ile kullanılan adres arasındaki TOCTOU farkını kapatır.
    pin_resolved_ips: bool = False

    @field_validator("profiles")
    @classmethod
    def standard_profile_required(cls, v: dict[str, Profile]) -> dict[str, Profile]:
        if "standard" not in v:
            raise ValueError(_("Her adaptör en az 'standard' profilini tanımlamalıdır."))
        return v

    @field_validator("output")
    @classmethod
    def primary_output_required(cls, v: dict[str, OutputSpec]) -> dict[str, OutputSpec]:
        if "primary" not in v:
            raise ValueError(_("Manifest bir 'primary' çıktı tanımlamalıdır."))
        return v

    @field_validator("plugin_api")
    @classmethod
    def compatible_api(cls, v: str) -> str:
        if v != PLUGIN_API:
            raise ValueError(
                _("Uyumsuz plugin_api: {v!r} (platform plugin API sürümü {PLUGIN_API!r})").format(
                    v=v, PLUGIN_API=PLUGIN_API
                )
            )
        return v


def load_manifest(path: Path) -> Manifest:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return Manifest.model_validate(data)
    except (OSError, yaml.YAMLError) as exc:
        raise ManifestError(
            _("Manifest okunamadı: {path}").format(path=path), why=str(exc)
        ) from exc
    except ValidationError as exc:
        raise ManifestError(_("Manifest geçersiz: {path}").format(path=path), why=str(exc)) from exc


def version_satisfies(version: str, spec: str) -> bool:
    """Basit sürüm belirteci: ``">=7.90,<8"``. Sürümler sayısal bileşenlerle karşılaştırılır."""

    def parse(v: str) -> tuple[int, ...]:
        nums = re.findall(r"\d+", v)
        return tuple(int(n) for n in nums) if nums else (0,)

    def cmp(a: tuple[int, ...], b: tuple[int, ...]) -> int:
        n = max(len(a), len(b))
        a2, b2 = a + (0,) * (n - len(a)), b + (0,) * (n - len(b))
        return (a2 > b2) - (a2 < b2)

    v = parse(version)
    for clause in (c.strip() for c in spec.split(",") if c.strip()):
        m = re.match(r"^(>=|<=|==|!=|>|<)\s*(.+)$", clause)
        if not m:
            raise ManifestError(_("Geçersiz sürüm belirteci: {clause!r}").format(clause=clause))
        op, ref = m.group(1), parse(m.group(2))
        c = cmp(v, ref)
        ok = {
            ">=": c >= 0,
            "<=": c <= 0,
            "==": c == 0,
            "!=": c != 0,
            ">": c > 0,
            "<": c < 0,
        }[op]
        if not ok:
            return False
    return True
