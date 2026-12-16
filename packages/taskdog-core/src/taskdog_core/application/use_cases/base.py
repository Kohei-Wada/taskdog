"""Base class for use cases."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import TYPE_CHECKING

from taskdog_core.domain.exceptions.task_exceptions import ConflictError

if TYPE_CHECKING:
    from taskdog_core.domain.entities.task import Task
    from taskdog_core.domain.repositories.task_repository import TaskRepository


class UseCase[TInput, TOutput](ABC):
    """Abstract base class for use cases.

    Use cases encapsulate business logic and orchestrate operations
    between domain entities and infrastructure services.

    Type Parameters:
        TInput: The input DTO type for the use case
        TOutput: The output type (usually a domain entity or DTO)

    Example:
        class CreateTaskUseCase(UseCase[CreateTaskInput, TaskOperationOutput]):
            def execute(self, input_dto: CreateTaskInput) -> TaskOperationOutput:
                # Validation
                # Business logic
                # Persistence
                return TaskOperationOutput.from_task(task)
    """

    @abstractmethod
    def execute(self, input_dto: TInput) -> TOutput:
        """Execute the use case with the given input.

        Args:
            input_dto: Input data for the use case

        Returns:
            Result of the use case execution

        Raises:
            Domain-specific exceptions as needed
        """

    _DEFAULT_MAX_CONFLICT_RETRIES = 32

    def _run_with_conflict_retry[T](
        self,
        operation: Callable[[], T],
        *,
        max_attempts: int = _DEFAULT_MAX_CONFLICT_RETRIES,
    ) -> T:
        """Execute a read-modify-write operation, retrying on ConflictError.

        Re-reading fresh state and re-applying partial mutations on transient
        optimistic-lock collisions preserves disjoint concurrent merges while
        serializing overlapping writes.

        Args:
            operation: Zero-argument callable performing read-modify-save
            max_attempts: Maximum number of attempts before propagating ConflictError

        Returns:
            Result of ``operation``

        Raises:
            ConflictError: If all attempts hit a concurrent modification conflict
        """
        for attempt in range(max_attempts):
            try:
                return operation()
            except ConflictError:
                if attempt + 1 >= max_attempts:
                    raise
        raise AssertionError("unreachable")  # pragma: no cover

    def _get_task_or_raise(self, repository: "TaskRepository", task_id: int) -> "Task":
        """Get task by ID or raise TaskNotFoundException.

        Args:
            repository: Task repository
            task_id: Task ID to retrieve

        Returns:
            Task instance

        Raises:
            TaskNotFoundException: If task not found
        """
        from taskdog_core.domain.exceptions.task_exceptions import TaskNotFoundException

        task = repository.get_by_id(task_id)
        if not task:
            raise TaskNotFoundException(task_id)
        return task
