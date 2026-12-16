from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from orbis.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from orbis.adapters.common import ManifestAdapter
from orbis.core.exceptions import InputError
from orbis.core.models.observation import Observation
from orbis.execution.validation import validate_resolver
from orbis.i18n import _
from orbis.intelligence.coverage import dns_claims

# Wildcard DNS tespiti: her hedefin üst alanında bu sabit etiket de sorgulanır. Çözümlenirse
# üst alan wildcard'dır; aynı IP kümesine giden adlar işaretlenir (spec 10.4).
WILDCARD_PROBE_LABEL = "orbis-wildcard-probe-q7x2"
RECORD_FLAGS = {"-a": "A", "-aaaa": "AAAA", "-cname": "CNAME", "-ns": "NS", "-mx": "MX"}


def wildcard_probes(names: Sequence[str]) -> list[str]:
    probes: list[str] = []
    for name in names:
        labels = name.split(".")
        if len(labels) < 3:  # apex'in kendisi için üst alan sondası yapılmaz
            continue
        probe = ".".join([WILDCARD_PROBE_LABEL, *labels[1:]])
        if probe not in probes and probe not in names:
            probes.append(probe)
    return probes


class DnsxAdapter(ManifestAdapter):
    id = "dnsx"
    manifest_file = Path(__file__).with_name("manifest.yaml")

    def core_values(self, request: ScanRequest) -> list[str]:
        """Çekirdek doğrulamasına (ADR-013) bildirilen, hedef olmayan değerler: wildcard
        sondaları. Yalnızca platform adaptörlerinden kabul edilir."""
        return wildcard_probes([t.value for t in self.targets(request)])

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        targets = self.targets(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        names = [t.value for t in targets]
        if any("," in n for n in names):  # pragma: no cover - hostname dilbilgisi zaten engeller
            raise InputError(_("Hostname virgül içeremez."))
        resolver = request.options.get("resolver")
        resolver_args: list[str] = []
        if resolver is not None:
            if not isinstance(resolver, str):
                raise InputError(_("resolver 'ip:port' biçiminde olmalı."))
            resolver_args = ["-r", validate_resolver(resolver)]
        all_args = [*args, *raw]
        argv = (
            self.executable,
            "-l",
            ",".join([*names, *wildcard_probes(names)]),  # değer bayrağa bağlı; konumsal değil
            *all_args,
            *resolver_args,
            *self.output_args(workdir),
            "-resp",
            "-rcode",
            "noerror,nxdomain",
            "-silent",
            "-nc",
            # Güncelleme kontrolü GitHub'a bağlanır; kapsam dışı ağ trafiği üretmesin.
            "-duc",
        )
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=tuple(names),
            test_type=self.manifest.scope_test_type,
            outputs=(OutputFile("primary", Path("raw.jsonl"), self.primary_parser()),),
            timeout_s=self.timeout(request),
            risk=self.risk_for(all_args, risk),
            requires_root=False,
            ports=None,
            raw_args=raw,
        )

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        types = sorted({RECORD_FLAGS[a] for a in spec.argv if a in RECORD_FLAGS})
        # Bayraksız varsayılan sorgu A'dır; A yanıtı CNAME zincirini de içerir.
        domain = ",".join(types) if types else "A,CNAME"
        return [CoverageClaim(t, "dns_resolve", domain) for t in spec.targets]

    def refine_coverage(
        self, spec: CommandSpec, observations: Sequence[Observation]
    ) -> list[CoverageClaim]:
        return dns_claims(self.coverage(spec), observations)
