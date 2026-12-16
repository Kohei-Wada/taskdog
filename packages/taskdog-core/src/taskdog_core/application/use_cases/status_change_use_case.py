"""Base use case for status change operations using Template Method Pattern."""

from abc import ABC, abstractmethod

from taskdog_core.application.dto.base import SingleTaskInput
from taskdog_core.application.dto.status_change_output import StatusChangeOutput
from taskdog_core.application.dto.task_operation_output import TaskOperationOutput
from taskdog_core.application.services.task_status_service import TaskStatusService
from taskdog_core.application.use_cases.base import UseCase
from taskdog_core.application.validators.validator_registry import (
    TaskFieldValidatorRegistry,
)
from taskdog_core.domain.entities.task import Task, TaskStatus
from taskdog_core.domain.repositories.task_repository import TaskRepository
from taskdog_core.domain.services.time_provider import ITimeProvider


class StatusChangeUseCase[TInput: SingleTaskInput](
    UseCase[TInput, StatusChangeOutput], ABC
):
    """Base use case for status change operations.

    This class implements the Template Method pattern to eliminate code duplication
    across status change operations (Start, Complete, Archive, etc.).

    The template method `execute()` defines the common workflow:
    1. Get task from repository
    2. Pre-processing hook (optional)
    3. Get target status (subclass-defined)
    4. Validate status transition (optional)
    5. Apply status change with time tracking
    6. Post-processing hook (optional)
    7. Return updated task

    Subclasses only need to implement `_get_target_status()` and optionally
    override hooks for custom behavior.

    Example:
        class StartTaskUseCase(StatusChangeUseCase[StartTaskInput]):
            def _get_target_status(self) -> TaskStatus:
                return TaskStatus.IN_PROGRESS
    """

    def __init__(self, repository: TaskRepository, time_provider: ITimeProvider):
        """Initialize use case with common dependencies.

        Args:
            repository: Task repository for data access
            time_provider: Provider for status-change timestamps
        """
        self.repository = repository
        self.validator_registry = TaskFieldValidatorRegistry(repository, time_provider)
        self.status_service = TaskStatusService(time_provider)

    def execute(self, input_dto: TInput) -> StatusChangeOutput:
        """Execute status change workflow (Template Method).

        This method defines the common workflow for all status changes.
        Subclasses customize behavior by overriding hooks.

        Args:
            input_dto: Input data containing task_id

        Returns:
            StatusChangeOutput containing updated task and old status

        Raises:
            TaskNotFoundException: If task doesn't exist
            TaskValidationError: If validation fails
        """
        return self._run_with_conflict_retry(lambda: self._execute_once(input_dto))

    def _execute_once(self, input_dto: TInput) -> StatusChangeOutput:
        """Read, validate, apply status change, and save once."""
        # 1. Get task from repository
        task = self._get_task_or_raise(self.repository, input_dto.task_id)

        # Record old status before any changes
        old_status = task.status

        # 2. Pre-processing hook (optional)
        self._before_status_change(task)

        # 3. Get target status (subclass-defined)
        new_status = self._get_target_status()

        # 4. Validate status transition (optional)
        if self._should_validate():
            self.validator_registry.validate_field("status", new_status, task)

        # 5. Apply status change with time tracking
        task = self.status_service.change_status_with_tracking(
            task, new_status, self.repository
        )

        # 6. Post-processing hook (optional)
        self._after_status_change(task)

        return StatusChangeOutput(
            task=TaskOperationOutput.from_task(task),
            old_status=old_status,
        )

    @abstractmethod
    def _get_target_status(self) -> TaskStatus:
        """Return the target status for this use case.

        Subclasses must implement this to specify which status to transition to.

        Returns:
            The target TaskStatus (e.g., IN_PROGRESS, COMPLETED, CANCELED)
        """

    def _should_validate(self) -> bool:
        """Determine if validation should be performed.

        Override this to disable validation for specific use cases.
        Default behavior is to validate all status transitions.

        Returns:
            True if validation should be performed, False otherwise
        """
        return True

    def _before_status_change(self, task: Task) -> None:
        """Hook for pre-processing before status change.

        Override this to perform custom logic before changing status.
        For example: clearing schedules, checking prerequisites, etc.

        Args:
            task: Task that will be updated
        """

    def _after_status_change(self, task: Task) -> None:
        """Hook for post-processing after status change.

        Override this to perform custom logic after changing status.
        For example: sending notifications, updating related tasks, etc.

        Args:
            task: Task that was updated
        """
