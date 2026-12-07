from __future__ import annotations

import json
from pathlib import Path

from orbis.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from orbis.adapters.common import ManifestAdapter, degrade, read_text_lossy, same_url
from orbis.intelligence.coverage import FAILED
from orbis.parsers.base import ParseResult


class HttpxAdapter(ManifestAdapter):
    id = "httpx"
    manifest_file = Path(__file__).with_name("manifest.yaml")
    host_header_flag = "-H"
    sni_flag = "-sni"
    host_header_template = "Host: {}"

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        targets = self.targets(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        all_args = [*args, *raw]
        target_args: list[str] = []
        for t in targets:
            target_args += ["-u", t.value]  # değer bayrağa bağlı; konumsal değil (T1)
        argv = (
            self.executable,
            *target_args,
            *all_args,
            *self.pin_args(request),
            *self.output_args(workdir),
            "-silent",
            "-no-color",
            # Güncelleme kontrolü GitHub'a bağlanır; kapsam dışı ağ trafiği üretmesin.
            "-duc",
        )
        ports = self.ports_of(targets)
        if "-ports" in all_args:
            ports = all_args[all_args.index("-ports") + 1]
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=tuple(t.value for t in targets),
            test_type=self.manifest.scope_test_type,
            outputs=(OutputFile("primary", Path("raw.jsonl"), self.primary_parser()),),
            timeout_s=self.timeout(request),
            risk=self.risk_for(all_args, risk),
            requires_root=False,
            ports=ports,
            raw_args=raw,
        )

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        argv = spec.argv
        domain = "ports:" + argv[argv.index("-ports") + 1] if "-ports" in argv else "default"
        return [CoverageClaim(t, "http_probe", domain) for t in spec.targets]

    def assess_coverage(
        self, spec: CommandSpec, workdir: Path, pr: ParseResult, claims: list[CoverageClaim]
    ) -> list[CoverageClaim]:
        """R5: yanıt vermeyen girdi JSONL'de ya hiç yoktur ya ``failed: true`` → o hedef
        ``failed`` (yalnızca yanıt veren hedefler yargı üretir)."""
        answered: list[str] = []
        for line in read_text_lossy(workdir / "raw.jsonl").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict) and rec.get("failed") is not True:
                for key in ("input", "url"):
                    if isinstance(rec.get(key), str):
                        answered.append(rec[key])
        missing = {t for t in spec.targets if not any(t == a or same_url(t, a) for a in answered)}
        if not missing:
            return claims
        pr.warnings.append("Yanıt yok: " + ", ".join(sorted(missing)))
        return degrade(claims, FAILED, missing)
