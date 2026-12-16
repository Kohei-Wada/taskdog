"""Test cases for TaskStatisticsCalculator."""

from datetime import datetime, timedelta

import pytest

from taskdog_core.application.services.task_statistics_calculator import (
    TaskStatisticsCalculator,
)
from taskdog_core.domain.entities.task import Task, TaskStatus


class TestTaskStatisticsCalculator:
    """Test cases for TaskStatisticsCalculator."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test fixtures."""
        self.calculator = TaskStatisticsCalculator()

    def test_calculate_task_statistics_empty(self):
        """Test basic statistics with empty task list."""
        result = self.calculator.calculate_all([])

        assert result.task_stats.total_tasks == 0
        assert result.task_stats.pending_count == 0
        assert result.task_stats.completed_count == 0
        assert result.task_stats.completion_rate == 0.0

    def test_calculate_task_statistics_basic(self):
        """Test basic task statistics."""
        tasks = [
            Task(name="Task 1", priority=10, id=1, status=TaskStatus.PENDING),
            Task(name="Task 2", priority=20, id=2, status=TaskStatus.IN_PROGRESS),
            Task(name="Task 3", priority=30, id=3, status=TaskStatus.COMPLETED),
            Task(name="Task 4", priority=40, id=4, status=TaskStatus.CANCELED),
            Task(name="Task 5", priority=50, id=5, status=TaskStatus.COMPLETED),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.task_stats.total_tasks == 5
        assert result.task_stats.pending_count == 1
        assert result.task_stats.in_progress_count == 1
        assert result.task_stats.completed_count == 2
        assert result.task_stats.canceled_count == 1
        assert (
            result.task_stats.completion_rate == 2.0 / 3.0
        )  # 2 completed / 3 finished

    def test_calculate_time_statistics(self):
        """Test time tracking statistics."""
        now = datetime.now()
        tasks = [
            Task(
                name="Task 1",
                priority=10,
                id=1,
                actual_start=(now - timedelta(hours=5)),
                actual_end=(now - timedelta(hours=3)),
            ),
            Task(
                name="Task 2",
                priority=20,
                id=2,
                actual_start=(now - timedelta(hours=10)),
                actual_end=(now - timedelta(hours=6)),
            ),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.time_stats is not None
        assert result.time_stats.tasks_with_time_tracking == 2
        assert result.time_stats.total_work_hours == 6.0  # 2h + 4h
        assert result.time_stats.average_work_hours == 3.0
        assert result.time_stats.median_work_hours == 3.0
        assert result.time_stats.longest_task is not None
        assert result.time_stats.longest_task.name == "Task 2"

    def test_calculate_estimation_accuracy(self):
        """Test estimation accuracy statistics."""
        now = datetime.now()
        tasks = [
            # Over-estimated (finished faster)
            Task(
                name="Task 1",
                priority=10,
                id=1,
                estimated_duration=10.0,
                actual_start=(now - timedelta(hours=5)),
                actual_end=now,
            ),
            # Under-estimated (took longer)
            Task(
                name="Task 2",
                priority=20,
                id=2,
                estimated_duration=2.0,
                actual_start=(now - timedelta(hours=5)),
                actual_end=now,
            ),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.estimation_stats is not None
        assert result.estimation_stats.total_tasks_with_estimation == 2
        assert result.estimation_stats.over_estimated_count == 1
        assert result.estimation_stats.under_estimated_count == 1

    def test_task_summaries_include_durations(self):
        """Longest/shortest/best/worst task summaries carry their durations."""
        now = datetime.now()
        tasks = [
            Task(
                name="Write report",
                priority=10,
                id=1,
                estimated_duration=4.0,
                actual_start=(now - timedelta(hours=6)),
                actual_end=now,
            ),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.time_stats is not None
        assert result.estimation_stats is not None
        summaries = [
            result.time_stats.longest_task,
            result.time_stats.shortest_task,
            result.estimation_stats.best_estimated_tasks[0],
            result.estimation_stats.worst_estimated_tasks[0],
        ]
        for summary in summaries:
            assert summary is not None
            assert summary.id == 1
            assert summary.estimated_duration == 4.0
            assert summary.actual_duration_hours == pytest.approx(6.0)

    def test_calculate_deadline_compliance(self):
        """Test deadline compliance statistics."""
        now = datetime.now()
        tasks = [
            # Met deadline
            Task(
                name="Task 1",
                priority=10,
                id=1,
                deadline=(now + timedelta(days=1)),
                actual_end=now,
                status=TaskStatus.COMPLETED,
            ),
            # Missed deadline
            Task(
                name="Task 2",
                priority=20,
                id=2,
                deadline=(now - timedelta(days=2)),
                actual_end=now,
                status=TaskStatus.COMPLETED,
            ),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.deadline_stats is not None
        assert result.deadline_stats.total_tasks_with_deadline == 2
        assert result.deadline_stats.met_deadline_count == 1
        assert result.deadline_stats.missed_deadline_count == 1
        assert result.deadline_stats.compliance_rate == 0.5

    def test_calculate_priority_distribution(self):
        """Test priority distribution statistics."""
        tasks = [
            Task(name="High 1", priority=100, id=1, status=TaskStatus.COMPLETED),
            Task(name="High 2", priority=70, id=2, status=TaskStatus.PENDING),
            Task(name="Medium", priority=50, id=3, status=TaskStatus.COMPLETED),
            Task(name="Low", priority=10, id=4, status=TaskStatus.COMPLETED),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.priority_stats.high_priority_count == 2
        assert result.priority_stats.medium_priority_count == 1
        assert result.priority_stats.low_priority_count == 1
        assert result.priority_stats.high_priority_completion_rate == 0.5

    def test_canceled_tasks_are_not_counted_as_completed(self):
        """Canceled tasks meet no deadline and add no completions."""
        now = datetime.now()
        canceled = Task(
            name="Canceled",
            id=1,
            priority=1,
            status=TaskStatus.CANCELED,
            deadline=now + timedelta(days=3),
            actual_end=now - timedelta(days=1),
        )

        result = self.calculator.calculate_all([canceled])

        assert result.deadline_stats is None
        assert result.activity_stats is None
        assert result.trend_stats.last_7_days_completed == 0
        assert result.trend_stats.last_30_days_completed == 0
        assert result.trend_stats.weekly_completion_trend == {}
        assert result.trend_stats.monthly_completion_trend == {}

    def test_calculate_trends(self):
        """Test trend statistics."""
        now = datetime.now()
        tasks = [
            # Completed 5 days ago
            Task(
                name="Task 1",
                priority=10,
                id=1,
                actual_end=(now - timedelta(days=5)),
                status=TaskStatus.COMPLETED,
            ),
            # Completed 20 days ago
            Task(
                name="Task 2",
                priority=20,
                id=2,
                actual_end=(now - timedelta(days=20)),
                status=TaskStatus.COMPLETED,
            ),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.trend_stats is not None
        assert result.trend_stats.last_7_days_completed == 1
        assert result.trend_stats.last_30_days_completed == 2

    def test_weekly_trend_uses_iso_week_year(self):
        """Test weekly trend keys use ISO week-year at year boundaries."""
        tasks = [
            Task(
                name="Year boundary task",
                priority=10,
                id=1,
                actual_end=datetime(2024, 12, 30, 12, 0),
                status=TaskStatus.COMPLETED,
            ),
        ]

        result = self.calculator.calculate_all(tasks)

        assert result.trend_stats is not None
        assert result.trend_stats.weekly_completion_trend == {"2025-W01": 1}

    def test_filter_by_period_7d(self):
        """Test filtering tasks by 7-day period."""
        now = datetime.now()
        tasks = [
            # Completed 5 days ago (should be included)
            Task(
                name="Task 1",
                priority=10,
                id=1,
                actual_end=(now - timedelta(days=5)),
                status=TaskStatus.COMPLETED,
            ),
            # Completed 10 days ago (should be excluded)
            Task(
                name="Task 2",
                priority=20,
                id=2,
                actual_end=(now - timedelta(days=10)),
                status=TaskStatus.COMPLETED,
            ),
        ]

        result = self.calculator.calculate_all(tasks, period="7d")

        assert result.task_stats.total_tasks == 1
        assert result.task_stats.completed_count == 1
