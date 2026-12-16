"""DateTime field validator."""

from datetime import datetime
from typing import Any

from taskdog_core.application.validators.field_validator import FieldValidator
from taskdog_core.domain.entities.task import Task
from taskdog_core.domain.exceptions.task_exceptions import TaskValidationError
from taskdog_core.domain.repositories.task_repository import TaskRepository
from taskdog_core.domain.services.time_provider import ITimeProvider


class DateTimeValidator(FieldValidator):
    """Validator for datetime fields (deadline, planned_start, planned_end).

    Business Rules:
        - Values must be naive local datetimes, like every datetime in core
        - Future dates are always allowed
        - Past dates are allowed only if task has already started (has actual_start)
        - This allows fixing/updating already-started tasks while preventing
          nonsensical schedules for new tasks
    """

    def __init__(self, field_name: str, time_provider: ITimeProvider):
        """Initialize validator.

        Args:
            field_name: Name of the datetime field being validated
            time_provider: Provider for the current time
        """
        self.field_name = field_name
        self._time_provider = time_provider

    def validate(self, value: Any, task: Task, repository: TaskRepository) -> None:
        """Validate datetime field value.

        Args:
            value: The datetime object to validate
            task: The task being updated
            repository: Repository for data access (unused)

        Raises:
            TaskValidationError: If the datetime carries a timezone offset, or is
                in the past and the task hasn't started
        """
        # Skip validation if value is None (clearing the field)
        if value is None:
            return

        # Validate that value is a datetime object
        if not isinstance(value, datetime):
            raise TaskValidationError(
                f"Invalid datetime type for {self.field_name}: {type(value).__name__}. "
                f"Expected datetime object"
            )

        if value.utcoffset() is not None:
            raise TaskValidationError(
                f"Invalid datetime for {self.field_name}: {value.isoformat()}. "
                f"Expected a local datetime without a timezone offset"
            )

        now = self._time_provider.now()

        # Allow past dates if task has already started
        if task.actual_start is not None:
            return

        # Reject past dates for tasks that haven't started
        if value < now:
            raise TaskValidationError(
                f"Cannot set {self.field_name} to past date: {value.isoformat()}. "
                f"Tasks that haven't started must have future dates."
            )


def validate_planned_period(
    planned_start: datetime | None, planned_end: datetime | None
) -> None:
    """Reject a planned period whose end comes before its start.

    Raises:
        TaskValidationError: If both are set and planned_end < planned_start
    """
    if (
        planned_start is not None
        and planned_end is not None
        and planned_end < planned_start
    ):
        raise TaskValidationError(
            f"planned_end ({planned_end.isoformat()}) cannot be before "
            f"planned_start ({planned_start.isoformat()})"
        )
