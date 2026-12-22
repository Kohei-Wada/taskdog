"""Tests for UpdateTaskUseCase."""

from datetime import datetime, timedelta

import pytest

from taskdog_core.application.dto.update_task_input import CLEAR, UpdateTaskInput
from taskdog_core.application.use_cases.update_task import UpdateTaskUseCase
from taskdog_core.domain.entities.task import TaskStatus
from taskdog_core.domain.exceptions.task_exceptions import (
    TaskNotFoundException,
    TaskValidationError,
)
from tests.helpers.time_provider import FakeTimeProvider


class TestUpdateTaskUseCase:
    """Test cases for UpdateTaskUseCase."""

    @pytest.fixture(autouse=True)
    def setup(self, repository):
        """Initialize use case for each test."""
        self.repository = repository
        self.use_case = UpdateTaskUseCase(self.repository, FakeTimeProvider())

    @pytest.mark.parametrize(
        "field_name,update_kwargs,expected_field,expected_value_offset,description",
        [
            ("priority", {"priority": 3}, "priority", None, "Update priority"),
            (
                "planned_start",
                {"planned_start": "dynamic"},
                "planned_start",
                7,
                "Update planned start",
            ),
            (
                "planned_end",
                {"planned_end": "dynamic"},
                "planned_end",
                14,
                "Update planned end",
            ),
            ("deadline", {"deadline": "dynamic"}, "deadline", 30, "Update deadline"),
            (
                "estimated_duration",
                {"estimated_duration": 4.5},
                "estimated_duration",
                None,
                "Update estimated duration",
            ),
        ],
        ids=[
            "priority",
            "planned_start",
            "planned_end",
            "deadline",
            "estimated_duration",
        ],
    )
    def test_execute_update_single_field(
        self,
        field_name,
        update_kwargs,
        expected_field,
        expected_value_offset,
        description,
    ):
        """Test updating a single field."""
        task = self.repository.create(name="Test Task", priority=1)

        # Handle dynamic date values
        actual_kwargs = {}
        expected_value = None
        for key, value in update_kwargs.items():
            if value == "dynamic":
                dynamic_date = datetime.now() + timedelta(days=expected_value_offset)
                actual_kwargs[key] = dynamic_date
                expected_value = dynamic_date
            else:
                actual_kwargs[key] = value
                expected_value = value

        input_dto = UpdateTaskInput(task_id=task.id, **actual_kwargs)
        result = self.use_case.execute(input_dto)

        assert getattr(result.task, field_name) == expected_value
        assert expected_field in result.updated_fields
        assert len(result.updated_fields) == 1

    def test_execute_update_status(self):
        """Test updating task status with time tracking."""
        task = self.repository.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        input_dto = UpdateTaskInput(task_id=task.id, status=TaskStatus.IN_PROGRESS)
        result = self.use_case.execute(input_dto)

        assert result.task.status == TaskStatus.IN_PROGRESS
        assert "status" in result.updated_fields
        # Verify time tracking was triggered
        assert result.task.actual_start is not None

    def test_execute_update_status_to_pending_clears_time_tracking(self):
        """Test updating status to PENDING clears time tracking like pause does."""
        task = self.repository.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )
        self.use_case.execute(
            UpdateTaskInput(task_id=task.id, status=TaskStatus.IN_PROGRESS)
        )

        result = self.use_case.execute(
            UpdateTaskInput(task_id=task.id, status=TaskStatus.PENDING)
        )

        assert result.task.status == TaskStatus.PENDING
        assert result.task.actual_start is None
        assert result.task.actual_end is None
        assert result.task.actual_duration is None

    def test_execute_update_multiple_fields(self):
        """Test updating multiple fields at once."""
        task = self.repository.create(name="Test Task", priority=1)

        # Use future date
        future_date = datetime.now() + timedelta(days=7)
        input_dto = UpdateTaskInput(
            task_id=task.id,
            priority=2,
            planned_start=future_date,
            estimated_duration=3.0,
        )
        result = self.use_case.execute(input_dto)

        assert result.task.priority == 2
        assert result.task.planned_start == future_date
        assert result.task.estimated_duration == 3.0
        assert len(result.updated_fields) == 3
        assert "priority" in result.updated_fields
        assert "planned_start" in result.updated_fields
        assert "estimated_duration" in result.updated_fields

    def test_execute_no_updates(self):
        """Test when no fields are updated."""
        task = self.repository.create(name="Test Task", priority=1)

        input_dto = UpdateTaskInput(task_id=task.id)
        result = self.use_case.execute(input_dto)

        assert len(result.updated_fields) == 0
        # Verify no save was called by checking the task remains unchanged
        retrieved = self.repository.get_by_id(task.id)
        assert retrieved.priority == 1

    def test_execute_with_invalid_task_raises_error(self):
        """Test with non-existent task raises TaskNotFoundException."""
        input_dto = UpdateTaskInput(task_id=999, priority=2)

        with pytest.raises(TaskNotFoundException) as exc_info:
            self.use_case.execute(input_dto)

        assert exc_info.value.task_id == 999

    def test_execute_update_all_fields_at_once(self):
        """Test updating all fields simultaneously."""
        # Use dynamic future dates to avoid test failures as time passes
        base_date = datetime.now() + timedelta(days=30)
        planned_start = base_date.replace(hour=9, minute=0, second=0, microsecond=0)
        planned_end = base_date.replace(hour=18, minute=0, second=0, microsecond=0)
        deadline = (base_date + timedelta(days=3)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )

        task = self.repository.create(
            name="Test Task", priority=1, status=TaskStatus.PENDING
        )

        input_dto = UpdateTaskInput(
            task_id=task.id,
            status=TaskStatus.IN_PROGRESS,
            priority=3,
            planned_start=planned_start,
            planned_end=planned_end,
            deadline=deadline,
            estimated_duration=8.0,
        )
        result = self.use_case.execute(input_dto)

        # Verify all fields were updated
        assert result.task.status == TaskStatus.IN_PROGRESS
        assert result.task.priority == 3
        assert result.task.planned_start == planned_start
        assert result.task.planned_end == planned_end
        assert result.task.deadline == deadline
        assert result.task.estimated_duration == 8.0
        assert result.task.actual_start is not None

        # Verify all field names are in updated_fields
        # daily_allocations is auto-calculated when schedule fields are set
        assert len(result.updated_fields) == 7
        assert "status" in result.updated_fields
        assert "priority" in result.updated_fields
        assert "planned_start" in result.updated_fields
        assert "planned_end" in result.updated_fields
        assert "deadline" in result.updated_fields
        assert "estimated_duration" in result.updated_fields
        assert "daily_allocations" in result.updated_fields

    @pytest.mark.parametrize(
        "target_status,description",
        [
            (TaskStatus.COMPLETED, "Change to COMPLETED"),
            (TaskStatus.CANCELED, "Change to CANCELED"),
        ],
        ids=["completed", "canceled"],
    )
    def test_execute_status_change_records_end_time(self, target_status, description):
        """Test that changing status to finished states records actual_end timestamp."""
        task = self.repository.create(
            name="Test Task",
            priority=1,
            status=TaskStatus.IN_PROGRESS,
            # Use a fixed past date for actual_start (already started tasks can have past dates)
            actual_start=datetime.now() - timedelta(days=1),
        )

        input_dto = UpdateTaskInput(task_id=task.id, status=target_status)
        result = self.use_case.execute(input_dto)

        assert result.task.status == target_status
        assert result.task.actual_end is not None
        assert "status" in result.updated_fields

    def test_execute_updates_are_persisted(self):
        """Test that updates are correctly persisted to repository."""
        # Use dynamic future date to avoid test failures as time passes
        deadline = (datetime.now() + timedelta(days=60)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )

        task = self.repository.create(name="Test Task", priority=1)

        input_dto = UpdateTaskInput(task_id=task.id, priority=5, deadline=deadline)
        self.use_case.execute(input_dto)

        # Reload from repository to verify persistence
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task.priority == 5
        assert persisted_task.deadline == deadline

    def test_execute_update_estimated_duration_succeeds_for_leaf_task(self):
        """Test that estimated_duration can be set for leaf tasks (no children)."""
        task = self.repository.create(name="Leaf Task", priority=1)

        input_dto = UpdateTaskInput(task_id=task.id, estimated_duration=3.5)
        result = self.use_case.execute(input_dto)

        assert result.task.estimated_duration == 3.5
        assert "estimated_duration" in result.updated_fields

    def _create_scheduled_task(self):
        start = datetime(2030, 1, 7, 9, 0)
        end = datetime(2030, 1, 8, 18, 0)
        return self.repository.create(
            name="Scheduled",
            priority=1,
            deadline=datetime(2030, 1, 10, 18, 0),
            planned_start=start,
            planned_end=end,
            estimated_duration=4.0,
            daily_allocations={start.date(): 2.0, end.date(): 2.0},
        )

    def test_execute_clear_sets_fields_to_none(self):
        """Test CLEAR sets deadline, schedule and duration back to None."""
        task = self._create_scheduled_task()

        result = self.use_case.execute(
            UpdateTaskInput(
                task_id=task.id,
                deadline=CLEAR,
                planned_start=CLEAR,
                planned_end=CLEAR,
                estimated_duration=CLEAR,
            )
        )

        persisted = self.repository.get_by_id(task.id)
        assert persisted is not None
        assert persisted.deadline is None
        assert persisted.planned_start is None
        assert persisted.planned_end is None
        assert persisted.estimated_duration is None
        assert persisted.daily_allocations == {}
        assert set(result.updated_fields) >= {
            "deadline",
            "planned_start",
            "planned_end",
            "estimated_duration",
            "daily_allocations",
        }

    def test_execute_none_leaves_clearable_fields_unchanged(self):
        """Test None still means "unchanged" for the clearable fields."""
        task = self._create_scheduled_task()

        result = self.use_case.execute(
            UpdateTaskInput(
                task_id=task.id,
                name="Renamed",
                deadline=None,
                planned_start=None,
                planned_end=None,
                estimated_duration=None,
            )
        )

        persisted = self.repository.get_by_id(task.id)
        assert persisted is not None
        assert persisted.deadline == task.deadline
        assert persisted.planned_start == task.planned_start
        assert persisted.planned_end == task.planned_end
        assert persisted.estimated_duration == task.estimated_duration
        assert result.updated_fields == ["name"]

    def test_execute_clear_planned_start_keeps_end_and_skips_period_check(self):
        """Test clearing planned_start alone keeps planned_end."""
        task = self._create_scheduled_task()

        self.use_case.execute(UpdateTaskInput(task_id=task.id, planned_start=CLEAR))

        persisted = self.repository.get_by_id(task.id)
        assert persisted is not None
        assert persisted.planned_start is None
        assert persisted.planned_end == task.planned_end
        assert persisted.daily_allocations == {}

    def test_execute_clears_daily_allocations_when_updating_planned_start(self):
        """Test that daily_allocations is cleared when planned_start is updated (issue #171)."""
        # Use dynamic future dates to avoid test failures as time passes
        base_date = datetime.now() + timedelta(days=30)
        start_date = base_date.replace(hour=9, minute=0, second=0, microsecond=0)
        end_date = (base_date + timedelta(days=2)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )
        new_start = (base_date + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )

        task = self.repository.create(
            name="Task with allocations",
            priority=1,
            planned_start=start_date,
            planned_end=end_date,
            # Set daily_allocations as if optimized
            daily_allocations={
                start_date.date(): 3.0,
                (start_date + timedelta(days=1)).date(): 2.5,
            },
        )

        # Update planned_start to a different date
        input_dto = UpdateTaskInput(task_id=task.id, planned_start=new_start)
        result = self.use_case.execute(input_dto)

        # Verify daily_allocations was cleared (check persisted task)
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task.daily_allocations == {}  # type: ignore[union-attr]
        assert "planned_start" in result.updated_fields
        assert "daily_allocations" in result.updated_fields
        assert result.task.planned_start == new_start

    def test_execute_clears_daily_allocations_when_updating_planned_end(self):
        """Test that daily_allocations is cleared when planned_end is updated (issue #171)."""
        # Use dynamic future dates to avoid test failures as time passes
        base_date = datetime.now() + timedelta(days=30)
        start_date = base_date.replace(hour=9, minute=0, second=0, microsecond=0)
        end_date = (base_date + timedelta(days=2)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )
        new_end = (base_date + timedelta(days=7)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )

        task = self.repository.create(
            name="Task with allocations",
            priority=1,
            planned_start=start_date,
            planned_end=end_date,
            # Set daily_allocations as if optimized
            daily_allocations={
                start_date.date(): 3.0,
                (start_date + timedelta(days=1)).date(): 2.5,
            },
        )

        # Update planned_end to a different date
        input_dto = UpdateTaskInput(task_id=task.id, planned_end=new_end)
        result = self.use_case.execute(input_dto)

        # Verify daily_allocations was cleared (check persisted task)
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task.daily_allocations == {}  # type: ignore[union-attr]
        assert "planned_end" in result.updated_fields
        assert "daily_allocations" in result.updated_fields
        assert result.task.planned_end == new_end

    @pytest.mark.parametrize(
        ("update", "description"),
        [
            ({"planned_end": -1}, "end moved before the stored start"),
            ({"planned_start": 3}, "start moved after the stored end"),
            ({"planned_start": 5, "planned_end": 4}, "both set, end first"),
        ],
    )
    def test_execute_rejects_planned_end_before_planned_start(
        self, update, description
    ):
        base = (datetime.now() + timedelta(days=30)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        task = self.repository.create(
            name="Scheduled",
            priority=1,
            planned_start=base,
            planned_end=base + timedelta(days=2),
            estimated_duration=8,
        )
        kwargs = {k: base + timedelta(days=v) for k, v in update.items()}

        with pytest.raises(TaskValidationError, match="planned_end"):
            self.use_case.execute(UpdateTaskInput(task_id=task.id, **kwargs))

        persisted = self.repository.get_by_id(task.id)
        assert persisted.planned_start == base  # type: ignore[union-attr]
        assert persisted.planned_end == base + timedelta(days=2)  # type: ignore[union-attr]

    def test_execute_clears_daily_allocations_when_updating_both_planned_dates(self):
        """Test that daily_allocations is cleared when both planned dates are updated."""
        # Use dynamic future dates to avoid test failures as time passes
        base_date = datetime.now() + timedelta(days=30)
        start_date = base_date.replace(hour=9, minute=0, second=0, microsecond=0)
        end_date = (base_date + timedelta(days=2)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )
        new_start = (base_date + timedelta(days=9)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        new_end = (base_date + timedelta(days=11)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )

        task = self.repository.create(
            name="Task with allocations",
            priority=1,
            planned_start=start_date,
            planned_end=end_date,
            # Set daily_allocations as if optimized
            daily_allocations={
                start_date.date(): 3.0,
                (start_date + timedelta(days=1)).date(): 2.5,
            },
        )

        # Update both planned_start and planned_end
        input_dto = UpdateTaskInput(
            task_id=task.id, planned_start=new_start, planned_end=new_end
        )
        result = self.use_case.execute(input_dto)

        # Verify daily_allocations was cleared (check persisted task)
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task.daily_allocations == {}  # type: ignore[union-attr]
        assert "planned_start" in result.updated_fields
        assert "planned_end" in result.updated_fields
        assert "daily_allocations" in result.updated_fields

    def test_execute_does_not_add_daily_allocations_field_when_already_empty(self):
        """Test that daily_allocations field is not added when already empty.

        When only changing planned dates but estimated_duration is missing,
        allocations remain empty.
        """
        # Use dynamic future dates to avoid test failures as time passes
        base_date = datetime.now() + timedelta(days=30)
        start_date = base_date.replace(hour=9, minute=0, second=0, microsecond=0)
        end_date = (base_date + timedelta(days=2)).replace(
            hour=18, minute=0, second=0, microsecond=0
        )
        new_start = (base_date + timedelta(days=1)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )

        # Create task without estimated_duration (allocations can't be calculated)
        task = self.repository.create(
            name="Task without allocations",
            priority=1,
            planned_start=start_date,
            planned_end=end_date,
            # No estimated_duration
        )

        # Update planned_start
        input_dto = UpdateTaskInput(task_id=task.id, planned_start=new_start)
        result = self.use_case.execute(input_dto)

        # Verify daily_allocations is still empty and NOT in updated_fields (check persisted task)
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task.daily_allocations == {}  # type: ignore[union-attr]
        assert "planned_start" in result.updated_fields
        assert "daily_allocations" not in result.updated_fields

    def test_execute_recalculates_daily_allocations_when_schedule_changes(self):
        """Test that daily_allocations is recalculated when planned_start/end change."""
        from taskdog_core.application.dto.create_task_input import CreateTaskInput
        from taskdog_core.application.use_cases.create_task import CreateTaskUseCase

        # Use dynamic future dates (same pattern as other tests in this file)
        base_datetime = datetime.now() + timedelta(days=30)
        start_date = base_datetime.replace(hour=9, minute=0, second=0, microsecond=0)
        # End date is 2 days later (gives us at least 3 weekdays in most cases)
        end_date = (start_date + timedelta(days=2)).replace(
            hour=17, minute=0, second=0, microsecond=0
        )

        create_use_case = CreateTaskUseCase(
            self.repository, FakeTimeProvider(datetime.now())
        )
        create_input = CreateTaskInput(
            name="Task with schedule",
            priority=1,
            planned_start=start_date,
            planned_end=end_date,
            estimated_duration=10.0,
        )
        result = create_use_case.execute(create_input)
        task_id = result.id

        # Verify initial allocations were calculated
        task = self.repository.get_by_id(task_id)
        assert task is not None
        initial_allocations = task.daily_allocations.copy()
        assert initial_allocations, "Initial allocations should be calculated"

        # Change planned_end to extend the period by 3 more days
        new_end = end_date + timedelta(days=3)
        input_dto = UpdateTaskInput(task_id=task_id, planned_end=new_end)
        update_result = self.use_case.execute(input_dto)

        # Verify allocations were recalculated (dates changed, so allocations should too)
        assert "daily_allocations" in update_result.updated_fields
        persisted_task = self.repository.get_by_id(task_id)
        assert persisted_task is not None
        # The allocations should be different (different date range)
        assert persisted_task.daily_allocations != initial_allocations

    def test_execute_recalculates_when_estimated_duration_changes(self):
        """Test that daily_allocations is recalculated when estimated_duration changes."""
        # Create a task with schedule
        task = self.repository.create(
            name="Task",
            priority=1,
            planned_start=datetime(2025, 1, 20, 9, 0, 0),  # Monday
            planned_end=datetime(2025, 1, 24, 17, 0, 0),  # Friday (5 weekdays)
            estimated_duration=10.0,  # 2h/day
        )

        # Change estimated_duration
        input_dto = UpdateTaskInput(task_id=task.id, estimated_duration=20.0)  # 4h/day
        result = self.use_case.execute(input_dto)

        # Verify allocations were recalculated with new duration
        assert "daily_allocations" in result.updated_fields
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task is not None
        # 20 hours / 5 weekdays = 4 hours per day
        for hours in persisted_task.daily_allocations.values():
            assert hours == 4.0

    def test_execute_clears_allocations_when_adding_third_field(self):
        """Test allocations are calculated when adding the missing third field."""
        # Create task with planned dates but no duration
        task = self.repository.create(
            name="Partial Task",
            priority=1,
            planned_start=datetime(2025, 1, 20, 9, 0, 0),
            planned_end=datetime(2025, 1, 24, 17, 0, 0),
            # No estimated_duration
        )
        assert task.daily_allocations == {}

        # Add estimated_duration - now all three fields are present
        input_dto = UpdateTaskInput(task_id=task.id, estimated_duration=10.0)
        result = self.use_case.execute(input_dto)

        # Verify allocations were calculated
        assert "daily_allocations" in result.updated_fields
        persisted_task = self.repository.get_by_id(task.id)
        assert persisted_task is not None
        assert len(persisted_task.daily_allocations) == 5  # 5 weekdays

    def test_execute_with_expected_version_succeeds_and_increments(self):
        """Test updating with matching expected_version succeeds and increments version."""
        task = self.repository.create(name="Versioned", priority=1)
        assert task.version == 1

        result = self.use_case.execute(
            UpdateTaskInput(task_id=task.id, priority=3, expected_version=1)
        )

        assert result.task.priority == 3
        assert result.task.version == 2
        persisted = self.repository.get_by_id(task.id)
        assert persisted is not None
        assert persisted.version == 2

    def test_execute_with_stale_expected_version_raises_conflict_error(self):
        """Test updating with stale expected_version raises ConflictError."""
        from taskdog_core.domain.exceptions.task_exceptions import ConflictError

        task = self.repository.create(name="Versioned", priority=1)
        self.use_case.execute(UpdateTaskInput(task_id=task.id, priority=2))

        with pytest.raises(ConflictError):
            self.use_case.execute(
                UpdateTaskInput(task_id=task.id, priority=9, expected_version=1)
            )

        persisted = self.repository.get_by_id(task.id)
        assert persisted is not None
        assert persisted.priority == 2
        assert persisted.version == 2

    def test_execute_retries_transient_conflict_when_expected_version_omitted(self):
        """Test unpinned update retries on transient ConflictError and merges."""
        from unittest.mock import patch

        from taskdog_core.domain.exceptions.task_exceptions import ConflictError

        task = self.repository.create(name="Original", priority=1)
        original_save = self.repository.save
        attempts = 0

        def racing_save(candidate):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                # Simulate a concurrent writer advancing another field first
                fresh = self.repository.get_by_id(task.id)
                assert fresh is not None
                fresh.name = "Concurrent Name"
                original_save(fresh)
                raise ConflictError(task.id, candidate.version)
            original_save(candidate)

        with patch.object(self.repository, "save", side_effect=racing_save):
            result = self.use_case.execute(UpdateTaskInput(task_id=task.id, priority=5))

        assert attempts == 2
        assert result.task.priority == 5
        assert result.task.name == "Concurrent Name"
        assert result.task.version == 3

    def test_execute_does_not_retry_save_conflict_when_expected_version_pinned(self):
        """Test pinned update propagates ConflictError without retrying on save race."""
        from unittest.mock import patch

        from taskdog_core.domain.exceptions.task_exceptions import ConflictError

        task = self.repository.create(name="Pinned", priority=1)
        attempts = 0

        def racing_save(candidate):
            nonlocal attempts
            attempts += 1
            raise ConflictError(task.id, candidate.version)

        with (
            patch.object(self.repository, "save", side_effect=racing_save),
            pytest.raises(ConflictError),
        ):
            self.use_case.execute(
                UpdateTaskInput(task_id=task.id, priority=5, expected_version=1)
            )

        assert attempts == 1

    def test_execute_raises_conflict_error_when_retries_exhausted(self):
        """Test unpinned update stops after bounded retries if conflicts persist."""
        from unittest.mock import patch

        from taskdog_core.application.use_cases.base import UseCase
        from taskdog_core.domain.exceptions.task_exceptions import ConflictError

        task = self.repository.create(name="Contended", priority=1)
        attempts = 0

        def always_conflict(candidate):
            nonlocal attempts
            attempts += 1
            raise ConflictError(task.id, candidate.version)

        with (
            patch.object(self.repository, "save", side_effect=always_conflict),
            pytest.raises(ConflictError),
        ):
            self.use_case.execute(UpdateTaskInput(task_id=task.id, priority=5))

        assert attempts == UseCase._DEFAULT_MAX_CONFLICT_RETRIES

    def test_conflict_error_detail_kwarg_and_defaults(self):
        """Test ConflictError supports detail kwarg, task_id, and default message."""
        from taskdog_core.domain.exceptions.task_exceptions import ConflictError

        by_detail = ConflictError(detail="Custom 409 detail")
        assert str(by_detail) == "Custom 409 detail"
        assert by_detail.task_id is None

        by_id = ConflictError(42, 3)
        assert by_id.task_id == 42
        assert by_id.expected_version == 3
        assert "42" in str(by_id)
        assert "3" in str(by_id)

        default_err = ConflictError()
        assert default_err.task_id is None
        assert "modified concurrently" in str(default_err)
