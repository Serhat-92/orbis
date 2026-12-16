"""Replay Mode (Faz 7 dal 3) kabul testleri.

``nmap_xml@1`` için bilerek değiştirilmiş bir ``@2`` (tests/fixtures/replay/nmap_v2.py) ile:
replay → diff (beklenen ekleme, silme, değişiklik) → apply. Bozuk ham dosya reddedilir. Akış ağsız
bir ad alanında da çalıştırılır; dışarıya hiçbir bağlantı denemesi olmaz."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from typer.testing import CliRunner

from orbis.cli.main import app as cli
from orbis.cli.state import STATE
from orbis.core.application import Application
from orbis.core.exceptions import EvidenceIntegrityError, InputError, ParserNotFoundError
from orbis.parsers.base import get_parser
from orbis.storage.tables import ObservationRow, Replay
from tests.conftest import FIXTURES

REPLAY = Path(__file__).parents[1] / "fixtures" / "replay"
REPO = Path(__file__).parents[2]
NMAP = FIXTURES / "synthetic/nmap/7.95/basic_services.xml"


def _load_v2() -> None:
    spec = importlib.util.spec_from_file_location("nmap_v2", REPLAY / "nmap_v2.py")
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(importlib.util.module_from_spec(spec))


@pytest.fixture
def scanned(app: Application) -> tuple[Application, str]:
    _load_v2()
    return app, app.scans.import_file("nmap", NMAP).short_id


def view(app: Application) -> dict[str, Any]:
    """Envanterin, bulguların ve tarama diff'inin gördüğü her şey."""
    return {
        "hosts": sorted((h.ip, tuple(sorted(h.hostnames))) for h in app.inventory.hosts()),
        "services": sorted(
            (s.host.ip, s.port, s.product, s.version) for s in app.inventory.services()
        ),
        "findings": sorted(f.short_id for f in app.findings.query(None, None)),
        "active": _count(app, None),
    }


def _count(app: Application, replay_short: str | None) -> int:
    with app.db.session() as s:
        q = select(func.count()).select_from(ObservationRow)
        if replay_short is None:
            q = q.where(ObservationRow.replay_id.is_(None))
        else:
            rid = s.scalar(select(Replay.id).where(Replay.short_id == replay_short))
            q = q.where(ObservationRow.replay_id == rid)
        return int(s.scalar(q) or 0)


def test_parser_versions_coexist() -> None:
    _load_v2()
    assert get_parser("nmap_xml@1").version == 1 and get_parser("nmap_xml@2").version == 2
    with pytest.raises(ParserNotFoundError):
        get_parser("nmap_xml@9")


def test_replay_diff_apply_flow(scanned: tuple[Application, str]) -> None:
    app, sid = scanned
    before = view(app)

    # 1) replay: yeni gözlemler ayrı saklanır, envanter ve bulgular değişmez
    rp = app.replays.run(sid, "nmap_xml@2")
    assert rp.previous_parser_id == "nmap_xml@1" and rp.parser_id == "nmap_xml@2"
    assert rp.parse_status == "OK" and rp.observations > 0 and rp.state == "ready"
    assert view(app) == before
    assert _count(app, rp.short_id) == rp.observations

    # 2) diff: beklenen ekleme, silme ve değişiklik
    d = app.replays.diff(sid, rp.short_id)
    assert [(c.type, c.subject_key) for c in d.added] == [("hostname", "replay-v2.example.com")]
    assert [(c.type, c.subject_key) for c in d.removed] == [("service", "192.0.2.10:tcp/3306")]
    assert [(c.subject_key, c.attributes) for c in d.changed] == [
        ("192.0.2.10:tcp/80", ["product"])
    ]
    assert d.changed[0].before["product"] == "Apache httpd"
    assert d.changed[0].after["product"] == "Apache httpd (v2)"
    assert d.unchanged > 0

    # 3) apply: yeni gözlemler etkin; eskiler silinmez (replay kimliğinde kalır)
    old_active = before["active"]
    app.replays.apply(sid, rp.short_id)
    after = view(app)
    assert ("192.0.2.10", 80, "Apache httpd (v2)", "2.4.41") in after["services"]
    assert any("replay-v2.example.com" in names for _ip, names in after["hosts"])
    assert _count(app, rp.short_id) == old_active
    assert after["active"] == rp.observations
    # uygulanmış replay'de diff aynı farkları gösterir (eski ↔ etkin)
    again = app.replays.diff(sid, rp.short_id)
    assert (len(again.added), len(again.removed), len(again.changed)) == (1, 1, 1)
    assert [v.state for v in app.replays.list(sid)] == ["applied"]
    with pytest.raises(InputError):
        app.replays.apply(sid, rp.short_id)
    # yalnızca eski gözlemde olan servis envanterde kalır (belgelenmiş sınır)
    assert any(port == 3306 for _ip, port, _p, _v in after["services"])


def test_same_parser_replay_has_no_differences(scanned: tuple[Application, str]) -> None:
    app, sid = scanned
    rp = app.replays.run(sid)  # varsayılan: taramanın kendi parser'ı
    d = app.replays.diff(sid)
    assert rp.parser_id == "nmap_xml@1"
    assert (d.added, d.removed, d.changed) == ([], [], []) and d.unchanged > 0


@pytest.mark.parametrize("damage", ["modified", "missing"])
def test_corrupted_raw_output_is_rejected(scanned: tuple[Application, str], damage: str) -> None:
    app, sid = scanned
    raw = app.layout.scan_dir(sid) / "raw.xml"
    if damage == "modified":
        raw.chmod(0o600)  # kanıt dosyaları salt okunur saklanır
        raw.write_bytes(raw.read_bytes().replace(b"Apache", b"Apachf"))
    else:
        raw.unlink()
    with pytest.raises(EvidenceIntegrityError) as info:
        app.replays.run(sid, "nmap_xml@2")
    assert info.value.code == "E6003"
    assert app.replays.list(sid) == []


def test_unknown_scan_or_parser(scanned: tuple[Application, str]) -> None:
    app, sid = scanned
    with pytest.raises(InputError):
        app.replays.run("9999")
    with pytest.raises(ParserNotFoundError):
        app.replays.run(sid, "nmap_xml@9")
    with pytest.raises(InputError):
        app.replays.diff(sid)  # henüz replay yok


def test_replay_of_frozen_v060_workspace(isolated_home: Path) -> None:
    """Eski workspace'in kanıt özetleri doğrulanıyor; replay çalışıyor (risk: eksik sha256)."""
    shutil.copytree(
        REPO / "tests/compat/workspaces/v0.6.0", isolated_home / "data/workspaces/compat"
    )
    app = Application(workspace="compat")
    try:
        for sid in ("0001", "0002", "0003"):
            rp = app.replays.run(sid)
            d = app.replays.diff(sid, rp.short_id)
            assert (d.added, d.removed, d.changed) == ([], [], []), sid
    finally:
        app.close()


def test_cli_json(scanned: tuple[Application, str], isolated_home: Path) -> None:
    app, sid = scanned
    app.close()
    STATE._app = None
    STATE.workspace = None
    runner = CliRunner()

    def run(*args: str) -> Any:
        r = runner.invoke(cli, ["--json", *args], catch_exceptions=False)
        assert r.exit_code == 0, r.output
        return json.loads(r.output)

    try:
        made = run("replay", sid, "--parser", "nmap_xml@2")  # "run" yazılmadan
        assert made["replay"] == "P-0001" and made["created_at"].endswith("Z")
        d = run("replay", "diff", sid)
        assert [c["subject_key"] for c in d["removed"]] == ["192.0.2.10:tcp/3306"]
        with pytest.raises(InputError):
            runner.invoke(cli, ["--json", "replay", "apply", sid, "P-0001"], catch_exceptions=False)
        applied = run("replay", "apply", sid, "P-0001", "--yes")
        assert applied["replay"] == "P-0001" and "findings_created" in applied["inventory"]
        assert run("replay", "list")[0]["state"] == "applied"
    finally:
        if STATE._app is not None:
            STATE._app.close()
        STATE._app = None


def test_replay_flow_makes_no_network_attempt(tmp_path: Path) -> None:
    """Ağsız ad alanında (tests/netguard.py): import, replay, diff, apply; dışarıya hiçbir
    bağlantı denemesi yok."""
    from tests.netguard import run_offline, unavailable

    reason = unavailable()
    if reason:
        pytest.skip(reason)
    env = {
        "ORBIS_HOME": str(tmp_path / "data"),
        "ORBIS_CONFIG_HOME": str(tmp_path / "config"),
        "ORBIS_LANG": "tr",
        "PYTHONPATH": os.pathsep.join([str(REPO / "src"), str(REPO)]),
        "HOME": str(tmp_path),
    }
    import subprocess
    import sys

    # ``unshare -rn`` süreci ad alanında root'a eşler; orbis root'u reddeder (T11): ad alanı
    # içi root gerçek yetki değildir, bu yüzden bayrakla izin verilir.
    driver = [sys.executable, str(REPLAY / "orbis_with_v2.py"), "--i-know-what-i-am-doing"]
    # Hazırlık (init + import) ağ bekçisi dışında: import kapsam için ad çözer (replay'den
    # bağımsız, mevcut davranış). Bekçi altında yalnızca replay adımları çalışır.
    for step in (["init", "lab", "--accept-terms"], ["import", "nmap", str(NMAP)]):
        prep = subprocess.run(
            [*driver[:2], *step],
            env={**os.environ, **env},
            capture_output=True,
            text=True,
            check=False,
        )
        assert prep.returncode == 0, prep.stderr
    for step in (
        ["replay", "0001", "--parser", "nmap_xml@2"],
        ["replay", "diff", "0001"],
        ["replay", "apply", "0001", "P-0001", "--yes"],
    ):
        run = run_offline([*driver, *step], cwd=tmp_path, env=env)
        assert run.returncode == 0, (step, run.stdout, run.stderr)
        assert run.external() == [], (step, run.external())
