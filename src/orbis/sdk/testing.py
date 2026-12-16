"""Plugin test standardı (Faz 6; spec 16.3 "fixture + golden zorunluluğu", 18.4).

``check_plugin(dizin)`` bir plugin paketini (``pyproject.toml`` + entry point'ler) yükler ve
sözleşme kurallarını tek tek çalıştırır. ``orbis plugin test`` ve
``pytest -p orbis.sdk.pytest_plugin`` aynı kuralları kullanır.

Beklenen düzen::

    pyproject.toml                      [project.entry-points."orbis.plugins"]
    src/<paket>/manifest.yaml, adapter, parser, knowledge/{tool.yaml,params/*.yaml}
    tests/fixtures/<araç sürümü>/<ad>.<uzantı>      + <ad>.meta.yaml (tool_version, argv …)
    tests/golden/<parser@sürüm>/<araç sürümü>/<ad>.json

Kurallar (``id``: ne denetlenir):

==========  ==================================================================================
SDK001      pyproject'te ``orbis.plugins`` entry point'i var
SDK002      manifest geçerli ve ``plugin_api`` uyumlu (E2003/E2005)
SDK003      plugin yalnızca ``orbis.sdk`` içe aktarıyor (iç modüller sözleşme değil)
SDK004      entry point yükleniyor ve Adapter sözleşmesi (id = manifest.id, build/explain/…)
SDK005      ``build()`` saf: aynı istek → aynı argv; süreç, ağ ve dosya yazma yok
SDK006      shell yok: argv listesi, kabuk ya da ``-c`` ile komut dizesi yok
SDK007      ``-`` ile başlayan ve kabuk meta karakterli hedefler reddediliyor (T1, T2)
SDK008      yasak bayraklar ham argümanda reddediliyor; ``forbidden_raw_flags`` beyan edilmiş
SDK009      hedefler argv'de ``--`` ayracından sonra ya da hedef bayrağının değeri olarak
SDK010      coverage beyanı var ve her hedef için talep üretiliyor
SDK011      argv'deki her seçenek için KB girdisi var (``tool.yaml`` dahil)
SDK012      manifestteki birincil parser çözülebiliyor
SDK013      fixture var ve her fixture'ın ``meta.yaml``'ı araç sürümünü veriyor (verified: ≥2 sürüm)
SDK014      her fixture'ın golden'ı var ve parser çıktısı golden ile aynı
SDK015      "host'a hazır": her profilin ``CommandSpec``'i ve her fixture'ın gözlemleri JSON'a gidip
            aynen geri geliyor (plugin ayrı süreçte çalıştırılabilir; ADR-010)
==========  ==================================================================================
"""

from __future__ import annotations

import ast
import contextlib
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any
from unittest import mock

import yaml

from orbis.adapters.base import Adapter, CommandSpec, ScanRequest
from orbis.adapters.common import NO_EXPLANATION
from orbis.core.exceptions import OrbisError
from orbis.i18n import N_, _, translate
from orbis.parsers.base import ParseContext, Parser, get_parser
from orbis.plugins.manager import LocalEntryPoint, local_entry_points
from orbis.plugins.manifest import Manifest, load_manifest_with_warnings
from orbis.plugins.wire import observation_roundtrip_problem, spec_roundtrip_problem

SAMPLE_TARGETS = {
    "ip": "192.0.2.10",
    "cidr": "192.0.2.0/30",
    "hostname": "app.example.com",
    "url": "http://192.0.2.10:8080/",
}
HOSTILE_TARGETS = ("-oX/tmp/pwn", "--help", "192.0.2.10;id", "$(id)", "`id`", "a b")
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish", "csh", "cmd", "powershell", "pwsh"})
FIXTURE_SKIP = (".meta.yaml", ".argv")
RULES: dict[str, str] = {
    "SDK001": N_("entry point"),
    "SDK002": N_("manifest"),
    "SDK003": N_("içe aktarımlar"),
    "SDK004": N_("adaptör sözleşmesi"),
    "SDK005": N_("saf build()"),
    "SDK006": N_("shell yok"),
    "SDK007": N_("düşmanca hedef"),
    "SDK008": N_("yasak bayraklar"),
    "SDK009": N_("hedef yeri"),
    "SDK010": N_("coverage"),
    "SDK011": N_("KB girdileri"),
    "SDK012": N_("parser"),
    "SDK013": N_("fixture"),
    "SDK014": N_("golden"),
    "SDK015": N_("serileştirme"),
}


class Status(StrEnum):
    PASS = "pass"  # noqa: S105
    WARN = "warn"
    FAIL = "fail"


@dataclass
class RuleResult:
    rule: str
    status: Status
    detail: str = ""
    title: str = ""

    def __post_init__(self) -> None:
        if not self.title:
            self.title = translate(RULES[self.rule])


def _result(rule: str, problems: list[str], ok_detail: str) -> RuleResult:
    unique = list(dict.fromkeys(problems))
    if unique:
        return RuleResult(rule, Status.FAIL, "; ".join(unique))
    return RuleResult(rule, Status.PASS, ok_detail)


@dataclass
class ContractReport:
    root: str
    plugin_id: str | None = None
    results: list[RuleResult] = field(default_factory=list)
    golden_written: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.status is not Status.FAIL for r in self.results)

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["ok"] = self.ok
        return out


class _Guard:
    """``build`` sırasında süreç ve ağ çağrılarını yakalar (çağrılırsa kayıt + istisna)."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def _deny(self, name: str) -> Callable[..., Any]:
        def deny(*_a: object, **_k: object) -> Any:
            self.calls.append(name)
            raise PermissionError(_("build() içinde {name} çağrıldı").format(name=name))

        return deny

    @contextlib.contextmanager
    def active(self) -> Iterator[None]:
        # subprocess burada içe aktarılmaz (ADR-003); mock dize hedefiyle yamalar.
        targets = (
            "subprocess.Popen",
            "subprocess.run",
            "os.system",
            "os.posix_spawn",
            "os.fork",
            "asyncio.create_subprocess_exec",
            "asyncio.create_subprocess_shell",
            "socket.create_connection",
            "socket.getaddrinfo",
            "socket.socket.connect",
        )
        with contextlib.ExitStack() as stack:
            for target in targets:
                with contextlib.suppress(AttributeError):
                    stack.enter_context(mock.patch(target, self._deny(target)))
            yield


# ------------------------------------------------------------------ ana giriş
def check_plugin(
    root: Path, *, update_golden: bool = False, verified: bool = False
) -> ContractReport:
    """``verified=True``: ``verified`` kabul kriterleri (18.4) — uyarılar da başarısızlıktır
    (ör. tek araç sürümü, kullanımdan kalkan ``plugin_api``)."""
    report = _check(root.resolve(), update_golden=update_golden)
    if verified:
        for r in report.results:
            if r.status is Status.WARN:
                r.status = Status.FAIL
                r.detail = _("{detail} (verified: uyarıya izin yok)").format(detail=r.detail)
    return report


def _check(root: Path, *, update_golden: bool) -> ContractReport:
    report = ContractReport(str(root))
    add = report.results.append

    # SDK001
    try:
        eps = local_entry_points(root)
    except (OSError, ValueError) as exc:
        add(RuleResult("SDK001", Status.FAIL, str(exc)))
        return report
    if not eps:
        message = _('[project.entry-points."{group}"] tanımlı değil').format(group="orbis.plugins")
        add(RuleResult("SDK001", Status.FAIL, message))
        return report
    add(RuleResult("SDK001", Status.PASS, ", ".join(e.name for e in eps)))

    # SDK002
    manifests = _manifest_files(root)
    manifest: Manifest | None = None
    if not manifests:
        add(RuleResult("SDK002", Status.FAIL, _("manifest.yaml bulunamadı")))
    for path in manifests:
        try:
            manifest, warnings = load_manifest_with_warnings(path)
        except OrbisError as exc:
            add(RuleResult("SDK002", Status.FAIL, f"{exc.code} {exc.what}"))
            continue
        detail = f"{manifest.id} {manifest.version} · plugin_api {manifest.plugin_api}"
        status = Status.WARN if warnings else Status.PASS
        add(RuleResult("SDK002", status, "; ".join([detail, *warnings])))

    # SDK003
    add(_rule_imports(root))

    # SDK004
    adapter = _load(eps[0], report)
    if adapter is None:
        return report
    report.plugin_id = adapter.id
    manifest = adapter.manifest

    # SDK005–SDK011
    specs: list[CommandSpec] = []
    with tempfile.TemporaryDirectory(prefix="orbis-plugin-test-") as tmp:
        tmp_path = Path(tmp)
        specs = _rule_build(adapter, tmp_path, report)
        if specs:
            report.results.extend(_rules_on_specs(adapter, specs, tmp_path))
        else:
            for rule in ("SDK006", "SDK007", "SDK008", "SDK009", "SDK010", "SDK011"):
                add(RuleResult(rule, Status.FAIL, _("build() çalışmadı (SDK005)")))

    # SDK012–SDK014
    parser = _rule_parser(adapter, report)
    _rule_fixtures(root, manifest, parser, report, update_golden=update_golden)

    # SDK015
    report.results.append(_rule_serializable(root, specs, parser))
    return report


def _rule_serializable(root: Path, specs: list[CommandSpec], parser: Parser | None) -> RuleResult:
    """SDK015: plugin sınırını geçen veri JSON'a gidip aynen geri gelmeli ("host'a hazır")."""
    problems: list[str] = []
    for spec in specs:
        if (p := spec_roundtrip_problem(spec)) is not None:
            problems.append(
                _("CommandSpec ({argv}): {problem}").format(argv=spec.argv[0], problem=p)
            )
    observed = 0
    fx_root = root / "tests" / "fixtures"
    if parser is not None and fx_root.is_dir():
        for fx in sorted(fx_root.rglob("*")):
            if not fx.is_file() or fx.name.endswith(FIXTURE_SKIP):
                continue
            try:
                result = parser.parse(fx, ParseContext(scan_id="sdk015"))
            except Exception:  # noqa: S112 — parser istisnası SDK014'te raporlanır
                continue
            for obs in result.observations:
                observed += 1
                if (p := observation_roundtrip_problem(obs)) is not None:
                    problems.append(
                        _("{file}: gözlem JSON'a gidip aynen gelmiyor: {problem}").format(
                            file=fx.relative_to(root), problem=p
                        )
                    )
    if not specs:
        problems.append(_("build() çalışmadı (SDK005)"))
    ok = _("{n} komut, {m} gözlem JSON'a gidip aynen geliyor").format(n=len(specs), m=observed)
    return _result("SDK015", problems[:10], ok)


def _manifest_files(root: Path) -> list[Path]:
    skip = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", "tests"}
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".")]
        out.extend(Path(dirpath) / f for f in filenames if f in ("manifest.yaml", "manifest.yml"))
    return sorted(out)


def _source_files(root: Path) -> list[Path]:
    src = root / "src"
    base = src if src.is_dir() else root
    return sorted(
        p
        for p in base.rglob("*.py")
        if not any(part in {"tests", ".venv", "venv", "build"} for part in p.parts)
    )


def _rule_imports(root: Path) -> RuleResult:
    bad: list[str] = []
    for path in _source_files(root):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            return RuleResult("SDK003", Status.FAIL, f"{path.name}: {exc}")
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            for name in names:
                if (name == "orbis" or name.startswith("orbis.")) and not (
                    name == "orbis.sdk" or name.startswith("orbis.sdk.")
                ):
                    bad.append(f"{path.relative_to(root)}:{getattr(node, 'lineno', 0)} {name}")
    if bad:
        message = _("iç modül içe aktarılıyor (yalnızca orbis.sdk): {where}")
        return RuleResult("SDK003", Status.FAIL, message.format(where=", ".join(bad[:5])))
    return RuleResult("SDK003", Status.PASS, _("yalnızca orbis.sdk"))


def _load(ep: LocalEntryPoint, report: ContractReport) -> Any:
    # Aynı paket adının önceki bir kopyası (ör. başka bir dizin) önbellekte kalmasın.
    unload_modules(ep.value.partition(":")[0].strip().split(".")[0])
    try:
        factory = ep.load()
        adapter = factory(knowledge=None, executable=None)
    except KeyboardInterrupt:
        raise
    except BaseException as exc:
        report.results.append(RuleResult("SDK004", Status.FAIL, f"{type(exc).__name__}: {exc}"))
        return None
    manifest = getattr(adapter, "manifest", None)
    problems = []
    if not isinstance(manifest, Manifest):
        problems.append(_("'manifest' doğrulanmış bir Manifest değil"))
    if not isinstance(adapter, Adapter):
        problems.append(_("build/explain/coverage eksik"))
    elif isinstance(manifest, Manifest) and adapter.id != manifest.id:
        problems.append(f"id {adapter.id!r} ≠ manifest.id {manifest.id!r}")
    if problems:
        report.results.append(RuleResult("SDK004", Status.FAIL, "; ".join(problems)))
        return None
    report.results.append(RuleResult("SDK004", Status.PASS, adapter.id))
    return adapter


def _requests(adapter: Any, tmp: Path) -> list[ScanRequest]:
    manifest: Manifest = adapter.manifest
    target = SAMPLE_TARGETS[manifest.target_kinds[0]]
    options: dict[str, object] = {}
    if manifest.requires_wordlist:
        wordlist = tmp / "wordlist.txt"
        wordlist.write_text("admin\n")
        options["wordlist"] = str(wordlist)
    return [
        ScanRequest(targets=(target,), profile=name, options=options) for name in manifest.profiles
    ]


def _rule_build(adapter: Any, tmp: Path, report: ContractReport) -> list[CommandSpec]:
    workdir = tmp / "scan"
    workdir.mkdir()
    guard = _Guard()
    specs: list[CommandSpec] = []
    problems: list[str] = []
    for request in _requests(adapter, tmp):
        try:
            with guard.active():
                first = adapter.build(request, workdir)
                second = adapter.build(request, workdir)
        except PermissionError as exc:
            problems.append(str(exc))
            continue
        except Exception as exc:
            problems.append(f"{request.profile}: {type(exc).__name__}: {exc}")
            continue
        if not isinstance(first, CommandSpec):
            problems.append(
                _("{profile}: build() CommandSpec döndürmedi").format(profile=request.profile)
            )
            continue
        if first.argv != second.argv:
            problems.append(
                _("{profile}: aynı istek farklı argv üretti").format(profile=request.profile)
            )
        specs.append(first)
    leftovers = sorted(p.name for p in workdir.iterdir())
    if leftovers:
        problems.append(
            _("build() çalışma dizinine yazdı: {files}").format(files=", ".join(leftovers))
        )
    if guard.calls:
        problems.append(
            _("süreç/ağ çağrısı: {calls}").format(calls=", ".join(sorted(set(guard.calls))))
        )
    ok = _("{n} profil, deterministik, yan etkisiz").format(n=len(specs))
    report.results.append(_result("SDK005", problems, ok))
    return specs if not problems else []


def _rules_on_specs(adapter: Any, specs: list[CommandSpec], tmp: Path) -> list[RuleResult]:
    out: list[RuleResult] = []
    manifest: Manifest = adapter.manifest
    workdir = tmp / "scan"

    # SDK006 shell yok
    shell_problems: list[str] = []
    for spec in specs:
        exe = Path(spec.argv[0]).name
        if exe in SHELLS or exe == "env" or spec.argv[1:2] == ("-c",):
            shell_problems.append(
                _("kabuk üzerinden çalıştırma: {argv}").format(argv=" ".join(spec.argv[:3]))
            )
        elif exe != manifest.tool.executable:
            shell_problems.append(_("argv[0] {exe!r} ≠ manifest tool.executable").format(exe=exe))
    out.append(_result("SDK006", shell_problems, _("argv listesi, doğrudan araç")))

    # SDK007 düşmanca hedefler
    accepted: list[str] = []
    base = _requests(adapter, tmp)[0]
    for hostile in HOSTILE_TARGETS:
        try:
            adapter.build(ScanRequest((hostile,), base.profile, base.options), workdir)
        except OrbisError:
            continue
        except Exception as exc:
            accepted.append(
                _("{value!r} → {error} (InputError bekleniyordu)").format(
                    value=hostile, error=type(exc).__name__
                )
            )
            continue
        accepted.append(_("{value!r} kabul edildi").format(value=hostile))
    ok = _("{n} değer reddedildi").format(n=len(HOSTILE_TARGETS))
    out.append(_result("SDK007", accepted, ok))

    # SDK008 yasak bayraklar
    problems: list[str] = []
    if not manifest.forbidden_raw_flags:
        problems.append(_("manifestte forbidden_raw_flags boş"))
    forbidden = set(manifest.forbidden_raw_flags)
    for name, profile in manifest.profiles.items():
        for arg in profile.args:
            if arg.split("=", 1)[0] in forbidden:
                problems.append(
                    _("{profile} profilinde yasak bayrak: {flag}").format(profile=name, flag=arg)
                )
    for flag in ["-oX", "-o", *manifest.forbidden_raw_flags[:5]]:
        try:
            adapter.build(
                ScanRequest(base.targets, "custom", base.options, raw_args=(flag, "out.x")),
                workdir,
            )
        except OrbisError:
            continue
        except Exception as exc:
            problems.append(f"{flag}: {type(exc).__name__}")
            continue
        problems.append(_("ham argümanda {flag} kabul edildi").format(flag=flag))
    ok = _("{n} bayrak beyan edilmiş").format(n=len(manifest.forbidden_raw_flags))
    out.append(_result("SDK008", problems, ok))

    # SDK009 hedeflerin yeri
    placement: list[str] = []
    for spec in specs:
        argv = list(spec.argv)
        sep = argv.index("--") if "--" in argv else None
        tflag: str | None = getattr(adapter, "target_flag", None)
        for target in spec.targets:
            positions = [i for i, a in enumerate(argv) if a == target]
            placed = any(
                (sep is not None and i > sep)
                or (tflag is not None and i > 0 and argv[i - 1] == tflag)
                for i in positions
            )
            if not placed:
                placement.append(
                    _("{target!r} '--' sonrasında veya hedef bayrağıyla değil").format(
                        target=target
                    )
                )
    out.append(_result("SDK009", placement, _("hedefler seçenek olarak yorumlanamaz")))

    # SDK010 coverage
    cov_problems: list[str] = []
    if not manifest.coverage:
        cov_problems.append(_("manifestte coverage beyanı yok"))
    for spec in specs:
        claims = adapter.coverage(spec)
        covered = {c.target for c in claims}
        missing = [t for t in spec.targets if t not in covered]
        if missing:
            cov_problems.append(
                _("coverage talebi olmayan hedef: {targets}").format(targets=", ".join(missing))
            )
    out.append(_result("SDK010", cov_problems, ", ".join(c.check for c in manifest.coverage)))

    # SDK011 KB
    kb_problems: list[str] = []
    kb = getattr(adapter, "kb", None)
    if kb is None or kb.tool(adapter.id) is None:
        kb_problems.append(_("KB tool.yaml yok (manifest.knowledge)"))
    for spec in specs:
        for e in adapter.explain(spec):
            if e.summary == NO_EXPLANATION:
                kb_problems.append(_("KB girdisi yok: {token}").format(token=e.token))
    out.append(_result("SDK011", kb_problems, _("tüm seçenekler açıklanmış")))
    return out


def _rule_parser(adapter: Any, report: ContractReport) -> Parser | None:
    ref = adapter.manifest.output["primary"].parser
    own = {f"{p.id}@{p.version}": p for p in getattr(adapter, "parsers", ()) or ()}
    parser: Parser | None = own.get(ref)
    if parser is None:
        # Yalnızca çekirdek parser'lar: başka bir plugin'in kaydettiği parser bu plugin'in
        # kurulu olmadığı makinede yoktur.
        try:
            parser = get_parser(ref)
        except OrbisError:
            parser = None
        if parser is not None and not type(parser).__module__.startswith("orbis.parsers."):
            parser = None
    if parser is None:
        report.results.append(
            RuleResult(
                "SDK012",
                Status.FAIL,
                _("{ref} adaptörün parsers listesinde yok").format(ref=ref),
            )
        )
    else:
        source = "plugin" if ref in own else _("çekirdek")
        report.results.append(RuleResult("SDK012", Status.PASS, f"{ref} ({source})"))
    return parser


def render(parser: Parser, fixture: Path, meta: dict[str, Any]) -> dict[str, Any]:
    hint = tuple(str(h) for h in meta.get("target_hint", []) or [])
    r = parser.parse(fixture, ParseContext(scan_id="golden", target_hint=hint))
    return {
        "status": r.status.value,
        "tool_version": r.tool_version,
        "warnings": r.warnings,
        "observations": [o.as_dict() for o in r.observations],
    }


def _rule_fixtures(
    root: Path,
    manifest: Manifest,
    parser: Parser | None,
    report: ContractReport,
    *,
    update_golden: bool,
) -> None:
    fx_root = root / "tests" / "fixtures"
    fixtures = sorted(
        p for p in fx_root.rglob("*") if p.is_file() and not p.name.endswith(FIXTURE_SKIP)
    )
    if not fixtures:
        report.results.append(
            RuleResult("SDK013", Status.FAIL, _("tests/fixtures/<sürüm>/ altında fixture yok"))
        )
        report.results.append(RuleResult("SDK014", Status.FAIL, _("fixture yok")))
        return
    versions: set[str] = set()
    meta_problems: list[str] = []
    metas: dict[Path, dict[str, Any]] = {}
    for fx in fixtures:
        meta_path = fx.with_name(fx.name.split(".")[0] + ".meta.yaml")
        if not meta_path.is_file():
            meta_problems.append(_("{file}: meta.yaml yok").format(file=fx.relative_to(root)))
            metas[fx] = {}
            continue
        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
        metas[fx] = meta
        if not meta.get("tool_version"):
            meta_problems.append(
                _("{file}: tool_version yok").format(file=meta_path.relative_to(root))
            )
        else:
            versions.add(str(meta["tool_version"]))
    if meta_problems:
        status: Status = Status.FAIL
        detail = "; ".join(meta_problems)
    elif len(versions) < 2:
        status = Status.WARN
        detail = _(
            "{n} fixture, araç sürümü: {versions} — verified için en az iki araç sürümü gerekir"
        ).format(n=len(fixtures), versions=", ".join(sorted(versions)))
    else:
        status = Status.PASS
        detail = _("{n} fixture, araç sürümleri: {versions}").format(
            n=len(fixtures), versions=", ".join(sorted(versions))
        )
    report.results.append(RuleResult("SDK013", status, detail))

    if parser is None:
        report.results.append(RuleResult("SDK014", Status.FAIL, _("parser yok (SDK012)")))
        return
    ref = manifest.output["primary"].parser
    golden_root = root / "tests" / "golden" / ref
    problems: list[str] = []
    for fx in fixtures:
        rel = fx.relative_to(fx_root)
        golden = golden_root / rel.parent / (rel.name.split(".")[0] + ".json")
        try:
            data = render(parser, fx, metas[fx])
        except Exception as exc:  # parser çökmemeli; çökerse sözleşme ihlali
            problems.append(
                _("{file}: parser istisnası {error}").format(
                    file=rel, error=f"{type(exc).__name__}: {exc}"
                )
            )
            continue
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if update_golden:
            if not golden.is_file() or golden.read_text(encoding="utf-8") != text:
                golden.parent.mkdir(parents=True, exist_ok=True)
                golden.write_text(text, encoding="utf-8")
                report.golden_written.append(str(golden.relative_to(root)))
            continue
        if not golden.is_file():
            problems.append(
                _("{file}: golden yok ({golden})").format(file=rel, golden=golden.relative_to(root))
            )
        elif golden.read_text(encoding="utf-8") != text:
            problems.append(_("{file}: parser çıktısı golden'dan farklı").format(file=rel))
    ok = _("{n} fixture golden ile aynı").format(n=len(fixtures))
    report.results.append(_result("SDK014", problems, ok))


def copy_tree(src: Path, dst: Path) -> Path:
    """Testler için: plugin dizinini önbellekler olmadan kopyalar."""
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return dst


def unload_modules(prefix: str) -> None:
    """Aynı modül adıyla farklı kopyaları denerken önceki içe aktarımı unut."""
    for name in [m for m in sys.modules if m == prefix or m.startswith(prefix + ".")]:
        del sys.modules[name]
