"""Optimization task sorter for scheduling."""

from datetime import datetime

from taskdog_core.domain.entities.task import Task
from taskdog_core.domain.exceptions.task_exceptions import TaskValidationError


class OptimizationTaskSorter:
    """Service for sorting tasks by scheduling priority.

    Determines the optimal order for scheduling tasks based on
    deadline urgency, priority field, and task ID.
    """

    def __init__(self, start_date: datetime):
        """Initialize sorter.

        Args:
            start_date: Starting date for deadline calculations
        """
        self.start_date = start_date

    def sort_by_priority(self, tasks: list[Task]) -> list[Task]:
        """Sort tasks by scheduling priority.

        Priority order:
        1. Deadline urgency (closer deadline = higher priority)
        2. Task priority field
        3. Task ID (for stable sort)

        Args:
            tasks: Tasks to sort

        Returns:
            Sorted task list
        """

        def priority_key(task: Task) -> tuple[int | float, int, int | None]:
            # Get task's deadline
            deadline = task.deadline

            # Deadline score: None = infinity, otherwise days until deadline
            days_until: int | float = (
                (deadline - self.start_date).days if deadline else float("inf")
            )

            # Handle priority=None (treat as 0)
            priority_value = task.priority if task.priority is not None else 0

            # Return tuple for sorting: (deadline, -priority, id)
            # Higher priority value means higher priority (200 > 100 > 50)
            # Negative priority so higher values come first
            return (days_until, -priority_value, task.id)

        return sorted(tasks, key=priority_key)

    def sort_by_slack(self, tasks: list[Task], max_hours_per_day: float) -> list[Task]:
        """Sort tasks using Least Slack Time (LST) order.

        Slack is defined as ``days_until_deadline - (estimated_duration / max_hours_per_day)``.
        Tasks with smaller slack are scheduled first so large tasks with tight
        deadlines are not deferred behind smaller tasks with the same deadline.

        Priority order:
        1. Least slack time (smaller slack = higher priority; no deadline = infinity)
        2. Task priority field
        3. Task ID (for stable sort)

        Args:
            tasks: Tasks to sort
            max_hours_per_day: Available work hours per day (must be > 0)

        Returns:
            Sorted task list

        Raises:
            TaskValidationError: If max_hours_per_day is <= 0
        """
        if max_hours_per_day <= 0:
            raise TaskValidationError(
                f"Max hours per day must be greater than 0 (got {max_hours_per_day})"
            )

        def slack_key(task: Task) -> tuple[float, int, int | None]:
            if task.deadline is None:
                slack = float("inf")
            else:
                days_until = (task.deadline - self.start_date).days
                duration = (
                    task.estimated_duration
                    if task.estimated_duration is not None
                    else 0.0
                )
                slack = days_until - (duration / max_hours_per_day)

            priority_value = task.priority if task.priority is not None else 0
            return (slack, -priority_value, task.id)

        return sorted(tasks, key=slack_key)
