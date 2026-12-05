"""Tehdit modeli (spec 13.2) için güvenlik testleri."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aracim.adapters.base import ScanRequest
from aracim.adapters.nmap.adapter import NmapAdapter
from aracim.core.exceptions import InvalidTargetError, InvalidWorkspaceNameError, PathTraversalError
from aracim.core.models.enums import ParseStatus
from aracim.execution.validation import validate_target
from aracim.parsers.base import ParseContext
from aracim.parsers.nmap_xml import NmapXmlParser
from aracim.security.audit import AuditLog
from aracim.security.redaction import MASK, redact_argv, redact_text
from aracim.security.sanitize import sanitize_text
from aracim.workspace.layout import WorkspaceLayout, safe_join, validate_workspace_name

SRC = Path(__file__).parents[2] / "src" / "aracim"


# ---------------------------------------------------------------- T1
@pytest.mark.parametrize(
    "bad",
    ["-iL", "-iL /etc/shadow", "--script=x", "-oN /tmp/x", "-sS", "--", "-", "-10.0.0.1"],
)
def test_t1_option_like_targets_rejected(bad: str) -> None:
    with pytest.raises(InvalidTargetError):
        validate_target(bad)


@given(st.text(min_size=1, max_size=30))
def test_t1_no_user_value_in_argv_starts_with_dash(value: str) -> None:
    """Spec 17.3: adaptörün ürettiği argv'de hiçbir kullanıcı (hedef) değeri '-' ile başlamaz."""
    try:
        spec = NmapAdapter().build(ScanRequest(targets=(value,)), Path("/ws/0001"))
    except InvalidTargetError:
        return
    sep = spec.argv.index("--")
    assert all(not t.startswith("-") for t in spec.argv[sep + 1 :])


# ---------------------------------------------------------------- T2
@pytest.mark.parametrize(
    "bad",
    ["10.0.0.1;id", "a.com && id", "$(id).com", "`id`", "a.com|nc", "a.com\nb.com", "x>y", "a b"],
)
def test_t2_shell_meta_rejected(bad: str) -> None:
    with pytest.raises(InvalidTargetError):
        validate_target(bad)


def test_t2_no_shell_anywhere_in_source() -> None:
    offenders: list[str] = []
    for py in SRC.rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg == "shell":
                offenders.append(f"{py}: shell=")
            if isinstance(node, ast.Attribute) and node.attr in (
                "system",
                "popen",
                "create_subprocess_shell",
            ):
                offenders.append(f"{py}: {node.attr}")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + (
                    [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
                )
                if "subprocess" in names and "execution" not in py.parts:
                    offenders.append(f"{py}: import subprocess")
    assert offenders == []


# ---------------------------------------------------------------- T3
XXE = """<?xml version="1.0"?>
<!DOCTYPE nmaprun [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<nmaprun version="7.95"><host><address addr="192.0.2.1" addrtype="ipv4"/>
<hostnames><hostname name="&xxe;"/></hostnames></host></nmaprun>"""

LAUGHS = """<?xml version="1.0"?>
<!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">]>
<nmaprun version="7.95"><host><address addr="192.0.2.1" addrtype="ipv4"/>
<hostnames><hostname name="&lol3;"/></hostnames></host></nmaprun>"""


@pytest.mark.parametrize("payload", [XXE, LAUGHS], ids=["xxe", "billion-laughs"])
def test_t3_entities_refused(tmp_path: Path, payload: str) -> None:
    p = tmp_path / "evil.xml"
    p.write_text(payload)
    r = NmapXmlParser().parse(p, ParseContext("t"))
    assert r.status is ParseStatus.FAILED
    assert not any("root:" in str(o.attributes) for o in r.observations)


# ---------------------------------------------------------------- T4
@pytest.mark.parametrize("bad", ["../../.ssh", "..", "a/b", "A", ".hidden", "x" * 70, "", "a b"])
def test_t4_workspace_names(bad: str) -> None:
    with pytest.raises(InvalidWorkspaceNameError):
        validate_workspace_name(bad)


def test_t4_safe_join(tmp_path: Path) -> None:
    assert safe_join(tmp_path, "scans", "0001") == (tmp_path / "scans" / "0001").resolve()
    with pytest.raises(PathTraversalError):
        safe_join(tmp_path, "../etc/passwd")
    with pytest.raises(PathTraversalError):
        safe_join(tmp_path, "/etc/passwd")
    (tmp_path / "link").symlink_to("/etc")
    with pytest.raises(PathTraversalError):
        safe_join(tmp_path, "link", "passwd")


def test_t4_scan_dir_ids(tmp_path: Path) -> None:
    layout = WorkspaceLayout(tmp_path)
    with pytest.raises(PathTraversalError):
        layout.scan_dir("../0001")


# ---------------------------------------------------------------- T6
def test_t6_redaction(tmp_path: Path) -> None:
    assert MASK in redact_text("Authorization: Bearer abc.def")
    assert "abc.def" not in redact_text("-H Authorization: Bearer abc.def")
    assert redact_argv(["ffuf", "--token", "s3cr3t", "-u", "http://x/?api_key=K"]) == [
        "ffuf",
        "--token",
        MASK,
        "-u",
        f"http://x/?api_key={MASK}",
    ]
    log = AuditLog(tmp_path / "audit.jsonl")
    log.write("approval", argv=["x", "-H", "Cookie: session=1"])
    assert "session=1" not in (tmp_path / "audit.jsonl").read_text()


def test_audit_is_append_only(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "a.jsonl")
    log.write("one")
    log.write("two")
    assert [r["event"] for r in log.read()] == ["one", "two"]


# ---------------------------------------------------------------- T9
@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("\x1b]0;pwned\x07title", "title"),
        ("\x1b[31mred\x1b[0m", "red"),
        ("\x1b[2J\x1b[Hx", "x"),
        ("a\x00b\x08c\x7f", "abc"),
        ("\x9b31mx", "x"),
        ("safe\u202etxt.exe", "safetxt.exe"),
        ("line1\r\nline2", "line1\nline2"),
        ("\x1bPdcs\x1b\\after", "after"),
    ],
)
def test_t9_sanitize(raw: str, clean: str) -> None:
    assert sanitize_text(raw) == clean


@given(st.text())
def test_t9_no_escape_survives(value: str) -> None:
    out = sanitize_text(value)
    assert "\x1b" not in out and "\x9b" not in out
    assert all(ch in "\n\t" or ord(ch) >= 0x20 for ch in out)
