from __future__ import annotations

from pathlib import Path

import pytest

from orbis.adapters.base import Adapter, ScanRequest
from orbis.adapters.common import NO_EXPLANATION
from orbis.adapters.ffuf.adapter import FfufAdapter
from orbis.adapters.gobuster.adapter import GobusterAdapter
from orbis.adapters.httpx.adapter import HttpxAdapter
from orbis.adapters.whatweb.adapter import WhatWebAdapter
from orbis.core.application import Application
from orbis.core.exceptions import InputError, InvalidTargetError
from orbis.core.models.enums import Risk, TestType

WD = Path("/ws/scans/0001")
WL = {"wordlist": "/usr/share/wordlists/x.txt"}


@pytest.mark.parametrize("cls", [FfufAdapter, GobusterAdapter, HttpxAdapter, WhatWebAdapter])
def test_protocol_and_web_test_type(cls: type) -> None:
    a = cls()
    assert isinstance(a, Adapter)
    assert a.manifest.scope_test_type is TestType.ACTIVE_WEB


def test_ffuf_argv() -> None:
    spec = FfufAdapter().build(ScanRequest(targets=("http://192.0.2.10",), options=WL), WD)
    assert spec.argv[:5] == ("ffuf", "-u", "http://192.0.2.10/FUZZ", "-w", WL["wordlist"])
    assert spec.argv[-5:] == ("-of", "json", "-o", "/ws/scans/0001/raw.json", "-noninteractive")
    assert spec.risk is Risk.ACTIVE and spec.ports == "80"


def test_ffuf_requires_wordlist_and_single_url() -> None:
    with pytest.raises(InputError):
        FfufAdapter().build(ScanRequest(targets=("http://192.0.2.10/",)), WD)
    with pytest.raises(InvalidTargetError):
        FfufAdapter().build(
            ScanRequest(targets=("http://a.example.com/", "http://b.example.com/"), options=WL), WD
        )
    with pytest.raises(InvalidTargetError):
        FfufAdapter().build(ScanRequest(targets=("192.0.2.10",), options=WL), WD)


@pytest.mark.parametrize(
    ("cls", "bad"),
    [
        (FfufAdapter, "-input-cmd"),
        (FfufAdapter, "-r"),
        (FfufAdapter, "-request"),
        (FfufAdapter, "-o"),
        (FfufAdapter, "-config"),
        (GobusterAdapter, "--follow-redirect"),
        (GobusterAdapter, "-p"),
        (GobusterAdapter, "--output"),
        (WhatWebAdapter, "--custom-plugin"),
        (WhatWebAdapter, "--log-json=/tmp/x"),
        (WhatWebAdapter, "-iurls.txt"),
        (WhatWebAdapter, "--follow-redirect=always"),
        (HttpxAdapter, "-fr"),
        (HttpxAdapter, "-srd"),
        (HttpxAdapter, "-l"),
    ],
)
def test_forbidden_raw_flags(cls: type, bad: str) -> None:
    with pytest.raises(InputError):
        cls().build(
            ScanRequest(targets=("http://192.0.2.10/",), options=WL, raw_args=(bad, "x")), WD
        )


@pytest.mark.parametrize("ok", ["-rate", "-recursion", "-mc", "-fs", "-H"])
def test_go_style_long_flags_not_caught_by_prefix(ok: str) -> None:
    """Regresyon: '-r' yasağı '-rate' gibi tek tireli uzun bayrakları engellememeli."""
    spec = FfufAdapter().build(
        ScanRequest(targets=("http://192.0.2.10/",), options=WL, raw_args=(ok, "1")), WD
    )
    assert ok in spec.argv


def test_whatweb_aggression_risk_and_redirects() -> None:
    a = WhatWebAdapter()
    base = a.build(ScanRequest(targets=("http://192.0.2.10/", "https://192.0.2.11/")), WD)
    assert "--follow-redirect=never" in base.argv and base.risk is Risk.ACTIVE_LIGHT
    assert base.argv[base.argv.index("--") + 1 :] == ("http://192.0.2.10/", "https://192.0.2.11/")
    assert base.ports == "80,443"
    assert (
        a.build(ScanRequest(targets=("http://192.0.2.10/",), profile="deep"), WD).risk
        is Risk.ACTIVE
    )
    heavy = a.build(ScanRequest(targets=("http://192.0.2.10/",), raw_args=("-a", "4")), WD)
    assert heavy.risk is Risk.INTRUSIVE
    assert {(c.check, c.domain) for c in a.coverage(heavy)} == {("web_tech", "aggression:4")}


def test_httpx_targets_bound_to_flags() -> None:
    spec = HttpxAdapter().build(ScanRequest(targets=("192.0.2.10", "http://app.example.com/")), WD)
    assert spec.argv[1:5] == ("-u", "192.0.2.10", "-u", "http://app.example.com/")
    assert spec.argv[-1] == "-duc"  # güncelleme kontrolü GitHub'a bağlanmasın
    deep = HttpxAdapter().build(ScanRequest(targets=("192.0.2.10",), profile="deep"), WD)
    assert deep.ports == "80,443,8000,8008,8080,8443,8888,9090"


def test_gobuster_argv() -> None:
    spec = GobusterAdapter().build(
        ScanRequest(targets=("http://192.0.2.10/",), options=WL, profile="deep"), WD
    )
    assert spec.argv[:6] == ("gobuster", "dir", "-u", "http://192.0.2.10/", "-w", WL["wordlist"])
    assert "-x" in spec.argv and spec.argv[-3:] == ("-q", "--no-progress", "--no-color")


def test_coverage_wordlist_identity(tmp_path: Path) -> None:
    wl = tmp_path / "w.txt"
    wl.write_text("a\n")
    a = FfufAdapter()
    s1 = a.build(ScanRequest(targets=("http://192.0.2.10/",), options={"wordlist": str(wl)}), WD)
    d1 = a.coverage(s1)[0].domain
    wl.write_text("a\nb\n")
    assert a.coverage(s1)[0].domain != d1  # wordlist değişti → farklı kapsama
    assert d1.startswith("wordlist:sha256:")


@pytest.mark.parametrize(
    ("cls", "opts"),
    [(FfufAdapter, WL), (GobusterAdapter, WL), (HttpxAdapter, {}), (WhatWebAdapter, {})],
)
def test_explain_profile_tokens_documented(cls: type, opts: dict[str, str]) -> None:
    a = cls()
    for profile in a.manifest.profiles:
        spec = a.build(
            ScanRequest(targets=("http://192.0.2.10/",), options=opts, profile=profile), WD
        )
        missing = [e.token for e in a.explain(spec) if e.summary == NO_EXPLANATION]
        assert missing == [], f"{a.id}/{profile}: {missing}"


@pytest.mark.parametrize("url", ["http://192.0.2.10:18080/", "http://192.0.2.10:18080/FUZZ"])
def test_ffuf_fuzz_keyword_appears_once(url: str) -> None:
    """Ek D şablonu hedefi ``${item.url}FUZZ`` yazar; adaptör FUZZ'u kendisi ekler. Lab'da
    (CI) bulunan hata: çift FUZZ (``…/FUZZ/FUZZ``) yalnızca ``/backup/backup`` buluyordu."""
    spec = FfufAdapter().build(
        ScanRequest(targets=(url,), options={"wordlist": __file__}), Path("/w")
    )
    assert spec.argv[spec.argv.index("-u") + 1] == "http://192.0.2.10:18080/FUZZ"
    assert " ".join(spec.argv).count("FUZZ") == 1
    assert spec.targets == ("http://192.0.2.10:18080/",)  # kapsam ve coverage aynı kök


@pytest.mark.parametrize("url", ["http://192.0.2.10/FUZZ/x", "http://192.0.2.10/a/FUZZFUZZ"])
def test_ffuf_fuzz_elsewhere_is_refused(url: str) -> None:
    """(Sorgu dizesi URL normalizasyonunda zaten atılır; ``?q=FUZZ`` adaptöre hiç ulaşmaz.)"""
    with pytest.raises(InputError, match="FUZZ"):
        FfufAdapter().build(ScanRequest(targets=(url,), options={"wordlist": __file__}), Path("/w"))


async def test_scan_preview_does_not_run_a_go_module_tool_for_its_version(
    app: Application, fake_web_tools: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Önizleme (dry-run) de sağlık denetimiyle aynı yoldan: httpx sürüm sorgusunda ağa
    çıktığı için çalıştırılmaz; sürüm ikilinin Go yapı bilgisinden gelir."""
    from orbis.execution.runner import ExecutionEngine
    from orbis.scope.rules import RuleAction

    calls: list[list[str]] = []
    real = ExecutionEngine.probe

    async def probe(
        self: ExecutionEngine, argv: list[str], timeout_s: float = 10.0
    ) -> tuple[int, str]:
        calls.append(list(argv))
        return await real(self, argv, timeout_s)

    monkeypatch.setattr(ExecutionEngine, "probe", probe)
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_WEB,))
    )
    prepared = await app.scans.prepare(
        "httpx", ScanRequest(targets=("http://192.0.2.10:18080/",)), dry_run=True
    )
    assert prepared.tool_version == "1.6.9"
    assert not any(Path(a[0]).name == "httpx" for a in calls), calls


OFFSCOPE_HTTPX = (
    # hedef dışı hostlar: TLS/CSP alan adları, tüm IP'ler, favicon bağlantısı, tarayıcı, vekil,
    # çözücü, bulut yükleme, güncelleme
    "-tls-probe", "-csp-probe", "-pa", "-probe-all-ips", "-favicon", "-ss", "-screenshot",
    "-system-chrome", "-proxy", "-http-proxy=http://198.51.100.1:8080", "-r", "-resolvers",
    "-pd", "-dashboard", "-pdu", "-tid", "-aid", "-aname", "-up", "-update",
    "-asn", "-kb", "-knowledge-base", "-fpt", "-fep", "-hc", "-health-check", "-hae",
    # dosya okuma/yazma
    "-oa", "-md", "-rdb", "-rdbc", "-fepp", "-profile-mem", "-cff", "-ptm", "-sf",
    "-secret-file", "-path", "-allow", "-deny", "-im", "-vhost-input", "-ac",
)  # fmt: skip


@pytest.mark.parametrize("bad", OFFSCOPE_HTTPX)
def test_httpx_offscope_and_file_flags_are_forbidden(bad: str) -> None:
    """Hedef dışına istek ya da dosya okuma/yazma yapan httpx bayrakları ham argümanda yasak."""
    a = HttpxAdapter()
    with pytest.raises(InputError):
        a.build(ScanRequest(targets=("http://192.0.2.10/",), raw_args=(bad,)), WD)


def test_httpx_safe_raw_flags_still_allowed() -> None:
    a = HttpxAdapter()
    spec = a.build(
        ScanRequest(targets=("http://192.0.2.10/",), raw_args=("-x", "GET", "-http2", "-vhost")),
        WD,
    )
    assert "-http2" in spec.argv


@pytest.mark.parametrize(
    "bad",
    [
        "-x",
        "-replay-proxy",
        "-preflight",
        "-postflight",
        "-audit-log",
        "-cc",
        "-ck",
        "-search",
        "-or",
    ],
)
def test_ffuf_offscope_and_file_flags_are_forbidden(bad: str) -> None:
    """Vekil sunucu, ek ham istek, denetim günlüğü, sertifika ve geçmiş dosyaları ham argümanda yasak."""
    with pytest.raises(InputError):
        FfufAdapter().build(
            ScanRequest(targets=("http://192.0.2.10/",), options=WL, raw_args=(bad, "x")), WD
        )


@pytest.mark.parametrize(
    "bad", ["--proxy", "--discover-pattern", "--pd", "--extensions-file", "-X", "--ccp12p"]
)
def test_gobuster_proxy_and_file_flags_are_forbidden(bad: str) -> None:
    """Vekil sunucu, dosya okuyan desen/uzantı bayrakları ve p12 parolası ham argümanda yasak."""
    with pytest.raises(InputError):
        GobusterAdapter().build(
            ScanRequest(targets=("http://192.0.2.10/",), options=WL, raw_args=(bad, "x")), WD
        )


@pytest.mark.parametrize(
    "bad",
    [
        "--proxy",
        "--proxy-user",
        "--cookie-jar=/tmp/x",
        "--log-mongo-username",
        "--log-mongo-password",
    ],
)
def test_whatweb_proxy_cookie_and_mongo_flags_are_forbidden(bad: str) -> None:
    """Vekil sunucu, çerez dosyası ve MongoDB kimlik bilgileri ham argümanda yasak."""
    with pytest.raises(InputError):
        WhatWebAdapter().build(ScanRequest(targets=("http://192.0.2.10/",), raw_args=(bad,)), WD)


# ------------------------------------------------------------------ yasak bayrak yazım varyantları
# Go `flag`/goflags (ffuf, httpx, dnsx) ve gobuster'ın CLI kütüphanesi tek ve çift tireyi aynı
# sayar: `-x` ile `--x` aynı bayraktır. Yasak liste her iki yazımı da yakalamalı (kurulu
# araçlarda ağsız ad alanında denetlendi: ffuf v2.3.0, httpx 1.13.0, dnsx 1.3.1, gobuster 3.8.2).
DASH_VARIANTS = {
    "ffuf": ["--x", "--x=http://127.0.0.1:9", "--replay-proxy", "--config", "--preflight"],
    "httpx": ["--proxy", "--http-proxy", "--config", "--fr", "--follow-redirects=true"],
    "gobuster": [
        "-proxy",
        "-follow-redirect",
        "-output",
        "-o",
        "-extensions-file",
        "-discover-pattern",
    ],
}


@pytest.mark.parametrize(("tool", "bad"), [(t, v) for t, vs in DASH_VARIANTS.items() for v in vs])
def test_forbidden_flags_cannot_be_bypassed_with_other_dash_count(tool: str, bad: str) -> None:
    adapter = {"ffuf": FfufAdapter, "httpx": HttpxAdapter, "gobuster": GobusterAdapter}[tool]()
    targets = ("http://192.0.2.10/",)
    options = WL if tool in ("ffuf", "gobuster") else {}
    with pytest.raises(InputError):
        adapter.build(ScanRequest(targets=targets, raw_args=(bad, "x"), options=options), WD)


@pytest.mark.parametrize(
    ("tool", "ok"),
    [
        ("ffuf", "--rate"),
        ("ffuf", "-mc"),
        ("httpx", "--rate-limit"),
        ("httpx", "-td"),
        ("gobuster", "--delay"),
    ],
)
def test_allowed_flags_still_pass_with_either_dash_count(tool: str, ok: str) -> None:
    adapter = {"ffuf": FfufAdapter, "httpx": HttpxAdapter, "gobuster": GobusterAdapter}[tool]()
    targets = ("http://192.0.2.10/",)
    options = WL if tool in ("ffuf", "gobuster") else {}
    spec = adapter.build(ScanRequest(targets=targets, raw_args=(ok, "5"), options=options), WD)
    assert ok in spec.argv


@pytest.mark.parametrize("tool", ["ffuf", "httpx", "dnsx", "gobuster"])
def test_every_allowed_kb_flag_passes_in_both_dash_forms(tool: str) -> None:
    """Tire sayısından bağımsız eşleşme izin verilen bir bayrağı yasaklamaz (KB'deki tüm izinli yazımlar)."""
    from orbis.execution.validation import validate_raw_args
    from orbis.knowledge.service import KnowledgeService
    from orbis.plugins.manager import BUILTIN

    adapter = next(f() for f in BUILTIN if f().id == tool)
    forbidden = adapter.manifest.forbidden_raw_flags
    allowed = [
        spelling
        for doc in KnowledgeService().param_docs(tool).values()
        if not doc.forbidden_reason
        for spelling in (doc.token, *doc.aliases)
        if spelling.startswith("-") and spelling != "--"
    ]
    assert allowed
    rejected = []
    for spelling in allowed:
        name = spelling.lstrip("-")
        for form in (f"-{name}", f"--{name}"):
            try:
                validate_raw_args([form], forbidden, attached_short=False)
            except InputError:
                rejected.append(form)
    assert rejected == []


# whatweb (Ruby GetoptLong) uzun seçeneğin tek anlamlı önekini kabul eder: --plug = --plugins.
# whatweb 0.6.4'te ağsız ad alanında `<varyant> --version` ile denetlendi.
@pytest.mark.parametrize(
    "bad",
    ["--plug", "--plugin", "--input", "--url-pre", "--custom", "--proxy-u", "--cookie-j", "--dork"],
)
def test_whatweb_forbidden_long_option_prefixes(bad: str) -> None:
    with pytest.raises(InputError):
        WhatWebAdapter().build(
            ScanRequest(targets=("http://192.0.2.10/",), raw_args=(bad, "x")), WD
        )


@pytest.mark.parametrize("ok", ["--cookie", "-c", "--user-agent", "-U", "--max-threads"])
def test_whatweb_real_options_stay_allowed(ok: str) -> None:
    spec = WhatWebAdapter().build(
        ScanRequest(targets=("http://192.0.2.10/",), raw_args=(ok, "a=b")), WD
    )
    assert ok in spec.argv
