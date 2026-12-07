"""Diff uçtan uca: sahte nmap ile iki tarama → DiffService → CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from orbis.adapters.base import ScanRequest
from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.application import Application
from orbis.core.exceptions import InputError
from orbis.core.models.enums import ScanState, TestType
from orbis.intelligence.diff import DiffStatus
from orbis.scope.rules import RuleAction

SSH = "192.0.2.10:tcp/12222"
WEB = "192.0.2.10:tcp/18080"


@pytest.fixture
def lab(app: Application, fake_nmap_path: Path) -> Application:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )
    return app


async def scan(app: Application, bindir: Path, fixture: str) -> str:
    (bindir / "nmap-fixture").write_text(fixture)
    p = await app.scans.prepare("nmap", ScanRequest(targets=("192.0.2.10",)))
    out = await app.scans.execute(p, approved_via="--yes")
    return out.short_id


def by_key(app: Application, old: str, new: str) -> dict[str, DiffStatus]:
    return {e.key: e.status for e in app.diffs.compare([old], [new]).entries}


async def test_coverage_is_recorded_from_scaninfo(lab: Application, fake_nmap_path: Path) -> None:
    sid = await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    snap = lab.diffs.snapshot([sid])
    ports = {(c.target_key, c.check, c.domain, c.result) for c in snap.coverage}
    assert ("192.0.2.10", "tcp_ports", "ports:12222,18080", "complete") in ports


async def test_narrow_rescan_unverified_never_removed(
    lab: Application, fake_nmap_path: Path
) -> None:
    """Faz 3 bitti tanımı: dar ikinci tarama kapsamadığı servisi UNVERIFIED gösterir."""
    first = await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    second = await scan(lab, fake_nmap_path, "synthetic/nmap/7.993/lab_narrow_18080.xml")
    st = by_key(lab, first, second)
    assert st[SSH] is DiffStatus.UNVERIFIED
    assert st[WEB] is DiffStatus.UNCHANGED
    assert DiffStatus.REMOVED not in st.values()


async def test_same_ports_rescan_reports_removed(lab: Application, fake_nmap_path: Path) -> None:
    first = await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    second = await scan(lab, fake_nmap_path, "synthetic/nmap/7.993/lab_12222_gone.xml")
    assert by_key(lab, first, second)[SSH] is DiffStatus.REMOVED
    # Ters yön: eskide kapsanmıştı ve yoktu → gerçekten yeni
    assert by_key(lab, second, first)[SSH] is DiffStatus.NEW


async def test_timed_out_rescan_gives_no_coverage(lab: Application, fake_nmap_path: Path) -> None:
    """Faz 3 bitti tanımı: zaman aşımına uğrayan tarama coverage sağlamaz.

    İkinci tarama SSH'nin kapsandığını ve bulunmadığını söyleyen tam bir XML yazar, sonra
    takılır ve zaman aşımına uğrar. Sonuç ``partial`` olmalı; SSH asla REMOVED olmamalı.
    """
    first = await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    (fake_nmap_path / "nmap-fixture").write_text("synthetic/nmap/7.993/lab_12222_gone.xml")
    (fake_nmap_path / "nmap-sleep").write_text("30")
    p = await lab.scans.prepare(
        "nmap", ScanRequest(targets=("192.0.2.10",), options={"timeout": 1})
    )
    out = await lab.scans.execute(p, approved_via="--yes")
    assert out.state is ScanState.TIMEOUT
    snap = lab.diffs.snapshot([out.short_id])
    assert {c.result for c in snap.coverage} == {"partial"}
    st = by_key(lab, first, out.short_id)
    assert st[SSH] is DiffStatus.UNVERIFIED
    assert DiffStatus.REMOVED not in st.values()


async def test_imported_scan_participates_in_diff(lab: Application, fake_nmap_path: Path) -> None:
    from tests.conftest import FIXTURES

    imported = lab.scans.import_file("nmap", FIXTURES / "nmap/7.993/lab_services.xml").short_id
    second = await scan(lab, fake_nmap_path, "synthetic/nmap/7.993/lab_narrow_18080.xml")
    assert by_key(lab, imported, second)[SSH] is DiffStatus.UNVERIFIED


def test_diff_service_errors(lab: Application) -> None:
    with pytest.raises(InputError):
        lab.diffs.snapshot(["9999"])
    with pytest.raises(InputError):
        lab.diffs.last_scans(2)
    with pytest.raises(InputError):
        lab.diffs.compare(["0001"], ["0001"])


def test_diff_cli(isolated_home: Path, fake_nmap_path: Path) -> None:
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

        out = run("diff", "0001", "0002").output
        assert "UNVERIFIED" in out and "Kapsanan kontroller" in out and "Özet:" in out
        data = json.loads(run("--json", "diff", "--last", "2", "--tool", "nmap").output)
        st = {e["key"]: e["status"] for e in data["entries"]}
        assert st[SSH] == "UNVERIFIED" and st[WEB] == "UNCHANGED"
        assert data["summary"]["REMOVED"] == 0
        changed = json.loads(
            run("--json", "diff", "0001", "0002", "--changes-only", "--type", "service").output
        )
        assert {e["status"] for e in changed["entries"]} == {"UNVERIFIED"}
        with pytest.raises(InputError):
            run("diff")
    finally:
        if STATE._app is not None:
            STATE._app.close()
        STATE._app = None


async def test_last_runs_pairs_same_tool_and_targets(
    lab: Application, fake_nmap_path: Path
) -> None:
    """`--last 2`: her araç+hedef kümesi için en son tarama ile bir öncekisi eşlenir."""
    lab.scope.add_rule(lab.scope.build_rule("192.0.2.11", RuleAction.INCLUDE))
    a1 = await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    p = await lab.scans.prepare("nmap", ScanRequest(targets=("192.0.2.11",)))
    other = (await lab.scans.execute(p, approved_via="--yes")).short_id
    with pytest.raises(InputError):
        lab.diffs.last_runs()  # her hedef için tek tarama: eşlenecek çift yok
    a2 = await scan(lab, fake_nmap_path, "synthetic/nmap/7.993/lab_narrow_18080.xml")
    assert lab.diffs.last_runs() == ([a1], [a2])  # farklı hedefli tarama karışmaz
    assert lab.diffs.last_runs("nmap") == ([a1], [a2])
    with pytest.raises(InputError):
        lab.diffs.last_runs("ffuf")
    assert other not in (a1, a2)


async def test_report_changes_section(lab: Application, fake_nmap_path: Path) -> None:
    empty = lab.reports.generate("markdown", name="r0").path.read_text()
    assert "*Karşılaştırılacak önceki çalışma yok" in empty
    first = await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    second = await scan(lab, fake_nmap_path, "synthetic/nmap/7.993/lab_12222_gone.xml")
    r = lab.reports.generate("markdown", name="r1")
    assert r.path.suffix == ".md" and r.format == "md"
    text = r.path.read_text()
    assert f"## 4. Değişiklikler (tarama {first} → {second})" in text
    assert "| REMOVED | 192.0.2.10  tcp/12222 |" in text
    assert "| Önceki çalışmaya göre değişiklik | 1 kaldırılan |" in text
    assert "UNCHANGED |" not in text  # değişmeyenler rapora girmez


async def test_report_marks_stale_inventory(lab: Application, fake_nmap_path: Path) -> None:
    """Gerçek demo bulgusu: envanter son bilinen durumu tutar; rapor tablosu bayat satırı
    son çalışmadaki statüsüyle işaretlemeli, yoksa değişiklikler bölümüyle çelişir."""
    await scan(lab, fake_nmap_path, "nmap/7.993/lab_services.xml")
    await scan(lab, fake_nmap_path, "synthetic/nmap/7.993/lab_narrow_18080.xml")
    text = lab.reports.generate("md", name="stale").path.read_text()
    assert "| tcp/12222 ssh ⚠ son çalışmada UNVERIFIED |" in text
    assert "| tcp/18080 http |" in text  # değişmeyen işaretlenmez


def test_report_commands_hide_home_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from orbis.reporting.markdown import command_code, shorten_command, shorten_paths

    monkeypatch.setenv("HOME", "/home/alice")
    argv = ["ffuf", "-w", "/home/alice/lists/w.txt", "-o", "/ws/scans/0001/raw.json"]
    assert shorten_paths(argv, "/ws") == [
        "ffuf",
        "-w",
        "~/lists/w.txt",
        "-o",
        "<workspace>/scans/0001/raw.json",
    ]
    assert "alice" not in command_code(argv, "/ws").text
    # ~ tırnak dışında kalır (yapıştırınca genişler); boşluklu yol yine alıntılanır
    assert shorten_command(["ffuf", "-w", "/home/alice/my lists/w.txt"]) == (
        "ffuf -w ~/'my lists/w.txt'"
    )
    assert "-w ~/lists/w.txt" in command_code(argv, "/ws").text
