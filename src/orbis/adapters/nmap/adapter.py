"""Nmap adaptörü: ScanRequest → CommandSpec (saf fonksiyon)."""

from __future__ import annotations

from collections.abc import Sequence
from functools import cached_property
from pathlib import Path

from orbis.adapters.base import (
    CommandSpec,
    CoverageClaim,
    OutputFile,
    ParamExplanation,
    ScanRequest,
)
from orbis.adapters.nmap.nse import NSE_LONG_FLAGS, NSE_SHORT_FLAGS, nse_tokens
from orbis.core.exceptions import InputError, InvalidProfileError, InvalidTargetError
from orbis.core.models.enums import Risk
from orbis.core.models.observation import Observation
from orbis.execution.validation import validate_raw_args, validate_targets
from orbis.i18n import _
from orbis.intelligence.coverage import nmap_claims
from orbis.knowledge.service import KnowledgeService
from orbis.normalize import TargetKind
from orbis.normalize.port import format_port_ranges, parse_port_spec
from orbis.plugins.manifest import FORBIDDEN_PROFILE_FLAGS, Manifest, load_manifest

MANIFEST_PATH = Path(__file__).with_name("manifest.yaml")

# Ham argümanlarda da yasak: dosya okuyan/yazan veya platform yönetimindeki bayraklar.
FORBIDDEN_RAW_FLAGS = FORBIDDEN_PROFILE_FLAGS | {
    "--excludefile",
    "--resume",
    "--stylesheet",
    "--datadir",
    "--servicedb",
    "--versiondb",
    "--script-args-file",
    "--stats-every",
    "--append-output",
    "--iflist",
    # Trafiği kapsam dışı bir hosttan geçirir / DNS sorgularını kapsam dışı sunuculara gönderir.
    "--proxies",
    "--dns-servers",
    # NSE: betikler kapsam kararından geçmeyen hostlara bağlanabilir ve yeni hedef ekleyebilir
    # (nse.py). Kısa seçenek kümeleri (-sVC, -nA) nse.nse_tokens ile ayrıca yakalanır.
    *NSE_LONG_FLAGS,
    *NSE_SHORT_FLAGS,
}
_PORT_SELECTORS = ("--top-ports", "-p", "-p-", "-F", "--port-ratio")


class NmapAdapter:
    id = "nmap"

    def __init__(
        self,
        manifest: Manifest | None = None,
        knowledge: KnowledgeService | None = None,
        executable: str | None = None,
    ) -> None:
        self.manifest = manifest or load_manifest(MANIFEST_PATH)
        self._kb = knowledge
        self.executable = executable or self.manifest.tool.executable

    @cached_property
    def kb(self) -> KnowledgeService:
        return self._kb or KnowledgeService()

    # -------------------------------------------------------------- build
    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        m = self.manifest
        targets = validate_targets(request.targets)
        for t in targets:
            if t.kind is TargetKind.URL:
                raise InvalidTargetError(
                    _("Nmap URL hedefi kabul etmez: {value}").format(value=t.value),
                    fix=_("Host adını veya IP adresini verin."),
                )

        if request.profile == "custom":
            if not request.raw_args:
                raise InvalidProfileError(_("custom profili --raw-args gerektirir."))
            base_args: list[str] = []
            risk = Risk.ACTIVE
        else:
            profile = m.profiles.get(request.profile)
            if profile is None:
                raise InvalidProfileError(
                    _("Bilinmeyen profil: {profile!r}").format(profile=request.profile),
                    fix=_("Geçerli profiller: {v0}").format(v0=", ".join([*m.profiles, "custom"])),
                )
            base_args = list(profile.args)
            risk = profile.risk

        ports: str | None = None
        port_opt = request.options.get("ports")
        if port_opt is not None:
            if not isinstance(port_opt, str):
                raise InputError(_("ports bir metin olmalı (ör. '22,80,443')."))
            ports = format_port_ranges(parse_port_spec(port_opt))
            base_args = _strip_port_selectors(base_args)
            base_args += ["-p", ports]

        nse = nse_tokens(request.raw_args)
        if nse:
            raise InputError(
                _("NSE betikleri ham argümanda kullanılamaz: {tokens}").format(
                    tokens=" ".join(nse)
                ),
                why=_(
                    "NSE betikleri kapsam kararından geçmeyen hostlara bağlanabilir ve taramaya "
                    "yeni hedef ekleyebilir (ör. newtargets, external ve broadcast betikleri)."
                ),
                fix=_(
                    "Varsayılan betiklerin dış servise ve yayına gitmeyen alt kümesi için deep "
                    "profilini kullanın."
                ),
            )
        raw = validate_raw_args(
            request.raw_args, FORBIDDEN_RAW_FLAGS, known=self.kb.allowed_spellings(self.id)
        )
        if any(tok.split("=", 1)[0] in _PORT_SELECTORS for tok in raw) and ports is None:
            # Ham argüman port seçerse kapsam port kontrolü için açık liste bilinmiyor
            ports = _extract_ports(raw)

        args = [*base_args, *raw]
        for token in args:
            key = token.split("=", 1)[0]
            if key in m.param_risk_overrides:
                risk = Risk.max(risk, m.param_risk_overrides[key])
        requires_root = any(tok.split("=", 1)[0] in m.requires_root_for for tok in args)

        primary = m.output["primary"]
        progress = m.output.get("progress")
        out_args = [a.replace("{workdir}", str(workdir)) for a in primary.argv_template]
        prog_args = list(progress.argv_template) if progress else []

        argv = (
            self.executable,
            *args,
            *out_args,
            *prog_args,
            "--",  # seçenek sonu: ardından gelen hiçbir şey bayrak olarak yorumlanmaz (T1)
            *(t.value for t in targets),
        )
        timeout = int(request.options.get("timeout", m.execution.default_timeout))  # type: ignore[call-overload]
        if m.execution.max_timeout:
            timeout = min(timeout, m.execution.max_timeout)

        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=tuple(t.value for t in targets),
            test_type=m.scope_test_type,
            outputs=(OutputFile("primary", Path("raw.xml"), primary.parser),),
            timeout_s=timeout,
            risk=risk,
            requires_root=requires_root,
            ports=ports,
            raw_args=raw,
        )

    # ------------------------------------------------------------ explain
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
                out.append(ParamExplanation(tok, "açıklama yok", None))
                i += 1
                continue
            shown = tok
            if entry.takes_value and "=" not in tok and i + 1 < len(argv):
                shown = f"{tok} {argv[i + 1]}"
                i += 1
            out.append(ParamExplanation(shown, entry.summary, f"{self.id}/{entry.token}"))
            i += 1
        return out

    # ----------------------------------------------------------- coverage
    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        argv = spec.argv
        if spec.ports:
            domain = f"ports:{spec.ports}"
        elif "-p-" in argv:
            domain = "ports:1-65535"
        elif "--top-ports" in argv:
            domain = f"top:{argv[argv.index('--top-ports') + 1]}"
        else:
            domain = "top:1000"  # nmap varsayılanı
        claims = [CoverageClaim(t, "tcp_ports", domain) for t in spec.targets]
        if "-sV" in argv:
            claims += [CoverageClaim(t, "service_version", domain) for t in spec.targets]
        return claims

    def refine_coverage(
        self, spec: CommandSpec, observations: Sequence[Observation]
    ) -> list[CoverageClaim]:
        """Tarama bittikten sonra: önizlemedeki tahmin yerine XML'deki gerçek port listesi."""
        return nmap_claims(spec.targets, spec.argv, observations)


def _strip_port_selectors(args: list[str]) -> list[str]:
    out: list[str] = []
    skip = False
    for tok in args:
        if skip:
            skip = False
            continue
        if tok in ("--top-ports", "-p", "--port-ratio"):
            skip = True
            continue
        if tok in ("-p-", "-F") or tok.startswith("-p"):
            continue
        out.append(tok)
    return out


def _extract_ports(raw: tuple[str, ...]) -> str | None:
    for i, tok in enumerate(raw):
        if tok == "-p" and i + 1 < len(raw):
            return format_port_ranges(parse_port_spec(raw[i + 1]))
        if tok == "-p-":
            return "1-65535"
        if tok.startswith("-p") and tok[2:3].isdigit():
            return format_port_ranges(parse_port_spec(tok[2:]))
    return None
