"""Ortak rapor modeli: Markdown, HTML, JSON aynı veriden (Faz 5, faz-5/reports).

Golden dosyalar ``ORBIS_UPDATE_GOLDEN=1`` ile yeniden üretilir; değişiklikler gözden geçirilir.
Markdown golden'ı ortak model çıkarılmadan *önce* eski kodla üretildi: model, Markdown çıktısını
bayt bayt korur.
"""

from __future__ import annotations

import hashlib
import json
import os
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from markupsafe import escape
from typer.testing import CliRunner

from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.application import Application
from orbis.core.exceptions import InputError
from orbis.reporting import html as html_report
from orbis.reporting.model import SCHEMA_VERSION, ReportModel, json_schema
from tests.report_fixtures import WORKFLOW_SUMMARY, build, normalize

ROOT = Path(__file__).parents[2]
GOLDEN = ROOT / "tests" / "golden" / "reports"
SCHEMA_FILE = ROOT / "docs" / "schemas" / "report-v1.json"
SECRETS = ("s3cr3t-token", "abc123")


def check_golden(name: str, text: str) -> None:
    path = GOLDEN / name
    if os.environ.get("ORBIS_UPDATE_GOLDEN") == "1" or not path.exists():
        path.write_text(text, encoding="utf-8")
    assert text == path.read_text(encoding="utf-8"), f"{name} golden'dan farklı"


class Tags(HTMLParser):
    """HTML'deki tüm etiketler ve öznitelikler (tarayıcının göreceği yapı)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))

    handle_startendtag = handle_starttag


def tags_of(text: str) -> list[tuple[str, dict[str, str | None]]]:
    p = Tags()
    p.feed(text)
    p.close()
    return p.tags


# Şablonun kullandığı etiketler; başka bir etiket ancak enjeksiyonla oluşabilir.
ALLOWED_TAGS = {
    "html", "head", "meta", "title", "style", "body", "header", "main", "footer", "section",
    "article", "h1", "h2", "h3", "p", "em", "strong", "code", "span", "a", "dl", "dt", "dd",
    "ul", "li", "br", "table", "thead", "tbody", "tr", "th", "td",
}  # fmt: skip


def assert_inert(text: str) -> None:
    """Etkin içerik yok: betik, olay özniteliği, harici kaynak, göreli olmayan bağlantı."""
    for tag, attrs in tags_of(text):
        assert tag in ALLOWED_TAGS, f"beklenmeyen etiket: <{tag}>"
        for name, value in attrs.items():
            assert not name.startswith("on"), f"olay özniteliği: {name}"
            assert name not in {"src", "srcset", "action", "formaction", "background", "poster"}
            if name == "href":
                assert value and value.startswith("../scans/"), f"izin verilmeyen href: {value}"
                assert ":" not in value
        if tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":  # type: ignore[union-attr]
            raise AssertionError("meta refresh")
    lowered = text.lower()
    assert "<script" not in lowered and "@import" not in lowered and "url(" not in lowered


@pytest.fixture
async def rich(app: Application, fake_web_tools: Path, wordlist: Path) -> Application:
    return await build(app, fake_web_tools, wordlist)


def generate(app: Application, fmt: str, name: str, **kw: Any) -> str:
    return app.reports.generate(fmt, name, workflow=WORKFLOW_SUMMARY, **kw).path.read_text()


# ------------------------------------------------------------------ golden
async def test_markdown_golden(rich: Application, tmp_path: Path) -> None:
    check_golden("report.md", normalize(generate(rich, "md", "golden"), tmp_path))


async def test_html_golden(rich: Application, tmp_path: Path) -> None:
    check_golden("report.html", normalize(generate(rich, "html", "golden"), tmp_path))


async def test_json_golden(rich: Application, tmp_path: Path) -> None:
    check_golden("report.json", normalize(generate(rich, "json", "golden"), tmp_path))


async def test_three_formats_come_from_one_model(rich: Application) -> None:
    md, html, js = (generate(rich, f, f"same-{f}") for f in ("md", "html", "json"))
    data = json.loads(js)
    for f in data["findings"]:
        assert f["id"] in md and f["id"] in html
    for d in data["discoveries"]:
        assert f"{d['id']} · " in md and d["id"] in html
        assert d["evidence"]["path"] in md and d["evidence"]["path"] in html
    for sc in data["scans"]:
        assert f"| {sc['short_id']} |" in md and f"<td>{sc['short_id']}</td>" in html
    assert data["changes"]["new"] in md and data["changes"]["new"] in html


# ------------------------------------------------------------------ JSON şeması
def test_schema_file_is_generated_from_model() -> None:
    expected = json.dumps(json_schema(), indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("ORBIS_UPDATE_GOLDEN") == "1":
        SCHEMA_FILE.write_text(expected, encoding="utf-8")
    assert SCHEMA_FILE.read_text(encoding="utf-8") == expected, (
        "docs/schemas/report-v1.json modelle uyumsuz: ORBIS_UPDATE_GOLDEN=1 ile yeniden üretin "
        "ve model değişikliği uyumsuzsa schema_version'ı artırın"
    )
    Draft202012Validator.check_schema(json.loads(SCHEMA_FILE.read_text()))


async def test_json_validates_against_schema_with_evidence_hashes(rich: Application) -> None:
    data = json.loads(generate(rich, "json", "schema"))
    Draft202012Validator(json.loads(SCHEMA_FILE.read_text())).validate(data)
    assert data["schema_version"] == SCHEMA_VERSION == "1.0"
    root = rich.layout.root
    assert data["evidence_files"]
    for ev in data["evidence_files"]:
        # Kanıt yolu workspace köküne göreli; özet diskteki dosyanın gerçek SHA-256'sı.
        assert not ev["path"].startswith("/")
        assert hashlib.sha256((root / ev["path"]).read_bytes()).hexdigest() == ev["sha256"]
    refs = [d["evidence"] for d in data["discoveries"]]
    refs += [e for f in data["findings"] for e in f["evidence"]]
    known = {ev["path"]: ev["sha256"] for ev in data["evidence_files"]}
    assert refs and all(r["sha256"] == known[r["path"]] for r in refs)
    # Model JSON'dan geri okunabilir (ör. ileride TUI veya dış araçlar).
    assert ReportModel.model_validate(data).model_dump(mode="json") == data


async def test_json_timestamps_are_explicit_utc(rich: Application) -> None:
    """Tüm ``date-time`` alanları açık UTC (``…Z``). Önceden yalnızca ``generated_at`` öyleydi;
    veritabanından gelenler saat dilimsizdi (``2026-12-16T11:58:52.883974``)."""
    import re
    from datetime import UTC, datetime

    text = generate(rich, "json", "tz")
    stamps = re.findall(r'"(\d{4}-\d{2}-\d{2}T[^"]+)"', text)
    assert len(stamps) > 3
    for v in stamps:
        assert v.endswith("Z"), v
        assert datetime.fromisoformat(v).tzinfo == UTC


def test_schema_rejects_unknown_fields_and_versions() -> None:
    validator = Draft202012Validator(json.loads(SCHEMA_FILE.read_text()))
    doc = json.loads(ReportModel.model_validate(empty_model_dict()).model_dump_json())
    validator.validate(doc)
    assert not validator.is_valid(doc | {"extra": 1})
    assert not validator.is_valid(doc | {"schema_version": "2.0"})


def empty_model_dict() -> dict[str, Any]:
    return {
        "workspace": "w",
        "generated_at": "2026-12-10T00:00:00Z",
        "platform_version": "0.0.0",
        "scope_includes": [],
        "scope_excludes": [],
        "summary": {
            "hosts": 0,
            "services": 0,
            "endpoints": 0,
            "technologies": 0,
            "scans": 0,
            "findings": "0",
            "findings_by_severity": {},
            "changes": None,
        },
        "hosts": [],
        "orphan_endpoints": [],
        "findings": [],
        "discoveries": [],
        "scans": [],
        "evidence_files": [],
    }


# ------------------------------------------------------------------ boş workspace
@pytest.mark.parametrize("fmt", ["md", "html", "json"])
def test_empty_workspace(app: Application, fmt: str) -> None:
    text = app.reports.generate(fmt, f"bos-{fmt}").path.read_text()
    if fmt == "json":
        data = json.loads(text)
        Draft202012Validator(json.loads(SCHEMA_FILE.read_text())).validate(data)
        assert data["hosts"] == [] and data["changes"] is None and data["authorization"] is None
    else:
        assert "Envanter boş" in text and "Bulgu yok" in text and "tanımlı değil" in text
    if fmt == "html":
        assert_inert(text)


# ------------------------------------------------------------------ HTML güvenliği (T8)
def test_html_has_strict_csp_and_loads_nothing(app: Application) -> None:
    text = app.reports.generate("html", "csp").path.read_text()
    metas = [a for t, a in tags_of(text) if t == "meta"]
    csp = [a["content"] for a in metas if a.get("http-equiv") == "Content-Security-Policy"]
    assert csp == [html_report.CSP]
    directives = dict(d.strip().split(" ", 1) for d in html_report.CSP.split(";"))
    assert directives["default-src"] == "'none'"
    assert directives["style-src"] == "'unsafe-inline'"  # yalnızca satır içi stil
    assert "script-src" not in directives  # default-src 'none' → betik yok
    # CSP ilk meta etiketlerden biri olmalı: ondan önce hiçbir içerik yorumlanmaz.
    assert text.index("Content-Security-Policy") < text.index("<style>")
    assert_inert(text)
    assert "http://" not in text and "https://" not in text


HOSTILE = [
    "<script>alert(1)</script>",
    '<img src=x onerror="alert(1)">',
    "javascript:alert(document.cookie)",
    '<a href="javascript:alert(1)">tıkla</a>',
    "<h1>Başlık</h1><iframe src=//evil.example></iframe>",
    '"><svg onload=alert(1)>',
    "</style><script>x</script>",
    "<!-- --><meta http-equiv=refresh content=0;url=http://evil.example>",
    "&lt;script&gt; zaten kaçışlı",
]
# Biçim kısıtlı alanlar (ör. SHA-256 deseni, Literal) dışında her metin alanı düşmanca olur.
KEEP = {"schema_version", "stale", "generated_at", "first_seen", "created_at", "valid_until"}


def poison(node: Any, payload: str, key: str | None = None) -> Any:
    if isinstance(node, dict):
        return {k: poison(v, payload, k) for k, v in node.items()}
    if isinstance(node, list):
        return [poison(v, payload, key) for v in node]
    if isinstance(node, str) and key not in KEEP and not (key == "sha256" and len(node) == 64):
        return payload
    return node


@pytest.mark.parametrize("payload", HOSTILE)
async def test_hostile_text_in_every_field_is_escaped(rich: Application, payload: str) -> None:
    base = rich.reports.build_model(workflow=WORKFLOW_SUMMARY).model_dump(mode="json")
    model = ReportModel.model_validate(poison(base, payload))
    text = html_report.render(model)
    assert_inert(text)
    # Aynı yapı: düşmanca metin yeni etiket üretmedi (yalnızca sayısı/sırası aynı etiketler).
    benign = html_report.render(ReportModel.model_validate(poison(base, "düz metin")))
    assert [t for t, _ in tags_of(text)] == [t for t, _ in tags_of(benign)]
    assert str(escape(payload)) in text


async def test_target_title_from_tool_output_is_escaped(rich: Application) -> None:
    text = generate(rich, "html", "t8")
    assert "orbis lab &lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "&lt;b&gt;kullanıcı&lt;/b&gt;" in text and "&lt;i&gt;sayfası&lt;/i&gt;" in text
    assert_inert(text)


def test_evidence_href_only_for_safe_relative_paths() -> None:
    assert html_report.evidence_href("scans/0004/raw.json") == "../scans/0004/raw.json"
    for bad in (
        "javascript:alert(1)",
        "/etc/passwd",
        "../../etc/passwd",
        "scans/../../x",
        "http://evil.example/x",
        "//evil.example/x",
        'scans/0001/a"onmouseover=x',
        "",
    ):
        assert html_report.evidence_href(bad) is None, bad


async def test_html_is_printable_and_not_color_only(rich: Application) -> None:
    text = generate(rich, "html", "print")
    assert "@media print" in text and "break-inside: avoid" in text
    # Önem derecesi ve statü renk yanında sembol + metinle de taşınır.
    assert "▲ medium</span>" in text or "ℹ info</span>" in text
    assert "? UNVERIFIED" in text and "⚠ son çalışmada UNVERIFIED" in text


# ------------------------------------------------------------------ maskeleme (T6)
async def test_masking_in_all_formats(rich: Application) -> None:
    for fmt in ("md", "html", "json"):
        text = generate(rich, fmt, f"mask-{fmt}")
        for secret in SECRETS:
            assert secret not in text, (fmt, secret)
        assert "***REDACTED***" in text or "\\*\\*\\*REDACTED\\*\\*\\*" in text, fmt
        assert str(Path.home()) + "/" not in text, fmt


def test_model_cleans_and_masks_once_for_every_format() -> None:
    doc = empty_model_dict() | {"workspace": "a\x1b[31mb\nc Authorization: Bearer zzz"}
    model = ReportModel.model_validate(doc)
    assert model.workspace == "ab c Authorization: ***REDACTED***"
    # idempotent: JSON'dan yeniden okumak değiştirmez
    assert ReportModel.model_validate_json(model.model_dump_json()) == model


# ------------------------------------------------------------------ --output ve --diff
async def test_output_copy_never_overwrites(rich: Application, tmp_path: Path) -> None:
    out = tmp_path / "kopya.html"
    r = rich.reports.generate("html", "kopya", output=out)
    assert out.read_text() == r.path.read_text() and r.copy == out
    assert out.stat().st_mode & 0o777 == 0o600
    with pytest.raises(InputError) as exc:
        rich.reports.generate("html", "kopya2", output=out)
    assert exc.value.code == "E1017"
    assert not (rich.layout.reports_dir / "kopya2.html").exists()


async def test_diff_option_selects_compared_runs(rich: Application) -> None:
    default = json.loads(generate(rich, "json", "d0"))["changes"]
    assert (default["old"], default["new"]) == ("0001", "0005")
    picked = json.loads(generate(rich, "json", "d1", diff=(["0002"], ["0003"])))["changes"]
    assert (picked["old"], picked["new"]) == ("0002", "0003")
    with pytest.raises(InputError):
        rich.reports.generate("json", "d2", diff=(["0001"], ["0001"]))


def test_report_cli_formats_output_and_diff(isolated_home: Path, fake_nmap_path: Path) -> None:
    runner = CliRunner()
    STATE._app = None
    STATE.workspace = None

    def run(*args: str):  # type: ignore[no-untyped-def]
        return runner.invoke(cli, list(args), catch_exceptions=False)

    try:
        run("init", "lab", "--accept-terms")
        run("scope", "add", "192.0.2.0/24")
        (fake_nmap_path / "nmap-fixture").write_text("nmap/7.993/lab_services.xml")
        run("scan", "services", "192.0.2.10", "--yes")
        (fake_nmap_path / "nmap-fixture").write_text("synthetic/nmap/7.993/lab_narrow_18080.xml")
        run("scan", "services", "192.0.2.10", "--yes")
        copy = isolated_home / "out.html"
        res = json.loads(run("--json", "report", "generate", "-f", "html", "-o", str(copy)).output)
        assert res["format"] == "html" and Path(res["copy"]) == copy and copy.exists()
        data = json.loads(
            Path(
                json.loads(
                    run(
                        "--json", "report", "generate", "-f", "json", "--diff", "0001", "0002"
                    ).output
                )["path"]
            ).read_text()
        )
        assert data["changes"]["old"] == "0001" and data["changes"]["new"] == "0002"
        again = runner.invoke(cli, ["report", "generate", "-f", "html", "-o", str(copy)])
        assert again.exit_code != 0
        assert "E1017" in again.output or isinstance(again.exception, InputError)
    finally:
        if STATE._app is not None:
            STATE._app.close()
        STATE._app = None


async def test_sections_equal_the_full_model(rich: Application) -> None:
    """TUI rapor bölümlerini ayrı kurar (Faz 7 dal 6); her bölüm tam modeldekiyle aynıdır."""
    model = rich.reports.build_model()
    assert rich.reports.summary() == model.summary
    assert rich.reports.hosts_section() == model.hosts
    assert rich.reports.findings_section() == model.findings
    assert rich.reports.scans_section() == (model.scans, model.evidence_files)


def test_sections_of_an_empty_workspace(app: Application) -> None:
    model = app.reports.build_model()
    assert app.reports.summary() == model.summary
    assert app.reports.hosts_section() == model.hosts == []
    assert app.reports.findings_section() == model.findings == []


@pytest.mark.parametrize("fmt", ["md", "html", "json"])
@pytest.mark.parametrize("variant", ["plain", "workflow", "diff"])
async def test_streamed_report_is_byte_identical_to_the_model(
    rich: Application, fmt: str, variant: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Akışlı yazım (Faz 7 dal 6) build_model() + render() ile bayt bayt aynıdır."""
    from datetime import UTC, datetime

    import orbis.core.services.report as report_mod

    fixed = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(report_mod, "utcnow", lambda: fixed)
    kw: dict[str, Any] = {}
    if variant == "workflow":
        kw["workflow"] = {
            "run": "R-0001",
            "workflow": "w",
            "tasks": [
                {"task": "t", "status": "COMPLETED", "attempts": 1, "scan": "0001", "reason": ""}
            ],
        }
    if variant == "diff":
        kw["diff"] = (["0001"], ["0002"])
    expected = report_mod.render(rich.reports.build_model(**kw), fmt)
    result = rich.reports.generate(fmt, f"stream-{variant}", **kw)
    data = result.path.read_text(encoding="utf-8")
    assert data == expected
    assert result.sha256 == hashlib.sha256(data.encode()).hexdigest()


@pytest.mark.parametrize("fmt", ["md", "html", "json"])
def test_streamed_empty_report_is_byte_identical(
    app: Application, fmt: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    import orbis.core.services.report as report_mod

    monkeypatch.setattr(report_mod, "utcnow", lambda: datetime(2026, 1, 1, tzinfo=UTC))
    expected = report_mod.render(app.reports.build_model(), fmt)
    assert app.reports.generate(fmt, "empty").path.read_text(encoding="utf-8") == expected


async def test_paged_sections_are_slices_of_the_full_model(rich: Application) -> None:
    """TUI sayfaları (Faz 7 dal 6): her sayfa tam modeldeki aynı dilimdir."""
    model = rich.reports.build_model()
    assert len(model.hosts) >= 1 and len(model.findings) >= 2
    for limit, offset in ((1, 0), (1, 1), (2, 1), (5, 100)):
        assert rich.reports.hosts_section(limit, offset) == model.hosts[offset : offset + limit]
        assert (
            rich.reports.findings_section(limit, offset) == model.findings[offset : offset + limit]
        )
    one = model.findings[1]
    assert rich.reports.findings_section(finding_id=one.id) == [one]


async def test_dashboard_change_line_equals_the_report_summary(rich: Application) -> None:
    """Panonun ayrı yüklenen değişiklik satırı rapor özetindekiyle aynıdır (önbellekli)."""
    expected = rich.reports.build_model().summary.changes
    assert rich.views.changes_summary() == expected
    assert rich.views.changes_summary() == expected  # önbellekten


async def test_endpoint_rows_equal_the_orm_endpoints(rich: Application) -> None:
    """``assets list --type endpoint`` hafif yolu (Faz 7 dal 6) ORM yoluyla aynı alanları ve
    sırayı verir (sayfa dahil)."""
    full = [
        (
            e.url,
            e.status_code,
            e.content_length,
            e.title,
            e.redirect_to,
            [t.name for t in e.technologies],
        )
        for e in rich.inventory.endpoints()
    ]
    assert [tuple(r) for r in rich.inventory.endpoint_rows()] == [tuple(x) for x in full]
    assert [tuple(r) for r in rich.inventory.endpoint_rows(2, 1)] == [tuple(x) for x in full[1:3]]


@pytest.mark.parametrize("lang", ["tr", "en"])
def test_default_report_name_is_report_and_utc_stamp(
    app: Application, lang: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B-10: varsayılan ad, arayüz dilinden bağımsız ``report-<UTC zaman damgası>``."""
    from datetime import UTC, datetime

    import orbis.core.services.report as report_mod
    from orbis import i18n

    monkeypatch.setattr(report_mod, "utcnow", lambda: datetime(2026, 12, 26, 9, 5, 7, tzinfo=UTC))
    i18n.set_language(lang)
    try:
        for fmt in ("md", "html", "json"):
            path = app.reports.generate(fmt).path
            assert path.name == f"report-20261226T090507Z.{fmt}"
            assert path.parent.name == "reports"
    finally:
        i18n.set_language("tr")
