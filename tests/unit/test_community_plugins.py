"""Faz 6 / faz-6/community-adapters: Subfinder ve Nuclei, çekirdekten ayrı paketler.

Kabul (docs/plans/faz-6.md §4): iki paket de ``orbis plugin test``'i geçer, onaydan sonra
keşfedilir, lab'a karşı çalışır (``tests/integration/test_lab_plugins.py``); PR çekirdek
kaynağa dokunmaz (``scripts/check_plugin_isolation.py``). Bu testler sahte araçlarla, ağsız.
"""

from __future__ import annotations

import asyncio
import importlib.util
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import select

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.config import Config
from orbis.core.exceptions import InputError
from orbis.core.models.enums import Risk, ScanState, TestType, Trust
from orbis.plugins.manager import PluginRegistry, PluginStatus
from orbis.plugins.trust import TrustStore
from orbis.scope.rules import RuleAction
from orbis.sdk.testing import Status, check_plugin, unload_modules
from orbis.storage.tables import Finding, Hostname
from tests.conftest import static_resolver

REPO = Path(__file__).parents[2]
PLUGINS = REPO / "plugins"
SUBFINDER = PLUGINS / "orbis-subfinder"
NUCLEI = PLUGINS / "orbis-nuclei"
WD = Path("/ws/scans/0001")
URL = "http://192.0.2.10:18080/"


@pytest.fixture(autouse=True)
def _forget() -> Iterator[None]:
    yield
    for pkg in ("orbis_subfinder", "orbis_nuclei"):
        unload_modules(pkg)


def load_adapter(root: Path, module: str, cls: str) -> object:
    """Paketi kaynak dizininden içe aktarır (kurulum gerekmeden)."""
    src = str(root / "src")
    sys.path.insert(0, src)
    try:
        mod: ModuleType = importlib.import_module(module)
    finally:
        sys.path.remove(src)
    return getattr(mod, cls)()


@pytest.fixture
def nuclei() -> object:
    return load_adapter(NUCLEI, "orbis_nuclei.adapter", "NucleiAdapter")


@pytest.fixture
def subfinder() -> object:
    return load_adapter(SUBFINDER, "orbis_subfinder.adapter", "SubfinderAdapter")


# ------------------------------------------------------------------ sözleşme
@pytest.mark.parametrize("root", [SUBFINDER, NUCLEI], ids=lambda p: p.name)
def test_packages_pass_contract(root: Path) -> None:
    report = check_plugin(root)
    assert report.ok, [(r.rule, r.detail) for r in report.results if r.status is Status.FAIL]
    statuses = {r.rule: r.status for r in report.results}
    # Tek araç sürümü: verified için ikinci sürüm gerekir (dürüst uyarı, başarısızlık değil)
    assert statuses.pop("SDK013") is Status.WARN
    assert set(statuses.values()) == {Status.PASS}


@pytest.mark.parametrize("root", [SUBFINDER, NUCLEI], ids=lambda p: p.name)
def test_packages_are_separate_distributions(root: Path) -> None:
    text = (root / "pyproject.toml").read_text()
    assert 'dependencies = ["orbis-recon"]' in text
    assert '[project.entry-points."orbis.plugins"]' in text
    # Sahte araç ağa çıkmaz
    fake = next((root / "tests" / "fake_tool").iterdir()).read_text()
    assert "socket" not in fake and "urllib.request" not in fake and "http.client" not in fake


# ------------------------------------------------------------------ Subfinder: pasif
def test_subfinder_is_passive(subfinder: object) -> None:
    spec = subfinder.build(ScanRequest(("Example.COM",)), WD)  # type: ignore[attr-defined]
    assert spec.argv == (
        "subfinder",
        "-max-time",
        "10",
        "-duc",
        "-silent",
        "-nc",
        "-cs",
        "-oJ",
        "-o",
        "/ws/scans/0001/raw.jsonl",
        "-d",
        "example.com",
    )
    assert (spec.risk, spec.test_type) == (Risk.PASSIVE, TestType.PASSIVE)
    assert subfinder.manifest.contacts_target is False  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "flag", ["-active", "-nW", "-ip", "-oI", "-dL", "-pc", "-config", "-proxy", "-up", "-r"]
)
def test_subfinder_forbids_active_and_file_flags(subfinder: object, flag: str) -> None:
    with pytest.raises(InputError):
        subfinder.build(  # type: ignore[attr-defined]
            ScanRequest(("example.com",), "custom", raw_args=(flag, "x")), WD
        )


@pytest.mark.parametrize("bad", ["http://example.com/", "192.0.2.10", "-d"])
def test_subfinder_takes_only_domain_names(subfinder: object, bad: str) -> None:
    with pytest.raises(InputError):
        subfinder.build(ScanRequest((bad,)), WD)  # type: ignore[attr-defined]


# ------------------------------------------------------------------ Nuclei: etiket riski
def nuclei_spec(adapter: object, profile: str = "standard", *raw: str):  # type: ignore[no-untyped-def]
    return adapter.build(ScanRequest((URL,), profile, raw_args=raw), WD)  # type: ignore[attr-defined]


def test_nuclei_standard_profile(nuclei: object) -> None:
    spec = nuclei_spec(nuclei)
    assert spec.argv[-2:] == ("-u", URL)
    for flag in ("-duc", "-ni", "-or", "-ot"):
        assert flag in spec.argv
    assert (spec.risk, spec.test_type) == (Risk.ACTIVE, TestType.ACTIVE_WEB)
    [claim] = nuclei.coverage(spec)  # type: ignore[attr-defined]
    assert claim.domain == (
        "severity:info;tags:all;exclude:brute-force,bruteforce,dos,fuzz,intrusive,oast"
    )


@pytest.mark.parametrize(
    ("profile", "raw", "risk"),
    [
        ("deep", (), Risk.ACTIVE),
        ("intrusive", (), Risk.INTRUSIVE),
        ("custom", ("-tags", "cve"), Risk.INTRUSIVE),  # müdahaleci etiketler dışlanmadı
        (
            "custom",
            ("-tags", "tech", "-etags", "intrusive,dos,fuzz,bruteforce,brute-force"),
            Risk.ACTIVE,
        ),
        ("standard", ("-itags", "dos"), Risk.INTRUSIVE),
        ("standard", ("-tags", "fuzz"), Risk.INTRUSIVE),
        ("standard", ("-dast",), Risk.INTRUSIVE),
        ("standard", ("-etags", "tags.txt/x"), Risk.INTRUSIVE),  # dosyadan liste: bilinemez
    ],
)
def test_nuclei_risk_from_tags(
    nuclei: object, profile: str, raw: tuple[str, ...], risk: Risk
) -> None:
    spec = nuclei_spec(nuclei, profile, *raw)
    assert spec.risk is risk
    expected = TestType.INTRUSIVE if risk is Risk.INTRUSIVE else TestType.ACTIVE_WEB
    assert spec.test_type is expected


@pytest.mark.parametrize(
    "flag",
    [
        "-ut",
        "-update-templates",
        "-up",
        "-iserver",
        "-turl",
        "-wurl",
        "-ai",
        "-code",
        "-file",
        "-lfa",
        "-headless",
        "-o",
        "-je",
        "-u",
        "-l",
        "-fr",
        "-p",
        "-pd",
        "-cloud-upload",
        "-uncover",
        "-sa",
        "-preflight-portscan",
        "-config",
        "-sf",
    ],
)
def test_nuclei_forbidden_flags(nuclei: object, flag: str) -> None:
    with pytest.raises(InputError):
        nuclei_spec(nuclei, "custom", flag, "x")


def test_nuclei_template_path_cannot_be_an_option(nuclei: object) -> None:
    with pytest.raises(InputError):
        nuclei_spec(nuclei, "custom", "-t", "-u")


# ------------------------------------------------------------------ zorunlu bayraklar
NUCLEI_ENFORCED = ("-duc", "-ni", "-ept", "dns,whois")
NUCLEI_RAW = (
    (),
    ("-t", "templates/"),
    ("-tags", "tech", "-etags", "intrusive,dos,fuzz,bruteforce,brute-force"),
    ("-rl", "5", "-ept", "http"),  # ek dışlama birleşir, zorunlu olanı kaldırmaz
)


def _subsequence(needle: tuple[str, ...], hay: tuple[str, ...]) -> bool:
    return any(hay[i : i + len(needle)] == needle for i in range(len(hay)))


@pytest.mark.parametrize("raw", NUCLEI_RAW, ids=["none", "templates", "tags", "ept"])
@pytest.mark.parametrize("profile", ["standard", "deep", "intrusive", "custom"])
def test_nuclei_enforced_flags_in_every_profile(
    nuclei: object, profile: str, raw: tuple[str, ...]
) -> None:
    if profile == "custom" and not raw:
        pytest.skip("custom profili ham argüman ister (E1007)")
    spec = nuclei_spec(nuclei, profile, *raw)
    assert "-duc" in spec.argv and "-ni" in spec.argv
    assert _subsequence(("-ept", "dns,whois"), spec.argv)
    assert spec.env_overrides["DISABLE_NUCLEI_TEMPLATES_PUBLIC_DOWNLOAD"] == "true"
    assert spec.env_overrides["DISABLE_NUCLEI_TEMPLATES_GITHUB_DOWNLOAD"] == "true"
    # Önizleme: zorunlu bayrakların her biri KB'den açıklanır
    explained = {e.token.split()[0]: e.summary for e in nuclei.explain(spec)}  # type: ignore[attr-defined]
    for flag in ("-duc", "-ni", "-ept"):
        assert "açıklama yok" not in explained[flag]
    assert "kaldırılamaz" in explained["-duc"]


@pytest.mark.parametrize(
    "raw",
    [
        ("-duc=false",),
        ("-disable-update-check=false",),
        ("-ni=false",),
        ("-no-interactsh=false",),
        ("-H", "Host: other.example"),
        ("-sni", "other.example"),
        ("-pt", "dns"),
        ("-type", "http,whois"),
    ],
)
def test_nuclei_enforced_flags_cannot_be_undone(nuclei: object, raw: tuple[str, ...]) -> None:
    for profile in ("standard", "custom"):
        with pytest.raises(InputError):
            nuclei_spec(nuclei, profile, *raw)


def test_nuclei_pins_named_targets(nuclei: object) -> None:
    assert nuclei.manifest.pin_resolved_ips is True  # type: ignore[attr-defined]
    spec = nuclei.build(  # type: ignore[attr-defined]
        ScanRequest(
            ("http://192.0.2.10:8080/",),
            options={"pin_host_header": "app.example.com:8080", "pin_sni": "app.example.com"},
        ),
        WD,
    )
    assert _subsequence(("-H", "Host: app.example.com:8080"), spec.argv)
    assert _subsequence(("-sni", "app.example.com"), spec.argv)


@pytest.mark.parametrize("profile", ["standard", "deep", "custom"])
@pytest.mark.parametrize("raw", [(), ("-all",), ("-s", "crtsh", "-t", "5")])
def test_subfinder_enforced_flags(subfinder: object, profile: str, raw: tuple[str, ...]) -> None:
    if profile == "custom" and not raw:
        pytest.skip("custom profili ham argüman ister (E1007)")
    spec = subfinder.build(ScanRequest(("example.com",), profile, raw_args=raw), WD)  # type: ignore[attr-defined]
    assert "-duc" in spec.argv
    explained = {e.token.split()[0]: e.summary for e in subfinder.explain(spec)}  # type: ignore[attr-defined]
    assert "kaldırılamaz" in explained["-duc"]
    # Önizleme pasif kaynakların internete sorulduğunu söyler
    assert "internet" in explained["-d"] and "hedefe paket gitmez" in explained["-d"]


@pytest.mark.parametrize("raw", [("-duc=false",), ("-disable-update-check=false",), ("-up",)])
def test_subfinder_enforced_flags_cannot_be_undone(subfinder: object, raw: tuple[str, ...]) -> None:
    with pytest.raises(InputError):
        subfinder.build(ScanRequest(("example.com",), "custom", raw_args=raw), WD)  # type: ignore[attr-defined]


# ------------------------------------------------------------------ onay ve keşif
def write_dist(site: Path, root: Path, package: str, dist: str, ep: str) -> None:
    shutil.copytree(root / "src" / package, site / package)
    info = site / f"{package}-0.1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {dist}\nVersion: 0.1.0\n")
    (info / "entry_points.txt").write_text(f"[orbis.plugins]\n{ep}\n")


def test_discovered_only_after_approval(
    isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = tmp_path / "site"
    site.mkdir()
    write_dist(
        site,
        SUBFINDER,
        "orbis_subfinder",
        "orbis-subfinder",
        "subfinder = orbis_subfinder.adapter:SubfinderAdapter",
    )
    write_dist(
        site, NUCLEI, "orbis_nuclei", "orbis-nuclei", "nuclei = orbis_nuclei.adapter:NucleiAdapter"
    )
    monkeypatch.syspath_prepend(str(site))
    config = Config()

    reg = PluginRegistry(config=config)
    pending = {p.dist for p in reg.pending}
    assert {"orbis-subfinder", "orbis-nuclei"} <= pending
    assert "subfinder" not in reg.adapters and "nuclei" not in reg.adapters
    assert "orbis_nuclei" not in sys.modules  # onaysız kod içe aktarılmaz

    trust = TrustStore(config)
    from importlib.metadata import version

    trust.acknowledge("orbis-subfinder", version("orbis-subfinder"))  # kurulu sürüm
    trust.acknowledge("orbis-nuclei", version("orbis-nuclei"))
    reg = PluginRegistry(config=config)
    for pid in ("subfinder", "nuclei"):
        info = reg.plugins[pid]
        assert info.status is PluginStatus.LOADED and info.trust is Trust.COMMUNITY, info.error


# ------------------------------------------------------------------ uçtan uca (sahte araç)
@pytest.fixture
def app_with_plugins(isolated_home: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Application]:
    trust = TrustStore(Config())
    trust.add_dev(SUBFINDER)
    trust.add_dev(NUCLEI)
    monkeypatch.setenv(
        "ORBIS_TOOLS_SUBFINDER_EXECUTABLE", str(SUBFINDER / "tests" / "fake_tool" / "subfinder")
    )
    monkeypatch.setenv(
        "ORBIS_TOOLS_NUCLEI_EXECUTABLE", str(NUCLEI / "tests" / "fake_tool" / "nuclei")
    )
    app = Application(resolver=static_resolver({}))
    app.workspaces.init("lab")
    yield app
    app.close()


def run(app: Application, tool: str, request: ScanRequest, approved: str = "--yes"):  # type: ignore[no-untyped-def]
    prepared = asyncio.run(app.scans.prepare(tool, request))
    assert prepared.allowed, prepared.rejection
    return prepared, asyncio.run(app.scans.execute(prepared, approved_via=approved))


def test_subfinder_names_are_candidates(app_with_plugins: Application) -> None:
    app = app_with_plugins
    app.scope.add_rule(app.scope.build_rule("example.com", RuleAction.INCLUDE, (TestType.PASSIVE,)))
    _, outcome = run(app, "subfinder", ScanRequest(("example.com",)))
    assert outcome.state is ScanState.COMPLETED
    with app.db.session() as s:
        names = {h.name: h.scope_status for h in s.scalars(select(Hostname))}
    assert names == {"www.example.com": "candidate", "dev.example.com": "candidate"}
    # Adaylar hiçbir önerinin girdisi değildir
    targets = {sug.target for sug in app.suggestions.compute({"nuclei", "dnsx", "httpx", "nmap"})}
    assert not {"www.example.com", "dev.example.com"} & targets


def test_nuclei_findings_and_strong_confirmation(app_with_plugins: Application) -> None:
    app = app_with_plugins
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.10", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    _, outcome = run(app, "nuclei", ScanRequest((URL,)))
    assert outcome.state is ScanState.COMPLETED
    with app.db.session() as s:
        found = {
            f.type: (f.severity, f.confidence)
            for f in s.scalars(select(Finding))
            if f.type.startswith("nuclei:")
        }
    # Varsayılan profil: yalnızca info, müdahaleci şablon yok (teknoloji gözlemi ayrıca çekirdek
    # kuralıyla "version-disclosure" bulgusunu tetikler; o çekirdeğin işi)
    assert found == {
        "nuclei:orbis-lab-nginx": ("info", "firm"),
        "nuclei:orbis-lab-title": ("info", "firm"),
    }
    assert "nginx" in {t.name for t in app.inventory.technologies()}

    # Müdahaleci profil: kapsam intrusive testine izin vermiyorsa reddedilir
    p = asyncio.run(app.scans.prepare("nuclei", ScanRequest((URL,), "intrusive")))
    assert not p.allowed
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.10/32", RuleAction.INCLUDE, (TestType.INTRUSIVE,))
    )
    p = asyncio.run(app.scans.prepare("nuclei", ScanRequest((URL,), "intrusive")))
    assert p.allowed and p.needs_strong_confirmation
    with pytest.raises(Exception, match=r"(?i)onay|confirm"):
        asyncio.run(app.scans.execute(p, approved_via="--yes"))  # toplu onay yetmez
    outcome = asyncio.run(app.scans.execute(p, approved_via="interactive-strong"))
    assert outcome.state is ScanState.COMPLETED
    with app.db.session() as s:
        found = {f.type: f.severity for f in s.scalars(select(Finding))}
    assert found["nuclei:orbis-lab-intrusive-marker"] == "medium"
    assert found["nuclei:orbis-lab-backup-dir"] == "low"


# ------------------------------------------------------------------ çekirdek yalıtımı
def test_isolation_check() -> None:
    spec = importlib.util.spec_from_file_location(
        "check_plugin_isolation", REPO / "scripts" / "check_plugin_isolation.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.violations(["plugins/orbis-nuclei/x.py", "docs/a.md", "tests/unit/t.py"]) == []
    assert mod.violations(["src/orbis/core/x.py", "docs/a.md"]) == []  # çekirdek PR'ı serbest
    assert mod.violations(["plugins/orbis-nuclei/x.py", "src/orbis/sdk/y.py"]) == [
        "src/orbis/sdk/y.py"
    ]


@pytest.mark.parametrize("root", [SUBFINDER, NUCLEI], ids=lambda p: p.name)
def test_plugins_import_only_sdk(root: Path) -> None:
    import re

    for path in (root / "src").rglob("*.py"):
        for module in re.findall(r"^(?:from|import) (orbis[\w.]*)", path.read_text(), re.M):
            assert module == "orbis.sdk" or not module.startswith("orbis."), (path, module)
