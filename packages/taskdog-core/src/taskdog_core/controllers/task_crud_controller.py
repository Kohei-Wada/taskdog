"""Task CRUD controller for basic create/read/update/delete operations.

This controller handles standard CRUD operations:
- create_task: Create a new task with all optional parameters
- update_task: Update multiple task fields at once
- archive_task: Soft delete (set is_archived=True)
- restore_task: Restore soft-deleted task (set is_archived=False)
- remove_task: Hard delete (permanent removal)
"""

import logging
from datetime import datetime

from taskdog_core.application.dto.base import SingleTaskInput
from taskdog_core.application.dto.create_task_input import CreateTaskInput
from taskdog_core.application.dto.task_operation_output import TaskOperationOutput
from taskdog_core.application.dto.update_task_input import Clear, UpdateTaskInput
from taskdog_core.application.dto.update_task_output import TaskUpdateOutput
from taskdog_core.application.use_cases.archive_task import ArchiveTaskUseCase
from taskdog_core.application.use_cases.create_task import CreateTaskUseCase
from taskdog_core.application.use_cases.remove_task import RemoveTaskUseCase
from taskdog_core.application.use_cases.restore_task import RestoreTaskUseCase
from taskdog_core.application.use_cases.update_task import UpdateTaskUseCase
from taskdog_core.controllers.base_controller import BaseTaskController
from taskdog_core.domain.entities.task import TaskStatus
from taskdog_core.domain.repositories.notes_repository import NotesRepository
from taskdog_core.domain.repositories.task_repository import TaskRepository
from taskdog_core.domain.services.holiday_checker import IHolidayChecker
from taskdog_core.domain.services.time_provider import ITimeProvider
from taskdog_core.shared.config_manager import Config
from taskdog_core.shared.note_template import (
    expand_note_template,
    read_note_template,
)

logger = logging.getLogger(__name__)


class TaskCrudController(BaseTaskController):
    """Controller for task CRUD operations.

    Handles basic create, read, update, delete operations:
    - Creating new tasks with optional parameters
    - Updating multiple task fields
    - Archiving tasks (soft delete)
    - Restoring archived tasks
    - Removing tasks permanently (hard delete)

    The update operation supports time tracking via Task entity methods.

    Attributes:
        repository: Task repository (inherited from BaseTaskController)
        config: Application configuration (inherited from BaseTaskController)
    """

    def __init__(
        self,
        repository: TaskRepository,
        config: Config,
        time_provider: ITimeProvider,
        holiday_checker: IHolidayChecker | None = None,
        notes_repository: NotesRepository | None = None,
    ):
        """Initialize the CRUD controller.

        Args:
            repository: Task repository
            config: Application configuration
            time_provider: Provider for status-change timestamps
            holiday_checker: Holiday checker for workload calculations (optional)
            notes_repository: Where the note template of a new task is written
                              (optional, without it no template is applied)
        """
        super().__init__(repository, config)
        self._time_provider = time_provider
        self._holiday_checker = holiday_checker
        self._notes_repository = notes_repository

    def create_task(
        self,
        name: str,
        priority: int | None = None,
        deadline: datetime | None = None,
        estimated_duration: float | None = None,
        planned_start: datetime | None = None,
        planned_end: datetime | None = None,
        is_fixed: bool = False,
        tags: list[str] | None = None,
    ) -> TaskOperationOutput:
        """Create a new task.

        Args:
            name: Task name
            priority: Task priority (optional, can be None)
            deadline: Task deadline (optional)
            estimated_duration: Estimated duration in hours (optional)
            planned_start: Planned start datetime (optional)
            planned_end: Planned end datetime (optional)
            is_fixed: Whether the task schedule is fixed (default: False)
            tags: List of tags for categorization (optional)

        Returns:
            TaskOperationOutput containing the created task information

        Raises:
            TaskValidationError: If task validation fails
        """
        logger.info(f"Creating task: name='{name}', priority={priority}")

        use_case = CreateTaskUseCase(
            self.repository, self._time_provider, self._holiday_checker
        )
        request = CreateTaskInput(
            name=name,
            priority=priority,
            deadline=deadline,
            estimated_duration=estimated_duration,
            planned_start=planned_start,
            planned_end=planned_end,
            is_fixed=is_fixed,
            tags=tags,
        )
        result = use_case.execute(request)
        self._apply_note_template(result)

        logger.info(f"Task created successfully: id={result.id}")

        return result

    def _apply_note_template(self, task: TaskOperationOutput) -> None:
        """Give a new task the configured note template as its note.

        A template that cannot be read is logged and skipped, so it never stops
        a task from being created.

        Args:
            task: The task that was just created
        """
        if self._notes_repository is None or not self.config.notes.template:
            return

        template = read_note_template(self.config.notes.template)
        if template is None:
            logger.warning(
                f"Cannot read note template '{self.config.notes.template}', "
                f"task {task.id} starts without a note"
            )
            return

        content = expand_note_template(template, task, self._time_provider.now())
        self._notes_repository.write_notes(task.id, content)

    def update_task(
        self,
        task_id: int,
        name: str | None = None,
        priority: int | None = None,
        status: TaskStatus | None = None,
        planned_start: datetime | Clear | None = None,
        planned_end: datetime | Clear | None = None,
        deadline: datetime | Clear | None = None,
        estimated_duration: float | Clear | None = None,
        is_fixed: bool | None = None,
        tags: list[str] | None = None,
        expected_version: int | None = None,
    ) -> TaskUpdateOutput:
        """Update task fields.

        Args:
            task_id: ID of the task to update
            name: New task name (optional)
            priority: New priority (optional)
            status: New status (optional)
            planned_start: New planned start datetime, or CLEAR (optional)
            planned_end: New planned end datetime, or CLEAR (optional)
            deadline: New deadline, or CLEAR (optional)
            estimated_duration: New estimated duration in hours, or CLEAR (optional)
            is_fixed: Whether task schedule is fixed (optional)
            tags: New tags list (optional)

        None leaves a field unchanged; CLEAR sets it to None.

        Returns:
            TaskUpdateOutput containing updated task info and list of updated field names

        Raises:
            TaskNotFoundException: If task not found
            TaskValidationError: If validation fails for any field
        """
        logger.info(f"Updating task: task_id={task_id}")

        use_case = UpdateTaskUseCase(
            self.repository, self._time_provider, self._holiday_checker
        )
        request = UpdateTaskInput(
            task_id=task_id,
            name=name,
            priority=priority,
            status=status,
            planned_start=planned_start,
            planned_end=planned_end,
            deadline=deadline,
            estimated_duration=estimated_duration,
            is_fixed=is_fixed,
            tags=tags,
            expected_version=expected_version,
        )
        result = use_case.execute(request)

        logger.info(
            f"Task updated successfully: task_id={task_id}, fields={result.updated_fields}"
        )

        return result

    def archive_task(self, task_id: int) -> TaskOperationOutput:
        """Archive a task (soft delete).

        Sets is_archived flag to True, preserving task data.

        Args:
            task_id: ID of the task to archive

        Returns:
            TaskOperationOutput containing the updated task information

        Raises:
            TaskNotFoundException: If task not found
            TaskValidationError: If task cannot be archived
        """
        logger.info(f"Archiving task: task_id={task_id}")

        use_case = ArchiveTaskUseCase(self.repository)
        request = SingleTaskInput(task_id=task_id)
        result = use_case.execute(request)

        logger.info(f"Task archived successfully: task_id={task_id}")

        return result

    def restore_task(self, task_id: int) -> TaskOperationOutput:
        """Restore an archived task.

        Sets is_archived flag to False, making the task visible again.

        Args:
            task_id: ID of the task to restore

        Returns:
            TaskOperationOutput containing the updated task information

        Raises:
            TaskNotFoundException: If task not found
            TaskValidationError: If task cannot be restored
        """
        logger.info(f"Restoring task: task_id={task_id}")

        use_case = RestoreTaskUseCase(self.repository)
        request = SingleTaskInput(task_id=task_id)
        result = use_case.execute(request)

        logger.info(f"Task restored successfully: task_id={task_id}")

        return result

    def remove_task(self, task_id: int) -> TaskOperationOutput:
        """Remove a task (hard delete).

        Permanently deletes the task and its associated notes from storage.

        Args:
            task_id: ID of the task to remove

        Returns:
            TaskOperationOutput containing the deleted task's information

        Raises:
            TaskNotFoundException: If task not found
        """
        logger.info(f"Removing task permanently: task_id={task_id}")

        use_case = RemoveTaskUseCase(self.repository)
        request = SingleTaskInput(task_id=task_id)
        result = use_case.execute(request)

        logger.info(f"Task removed successfully: task_id={task_id}")

        return result
