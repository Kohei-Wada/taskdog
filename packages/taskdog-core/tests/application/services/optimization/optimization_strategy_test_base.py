"""Base test class for optimization strategy tests."""

from datetime import datetime

import pytest

from taskdog_core.application.dto.optimize_schedule_input import OptimizeScheduleInput
from taskdog_core.application.use_cases.optimize_schedule import OptimizeScheduleUseCase
from taskdog_core.domain.entities.task import Task


class BaseOptimizationStrategyTest:
    """Base test class for optimization strategy tests.

    Provides common fixtures and helper methods for testing different
    optimization strategies.

    Subclasses must override:
    - algorithm_name: The name of the algorithm to test (e.g., "greedy", "balanced")
    """

    # Override in subclasses
    algorithm_name = None

    @pytest.fixture(autouse=True)
    def setup(self, repository):
        """Set up test fixtures using repository from conftest."""
        self.repository = repository
        self.optimize_use_case = OptimizeScheduleUseCase(self.repository)

    def create_task(
        self,
        name: str,
        priority: int = 100,
        estimated_duration: float = 10.0,
        deadline: datetime | None = None,
        is_fixed: bool = False,
    ) -> Task:
        """Helper to create a task and return the created task object.

        Writes through the repository rather than CreateTaskUseCase so that the
        fixed calendar dates these tests assert on are not rejected as past
        dates by the use case's field validators.

        Args:
            name: Task name
            priority: Task priority (default: 100)
            estimated_duration: Duration in hours (default: 10.0)
            deadline: Optional deadline
            is_fixed: Whether the task is fixed (default: False)

        Returns:
            The created Task object
        """
        return self.repository.create(
            name=name,
            priority=priority,
            estimated_duration=estimated_duration,
            deadline=deadline,
            is_fixed=is_fixed,
        )

    def optimize_schedule(
        self,
        start_date: datetime,
        max_hours_per_day: float = 6.0,
        force_override: bool = False,
        buffer_hours_per_day: float = 0.0,
        deadline_margin_days: int = 0,
    ):
        """Helper to run optimization with the algorithm being tested.

        Args:
            start_date: Start date for optimization
            max_hours_per_day: Maximum hours per day (default: 6.0)
            force_override: Whether to force override existing schedules (default: False)
            buffer_hours_per_day: Hours per day reserved for unplanned work (default: 0.0)
            deadline_margin_days: Days subtracted from each task's deadline (default: 0)

        Returns:
            OptimizationOutput from the use case
        """
        optimize_input = OptimizeScheduleInput(
            start_date=start_date,
            max_hours_per_day=max_hours_per_day,
            algorithm_name=self.algorithm_name,
            force_override=force_override,
            buffer_hours_per_day=buffer_hours_per_day,
            deadline_margin_days=deadline_margin_days,
        )
        return self.optimize_use_case.execute(optimize_input)

    def assert_task_scheduled(
        self,
        task: Task,
        expected_start: datetime | None = None,
        expected_end: datetime | None = None,
    ):
        """Assert that a task has been scheduled.

        Args:
            task: The task to check (will be re-fetched from repository to get updated state)
            expected_start: Optional expected start date/time
            expected_end: Optional expected end date/time
        """
        # Re-fetch task from repository to get updated state after optimization
        assert task.id is not None, "Task must have an ID"
        updated_task = self.repository.get_by_id(task.id)
        assert updated_task is not None, f"Task {task.id} not found in repository"

        assert updated_task.planned_start is not None, (
            f"Task {updated_task.name} should have planned_start"
        )
        assert updated_task.planned_end is not None, (
            f"Task {updated_task.name} should have planned_end"
        )
        assert updated_task.daily_allocations is not None, (
            f"Task {updated_task.name} should have daily_allocations"
        )

        if expected_start:
            assert updated_task.planned_start == expected_start
        if expected_end:
            assert updated_task.planned_end == expected_end

    def assert_total_allocated_hours(
        self, task: Task, expected_hours: float, places: int = 5
    ):
        """Assert that the total allocated hours match expected.

        Args:
            task: The task to check (will be re-fetched from repository to get updated state)
            expected_hours: Expected total hours
            places: Decimal places for comparison (default: 5)
        """
        # Re-fetch task from repository to get updated state after optimization
        assert task.id is not None, "Task must have an ID"
        updated_task = self.repository.get_by_id(task.id)
        assert updated_task is not None, f"Task {task.id} not found in repository"

        assert updated_task.daily_allocations is not None
        total = sum(updated_task.daily_allocations.values())
        assert abs(total - expected_hours) < 10 ** (-places), (
            f"Total allocated hours for {updated_task.name}: {total} != {expected_hours}"
        )
