"""Workspace dizin yapısı ve yol güvenliği (spec 6.9, T4)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_config_path, user_data_path

from orbis.core.exceptions import InvalidWorkspaceNameError, PathTraversalError
from orbis.i18n import _

APP_NAME = "orbis"
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def validate_workspace_name(name: str) -> str:
    if not _NAME_RE.match(name) or ".." in name:
        raise InvalidWorkspaceNameError(
            _("Geçersiz workspace adı: {name!r}").format(name=name),
            why=_("Workspace adları yalnızca küçük harf, rakam, '.', '_' ve '-' içerebilir."),
            fix=_("Örnek: htb-lab-01"),
        )
    return name


def safe_join(base: Path, *parts: str | os.PathLike[str]) -> Path:
    """``base`` dışına çıkan her yolu reddeder (sembolik bağlar çözülerek)."""
    base_r = base.resolve()
    candidate = base_r.joinpath(*parts).resolve()
    if not candidate.is_relative_to(base_r):
        raise PathTraversalError(
            _("Yol workspace dışına işaret ediyor: {candidate}").format(candidate=candidate),
            why=_("Dosya yolu geçişi (path traversal) girişimi olabilir (T4)."),
        )
    return candidate


def data_root() -> Path:
    env = os.environ.get("ORBIS_HOME")
    return Path(env) if env else user_data_path(APP_NAME)


def config_root() -> Path:
    env = os.environ.get("ORBIS_CONFIG_HOME")
    return Path(env) if env else user_config_path(APP_NAME)


@dataclass(frozen=True)
class WorkspaceLayout:
    root: Path

    @classmethod
    def for_name(cls, name: str, base: Path | None = None) -> WorkspaceLayout:
        validate_workspace_name(name)
        workspaces = (base or data_root()) / "workspaces"
        return cls(safe_join(workspaces, name))

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def workspace_file(self) -> Path:
        return self.root / "workspace.yaml"

    @property
    def scope_file(self) -> Path:
        return self.root / "scope.yaml"

    @property
    def database(self) -> Path:
        return self.root / "project.db"

    @property
    def scans_dir(self) -> Path:
        return self.root / "scans"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def audit_log(self) -> Path:
        return self.logs_dir / "audit.jsonl"

    @property
    def reports_dir(self) -> Path:
        return self.root / "reports"

    @property
    def imports_dir(self) -> Path:
        return self.root / "imports"

    @property
    def workflow_runs_dir(self) -> Path:
        return self.root / "workflows" / "runs"

    def run_dir(self, short_id: str) -> Path:
        if not re.fullmatch(r"R-[0-9]{4,}", short_id):
            raise PathTraversalError(
                _("Geçersiz çalışma kimliği: {short_id!r}").format(short_id=short_id)
            )
        return safe_join(self.workflow_runs_dir, short_id)

    def scan_dir(self, short_id: str) -> Path:
        if not re.fullmatch(r"[0-9]{4,}", short_id):
            raise PathTraversalError(
                _("Geçersiz tarama kimliği: {short_id!r}").format(short_id=short_id)
            )
        return safe_join(self.scans_dir, short_id)

    def create(self) -> None:
        for d in (self.root, self.scans_dir, self.logs_dir, self.reports_dir, self.imports_dir):
            d.mkdir(parents=True, exist_ok=True, mode=0o700)
