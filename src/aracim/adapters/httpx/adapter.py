from __future__ import annotations

from pathlib import Path

from aracim.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from aracim.adapters.common import ManifestAdapter


class HttpxAdapter(ManifestAdapter):
    id = "httpx"
    manifest_file = Path(__file__).with_name("manifest.yaml")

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
            *self.output_args(workdir),
            "-silent",
            "-no-color",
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
