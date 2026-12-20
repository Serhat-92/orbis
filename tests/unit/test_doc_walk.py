"""Belge yürüyüşü (Faz 7 dal 8): lab güvencesi tüm ``orbis`` komutlarında, dil eşliği.

Uçtan uca yürüyüş CI'da (``guide-walk`` ve ``integration`` işleri) çalışır; burada yalnızca
blokların ayrıştırılması ve denetimler.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).parents[2]


@pytest.fixture(scope="module")
def walk() -> ModuleType:
    spec = importlib.util.spec_from_file_location("guide_walk", REPO / "scripts" / "guide_walk.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _md(*lines: str) -> str:
    return "<!-- guide-walk -->\n```bash\n" + "\n".join(lines) + "\n```\n"


@pytest.mark.parametrize(
    "line",
    [
        "orbis scan services 10.0.0.1 --ports 80",
        "orbis scan web http://192.0.2.10/",
        "orbis workflow run web-recon-basic -i target=192.0.2.1 -i ports=80",
        "ORBIS_LANG=en orbis scan run ffuf https://example.com/FUZZ --yes",
        "orbis scope add 10.0.0.0/8 --tests active-web",
        "orbis suggest run 1 http://127.0.0.10/",
    ],
)
def test_every_orbis_command_is_lab_only(walk: ModuleType, line: str) -> None:
    with pytest.raises(ValueError, match="lab dışı"):
        walk.walk_blocks(_md(line))


@pytest.mark.parametrize(
    "line",
    [
        "orbis scan services 127.0.0.1 --ports 12222,18080",
        "orbis scan run ffuf http://127.0.0.1:18080/ --wordlist lab/wordlist-small.txt",
        "orbis workflow run web-recon-basic -i target=127.0.0.1 -i ports=12222,18080",
        "orbis scope add 12222,18080 --kind port",
        "orbis suggest                # ör. [1] whatweb → http://127.0.0.1:18080/",
        "orbis assets show 127.0.0.1  # http://example.com/ yalnızca yorumda",
        "git clone https://github.com/Serhat-92/orbis && cd orbis",
        "orbis --version",
    ],
)
def test_lab_commands_and_other_programs_pass(walk: ModuleType, line: str) -> None:
    assert walk.walk_blocks(_md(line))


def test_unmarked_blocks_are_not_checked(walk: ModuleType) -> None:
    assert walk.walk_blocks("```bash\norbis scan services 10.0.0.1\n```\n") == []


def test_same_commands_ignores_comments_and_spacing(walk: ModuleType) -> None:
    tr = _md("orbis init lab   # workspace", "", "orbis suggest  # öneriler")
    en = _md("orbis init lab # workspace", "orbis suggest # suggestions")
    assert walk.same_commands(tr, en) == []


def test_same_commands_reports_differences(walk: ModuleType) -> None:
    tr = _md("orbis init lab")
    assert walk.same_commands(tr, _md("orbis init demo")) == [
        "blok 1: tr ['orbis init lab'] / en ['orbis init demo']"
    ]
    assert walk.same_commands(tr, tr + _md("orbis suggest")) == ["blok sayısı farklı: tr 1, en 2"]


def test_language_pairs_run_the_same_commands(walk: ModuleType) -> None:
    for tr_doc, en_doc in walk.PAIRS:
        tr = (REPO / tr_doc).read_text(encoding="utf-8")
        en = (REPO / en_doc).read_text(encoding="utf-8")
        assert walk.commands(en), en_doc
        assert walk.same_commands(tr, en) == [], (tr_doc, en_doc)


def test_existing_guide_still_passes_the_stricter_check(walk: ModuleType) -> None:
    assert len(walk.walk_blocks((REPO / "docs/plugin-guide/01-baslangic.md").read_text())) >= 3


@pytest.mark.parametrize(
    ("name", "passed"),
    [
        ("ORBIS_TOOLS_FFUF_EXECUTABLE", True),
        ("ORBIS_TOOLS_WHATWEB_EXECUTABLE", True),
        ("ORBIS_HOME", False),
        ("ORBIS_TOOLS_FFUF", False),
        ("GITHUB_TOKEN", False),
        ("DOCKERHUB_TOKEN", False),
    ],
)
def test_only_tool_paths_reach_the_walk(walk: ModuleType, name: str, passed: bool) -> None:
    """Yürüyüşe ortamdan yalnızca vekil ayarları ve araç yolları geçer; jeton geçmez."""
    assert bool(walk.PASS_ENV_PATTERN.fullmatch(name)) is passed


def test_every_document_ci_walks_has_marked_blocks(walk: ModuleType) -> None:
    """CI'daki her ``guide_walk.py --doc`` belgesi var ve işaretli blok taşıyor (boş yürüyüş yok)."""
    import re

    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    docs = re.findall(r"guide_walk\.py [^\n]*--doc (\S+)", ci)
    assert len(docs) >= 5, docs
    for doc in docs:
        assert walk.walk_blocks((REPO / doc).read_text(encoding="utf-8")), doc
