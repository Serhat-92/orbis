"""``httpx_jsonl@2``: ``httpx_jsonl@1`` + korelasyon Seviye 3 sinyalleri (Faz 7 dal 5).

``@1`` değişmeden kayıtlı kalır (eski taramaların replay'i aynı sonucu verir). ``@2`` aynı
gözlemleri üretir; uç nokta gözlemlerine YALNIZCA şu öznitelikleri EKLER (alan adları httpx
v1.13.0'ın lab'a karşı yakalanmış gerçek çıktısından: ``tests/fixtures/httpx/1.13/l3.jsonl``):

- ``body_sha256``: ``hash.body_sha256`` (``-hash sha256``; aynı yanıtın gövdesi, ek istek yok)
- ``tls_fingerprint_sha256``, ``tls_subject_cn``, ``tls_subject_an``, ``tls_issuer_cn``,
  ``tls_self_signed``: ``tls.*`` (``-tls-grab``; yalnızca hedefle el sıkışma)
- ``favicon_sha256``: yalnızca yol ``/favicon.ico`` ise VE durum 200, içerik türü ``image/*``,
  0 < boyut <= ``FAVICON_MAX_BYTES``. 404, yönlendirme ya da HTML gövdesi favicon sinyali DEĞİLDİR
  (farklı uygulamaların aynı 404 sayfası aynı özete düşer). httpx yanıt gövdesini vermediği için
  ``.ico`` imzası denetlenemez; içerik türü şarttır.

``hash.header_sha256`` alınmaz: başlıklar (ör. ``Date``) her yanıtta değişir.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from orbis.core.models.observation import Observation
from orbis.parsers._web import as_int, iter_jsonl
from orbis.parsers.base import ParseContext, ParseResult, register
from orbis.parsers.httpx_jsonl import HttpxJsonlParser

FAVICON_PATH = "/favicon.ico"
FAVICON_MAX_BYTES = 100 * 1024
_SHA256 = re.compile(r"[0-9a-f]{64}")
_MAX_NAMES = 50  # tls_subject_an üst sınırı (bozuk/kötü niyetli sertifika)
_MAX_TEXT = 255


def _sha256(value: Any) -> str | None:
    if isinstance(value, str):
        v = value.strip().lower().replace(":", "")
        if _SHA256.fullmatch(v):
            return v
    return None


def _text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()[:_MAX_TEXT]
    return None


def favicon_ok(path: str, status: int | None, content_type: Any, length: int | None) -> bool:
    """Bir yanıt favicon sinyali sayılır mı? (yalnızca 200 + image/* + boyut sınırı)"""
    if path != FAVICON_PATH or status != 200:
        return False
    if not isinstance(content_type, str):
        return False
    if not content_type.split(";")[0].strip().lower().startswith("image/"):
        return False
    return length is not None and 0 < length <= FAVICON_MAX_BYTES


def l3_attributes(rec: dict[str, Any]) -> dict[str, Any]:
    """Bir httpx kaydının Seviye 3 öznitelikleri (yalnızca geçerli değerler)."""
    out: dict[str, Any] = {}
    digest = rec.get("hash")
    body = _sha256(digest.get("body_sha256")) if isinstance(digest, dict) else None
    if body:
        out["body_sha256"] = body
    tls = rec.get("tls")
    if isinstance(tls, dict):
        fp = tls.get("fingerprint_hash")
        sha = _sha256(fp.get("sha256")) if isinstance(fp, dict) else None
        if sha:
            out["tls_fingerprint_sha256"] = sha
            if cn := _text(tls.get("subject_cn")):
                out["tls_subject_cn"] = cn
            names = tls.get("subject_an")
            if isinstance(names, list):
                an = sorted({n for x in names[:_MAX_NAMES] if (n := _text(x))})
                if an:
                    out["tls_subject_an"] = an
            if issuer := _text(tls.get("issuer_cn")):
                out["tls_issuer_cn"] = issuer
            if isinstance(tls.get("self_signed"), bool):
                out["tls_self_signed"] = tls["self_signed"]
    url = rec.get("url")
    if body and isinstance(url, str):
        status = as_int(rec.get("status_code", rec.get("status-code")))
        length = as_int(rec.get("content_length", rec.get("content-length")))
        ctype = rec.get("content_type", rec.get("content-type"))
        if favicon_ok(urlsplit(url).path, status, ctype, length):
            out["favicon_sha256"] = body
    return out


class HttpxJsonlV2Parser(HttpxJsonlParser):
    version = 2
    ref = "httpx_jsonl@2"

    def parse(self, raw: Path, ctx: ParseContext) -> ParseResult:
        result = super().parse(raw, ctx)  # @1 ile aynı gözlemler, ref @2
        if not result.observations:
            return result
        extra: dict[str, dict[str, Any]] = {}
        for lineno, rec, err in iter_jsonl(raw):
            if err is None and isinstance(rec, dict) and rec.get("failed") is not True:
                attrs = l3_attributes(rec)
                if attrs:
                    extra[f"line:{lineno}"] = attrs
        if extra:
            result.observations = [_with(o, extra.get(o.locator)) for o in result.observations]
        return result


def _with(obs: Observation, attrs: dict[str, Any] | None) -> Observation:
    if obs.type != "endpoint" or not attrs:
        return obs
    return replace(obs, attributes={**obs.attributes, **attrs})


PARSER = register(HttpxJsonlV2Parser())
