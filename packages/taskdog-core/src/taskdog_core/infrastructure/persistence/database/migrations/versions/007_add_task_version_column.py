"""Add version column to tasks table for optimistic locking.

Revision ID: 007_add_task_version_column
Revises: 006_remove_daily_allocations_json
Create Date: 2026-06-04

This migration adds an integer ``version`` column (default 1) to the ``tasks``
table to support optimistic locking on updates and detect concurrent writes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "007_add_task_version_column"
down_revision: str | None = "006_remove_daily_allocations_json"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the version column to tasks table if it does not already exist."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {col["name"] for col in inspector.get_columns("tasks")}

    if "version" not in columns:
        op.add_column(
            "tasks",
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        )


def downgrade() -> None:
    """Remove the version column from tasks table."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    columns = {col["name"] for col in inspector.get_columns("tasks")}

    if "version" not in columns:
        return

    # batch_alter_table recreates the table on SQLite, which triggers
    # ON DELETE CASCADE on task_tags; preserve and restore task_tags rows.
    task_tags_data = conn.execute(
        sa.text("SELECT task_id, tag_id FROM task_tags")
    ).fetchall()

    with op.batch_alter_table("tasks") as batch_op:
        batch_op.drop_column("version")

    for task_id, tag_id in task_tags_data:
        conn.execute(
            sa.text(
                "INSERT OR IGNORE INTO task_tags (task_id, tag_id) "
                "VALUES (:task_id, :tag_id)"
            ),
            {"task_id": task_id, "tag_id": tag_id},
        )
