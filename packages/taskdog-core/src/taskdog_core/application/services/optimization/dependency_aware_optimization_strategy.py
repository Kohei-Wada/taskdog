"""Dependency-aware optimization strategy implementation using Critical Path Method."""

import heapq
from collections.abc import Callable
from datetime import datetime

from taskdog_core.application.services.optimization.greedy_based_optimization_strategy import (
    GreedyBasedOptimizationStrategy,
)
from taskdog_core.domain.entities.task import Task


class DependencyAwareOptimizationStrategy(GreedyBasedOptimizationStrategy):
    """Critical Path Method (CPM) optimization strategy.

    This strategy schedules tasks based on their position in the dependency graph,
    prioritizing tasks that block other tasks (critical path tasks):

    1. Calculate blocking count: How many tasks depend on each task
    2. Order topologically, so a task never comes before its dependencies
    3. Among ready tasks, sort by blocking count (higher = schedule first)
    4. Secondary sort by deadline (earlier first)
    5. Tertiary sort by priority (higher first)
    6. Allocate time blocks using greedy forward allocation
    """

    DISPLAY_NAME = "Dependency Aware"
    DESCRIPTION = "Critical Path Method"

    def _sort_tasks(self, tasks: list[Task], start_date: datetime) -> list[Task]:
        """Sort tasks using Critical Path Method (CPM)."""
        blocking_count: dict[int, int] = {}
        for task in tasks:
            if task.id is not None:
                blocking_count[task.id] = 0

        for task in tasks:
            for dep_id in task.depends_on:
                if dep_id in blocking_count:
                    blocking_count[dep_id] += 1

        def critical_path_key(task: Task) -> tuple[int, datetime, int]:
            task_id = task.id if task.id is not None else 0
            blocking = blocking_count.get(task_id, 0)
            deadline_val = task.deadline or datetime(9999, 12, 31, 23, 59, 59)
            priority_val = task.priority if task.priority is not None else 0

            return (
                -blocking,
                deadline_val,
                -priority_val,
            )

        return self._topological_order(tasks, critical_path_key)

    @staticmethod
    def _topological_order(
        tasks: list[Task], key: Callable[[Task], tuple[int, datetime, int]]
    ) -> list[Task]:
        """Order tasks after their dependencies, picking the lowest key among ready ones."""
        index_by_id = {t.id: i for i, t in enumerate(tasks) if t.id is not None}
        pending = [0] * len(tasks)
        dependents: list[list[int]] = [[] for _ in tasks]
        for i, task in enumerate(tasks):
            deps = {index_by_id[d] for d in task.depends_on if d in index_by_id}
            for dep_index in deps - {i}:
                pending[i] += 1
                dependents[dep_index].append(i)

        ready = [(key(t), i) for i, t in enumerate(tasks) if not pending[i]]
        heapq.heapify(ready)
        ordered: list[int] = []
        while ready:
            _, i = heapq.heappop(ready)
            ordered.append(i)
            for j in dependents[i]:
                pending[j] -= 1
                if not pending[j]:
                    heapq.heappush(ready, (key(tasks[j]), j))

        # Tasks in a dependency cycle never become ready; keep them, key-sorted
        cyclic = sorted(
            set(range(len(tasks))) - set(ordered),
            key=lambda i: key(tasks[i]),
        )
        return [tasks[i] for i in ordered + cyclic]
