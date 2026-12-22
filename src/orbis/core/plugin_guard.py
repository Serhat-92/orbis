"""Plugin çıktısı güvenilmez veridir (ADR-013).

Kapsam kararı çekirdekte verilir, ama çalıştırılacak argv'yi adaptörün ``build()``'i, kaydedilecek
gözlemleri parser'ın ``parse()``'ı üretir. Çekirdek ikisini de **kullanmadan önce** yeniden
doğrular; bir plugin hatası (ya da kötü niyet) kapsam kararı verilmemiş bir hedefe dokunamaz,
riski düşüremez, ortam değişkeniyle yol enjekte edemez, sınırsız veri yazamaz.

Sınır (ADR-013 "Sonuçlar"): plugin bugün orbis ile aynı süreçte çalışır; kötü niyetli bir plugin
bu modülü de değiştirebilir. Tam etki ADR-010 (ayrı süreç) ile gelir. Araca özgü seçenek
değerlerinin anlamı genel kurallarla bilinemez; kural bu yüzden şudur: **hedef benzeri bir değer
yalnızca hedef yerinde ya da çekirdeğin kendi eklediği bir değer olarak görünebilir.**
"""

from __future__ import annotations

import ipaddress
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from orbis.adapters.base import CommandSpec, ScanRequest
from orbis.adapters.nmap.nse import NSE_PROFILE_EXPRESSION, nse_tokens
from orbis.core.exceptions import OrbisError
from orbis.core.models.enums import Risk, TestType
from orbis.core.models.observation import (
    OBS_DNS,
    OBS_ENDPOINT,
    OBS_FINDING,
    OBS_HOST,
    OBS_HOSTNAME,
    OBS_OS_GUESS,
    OBS_SCANINFO,
    OBS_SCRIPT,
    OBS_SERVICE,
    OBS_TECHNOLOGY,
    Observation,
)
from orbis.execution.validation import _matches_flag, validate_raw_args
from orbis.i18n import _
from orbis.normalize import classify_target
from orbis.plugins.manifest import FORBIDDEN_PROFILE_FLAGS, Manifest

# Plugin'in isteyebileceği ortam değişkenleri: yol ya da yükleyici etkisi olmayanlar. Bunlara ek
# olarak aracın kendi adını taşıyan değişkenler (ör. DISABLE_NUCLEI_…) ve manifestin
# ``permissions.env`` ile beyan ettikleri. Aşağıdaki öneklere uyanlar beyan edilse de reddedilir:
# yürütülen programı, yüklenen kütüphaneyi ya da ağ yolunu değiştirirler.
ALLOWED_ENV = frozenset({"LANG", "LC_ALL", "NO_COLOR", "TERM", "COLUMNS"})
DANGEROUS_ENV = frozenset({"PATH", "HOME", "TMPDIR", "SHELL", "IFS", "ENV", "BASH_ENV", "CDPATH"})
DANGEROUS_ENV_PREFIXES = ("LD_", "DYLD_", "PYTHON", "PERL5", "RUBY", "NODE_", "GCONV", "GIT_")
DANGEROUS_ENV_SUFFIXES = ("PATH", "_PROXY", "_proxy")

# Gözlem sınırları (T3): bir taramanın kaydedebileceği en çok gözlem ve tek bir gözlemin boyutu.
MAX_OBSERVATIONS = 100_000
MAX_KEY_LEN = 2048
MAX_LOCATOR_LEN = 1024
MAX_STRING_LEN = 64 * 1024
MAX_ATTRIBUTES_BYTES = 256 * 1024
MAX_DEPTH = 6

KNOWN_TYPES = frozenset(
    {
        OBS_SCANINFO,
        OBS_HOST,
        OBS_HOSTNAME,
        OBS_SERVICE,
        OBS_OS_GUESS,
        OBS_SCRIPT,
        OBS_ENDPOINT,
        OBS_DNS,
        OBS_TECHNOLOGY,
        OBS_FINDING,
    }
)
# Envanterin türetme sırasında doğrudan okuduğu nitelikler (storage/repositories/inventory.py).
REQUIRED_ATTRIBUTES: Mapping[str, tuple[str, ...]] = {
    OBS_HOST: ("ip",),
    OBS_SERVICE: ("ip", "transport", "port"),
    OBS_ENDPOINT: ("url",),
    OBS_TECHNOLOGY: ("url", "name"),
    OBS_FINDING: ("type", "title", "location"),
}

# Dosya adı gibi görünen değerler (raw.xml, out.json …) ad benzeri sayılmaz.
_FILE_SUFFIXES = frozenset(
    [
        "xml",
        "json",
        "jsonl",
        "txt",
        "yaml",
        "yml",
        "log",
        "csv",
        "html",
        "htm",
        "out",
        "gnmap",
        "lst",
        "conf",
        "cfg",
        "ini",
        "md",
        "gz",
        "tgz",
        "zip",
    ]
)
_HOSTNAME = re.compile(
    r"^(?=.{4,253}\.?$)(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}\.?$",
    re.IGNORECASE,
)


class PluginOutputError(OrbisError):
    """Plugin'in ürettiği komut çekirdeğin doğrulamasından geçmedi (ADR-013)."""

    code = "E2009"


def looks_like_target(value: str) -> bool:
    """URL, IP, CIDR, ``IP:port`` ya da ad benzeri değer mi? Yollar ve dosya adları değil."""
    v = value.strip()
    if not v or "\x00" in v or v.startswith("-"):  # bayrak; değeri ayrıca denetlenir
        return False
    if "://" in v:
        return True
    if "/" in v and not _is_network(v):
        return False
    if _is_network(v) or _is_address(v):
        return True
    if not _HOSTNAME.match(v):
        return False
    last = v.rstrip(".").rsplit(".", 1)[-1].lower()
    return last not in _FILE_SUFFIXES and not last.isdigit()


def _is_address(v: str) -> bool:
    host = v
    if v.startswith("[") and "]" in v:
        host = v[1 : v.index("]")]
    elif v.count(":") == 1:
        host = v.split(":", 1)[0]
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _is_network(v: str) -> bool:
    if "/" not in v:
        return False
    try:
        ipaddress.ip_network(v, strict=False)
    except ValueError:
        return False
    return True


def _canon(value: str) -> str:
    try:
        return classify_target(value).value
    except Exception:
        return value


def _pieces(token: str) -> list[str]:
    """Bir argv öğesinin değer parçaları: ``--x=değer`` → ``değer``; virgüllü listeler ayrılır."""
    out = [token]
    if token.startswith("-") and "=" in token:
        out.append(token.split("=", 1)[1])
    out += [p for p in token.split(",") if p and p != token]
    return out


@dataclass
class SpecContext:
    """Çekirdeğin bildiği, plugin'den gelmeyen değerler."""

    request: ScanRequest
    workdir: Path
    manifest: Manifest | None = None
    executables: frozenset[str] = frozenset()
    trusted: set[str] = field(default_factory=set)
    target_flag: str | None = None
    env_allowed: frozenset[str] = ALLOWED_ENV
    # Yalnızca çekirdeğin kendi (yerleşik) adaptörü; plugin'ler hiçbir zaman.
    builtin: bool = False

    @classmethod
    def build(
        cls,
        request: ScanRequest,
        workdir: Path,
        manifest: Manifest | None,
        configured_executable: str | None = None,
        resolved: Iterable[str] = (),
        target_flag: str | None = None,
        core_values: Iterable[str] = (),
        builtin: bool = False,
    ) -> SpecContext:
        """``core_values``: yalnızca çekirdek (platform) adaptörlerinin bildirdiği ek değerler
        (ör. DNSx wildcard sondası); plugin'lerden alınmaz."""
        trusted: set[str] = {str(workdir)}
        trusted.update(request.targets)
        trusted.update(resolved)
        trusted.update(request.raw_args)
        trusted.update(core_values)
        for value in request.options.values():
            if isinstance(value, str):
                trusted.add(value)
                trusted.update(_pieces(value))
            elif isinstance(value, (list, tuple)):
                trusted.update(str(v) for v in value)
        exes: set[str] = set()
        env = set(ALLOWED_ENV)
        if manifest is not None:
            exes.add(manifest.tool.executable)
            permissions = getattr(manifest, "permissions", None)
            env.update(getattr(permissions, "env", None) or ())
            for profile in manifest.profiles.values():
                trusted.update(profile.args)
            for out in manifest.output.values():
                trusted.update(a.replace("{workdir}", str(workdir)) for a in out.argv_template)
        if configured_executable:
            exes.add(configured_executable)
        return cls(
            request,
            workdir,
            manifest,
            frozenset(exes),
            trusted,
            target_flag,
            frozenset(env),
            builtin,
        )


def validate_spec(spec: CommandSpec, ctx: SpecContext) -> None:
    """``build()`` çıktısını kullanmadan önce doğrular; ilk ihlalde ``PluginOutputError``."""
    problems = spec_problems(spec, ctx)
    if problems:
        raise PluginOutputError(
            _("{tool} plugin'inin ürettiği komut reddedildi: {problem}").format(
                tool=spec.tool_id, problem=problems[0]
            ),
            why=_(
                "Çekirdek, plugin çıktısını güvenilmez veri olarak doğrular (ADR-013); "
                "hiçbir süreç başlatılmadı."
            )
            + (" " + "; ".join(problems[1:4]) if len(problems) > 1 else ""),
            fix=_("Plugin'i güncelleyin ya da yazarına bildirin (orbis plugin test)."),
        )


def spec_problems(spec: CommandSpec, ctx: SpecContext) -> list[str]:
    out: list[str] = []
    m = ctx.manifest
    argv = spec.argv
    # 1. argv[0]: çekirdeğin bildiği çalıştırılabilir ad
    if ctx.executables and argv[0] not in ctx.executables:
        out.append(
            _("argv[0] beklenen araç değil: {got!r} (beklenen: {want})").format(
                got=argv[0], want=", ".join(sorted(ctx.executables))
            )
        )
    # 2. hedefler: istenen hedeflerin (kanonik) alt kümesi
    requested = {_canon(t) for t in ctx.request.targets}
    origins = {o for t in ctx.request.targets if (o := _origin(t))}
    extra = [t for t in spec.targets if _canon(t) not in requested and _origin(t) not in origins]
    if extra:
        out.append(_("istenmemiş hedef: {targets}").format(targets=", ".join(extra)))
    target_set = set(spec.targets) | {_canon(t) for t in spec.targets}
    body, tail = _split_targets(argv)
    for value in tail:
        if value not in target_set and _canon(value) not in target_set:
            out.append(_("hedef yerinde kapsam kararı olmayan değer: {value}").format(value=value))
    allowed = target_set | ctx.trusted
    flag = ctx.target_flag
    for i, token in enumerate(body):
        if i > 0 and flag and body[i - 1] == flag:
            if token not in target_set and _canon(token) not in target_set:
                out.append(_("hedef bayrağında kapsam dışı değer: {value}").format(value=token))
            continue
        for piece in _pieces(token):
            if piece in allowed or _canon(piece) in target_set:
                continue
            if _derived_from_target(piece, spec.targets):
                continue
            if looks_like_target(piece):
                out.append(
                    _("argv'de hedef olmayan yerde hedef benzeri değer: {value}").format(
                        value=piece
                    )
                )
                break
    # NSE (nmap betikleri): kapsam kararından geçmeyen hostlara bağlanabilir ve yeni hedef
    # ekleyebilir. Bir nmap komutunda yalnızca yerleşik adaptörün deep profilindeki sabit ifade
    # kabul edilir (``--script`` + tam o değer); başka her --script, -sC, -A ve kısa kümeleri
    # (plugin'den, profilden ya da ham argümandan) reddedilir. Yalnızca nmap için: başka araçlarda
    # -sc gibi bayraklar başka anlama gelir.
    if PurePosixPath(spec.argv[0]).name.startswith("nmap"):
        nse = nse_tokens(body)
        at = body.index("--script") if "--script" in body else -1
        following = body[at + 1] if 0 <= at < len(body) - 1 else None
        allowed_profile = (
            ctx.builtin
            and list(nse) == ["--script"]
            and list(body).count("--script") == 1
            and following == NSE_PROFILE_EXPRESSION
        )
        if nse and not allowed_profile:
            out.append(_("NSE betiği reddedildi: {tokens}").format(tokens=" ".join(nse)))
    # 3. yasak bayraklar, risk ve test türü tabanı. Plugin'in eklediği değerler (çekirdeğin
    # bildikleri dışındakiler) girdi/çıktı dosyası bayrağı içeremez: girdi listesi kapsamı
    # atlatır, çıktı yolunu çekirdek belirler (T1, T4). Araca özgü yasak listeler kullanıcının
    # ham argümanları içindir (adaptör -u, -w gibi bayrakları kendisi kullanır); ham argümanlar
    # tam listeye karşı çekirdekte yeniden denetlenir.
    if m is not None:
        forbidden = FORBIDDEN_PROFILE_FLAGS | set(m.forbidden_raw_flags)
        style = m.raw_flag_style == "getopt"
        for token in body:
            if token in ctx.trusted:
                continue
            if any(_matches_flag(token, f, style) for f in FORBIDDEN_PROFILE_FLAGS):
                out.append(_("yasak bayrak: {token}").format(token=token))
        try:
            # Yalnızca KB'den izinli yazımlar (aracın kendi seçenekleri) önek kuralından ayrılır;
            # KB'si olmayan bir plugin için küme boştur ve denetim daha katıdır.
            from orbis.knowledge.service import KnowledgeService  # noqa: PLC0415

            known = KnowledgeService().allowed_spellings(m.id)
            validate_raw_args(ctx.request.raw_args, forbidden, attached_short=style, known=known)
        except OrbisError as exc:
            out.append(exc.what)
        floor = _risk_floor(m, ctx.request, body)
        if Risk.max(spec.risk, floor) is not spec.risk:
            out.append(
                _("risk düşürülmüş: {got} < {floor}").format(got=spec.risk.value, floor=floor.value)
            )
        # Test türü manifestinki ya da en kısıtlayıcısı (intrusive) olabilir: yükseltmek kapsam
        # iznini daraltır, başka bir türe geçmek ya da düşürmek atlatır.
        if spec.test_type not in (m.scope_test_type, TestType.INTRUSIVE):
            out.append(
                _(
                    "test türü manifestten farklı: {got} "
                    "(manifest: {want}; yalnızca intrusive olabilir)"
                ).format(got=spec.test_type.value, want=m.scope_test_type.value)
            )
    # 4. ortam ve çıktı yolları
    tool_names = {n.upper() for n in (spec.tool_id, *ctx.executables) if n}
    for key, value in spec.env_overrides.items():
        namespaced = any(n and n in key.upper() for n in tool_names)
        if _dangerous_env(key) or not (key in ctx.env_allowed or namespaced):
            out.append(_("izin verilmeyen ortam değişkeni: {key}").format(key=key))
        elif "\x00" in value:
            out.append(_("ortam değişkeninde NUL: {key}").format(key=key))
    for output in spec.outputs:
        if not _inside(ctx.workdir, output.path):
            out.append(_("çıktı yolu çalışma dizini dışında: {path}").format(path=output.path))
    return out


def _dangerous_env(key: str) -> bool:
    return (
        key in DANGEROUS_ENV
        or key.upper().startswith(DANGEROUS_ENV_PREFIXES)
        or key.endswith(DANGEROUS_ENV_SUFFIXES)
    )


def _origin(value: str) -> tuple[str, str] | None:
    if "://" not in value:
        return None
    parts = urlsplit(_canon(value))
    return (parts.scheme.lower(), parts.netloc.lower())


def _derived_from_target(value: str, targets: Iterable[str]) -> bool:
    """Hedeften türetilmiş değer mi? Aynı şema ve köken, hedef yolunun altında bir URL
    (ör. ffuf ``…/FUZZ``) ya da bir hedef URL'nin ana bilgisayar adı. Kapsam kararı kökene göre
    verildiğinden bu değerler kapsam kararının içindedir."""
    v = urlsplit(value) if "://" in value else None
    for target in targets:
        if "://" not in target:
            continue
        t = urlsplit(target)
        if v is None:
            if t.hostname and value.lower() in (t.hostname.lower(), t.netloc.lower()):
                return True
            continue
        if (v.scheme.lower(), v.netloc.lower()) != (t.scheme.lower(), t.netloc.lower()):
            continue
        base = t.path or "/"
        if (v.path or "/").startswith(base if base.endswith("/") else base + "/") or (
            v.path or "/"
        ) == base:
            return True
    return False


def _split_targets(argv: Sequence[str]) -> tuple[list[str], list[str]]:
    """argv[1:] → (``--`` öncesi, ``--`` sonrası)."""
    rest = list(argv[1:])
    if "--" in rest:
        i = rest.index("--")
        return rest[:i], rest[i + 1 :]
    return rest, []


def _risk_floor(m: Manifest, request: ScanRequest, args: Iterable[str]) -> Risk:
    # Profil riski (``custom``: ACTIVE, ManifestAdapter.profile_args ile aynı), sonra
    # argv'deki parametrelerin manifestteki risk yükseltmeleri.
    profile = m.profiles.get(request.profile)
    floor = profile.risk if profile is not None else Risk.ACTIVE
    for token in args:
        key = token.split("=", 1)[0]
        if key in m.param_risk_overrides:
            floor = Risk.max(floor, m.param_risk_overrides[key])
    return floor


def _inside(workdir: Path, path: Path) -> bool:
    if path.is_absolute():
        candidate = PurePosixPath(path)
        base = PurePosixPath(workdir)
        try:
            candidate.relative_to(base)
        except ValueError:
            return False
        return ".." not in candidate.parts
    return ".." not in PurePosixPath(path).parts


# ------------------------------------------------------------------------------- gözlemler
@dataclass(frozen=True)
class ObservationCheck:
    kept: list[Observation]
    warnings: list[str]

    @property
    def dropped(self) -> bool:
        return bool(self.warnings)


def check_observations(
    observations: Sequence[Observation], *, limit: int = MAX_OBSERVATIONS
) -> ObservationCheck:
    """Bilinmeyen tür, eksik zorunlu nitelik, JSON'a gitmeyen ya da sınırı aşan gözlemleri
    ayıklar; kalanlar ve (gözlem başına değil, özet) uyarılar döner. Sayı sınırını aşan
    gözlemler kesilir (T3)."""
    kept: list[Observation] = []
    reasons: dict[str, int] = {}

    def drop(reason: str) -> None:
        reasons[reason] = reasons.get(reason, 0) + 1

    for obs in observations[:limit]:
        reason = _observation_problem(obs)
        if reason is None:
            kept.append(obs)
        else:
            drop(reason)
    warnings = [
        _("{n} gözlem atıldı: {reason} (ADR-013)").format(n=n, reason=reason)
        for reason, n in reasons.items()
    ]
    if len(observations) > limit:
        warnings.append(
            _("Gözlem sayısı sınırı aşıldı: {n} > {limit}; fazlası kaydedilmedi (ADR-013).").format(
                n=len(observations), limit=limit
            )
        )
    return ObservationCheck(kept, warnings)


def _observation_problem(obs: Observation) -> str | None:
    if obs.type not in KNOWN_TYPES:
        return _("bilinmeyen tür {type!r}").format(type=str(obs.type)[:64])
    if not isinstance(obs.subject_key, str) or not obs.subject_key:
        return _("boş konu anahtarı")
    if len(obs.subject_key) > MAX_KEY_LEN:
        return _("konu anahtarı çok uzun")
    if not isinstance(obs.locator, str) or len(obs.locator) > MAX_LOCATOR_LEN:
        return _("konum çok uzun")
    if not isinstance(obs.attributes, dict):
        return _("nitelikler sözlük değil")
    missing = [k for k in REQUIRED_ATTRIBUTES.get(obs.type, ()) if k not in obs.attributes]
    if missing:
        return _("{type} için eksik nitelik: {keys}").format(type=obs.type, keys=", ".join(missing))
    if obs.type == OBS_SERVICE and not isinstance(obs.attributes.get("port"), int):
        return _("service.port tam sayı değil")
    problem = _json_problem(obs.attributes, 0)
    if problem:
        return problem
    try:
        size = len(json.dumps(obs.attributes, ensure_ascii=False))
    except (TypeError, ValueError):
        return _("nitelikler JSON'a dönüştürülemiyor")
    if size > MAX_ATTRIBUTES_BYTES:
        return _("nitelikler çok büyük")
    return None


def _json_problem(value: Any, depth: int) -> str | None:
    if depth > MAX_DEPTH:
        return _("nitelikler çok derin")
    if value is None or isinstance(value, bool | int | float):
        return None
    if isinstance(value, str):
        return _("metin alanı çok uzun") if len(value) > MAX_STRING_LEN else None
    if isinstance(value, list | tuple):
        for v in value:
            if (p := _json_problem(v, depth + 1)) is not None:
                return p
        return None
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                return _("nitelik anahtarı metin değil")
            if (p := _json_problem(v, depth + 1)) is not None:
                return p
        return None
    return _("JSON türü olmayan nitelik değeri: {kind}").format(kind=type(value).__name__)
