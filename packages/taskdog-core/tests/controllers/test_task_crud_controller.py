"""Tests for TaskCrudController."""

from unittest.mock import MagicMock

import pytest

from taskdog_core.controllers.task_crud_controller import TaskCrudController
from taskdog_core.domain.entities.task import TaskStatus
from taskdog_core.shared.config_manager import Config, NotesConfig
from tests.fixtures.repositories import InMemoryNotesRepository
from tests.helpers.time_provider import FakeTimeProvider


class TestTaskCrudController:
    """Test cases for TaskCrudController."""

    @pytest.fixture(autouse=True)
    def setup(self, repository):
        """Set up test fixtures."""
        self.repository = repository
        self.config = MagicMock()
        self.controller = TaskCrudController(
            repository=self.repository,
            config=self.config,
            time_provider=FakeTimeProvider(),
        )

    def test_create_task_returns_task_operation_output(self):
        """Test that create_task returns TaskOperationOutput."""
        # Act
        result = self.controller.create_task(name="Test Task")

        # Assert
        assert result is not None
        assert result.name == "Test Task"
        assert result.id is not None

        # Verify task was persisted
        persisted_task = self.repository.get_by_id(result.id)
        assert persisted_task is not None
        assert persisted_task.name == "Test Task"

    def test_create_task_without_priority_sets_none(self):
        """Test that create_task leaves priority as None when not specified."""
        # Act
        result = self.controller.create_task(name="Test Task")

        # Assert
        assert result.priority is None  # No default priority

    def test_update_task_returns_update_task_output(self):
        """Test that update_task returns TaskUpdateOutput."""
        # Create a task
        task = self.repository.create(
            name="Original Name", priority=1, status=TaskStatus.PENDING
        )

        # Act
        result = self.controller.update_task(task_id=task.id, name="New Name")

        # Assert
        assert result is not None
        assert result.task is not None
        assert result.updated_fields is not None
        assert result.task.name == "New Name"

        # Verify task was persisted
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task is not None
        assert persisted_task.name == "New Name"

    def test_archive_task_returns_task_operation_output(self):
        """Test that archive_task returns TaskOperationOutput."""
        # Create a task
        task = self.repository.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING, is_archived=False
        )

        # Act
        result = self.controller.archive_task(task.id)

        # Assert
        assert result is not None
        assert result.id == task.id

        # Verify task was archived
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task is not None
        assert persisted_task.is_archived is True

    def test_restore_task_returns_task_operation_output(self):
        """Test that restore_task returns TaskOperationOutput."""
        # Create an archived task
        task = self.repository.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING, is_archived=True
        )

        # Act
        result = self.controller.restore_task(task.id)

        # Assert
        assert result is not None
        assert result.id == task.id

        # Verify task was restored
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task is not None
        assert persisted_task.is_archived is False

    def test_remove_task_calls_repository(self):
        """Test that remove_task calls repository delete method."""
        # Create a task
        task = self.repository.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        # Act
        self.controller.remove_task(task.id)

        # Assert - task should no longer exist (associated notes cascade via FK)
        deleted_task = self.repository.get_by_id(task.id)
        assert deleted_task is None

    def test_controller_inherits_from_base_controller(self):
        """Test that controller has repository and config from base class."""
        assert self.controller.repository is not None
        assert self.controller.config is not None
        assert self.controller.repository == self.repository
        assert self.controller.config == self.config

    def test_holiday_checker_injected(self, repository):
        """Test that HolidayChecker is properly injected via DI."""
        # Arrange
        config = MagicMock()
        holiday_checker = MagicMock()

        # Act
        controller = TaskCrudController(
            repository=repository,
            config=config,
            time_provider=FakeTimeProvider(),
            holiday_checker=holiday_checker,
        )

        # Assert - HolidayChecker should be the injected instance
        assert controller._holiday_checker is holiday_checker

    def test_holiday_checker_defaults_to_none(self, repository):
        """Test that HolidayChecker is None when not provided."""
        # Arrange
        config = MagicMock()

        # Act
        controller = TaskCrudController(
            repository=repository,
            config=config,
            time_provider=FakeTimeProvider(),
        )

        # Assert - HolidayChecker should be None when not provided
        assert controller._holiday_checker is None


class TestTaskCrudControllerNoteTemplate:
    """The configured note template is written when a task is created."""

    @pytest.fixture(autouse=True)
    def setup(self, repository, tmp_path):
        """Set up a controller that can write notes."""
        self.template_path = tmp_path / "note_template.md"
        self.notes_repository = InMemoryNotesRepository()
        self.config = Config(notes=NotesConfig(template=str(self.template_path)))
        self.controller = TaskCrudController(
            repository=repository,
            config=self.config,
            time_provider=FakeTimeProvider(),
            notes_repository=self.notes_repository,
        )

    def test_new_task_gets_the_expanded_template(self):
        """Variables are filled in from the task that was created."""
        self.template_path.write_text(
            "# {{task_id}} {{task_name}}\n{{status}} [{{priority}}] {{tags}}",
            encoding="utf-8",
        )

        result = self.controller.create_task(name="Write docs", tags=["a", "b"])

        assert self.notes_repository.read_notes(result.id) == (
            f"# {result.id} Write docs\nPENDING [] a, b"
        )

    def test_missing_template_file_still_creates_the_task(self):
        """A wrong path leaves the note empty instead of failing."""
        result = self.controller.create_task(name="Task")

        assert result.id is not None
        assert not self.notes_repository.has_notes(result.id)

    def test_no_template_configured_writes_no_note(self, repository):
        """Without the setting a new task starts without a note."""
        controller = TaskCrudController(
            repository=repository,
            config=Config(),
            time_provider=FakeTimeProvider(),
            notes_repository=self.notes_repository,
        )

        result = controller.create_task(name="Task")

        assert not self.notes_repository.has_notes(result.id)
