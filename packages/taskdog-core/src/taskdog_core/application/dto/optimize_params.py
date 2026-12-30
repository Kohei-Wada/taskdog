"""Parameters for optimization strategies."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from taskdog_core.domain.exceptions.task_exceptions import TaskValidationError

if TYPE_CHECKING:
    from taskdog_core.domain.services.holiday_checker import IHolidayChecker


@dataclass(frozen=True)
class OptimizeParams:
    """Immutable parameters for optimization strategies.

    This dataclass encapsulates all input parameters needed for task scheduling
    optimization. Contains only input parameters, not accumulated state.

    Attributes:
        start_date: Starting date for optimization
        max_hours_per_day: Maximum work hours per day
        holiday_checker: Optional holiday checker for workday validation
        include_all_days: If True, schedule tasks on weekends and holidays too (default: False)
        seed: Seed for randomized strategies (genetic, monte_carlo). None falls back
            to a fixed default so identical input yields an identical schedule.
        buffer_hours_per_day: Hours per day reserved for unplanned work (default: 0.0).
            Must be >= 0 and strictly less than max_hours_per_day.
        deadline_margin_days: Days subtracted from each task's deadline as a safety
            margin (default: 0). Must be >= 0.
    """

    start_date: datetime
    max_hours_per_day: float
    holiday_checker: "IHolidayChecker | None" = None
    include_all_days: bool = False
    seed: int | None = None
    buffer_hours_per_day: float = 0.0
    deadline_margin_days: int = 0

    def __post_init__(self) -> None:
        """Validate optimization parameters."""
        if self.max_hours_per_day <= 0:
            raise TaskValidationError(
                f"Max hours per day must be greater than 0 "
                f"(got {self.max_hours_per_day})"
            )
        if (
            self.buffer_hours_per_day < 0
            or self.buffer_hours_per_day >= self.max_hours_per_day
        ):
            raise TaskValidationError(
                f"Buffer hours per day must be >= 0 and less than max_hours_per_day "
                f"({self.max_hours_per_day}), got {self.buffer_hours_per_day}"
            )
        if self.deadline_margin_days < 0:
            raise TaskValidationError(
                f"Deadline margin days must be >= 0 (got {self.deadline_margin_days})"
            )
