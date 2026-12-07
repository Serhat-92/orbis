"""T7: workflow içinde kod çalıştırma girişimleri reddedilir (spec 11.4, 13.2; Faz 4 DoD 5).

Kapsam: yükleme (``tests/security/test_workflow_load.py``) + şablon dilbilgisi +
yerleştirme. Hypothesis ile rastgele girdi: ayrıştırıcı ya ``ExpressionError`` ile reddeder ya
da yalnızca izinli yolları döndürür; başka hiçbir istisna veya yan etki yoktur.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from orbis.core.application import Application
from orbis.core.services.workflows import adapter_infos
from orbis.workflow.expressions import Context, ExpressionError, Ref, parse_template, render
from orbis.workflow.loader import parse_workflow
from orbis.workflow.validation import validate

NAME = re.compile(r"^[a-z_][a-z0-9_]{0,63}$")
EK_D = Path(__file__).parents[1] / "fixtures" / "workflows" / "web-recon-basic.yaml"

ATTEMPTS = [
    "${__import__('os').system('id')}",
    "${inputs.target.__class__.__mro__}",
    "${inputs['target']}",
    "${inputs.target()}",
    "${inputs.target + inputs.target}",
    "${inputs.target|attr('x')}",
    "${eval('1')}",
    "{{ cycler.__init__.__globals__.os.popen('id').read() }}",
    "{% import os %}",
    "{# x #}",
    "$(id)",
    "`id`",
    "${${inputs.target}}",
    "${inputs.target",
]


@pytest.mark.parametrize("attempt", ATTEMPTS)
def test_attempts_rejected_by_parser(attempt: str) -> None:
    with pytest.raises(ExpressionError):
        parse_template(attempt)


@pytest.mark.parametrize("attempt", ATTEMPTS)
def test_attempts_rejected_at_validation(app: Application, attempt: str) -> None:
    """Aynı girişim, yükleme anındaki doğrulamada da (builtin adımlar dahil) hata üretir."""
    data = yaml.safe_load(EK_D.read_text().replace("on: [TIMEOUT]", "'on': [TIMEOUT]"))
    data["steps"][4]["with"]["format"] = attempt  # builtin/report
    data["steps"][0]["with"]["targets"] = attempt  # nmap
    v = validate(parse_workflow(yaml.safe_dump(data)), adapter_infos(app.adapters), "0.4.0")
    wheres = {i.where for i in v.errors if i.code == "E7013"}
    assert {"steps.services.with.targets", "steps.report.with.format"} <= wheres


@settings(max_examples=500)
@given(st.text(alphabet=st.characters(codec="utf-8"), max_size=80))
def test_parser_rejects_or_returns_allowed_paths_only(text: str) -> None:
    try:
        parts = parse_template(text)
    except ExpressionError:
        return
    for p in parts:
        if isinstance(p, Ref):
            assert p.kind in ("inputs", "item", "steps")
            assert NAME.match(p.name)
            assert p.field is None if p.kind != "steps" else NAME.match(p.field or "")
        else:
            assert isinstance(p, str) and p


@settings(max_examples=300)
@given(st.text(max_size=60))
def test_inserted_value_is_never_reinterpreted(value: str) -> None:
    """Rastgele değer (``${…}``, ``{{…}}``, ``$(…)`` dahil) birebir yerleşir."""
    assert render("${inputs.v}", Context(inputs={"v": value})) == value


@settings(max_examples=200)
@given(
    st.lists(
        st.one_of(
            st.text(alphabet="abc /:-.", min_size=1, max_size=5),
            st.sampled_from(["${inputs.a}", "${item.url}", "${steps.s.n}"]),
        ),
        max_size=6,
    )
)
def test_render_concatenates_parts(chunks: list[str]) -> None:
    text = "".join(chunks)
    ctx = Context(inputs={"a": "A"}, item={"url": "U"}, steps={"s": {"n": 7}})
    expected = text.replace("${inputs.a}", "A").replace("${item.url}", "U")
    assert render(text, ctx) == expected.replace("${steps.s.n}", "7")


def test_regex_operator_is_refused_with_reason(app: Application) -> None:
    """ReDoS: zaman sınırlı motor eklenmedi; regex açık bir nedenle reddedilir."""
    data = yaml.safe_load(EK_D.read_text().replace("on: [TIMEOUT]", "'on': [TIMEOUT]"))
    data["steps"][1]["with"]["where"] = {"name": {"regex": "^(a+)+$"}}
    v = validate(parse_workflow(yaml.safe_dump(data)), adapter_infos(app.adapters), "0.4.0")
    [err] = [i for i in v.errors if i.where == "steps.http_services.with.where"]
    assert err.code == "E7010" and "regex operatörü desteklenmiyor" in err.message
