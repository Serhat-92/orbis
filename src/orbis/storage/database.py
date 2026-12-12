"""SQLite bağlantısı, PRAGMA'lar ve tek yazıcı ilkesi (spec 6.9, ADR-001).

Şema Alembic göçleriyle yönetilir. Var olan bir workspace veritabanı daha eski
bir revizyondaysa göçten önce SQLite yedekleme API'siyle otomatik yedek alınır
(``project.db.bak-<revizyon>-<zaman>``).
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from orbis.core.exceptions import SchemaVersionError
from orbis.core.models.ids import utcnow
from orbis.i18n import _
from orbis.storage.tables import SCHEMA_VERSION, Meta

MIGRATIONS_DIR = Path(__file__).with_name("migrations")
# create_all ile oluşturulmuş (Alembic öncesi) workspace'lerin şeması bu revizyona eşittir.
LEGACY_REVISION = "0001"

T = TypeVar("T")


def _on_connect(dbapi_conn: sqlite3.Connection, _record: Any) -> None:
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine: Engine = create_engine(f"sqlite:///{path}", future=True)
        event.listen(self.engine, "connect", _on_connect)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        # Tek yazıcı: tüm yazma işlemleri bu kilit altında sıralanır.
        self._write_lock = threading.Lock()

    # ------------------------------------------------------------- göçler
    def _alembic_config(self) -> Config:
        cfg = Config()
        cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
        return cfg

    def head_revision(self) -> str:
        head = ScriptDirectory.from_config(self._alembic_config()).get_current_head()
        assert head is not None  # noqa: S101
        return head

    def current_revision(self) -> str | None:
        with self.engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()

    def initialize(self) -> Path | None:
        """Veritabanını en güncel şemaya getirir. Alınan yedeğin yolunu döndürür."""
        cfg = self._alembic_config()
        script = ScriptDirectory.from_config(cfg)
        head = self.head_revision()
        current = self.current_revision()

        if current is None:
            with self.engine.connect() as conn:
                legacy = "scans" in inspect(conn).get_table_names()
            if legacy:
                self._run(cfg, lambda c: command.stamp(c, LEGACY_REVISION))
                current = LEGACY_REVISION

        known = {rev.revision for rev in script.walk_revisions()}
        if current is not None and current not in known:
            raise SchemaVersionError(
                _("Workspace şema revizyonu ({current}) bu orbis sürümünde bilinmiyor.").format(
                    current=current
                ),
                why=_("Workspace daha yeni bir orbis sürümüyle oluşturulmuş olabilir."),
                fix=_("orbis'i güncelleyin."),
            )

        backup: Path | None = None
        if current != head:
            if current is not None:
                backup = self.backup(f"bak-{current}")
            self._run(cfg, lambda c: command.upgrade(c, "head"))

        with self.session() as s:
            row = s.get(Meta, "schema_version")
            if row is None:
                s.add(Meta(key="schema_version", value=str(SCHEMA_VERSION)))
            else:
                row.value = str(SCHEMA_VERSION)
            s.commit()
        return backup

    def _run(self, cfg: Config, fn: Callable[[Config], None]) -> None:
        with self._write_lock, self.engine.begin() as conn:
            cfg.attributes["connection"] = conn
            fn(cfg)

    def backup(self, label: str) -> Path:
        """SQLite çevrimiçi yedekleme API'siyle tutarlı bir kopya alır."""
        stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
        dest = self.path.with_name(f"{self.path.name}.{label}-{stamp}")
        src = sqlite3.connect(self.path)
        try:
            dst = sqlite3.connect(dest)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()
        dest.chmod(0o600)
        return dest

    def schema_version(self) -> int:
        with self.session() as s:
            v = s.scalar(select(Meta.value).where(Meta.key == "schema_version"))
            return int(v) if v else 0

    @contextmanager
    def session(self) -> Iterator[Session]:
        with self._sessions() as s:
            yield s

    def write(self, fn: Callable[[Session], T]) -> T:
        """Yazma işlemlerini tek bir işlem (transaction) içinde ve sıralı çalıştırır."""
        with self._write_lock, self._sessions() as s, s.begin():
            return fn(s)

    def dispose(self) -> None:
        self.engine.dispose()
