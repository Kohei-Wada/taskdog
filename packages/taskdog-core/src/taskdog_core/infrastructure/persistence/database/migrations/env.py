"""Alembic environment configuration for taskdog-core.

This file configures how Alembic runs migrations. It supports both
offline (SQL script generation) and online (direct database connection) modes.

The online mode is optimized for programmatic use via migration_runner.py,
which passes an existing engine through config.attributes["connection"].
This is necessary for in-memory SQLite databases where new connections
create separate databases.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from alembic import context
from sqlalchemy import engine_from_config, pool

from taskdog_core.infrastructure.persistence.database.models.task_model import Base

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.engine import Connection, Engine

# This is the Alembic Config object, which provides access to values
# within the .ini file (or programmatic config) in use.
config = context.config

# Set target metadata from existing SQLAlchemy Base
# This includes all models: TaskModel, TagModel, TaskTagModel, AuditLogModel
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL and not an Engine,
    though an Engine is acceptable here as well. By skipping the Engine
    creation we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.
    """
    url = config.get_main_option("sqlalchemy.url")
    if url is None:
        raise ValueError("sqlalchemy.url must be configured for offline migrations")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


@contextmanager
def sqlite_foreign_keys_disabled(connection: Connection) -> Iterator[None]:
    """Suspend SQLite foreign key enforcement while migrations run.

    Batch-mode migrations rebuild a table by copying it, dropping the original
    and renaming the copy. With enforcement on, dropping ``tasks`` fires
    ON DELETE CASCADE and wipes every row that references it (task_tags,
    notes, daily_allocations). SQLite ignores this pragma inside a
    transaction, so it is toggled before the migration transactions begin and
    restored afterwards, since the connection goes back to the pool.

    Args:
        connection: Connection the migrations will run on
    """
    if connection.dialect.name != "sqlite":
        yield
        return

    was_enabled = bool(connection.exec_driver_sql("PRAGMA foreign_keys").scalar())
    connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    # End the transaction SQLAlchemy auto-began for the pragmas; otherwise
    # Alembic treats it as an external transaction and never commits.
    connection.commit()
    try:
        yield
    finally:
        if was_enabled:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    This mode supports two scenarios:
    1. Programmatic use via migration_runner.py - uses existing engine from
       config.attributes["connection"] (required for in-memory SQLite)
    2. CLI use - creates a new engine from config URL
    """
    # Check if an engine was passed through config attributes
    # This is set by migration_runner.py for programmatic use
    connectable: Engine | Any = config.attributes.get("connection", None)

    if connectable is None:
        # CLI mode: create a new engine from config
        connectable = engine_from_config(
            config.get_section(config.config_ini_section, {}),
            prefix="sqlalchemy.",
            poolclass=pool.NullPool,
        )

    # Use the engine to run migrations
    with (
        connectable.connect() as connection,
        sqlite_foreign_keys_disabled(connection),
    ):
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
