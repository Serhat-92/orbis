"""T8 (spec 13.2): hedef kaynaklı rastgele metin HTML raporda hiçbir zaman etkin etiket,
öznitelik veya bağlantı oluşturmaz.

Yöntem: aynı rapor, hedef kaynaklı alanlara rastgele metin ve düz bir metinle iki kez
oluşturulur; tarayıcının göreceği etiket/öznitelik yapısı birebir aynı olmalıdır.
"""

from __future__ import annotations

from html.parser import HTMLParser
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from orbis.reporting import html as html_report
from orbis.reporting.model import ReportModel

# HTML açısından anlamlı parçalar + rastgele Unicode (kontrol karakterleri dahil).
FRAGMENTS = [
    "<", ">", "&", '"', "'", "`", "=", "/", "<script>", "</script>", "<img src=x onerror=",
    "javascript:", "<a href=", "<!--", "-->", "<![CDATA[", "</style>", "<svg/onload=", "&#60;",
    "&lt;", "\\", "\x00", "\x1b[31m", "\u202e", "\n", "<meta http-equiv=refresh ", "url(",
]  # fmt: skip
# Boş metin bazı isteğe bağlı satırları (açıklama, yönlendirme) gizler: yapı farkı enjeksiyon
# değil, bu yüzden metin hiçbir zaman boş değildir.
hostile = st.lists(st.one_of(st.sampled_from(FRAGMENTS), st.text(max_size=8)), max_size=12).map(
    lambda parts: "x" + "".join(parts)
)


def structure(text: str) -> list[tuple[str, tuple[tuple[str, str | None], ...]]]:
    out: list[tuple[str, tuple[tuple[str, str | None], ...]]] = []

    class P(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            out.append((tag, tuple(attrs)))

        handle_startendtag = handle_starttag

    p = P(convert_charrefs=True)
    p.feed(text)
    p.close()
    return out


# Kanıt yolu hedeften değil orbis'ten gelir; güvensiz yol testi test_report_formats'ta.
EVIDENCE = "scans/0001/raw.json"


def doc(title: str, banner: str, url: str, tech: str, conflict: str, sev: str) -> dict[str, Any]:
    endpoint = {"url": url, "title": title, "technologies": tech, "status_code": 200}
    return {
        "workspace": "w",
        "generated_at": "2026-12-10T00:00:00Z",
        "platform_version": "0.0.0",
        "scope_includes": [{"id": "r1", "value": "192.0.2.0/24"}],
        "scope_excludes": [],
        "summary": {
            "hosts": 1,
            "services": 1,
            "endpoints": 1,
            "technologies": 1,
            "scans": 0,
            "findings": "1",
            "findings_by_severity": {},
            "changes": None,
        },
        "hosts": [
            {
                "ip": "192.0.2.10",
                "hostnames": [title],
                "scope_status": "in_scope",
                "aliases": [],
                "services": [
                    {
                        "transport": "tcp",
                        "port": 80,
                        "name": "http",
                        "product_version": banner,
                        "sources": "nmap (#0001)",
                        "endpoints": [endpoint],
                        "conflicts": [conflict],
                    }
                ],
            }
        ],
        "orphan_endpoints": [endpoint],
        "findings": [
            {
                "id": "F-0001",
                "severity": sev,
                "title": title,
                "location": url,
                "confidence": "firm",
                "status": "open",
                "description": banner,
                "evidence": [{"tool": "httpx", "scan": "0001", "path": EVIDENCE, "locator": title}],
            }
        ],
        "discoveries": [
            {
                "id": "D-0001",
                "url": url,
                "redirect_to": url,
                "parser": "p",
                "evidence": {"tool": "httpx", "scan": "0001", "path": EVIDENCE, "locator": url},
            }
        ],
        "scans": [],
        "evidence_files": [],
    }


PLAIN = "düz metin"
BASELINE = structure(html_report.render(ReportModel.model_validate(doc(*[PLAIN] * 5, "info"))))


@settings(max_examples=300, deadline=None)
@given(hostile, hostile, hostile, hostile, hostile, hostile)
def test_target_text_never_creates_active_markup(
    title: str, banner: str, url: str, tech: str, conflict: str, sev: str
) -> None:
    text = html_report.render(
        ReportModel.model_validate(doc(title, banner, url, tech, conflict, sev))
    )
    got = structure(text)
    # Bilinen önem derecesi rozet sembolünü değiştirir, yapıyı değil: sınıf adı tek fark.
    assert [t for t, _ in got] == [t for t, _ in BASELINE]
    for (tag, attrs), (_, base_attrs) in zip(got, BASELINE, strict=True):
        names = [n for n, _ in attrs]
        assert names == [n for n, _ in base_attrs], tag
        for name, value in attrs:
            assert not name.startswith("on")
            if name == "class":
                assert value is not None and all(c.isalnum() or c in " -" for c in value)
            if name == "href":  # tek bağlantı kanıt dosyası; hedef metninden bağlantı oluşmaz
                assert value == "../" + EVIDENCE
    assert "<script" not in text.lower()
