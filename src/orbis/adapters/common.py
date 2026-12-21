"""Manifest tabanlı adaptörler için ortak yardımcılar.

Alt sınıflar yalnızca araca özgü argv düzenini (``build``) ve kapsama
iddialarını (``coverage``) tanımlar; profil, risk, ham argüman, zaman aşımı
ve açıklama mantığı burada tek yerde tutulur.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import replace
from functools import cached_property
from ipaddress import ip_address
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

from orbis.adapters.base import (
    CommandSpec,
    CoverageClaim,
    ParamExplanation,
    PinPlan,
    ScanRequest,
)
from orbis.core.exceptions import InputError, InvalidProfileError, InvalidTargetError
from orbis.core.models.enums import Risk
from orbis.execution.validation import validate_raw_args, validate_targets
from orbis.i18n import _
from orbis.knowledge.service import KnowledgeService
from orbis.normalize import Target, TargetKind, classify_target, normalize_url
from orbis.plugins.manifest import FORBIDDEN_PROFILE_FLAGS, Manifest, load_manifest
from orbis.scope.evaluator import ScopeDecision

NO_EXPLANATION = "açıklama yok"


class ManifestAdapter:
    id: ClassVar[str]
    manifest_file: ClassVar[Path]
    # IP sabitleme (R13): Host başlığı bayrağı ve (destekleniyorsa) TLS SNI bayrağı.
    # None → bu araç için URL sabitleme yapılmaz.
    host_header_flag: ClassVar[str | None] = None
    sni_flag: ClassVar[str | None] = None
    host_header_template: ClassVar[str] = "Host: {}"

    def __init__(
        self,
        manifest: Manifest | None = None,
        knowledge: KnowledgeService | None = None,
        executable: str | None = None,
    ) -> None:
        self.manifest = manifest or load_manifest(self.manifest_file)
        self._kb = knowledge
        self.executable = executable or self.manifest.tool.executable

    @cached_property
    def kb(self) -> KnowledgeService:
        return self._kb or KnowledgeService()

    # ------------------------------------------------------------ IP sabitleme
    def pin_request(
        self, request: ScanRequest, decisions: Sequence[ScopeDecision]
    ) -> PinPlan | None:
        """URL hedeflerindeki adı, kapsam kontrolünde doğrulanan IP'ye sabitler (R13).

        Yalnızca tek bir ad (ve tek bir köken) varsa ve araç gerekli bayrakları destekliyorsa
        sabitler; aksi hâlde yeniden kontrol (``recheck``) ister. Ad içermeyen istekte None.
        """
        resolved = {d.target: d.resolved_addresses for d in decisions}
        origins: dict[str, list[str]] = {}
        for raw in request.targets:
            parts = urlsplit(raw)
            if not parts.scheme or parts.hostname is None or _is_ip_literal(parts.hostname):
                if classify_target(raw).kind is TargetKind.HOSTNAME:
                    return PinPlan(recheck=tuple(request.targets), reason="ad hedefi (URL değil)")
                continue
            origins.setdefault(f"{parts.scheme}://{parts.netloc}", []).append(raw)
        if not origins:
            return None
        if self.host_header_flag is None:
            return PinPlan(recheck=tuple(request.targets), reason=f"{self.id} Host başlığı almıyor")
        if len(origins) > 1:
            return PinPlan(recheck=tuple(request.targets), reason="birden çok ad/köken")
        ((origin, urls),) = origins.items()
        parts = urlsplit(origin)
        if parts.scheme == "https" and self.sni_flag is None:
            return PinPlan(
                recheck=tuple(request.targets), reason=f"{self.id} TLS SNI ayarlayamıyor"
            )
        addrs = next((resolved[t] for t in request.targets if resolved.get(t)), ())
        if not addrs:
            return PinPlan(recheck=tuple(request.targets), reason="çözümlenen adres yok")
        ip = next((a for a in addrs if ":" not in a), addrs[0])
        host = parts.hostname or ""
        literal = f"[{ip}]" if ":" in ip else ip
        pinned_origin = f"{parts.scheme}://{literal}" + (f":{parts.port}" if parts.port else "")
        new_targets = tuple(
            pinned_origin + t[len(origin) :] if t in urls else t for t in request.targets
        )
        options = dict(request.options)
        options["pin_host_header"] = parts.netloc  # "ad" veya "ad:port" (varsayılan dışı)
        if parts.scheme == "https":
            options["pin_sni"] = host
        return PinPlan(
            request=replace(request, targets=new_targets, options=options),
            url_pins=((pinned_origin, origin),),
        )

    def pin_args(self, request: ScanRequest) -> list[str]:
        """``pin_request`` ile eklenen Host başlığı ve SNI bayrakları (yalnızca platform)."""
        out: list[str] = []
        header = request.options.get("pin_host_header")
        if header and self.host_header_flag:
            out += [self.host_header_flag, self.host_header_template.format(header)]
        sni = request.options.get("pin_sni")
        if sni and self.sni_flag:
            out += [self.sni_flag, str(sni)]
        return out

    # ------------------------------------------------------------ girdiler
    def targets(self, request: ScanRequest) -> tuple[Target, ...]:
        targets = validate_targets(request.targets)
        allowed = set(self.manifest.target_kinds)
        for t in targets:
            if t.kind.value not in allowed:
                raise InvalidTargetError(
                    _("{id} bu hedef türünü kabul etmez: {value} ({value2})").format(
                        id=self.id, value=t.value, value2=t.kind.value
                    ),
                    fix=_("Kabul edilen türler: {v0}").format(v0=", ".join(sorted(allowed))),
                )
        if self.manifest.max_targets and len(targets) > self.manifest.max_targets:
            raise InvalidTargetError(
                _("{id} en fazla {max_targets} hedef kabul eder.").format(
                    id=self.id, max_targets=self.manifest.max_targets
                ),
                fix=_("Her hedef için ayrı tarama başlatın."),
            )
        return targets

    def profile_args(self, request: ScanRequest) -> tuple[list[str], Risk]:
        if request.profile == "custom":
            if not request.raw_args:
                raise InvalidProfileError(_("custom profili --raw-args gerektirir."))
            return [], Risk.ACTIVE
        profile = self.manifest.profiles.get(request.profile)
        if profile is None:
            raise InvalidProfileError(
                _("Bilinmeyen profil: {profile!r}").format(profile=request.profile),
                fix=_("Geçerli profiller: {v0}").format(
                    v0=", ".join([*self.manifest.profiles, "custom"])
                ),
            )
        return list(profile.args), profile.risk

    def raw_args(self, request: ScanRequest) -> tuple[str, ...]:
        forbidden = FORBIDDEN_PROFILE_FLAGS | set(self.manifest.forbidden_raw_flags)
        return validate_raw_args(
            request.raw_args,
            forbidden,
            attached_short=self.manifest.raw_flag_style == "getopt",
            known=self.kb.allowed_spellings(self.manifest.id),
        )

    def risk_for(self, args: list[str], base: Risk) -> Risk:
        risk = base
        for token in args:
            key = token.split("=", 1)[0]
            if key in self.manifest.param_risk_overrides:
                risk = Risk.max(risk, self.manifest.param_risk_overrides[key])
        return risk

    def requires_root(self, args: list[str]) -> bool:
        return any(t.split("=", 1)[0] in self.manifest.requires_root_for for t in args)

    def timeout(self, request: ScanRequest) -> int:
        raw = request.options.get("timeout", self.manifest.execution.default_timeout)
        if not isinstance(raw, int) or raw <= 0:
            raise InputError(_("timeout pozitif bir tam sayı olmalı."))
        if self.manifest.execution.max_timeout:
            return min(raw, self.manifest.execution.max_timeout)
        return raw

    def output_args(self, workdir: Path) -> list[str]:
        primary = self.manifest.output["primary"]
        return [a.replace("{workdir}", str(workdir)) for a in primary.argv_template]

    def primary_parser(self) -> str:
        return self.manifest.output["primary"].parser

    @staticmethod
    def wordlist_option(request: ScanRequest) -> str:
        wl = request.options.get("wordlist")
        if not isinstance(wl, str) or not wl:
            raise InputError(
                _("Wordlist gerekli."),
                code="E1002",
                why=_("Bu araç bir kelime listesiyle çalışır; platform wordlist paketlemez."),
                fix=_(
                    "--wordlist <yol> verin veya `orbis config set wordlists.web.standard <yol>`"
                ),
            )
        if not Path(wl).is_absolute():
            raise InputError(_("Wordlist yolu mutlak olmalı."), code="E1002")
        return wl

    @staticmethod
    def ports_of(targets: tuple[Target, ...]) -> str | None:
        ports = sorted({normalize_url(t.value).port for t in targets if t.kind is TargetKind.URL})
        return ",".join(str(p) for p in ports) if ports else None

    # ------------------------------------------------------------ açıklama
    def explain(self, spec: CommandSpec) -> list[ParamExplanation]:
        out: list[ParamExplanation] = []
        argv = list(spec.argv[1:])
        targets = set(spec.targets)
        i = 0
        after_sep = False
        while i < len(argv):
            tok = argv[i]
            if after_sep or tok in targets:
                out.append(ParamExplanation(tok, _("Hedef (kapsam kontrolünden geçti)"), None))
                i += 1
                continue
            if tok == "--":
                out.append(
                    ParamExplanation(
                        tok, _("Seçenek sonu: sonraki değerler yalnızca hedeftir"), None
                    )
                )
                after_sep = True
                i += 1
                continue
            key = tok.split("=", 1)[0]
            entry = self.kb.param(self.id, key)
            if entry is None:
                out.append(ParamExplanation(tok, NO_EXPLANATION, None))
                i += 1
                continue
            shown = tok
            if entry.takes_value and "=" not in tok and i + 1 < len(argv):
                shown = f"{tok} {argv[i + 1]}"
                i += 1
            out.append(ParamExplanation(shown, entry.summary, f"{self.id}/{entry.token}"))
            i += 1
        return out

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        return []


def file_digest(path: str, limit: int = 256 * 1024 * 1024) -> str:
    """Wordlist kimliği (coverage alanı için). Okunamazsa 'unknown'."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            read = 0
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
                read += len(chunk)
                if read > limit:
                    return "unknown"
    except OSError:
        return "unknown"
    return h.hexdigest()[:16]


# ------------------------------------------------------------------ kısmi başarısızlık (R5)


def degrade(
    claims: list[CoverageClaim], result: str, targets: set[str] | None = None
) -> list[CoverageClaim]:
    """Coverage taleplerini ``result`` sonucuna düşürür (yalnızca daha kötüye; ``targets``
    verilirse yalnızca o hedefler)."""
    from orbis.intelligence.coverage import worst  # noqa: PLC0415

    return [
        replace(c, result=worst(c.result, result)) if targets is None or c.target in targets else c
        for c in claims
    ]


def read_text_lossy(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def same_url(a: str, b: str) -> bool:
    """İki URL aynı kaynağı mı gösteriyor (normalize edilerek)?"""
    try:
        return normalize_url(a).key == normalize_url(b).key
    except (InvalidTargetError, ValueError):
        return a.rstrip("/") == b.rstrip("/")


def _is_ip_literal(host: str) -> bool:
    try:
        ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True
