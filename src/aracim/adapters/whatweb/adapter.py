from __future__ import annotations

from pathlib import Path

from aracim.adapters.base import CommandSpec, CoverageClaim, OutputFile, ScanRequest
from aracim.adapters.common import ManifestAdapter
from aracim.core.models.enums import Risk


def _aggression(args: list[str]) -> int:
    level = 1
    for i, tok in enumerate(args):
        value: str | None = None
        if tok in ("-a", "--aggression") and i + 1 < len(args):
            value = args[i + 1]
        elif tok.startswith("--aggression="):
            value = tok.split("=", 1)[1]
        if value is not None and value.isdigit():
            level = int(value)
    return level


class WhatWebAdapter(ManifestAdapter):
    id = "whatweb"
    manifest_file = Path(__file__).with_name("manifest.yaml")

    def build(self, request: ScanRequest, workdir: Path) -> CommandSpec:
        targets = self.targets(request)
        args, risk = self.profile_args(request)
        raw = self.raw_args(request)
        all_args = [*args, *raw]
        level = _aggression(all_args)
        if level >= 4:
            risk = Risk.max(risk, Risk.INTRUSIVE)
        elif level >= 3:
            risk = Risk.max(risk, Risk.ACTIVE)
        argv = (
            self.executable,
            *all_args,
            *self.output_args(workdir),
            "--color=never",
            "--no-errors",
            # Yönlendirmeler kapsam dışına çıkabilir; takip kapalı (spec 10.4).
            "--follow-redirect=never",
            "--",
            *(t.value for t in targets),
        )
        return CommandSpec(
            tool_id=self.id,
            argv=argv,
            targets=tuple(t.value for t in targets),
            test_type=self.manifest.scope_test_type,
            outputs=(OutputFile("primary", Path("raw.json"), self.primary_parser()),),
            timeout_s=self.timeout(request),
            risk=self.risk_for(all_args, risk),
            requires_root=False,
            ports=self.ports_of(targets),
            raw_args=raw,
        )

    def coverage(self, spec: CommandSpec) -> list[CoverageClaim]:
        level = _aggression(list(spec.argv))
        return [CoverageClaim(t, "technology", f"whatweb:a{level}") for t in spec.targets]
