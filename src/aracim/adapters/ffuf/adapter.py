from __future__ import annotations

from pathlib import Path

from aracim.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from aracim.adapters.common import ManifestAdapter, file_digest


class FfufAdapter(ManifestAdapter):
    id = "ffuf"
    manifest_file = Path(__file__).with_name("manifest.yaml")

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        (target,) = self.targets(request)
        wordlist = self.wordlist_option(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        base = target.value if target.value.endswith("/") else target.value + "/"
        all_args = [*args, *raw]
        argv = (
            self.executable,
            "-u",
            base + "FUZZ",
            "-w",
            wordlist,
            *all_args,
            *self.output_args(workdir),
            "-noninteractive",
        )
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=(target.value,),
            test_type=self.manifest.scope_test_type,
            outputs=(OutputFile("primary", Path("raw.json"), self.primary_parser()),),
            timeout_s=self.timeout(request),
            risk=self.risk_for(all_args, risk),
            requires_root=False,
            ports=self.ports_of((target,)),
            raw_args=raw,
        )

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        argv = spec.argv
        wl = argv[argv.index("-w") + 1]
        domain = f"wordlist:sha256:{file_digest(wl)}"
        if "-e" in argv:
            domain += f";ext:{argv[argv.index('-e') + 1]}"
        if "-recursion-depth" in argv:
            domain += f";depth:{argv[argv.index('-recursion-depth') + 1]}"
        return [CoverageClaim(t, "web_paths", domain) for t in spec.targets]
