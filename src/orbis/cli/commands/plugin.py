"""``orbis plugin``: list, validate, dev, install, revoke (spec 6.5; Faz 6).

``install`` hiçbir şey indirmez: yalnızca pip/uv ile **zaten kurulu** bir paketi keşfeder,
açık uyarıyı gösterir ve onayı (dağıtım adı + sürüm) kaydeder. Onaylanmamış bir harici
plugin'in kodu hiçbir zaman içe aktarılmaz.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from dataclasses import asdict, dataclass, field
from importlib.metadata import Distribution, PackageNotFoundError, distribution
from pathlib import Path

import typer
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from orbis.cli.exit_codes import ExitCode
from orbis.cli.render.console import console, safe
from orbis.cli.state import STATE, emit_json
from orbis.core.exceptions import InputError, OrbisError, PluginNotInstalledError
from orbis.core.models.enums import Trust
from orbis.i18n import _
from orbis.plugins.health import Health
from orbis.plugins.manager import (
    ENTRY_POINT_GROUP,
    PluginInfo,
    PluginRegistry,
    PluginStatus,
    local_entry_points,
)
from orbis.plugins.manifest import load_manifest, load_manifest_with_warnings
from orbis.plugins.trust import TrustStore, normalize_dist
from orbis.sdk.testing import Status, check_plugin

app = typer.Typer(help=_("Plugin'ler: keşif, doğrulama, onay."), no_args_is_help=True)

STATUS_STYLE = {
    PluginStatus.LOADED: ("✔", "green"),
    PluginStatus.PENDING: ("⏸", "yellow"),
    PluginStatus.REJECTED: ("✖", "red"),
}
HEALTH_STYLE = {
    Health.OK: ("✔ OK", "green"),
    Health.WARN: ("⚠ WARN", "yellow"),
    Health.MISS: ("✖ MISS", "red"),
    Health.FAIL: ("✖ FAIL", "red"),
}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".tox", "build", "dist"}


def _audit(event: str, **data: object) -> None:
    """Onay kullanıcı genelidir (config.toml); aktif bir workspace varsa onun audit log'una da
    yazılır."""
    with contextlib.suppress(OrbisError):
        STATE.app.audit.write(event, **data)


def _registry() -> PluginRegistry:
    a = STATE.app
    return PluginRegistry(a.knowledge, a.config)


def plugin_json(p: PluginInfo, health: str | None = None) -> dict[str, object]:
    return {
        "id": p.id,
        "version": p.version,
        "source": p.source,
        "dist": p.dist,
        "trust": p.trust.value,
        "status": p.status.value,
        "plugin_api": p.plugin_api,
        "health": health,
        "error_code": p.error_code,
        "error": p.error,
        "fix": p.fix,
        "warnings": p.warnings,
    }


def _status_text(p: PluginInfo) -> Text:
    mark, style = STATUS_STYLE[p.status]
    label = {
        PluginStatus.LOADED: _("yüklendi"),
        PluginStatus.PENDING: _("onay bekliyor"),
        PluginStatus.REJECTED: _("reddedildi"),
    }[p.status]
    t = Text(f"{mark} {label}", style=style)
    if p.error_code:
        t.append(f" {p.error_code}", style=style)
    return t


@app.command("list")
def list_cmd(
    health: bool = typer.Option(
        True, "--health/--no-health", help=_("Araç sağlığını da kontrol et (sürüm sorgusu)")
    ),
) -> None:
    """Plugin'ler: kimlik, sürüm, kaynak, güven, plugin_api, sağlık ve durum."""
    reg = STATE.app.plugins
    reports = asyncio.run(STATE.app.health()) if health else {}
    rows = list(reg.all())
    if STATE.json:
        emit_json(
            [plugin_json(p, reports[p.id].status.value if p.id in reports else None) for p in rows]
        )
        return
    t = Table(header_style="bold")
    for col in ("ID", _("Sürüm"), _("Kaynak"), _("Güven"), "plugin_api", _("Sağlık"), _("Durum")):
        t.add_column(col)
    for p in rows:
        rep = reports.get(p.id)
        h = Text(*HEALTH_STYLE[rep.status]) if rep else Text("—")
        t.add_row(
            safe(p.id),
            safe(p.version or "—"),
            safe(p.source),
            Text(p.trust.value),
            safe(p.plugin_api or "—"),
            h,
            _status_text(p),
        )
    console.print(t)
    for p in rows:
        if p.status is not PluginStatus.LOADED:
            console.print(safe(f"{p.id}: {p.error}", "yellow" if p.fix else "red"))
            if p.fix:
                console.print(safe("  → " + p.fix, "dim"))
        for w in p.warnings:
            console.print(safe(f"⚠ {p.id}: {w}", "yellow"))


# ------------------------------------------------------------------ validate
def _manifest_files(root: Path, depth: int = 4) -> list[Path]:
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        if rel_depth >= depth:
            dirnames[:] = []
        out.extend(Path(dirpath) / f for f in filenames if f in ("manifest.yaml", "manifest.yml"))
    return sorted(out)


@dataclass
class Check:
    file: str
    ok: bool
    code: str | None = None
    error: str | None = None
    why: str | None = None
    fix: str | None = None
    summary: str = ""
    warnings: list[str] = field(default_factory=list)


def validate_path(path: Path) -> list[Check]:
    """Statik doğrulama: manifestler ve ``pyproject.toml`` entry point'leri. Plugin kodunu
    **çalıştırmaz** (içe aktarmaz)."""
    results: list[Check] = []
    if not path.exists():
        raise InputError(_("Bulunamadı: {path}").format(path=path), code="E1011")
    files = [path] if path.is_file() else _manifest_files(path)
    if path.is_dir() and (path / "pyproject.toml").is_file():
        try:
            eps = local_entry_points(path)
        except Exception as exc:  # tomllib / OS hatası
            results.append(Check("pyproject.toml", False, "E2007", str(exc)))
        else:
            if eps:
                summary = ", ".join(f"{e.name} = {e.value}" for e in eps)
                results.append(Check("pyproject.toml", True, summary=summary))
            else:
                message = _('[project.entry-points."{group}"] tanımlı değil').format(
                    group=ENTRY_POINT_GROUP
                )
                results.append(Check("pyproject.toml", False, "E2007", message))
    if not files:
        results.append(Check(str(path), False, "E2003", _("manifest.yaml bulunamadı")))
    for f in files:
        try:
            manifest, warnings = load_manifest_with_warnings(f)
        except OrbisError as exc:
            results.append(Check(str(f), False, exc.code, exc.what, exc.why, exc.fix))
            continue
        summary = (
            f"{manifest.id} {manifest.version} · plugin_api {manifest.plugin_api} · "
            f"{manifest.risk.value} · {manifest.scope_test_type.value}"
        )
        results.append(Check(str(f), True, summary=summary, warnings=warnings))
    return results


@app.command("validate")
def validate_cmd(
    path: Path = typer.Argument(..., help=_("Plugin dizini veya manifest dosyası")),
) -> None:
    """Manifest ve paket tanımını doğrula (plugin kodu çalıştırılmaz)."""
    results = validate_path(path)
    ok = all(r.ok for r in results)
    if STATE.json:
        emit_json({"ok": ok, "results": [asdict(r) for r in results]})
    else:
        for r in results:
            if r.ok:
                console.print(safe(f"✔ {r.file}: {r.summary}", "green"))
                for w in r.warnings:
                    console.print(safe(f"  ⚠ {w}", "yellow"))
            else:
                console.print(safe(f"✖ {r.code} {r.file}: {r.error}", "red"))
                for extra in (r.why, r.fix):
                    if extra:
                        console.print(safe(f"  {extra}", "dim"))
    if not ok:
        raise typer.Exit(ExitCode.ERROR)


# ------------------------------------------------------------------ test
@app.command("test")
def test_cmd(
    path: Path = typer.Argument(..., help=_("Plugin dizini (pyproject.toml)")),
    update_golden: bool = typer.Option(
        False, "--update-golden", help=_("Golden dosyalarını parser çıktısıyla yeniden yaz")
    ),
    verified: bool = typer.Option(
        False, "--verified", help=_("verified kabul kriterleri: uyarılar da başarısızlıktır")
    ),
) -> None:
    """Plugin'i SDK sözleşme testlerinden geçir (kod bu makinede içe aktarılır, araç çalışmaz)."""
    if not (path / "pyproject.toml").is_file():
        raise InputError(_("Bulunamadı: {path}").format(path=path / "pyproject.toml"), code="E1011")
    report = check_plugin(path, update_golden=update_golden, verified=verified)
    if STATE.json:
        emit_json(report.as_dict())
    else:
        marks = {
            Status.PASS: ("✔", "green"),
            Status.WARN: ("⚠", "yellow"),
            Status.FAIL: ("✖", "red"),
        }
        for r in report.results:
            mark, style = marks[r.status]
            console.print(safe(f"{mark} {r.rule} {r.title}: {r.detail}", style))
        for written in report.golden_written:
            console.print(safe(_("Golden yazıldı: {file}").format(file=written), "cyan"))
        failed = sum(r.status is Status.FAIL for r in report.results)
        if failed:
            console.print(safe(_("{n} kural başarısız").format(n=failed), "red"))
        else:
            console.print(safe(_("Sözleşme testleri geçti"), "green"))
    if not report.ok:
        raise typer.Exit(ExitCode.ERROR)


# ------------------------------------------------------------------ dev
@app.command("dev")
def dev_cmd(
    path: Path = typer.Argument(..., help=_("Geliştirilen plugin'in dizini (pyproject.toml)")),
    off: bool = typer.Option(False, "--off", help=_("Geliştirici modundan çıkar")),
) -> None:
    """Yerel plugin'i geliştirici modunda yükle (güven: local). Kod bu makinede çalışır."""
    trust = TrustStore(STATE.app.config)
    if off:
        removed = trust.remove_dev(str(path))
        console.print(
            safe(_("✔ Geliştirici modundan çıkarıldı: {path}").format(path=path))
            if removed
            else safe(_("Geliştirici modunda değil: {path}").format(path=path), "yellow")
        )
        return
    if not (path / "pyproject.toml").is_file():
        raise InputError(
            _("{path} içinde pyproject.toml yok.").format(path=path),
            fix=_("Plugin dizinini verin (entry point'ler pyproject.toml'da tanımlı)."),
        )
    results = validate_path(path)
    failed = [r for r in results if not r.ok]
    if failed:
        for r in failed:
            console.print(safe(f"✖ {r.code} {r.file}: {r.error}", "red"))
        raise typer.Exit(ExitCode.ERROR)
    trust.add_dev(path)
    console.print(
        Panel(
            Text(
                _(
                    "Yerel geliştirme plugin'i: kodu bu makinede, platformla aynı yetkide çalışır. "
                    "Yalnızca kendi yazdığınız veya incelediğiniz kodu yükleyin."
                )
            ),
            title=_("Geliştirici modu (local)"),
            border_style="yellow",
        )
    )
    _report_loaded(_registry(), source_prefix=f"local:{path.resolve()}")


def _report_loaded(reg: PluginRegistry, *, source_prefix: str) -> None:
    rows = [p for p in reg.all() if p.source.startswith(source_prefix)]
    if STATE.json:
        emit_json([plugin_json(p) for p in rows])
        return
    for p in rows:
        line = _status_text(p)
        line.append(" ")
        line.append_text(safe(f"{p.id} {p.version or ''} ({p.trust.value})"))
        console.print(line)
        if p.error:
            console.print(
                safe(f"  {p.error}", "red" if p.status is PluginStatus.REJECTED else "yellow")
            )
        for w in p.warnings:
            console.print(safe(f"  ⚠ {w}", "yellow"))
    if any(p.status is PluginStatus.REJECTED for p in rows):
        raise typer.Exit(ExitCode.ERROR)


# ------------------------------------------------------------------ install / revoke
@app.command("install")
def install_cmd(
    dist_name: str = typer.Argument(..., help=_("pip/uv ile kurulmuş dağıtım adı")),
    yes: bool = typer.Option(False, "--yes", "-y", help=_("Uyarıyı okudum; onayla")),
) -> None:
    """Kurulu bir plugin paketini onayla (indirme yok). Onay olmadan kodu yüklenmez."""
    try:
        dist = distribution(dist_name)
    except PackageNotFoundError:
        raise PluginNotInstalledError(
            _("Paket kurulu değil: {name}").format(name=dist_name),
            why=_("orbis plugin paketlerini indirmez; yalnızca kurulu paketleri keşfeder."),
            fix=_("Önce kurun: uv pip install {name}  (veya pip install {name})").format(
                name=dist_name
            ),
        ) from None
    eps = [e for e in dist.entry_points if e.group == ENTRY_POINT_GROUP]
    if not eps:
        raise PluginNotInstalledError(
            _("{name} bir orbis plugin paketi değil.").format(name=dist_name),
            why=_("Pakette '{group}' entry point'i yok.").format(group=ENTRY_POINT_GROUP),
        )
    trust = TrustStore(STATE.app.config)
    name, version = str(dist.metadata["Name"] or dist_name), str(dist.version)
    check = trust.verify(name, version, dist)
    verified = check.ok
    level = Trust.VERIFIED if verified else Trust.COMMUNITY
    body = Text()
    body.append_text(safe(f"{name} {version}  ·  {level.value}\n", "bold"))
    for key in ("Summary", "Author", "Author-email", "Home-page"):
        if dist.metadata.get(key):
            body.append_text(safe(f"{key}: {dist.metadata[key]}\n"))
    body.append_text(
        safe("entry points: " + ", ".join(f"{e.name} = {e.value}" for e in eps) + "\n")
    )
    body.append("\n")
    for line in _permission_lines(dist):
        body.append_text(line)
    if verified:
        body.append(
            _(
                "Proje bakımcılarının incelediği sürüm (verified): kurulu dosyalar kayıttaki "
                "özetle aynı. Yine de platformla aynı yetkide çalışır."
            )
        )
        wheel = (check.entry or {}).get("wheel_sha256")
        if wheel:
            body.append("\n")
            body.append(
                _("Hash sabitli kurulum (requirements dosyasına, pip install --require-hashes):")
            )
            body.append_text(safe(f"\n  {name}=={version} --hash=sha256:{wheel}", "dim"))
    else:
        if check.status == "mismatch":
            body.append(
                _(
                    "Bu sürüm verified kaydında, ama kurulu dosyalar kayıttaki özetle uyuşmuyor "
                    "(değiştirilmiş kurulum ya da farklı derleme). Community olarak ele alınır."
                )
                + "\n",
                style="bold red",
            )
        body.append(
            _(
                "İncelenmemiş üçüncü taraf kod (community). Plugin platformla aynı süreçte ve aynı "
                "yetkide çalışır: dosyalarınızı okuyabilir, ağa çıkabilir, süreç başlatabilir. "
                "orbis bunu engellemez; yalnızca güvendiğiniz paketleri onaylayın."
            ),
            style="yellow",
        )
    console.print(Panel(body, title=_("Plugin onayı"), border_style="yellow"))
    if not yes:
        if STATE.json:
            raise InputError(_("--json ile etkileşimli onay alınamaz."), fix=_("--yes ekleyin."))
        if not typer.confirm(_("Bu paketi onaylıyor musunuz?"), default=False):
            raise typer.Exit(ExitCode.CANCELLED)
    trust.acknowledge(name, version, check.ack_token)
    _audit(
        "plugin.acknowledged",
        dist=normalize_dist(name),
        version=version,
        trust=level.value,
        files_mismatch=check.status == "mismatch",
    )
    _report_loaded(_registry(), source_prefix=f"entry_point:{normalize_dist(name)}")


def _permission_lines(dist: Distribution) -> list[Text]:
    """Paketteki manifestlerin istediği izinler (ADR-011). Kod içe aktarılmadan, yalnızca YAML
    okunarak gösterilir; v1.0'da bildirimseldir, uygulanmaz."""
    out: list[Text] = []
    for rel in dist.files or ():
        if rel.name != "manifest.yaml":
            continue
        try:
            manifest = load_manifest(Path(str(dist.locate_file(rel))))
        except OrbisError:
            continue
        perms = manifest.permissions
        if perms is None:
            line = _("{id}: izin beyanı yok.").format(id=manifest.id)
        else:
            network = perms.network if isinstance(perms.network, str) else ", ".join(perms.network)
            line = _(
                "{id} izinleri (bildirimsel; bu sürümde uygulanmaz): ağ: {network}; okuma: "
                "{read}; yazma: {write}; ortam: {env}; alt süreç: {subprocess}"
            ).format(
                id=manifest.id,
                network=network,
                read=", ".join(perms.read) or "—",
                write=", ".join(perms.write) or "—",
                env=", ".join(perms.env) or "—",
                subprocess=_("evet") if perms.subprocess else _("hayır"),
            )
        out.append(safe(line + "\n"))
    if out:
        out.append(Text("\n"))
    return out


@app.command("revoke")
def revoke_cmd(dist_name: str = typer.Argument(..., help=_("Dağıtım adı"))) -> None:
    """Bir plugin paketinin onayını geri al (kodu bir daha yüklenmez; paket kurulu kalır)."""
    trust = TrustStore(STATE.app.config)
    if trust.revoke(dist_name):
        _audit("plugin.revoked", dist=normalize_dist(dist_name))
        console.print(safe(_("✔ Onay geri alındı: {name}").format(name=dist_name), "green"))
    else:
        console.print(safe(_("Onaylı değil: {name}").format(name=dist_name), "yellow"))
