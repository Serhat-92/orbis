"""Workflow şeması, statik doğrulama ve risk özeti (spec 11.3, Ek D; Faz 4 dal 1)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from orbis.core.application import Application
from orbis.core.models.enums import Risk, TestType
from orbis.core.services.workflows import WorkflowService, adapter_infos
from orbis.plugins.health import Health, HealthReport
from orbis.scope.rules import RuleAction
from orbis.workflow.loader import WorkflowError, parse_workflow
from orbis.workflow.validation import AdapterInfo, Validation, validate

EK_D = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"


@pytest.fixture
def infos(app: Application) -> dict[str, AdapterInfo]:
    return adapter_infos(app.adapters)


def ek_d() -> dict[str, Any]:
    data = yaml.safe_load(EK_D.read_text().replace("on: [TIMEOUT]", "'on': [TIMEOUT]"))
    assert isinstance(data, dict)
    return data


def check(
    data: dict[str, Any], infos: dict[str, AdapterInfo], platform: str = "0.4.0"
) -> Validation:
    return validate(parse_workflow(yaml.safe_dump(data, allow_unicode=True)), infos, platform)


def codes(v: Validation) -> dict[str, str]:
    return {i.where: i.code for i in v.errors}


def step(data: dict[str, Any], sid: str) -> dict[str, Any]:
    return next(s for s in data["steps"] if s["id"] == sid)


# ------------------------------------------------------------------ Ek D


def test_ek_d_example_is_valid_and_summary_matches_spec(infos: dict[str, AdapterInfo]) -> None:
    """Spec Ek D örneği, dosyadan birebir: geçer ve özet Ek D'deki bilgiyi verir."""
    v = validate(parse_workflow(EK_D.read_text()), infos, "0.4.0")
    assert v.ok, v.errors
    assert [s.id for s in v.steps] == ["services", "http_services", "tech", "dirs", "report"]
    assert v.max_risk is Risk.ACTIVE
    assert [(s.id, s.approval, s.for_each) for s in v.approval_steps] == [
        ("dirs", "her çalıştırmada", "http_services")
    ]
    tech = next(s for s in v.steps if s.id == "tech")
    assert tech.risk is Risk.ACTIVE_LIGHT and tech.approval == "onaysız"
    # dirs profili bir girdiden geliyor: riskin varsayılandan hesaplandığı söylenir
    assert [w.where for w in v.warnings] == ["steps.dirs.with.profile"]


def test_ek_d_needs_newer_platform(infos: dict[str, AdapterInfo]) -> None:
    v = validate(parse_workflow(EK_D.read_text()), infos, "0.3.0")
    assert codes(v) == {"min_platform": "E7015"}


def test_yaml_on_key_is_not_a_boolean() -> None:
    """YAML 1.1 ``on`` → True dönüşümü spec'in kendi örneğini bozuyordu."""
    wf = parse_workflow(EK_D.read_text())
    retry = wf.step("dirs").retry
    assert retry is not None and retry.on == ("TIMEOUT",) and retry.max_attempts == 2
    raw = parse_workflow(
        "id: a\nname: b\nversion: 1\nsteps: [{id: x, uses: nmap, with: {targets: yes, profile: no}}]"
    )
    assert raw.steps[0].with_ == {"targets": "yes", "profile": "no"}


# ------------------------------------------------------------------ şema


@pytest.mark.parametrize(
    ("mutate", "where"),
    [
        (lambda d: step(d, "dirs").update(aprovall="required"), "steps.dirs.aprovall"),
        (lambda d: d.update(stepz=[]), "stepz"),
        (lambda d: step(d, "dirs").update(approval="sometimes"), "steps.dirs.approval"),
        (lambda d: step(d, "dirs")["retry"].update(on=["REJECTED"]), "steps.dirs.retry.on"),
        (
            lambda d: step(d, "dirs")["retry"].update(max_attempts=99),
            "steps.dirs.retry.max_attempts",
        ),
        (lambda d: d["inputs"]["target"].update(type="ip_range"), "inputs.target.type"),
        (lambda d: d["steps"].append(copy.deepcopy(step(d, "tech"))), "steps"),
        (lambda d: step(d, "tech").update(id="Tech-1"), "steps.Tech-1.id"),
    ],
)
def test_schema_rejections(mutate: Any, where: str) -> None:
    data = ek_d()
    mutate(data)
    with pytest.raises(WorkflowError) as e:
        parse_workflow(yaml.safe_dump(data, allow_unicode=True))
    assert e.value.code == "E7010"
    assert where in [i.where for i in e.value.issues], e.value.issues


def test_retry_never_on_rejection_has_clear_message() -> None:
    data = ek_d()
    step(data, "dirs")["retry"]["on"] = ["DECLINED"]
    with pytest.raises(WorkflowError) as e:
        parse_workflow(yaml.safe_dump(data))
    assert "asla yeniden denenmez" in e.value.issues[0].message


# ------------------------------------------------------------------ grafik


def test_cycle_rejected_and_named(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    step(data, "services")["needs"] = ["report"]
    v = check(data, infos)
    [err] = [i for i in v.errors if i.code == "E7011"]
    assert err.where == "steps"
    for sid in ("services", "http_services", "report"):
        assert sid in err.message
    assert err.message.startswith("döngü: ")


def test_self_and_unknown_needs(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    step(data, "tech")["needs"] = ["http_services", "tech", "ghost"]
    v = check(data, infos)
    msgs = [(i.code, i.message) for i in v.errors]
    assert ("E7011", "adım kendisine bağımlı olamaz") in msgs
    assert ("E7013", "bilinmeyen adım: ghost") in msgs


def test_all_problems_reported_together(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    step(data, "services")["uses"] = "masscan"
    step(data, "dirs")["timeout"] = 999_999
    step(data, "report")["with"]["format"] = "pdf"
    v = check(data, infos)
    assert codes(v) == {
        "steps.services.uses": "E7014",
        "steps.dirs.timeout": "E7016",
        "steps.report.with.format": "E7010",
    }


# ------------------------------------------------------------------ tipler


def test_type_mismatch_for_each(infos: dict[str, AdapterInfo]) -> None:
    """dnsx ad ister; HTTP servis listesiyle beslenemez."""
    data = ek_d()
    step(data, "tech")["uses"] = "dnsx"
    step(data, "tech")["with"] = {"targets": "${item.url}"}
    v = check(data, infos)
    assert codes(v)["steps.tech.for_each"] == "E7012"
    assert "service" in v.errors[0].message and "hostname" in v.errors[0].message


def test_input_type_must_feed_target(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    data["inputs"]["site"] = {"type": "hostname"}
    step(data, "tech")["with"]["url"] = "${inputs.site}"
    v = check(data, infos)
    assert codes(v)["steps.tech.with.url"] == "E7012"


def test_select_entity_and_fields(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    sel = step(data, "http_services")["with"]
    sel["where"] = {"nmae": {"in": ["http"]}}
    assert codes(check(data, infos))["steps.http_services.with.where"] == "E7010"
    sel["where"] = {"state": "open"}  # spec 11.3 kısaltması
    assert check(data, infos).ok
    sel["entity"] = "technology"  # nmap teknoloji üretmez
    assert codes(check(data, infos))["steps.http_services.with.entity"] == "E7012"
    del sel["entity"]
    sel["from"] = "report"
    assert codes(check(data, infos))["steps.http_services.with.from"] == "E7013"


def test_item_fields_follow_selected_entity(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    step(data, "tech")["with"]["url"] = "${item.path}"  # servis öğesinde path yok
    assert codes(check(data, infos))["steps.tech.with.url"] == "E7013"


# ------------------------------------------------------------------ başvurular


@pytest.mark.parametrize(
    "ref",
    [
        "${__import__('os').system('id')}",
        "${inputs.target.__class__}",
        "${inputs['target']}",
        "${inputs.target + 1}",
        "${ inputs.target | upper }",
        "${steps.services}",
        "${env.HOME}",
    ],
)
def test_only_dotted_paths_are_references(infos: dict[str, AdapterInfo], ref: str) -> None:
    data = ek_d()
    step(data, "services")["with"]["targets"] = ref
    v = check(data, infos)
    assert codes(v)["steps.services.with.targets"] == "E7013"


def test_reference_scoping(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    step(data, "services")["with"]["targets"] = "${item.url}"  # for_each yok
    step(data, "tech")["with"]["url"] = "${steps.dirs.url}"  # dirs bağımlılık değil
    step(data, "dirs")["with"]["profile"] = "${inputs.nope}"
    step(data, "dirs")["when"]["step"] = "tech"  # bağımlılık değil
    del step(data, "tech")["needs"]
    v = check(data, infos)
    assert codes(v) == {
        "steps.services.with.targets": "E7013",
        "steps.tech.for_each": "E7013",
        "steps.tech.with.url": "E7013",
        "steps.dirs.with.profile": "E7013",
        "steps.dirs.when.step": "E7013",
        "steps.tech.when.step": "E7013",  # needs kaldırılınca when başvurusu da geçersiz
    }


# ------------------------------------------------------------------ adaptör kısıtları


def test_adapter_constraints(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    step(data, "tech")["with"]["profile"] = "turbo"
    step(data, "dirs")["approval"] = "auto"  # FFUF AKTİF
    step(data, "dirs")["with"]["headers"] = "x"
    step(data, "services")["with"] = {"profile": "fast"}
    v = check(data, infos)
    assert codes(v) == {
        "steps.tech.with.profile": "E7016",
        "steps.dirs.approval": "E7016",
        "steps.dirs.with.headers": "E7010",
        "steps.services.with": "E7010",
    }


def test_intrusive_always_needs_approval() -> None:
    fake = {
        "boom": AdapterInfo(
            "boom",
            ("network_target",),
            ("service",),
            TestType.INTRUSIVE,
            {"standard": Risk.INTRUSIVE},
        )
    }
    data = {
        "id": "x",
        "name": "x",
        "version": 1,
        "steps": [
            {"id": "a", "uses": "boom", "approval": "by_risk", "with": {"targets": "10.0.0.1"}}
        ],
    }
    v = check(data, fake)
    assert v.steps[0].approval == "her zaman (MÜDAHALECİ)"
    data["steps"][0]["approval"] = "auto"
    assert codes(check(data, fake)) == {"steps.a.approval": "E7016"}


def test_unused_input_is_a_warning(infos: dict[str, AdapterInfo]) -> None:
    data = ek_d()
    data["inputs"]["unused"] = {"type": "string"}
    v = check(data, infos)
    assert v.ok and "inputs.unused" in [w.where for w in v.warnings]


# ------------------------------------------------------------------ servis ve CLI


def _write(tmp_path: Path, platform: str = "0.3.0") -> Path:
    p = tmp_path / "wrb.yaml"
    p.write_text(EK_D.read_text().replace('min_platform: "0.4.0"', f'min_platform: "{platform}"'))
    return p


async def test_service_tool_health_and_scope(app: Application, tmp_path: Path) -> None:
    app.scope.add_rule(
        app.scope.build_rule("192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY,))
    )

    async def health() -> dict[str, HealthReport]:
        return {
            "ffuf": HealthReport("ffuf", "ffuf", False, None, None, "bulunamadı", {}, Health.MISS)
        }

    svc = WorkflowService(
        adapters=lambda: app.adapters,
        health=health,
        scope_check=lambda v, t, c, p: app.scope.check(
            v, t, ports=p, record=False, contacts_target=c
        ),
    )
    r = await svc.inspect(_write(tmp_path), {"target": "192.0.2.10"})
    assert r.validation.ok
    assert ("E2001", "steps.dirs.uses") in [(w.code, w.where) for w in r.validation.warnings]
    assert r.test_types == [TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB]
    [c] = r.inputs
    assert c.allowed and [d.test_type for d in c.decisions] == [TestType.ACTIVE_DISCOVERY]

    blocked = await svc.inspect(_write(tmp_path), {"target": "203.0.113.9"}, check_tools=False)
    assert not blocked.inputs[0].allowed
    bad = await svc.inspect(_write(tmp_path), {"nope": "1"}, check_tools=False)
    assert ("E7013", "--input nope") in [(e.code, e.where) for e in bad.validation.errors]
    assert "inputs.target" in [w.where for w in bad.validation.warnings]  # zorunlu, verilmedi
    # show/validate hiçbir kapsam kararını denetim günlüğüne yazmaz (çalıştırma yok)
    assert not [e for e in app.audit.read() if e["event"] == "scope.decision"]


def test_cli_validate_and_show(app: Application, tmp_path: Path) -> None:
    from orbis.cli.main import app as cli
    from orbis.cli.state import STATE

    app.scope.add_rule(
        app.scope.build_rule(
            "10.10.10.5", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    STATE._app, STATE.workspace = app, "lab"
    runner = CliRunner()
    good, newer = _write(tmp_path), tmp_path / "newer.yaml"
    newer.write_text(EK_D.read_text().replace('min_platform: "0.4.0"', 'min_platform: "9.9.0"'))
    broken = tmp_path / "broken.yaml"
    broken.write_text("id: x\nname: x\nversion: 1\nsteps: [{id: a, uses: nmap, aprovall: auto}]\n")
    try:

        def run(*args: str) -> Any:
            return runner.invoke(cli, list(args), catch_exceptions=False)

        r = run("workflow", "validate", str(good), "--no-check-tools")
        assert r.exit_code == 0 and "doğrulama geçti" in r.output
        r = run("workflow", "validate", str(newer), "--no-check-tools")
        assert r.exit_code == 1 and "E7015" in r.output
        r = run("workflow", "validate", str(broken))
        assert r.exit_code == 1 and "aprovall" in r.output and "bilinmeyen alan" in r.output
        r = run("workflow", "validate", str(good), "--no-check-tools", "-i", "target=203.0.113.9")
        assert r.exit_code == 3 and "reddedildi" in r.output
        assert run("workflow", "validate", str(good), "-i", "target").exit_code == 2

        r = run("workflow", "show", str(good), "--no-check-tools", "--input", "target=10.10.10.5")
        assert r.exit_code == 0, r.output
        out = " ".join(r.output.split())  # test terminali dar: satır kaydırmalarını yok say
        assert (
            "Adımlar: 5 En yüksek risk: AKTİF Gerekli test türleri: active-discovery, active-web"
            in out
        )
        assert (
            "Onay gerektiren adımlar: dirs (her çalıştırmada, her http_services öğesi için)" in out
        )
        assert "Kapsam kontrolü: ✔ 10.10.10.5 [active-discovery] (r1)" in out

        data = json.loads(run("--json", "workflow", "show", str(good), "--no-check-tools").output)
        assert data["max_risk"] == "active" and data["ok"] is True
        assert [s["id"] for s in data["steps"] if s["approval"] != "onaysız"] == ["dirs"]
        bad = json.loads(run("--json", "workflow", "validate", str(broken)).output)
        assert bad["ok"] is False and bad["errors"][0]["where"] == "steps.a.aprovall"
    finally:
        STATE._app = None
        STATE.workspace = None


async def test_input_scope_check_uses_step_ports(app: Application, tmp_path: Path) -> None:
    """Sürüm demosunda bulunan hata: kapsamda port kuralı varken girdinin kapsam kontrolü
    adımın port listesi olmadan yapılıyor ve gerçek önizleme izin verse bile ret üretiyordu
    (``workflow run`` 3 ile çıkardı). Port listesi girdilerden yerleştirilir."""
    from orbis.scope.rules import RuleKind
    from orbis.workflow.templates import templates_dir

    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.10", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    app.scope.add_rule(app.scope.build_rule("22,80", RuleAction.INCLUDE, kind=RuleKind.PORT))
    src = templates_dir() / "web-recon-basic.yaml"
    ok = await app.workflows.inspect(
        src, {"target": "192.0.2.10", "ports": "22,80"}, check_tools=False
    )
    assert [d.allowed for d in ok.inputs[0].decisions] == [True]
    outside = await app.workflows.inspect(
        src, {"target": "192.0.2.10", "ports": "22,3306"}, check_tools=False
    )
    assert [d.allowed for d in outside.inputs[0].decisions] == [False]  # 3306 kapsam dışı
