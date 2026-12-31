"""Update command - Update task properties."""

from __future__ import annotations

from typing import TYPE_CHECKING

import click

from taskdog.cli.error_handler import handle_task_errors

if TYPE_CHECKING:
    from datetime import datetime

    from taskdog.cli.context import CliContext
from taskdog.view_models.status import TaskStatus


def _validate_name(
    ctx: click.Context, param: click.Parameter, value: str | None
) -> str | None:
    """Validate that name is not empty or whitespace-only."""
    if value is not None and not value.strip():
        raise click.BadParameter("cannot be empty or whitespace-only")
    return value


@click.command(
    name="update",
    help="Update multiple task properties at once.",
)
@click.argument("task_id", type=int)
@click.option(
    "--name",
    type=str,
    default=None,
    callback=_validate_name,
    help="New task name",
)
@click.option(
    "--priority",
    type=int,
    default=None,
    help="New priority",
)
@click.option(
    "--status",
    type=click.Choice([e.value for e in TaskStatus], case_sensitive=False),
    default=None,
    help="New status",
)
@click.option(
    "--planned-start",
    type=click.DateTime(formats=["%Y-%m-%d %H:%M:%S"]),
    default=None,
    help="Planned start (format: YYYY-MM-DD HH:MM:SS)",
)
@click.option(
    "--planned-end",
    type=click.DateTime(formats=["%Y-%m-%d %H:%M:%S"]),
    default=None,
    help="Planned end (format: YYYY-MM-DD HH:MM:SS)",
)
@click.option(
    "--deadline",
    type=click.DateTime(formats=["%Y-%m-%d %H:%M:%S"]),
    default=None,
    help="Deadline (format: YYYY-MM-DD HH:MM:SS)",
)
@click.option(
    "--estimated-duration",
    type=float,
    default=None,
    help="Estimated duration in hours (e.g., 2.5)",
)
@click.option(
    "--expected-version",
    type=click.IntRange(min=1),
    default=None,
    help="Only update this version from 'taskdog show' (default: fetch before updating).",
)
@click.pass_context
@handle_task_errors("updating task")
def update_command(
    ctx: click.Context,
    task_id: int,
    name: str | None,
    priority: int | None,
    status: str | None,
    planned_start: datetime | None,
    planned_end: datetime | None,
    deadline: datetime | None,
    estimated_duration: float | None,
    expected_version: int | None,
) -> None:
    """Update multiple task properties at once.

    Usage:
        taskdog update <TASK_ID> [OPTIONS]

    Examples:
        # Update multiple fields at once
        taskdog update 5 --priority 3 --deadline "2027-10-15 18:00:00"

        # Rename a task
        taskdog update 10 --name "New task name"

        # Update deadline and estimated duration
        taskdog update 7 --deadline "2027-10-20 18:00:00" --estimated-duration 4.0
    """
    ctx_obj: CliContext = ctx.obj
    console_writer = ctx_obj.console_writer

    if expected_version is None:
        expected_version = ctx_obj.api_client.get_task_by_id(task_id).task.version

    result = ctx_obj.api_client.update_task(
        task_id=task_id,
        name=name,
        priority=priority,
        status=status,
        planned_start=planned_start,
        planned_end=planned_end,
        deadline=deadline,
        estimated_duration=estimated_duration,
        expected_version=expected_version,
    )

    if not result.updated_fields:
        console_writer.warning(
            "No fields to update. Use --name, --priority, --status, --planned-start, --planned-end, --deadline, or --estimated-duration"
        )
        return

    # Print updates
    console_writer.task_fields_updated(result.task, result.updated_fields)
