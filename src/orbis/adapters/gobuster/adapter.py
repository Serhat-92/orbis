from __future__ import annotations

from pathlib import Path

from orbis.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from orbis.adapters.common import ManifestAdapter, degrade, file_digest, read_text_lossy
from orbis.intelligence.coverage import PARTIAL
from orbis.parsers.base import ParseResult


class GobusterAdapter(ManifestAdapter):
    id = "gobuster"
    manifest_file = Path(__file__).with_name("manifest.yaml")
    host_header_flag = "-H"
    sni_flag = None
    host_header_template = "Host: {}"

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
            *self.pin_args(request),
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

    def assess_coverage(
        self, spec: CommandSpec, workdir: Path, pr: ParseResult, claims: list[CoverageClaim]
    ) -> list[CoverageClaim]:
        """R5: istek başına hatalar stderr'e ``[ERROR] error on word …`` olarak yazılır ve
        Gobuster yine 0 ile çıkabilir → ``partial``. (Biçim Gobuster 3.8.2 ikilisindeki
        biçim dizelerinden; başlangıç bağlantı hatası zaten çıkış kodu 1 ile ``failed``.)"""
        text = read_text_lossy(workdir / "stderr.log")
        errors = sum(
            1 for line in text.splitlines() if "[ERROR]" in line or "error on word" in line
        )
        if not errors:
            return claims
        pr.warnings.append(f"Coverage kısmi: {errors} istek hatası")
        return degrade(claims, PARTIAL)
