from __future__ import annotations

import re
from pathlib import Path

from orbis.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from orbis.adapters.common import ManifestAdapter, degrade, file_digest, read_text_lossy
from orbis.core.exceptions import InputError
from orbis.i18n import _
from orbis.intelligence.coverage import PARTIAL
from orbis.parsers.base import ParseResult

# İlerleme satırı (stderr, \r ile ayrılır): ":: Progress: [10/10] :: … :: Errors: 10 ::"
FUZZ = "FUZZ"
_ERRORS = re.compile(r"Errors:\s*(\d+)")


def fuzz_base(url: str) -> str:
    """Workflow şablonları hedefi ``${item.url}FUZZ`` olarak yazar (Ek D); CLI ise kök URL verir.
    Adaptör FUZZ'u kendisi ekler: sonda tek bir ``/FUZZ`` varsa kaldırılır (çift FUZZ olmasın),
    başka bir konumda FUZZ reddedilir. Kapsam ve coverage her iki yolda da aynı kök URL'yi görür.
    """
    if FUZZ not in url:
        return url
    if url.count(FUZZ) != 1 or not url.endswith("/" + FUZZ):
        raise InputError(
            _("FUZZ yalnızca URL yolunun sonunda ve bir kez kullanılabilir: {url}").format(url=url),
            fix=_("Örnek: http://hedef/ veya http://hedef/FUZZ"),
            code="E1001",
        )
    return url[: -len(FUZZ)]


class FfufAdapter(ManifestAdapter):
    id = "ffuf"
    manifest_file = Path(__file__).with_name("manifest.yaml")
    host_header_flag = "-H"
    sni_flag = "-sni"
    host_header_template = "Host: {}"

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        (target,) = self.targets(request)
        value = fuzz_base(target.value)
        wordlist = self.wordlist_option(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        base = value if value.endswith("/") else value + "/"
        all_args = [*args, *raw]
        argv = (
            self.executable,
            "-u",
            base + "FUZZ",
            "-w",
            wordlist,
            *all_args,
            *self.pin_args(request),
            *self.output_args(workdir),
            "-noninteractive",
        )
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=(value,),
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

    def assess_coverage(
        self, spec: CommandSpec, workdir: Path, pr: ParseResult, claims: list[CoverageClaim]
    ) -> list[CoverageClaim]:
        """R5: FFUF istek hatalarında ve 429'da da 0 ile çıkar; sonuç listesi eksik kalır.

        Son ilerleme satırındaki ``Errors: N`` > 0 veya en az bir 429 yanıtı → ``partial``:
        bulunamayan yollar bir sonraki diff'te REMOVED değil UNVERIFIED olur.
        """
        counts = _ERRORS.findall(read_text_lossy(workdir / "stderr.log"))
        errors = int(counts[-1]) if counts else 0
        limited = sum(1 for w in pr.warnings if w.startswith("Hız sınırı"))
        reasons = []
        if errors:
            reasons.append(f"{errors} istek hatası")
        if limited:
            reasons.append(f"{limited} yanıt 429 (hız sınırı)")
        if not reasons:
            return claims
        pr.warnings.append("Coverage kısmi: " + ", ".join(reasons))
        return degrade(claims, PARTIAL)
