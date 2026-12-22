"""DTO for updating a task."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final, Literal

from taskdog_core.domain.entities.task import TaskStatus


class Clear(Enum):
    """Marker type for clearing an optional field (None means "unchanged")."""

    CLEAR = "CLEAR"


CLEAR: Final = Clear.CLEAR

ClearableField = Literal[
    "planned_start", "planned_end", "deadline", "estimated_duration"
]


@dataclass
class UpdateTaskInput:
    """Request data for updating a task.

    For every field, None means "leave unchanged". planned_start, planned_end,
    deadline and estimated_duration also accept CLEAR, which sets them to None.

    Attributes:
        task_id: ID of the task to update
        name: New name (optional)
        priority: New priority (optional)
        status: New status (optional)
        planned_start: New planned start, or CLEAR (optional)
        planned_end: New planned end, or CLEAR (optional)
        deadline: New deadline, or CLEAR (optional)
        estimated_duration: New estimated duration, or CLEAR (optional)
        is_fixed: Whether task is fixed (optional)
        tags: New tags list (optional)
        expected_version: Expected task version for optimistic locking (optional)
    """

    task_id: int
    name: str | None = None
    priority: int | None = None
    status: TaskStatus | None = None
    planned_start: datetime | Clear | None = None
    planned_end: datetime | Clear | None = None
    deadline: datetime | Clear | None = None
    estimated_duration: float | Clear | None = None
    is_fixed: bool | None = None
    tags: list[str] | None = None
    expected_version: int | None = None
