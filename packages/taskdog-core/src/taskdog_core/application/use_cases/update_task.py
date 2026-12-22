"""Use case for updating a task."""

from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING

from taskdog_core.application.dto.update_task_input import Clear, UpdateTaskInput
from taskdog_core.application.dto.update_task_output import TaskUpdateOutput
from taskdog_core.application.queries.workload._strategies import ActualScheduleStrategy
from taskdog_core.application.services.task_status_service import TaskStatusService
from taskdog_core.application.use_cases.base import UseCase
from taskdog_core.application.validators.datetime_validator import (
    validate_planned_period,
)
from taskdog_core.application.validators.validator_registry import (
    TaskFieldValidatorRegistry,
)
from taskdog_core.domain.entities.task import Task
from taskdog_core.domain.exceptions.task_exceptions import ConflictError
from taskdog_core.domain.repositories.task_repository import TaskRepository

if TYPE_CHECKING:
    from taskdog_core.domain.services.holiday_checker import IHolidayChecker
    from taskdog_core.domain.services.time_provider import ITimeProvider


def _effective(
    value: datetime | Clear | None, current: datetime | None
) -> datetime | None:
    if isinstance(value, Clear):
        return None
    return value if value is not None else current


class UpdateTaskUseCase(UseCase[UpdateTaskInput, TaskUpdateOutput]):
    """Use case for updating task properties.

    Supports updating multiple fields and handles time tracking for status changes.
    Returns the updated task and list of updated field names.
    """

    def __init__(
        self,
        repository: TaskRepository,
        time_provider: "ITimeProvider",
        holiday_checker: "IHolidayChecker | None" = None,
    ):
        """Initialize use case.

        Args:
            repository: Task repository for data access
            time_provider: Provider for status-change timestamps
            holiday_checker: Optional holiday checker for excluding holidays
                           from daily allocation calculations
        """
        self.repository = repository
        self.validator_registry = TaskFieldValidatorRegistry(repository, time_provider)
        self.status_service = TaskStatusService(time_provider)
        self._strategy = ActualScheduleStrategy(holiday_checker=holiday_checker)

    def _update_status(
        self,
        task: Task,
        input_dto: UpdateTaskInput,
        updated_fields: list[str],
    ) -> None:
        """Update task status with time tracking via Task entity methods.

        Args:
            task: Task to update
            input_dto: Update input data
            updated_fields: List to append field name to
        """
        if input_dto.status is not None:
            # Validate status transition
            self.validator_registry.validate_field("status", input_dto.status, task)

            # Shared cascade with the lifecycle use cases; persistence is done
            # once by execute() after all fields are updated.
            self.status_service.apply_status_change(task, input_dto.status)

            updated_fields.append("status")

    def _update_standard_fields(
        self,
        task: Task,
        input_dto: UpdateTaskInput,
        updated_fields: list[str],
    ) -> None:
        """Update standard fields (name, priority, planned times, deadline, estimated_duration, is_fixed, tags).

        Args:
            task: Task to update
            input_dto: Update input data
            updated_fields: List to append field names to
        """
        field_mapping = {
            "name": input_dto.name,
            "priority": input_dto.priority,
            "planned_start": input_dto.planned_start,
            "planned_end": input_dto.planned_end,
            "deadline": input_dto.deadline,
            "estimated_duration": input_dto.estimated_duration,
            "is_fixed": input_dto.is_fixed,
            "tags": input_dto.tags,
        }

        if input_dto.planned_start is not None or input_dto.planned_end is not None:
            validate_planned_period(
                _effective(input_dto.planned_start, task.planned_start),
                _effective(input_dto.planned_end, task.planned_end),
            )

        for field_name, value in field_mapping.items():
            if isinstance(value, Clear):
                setattr(task, field_name, None)
                updated_fields.append(field_name)
            elif value is not None:
                # Validate field if validator exists
                self.validator_registry.validate_field(field_name, value, task)
                setattr(task, field_name, value)
                updated_fields.append(field_name)

        # Recalculate daily_allocations when schedule-affecting fields change
        # This handles both clearing old allocations and computing new ones
        schedule_fields_changed = any(
            f in updated_fields
            for f in ("planned_start", "planned_end", "estimated_duration")
        )
        if schedule_fields_changed:
            self._recalculate_daily_allocations(task, updated_fields)

    def _recalculate_daily_allocations(
        self, task: Task, updated_fields: list[str]
    ) -> None:
        """Recalculate daily_allocations based on current task fields.

        If all required fields (planned_start, planned_end, estimated_duration) are present,
        recalculates daily_allocations using ActualScheduleStrategy. Otherwise clears them.

        Args:
            task: Task to update
            updated_fields: List to append field name to if allocations change
        """
        old_allocations = (
            task.daily_allocations.copy() if task.daily_allocations else {}
        )

        if task.planned_start and task.planned_end and task.estimated_duration:
            # Recalculate allocations based on new schedule
            new_allocations = self._strategy.compute_from_planned_period(task)
            task.set_daily_allocations(new_allocations)
        else:
            # Clear allocations if any required field is missing
            task.set_daily_allocations({})

        # Track if allocations actually changed
        if (
            task.daily_allocations != old_allocations
            and "daily_allocations" not in updated_fields
        ):
            updated_fields.append("daily_allocations")

    def execute(self, input_dto: UpdateTaskInput) -> TaskUpdateOutput:
        """Execute task update.

        When ``expected_version`` is provided, performs strict optimistic
        locking and raises ``ConflictError`` without retrying on mismatch.
        When ``expected_version`` is omitted, retries transient conflicts so
        concurrent partial updates to disjoint fields merge cleanly.

        Args:
            input_dto: Task update input data

        Returns:
            TaskUpdateOutput DTO containing updated task information and list of updated fields

        Raises:
            TaskNotFoundException: If task doesn't exist
            ConflictError: If expected_version does not match current version
        """
        if input_dto.expected_version is not None:
            return self._execute_once(input_dto)
        return self._run_with_conflict_retry(lambda: self._execute_once(input_dto))

    def _execute_once(self, input_dto: UpdateTaskInput) -> TaskUpdateOutput:
        """Read, validate, mutate, and save a task once."""
        task = self._get_task_or_raise(self.repository, input_dto.task_id)
        if (
            input_dto.expected_version is not None
            and task.version != input_dto.expected_version
        ):
            raise ConflictError(input_dto.task_id, input_dto.expected_version)

        updated_fields: list[str] = []

        # Update each field type using specialized methods
        self._update_status(task, input_dto, updated_fields)
        self._update_standard_fields(task, input_dto, updated_fields)

        # Rebuild task to trigger __post_init__ validation (Always-Valid Entity)
        # This ensures validation is consistent between create and update operations
        if updated_fields:
            task = replace(task)
            self.repository.save(task)

        return TaskUpdateOutput.from_task_and_fields(task, updated_fields)
