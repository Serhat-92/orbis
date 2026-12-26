"""Workflow onay istemi arayüz dilinin tuşlarını kullanır (B-01).

Önceden İngilizce arayüz "e=yes, t=…, h=no" gösteriyordu ve ``y`` sessizce "hayır" sayılıyordu.
Şimdi İngilizcede y/a/n/l, Türkçede e/t/h/s; geçersiz girişte yeniden sorulur; Enter hayırdır."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from orbis import i18n
from orbis.cli.commands import workflow as wf
from orbis.core.models.enums import Risk
from orbis.core.services.workflow_executor import TaskPreview

PREVIEW = TaskPreview(
    run="R-1",
    label="ports",
    step="ports",
    tool="nmap",
    risk=Risk.ACTIVE_LIGHT,
    argv=("nmap", "-sV", "--", "192.0.2.10"),
    decisions=(("192.0.2.10", True, "include:r1"),),
    warnings=(),
    for_each=None,
)


@pytest.fixture(params=["tr", "en"])
def lang(request: pytest.FixtureRequest) -> Iterator[str]:
    i18n.set_language(request.param)
    yield request.param
    i18n.set_language("tr")


def ask(monkeypatch: pytest.MonkeyPatch, *answers: str) -> tuple[str, list[str]]:
    """Yanıtları sırayla verir; ``""`` Enter'dır (istemin varsayılanı döner)."""
    queue = list(answers)
    prompts: list[str] = []

    def fake_prompt(text: str, default: Any = None, **_: Any) -> str:
        prompts.append(f"{text} [{default}]")
        answer = queue.pop(0)
        return answer if answer else str(default)

    monkeypatch.setattr(wf.typer, "prompt", fake_prompt)
    result = wf.ConsoleUI().ask_approval(PREVIEW)
    assert not queue, "istem beklenenden önce sona erdi"
    return str(result), prompts


KEYS = {
    "tr": {"e": "yes", "t": "all", "h": "no", "s": "later"},
    "en": {"y": "yes", "a": "all", "n": "no", "l": "later"},
}


def test_keys_of_the_ui_language(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for key, expected in KEYS[lang].items():
        for typed in (key, key.upper(), f" {key} "):
            assert ask(monkeypatch, typed)[0] == expected, (lang, typed)


def test_prompt_lists_the_keys_it_accepts(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    _, prompts = ask(monkeypatch, "")
    text = prompts[0]
    for key in KEYS[lang]:
        assert f"{key}=" in text, (lang, text)
    other = KEYS["en" if lang == "tr" else "tr"]
    assert not any(f"{k}=" in text for k in other if k not in KEYS[lang]), text


def test_enter_means_no(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    assert ask(monkeypatch, "")[0] == "no"


def test_invalid_input_asks_again(lang: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Geçersiz giriş (öteki dilin "evet"i dahil) hayır sayılmaz; istem yeniden sorulur."""
    yes = next(k for k, v in KEYS[lang].items() if v == "yes")
    other_yes = "y" if lang == "tr" else "e"
    result, prompts = ask(monkeypatch, other_yes, "maybe", yes)
    assert result == "yes"
    assert len(prompts) == 3
