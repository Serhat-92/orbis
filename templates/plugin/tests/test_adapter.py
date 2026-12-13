"""Adaptöre özgü testler. Sözleşme testleri (SDK001–SDK014) pyproject'teki pytest eklentisiyle
ayrıca çalışır; burada aracınıza özgü davranışı sabitleyin."""

from pathlib import Path

import pytest
from orbis_mytool.adapter import MytoolAdapter

from orbis.sdk import InputError, ScanRequest


def test_argv() -> None:
    spec = MytoolAdapter().build(ScanRequest(("http://192.0.2.10:8080/",)), Path("/ws/s1"))
    assert spec.argv == (
        "mytool",
        "-rate",
        "10",
        "-silent",
        "-json",
        "-o",
        "/ws/s1/raw.jsonl",
        "--",
        "http://192.0.2.10:8080/",
    )


def test_output_flag_cannot_be_overridden() -> None:
    request = ScanRequest(("http://192.0.2.10/",), "custom", raw_args=("-o", "/etc/x"))
    with pytest.raises(InputError):
        MytoolAdapter().build(request, Path("/ws/s1"))
