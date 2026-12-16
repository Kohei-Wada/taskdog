"""Use case for creating a task."""

from datetime import date
from typing import TYPE_CHECKING

from taskdog_core.application.dto.create_task_input import CreateTaskInput
from taskdog_core.application.dto.task_operation_output import TaskOperationOutput
from taskdog_core.application.queries.workload._strategies import ActualScheduleStrategy
from taskdog_core.application.use_cases.base import UseCase
from taskdog_core.application.validators.datetime_validator import (
    validate_planned_period,
)
from taskdog_core.application.validators.validator_registry import (
    TaskFieldValidatorRegistry,
)
from taskdog_core.domain.entities.task import Task
from taskdog_core.domain.repositories.task_repository import TaskRepository

if TYPE_CHECKING:
    from taskdog_core.domain.services.holiday_checker import IHolidayChecker
    from taskdog_core.domain.services.time_provider import ITimeProvider


class CreateTaskUseCase(UseCase[CreateTaskInput, TaskOperationOutput]):
    """Use case for creating a new task with auto-generated ID."""

    def __init__(
        self,
        repository: TaskRepository,
        time_provider: "ITimeProvider",
        holiday_checker: "IHolidayChecker | None" = None,
    ):
        """Initialize use case with repository.

        Args:
            repository: Task repository for data access
            time_provider: Provider for the current time used by validators
            holiday_checker: Optional holiday checker for excluding holidays
                           from daily allocation calculations
        """
        self.repository = repository
        self.validator_registry = TaskFieldValidatorRegistry(repository, time_provider)
        self._strategy = ActualScheduleStrategy(holiday_checker=holiday_checker)

    def execute(self, input_dto: CreateTaskInput) -> TaskOperationOutput:
        """Execute task creation.

        Args:
            input_dto: Task creation input data

        Returns:
            TaskOperationOutput DTO containing created task information

        Note:
            If planned_start, planned_end, and estimated_duration are all set,
            daily_allocations is automatically calculated using ActualScheduleStrategy.
            This enables SQL aggregation for workload calculations.
        """
        self._validate_fields(input_dto)

        # Calculate daily_allocations if all required fields are present
        daily_allocations = self._calculate_daily_allocations(input_dto)

        # Create task via repository (ID auto-assigned)
        task = self.repository.create(
            name=input_dto.name,
            priority=input_dto.priority,
            planned_start=input_dto.planned_start,
            planned_end=input_dto.planned_end,
            deadline=input_dto.deadline,
            estimated_duration=input_dto.estimated_duration,
            is_fixed=input_dto.is_fixed,
            tags=input_dto.tags or [],
            daily_allocations=daily_allocations,
        )

        return TaskOperationOutput.from_task(task)

    def _validate_fields(self, input_dto: CreateTaskInput) -> None:
        """Run the same field validators UpdateTaskUseCase enforces.

        Args:
            input_dto: Task creation input data

        Raises:
            TaskValidationError: If any field fails validation
        """
        candidate = Task(name=input_dto.name, is_fixed=input_dto.is_fixed)

        for field_name in (
            "priority",
            "planned_start",
            "planned_end",
            "deadline",
            "estimated_duration",
        ):
            self.validator_registry.validate_field(
                field_name, getattr(input_dto, field_name), candidate
            )
        validate_planned_period(input_dto.planned_start, input_dto.planned_end)

    def _calculate_daily_allocations(
        self, input_dto: CreateTaskInput
    ) -> dict[date, float]:
        """Calculate daily_allocations if all required fields are present.

        Args:
            input_dto: Task creation input data

        Returns:
            Dictionary mapping dates to hours, or empty dict if fields are missing
        """
        if not (
            input_dto.planned_start
            and input_dto.planned_end
            and input_dto.estimated_duration
        ):
            return {}

        # Create a temporary task-like object to calculate allocations
        # We need planned_start, planned_end, and estimated_duration
        from dataclasses import dataclass
        from datetime import datetime

        @dataclass
        class TempTask:
            planned_start: datetime
            planned_end: datetime
            estimated_duration: float
            daily_allocations: dict[date, float]

        temp_task = TempTask(
            planned_start=input_dto.planned_start,
            planned_end=input_dto.planned_end,
            estimated_duration=input_dto.estimated_duration,
            daily_allocations={},
        )

        return self._strategy.compute_from_planned_period(temp_task)  # type: ignore[arg-type]
