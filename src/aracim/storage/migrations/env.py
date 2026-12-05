"""Alembic ortamı. Bağlantı ``aracim.storage.database.Database`` tarafından verilir."""

from __future__ import annotations

from alembic import context

from aracim.storage.tables import Base

config = context.config
connection = config.attributes.get("connection")
if connection is None:  # pragma: no cover - yalnızca alembic CLI ile
    raise RuntimeError("aracim göçleri Database.initialize() üzerinden çalıştırılır.")

context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    render_as_batch=True,  # SQLite ALTER TABLE kısıtları için
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
