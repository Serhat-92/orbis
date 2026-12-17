"""GitHub Actions sabitlemeleri: her ``uses:`` commit SHA'sı ve sürüm yorumu taşır; eklenti
şablonundaki sabitlemeler deponun kendi iş akışlarıyla aynıdır.

Neden: Dependabot yalnızca ``.github/workflows`` dizinini tarar, ``templates/plugin`` altını
güncellemez. Bu test, bir sürüm yükseltmesinden sonra şablonun geride kalmasını yakalar."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]
USES = re.compile(r"^\s*-?\s*uses:\s*(?P<action>[^@\s]+)@(?P<ref>\S+)(?:\s+#\s*(?P<ver>\S+))?")
SHA = re.compile(r"^[0-9a-f]{40}$")


def _pins(directory: Path) -> dict[str, set[tuple[str, str | None]]]:
    pins: dict[str, set[tuple[str, str | None]]] = {}
    for path in sorted(directory.glob("*.yml")):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = USES.match(line)
            if m:
                pins.setdefault(m["action"], set()).add((m["ref"], m["ver"]))
    return pins


REPO = _pins(ROOT / ".github" / "workflows")
TEMPLATE = _pins(ROOT / "templates" / "plugin" / ".github" / "workflows")


def test_every_action_is_pinned_to_a_commit_sha_with_version_comment() -> None:
    for pins in (REPO, TEMPLATE):
        for action, refs in pins.items():
            for ref, ver in refs:
                assert SHA.match(ref), f"{action}@{ref}: commit SHA değil"
                assert ver and ver.startswith("v"), f"{action}@{ref}: sürüm yorumu yok"


def test_repo_uses_one_pin_per_action() -> None:
    assert {a: r for a, r in REPO.items() if len(r) > 1} == {}


def test_template_pins_match_repo_workflows() -> None:
    assert TEMPLATE, "şablonda iş akışı bulunamadı"
    drift = {a: (r, REPO.get(a)) for a, r in TEMPLATE.items() if REPO.get(a) != r}
    assert drift == {}, f"şablon sabitlemeleri depodan farklı (şablon, depo): {drift}"


def test_lab_images_are_pinned_by_digest() -> None:
    """Lab imajları etiket + özetle sabit (docs/third-party.md): etiket taşınsa da içerik aynı."""
    import yaml

    compose = yaml.safe_load((ROOT / "lab" / "docker-compose.yml").read_text(encoding="utf-8"))
    images = {name: svc["image"] for name, svc in compose["services"].items() if "image" in svc}
    assert images
    for name, image in images.items():
        assert re.fullmatch(r"[a-z0-9./_-]+:[A-Za-z0-9._-]+@sha256:[0-9a-f]{64}", image), (
            name,
            image,
        )


def test_lab_publishes_only_declared_endpoints() -> None:
    """Lab yalnızca bildirilen adres:port'ları yayınlar; ağ bekçisinin listesiyle birebir aynı.

    127.0.0.2 açık bir kuraldır; 127.0.0.0/8'in tamamı lab değildir. Sertifikalar depoda yoktur.
    """
    import yaml

    from tests.netguard import LAB_ENDPOINTS

    compose = yaml.safe_load((ROOT / "lab" / "docker-compose.yml").read_text(encoding="utf-8"))
    published: set[tuple[str, int]] = set()
    for svc in compose["services"].values():
        for spec in svc.get("ports", []):
            host, port, _ = str(spec).split("/")[0].split(":")
            published.add((host, int(port)))
    assert published == set(LAB_ENDPOINTS)
    assert {h for h, _ in published} == {"127.0.0.1", "127.0.0.2"}
    tracked = subprocess.run(
        ["git", "ls-files", "lab"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    assert not [f for f in tracked if f.endswith((".key", ".crt", ".pem"))], tracked
    assert "lab/certs/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
