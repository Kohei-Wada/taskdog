"""Remove daily_allocations JSON column from tasks table.

Revision ID: 006_remove_daily_allocations_json
Revises: 005_add_daily_allocations_table
Create Date: 2026-02-01

This migration removes the daily_allocations JSON column from the tasks table.
Daily allocations are now stored exclusively in the normalized daily_allocations
table, which provides:
- SQL-native aggregation (SUM, GROUP BY for workload calculations)
- Efficient date range queries
- Atomic updates per date
- Database-level constraints

Prerequisites:
- Migration 005 must have been run (creates the daily_allocations table)
- Dual-write should have been active, ensuring all data is in the normalized table
"""

import json
from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "006_remove_daily_allocations_json"
down_revision: str | None = "005_add_daily_allocations_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Remove the daily_allocations JSON column from tasks table.

    SQLite requires batch mode for ALTER TABLE DROP COLUMN operations.
    """
    # Check if column exists before trying to drop it
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {col["name"] for col in inspector.get_columns("tasks")}

    if "daily_allocations" not in columns:
        # Column already removed (e.g., fresh database created with new schema)
        return

    # Migrate any remaining JSON data to the normalized table
    # This handles databases that were upgraded with an older version of migration 005
    # that didn't include the data migration logic
    result = conn.execute(
        sa.text(
            "SELECT id, daily_allocations FROM tasks "
            "WHERE daily_allocations IS NOT NULL AND daily_allocations != '{}'"
        )
    )
    for row in result:
        task_id = row[0]
        try:
            json_data = json.loads(row[1])
        except (json.JSONDecodeError, TypeError):
            # Skip malformed JSON data
            continue
        for date_str, hours in json_data.items():
            # Validate date format (YYYY-MM-DD)
            if not (
                isinstance(date_str, str)
                and len(date_str) == 10
                and date_str[4] == "-"
                and date_str[7] == "-"
            ):
                continue
            if not isinstance(hours, (int, float)) or hours <= 0:
                continue
            conn.execute(
                sa.text(
                    "INSERT OR IGNORE INTO daily_allocations "
                    "(task_id, date, hours, created_at) "
                    "VALUES (:task_id, :date, :hours, :created_at)"
                ),
                {
                    "task_id": task_id,
                    "date": date_str,
                    "hours": hours,
                    "created_at": datetime.now(),
                },
            )

    # SQLite requires batch mode for column removal. The table rebuild does not
    # cascade into task_tags, notes or daily_allocations because env.py turns
    # foreign key enforcement off while migrations run.
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_column("daily_allocations")


def downgrade() -> None:
    """Re-add the daily_allocations JSON column and backfill it.

    Each task's JSON mapping ({"YYYY-MM-DD": hours}) is rebuilt from the
    normalized table, so the allocations survive the next downgrade step,
    which drops that table.
    """
    # SQLite requires batch mode for column addition
    with op.batch_alter_table("tasks") as batch_op:
        batch_op.add_column(
            sa.Column(
                "daily_allocations", sa.Text(), nullable=False, server_default="{}"
            )
        )

    conn = op.get_bind()
    allocations: dict[int, dict[str, float]] = {}
    for task_id, date_value, hours in conn.execute(
        sa.text(
            "SELECT task_id, date, hours FROM daily_allocations ORDER BY task_id, date"
        )
    ):
        allocations.setdefault(task_id, {})[str(date_value)] = hours

    for task_id, task_allocations in allocations.items():
        conn.execute(
            sa.text("UPDATE tasks SET daily_allocations = :allocations WHERE id = :id"),
            {"allocations": json.dumps(task_allocations), "id": task_id},
        )
