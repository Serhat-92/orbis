"""Workflow yerleştirme, ``when`` ve adım → tarama isteği (Faz 4 dal 2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from orbis.adapters.base import ScanRequest
from orbis.core.application import Application
from orbis.core.exceptions import InvalidProfileError, InvalidTargetError, OrbisError
from orbis.core.models.enums import TestType
from orbis.scope.rules import RuleAction
from orbis.workflow.expressions import (
    Context,
    ExpressionError,
    Ref,
    StepOutcome,
    evaluate_when,
    parse_template,
    render,
    render_value,
)
from orbis.workflow.loader import parse_workflow
from orbis.workflow.requests import step_request
from orbis.workflow.schema import When

EK_D = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"


@pytest.fixture
def wf():  # type: ignore[no-untyped-def]
    return parse_workflow(EK_D.read_text())


# ------------------------------------------------------------------ ayrıştırma


def test_parse_template_parts() -> None:
    assert parse_template("plain") == ["plain"]
    assert parse_template("${inputs.target}") == [Ref("inputs", "target")]
    assert parse_template("${item.url}FUZZ") == [Ref("item", "url"), "FUZZ"]
    assert parse_template("a ${steps.svc.count} b") == ["a ", Ref("steps", "svc", "count"), " b"]
    assert parse_template("$5 and $HOME stay literal") == ["$5 and $HOME stay literal"]
    assert parse_template("") == []


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        ("${inputs.target", "kapanmamış"),
        ("${${inputs.a}}", "iç içe"),
        ("${inputs.a.b}", "geçersiz başvuru"),
        ("${Inputs.a}", "geçersiz başvuru"),
        ("${inputs.}", "geçersiz başvuru"),
        ("${steps.a}", "geçersiz başvuru"),
        ("${item.url-1}", "geçersiz başvuru"),
        ("{{ 7 * 7 }}", "Jinja"),
        ("{% for x in y %}", "Jinja"),
        ("$(id)", "kabuk"),
        ("`id`", "kabuk"),
        ("x" * 5000, "karakteri aşıyor"),
    ],
)
def test_parse_template_rejections(text: str, needle: str) -> None:
    with pytest.raises(ExpressionError) as e:
        parse_template(text)
    assert e.value.code == "E7013" and needle in e.value.what


# ------------------------------------------------------------------ yerleştirme


CTX = Context(
    inputs={"target": "10.10.10.5", "evil": "${inputs.target}", "port": 8080},
    item={"url": "http://10.10.10.5/", "port": 80, "missing": None, "flag": True, "list": [1]},
    steps={"services": {"count": 2}},
)


def test_render_values() -> None:
    assert render("${inputs.target}", CTX) == "10.10.10.5"
    assert render("${item.url}FUZZ", CTX) == "http://10.10.10.5/FUZZ"
    assert render("${inputs.port}", CTX) == "8080"
    assert render("n=${steps.services.count}", CTX) == "n=2"
    assert render_value({"a": ["${item.port}", 3], "b": "${inputs.target}"}, CTX) == {
        "a": ["80", 3],
        "b": "10.10.10.5",
    }


def test_render_is_single_pass() -> None:
    """Yerleştirilen değer ``${…}`` içerse bile yeniden yorumlanmaz."""
    assert render("${inputs.evil}", CTX) == "${inputs.target}"


@pytest.mark.parametrize(
    "text",
    [
        "${inputs.nope}",
        "${item.missing}",
        "${item.flag}",
        "${item.list}",
        "${steps.dirs.count}",
        "${steps.services.nope}",
    ],
)
def test_render_errors_are_explicit(text: str) -> None:
    with pytest.raises(ExpressionError) as e:
        render(text, CTX)
    assert e.value.code == "E7017"


def test_item_outside_for_each() -> None:
    with pytest.raises(ExpressionError, match="öğe yok"):
        render("${item.url}", Context(inputs={"a": "b"}))


# ------------------------------------------------------------------ when


def test_evaluate_when() -> None:
    done = {"sel": StepOutcome("completed", results=2), "empty": StepOutcome("completed")}
    assert evaluate_when(None, done)
    assert evaluate_when(When(step="sel"), done)
    assert evaluate_when(When(step="sel", has_results=True), done)
    assert not evaluate_when(When(step="empty", has_results=True), done)
    assert evaluate_when(When(step="empty", has_results=False), done)
    assert not evaluate_when(When(step="sel", status="failed"), done)
    assert evaluate_when(When(step="sel", status="completed", has_results=True), done)
    assert not evaluate_when(When(step="sel", status="completed", has_results=False), done)
    with pytest.raises(ExpressionError) as e:
        evaluate_when(When(step="later"), done)
    assert e.value.code == "E7017"


# ------------------------------------------------------------------ adım → istek


def test_step_request_matches_cli_shape(wf: Any) -> None:
    services = step_request(wf.step("services"), Context(inputs={"target": "10.10.10.5"}))
    # cli: orbis scan services 10.10.10.5 --profile standard --timeout 1800
    assert services == ScanRequest(
        targets=("10.10.10.5",), profile="standard", options={"timeout": 1800}
    )
    dirs = step_request(
        wf.step("dirs"),
        Context(inputs={"dir_profile": "fast"}, item={"url": "http://10.10.10.5/"}),
    )
    assert dirs.targets == ("http://10.10.10.5/FUZZ",) and dirs.profile == "fast"
    assert dirs.options == {"timeout": 1800}


def test_step_request_options_and_errors(wf: Any) -> None:
    step = wf.step("services").model_copy(
        update={"with_": {"targets": ["a.example", "b.example"], "ports": 443, "wordlist": "/w"}}
    )
    req = step_request(step, Context())
    assert req.targets == ("a.example", "b.example")
    assert req.options == {"ports": "443", "wordlist": "/w", "timeout": 1800}
    with pytest.raises(ValueError, match="tarama adımı değil"):
        step_request(wf.step("report"), Context())
    for bad in ({"profile": "fast"}, {"targets": []}, {"targets": [1]}):
        with pytest.raises(ExpressionError):
            step_request(wf.step("services").model_copy(update={"with_": bad}), Context())


# ------------------------------------------------------------------ CLI ile aynı yol


@pytest.fixture
def scoped(app: Application) -> Application:
    app.scope.add_rule(
        app.scope.build_rule(
            "192.0.2.0/24", RuleAction.INCLUDE, (TestType.ACTIVE_DISCOVERY, TestType.ACTIVE_WEB)
        )
    )
    return app


async def test_workflow_request_gets_the_same_preview_as_cli(
    scoped: Application, wf: Any, fake_nmap_path: Path
) -> None:
    ctx = Context(inputs={"target": "192.0.2.10"})
    from_wf = await scoped.scans.prepare(
        "nmap", step_request(wf.step("services"), ctx), dry_run=True
    )
    from_cli = await scoped.scans.prepare(
        "nmap",
        ScanRequest(targets=("192.0.2.10",), profile="standard", options={"timeout": 1800}),
        dry_run=True,
    )
    assert from_wf.allowed and from_wf.spec.argv == from_cli.spec.argv
    assert [d.reason for d in from_wf.decisions] == [d.reason for d in from_cli.decisions]


async def test_out_of_scope_value_rejected_like_cli(scoped: Application, wf: Any) -> None:
    ctx = Context(inputs={"target": "203.0.113.9"})
    from_wf = await scoped.scans.prepare(
        "nmap", step_request(wf.step("services"), ctx), dry_run=True
    )
    from_cli = await scoped.scans.prepare(
        "nmap", ScanRequest(targets=("203.0.113.9",), options={"timeout": 1800}), dry_run=True
    )
    assert not from_wf.allowed
    assert from_wf.rejection == from_cli.rejection


@pytest.mark.parametrize(
    ("value", "error"),
    [
        ("-oX /tmp/pwn", InvalidTargetError),  # T1: seçenek gibi görünen hedef
        ("192.0.2.10;id", InvalidTargetError),  # T2: kabuk meta karakteri
        ("192.0.2.10 -iL /etc/passwd", InvalidTargetError),
    ],
)
async def test_injected_values_hit_adapter_validation(
    scoped: Application, wf: Any, value: str, error: type[OrbisError]
) -> None:
    """Yerleştirilen değer argv'ye girmeden adaptörün normal doğrulamasından geçer."""
    req = step_request(wf.step("services"), Context(inputs={"target": value}))
    with pytest.raises(error) as from_wf:
        await scoped.scans.prepare("nmap", req, dry_run=True)
    with pytest.raises(error) as from_cli:
        await scoped.scans.prepare("nmap", ScanRequest(targets=(value,)), dry_run=True)
    assert from_wf.value.code == from_cli.value.code


async def test_profile_from_input_is_checked(scoped: Application, wf: Any, wordlist: Path) -> None:
    """Girdiden gelen profil de manifest profillerine karşı doğrulanır (CLI ile aynı E1007).

    Wordlist açıkça verilir: aksi hâlde sonuç, makinede SecLists kurulu olup olmamasına
    bağlı olurdu (FFUF önce wordlist'i çözer).
    """
    step = wf.step("dirs").model_copy(
        update={"with_": {**wf.step("dirs").with_, "wordlist": str(wordlist)}}
    )
    req = step_request(
        step, Context(inputs={"dir_profile": "turbo"}, item={"url": "http://192.0.2.10/"})
    )
    with pytest.raises(InvalidProfileError):
        await scoped.scans.prepare("ffuf", req, dry_run=True)
