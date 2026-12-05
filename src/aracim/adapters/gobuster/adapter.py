from __future__ import annotations

from pathlib import Path

from aracim.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from aracim.adapters.common import ManifestAdapter, file_digest


class GobusterAdapter(ManifestAdapter):
    id = "gobuster"
    manifest_file = Path(__file__).with_name("manifest.yaml")

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        (target,) = self.targets(request)
        wordlist = self.wordlist_option(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        all_args = [*args, *raw]
        argv = (
            self.executable,
            "dir",
            "-u",
            target.value,
            "-w",
            wordlist,
            *all_args,
            *self.output_args(workdir),
            "-q",
            "--no-progress",
            "--no-color",
        )
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=(target.value,),
            test_type=self.manifest.scope_test_type,
            outputs=(OutputFile("primary", Path("raw.txt"), self.primary_parser()),),
            timeout_s=self.timeout(request),
            risk=self.risk_for(all_args, risk),
            requires_root=False,
            ports=self.ports_of((target,)),
            raw_args=raw,
        )

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        argv = spec.argv
        domain = f"wordlist:sha256:{file_digest(argv[argv.index('-w') + 1])}"
        if "-x" in argv:
            domain += f";ext:{argv[argv.index('-x') + 1]}"
        return [CoverageClaim(t, "web_paths", domain) for t in spec.targets]
