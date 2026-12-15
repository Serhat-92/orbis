"""scripts/check_dco.py: imza kuralı (saf; git çağırmaz)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location("check_dco", ROOT / "scripts" / "check_dco.py")
assert spec is not None and spec.loader is not None
dco = importlib.util.module_from_spec(spec)
sys.modules["check_dco"] = dco  # dataclass modülü sys.modules'da arar
spec.loader.exec_module(dco)


def c(message: str, author: str = "Ada", parents: int = 1) -> object:
    return dco.Commit("a" * 40, author, parents, message)


def test_signed_commit_passes() -> None:
    assert dco.missing([c("feat: x\n\nSigned-off-by: Ada Lovelace <ada@example.com>\n")]) == []


def test_unsigned_and_malformed_fail() -> None:
    bad = [
        c("feat: x"),
        c("feat: x\n\nSigned-off-by: Ada"),  # e-posta yok
        c("feat: x\n\nsigned-off-by: Ada <ada@example.com>"),  # büyük/küçük harf
        c("feat: x\n\nAcked-by: Ada <ada@example.com>"),
    ]
    assert dco.missing(bad) == bad


def test_bots_and_merges_are_exempt() -> None:
    assert dco.missing([c("chore(deps): bump", author="dependabot[bot]")]) == []
    assert dco.missing([c("Merge branch 'main'", parents=2)]) == []
