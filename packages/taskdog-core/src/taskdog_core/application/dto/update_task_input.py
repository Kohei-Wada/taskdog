"""DTO for updating a task."""

from dataclasses import dataclass
from datetime import datetime

from taskdog_core.domain.entities.task import TaskStatus


@dataclass
class UpdateTaskInput:
    """Request data for updating a task.

    Attributes:
        task_id: ID of the task to update
        name: New name (optional)
        priority: New priority (optional)
        status: New status (optional)
        planned_start: New planned start (optional)
        planned_end: New planned end (optional)
        deadline: New deadline (optional)
        estimated_duration: New estimated duration (optional)
        is_fixed: Whether task is fixed (optional)
        tags: New tags list (optional)
        clear_planned_start: Clear planned_start (None above means "unchanged")
        clear_planned_end: Clear planned_end
        clear_deadline: Clear deadline
        clear_estimated_duration: Clear estimated_duration
    """

    task_id: int
    name: str | None = None
    priority: int | None = None
    status: TaskStatus | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    deadline: datetime | None = None
    estimated_duration: float | None = None
    is_fixed: bool | None = None
    tags: list[str] | None = None
    clear_planned_start: bool = False
    clear_planned_end: bool = False
    clear_deadline: bool = False
    clear_estimated_duration: bool = False
