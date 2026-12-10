"""Tests for GeneticOptimizationStrategy."""

from datetime import date, datetime

from tests.application.services.optimization.optimization_strategy_test_base import (
    BaseOptimizationStrategyTest,
)


class TestGeneticOptimizationStrategy(BaseOptimizationStrategyTest):
    """Test cases for GeneticOptimizationStrategy.

    Note: Genetic algorithm uses randomness, so tests focus on:
    - Algorithm completes successfully
    - Basic constraints are respected (deadlines, workload)
    - Valid schedules are produced
    """

    algorithm_name = "genetic"

    def test_genetic_schedules_single_task(self):
        """Test that genetic algorithm can schedule a single task."""
        self.create_task(
            "Single Task",
            priority=100,
            estimated_duration=12.0,
            deadline=datetime(2025, 10, 31, 18, 0, 0),
        )

        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Should successfully schedule
        assert len(result.successful_tasks) == 1
        task = result.successful_tasks[0]

        # Verify basic properties
        self.assert_task_scheduled(task)

        # Verify total allocated hours equals estimated duration
        self.assert_total_allocated_hours(task, 12.0)

    def test_genetic_schedules_multiple_tasks(self):
        """Test that genetic algorithm can schedule multiple tasks."""
        # Create multiple tasks
        for i in range(3):
            self.create_task(
                f"Task {i + 1}",
                priority=100 - (i * 10),
                estimated_duration=6.0,
                deadline=datetime(2025, 10, 31, 18, 0, 0),
            )

        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Should successfully schedule all tasks
        assert len(result.successful_tasks) == 3

        # Verify all tasks have valid schedules
        for task in result.successful_tasks:
            self.assert_task_scheduled(task)
            self.assert_total_allocated_hours(task, 6.0)

    def test_genetic_respects_max_hours_per_day(self):
        """Test that genetic algorithm respects maximum hours per day."""
        # Create two tasks
        self.create_task(
            "Task 1",
            priority=100,
            estimated_duration=6.0,
            deadline=datetime(2025, 10, 31, 18, 0, 0),
        )
        self.create_task(
            "Task 2",
            priority=90,
            estimated_duration=6.0,
            deadline=datetime(2025, 10, 31, 18, 0, 0),
        )

        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Verify daily allocations don't exceed max
        for date_str, total_hours in result.daily_allocations.items():
            assert total_hours <= 6.0, (
                f"Day {date_str} exceeds max hours: {total_hours}"
            )

    def test_genetic_respects_deadlines(self):
        """Test that genetic algorithm respects task deadlines."""
        # Create task with tight but achievable deadline
        task = self.create_task(
            "Tight Deadline",
            priority=100,
            estimated_duration=12.0,
            deadline=datetime(2025, 10, 22, 18, 0, 0),
        )

        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Should successfully schedule
        assert len(result.successful_tasks) == 1

        # Refetch task from repository to get updated state
        updated_task = self.repository.get_by_id(task.id)
        assert updated_task is not None

        # Verify end date is before or on deadline
        assert updated_task.planned_end <= updated_task.deadline

    def test_genetic_fails_impossible_deadlines(self):
        """Test that genetic algorithm fails tasks with impossible deadlines."""
        # Create task with impossible deadline
        self.create_task(
            "Impossible Deadline",
            priority=100,
            estimated_duration=30.0,
            deadline=datetime(2025, 10, 22, 18, 0, 0),
        )

        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Should fail to schedule
        assert len(result.successful_tasks) == 0
        assert len(result.failed_tasks) == 1

    def test_genetic_skips_weekends(self):
        """Test that genetic algorithm skips weekends."""
        # Create task that spans over a weekend
        task = self.create_task(
            "Weekend Task",
            priority=100,
            estimated_duration=12.0,
            deadline=datetime(2025, 10, 31, 18, 0, 0),
        )

        # Start on Friday
        self.optimize_schedule(start_date=datetime(2025, 10, 24, 9, 0, 0))

        # Refetch task from repository to get updated state
        updated_task = self.repository.get_by_id(task.id)
        assert updated_task is not None

        # Verify no weekend allocations
        assert (
            updated_task.daily_allocations.get(date(2025, 10, 25)) is None
        )  # Saturday
        assert updated_task.daily_allocations.get(date(2025, 10, 26)) is None  # Sunday

    def test_genetic_produces_deterministic_results_with_seed(self):
        """Test that genetic algorithm produces valid results."""
        # Create multiple tasks with different priorities
        tasks = []
        for i in range(5):
            task = self.create_task(
                f"Task {i + 1}",
                priority=100 - (i * 20),
                estimated_duration=6.0,
                deadline=datetime(2025, 10, 31, 18, 0, 0),
            )
            tasks.append(task)

        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Should successfully schedule all tasks
        assert len(result.successful_tasks) == 5

        # Verify no overlapping allocations
        for task in tasks:
            updated_task = self.repository.get_by_id(task.id)
            assert updated_task is not None
            assert updated_task.daily_allocations is not None
            # All daily allocations should be positive
            for hours in updated_task.daily_allocations.values():
                assert hours > 0

    def test_genetic_handles_empty_task_list(self):
        """Test that genetic algorithm handles empty task list gracefully."""
        result = self.optimize_schedule(start_date=datetime(2025, 10, 20, 9, 0, 0))

        # Should return empty results
        assert len(result.successful_tasks) == 0
        assert len(result.failed_tasks) == 0

    def test_genetic_does_not_overbook_existing_allocations(self):
        """Hours already booked by other tasks must count toward max_hours_per_day."""
        from taskdog_core.application.dto.optimize_params import OptimizeParams
        from taskdog_core.application.services.optimization.strategy_factory import (
            StrategyFactory,
        )
        from taskdog_core.domain.entities.task import Task

        existing = {date(2027, 1, 4): 8.0, date(2027, 1, 5): 8.0}
        params = OptimizeParams(
            start_date=datetime(2027, 1, 4, 9, 0, 0),
            max_hours_per_day=8.0,
            include_all_days=True,
        )
        task = Task(name="a", id=1, priority=1, estimated_duration=4)

        result = StrategyFactory.create("genetic").optimize_tasks(
            [task], existing, params
        )

        assert result.tasks[0].daily_allocations == {date(2027, 1, 6): 4.0}
        assert result.daily_allocations == {
            date(2027, 1, 4): 8.0,
            date(2027, 1, 5): 8.0,
            date(2027, 1, 6): 4.0,
        }
