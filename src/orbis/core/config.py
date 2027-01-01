"""Kullanıcı yapılandırması (spec 12.6).

Öncelik (sağdaki kazanır):
    yerleşik varsayılanlar < ~/.config/orbis/config.toml < ortam değişkenleri (ORBIS_*)
    < CLI bayrakları

Anahtarlar noktalı yazılır: ``wordlists.web.standard``, ``tools.httpx.executable``.
Gizli değerler bu dosyaya yazılmaz (keyring / ortam değişkeni).
"""

from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path
from typing import Any

from orbis.core.exceptions import ConfigError
from orbis.i18n import _
from orbis.workspace.layout import config_root

_KEY_RE = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z0-9][a-z0-9_-]*)+$")
SECRET_HINTS = ("token", "secret", "password", "api_key", "apikey")

# Yaygın SecLists konumları (platform wordlist paketlemez).
SECLISTS_DIRS = (
    Path("/usr/share/seclists"),
    Path("/usr/share/wordlists/seclists"),
    Path("/opt/SecLists"),
    Path("/opt/homebrew/share/seclists"),
)
WORDLIST_CANDIDATES = {
    "fast": "Discovery/Web-Content/common.txt",
    "standard": "Discovery/Web-Content/raft-small-words.txt",
    "deep": "Discovery/Web-Content/raft-medium-directories.txt",
}

ALLOWED_PREFIXES = ("wordlists.", "tools.", "ui.", "dns.", "workflow.", "plugins.")


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (config_root() / "config.toml")

    # ------------------------------------------------------------- okuma
    def _load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {}
        try:
            return tomllib.loads(self.path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(
                _("config.toml okunamadı: {exc}").format(exc=exc), fix=str(self.path)
            ) from exc

    def get(self, key: str, default: str | None = None) -> str | None:
        env = os.environ.get("ORBIS_" + key.upper().replace(".", "_").replace("-", "_"))
        if env:
            return env
        node: Any = self._load()
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return str(node) if not isinstance(node, dict) else default

    def items(self) -> dict[str, str]:
        out: dict[str, str] = {}

        def walk(prefix: str, node: dict[str, Any]) -> None:
            for k, v in node.items():
                key = f"{prefix}.{k}" if prefix else k
                if isinstance(v, dict):
                    walk(key, v)
                else:
                    out[key] = str(v)

        walk("", self._load())
        return out

    # ------------------------------------------------------------- yazma
    def set(self, key: str, value: str) -> None:
        if not _KEY_RE.match(key) or not key.startswith(ALLOWED_PREFIXES):
            raise ConfigError(
                _("Geçersiz yapılandırma anahtarı: {key!r}").format(key=key),
                fix=_("Örnek: wordlists.web.standard, tools.httpx.executable"),
            )
        if any(h in key.lower() for h in SECRET_HINTS):
            raise ConfigError(
                _("Gizli değerler config.toml'a yazılmaz."),
                fix=_("Ortam değişkeni (ORBIS_...) veya işletim sistemi anahtar zinciri kullanın."),
            )
        if "\n" in value or "\x00" in value:
            raise ConfigError(_("Değer satır sonu veya NUL içeremez."))
        if key == "ui.language":
            from orbis.i18n import SUPPORTED, normalize  # noqa: PLC0415

            if normalize(value) != value:
                raise ConfigError(
                    _("Desteklenmeyen dil: {value!r}").format(value=value),
                    fix="Desteklenenler: " + ", ".join(SUPPORTED),
                )
        data = self.items()
        # Bir ad hem değer hem tablo olamaz: yazılsaydı config.toml bir daha okunamazdı.
        clash = next((k for k in data if k.startswith(key + ".") or key.startswith(k + ".")), None)
        if clash is not None:
            raise ConfigError(
                _("{key} ayarı var olan {clash} ile çakışıyor; yazılmadı.").format(
                    key=key, clash=clash
                ),
                fix=_("Örnek: wordlists.web.standard, tools.httpx.executable"),
            )
        data[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".toml.tmp")
        tmp.write_text(_dump(data), encoding="utf-8")
        tmp.replace(self.path)

    def unset(self, key: str) -> bool:
        """Anahtarı siler; vardıysa True."""
        data = self.items()
        if key not in data:
            return False
        del data[key]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".toml.tmp")
        tmp.write_text(_dump(data), encoding="utf-8")
        tmp.replace(self.path)
        return True

    # ------------------------------------------------------------- yardımcılar
    def wordlist(self, profile: str) -> Path | None:
        """Profil için wordlist: yapılandırma > SecLists tespiti."""
        configured = self.get(f"wordlists.web.{profile}")
        if configured:
            return Path(configured).expanduser()
        return detect_seclists_wordlist(profile)

    def executable(self, tool_id: str, default: str) -> str:
        return self.get(f"tools.{tool_id}.executable") or default


def detect_seclists_wordlist(profile: str) -> Path | None:
    rel = WORDLIST_CANDIDATES.get(profile, WORDLIST_CANDIDATES["standard"])
    for base in SECLISTS_DIRS:
        cand = base / rel
        if cand.is_file():
            return cand
    return None


def _dump(flat: dict[str, str]) -> str:
    """Düz anahtarları basit bir TOML belgesine yazar (yalnızca string değerler)."""
    tables: dict[str, dict[str, str]] = {}
    for key, value in sorted(flat.items()):
        table, _sep, leaf = key.rpartition(".")
        tables.setdefault(table, {})[leaf] = value
    lines: list[str] = ["# orbis kullanıcı yapılandırması — `orbis config set` ile yönetilir", ""]
    for table, values in tables.items():
        lines.append(f"[{table}]")
        for leaf, value in values.items():
            escaped = value.replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'{leaf} = "{escaped}"')
        lines.append("")
    return "\n".join(lines)
