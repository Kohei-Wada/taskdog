"""Round-trip tests for the Alembic migration scripts.

Every revision is exercised in both directions on a seeded database. Engines
come from create_sqlite_engine, so foreign key enforcement is on exactly as in
production. That is what makes batch-mode table rebuilds risky: dropping the
old ``tasks`` table cascades into every table that references it.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import QueuePool

from taskdog_core.infrastructure.persistence.database.engine_factory import (
    create_sqlite_engine,
)
from taskdog_core.infrastructure.persistence.database.migration_runner import (
    create_alembic_config,
    get_current_revision,
    get_migrations_dir,
    run_migrations,
)

# Revision ids ordered from the initial schema to head.
REVISIONS = [
    script.revision
    for script in reversed(
        list(ScriptDirectory(str(get_migrations_dir())).walk_revisions())
    )
]
HEAD = REVISIONS[-1]

NOTES_REVISION = "004_add_notes_table"
NULLABLE_PRIORITY_REVISION = "003_make_priority_nullable"
# Priority the 003 downgrade assigns to tasks that have none.
LEGACY_DEFAULT_PRIORITY = 5

ALLOCATIONS = {"2026-01-05": 2.0, "2026-01-06": 1.5}
# Raw SQL inserts bypass SQLAlchemy types, so store the DateTime text form.
SEEDED_AT = "2026-01-01 09:00:00.000000"


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    """File-backed engine with production pragmas; tests drive the migrations."""
    engine = create_sqlite_engine(
        f"sqlite:///{tmp_path / 'tasks.db'}", run_migration=False
    )
    yield engine
    engine.dispose()


def _upgrade(engine: Engine, revision: str = "head") -> None:
    command.upgrade(create_alembic_config(engine), revision)


def _downgrade(engine: Engine, revision: str) -> None:
    command.downgrade(create_alembic_config(engine), revision)


def _seed(engine: Engine) -> None:
    """Insert a tagged task with notes and allocations plus an unprioritized task.

    Needs the notes and daily_allocations tables, so revision 005 or later.
    """
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tasks (id, name, priority, status, created_at, "
                "updated_at) VALUES (:id, :name, :priority, 'PENDING', :at, :at)"
            ),
            [
                {"id": 1, "name": "tagged", "priority": 3, "at": SEEDED_AT},
                {"id": 2, "name": "unprioritized", "priority": None, "at": SEEDED_AT},
            ],
        )
        conn.execute(
            text("INSERT INTO tags (id, name, created_at) VALUES (1, 'work', :at)"),
            {"at": SEEDED_AT},
        )
        conn.execute(text("INSERT INTO task_tags (task_id, tag_id) VALUES (1, 1)"))
        conn.execute(
            text(
                "INSERT INTO notes (task_id, content, created_at, updated_at) "
                "VALUES (1, 'note body', :at, :at)"
            ),
            {"at": SEEDED_AT},
        )
        conn.execute(
            text(
                "INSERT INTO daily_allocations (task_id, date, hours, created_at) "
                "VALUES (1, :date, :hours, :at)"
            ),
            [
                {"date": day, "hours": hours, "at": SEEDED_AT}
                for day, hours in ALLOCATIONS.items()
            ],
        )


def _rows(engine: Engine, sql: str) -> list[tuple[Any, ...]]:
    with engine.connect() as conn:
        return [tuple(row) for row in conn.execute(text(sql))]


def _allocations(engine: Engine) -> dict[int, dict[str, float]]:
    allocations: dict[int, dict[str, float]] = {}
    for task_id, day, hours in _rows(
        engine, "SELECT task_id, date, hours FROM daily_allocations"
    ):
        allocations.setdefault(task_id, {})[day] = hours
    return allocations


def _schema(engine: Engine) -> dict[str, dict[str, Any]]:
    """Snapshot of every table's columns, indexes and foreign keys."""
    inspector = inspect(engine)
    return {
        table: {
            "columns": [
                (col["name"], str(col["type"]), col["nullable"], col["default"])
                for col in inspector.get_columns(table)
            ],
            "indexes": sorted(
                (idx["name"], tuple(idx["column_names"]), bool(idx["unique"]))
                for idx in inspector.get_indexes(table)
            ),
            "foreign_keys": sorted(
                (
                    tuple(fk["constrained_columns"]),
                    fk["referred_table"],
                    fk["options"].get("ondelete"),
                )
                for fk in inspector.get_foreign_keys(table)
            ),
        }
        for table in sorted(inspector.get_table_names())
    }


class TestMigrationRoundTrip:
    """Downgrading and upgrading again must neither fail nor lose data."""

    def test_downgrade_to_base_then_upgrade_restores_head_schema(
        self, engine: Engine, tmp_path: Path
    ) -> None:
        _upgrade(engine)
        _seed(engine)

        _downgrade(engine, "base")
        assert get_current_revision(engine) is None
        assert inspect(engine).get_table_names() == ["alembic_version"]

        _upgrade(engine)
        fresh = create_sqlite_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
        try:
            assert get_current_revision(engine) == HEAD
            assert _schema(engine) == _schema(fresh)
        finally:
            fresh.dispose()

    @pytest.mark.parametrize("target", REVISIONS[:-1])
    def test_downgrade_then_upgrade_keeps_task_data(
        self, engine: Engine, target: str
    ) -> None:
        _upgrade(engine)
        _seed(engine)

        _downgrade(engine, target)
        assert get_current_revision(engine) == target
        _upgrade(engine)

        position = REVISIONS.index(target)
        notes_kept = position >= REVISIONS.index(NOTES_REVISION)
        priority_kept = position >= REVISIONS.index(NULLABLE_PRIORITY_REVISION)
        assert _rows(engine, "SELECT id, name, priority FROM tasks ORDER BY id") == [
            (1, "tagged", 3),
            (2, "unprioritized", None if priority_kept else LEGACY_DEFAULT_PRIORITY),
        ]
        assert _rows(engine, "SELECT task_id, tag_id FROM task_tags") == [(1, 1)]
        assert _allocations(engine) == {1: ALLOCATIONS}
        assert _rows(engine, "SELECT task_id, content FROM notes") == (
            [(1, "note body")] if notes_kept else []
        )

    def test_downgrade_restores_daily_allocations_json(self, engine: Engine) -> None:
        _upgrade(engine)
        _seed(engine)

        _downgrade(engine, "005_add_daily_allocations_table")

        stored = dict(_rows(engine, "SELECT id, daily_allocations FROM tasks"))
        assert json.loads(stored[1]) == ALLOCATIONS
        assert json.loads(stored[2]) == {}

    def test_downgrade_fills_missing_priority_before_restoring_not_null(
        self, engine: Engine
    ) -> None:
        _upgrade(engine)
        _seed(engine)

        _downgrade(engine, "002_remove_actual_daily_hours")

        assert _rows(engine, "SELECT id, priority FROM tasks ORDER BY id") == [
            (1, 3),
            (2, LEGACY_DEFAULT_PRIORITY),
        ]
        columns = {col["name"]: col for col in inspect(engine).get_columns("tasks")}
        assert columns["priority"]["nullable"] is False

    def test_upgrade_keeps_rows_that_reference_rebuilt_tasks_table(
        self, engine: Engine
    ) -> None:
        """006 rebuilds tasks; its children must survive, JSON data included."""
        _upgrade(engine, "005_add_daily_allocations_table")
        _seed(engine)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE tasks SET daily_allocations = '{\"2026-01-07\": 1.0}' "
                    "WHERE id = 2"
                )
            )

        _upgrade(engine)

        assert _rows(engine, "SELECT task_id, tag_id FROM task_tags") == [(1, 1)]
        assert _rows(engine, "SELECT task_id, content FROM notes") == [(1, "note body")]
        assert _allocations(engine) == {1: ALLOCATIONS, 2: {"2026-01-07": 1.0}}


class TestForeignKeyEnforcement:
    """Migrations suspend foreign keys but hand pooled connections back intact."""

    def test_enforcement_restored_on_migrated_connection(self, tmp_path: Path) -> None:
        engine = create_sqlite_engine(f"sqlite:///{tmp_path / 'tasks.db'}")
        try:
            # Migrations ran on the only pooled connection; reuse it.
            assert isinstance(engine.pool, QueuePool)
            assert engine.pool.checkedin() == 1
            with engine.connect() as conn:
                assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        finally:
            engine.dispose()

    def test_enforcement_left_off_when_it_was_off(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        try:
            run_migrations(engine)

            with engine.connect() as conn:
                assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 0
        finally:
            engine.dispose()
